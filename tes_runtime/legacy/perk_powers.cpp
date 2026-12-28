#include "perk_powers.h"

#include <windows.h>

#include <algorithm>
#include <atomic>
#include <cmath>
#include <iterator>
#include <random>
#include <set>
#include <vector>

#include "activation.h"
#include "actor_stats.h"
#include "addresses.h"
#include "dialogue_state.h"
#include "engine.h"
#include "game_calls_internal.h"
#include "hit_hook.h"
#include "hook.h"
#include "ids.h"
#include "karma.h"
#include "limbs.h"
#include "log.h"
#include "main_thread.h"
#include "perk_calls.h"
#include "perk_trees.h"
#include "radiation.h"
#include "ref_handle.h"

namespace tesruntime::mw {

namespace {

constexpr int kPowers = static_cast<int>(PerkPower::Count);
// The star of each power, in the enum's order (perk_stars.py).
constexpr const char* kStars[kPowers] = {
    "splashdamage", "meltdown", "shotgunsurgeon", "adamantiumskeleton", "bloodymess", "nvdlc02homeontherange",
    "dlc03nuclearanomaly", "nvdlc04thoughtyoufordeadperk", "nvdlc04justluckyimaliveperk", "nvdlc04aintlikethatnowperk",
    "hitthedeck", "nerdrage", "nvdlc01andstayback", "handloader", "vigilantrecycler", "livinganatomy"};
std::atomic<int> g_held[kPowers];
std::atomic<bool> g_rages{false};

constexpr int kTickMs = 100;

// The perks' own numbers, as their records and scripts have them (perk_stars.py's texts give the same).
constexpr float kSplashReach = 1.25f;
constexpr float kSurgeonPoints = 10.0f;
constexpr float kAnomalyHealth = 20.0f, kAnomalyHeals = 20.0f;
constexpr ULONGLONG kAnomalyWaitMs = 10000;
constexpr float kLuckyShare = 0.25f;
constexpr float kDeckThreshold = 25.0f, kCaseChance = 2.0f;
constexpr float kRageShare = 0.2f, kRageThreshold = 15.0f;
// And Stay Back: the chance of each pellet, and New Vegas's own speed of that knockdown (its fKnockback settings, by
// the Agility of who is hit), which Skyrim's engine takes as it is.
constexpr float kStayBackChance = 0.1f;
constexpr float kKnockbackSpeed = 100.0f, kKnockbackPerAgility = 0.008f;
constexpr int kAgility = 3;

// The limbs Eye for Eye counts, as its record does: the torso is none of them.
constexpr limbs::Limb kEyeForEye[] = {limbs::kHead, limbs::kLeftArm, limbs::kRightArm, limbs::kLeftLeg, limbs::kRightLeg};

// How long the player's own nuclear blast may still reach the player.
constexpr ULONGLONG kSpareMs = 2000;

constexpr const char* kLuckyText = "It's Just Lucky You're Alive! (+4 Luck for 3 minutes)";
constexpr const char* kCampfireText = "Would you like to craft or sleep?";
constexpr const char* kCampfireInCombat = "You cannot use the campfire while in combat.";

// What the karma perks leave in the save: that each has been paid for, and the karma the first was bought with.
constexpr const char* kOwner = "perkpowers|player";
constexpr const char* kKept = "karma.kept";

// Explosion, as its constructor (0x7cf150) fills it: its reach, its light's reach, and who caused it.
constexpr std::size_t kExplosionRadius = 0xb4;
constexpr std::size_t kExplosionLightRadius = 0xb8;
constexpr std::size_t kExplosionCause = 0xf8;
// The virtual that sets a new explosion going (0x7cf9a0); VR's references have one more before it.
constexpr std::size_t kExplosionStart = 162, kExplosionStartVr = 163;

using StartFn = void (*)(void* explosion);
using HandleFn = std::uint32_t* (*)(std::uint32_t* out, void* ref);
using InCombatFn = bool (*)(void* vm, std::uint32_t stack, void* actor);
using ActivateFn = bool (*)(void* vm, std::uint32_t stack, void* ref, void* activator, bool defaultOnly);
using PushAwayFn = void (*)(void* vm, std::uint32_t stack, void* from, void* pushed, float force);

StartFn g_start = nullptr;
HandleFn g_handle = nullptr;
InCombatFn g_inCombat = nullptr;
ActivateFn g_activate = nullptr;
PushAwayFn g_pushAway = nullptr;
// Actor.RestoreActorValue(name, by).
gamecalls::SetValueFn g_restore = nullptr;

std::atomic<ULONGLONG> g_sparedUntil{0};
ULONGLONG g_anomalyReady = 0;
bool g_fighting = false;
// The campfire's bench the player was asked about, and whether the answer to craft is on its way to it.
std::uint32_t g_bench = 0;
bool g_crafting = false;

// ------------------------------------------------------------------ blasts ----

bool CausedByPlayer(void* explosion) {
    void* cause = RefFromHandle(At<std::uint32_t>(explosion, ActorField(kExplosionCause)));
    if (!cause) return false;
    ReleaseRef(cause);
    return cause == gamecalls::PlayerRef();
}

void StartHook(void* explosion) {
    void* base = explosion ? At<void*>(explosion, ids::kOffRefBase) : nullptr;
    if (base && PlayerHasPower(PerkPower::SplashDamage) && gamecalls::IsFalloutForm(FormIdOf(base)) &&
        CausedByPlayer(explosion)) {
        float& radius = At<float>(explosion, ActorField(kExplosionRadius));
        radius *= kSplashReach;
        At<float>(explosion, ActorField(kExplosionLightRadius)) *= kSplashReach;
        Log("perks: Splash Damage, %08X reaches %.0f", FormIdOf(base), radius);
    }
    g_start(explosion);
}

// Sets the first loaded game's explosion `name` off at `where`, the player's doing. Game thread.
bool Explode(void* where, const char* name) {
    const std::vector<FormRef>& forms = PerkForms(name);
    void* player = gamecalls::PlayerRef();
    for (const FormRef& ref : forms) {
        void* form = gamecalls::Form(&ref);
        if (!form || !where || !gamecalls::g_placeAtMe) continue;
        void* placed = gamecalls::g_placeAtMe(PapyrusVm(), 0, where, form, 1, false, false);
        if (placed && g_handle) g_handle(&At<std::uint32_t>(placed, ActorField(kExplosionCause)), player);
        Log("perks: %s at %08X%s", name, FormIdOf(where), placed ? "" : " NOT placed");
        return placed != nullptr;
    }
    return false;
}

bool Trains(void* weapon, CustomSkill wanted) {
    CustomSkill skill;
    return weapon && gamecalls::WeaponTrainsSkill(weapon, At<std::uint32_t>(weapon, ids::kOffWeaponSkill), &skill) &&
           skill == wanted;
}

// The weapons a `perkform.` name lists, by runtime FormID.
std::set<std::uint32_t> WeaponsNamed(const char* name) {
    std::set<std::uint32_t> ids;
    for (const FormRef& ref : PerkForms(name)) ids.insert(FormIdOf(gamecalls::Form(&ref)));
    return ids;
}

bool IsShotgun(void* weapon) {
    static const std::set<std::uint32_t> shotguns = WeaponsNamed("shotgun");
    return weapon && shotguns.count(FormIdOf(weapon));
}

// ------------------------------------------------------------------ the tick ----

// Broken Steel's script: at 20 Health or less, at most every ten seconds. There the player is healed by what the
// blast will take and 20 more; here the blast spares the player, and only the 20 are healed.
void TickAnomaly(void* player) {
    if (!PlayerHasPower(PerkPower::NuclearAnomaly)) return;
    const float health = Hooks().actorValue("player", "Health");
    const ULONGLONG now = GetTickCount64();
    if (health <= 0.0f || health > kAnomalyHealth || now < g_anomalyReady) return;
    g_anomalyReady = now + kAnomalyWaitMs;
    g_sparedUntil = now + kSpareMs;
    void* name = nullptr;
    if (g_restore && FixedString(&name, "Health")) g_restore(PapyrusVm(), 0, player, &name, kAnomalyHeals);
    ClearRads();
    Explode(player, "nuclearanomaly");
}

// A perk that starts karma over does it once, when it is first held.
void SpendKarma(PerkPower power, bool keep) {
    const char* star = kStars[static_cast<int>(power)];
    if (!PlayerHasPower(power) || State().HasVar(kOwner, star)) return;
    if (keep) State().SetVar(kOwner, kKept, std::fabs(KarmaValue()));
    State().SetVar(kOwner, star, 1.0f);
    Log("perks: %s takes karma of %.0f", star, KarmaValue());
    ResetKarma();
}

void TickKarma() {
    SpendKarma(PerkPower::ThoughtYouDied, true);
    SpendKarma(PerkPower::AintLikeThat, false);
    SetPerkGlobal("karma", KarmaValue());
    SetPerkGlobal("karmakept", State().Var(kOwner, kKept));
}

// Eye for Eye's entries read how many of the player's limbs are crippled.
void TickCrippled(void* player) {
    const auto count = std::count_if(std::begin(kEyeForEye), std::end(kEyeForEye),
                                     [player](limbs::Limb limb) { return limbs::Condition(player, limb) <= 0.0f; });
    SetPerkGlobal("crippled", static_cast<float>(count));
}

void TickLucky(void* player) {
    const bool fighting = g_inCombat && g_inCombat(PapyrusVm(), 0, player);
    const bool over = g_fighting && !fighting;
    g_fighting = fighting;
    if (!over || !PlayerHasPower(PerkPower::JustLuckyAlive)) return;
    const float share = Hooks().statPercent("player", "Health");
    if (share <= 0.0f || share > kLuckyShare) return;
    for (const FormRef& ref : PerkForms("luckyalive")) {
        if (void* spell = gamecalls::Form(&ref)) {
            gamecalls::CastForm(spell, player, player);
            gamecalls::Notify(kLuckyText);
            return;
        }
    }
}

void Tick() {
    void* player = gamecalls::PlayerRef();
    if (!player || !Hooks().playerInWorld || !Hooks().playerInWorld()) return;
    for (int i = 0; i < kPowers; ++i) g_held[i] = PerkRanksHeld(kStars[i]);
    const float health = Hooks().statPercent("player", "Health");
    g_rages = PlayerHasPower(PerkPower::NerdRage) && health > 0.0f && health <= kRageShare;
    if (Hooks().gamePaused && Hooks().gamePaused()) return;
    TickKarma();
    TickCrippled(player);
    TickAnomaly(player);
    TickLucky(player);
}

// The player's own nuclear blast leaves the player alone.
void SparePlayer(void* actor, void* hitData) {
    if (GetTickCount64() > g_sparedUntil || actor != gamecalls::PlayerRef()) return;
    void* attacker = RefFromHandle(At<std::uint32_t>(hitData, kHitAggressor));
    if (attacker) ReleaseRef(attacker);
    if (attacker == actor) At<float>(hitData, kHitTotalDamage) = 0.0f;
}

// And Stay Back: each pellet of the player's shotgun may knock down who it hits.
void KnockDown(void* actor, void* hitData) {
    if (!g_pushAway || !PlayerHasPower(PerkPower::AndStayBack) || !IsShotgun(At<void*>(hitData, kHitWeapon))) return;
    void* attacker = RefFromHandle(At<std::uint32_t>(hitData, kHitAggressor));
    if (attacker) ReleaseRef(attacker);
    static std::mt19937 engine{std::random_device{}()};
    if (attacker != gamecalls::PlayerRef() || attacker == actor ||
        std::uniform_real_distribution<float>(0.0f, 1.0f)(engine) > kStayBackChance) {
        return;
    }
    PostToMainThread([id = FormIdOf(actor)]() {
        void* ref = gamecalls::RefByRuntimeId(id);
        if (!ref) return;
        const float agility = std::clamp(ActorAttribute(gamecalls::ActorKey(ref), kAgility), 0.0f, 100.0f);
        const float speed = kKnockbackSpeed * (1.0f - kKnockbackPerAgility * agility);
        Log("perks: And Stay Back knocks %08X down at %.0f", id, speed);
        g_pushAway(PapyrusVm(), 0, gamecalls::PlayerRef(), ref, speed);
    });
}

void OnCampfireChoice(unsigned int button) {
    if (button == 0) {
        PostToMainThread([]() {
            void* bench = gamecalls::RefByRuntimeId(g_bench);
            g_crafting = bench && g_activate;
            if (g_crafting) g_activate(PapyrusVm(), 0, bench, gamecalls::PlayerRef(), false);
            g_crafting = false;
        });
    } else if (Hooks().showRestMenu) {
        Hooks().showRestMenu("");
    }
}

}  // namespace

bool PlayerHasPower(PerkPower power) { return g_held[static_cast<int>(power)] > 0; }

void InstallPerkPowers() {
    g_handle = gamecalls::Native<HandleFn>("BSPointerHandle", ids::kHandleOfRef);
    g_inCombat = gamecalls::Native<InCombatFn>("Actor.IsInCombat", ids::kActorIsInCombat);
    g_activate = gamecalls::Native<ActivateFn>("ObjectReference.Activate", ids::kRefActivate);
    g_restore = gamecalls::Native<gamecalls::SetValueFn>("Actor.RestoreActorValue", ids::kActorRestoreValue);
    if (const std::uintptr_t vtable = VtableNamed(".?AVExplosion@@")) {
        g_start = reinterpret_cast<StartFn>(PatchVtableSlot(
            reinterpret_cast<void**>(vtable), IsVr() ? kExplosionStartVr : kExplosionStart,
            reinterpret_cast<void*>(&StartHook), "Explosion start"));
    }
    g_pushAway = gamecalls::Native<PushAwayFn>("ObjectReference.PushActorAway", ids::kRefPushActorAway);
    if (InstallHitHook()) {
        ListenForHits(SparePlayer);
        ListenForHits(KnockDown);
    }
    const bool ticks = StartMainThreadTick(kTickMs, Tick);
    Log("perks: explosions %s, tick %s", g_start ? "hooked" : "NOT hooked", ticks ? "started" : "NOT started");
}

void NotePerkKill(void* dead, void* killer) {
    if (!dead || !killer || !PlayerHasPower(PerkPower::Meltdown) || killer != gamecalls::PlayerRef()) return;
    PostToMainThread([id = FormIdOf(dead)]() {
        if (Trains(gamecalls::EquippedWeapon(gamecalls::PlayerRef(), false), CustomSkill::EnergyWeapons)) Explode(gamecalls::RefByRuntimeId(id), "meltdown");
    });
}

float ThresholdIgnored(void* attacker, void* weapon) {
    const bool surgeon = PlayerHasPower(PerkPower::ShotgunSurgeon) && attacker == gamecalls::PlayerRef();
    return surgeon && IsShotgun(weapon) ? kSurgeonPoints : 0.0f;
}

float ThresholdAdded(void* target, void* weapon) {
    if (target != gamecalls::PlayerRef()) return 0.0f;
    const bool deck = PlayerHasPower(PerkPower::HitTheDeck) && Trains(weapon, CustomSkill::Explosives);
    return (deck ? kDeckThreshold : 0.0f) + (NerdRages() ? kRageThreshold : 0.0f);
}

bool NerdRages() { return g_rages; }

float CaseChanceScale(void* weapon) {
    const bool saves = (PlayerHasPower(PerkPower::HandLoader) && Trains(weapon, CustomSkill::Guns)) ||
                       (PlayerHasPower(PerkPower::VigilantRecycler) && Trains(weapon, CustomSkill::EnergyWeapons));
    return saves ? kCaseChance : 1.0f;
}

bool CampfireTakesActivation(void* base, void* ref, void* activator) {
    if (g_crafting || !PlayerHasPower(PerkPower::HomeOnTheRange) || activator != gamecalls::PlayerRef()) return false;
    bool campfire = false;
    for (const FormRef& form : PerkForms("campfire")) campfire = campfire || gamecalls::Form(&form) == base;
    if (!campfire) return false;
    if (g_inCombat && g_inCombat(PapyrusVm(), 0, activator)) {
        gamecalls::Notify(kCampfireInCombat);
        return true;
    }
    g_bench = FormIdOf(ref);
    gamecalls::ShowBox(kCampfireText, {"Craft", "Sleep"}, OnCampfireChoice);
    return true;
}

}  // namespace tesruntime::mw
