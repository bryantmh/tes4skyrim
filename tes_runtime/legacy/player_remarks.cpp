#include "player_remarks.h"

#include <windows.h>

#include <cstdint>
#include <cstdlib>
#include <cstring>
#include <mutex>
#include <string>
#include <unordered_map>
#include <utility>
#include <vector>

#include "addresses.h"
#include "engine.h"
#include "hit_hook.h"
#include "hook.h"
#include "ids.h"
#include "inventory_use.h"
#include "json.h"
#include "log.h"
#include "mod_event.h"
#include "movie.h"
#include "player_sound.h"
#include "redguard_rope_prompt.h"
#include "ref_handle.h"
#include "settings.h"

namespace tesruntime {

namespace {

using Lines = std::vector<Recording>;
using RefFormFn = void* (*)(void* vm, std::uint32_t stack, void* ref);
using ActorValueFn = float (*)(void* owner, int value);
using InputFn = std::int32_t (*)(void* controls, void* const* events, void* source);

constexpr int kTickMs = 33;
// How often the setting is read again for the scripts' global, in ticks.
constexpr int kSettingTicks = 30;
constexpr unsigned kBetweenMs = 250;
// How long a book clicked in the inventory may take to open.
constexpr unsigned kOpeningMs = 2000;
constexpr std::uint8_t kFormTypeBook = 0x1b;
constexpr std::uint32_t kLocalMask = 0x00ffffff;
constexpr std::size_t kOffGlobalValue = 0x34;
constexpr const char* kBookMenuName = "Book Menu";
constexpr const char* kExamineEvent = "RGExamine";
constexpr const char* kZoomControl = "Item Zoom";
constexpr const char* kSkyrimForm = "Skyrim:";
constexpr const char* kBlocked = "blocked";
// A ButtonEvent (ids::kInputEventSource).
constexpr std::size_t kOffEventType = 0xc, kOffEventNext = 0x10, kOffUserEvent = 0x18;
// COMBAT.INI: a search for a taunt ends at each match one time in four; a parry is answered one time in
// 129 - attr_chatty (125 for Cyrus).
constexpr int kStopOneIn = 4;
constexpr int kParryOneIn = 4;

// What one game's plugin gives its hero to say, by runtime FormID.
struct Hero {
    std::uint32_t plugin = 0;  // the top byte of its forms
    void* silent = nullptr;    // the global its scripts read: 1 with the setting off
    std::unordered_map<std::uint32_t, Lines> items;
    std::unordered_map<int, Lines> shown;
    std::unordered_map<std::string, Lines> taunts;
    std::unordered_map<std::uint32_t, bool> peaceful;  // each person he does not strike: a woman
};

// Where the running lines were asked for: they end with it.
enum class Place { World, Inventory, Book };

// The lines being said, one after another. Main thread only.
struct Speech {
    SoundHandle sound;
    Lines lines;
    std::size_t next = 0;
    ULONGLONG ends = 0;
    Place place = Place::World;
    bool opened = false;
    bool on = false;
};

// What other threads saw happen since the last tick.
struct Seen {
    std::vector<const char*> taunts;
    std::vector<int> shown;
};

std::vector<Hero> g_heroes;
Speech g_speech;
RefFormFn g_parentCell = nullptr;
RefFormFn g_race = nullptr;
void** g_player = nullptr;
InputFn g_input = nullptr;
bool g_ready = false;
bool g_zoomed = false;
int g_tick = 0;
std::mutex g_lock;
Seen g_seen;

std::uint32_t IdOf(void* form) { return form ? At<std::uint32_t>(form, kFormID) : 0; }

void Hush() {
    if (!g_speech.on) return;
    StopRecording(&g_speech.sound);
    g_speech.on = false;
}

void Say(const Lines& lines, Place place) {
    Hush();
    g_speech = {};
    g_speech.lines = lines;
    g_speech.place = place;
    g_speech.on = !lines.empty();
    g_speech.ends = GetTickCount64() + (place == Place::Book ? kOpeningMs : 0);
}

// The hero whose game the player is in and whose body he has, or null.
const Hero* HeroHere() {
    void* player = g_player ? *g_player : nullptr;
    void* cell = player && g_parentCell ? g_parentCell(g_api.vm, 0, player) : nullptr;
    if (!cell) return nullptr;
    const std::uint32_t race = g_race ? IdOf(g_race(g_api.vm, 0, player)) : 0;
    for (const Hero& hero : g_heroes) {
        if ((IdOf(cell) & ~kLocalMask) == hero.plugin && (race & ~kLocalMask) != hero.plugin) return &hero;
    }
    return nullptr;
}

// The lines of an item; a Skyrim form's only in the game that uses it.
const Lines* ItemLines(void* item) {
    const std::uint32_t id = IdOf(item);
    const Hero* here = HeroHere();
    for (const Hero& hero : g_heroes) {
        const auto found = hero.items.find(id);
        if (found != hero.items.end() && ((id & ~kLocalMask) == hero.plugin || here == &hero)) return &found->second;
    }
    return nullptr;
}

bool Speaks() { return g_ready && !g_heroes.empty() && SettingValue(kPlayerVoice); }

// ------------------------------------------------------------ what happens ----

// One press takes the highlighted item up close, the next puts it back.
void Zoomed() {
    void* item = HighlightedItem();
    if (!item) return;
    g_zoomed = !g_zoomed;
    if (!g_zoomed) {
        Hush();
        return;
    }
    const Lines* lines = Speaks() ? ItemLines(item) : nullptr;
    if (lines) Say(*lines, Place::Inventory);
}

bool OnClick(void* form) {
    if (At<std::uint8_t>(form, kFormType) != kFormTypeBook) return false;
    const Lines* lines = Speaks() ? ItemLines(form) : nullptr;
    if (lines) Say(*lines, Place::Book);
    return false;
}

std::int32_t InputHook(void* controls, void* const* events, void* source) {
    const std::int32_t result = g_input(controls, events, source);
    for (void* event = events ? *events : nullptr; event; event = At<void*>(event, kOffEventNext)) {
        if (At<std::uint32_t>(event, kOffEventType) != 0) continue;
        const char* control = At<const char*>(event, kOffUserEvent);
        if (!control || _stricmp(control, kZoomControl) != 0) continue;
        const std::size_t value = redguard::ButtonValueOffset();
        if (At<float>(event, value) > 0.0f && At<float>(event, value + sizeof(float)) == 0.0f) Zoomed();
    }
    return result;
}

void Saw(const char* moment) {
    std::lock_guard<std::mutex> hold(g_lock);
    g_seen.taunts.push_back(moment);
}

float HealthOf(void* actor) {
    void* owner = static_cast<char*>(actor) + ActorField(kActorValueOwner);
    return VCall<ActorValueFn>(owner, 1)(owner, kActorValueHealth);
}

void PlayerHit(void* player, void* hitData) {
    const float damage = At<float>(hitData, kHitTotalDamage);
    if (At<float>(hitData, kHitBlocked) > 0.0f) {
        if (std::rand() % kParryOneIn == 0) Saw(kBlocked);
    } else if (damage > 0.0f) {
        Saw(HealthOf(player) <= damage ? "dying" : "hurt");
    }
}

void OnHit(void* actor, void* hitData) {
    void* player = g_player ? *g_player : nullptr;
    if (!player || g_heroes.empty()) return;
    if (actor == player) {
        PlayerHit(player, hitData);
        return;
    }
    const std::uint32_t base = IdOf(At<void*>(actor, ids::kOffRefBaseForm));
    for (const Hero& hero : g_heroes) {
        const auto found = hero.peaceful.find(base);
        if (found == hero.peaceful.end()) continue;
        void* attacker = RefFromHandle(At<std::uint32_t>(hitData, kHitAggressor));
        if (attacker == player) Saw(found->second ? "unarmedWoman" : "unarmedMan");
        if (attacker) ReleaseRef(attacker);
    }
}

class ExamineSink : public ModEventSink {
public:
    int ReceiveEvent(const ModEvent* event, void*) override {
        if (!event || !event->eventName || _stricmp(event->eventName, kExamineEvent) != 0) return 0;
        std::lock_guard<std::mutex> hold(g_lock);
        g_seen.shown.push_back(static_cast<int>(event->numArg));
        return 0;
    }
};
ExamineSink g_sink;

// ---------------------------------------------------------------- the tick ----

// One of a moment's lines: any for a parry; else all are gone through in order, and each may end the search.
const Recording* Pick(const Lines& lines, bool any) {
    if (any) return lines.empty() ? nullptr : &lines[std::rand() % lines.size()];
    const Recording* chosen = nullptr;
    for (const Recording& line : lines) {
        chosen = &line;
        if (std::rand() % kStopOneIn == 0) break;
    }
    return chosen;
}

void Answer(const Seen& seen) {
    if ((seen.taunts.empty() && seen.shown.empty()) || !Speaks()) return;
    for (const int item : seen.shown) {
        for (const Hero& hero : g_heroes) {
            const auto found = hero.shown.find(item);
            if (found != hero.shown.end()) Say(found->second, Place::World);
        }
    }
    const Hero* hero = seen.taunts.empty() || MenuIsOpen(ids::kDialogueMenuName) ? nullptr : HeroHere();
    if (!hero) return;
    const auto found = hero->taunts.find(seen.taunts.back());
    const Recording* line = found == hero->taunts.end() ? nullptr : Pick(found->second, found->first == kBlocked);
    if (line) Say({*line}, Place::World);
}

// Whether what the lines were asked for is over: the menu closed, or a conversation begun.
bool Over() {
    if (g_speech.place == Place::Inventory) return !MenuIsOpen(ids::kInventoryMenuName);
    if (g_speech.place == Place::World) return MenuIsOpen(ids::kDialogueMenuName);
    const bool open = MenuIsOpen(kBookMenuName);
    if (open && !g_speech.opened) {
        g_speech.opened = true;
        g_speech.ends = 0;
    }
    return !open && (g_speech.opened || GetTickCount64() >= g_speech.ends);
}

void Continue() {
    if (!g_speech.on) return;
    if (Over()) {
        Hush();
    } else if (GetTickCount64() >= g_speech.ends) {
        if (g_speech.next == g_speech.lines.size()) {
            g_speech.on = false;
            return;
        }
        const Recording& line = g_speech.lines[g_speech.next++];
        PlayRecording(&g_speech.sound, line, g_speech.place != Place::World);
        g_speech.ends = GetTickCount64() + line.ms + kBetweenMs;
        Log("player remark: %s (%u ms), sound %u", line.path.c_str(), line.ms, g_speech.sound.id);
    }
}

void TellScripts() {
    if (g_tick++ % kSettingTicks) return;
    const float silent = SettingValue(kPlayerVoice) ? 0.0f : 1.0f;
    for (const Hero& hero : g_heroes) At<float>(hero.silent, kOffGlobalValue) = silent;
}

void Tick() {
    Seen seen;
    {
        std::lock_guard<std::mutex> hold(g_lock);
        std::swap(seen, g_seen);
    }
    if (g_zoomed && !MenuIsOpen(ids::kInventoryMenuName)) g_zoomed = false;
    TellScripts();
    Answer(seen);
    Continue();
}

// ------------------------------------------------------------- the sidecar ----

std::uint32_t Local(const std::string& id) { return std::strtoul(id.c_str(), nullptr, 16) & kLocalMask; }

void* FormOf(const std::string& id, const std::string& plugin) {
    if (id.rfind(kSkyrimForm, 0) == 0) return FormFromFile(Local(id.substr(std::strlen(kSkyrimForm))), "Skyrim.esm");
    return FormFromFile(Local(id), plugin);
}

void ReadSidecar(const std::string& name, const Json& doc) {
    const std::string plugin = doc["source"].asString();
    const std::string silent = doc["silent"].asString();
    if (silent.empty() || !PluginLoaded(plugin)) return;
    const auto lines = [&](const Json& files) {
        Lines out;
        for (const Json& file : files.items()) {
            out.push_back(PlayerRecording(plugin, file.asString(), doc["lengths"][file.asString()].asU32()));
        }
        return out;
    };
    Hero hero;
    hero.silent = FormOf(silent, plugin);
    if (!hero.silent) return;
    hero.plugin = IdOf(hero.silent) & ~kLocalMask;
    for (const auto& [id, files] : doc["items"].fields()) {
        if (void* item = FormOf(id, plugin)) hero.items[IdOf(item)] = lines(files);
    }
    for (const auto& [index, files] : doc["shown"].fields()) hero.shown[std::atoi(index.c_str())] = lines(files);
    for (const auto& [moment, files] : doc["taunts"].fields()) hero.taunts[moment] = lines(files);
    for (const auto& [id, woman] : doc["peaceful"].fields()) {
        if (void* person = FormOf(id, plugin)) hero.peaceful[IdOf(person)] = woman.asBool();
    }
    Log("player remarks: %zu item(s), %zu moment(s), %zu peaceful of %s", hero.items.size(), hero.taunts.size(),
        hero.peaceful.size(), name.c_str());
    g_heroes.push_back(std::move(hero));
}

template <typename T>
bool Bind(T& slot, const char* name, std::uint64_t id) {
    slot = reinterpret_cast<T>(Resolve(name, id, nullptr));
    return slot != nullptr;
}

// The menus' own input handler: it is handed each control by name, a remapped or gamepad one included.
bool HookZoom() {
    void** vtable = reinterpret_cast<void**>(VtableNamed(".?AVMenuControls@@"));
    if (!vtable) return false;
    g_input = reinterpret_cast<InputFn>(vtable[ids::kProcessEventSlot]);
    return PatchVtableSlot(vtable, ids::kProcessEventSlot, reinterpret_cast<void*>(&InputHook), "MenuControls input");
}

}  // namespace

void InstallRemarks(SKSEMessagingInterface* messaging, bool sound) {
    bool ok = sound && messaging && Bind(g_player, "PlayerCharacter singleton", ids::kPlayerSingleton);
    ok = Bind(g_parentCell, "ObjectReference.GetParentCell", ids::kRefGetParentCell) && ok;
    ok = Bind(g_race, "Actor.GetRace", ids::kActorGetRace) && ok;
    g_ready = ok && InstallHitHook() && OnInventoryUse(OnClick) && HookZoom() &&
              AddModEventSink(messaging, &g_sink, "player remarks");
    if (g_ready) ListenForHits(OnHit);
    Log("player remarks: %s", g_ready ? "hooked" : "NOT installed -- the player's remarks stay silent");
}

bool HeroIsHimself(std::uint32_t plugin) {
    const Hero* hero = HeroHere();
    return hero && hero->plugin == plugin;
}

void HushRemarks() { Hush(); }

void LoadRemarks() {
    ForEachSidecar("playervoice.json", ReadSidecar);
    if (!g_heroes.empty() && !StartMainThreadTick(kTickMs, Tick)) Log("player remarks: no task interface");
}

}  // namespace tesruntime
