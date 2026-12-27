#include "radiation.h"

#include <windows.h>

#include <algorithm>
#include <cmath>
#include <cstdio>
#include <map>
#include <mutex>
#include <string>
#include <vector>

#include "custom_menu.h"
#include "dialogue_state.h"
#include "engine.h"
#include "json.h"
#include "log.h"
#include "perk_calls.h"
#include "radiation_burst.h"
#include "radiation_meter.h"
#include "radiation_water.h"
#include "script_tables.h"

namespace tesruntime::mw {

namespace {

// The game thread's period, and the longest gap one tick accounts for.
constexpr int kTickMs = 250;
constexpr float kMaxStepSeconds = 1.0f;

// The player's rads in the dialogue state, each global's last written value,
// the stage the player was last told of, and the stage whose ability the player holds.
constexpr const char* kOwner = "radiation|player";
constexpr const char* kValue = "value";
constexpr const char* kStage = "stage";
constexpr const char* kApplied = "applied";
constexpr const char* kGlobalOwner = "radiationglobal|";

// The HUD movie's health-penalty variable and the call that sets it (hudmenu.swf).
constexpr const char* kHudMenu = "HUD Menu";
constexpr const char* kPenaltyVar = "_root.HUDMovieBaseInstance.HealthPenaltyPercent";
constexpr const char* kHudObject = "_root.HUDMovieBaseInstance";
constexpr const char* kPenaltyCall = "SetColdPenaltyMeter";
// Where the HUD's own setter is kept once the runtime's stands in its place.
constexpr const char* kPenaltyKept = "TES4SetColdPenaltyMeter";
// The health meter, whose per-frame UpdatePenalty eases its penalty clip toward this target.
constexpr const char* kHealthMeter = "_root.HUDMovieBaseInstance.HealthMeterLeft";
constexpr const char* kPenaltyTarget = "SetPenaltyTargetPercent";

struct Stage {
    float threshold = 0.0f;
    float health = 0.0f;
    std::string name;
    FormRef spell;
};

struct Marker {
    FormRef ref;
    float level = 0.0f;
    float radius = 0.0f;
};

struct Config {
    std::vector<FormRef> rads, resist, exposure;
    std::vector<Stage> stages;
    std::vector<Marker> markers;
    std::map<std::string, std::string> texts;
    FormRef geiger;
    float accumulation = 0.0f, decay = 0.0f, maxResist = 85.0f;
};

Config g_config;
bool g_loaded = false;
ULONGLONG g_lastMs = 0;
std::int32_t g_geiger = 0;
// What the tick hands the UI task: max health without temporary modifiers (GetActorValuePercentage's
// divisor, so Survival's cold cut is not in it) and the stage's cut. Written on the game thread.
float g_maxHealth = 0.0f, g_radPenalty = 0.0f;
// Survival's own penalty percent, as its last call to the HUD's setter gave it, and the percent
// this last put on the meter. UI thread.
double g_survival = 0.0, g_shown = -1.0;
// What the last tick found, for the character sheet.
std::mutex g_viewLock;
RadiationView g_view;

FormRef Form(const Json& entry) {
    FormRef ref;
    ref.plugin = entry["file"].asString();
    ref.formId = static_cast<std::uint32_t>(std::strtoul(entry["id"].asString().c_str(), nullptr, 16));
    return ref;
}

// One plugin's `radiation` sidecar: its globals join every other game's; the
// first game's settings, stages and texts are the ones in effect.
void Visit(const std::string& name, const Json& doc) {
    const bool first = g_config.rads.empty();
    g_config.rads.push_back(Form(doc["rads"]));
    g_config.resist.push_back(Form(doc["resist"]));
    if (doc["exposure"].isObject()) g_config.exposure.push_back(Form(doc["exposure"]));
    AddRadiationWater(doc["water"], Form);
    for (const Json& m : doc["markers"].items()) {
        g_config.markers.push_back({Form(m), static_cast<float>(m["level"].asNumber()),
                                    static_cast<float>(m["radius"].asNumber())});
    }
    if (!first) return;
    g_config.accumulation = static_cast<float>(doc["accumulation"].asNumber());
    g_config.decay = static_cast<float>(doc["decay"].asNumber());
    g_config.maxResist = static_cast<float>(doc["max_resist"].asNumber(85.0));
    for (const Json& s : doc["stages"].items()) {
        g_config.stages.push_back({static_cast<float>(s["threshold"].asNumber()),
                                   static_cast<float>(s["health"].asNumber()), s["name"].asString(), Form(s["spell"])});
    }
    for (const auto& [key, text] : doc["texts"].fields()) g_config.texts[key] = text.asString();
    if (doc["geiger"].isObject()) g_config.geiger = Form(doc["geiger"]);
    Log("radiation: %s -- %zu stages, %zu placed sources", name.c_str(), g_config.stages.size(),
        g_config.markers.size());
}

std::string Text(const char* key) {
    const auto it = g_config.texts.find(key);
    return it == g_config.texts.end() ? key : it->second;
}

std::string GlobalKey(const FormRef& global) {
    return global.plugin + '|' + std::to_string(global.formId & 0x00FFFFFF);
}

std::string SpellId(const FormRef& spell) {
    char id[16];
    std::snprintf(id, sizeof id, "%06X", spell.formId & 0x00FFFFFF);
    return spell.plugin + '@' + id;
}

float SumOf(const std::vector<FormRef>& globals) {
    float sum = 0.0f;
    for (const FormRef& g : globals) {
        const float* slot = Hooks().globalSlot(g.plugin, g.formId);
        if (slot) sum += *slot;
    }
    return sum;
}

// The perks against radiation (perk_stars.py's texts give the same numbers): points of resistance, the
// share of water's radiation that is left, and rads lost a second.
constexpr float kRadResistance = 25.0f, kCyborg = 10.0f, kLeadBelly = 0.5f, kRadAbsorption = 1.0f / 20.0f;

float Resistance() {
    return SumOf(g_config.resist) + (PerkRanksHeld("radresistance") ? kRadResistance : 0.0f) +
           (PerkRanksHeld("cyborg") ? kCyborg : 0.0f);
}

// The strongest placed source or explosion's burst reaching the player over `step` seconds,
// resistance applied.
float Exposure(float step) {
    float player[6] = {};
    if (!Hooks().refPose || !Hooks().loadedRef || !Hooks().refPose(0x14, player)) return 0.0f;
    float best = 0.0f;
    for (const Marker& m : g_config.markers) {
        const std::uint32_t id = Hooks().loadedRef(m.ref.plugin, m.ref.formId);
        float at[6] = {};
        if (!id || !Hooks().refPose(id, at)) continue;
        const float d = std::sqrt((at[0] - player[0]) * (at[0] - player[0]) + (at[1] - player[1]) * (at[1] - player[1]) +
                                  (at[2] - player[2]) * (at[2] - player[2]));
        best = std::max(best, SourceExposure(m.level, m.radius, d));
    }
    best = std::max(best, BurstExposure(player, step));
    return best * ResistanceMultiplier(Resistance(), g_config.maxResist);
}

// The rads after the scripts' changes since the last tick and `gained`, held at 0 or more and
// written back to every game's global. Returns the change the scripts made.
float Settle(float gained, float* value) {
    float current = State().HasVar(kOwner, kValue) ? State().Var(kOwner, kValue) : SumOf({g_config.rads[0]});
    float scripted = 0.0f;
    for (const FormRef& g : g_config.rads) {
        const float* slot = Hooks().globalSlot(g.plugin, g.formId);
        if (slot && State().HasVar(kGlobalOwner, GlobalKey(g))) scripted += *slot - State().Var(kGlobalOwner, GlobalKey(g));
    }
    current = std::max(0.0f, current + scripted + gained);
    State().SetVar(kOwner, kValue, current);
    for (const FormRef& g : g_config.rads) {
        float* slot = Hooks().globalSlot(g.plugin, g.formId);
        if (!slot) continue;
        *slot = current;
        State().SetVar(kGlobalOwner, GlobalKey(g), current);
    }
    *value = current;
    return scripted;
}

// Moves the player's stage ability one step toward `stage`: the old one comes off, and the new one goes
// on at a later tick, once the old one's max-health cut is gone. Both at once can take max health to 0,
// which kills the player. A save from before kApplied holds the told stage's ability.
void ApplyStage(int stage) {
    const char* key = State().HasVar(kOwner, kApplied) ? kApplied : kStage;
    const int applied = State().HasVar(kOwner, key) ? static_cast<int>(State().Var(kOwner, key)) : -1;
    if (applied == stage || !Hooks().addSpell || !Hooks().removeSpell) return;
    if (applied >= 0) Hooks().removeSpell("player", SpellId(g_config.stages[applied].spell));
    if (applied < 0) Hooks().addSpell("player", SpellId(g_config.stages[stage].spell));
    State().SetVar(kOwner, kApplied, static_cast<float>(applied >= 0 ? -1 : stage));
}

// Fallout's stage change (FNV 0x008c5350): the old stage's ability off, the new one's on,
// then "Your radiation level has increased/decreased" and the sickness it is now.
void UpdateStage(float rads) {
    std::vector<float> thresholds;
    for (const Stage& s : g_config.stages) thresholds.push_back(s.threshold);
    const int stage = StageFor(rads, thresholds.data(), thresholds.size());
    ApplyStage(stage);
    const bool known = State().HasVar(kOwner, kStage);
    const int was = known ? static_cast<int>(State().Var(kOwner, kStage)) : -1;
    g_radPenalty = stage >= 0 ? g_config.stages[stage].health : 0.0f;
    if (known && stage == was) return;
    State().SetVar(kOwner, kStage, static_cast<float>(stage));
    Log("radiation: %.0f rads, stage %d -> %d", rads, was, stage);
    if (!known || !Hooks().notify) return;
    Hooks().notify(Text(stage > was ? "sRadiationIncrease" : "sRadiationDecrease"));
    Hooks().notify(stage >= 0 ? Text("sRadiationSick") + ' ' + g_config.stages[stage].name : Text("sRadiationNotSick"));
}

// The Geiger loop plays while a placed source reaches the player (FNV 0x007738c0).
void Geiger(bool exposed) {
    if (exposed == (g_geiger != 0) || g_config.geiger.plugin.empty()) return;
    if (!exposed) {
        StopSoundInstance(g_geiger);
        g_geiger = 0;
        return;
    }
    void* sound = FormFromFile(g_config.geiger.formId & 0x00FFFFFF, g_config.geiger.plugin);
    void* player = g_api.lookupForm ? g_api.lookupForm(0x14) : nullptr;
    g_geiger = PlaySoundForm(sound, player);
}

// What the health bar's penalty should be: Survival's percent, with the stage's cut folded in.
double Wanted(double survival) {
    if (g_radPenalty <= 0.0f) return survival;
    return CombinedPenaltyPercent(g_maxHealth, static_cast<float>(survival), g_radPenalty);
}

// Sets the health bar's penalty through the HUD's own setter. When the value is not Survival's own and
// `instant`, the meter's target is set too: the instant setter moves only the clip's current value,
// which the meter's per-frame update would ease back to its old target.
void SetPenalty(void* view, double percent, double instant) {
    const double args[2] = {percent, instant};
    if (!MovieInvokeMethod(view, kHudObject, kPenaltyKept, args, 2)) return;
    g_shown = percent;
    const bool ours = std::fabs(percent - g_survival) >= 0.01;
    if (instant != 0.0 && ours) MovieInvokeMethod(view, kHealthMeter, kPenaltyTarget, args, 1);
    static double s_logged = -1.0;
    if (std::fabs(percent - s_logged) < 1.0) return;
    s_logged = percent;
    Log("radiation: HUD penalty %.1f%% (permanent max health %.0f, cut %.0f, Survival %.1f%%)", percent,
        g_maxHealth, g_radPenalty, g_survival);
}

// Stands in for the HUD's SetColdPenaltyMeter, so whatever sets Survival's penalty -- the engine,
// Survival's scripts or an SKSE rebuild of them -- sets the bar through the stage's cut.
class ColdPenaltySetter : public GFxFunctionHandler {
public:
    ColdPenaltySetter() { refCount = 1 << 30; }

