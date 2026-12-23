// Traps: a TES3 reference names a spell that is cast at whoever opens it, and a
// probe swung at the object under the crosshair may take it off. The rules are
// OpenMW's (mwclass/door.cpp, actiontrap.cpp, mwmechanics/security.cpp).
// See: docs/commentary/morrowind_runtime.md#traps

#include "traps.h"

#include <atomic>
#include <cstdint>
#include <cstdio>
#include <random>
#include <string>
#include <vector>

#include "activation.h"
#include "actor_stats.h"
#include "addresses.h"
#include "engine.h"
#include "game_calls_internal.h"
#include "hook.h"
#include "ids.h"
#include "log.h"
#include "main_thread.h"
#include "menu.h"
#include "mod_event.h"
#include "scope.h"
#include "script_tables.h"

namespace tesruntime::mw {

namespace {

using gamecalls::Form;
using gamecalls::PlayerRef;

// What the state store keeps: 1 for each trap gone, by its row's own
// `Plugin|local id`, and the uses spent off the open probe of each type.
constexpr const char* kGoneOwner = "trap|gone";
constexpr const char* kSpentOwner = "probe|spent";

// TES3's Security skill and its disarm use value, and Skyrim's skill for it.
constexpr int kSecurity = 18;
constexpr int kUseDisarm = 0;
constexpr const char* kSecurityValue = "Lockpicking";
constexpr int kAgility = 3;
constexpr int kLuck = 7;
constexpr const char* kPlayer = "player";

constexpr const char* kSoundDisarm = "Disarm Trap";
constexpr const char* kSoundFail = "Disarm Trap Fail";
constexpr const char* kLockpickingMenu = "Lockpicking Menu";

// The engine's BSString: the text, then its length and capacity.
struct EngineString {
    const char* data;
    std::uint16_t size;
    std::uint16_t capacity;
    std::uint32_t pad;
};

using ActivateTextFn = bool (*)(void* base, void* ref, EngineString* text);
using FormatFn = void* (*)(EngineString* out, const char* format, ...);
using IsOwnerFn = bool (*)(void* ref, void* actor, bool useFaction, bool requiresOwner);
using GetOwnerFn = void* (*)(void* ref);
using TrespassFn = void (*)(void* criminal, void* ref, void* owner, std::int32_t crime);
using CrosshairFn = void (*)(void* player);

ActivateTextFn g_doorText = nullptr;
ActivateTextFn g_containerText = nullptr;
FormatFn       g_format = nullptr;
IsOwnerFn      g_isOwner = nullptr;
GetOwnerFn     g_getOwner = nullptr;
TrespassFn     g_trespass = nullptr;
CrosshairFn    g_updateCrosshair = nullptr;

// The reference under the crosshair, by FormID; 0 for none.
std::atomic<std::uint32_t> g_faced{0};
// The one it lost while the attack under way was still before its swing: the
// first-person attack tilts the camera off what the player aimed at.
std::atomic<std::uint32_t> g_aimed{0};

// Actor::actorState1's attack state, drawing back; the swing itself makes it 2.
constexpr unsigned kAttackStateShift = 28;
constexpr std::uint32_t kAttackDraw = 1;

std::string TrapKey(const TrapRow& row) {
    char id[16];
    std::snprintf(id, sizeof id, "|%06X", row.ref.formId & 0x00FFFFFF);
    return row.ref.plugin + id;
}

// The trap still on `ref`, or null. The last plugin loaded that rows it wins.
const TrapRow* TrapOn(void* ref) {
    const std::uint32_t id = FormIdOf(ref);
    if (!id || !IsMorrowindForm(id)) return nullptr;
    const std::vector<TrapRow>* rows = TrapRows(id & 0x00FFFFFF);
    if (!rows) return nullptr;
    for (auto row = rows->rbegin(); row != rows->rend(); ++row) {
        if (Form(&row->ref) != ref) continue;
        return State().Var(kGoneOwner, TrapKey(*row)) == 0.0f ? &*row : nullptr;
    }
    return nullptr;
}

// The HUD words the object under the crosshair only when that object changes, so it is told to word it again.
void RewordCrosshair() {
    if (g_updateCrosshair) PostToMainThread([] { g_updateCrosshair(PlayerRef()); });
}

void RemoveTrap(const TrapRow& row) {
    State().SetVar(kGoneOwner, TrapKey(row), 1.0f);
    RewordCrosshair();
}

// Played at the player, who is within reach of the object.
void PlayTrapSound(const char* sound) {
    if (Hooks().playSound) Hooks().playSound("", sound, false, 1.0f);
}

// `ref`'s own lock while locked, else null: TES3 locks each door alone.
void* OwnLock(void* ref) {
    void* extra = gamecalls::ExtraOfType(ref, ids::kExtraLock);
    void* lock = extra ? At<void*>(extra, ids::kOffExtraLockData) : nullptr;
    return lock && (At<std::uint8_t>(lock, ids::kOffLockFlags) & ids::kLockLocked) ? lock : nullptr;
}

bool PlayerCarries(void* form) {
    bool found = false;
    gamecalls::ForEachCarried(PlayerRef(), [&](void* carried) { found = found || carried == form; });
    return found;
}

void Spring(const TrapRow& row, void* ref, void* actor) {
    const LayerScope scope(row.layer);
    const SpellDef* def = FindSpell(row.spell);
    void* spell = def ? Form(&def->form) : nullptr;
    RemoveTrap(row);
    PlayTrapSound(kSoundFail);
    Log("trap: %08X springs '%s'%s", FormIdOf(ref), row.spell.c_str(), spell ? "" : " -- NO SUCH SPELL");
    if (spell) gamecalls::CastForm(spell, ref, actor);
}

// OpenMW's `unlockAttempted`: tampering with an owned object is a trespass,
// raised with the arguments Skyrim's own lockpicking menu passes.
void ReportTampering(void* ref) {
    void* player = PlayerRef();
    if (!g_isOwner || !g_getOwner || !g_trespass || g_isOwner(ref, player, true, false)) return;
    void* owner = g_getOwner(ref);
    if (!owner) return;
    Log("trap: tampering with %08X, owned by %08X", FormIdOf(ref), FormIdOf(owner));
    g_trespass(player, ref, owner, -1);
}

// OpenMW's `probeTrap` chance, out of 100.
float DisarmChance(const TrapRow& row, const ProbeRow& probe) {
    const float stamina = Hooks().statPercent ? Hooks().statPercent(kPlayer, "Stamina") : 1.0f;
    const float fatigue = GmstNumber("fFatigueBase", 1.25f) - GmstNumber("fFatigueMult", 0.5f) * (1.0f - stamina);
    const float skill = 0.2f * ActorAttribute(kPlayer, kAgility) + 0.1f * ActorAttribute(kPlayer, kLuck) +
                        ActorSkill(kPlayer, kSecurity) + GmstNumber("fTrapCostMult", 0.0f) * row.cost;
    return skill * probe.quality * fatigue;
}

int Roll() {
    static std::mt19937 engine{std::random_device{}()};
    return std::uniform_int_distribution<int>(0, 99)(engine);
}

// Spends one use of the open probe; the last one takes it from the pack.
void SpendUse(const ProbeRow& probe) {
    const int spent = static_cast<int>(State().Var(kSpentOwner, probe.id)) + 1;
    const bool worn = spent >= probe.uses;
    State().SetVar(kSpentOwner, probe.id, worn ? 0.0f : static_cast<float>(spent));
    if (worn && Hooks().removeItem) Hooks().removeItem(kPlayer, probe.id, 1);
    Log("trap: '%s' has %d use(s) left%s", probe.id.c_str(), probe.uses - spent, worn ? " -- used up" : "");
}

void ProbeTrap(const ProbeRow& probe, void* ref) {
    const TrapRow* row = TrapOn(ref);
    if (!row) return;
    ReportTampering(ref);
    const float chance = DisarmChance(*row, probe);
    const int roll = Roll();
    const bool disarmed = chance > 0.0f && roll <= chance;
    Log("trap: '%s' on %08X, chance %.1f, rolled %d -> %s", probe.id.c_str(), FormIdOf(ref), chance, roll,
        disarmed ? "disarmed" : "failed");
    if (disarmed) {
        RemoveTrap(*row);
        const SkillDef* skill = FindSkill(kSecurity);
        if (skill && Hooks().advanceSkill) Hooks().advanceSkill(kSecurityValue, skill->use[kUseDisarm]);
        gamecalls::Notify(GmstText("sTrapSuccess", "Trap disarmed!"));
    } else {
        gamecalls::Notify(chance > 0.0f ? GmstText("sTrapFail", "Disarm trap failed.")
                                        : GmstText("sTrapImpossible", "Trap too complex"));
    }
    PlayTrapSound(disarmed ? kSoundDisarm : kSoundFail);
    SpendUse(probe);
}

const ProbeRow* ProbeOf(void* weapon) {
    if (!weapon || !IsMorrowindForm(FormIdOf(weapon))) return nullptr;
    for (const ProbeRow& row : ProbeRows()) {
        if (Form(&row.form) == weapon) return &row;
    }
    return nullptr;
}

// SKSE's own events, as its PapyrusEvents.h lays them out.
struct ActionEvent {
    std::uint32_t type;
    void* actor;
    void* source;
    std::uint32_t slot;
};
constexpr std::uint32_t kWeaponSwing = 0;
struct CrosshairEvent {
    void* ref;
};

class SwingSink {
public:
    virtual ~SwingSink() = default;
    // The swing arrives inside the animation's own update, so the roll is posted.
    virtual int ReceiveEvent(const ActionEvent* event, void*) {
        if (!event || event->type != kWeaponSwing || event->actor != PlayerRef()) return 0;
        const ProbeRow* probe = ProbeOf(event->source);
        const std::uint32_t aimed = g_aimed.exchange(0);
        const std::uint32_t faced = g_faced ? g_faced.load() : aimed;
        if (!probe || !faced) return 0;
        PostToMainThread([probe, faced]() {
            void* ref = gamecalls::RefByRuntimeId(faced);
            if (ref) ProbeTrap(*probe, ref);
        });
        return 0;
    }
};

std::uint32_t AttackState() {
    void* player = PlayerRef();
    return player ? At<std::uint32_t>(player, ActorField(ids::kOffActorState1)) >> kAttackStateShift : 0;
}

class CrosshairSink {
public:
    virtual ~CrosshairSink() = default;
    virtual int ReceiveEvent(const CrosshairEvent* event, void*) {
        const std::uint32_t faced = event ? FormIdOf(event->ref) : 0;
        const std::uint32_t lost = g_faced.exchange(faced);
        const std::uint32_t attack = AttackState();
        g_aimed = !faced && attack == kAttackDraw ? lost : 0;
        return 0;
    }
};

SwingSink g_swingSink;
CrosshairSink g_crosshairSink;

// Appends Morrowind's Trapped line to what the engine wrote, below the name
// and, on a locked object, Skyrim's lock level.
void AddTrappedLine(void* ref, EngineString* text) {
    if (!ref || !text || !g_format || !TrapOn(ref)) return;
    const std::string shown = text->data ? text->data : "";
    g_format(text, "%s\n%s", shown.c_str(), GmstText("sTrapped", "Trapped").c_str());
}

bool DoorTextHook(void* base, void* ref, EngineString* text) {
    const bool shown = g_doorText(base, ref, text);
    AddTrappedLine(ref, text);
    return shown;
}

bool ContainerTextHook(void* base, void* ref, EngineString* text) {
    const bool shown = g_containerText(base, ref, text);
    AddTrappedLine(ref, text);
    return shown;
}

ActivateTextFn SwapText(const char* name, std::uint64_t vtable, std::uint64_t expected, ActivateTextFn hook) {
    return reinterpret_cast<ActivateTextFn>(
        SwapVtableSlot(name, Resolve(name, vtable, nullptr), ids::kActivateTextSlot, Resolve(name, expected, nullptr),
                       reinterpret_cast<void*>(hook)));
}

}  // namespace

bool TrapTakesActivation(void* ref, void* activator) {
    const TrapRow* row = activator && activator == PlayerRef() ? TrapOn(ref) : nullptr;
    if (!row) return false;
    if (void* lock = OwnLock(ref)) {
        void* key = At<void*>(lock, ids::kOffLockKey);
        if (!key || !PlayerCarries(key)) return false;
        RemoveTrap(*row);
        PlayTrapSound(kSoundDisarm);
        Log("trap: the key to %08X disarms it", FormIdOf(ref));
        return false;
    }
    // Skyrim opens what the player just picked by itself; TES3 only unlocks it.
    if (EngineMenuOpen(kLockpickingMenu)) {
        RewordCrosshair();
        Log("trap: %08X was picked and stays shut, still trapped", FormIdOf(ref));
        return true;
    }
    Spring(*row, ref, activator);
    return true;
}

bool InstallTraps(SKSEMessagingInterface* messaging) {
    if (!TrapCount()) return false;
    g_format = reinterpret_cast<FormatFn>(Resolve("BSString::Format", ids::kStringFormat, nullptr));
    g_isOwner = reinterpret_cast<IsOwnerFn>(Resolve("TESObjectREFR::IsAnOwner", ids::kRefIsAnOwner, nullptr));
    g_getOwner = reinterpret_cast<GetOwnerFn>(Resolve("TESObjectREFR::GetOwner", ids::kRefGetOwner, nullptr));
    g_trespass = reinterpret_cast<TrespassFn>(Resolve("Actor::TrespassAlarm", ids::kTrespassAlarm, nullptr));
    g_updateCrosshair =
        reinterpret_cast<CrosshairFn>(Resolve("PlayerCharacter::UpdateCrosshairs", ids::kUpdateCrosshairs, nullptr));
    g_doorText = SwapText("TESObjectDOOR::GetActivateText", ids::kDoorVtable, ids::kDoorActivateText, DoorTextHook);
    g_containerText = SwapText("TESObjectCONT::GetActivateText", ids::kContainerVtable,
                               ids::kContainerActivateText, ContainerTextHook);
    const bool faced = AddSkseEventSink(messaging, SKSEMessagingInterface::kDispatcher_CrosshairEvent,
                                        &g_crosshairSink, "trap");
    const bool swung = AddSkseEventSink(messaging, SKSEMessagingInterface::kDispatcher_ActionEvent, &g_swingSink,
                                        "trap");
    Log("trap: %zu trapped reference(s), %zu probe(s); swing %d, crosshair %d, label %d/%d", TrapCount(),
        ProbeRows().size(), swung, faced, g_doorText != nullptr, g_containerText != nullptr);
    return faced && swung && g_doorText && g_containerText;
}

}  // namespace tesruntime::mw
