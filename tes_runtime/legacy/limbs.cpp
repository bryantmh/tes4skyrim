#include "limbs.h"

#include <algorithm>
#include <atomic>
#include <cstdint>
#include <cstdlib>
#include <map>
#include <mutex>
#include <random>
#include <set>
#include <utility>
#include <vector>

#include "addresses.h"
#include "engine.h"
#include "game_calls_internal.h"
#include "hook.h"
#include "ids.h"
#include "json.h"
#include "log.h"
#include "main_thread.h"
#include "peers.h"
#include "perk_powers.h"
#include "settings.h"

namespace tesruntime::limbs {

namespace {

namespace ids = mw::ids;
using namespace mw::gamecalls;
using mw::DisplayName;
using mw::FormIdOf;
using mw::PapyrusVm;
using mw::PostToMainThread;

constexpr float kWhole = 100.0f;
constexpr int kLimbs = kBrain - kHead + 1;
// Skyrim's number for Fallout's limb 25, Perception Condition; the other six follow in the same order.
constexpr int kSkyrimHead = 46;
constexpr int kAggression = 0, kHealth = 24, kSpeedMult = 30;
constexpr float kFrenzied = 3.0f;

// ActorValueOwner's virtuals: GetActorValue(av), GetPermanentActorValue(av), SetBaseActorValue(av, value) and
// RestoreActorValue(modifier, av, by).
constexpr std::size_t kVtValue = 1, kVtPermanent = 2, kVtSetBase = 4, kVtRestore = 6;
constexpr int kDamageModifier = 2;
using ValueFn = float (*)(void* owner, int av);
using SetBaseFn = void (*)(void* owner, int av, float value);
using RestoreFn = void (*)(void* owner, int modifier, int av, float by);
// What every healing and damage goes through, the virtual included.
using ActorRestoreFn = void (*)(void* actor, int modifier, int av, float by, void* source);

// FalloutNV.exe 1.4.0.525's own settings, by name (docs/commentary/tes_runtime_limbs.md#numbers).
constexpr float kPlayerShare = 0.5f;               // fCombatPlayerLimbDamageMult
constexpr float kAdamantium = 0.5f;                // what the perk Adamantium Skeleton leaves
constexpr float kArmBase = 0.2f, kArmMult = 0.8f;  // fDamageArmConditionBase, fDamageArmConditionMult
constexpr float kArm1H = 0.2f, kArms1H = 0.4f;     // the spread one and both crippled arms add to a one-handed gun
constexpr float kArm2H = 0.4f, kArms2H = 0.6f;     // and to a two-handed one
constexpr int kTorsoFlinchChance = 50;             // iCombatCrippledTorsoHitStaggerChance
constexpr int kFallChance = 50;                    // iFallLegDamageChance
constexpr float kFallShare = 0.5f;                 // fFallLegDamageMult
constexpr float kConcussionSeconds = 40.0f;        // fConcussionTimer

// The converter's index of the effects that raise IgnoreCrippledLimbs (magic_falloutnv.py).
constexpr int kIgnoreEffect = 1002;

// LegacyRuntime.esp's limb spells (tools/release/limb_records.py).
constexpr const char* kPlugin = "LegacyRuntime.esp";
constexpr std::uint32_t kSlowedSpell = 0xC01, kConcussionSpell = 0xC03, kConcussedScreen = 0xC05;

constexpr int kTickMs = 250;
constexpr float kLongestStep = 1.0f;
// TESObjectWEAP's animation types: bare hands, then four one-handed and two two-handed melee kinds.
constexpr std::uint8_t kFists = 0, kLastOneHanded = 4, kLastMelee = 6;
constexpr std::size_t kOffRefBase = 0x40;
// The reference's IAnimationGraphManagerHolder and its GetGraphVariableBool, as anim_playing.cpp has them.
constexpr std::size_t kOffGraphHolder = 0x38, kSlotGetGraphBool = 18;
// How long after its use or cast a healing still counts as the player's: a Stimpak heals over a second.
constexpr std::uint32_t kMedicineMs = 2000;
// Every limb's share of a healing when no limb is chosen (fMagicVACNoPartTargetedMult).
constexpr float kNoLimbShare = 0.1f;
// TESNPC's flags, and Essential among them.
constexpr std::size_t kOffNpcFlags = 0x38;
constexpr std::uint32_t kEssential = 0x2;

constexpr const char* kNames[kLimbs] = {"Head",     "Torso",     "Left arm", "Right arm",
                                        "Left leg", "Right leg", "Combat inhibitor"};

using SpellFn = bool (*)(void* vm, std::uint32_t stack, void* actor, void* spell);
using AddSpellFn = bool (*)(void* vm, std::uint32_t stack, void* actor, void* spell, bool verbose);
using DropFn = void* (*)(void* vm, std::uint32_t stack, void* ref, void* form, std::int32_t count);
using FallFn = float (*)(void* actor, float distance, float share);
using ActorTestFn = bool (*)(void* actor);
using ActorFn = void (*)(void* actor);
using GodModeFn = bool (*)();
using ApplyScreenFn = void (*)(void* vm, std::uint32_t stack, void* modifier, float strength);
using GetBoolFn = bool (*)(void* holder, void* const* name, bool* out);

struct Engine {
    AddSpellFn addSpell = nullptr;
    SpellFn removeSpell = nullptr, hasSpell = nullptr;
    DropFn drop = nullptr;
    FallFn fall = nullptr;
    ActorTestFn canRun = nullptr, overloaded = nullptr;
    ActorFn dropSpeeds = nullptr, workOutSpeeds = nullptr;
    ActorRestoreFn restore = nullptr;
    GodModeFn godMode = nullptr;
    void* slowed = nullptr;
    void* concussion = nullptr;
    void* screen = nullptr;
    ApplyScreenFn applyScreen = nullptr;
};

Engine g_engine;
std::atomic<bool> g_on{false};
// [Limbs] Notices: whether the HUD tells of a crippled limb.
std::atomic<bool> g_notices{true};
// An actor as the last tick left it: a bit per crippled limb, whether it holds the slowing ability (-1: unknown), and
// the speed its movement was last worked out from (0: never slowed here).
struct Known {
    int crippled = 0;
    int slowed = -1;
    float speed = 0.0f;
};
std::map<std::uint32_t, Known> g_known;  // game thread
std::mutex g_lock;
// Who feels no crippled limb now, for the hits' threads: the effect list is the game thread's alone.
std::set<std::uint32_t> g_ignoring;
// Who has two crippled legs and feels them, for the engine's movement threads.
std::set<std::uint32_t> g_lame;
// The limbs the player's hits have just crippled, by actor and limb, until the tick tells of them.
std::set<std::pair<std::uint32_t, int>> g_byPlayer;
std::string g_soundFile;
std::uint32_t g_soundLocal = 0;
// Until when (game ms) healing is the player's own doing: an item used or a spell cast, not a script's or an ability's.
std::atomic<std::uint32_t> g_medicineUntil{0};
// Whether that medicine leaves the limbs' tenth to us: a Stimpak brings its own effect for it.
std::atomic<bool> g_medicineShares{true};
float g_sinceConcussion = 0.0f;
std::uint32_t g_lastMs = 0;

std::uint32_t GameMs() {
    const auto clock = PeerCalls().gameMs;
    return clock ? clock() : 0;
}

bool IsLimb(int limb) { return limb >= kHead && limb <= kBrain; }

int ValueOf(int limb) { return limb - kHead + kSkyrimHead; }

void* OwnerOf(void* actor) { return static_cast<char*>(actor) + ActorField(kActorValueOwner); }

template <typename Fn>
Fn Virtual(void* owner, std::size_t slot) {
    return reinterpret_cast<Fn>((*reinterpret_cast<void***>(owner))[slot]);
}

bool Chance(int percent) {
    static std::mutex lock;
    static std::minstd_rand engine(std::random_device{}());
    std::lock_guard<std::mutex> held(lock);
    return std::uniform_int_distribution<int>(0, 99)(engine) < percent;
}

// Moves a limb's condition by `points`, never past whole or crippled.
void Move(void* actor, int limb, float points) {
    const float now = Condition(actor, limb);
    const float by = std::clamp(points, -std::max(now, 0.0f), std::max(kWhole - now, 0.0f));
    void* owner = OwnerOf(actor);
    if (by != 0.0f) Virtual<RestoreFn>(owner, kVtRestore)(owner, kDamageModifier, ValueOf(limb), by);
}

// What of `points` a limb of the actor's loses: the player's half, and half of that with Adamantium Skeleton.
float Taken(void* actor, float points) {
    if (actor != PlayerRef()) return points;
    return points * kPlayerShare * (mw::PlayerHasPower(mw::PerkPower::AdamantiumSkeleton) ? kAdamantium : 1.0f);
}

void HealAll(void* actor) {
    for (int limb = kHead; limb <= kBrain; ++limb) Move(actor, limb, kWhole);
}

void HealPlayer() {
    if (void* player = PlayerRef()) HealAll(player);
}

bool Crippled(void* actor, int limb) { return Condition(actor, limb) <= 0.0f; }

// Nothing hurts the player's limbs while they are off or the player is in god mode.
bool Spared(void* actor) {
    return actor == PlayerRef() && (!g_on || (g_engine.godMode && g_engine.godMode()));
}

bool Ignores(void* actor) {
    std::lock_guard<std::mutex> held(g_lock);
    return g_ignoring.count(FormIdOf(actor)) != 0;
}

// ------------------------------------------------------------ when it cripples ----

// An NPC whose weapon arm goes lets the weapon fall, unless it is essential (Actor::HitMe).
void Disarm(void* actor, void* base, int limb) {
    void* weapon = EquippedWeapon(actor, false);
    if (!weapon || !base || !g_engine.drop || (At<std::uint32_t>(base, kOffNpcFlags) & kEssential)) return;
    const std::uint8_t type = At<std::uint8_t>(weapon, ids::kOffWeaponType);
    if (type == kFists || (limb == kLeftArm && type <= kLastOneHanded)) return;
    g_engine.drop(PapyrusVm(), 0, actor, weapon, 1);
}

// A limb has just gone to 0 (Actor::ConditionModifiedCallback, the end of Actor::HitMe). Game thread.
void OnCrippled(void* actor, int limb) {
    bool byPlayer = false;
    {
        std::lock_guard<std::mutex> held(g_lock);
        byPlayer = g_byPlayer.erase({FormIdOf(actor), limb}) != 0;
    }
    const std::string what = std::string(kNames[limb - kHead]) + " crippled";
    Log("limbs: %08X: %s%s", FormIdOf(actor), what.c_str(), byPlayer ? " by the player" : "");
    if (actor == PlayerRef()) {
        if (g_notices) Notify(what);
        return;
    }
    void* base = At<void*>(actor, kOffRefBase);
    if (byPlayer && g_notices) Notify(std::string(DisplayName(base)) + ": " + what);
    if (limb == kLeftArm || limb == kRightArm) Disarm(actor, base, limb);
    if (limb == kBrain) Virtual<SetBaseFn>(OwnerOf(actor), kVtSetBase)(OwnerOf(actor), kAggression, kFrenzied);
}

// ------------------------------------------------------------------ the hooks ----

// What a fall costs the player's health costs each leg half as much, half the time (Actor::Move's landing).
float FallHook(void* actor, float distance, float share) {
    const float damage = g_engine.fall(actor, distance, share);
    if (damage <= 0.0f || actor != PlayerRef() || !g_on) return damage;
    for (const int leg : {kLeftLeg, kRightLeg}) {
        if (Chance(kFallChance)) Damage(actor, leg, damage * kFallShare / kPlayerShare, nullptr);
    }
    return damage;
}

bool Lame(void* actor) {
    std::lock_guard<std::mutex> held(g_lock);
    return actor && g_lame.count(FormIdOf(actor)) != 0;
}

// Two crippled legs prevent running (Actor::CalculateCachedConditionPreventsRun): the engine then gives an actor its
// walking speeds for its running ones, as it does an overloaded player.
bool CanRunHook(void* actor) { return !Lame(actor) && g_engine.canRun(actor); }

bool OverloadedHook(void* actor) { return Lame(actor) || g_engine.overloaded(actor); }

float MissingHealth(void* actor) {
    void* owner = OwnerOf(actor);
    return std::max(Virtual<ValueFn>(owner, kVtPermanent)(owner, kHealth) - Virtual<ValueFn>(owner, kVtValue)(owner, kHealth),
                    0.0f);
}

// `points` in even shares to the limbs that miss any; what one cannot take goes round again.
void ShareAmongHurt(void* actor, float points) {
    std::vector<int> hurt;
    for (int limb = kHead; limb <= kBrain; ++limb) {
        if (Condition(actor, limb) < kWhole) hurt.push_back(limb);
    }
    std::sort(hurt.begin(), hurt.end(), [&](int a, int b) { return Condition(actor, a) > Condition(actor, b); });
    for (std::size_t i = 0; i < hurt.size(); ++i) {
        const float given = std::min(points / (hurt.size() - i), kWhole - Condition(actor, hurt[i]));
        Move(actor, hurt[i], given);
        points -= given;
    }
}

// The player's own medicine or spell mends limbs as a Stimpak with no limb chosen does: a tenth of the health it gives
// to each. What it heals past full health, wasted otherwise, goes to the hurt limbs. A canteen that sips by itself mends
// none.
void MendWith(void* actor, float by) {
    const float toHealth = std::min(by, MissingHealth(actor));
    if (g_medicineShares) {
        for (int limb = kHead; limb <= kBrain; ++limb) Move(actor, limb, toHealth * kNoLimbShare);
    }
    ShareAmongHurt(actor, by - toHealth);
}

void RestoreHook(void* actor, int modifier, int av, float by, void* source) {
    if (av == kHealth && by > 0.0f && modifier == kDamageModifier && g_on && actor == PlayerRef() &&
        GameMs() < g_medicineUntil) {
        MendWith(actor, by);
    }
    g_engine.restore(actor, modifier, av, by, source);
}

void HookHealing() {
    const std::uintptr_t restore = Resolve("Actor::RestoreActorValue", ids::kActorRestoreModifier, nullptr);
    g_engine.restore = reinterpret_cast<ActorRestoreFn>(restore);
    if (!restore || PatchAllCalls(restore, reinterpret_cast<void*>(&RestoreHook), "healing") <= 0) {
        Log("limbs: healing not hooked; at full health it mends no limb");
    }
}

void HookFalls() {
    const std::uintptr_t fall = Resolve("Actor fall damage", ids::kActorFallDamage, nullptr);
    g_engine.fall = reinterpret_cast<FallFn>(fall);
    if (!fall || PatchAllCalls(fall, reinterpret_cast<void*>(&FallHook), "fall damage") <= 0) {
        Log("limbs: falls not hooked; they hurt no leg");
    }
}

void HookRunning() {
    g_engine.dropSpeeds = reinterpret_cast<ActorFn>(Resolve("Actor drop speeds", ids::kActorDropSpeeds, nullptr));
    g_engine.workOutSpeeds = reinterpret_cast<ActorFn>(Resolve("Actor work out speeds", ids::kActorWorkOutSpeeds, nullptr));
    const std::uintptr_t canRun = Resolve("Actor can run", ids::kActorCanRun, nullptr);
    g_engine.canRun = reinterpret_cast<ActorTestFn>(canRun);
    if (!canRun || PatchAllCalls(canRun, reinterpret_cast<void*>(&CanRunHook), "can run") <= 0) {
        Log("limbs: running not hooked; two crippled legs still run");
    }
    constexpr std::size_t kScan = 0x600;
    const std::uintptr_t overloaded = Resolve("Actor::IsOverEncumbered", ids::kIsOverEncumbered, nullptr);
    const std::uintptr_t sprint = Resolve("sprint check", ids::kActorCanSprint, nullptr);
    g_engine.overloaded = reinterpret_cast<ActorTestFn>(overloaded);
    const std::uintptr_t call = sprint && overloaded ? FindCallTo(sprint, kScan, overloaded) : 0;
    if (!call || !PatchCall(call, reinterpret_cast<void*>(&OverloadedHook), "sprint check")) {
        Log("limbs: sprinting not hooked; two crippled legs still sprint");
    }
}

// ------------------------------------------------------------------- the tick ----

bool CanSlow() { return g_engine.slowed && g_engine.addSpell && g_engine.removeSpell && g_engine.hasSpell; }

// Gives or takes the slowing ability, whose own conditions tell one leg from two.
void SetSlowed(void* actor, Known& known, bool slowed) {
    if (known.slowed == static_cast<int>(slowed)) return;
    known.slowed = slowed;
    if (slowed) {
        g_engine.addSpell(PapyrusVm(), 0, actor, g_engine.slowed, false);
    } else if (g_engine.hasSpell(PapyrusVm(), 0, actor, g_engine.slowed)) {
        g_engine.removeSpell(PapyrusVm(), 0, actor, g_engine.slowed);
    }
}

// The engine keeps an actor's speeds until it is told of a change, and an ability's conditions tell it of none.
void FollowSpeed(void* actor, Known& known) {
    if (known.slowed == 1 && known.speed == 0.0f) known.speed = kWhole;
    const float speed = Virtual<ValueFn>(OwnerOf(actor), kVtValue)(OwnerOf(actor), kSpeedMult);
    if (known.speed == 0.0f || known.speed == speed || !g_engine.dropSpeeds || !g_engine.workOutSpeeds) return;
    known.speed = speed;
    g_engine.dropSpeeds(actor);
    g_engine.workOutSpeeds(actor);
}

// A bit per crippled limb. A spell's or a script's damage goes past 0; a limb stops there, or no medicine would reach it.
int CrippledLimbs(void* actor) {
    int crippled = 0;
    for (int limb = kHead; limb <= kBrain; ++limb) {
        const float condition = Condition(actor, limb);
        if (condition < 0.0f) Move(actor, limb, -condition);
        if (condition <= 0.0f) crippled |= 1 << (limb - kHead);
    }
    return crippled;
}

// Tells of each limb crippled since the last tick (none at first sight), and slows a crippled leg's owner.
void TickLimbs(void* actor) {
    const int crippled = CrippledLimbs(actor);
    const auto [at, fresh] = g_known.try_emplace(FormIdOf(actor), Known{crippled});
    const int news = g_on ? crippled & ~at->second.crippled : 0;
    at->second.crippled = crippled;
    for (int i = 0; news >> i; ++i) {
        if (news >> i & 1) OnCrippled(actor, kHead + i);
    }
    constexpr int kLegs = 1 << (kLeftLeg - kHead) | 1 << (kRightLeg - kHead);
    const int legs = g_on && !Ignores(actor) ? crippled & kLegs : 0;
    {
        std::lock_guard<std::mutex> held(g_lock);
        if (legs == kLegs) g_lame.insert(FormIdOf(actor));
        else g_lame.erase(FormIdOf(actor));
    }
    if (CanSlow()) SetSlowed(actor, at->second, legs != 0);
    FollowSpeed(actor, at->second);
}

float SecondsSinceTick() {
    const std::uint32_t now = GameMs();
    const float step = g_lastMs && now > g_lastMs ? (now - g_lastMs) / 1000.0f : 0.0f;
    g_lastMs = now;
    return std::min(step, kLongestStep);
}

// ConcussionEffect::Update: every fConcussionTimer seconds, while the head is crippled and felt.
void TickConcussion(void* player) {
    g_sinceConcussion += SecondsSinceTick();
    if (g_sinceConcussion <= kConcussionSeconds) return;
    g_sinceConcussion = 0.0f;
    if (!g_on || !Crippled(player, kHead) || Ignores(player) || IsDead(player)) return;
    Log("limbs: a concussion");
    if (g_engine.concussion) CastForm(g_engine.concussion, player, player);
    if (g_engine.screen && g_engine.applyScreen) g_engine.applyScreen(PapyrusVm(), 0, g_engine.screen, 1.0f);
    if (g_soundLocal && mw::Hooks().playSoundForm) mw::Hooks().playSoundForm(g_soundFile, g_soundLocal);
}

bool Casting(void* player) {
    static const FixedString right("IsCastingRight"), left("IsCastingLeft");
    void* holder = static_cast<char*>(player) + kOffGraphHolder;
    for (const FixedString* hand : {&right, &left}) {
        bool casting = false;
        if (Virtual<GetBoolFn>(holder, kSlotGetGraphBool)(holder, &hand->ptr, &casting) && casting) return true;
    }
    return false;
}

void Tick() {
    void* player = PlayerRef();
    const auto paused = PeerCalls().gamePaused;
    if (!player || (paused && paused())) return;
    std::vector<void*> actors{player};
    ForEachHighActor([&](void* actor) {
        if (actor != player && !IsDead(actor)) actors.push_back(actor);
    });
    std::set<std::uint32_t> ignoring;
    for (void* actor : actors) {
        if (ActiveMagnitude(actor, kIgnoreEffect) > 0.0f) ignoring.insert(FormIdOf(actor));
    }
    {
        std::lock_guard<std::mutex> held(g_lock);
        g_ignoring.swap(ignoring);
    }
    for (void* actor : actors) TickLimbs(actor);
    TickConcussion(player);
    if (Casting(player)) NoteMedicine(true);
}

}  // namespace

bool Enabled() { return g_on; }

float Condition(void* actor, int limb) {
    if (!actor || !IsLimb(limb)) return kWhole;
    void* owner = OwnerOf(actor);
    return Virtual<ValueFn>(owner, kVtValue)(owner, ValueOf(limb));
}

void Damage(void* actor, int limb, float points, void* attacker) {
    if (!actor || !IsLimb(limb) || points <= 0.0f) return;
    if (Spared(actor) || Crippled(actor, limb)) return;
    Move(actor, limb, -Taken(actor, points));
    if (!attacker || attacker != PlayerRef() || !Crippled(actor, limb)) return;
    std::lock_guard<std::mutex> held(g_lock);
    g_byPlayer.insert({FormIdOf(actor), limb});
}

bool Flinches(void* actor, int limb, float points) {
    if (!g_on || !IsLimb(limb) || Spared(actor)) return false;
    const float before = Condition(actor, limb);
    if (before <= 0.0f) return limb == kTorso && Chance(kTorsoFlinchChance) && !Ignores(actor);
    return before <= Taken(actor, points) && !Ignores(actor);
}

float BlowShare(void* attacker, void* weapon) {
    const std::uint8_t type = weapon ? At<std::uint8_t>(weapon, ids::kOffWeaponType) : kFists;
    if (!g_on || !attacker || type > kLastMelee) return 1.0f;
    const float right = Crippled(attacker, kRightArm) ? 0.0f : 1.0f;
    const float left = Crippled(attacker, kLeftArm) ? 0.0f : 1.0f;
    const bool oneHanded = type != kFists && type <= kLastOneHanded;
    const float arms = oneHanded ? right : (left + right) / 2.0f;
    return arms >= 1.0f || Ignores(attacker) ? 1.0f : kArmBase + kArmMult * arms;
}

float ArmSpread(void* actor, bool twoHanded) {
    if (!g_on || !actor) return 0.0f;
    const bool left = Crippled(actor, kLeftArm), right = Crippled(actor, kRightArm);
    if ((!left && !right) || Ignores(actor)) return 0.0f;
    const float one = twoHanded ? kArm2H : (right ? kArm1H : 0.0f);
    return left && right ? (twoHanded ? kArms2H : kArms1H) : one;
}

const char* Name(int limb) { return IsLimb(limb) ? kNames[limb - kHead] : ""; }

float HealthLost(void* actor) {
    void* owner = OwnerOf(actor);
    const float whole = Virtual<ValueFn>(owner, kVtPermanent)(owner, kHealth);
    return whole > 0.0f ? MissingHealth(actor) / whole : 0.0f;
}

bool Withdrawn(void* actor) {
    // Held off while the drug itself lasts, a withdrawal's effects are inactive and not walked here.
    std::set<std::uint32_t> markers;
    for (void* effect : Withdrawals()) markers.insert(FormIdOf(effect));
    bool felt = false;
    ForEachActiveMagic(actor, [&](std::uint32_t effect, float) { felt = felt || markers.count(effect) != 0; });
    return felt;
}

void Heal(void* actor, int limb, float points) {
    if (actor && IsLimb(limb) && points > 0.0f) Move(actor, limb, points);
}

void NoteMedicine(bool shares) {
    g_medicineShares = shares;
    g_medicineUntil = GameMs() + kMedicineMs;
}

void ReadSidecar(const Json& doc) {
    const std::string sound = doc["concussion_sound"].asString();
    const std::size_t at = sound.find(':');
    if (g_soundLocal || at == std::string::npos) return;
    g_soundFile = sound.substr(0, at);
    g_soundLocal = static_cast<std::uint32_t>(std::strtoul(sound.c_str() + at + 1, nullptr, 16));
}

void Rest() {
    void* player = PlayerRef();
    if (!g_on || !player) return;
    HealAll(player);
    for (void* follower : PlayerFollowers()) HealAll(follower);
    Log("limbs: healed by sleep");
}

void Install() {
    g_engine.addSpell = Native<AddSpellFn>("Actor.AddSpell", ids::kActorAddSpell);
    g_engine.removeSpell = Native<SpellFn>("Actor.RemoveSpell", ids::kActorRemoveSpell);
    g_engine.hasSpell = Native<SpellFn>("Actor.HasSpell", ids::kActorHasSpell);
    g_engine.drop = Native<DropFn>("ObjectReference.DropObject", ids::kRefDropObject);
    g_engine.slowed = tesruntime::FormFromFile(kSlowedSpell, kPlugin);
    g_engine.concussion = tesruntime::FormFromFile(kConcussionSpell, kPlugin);
    g_engine.screen = tesruntime::FormFromFile(kConcussedScreen, kPlugin);
    g_engine.applyScreen = Native<ApplyScreenFn>("ImageSpaceModifier.Apply", ids::kImageSpaceModifierApply);
    g_engine.godMode = reinterpret_cast<GodModeFn>(Resolve("IsGodMode", ids::kIsGodMode, nullptr));
    HookFalls();
    HookRunning();
    HookHealing();
    WatchSetting(kLimbsNotices, [](int on) { g_notices = on != 0; });
    WatchSetting(kLimbsEnabled, [](int on) {
        const bool was = g_on.exchange(on != 0);
        Log("limbs: crippling %s", on ? "on" : "off");
        if (was && !on) PostToMainThread(HealPlayer);
    });
    const bool tick = StartMainThreadTick(kTickMs, Tick);
    Log("limbs: spells %s, tick %s", CanSlow() && g_engine.concussion ? "found" : "NOT found",
        tick ? "started" : "NOT started");
}

// Only beside a converted Fallout game: elsewhere these values may be another mod's.
void Loaded() {
    if (!g_on && FalloutInstalled()) PostToMainThread(HealPlayer);
}

void Forget() {
    g_known.clear();
    {
        std::lock_guard<std::mutex> held(g_lock);
        g_byPlayer.clear();
        g_lame.clear();
    }
    g_sinceConcussion = 0.0f;
    g_lastMs = 0;
}

}  // namespace tesruntime::limbs