    void Invoke(GFxFunctionArgs* args) override {
        g_survival = MovieArgNumber(args, 0, 0.0);
        SetPenalty(args->movie, Wanted(g_survival), MovieArgNumber(args, 1, 0.0));
    }
};

ColdPenaltySetter g_setter;

// Keeps the health bar's penalty on the stage's cut and Survival's together. When the setter goes in,
// the penalty already on the meter is Survival's: nothing else wrote it yet. A value on the meter that
// is not the one this wrote came from something that set the meter directly, and is Survival's too.
// UI time.
void Penalty() {
    void* view = nullptr;
    if (!EngineMenuObject(kHudMenu, &view) || !view) return;
    static void* s_wrapped = nullptr;
    double shown = 0.0;
    const bool readable = MovieGetNumber(view, kPenaltyVar, &shown);
    if (view != s_wrapped) {
        if (!MovieWrapMethod(view, kHudObject, kPenaltyCall, kPenaltyKept, &g_setter)) return;
        s_wrapped = view;
        g_survival = readable ? shown : 0.0;
        Log("radiation: the HUD's cold penalty setter now adds the stage's cut (Survival at %.1f%%)", g_survival);
    }
    if (!readable || std::fabs(shown - Wanted(g_survival)) < 0.01) return;
    if (g_shown >= 0.0 && std::fabs(shown - g_shown) >= 0.01) g_survival = shown;
    SetPenalty(view, Wanted(g_survival), 1.0);
}

void Tick() {
    const ULONGLONG now = GetTickCount64();
    const float step = std::min(kMaxStepSeconds, (now - (g_lastMs ? g_lastMs : now)) / 1000.0f);
    g_lastMs = now;
    if (!Hooks().playerInWorld || !Hooks().globalSlot || !Hooks().playerInWorld()) return;
    if (!g_loaded) {
        g_loaded = true;
        ForEachSidecar("radiation.json", Visit);
    }
    if (g_config.rads.empty() || (Hooks().gamePaused && Hooks().gamePaused())) return;
    const float sources = Exposure(step);
    const float water = WaterRadiation() * ResistanceMultiplier(Resistance(), g_config.maxResist) *
                        (PerkRanksHeld("leadbelly") ? kLeadBelly : 1.0f);
    const float exposure = sources + water;
    for (const FormRef& g : g_config.exposure) {
        if (float* slot = Hooks().globalSlot(g.plugin, g.formId)) *slot = exposure;
    }
    float rads = 0.0f;
    const float absorbed = PerkRanksHeld("dlc03radabsorption") ? kRadAbsorption * step : 0.0f;
    const float gained = RadsGained(sources, g_config.accumulation, g_config.decay, step) + water * step - absorbed;
    const float change = Settle(gained, &rads) + gained;
    UpdateStage(rads);
    Geiger(exposure > 0.0f);
    const float pct = Hooks().statPercent ? Hooks().statPercent("player", "Health") : 0.0f;
    g_maxHealth = pct > 0.0f && Hooks().actorValue ? Hooks().actorValue("player", "Health") / pct : 0.0f;
    {
        std::lock_guard<std::mutex> held(g_viewLock);
        const int stage = static_cast<int>(State().Var(kOwner, kStage));
        const bool sick = stage >= 0 && stage < static_cast<int>(g_config.stages.size());
        g_view = {true, rads, std::min(Resistance(), g_config.maxResist), exposure, g_radPenalty,
                  sick ? g_config.stages[stage].name : std::string()};
    }
    const std::string label = Text("sHUDRads");
    PostToUiTask([rads, change, exposure, label]() {
        TickRadiationMeter(rads, change, exposure > 0.0f, label.c_str());
        Penalty();
    });
}

}  // namespace

// Medicine used in a menu moves the globals at once, and the tick that settles them waits for the menu to close.
RadiationView CurrentRadiation() {
    std::lock_guard<std::mutex> held(g_viewLock);
    RadiationView now = g_view;
    for (const FormRef& global : g_config.rads) {
        const float* slot = now.on && Hooks().globalSlot ? Hooks().globalSlot(global.plugin, global.formId) : nullptr;
        if (slot) now.rads = std::max(0.0f, now.rads + *slot - g_view.rads);
    }
    return now;
}

void StartRadiation(SKSEMessagingInterface* messaging) {
    if (!StartMainThreadTick(kTickMs, Tick)) Log("radiation: no task interface, radiation is off");
    if (!InstallRadiationBursts(messaging)) Log("radiation: no mod events, explosions leave no radiation");
}

}  // namespace tesruntime::mw
