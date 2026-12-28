#include "gun_npc_fire.h"

#include <algorithm>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <mutex>
#include <random>
#include <unordered_map>

#include "addresses.h"
#include "engine.h"
#include "fire.h"
#include "hook.h"
#include "ids.h"
#include "log.h"
#include "peers.h"
#include "ref_handle.h"

namespace tesruntime {

namespace {

// The ranged attack chance is 0.05 + 0.95 * the style's Offensive (fCombatRangedAttackChanceMin and Max).
constexpr float kAlways = 1.0f;
constexpr float kNever = -0.05f / 0.95f;
constexpr std::size_t kChanceScan = 0x80;
constexpr float kEngineLeast = 256.0f;  // fCombatRangedMinimumRange; above it the least range is a blast's radius
constexpr float kLeastSpan = 256.0f;    // what the source keeps between the two ranges

// Of a CombatController: who fights whom, and by which style; of a TESCombatStyle: how it rates ranged weapons.
constexpr std::size_t kAttackerHandle = 0x28;
constexpr std::size_t kTargetHandle = 0x2c;
constexpr std::size_t kStyle = 0x38;
constexpr std::size_t kItemWeapon = 0x10;  // of a CombatInventoryItem

constexpr std::size_t kRangedWorth = 0x34;
constexpr float kMeleeOnly = 0.001f;    // the converter gives a Melee Only style a ten-thousandth
constexpr float kWorthTheGun = 1086.1f; // 768 * sqrt(2): from here walking up costs more than changing weapons twice
constexpr std::uint32_t kRatingMs = 5000;  // fCombatInventoryUpdateTimer: how often the engine rates the weapons
constexpr float kOutweighsAll = 1e8f;   // undoes the ten-thousandth, and outweighs any melee attack's damage

using ScoreFn = float (*)(void* item, void* controller);

using OffensiveFn = float (*)(void* actor);

using RangeFn = void (*)(void* actor, void* weapon, float* least, float* greatest, void* ammo);

OffensiveFn g_offensive = nullptr;
RangeFn g_range = nullptr;
ScoreFn g_score = nullptr;
// By runtime FormID: the frame clock (ms) at which the actor's next single shot may come.
std::unordered_map<std::uint32_t, std::uint32_t> g_next;
// By runtime FormID: Melee Only actors on their way to a far foe, and whether they have shot on it.
std::unordered_map<std::uint32_t, bool> g_approach;
std::mutex g_lock;

std::uint32_t Now() { return PeerCalls().gameMs ? PeerCalls().gameMs() : 0; }

bool Waits(void* actor) {
    std::lock_guard<std::mutex> lock(g_lock);
    const auto found = g_next.find(At<std::uint32_t>(actor, kFormID));
    if (found == g_next.end()) return false;
    if (static_cast<std::int32_t>(found->second - Now()) > 0) return true;
    g_next.erase(found);
    return false;
}

float RangedOffensiveHook(void* actor) {
    if (!HeldGun(actor)) return g_offensive(actor);
    return Waits(actor) ? kNever : kAlways;
}

// The engine takes both distances from the projectile alone, so a bullet is fought with from 3,000 units away.
void RangeHook(void* actor, void* weapon, float* least, float* greatest, void* ammo) {
    g_range(actor, weapon, least, greatest, ammo);
    const GunTraits* gun = TraitsOf(weapon);
    if (!gun || gun->rangeMax <= 0.0f) return;
    const float blast = *least > kEngineLeast ? *least : 0.0f;
    *greatest = std::min(*greatest, gun->rangeMax);
    *least = std::max(0.0f, std::min(std::max(gun->rangeMin, blast), *greatest - kLeastSpan));
}

// Whether the attacker is too far away to just walk up, or was, and has not shot on the way yet.
bool ShootsFirst(void* controller) {
    void* attacker = RefFromHandle(At<std::uint32_t>(controller, kAttackerHandle));
    void* target = RefFromHandle(At<std::uint32_t>(controller, kTargetHandle));
    bool shoots = false;
    if (attacker && target) {
        const float* a = &At<float>(attacker, ids::kOffRefPosition);
        const float* b = &At<float>(target, ids::kOffRefPosition);
        const bool isFar = std::hypot(a[0] - b[0], a[1] - b[1], a[2] - b[2]) > kWorthTheGun;
        const std::uint32_t id = At<std::uint32_t>(attacker, kFormID);
        std::lock_guard<std::mutex> lock(g_lock);
        auto found = isFar ? g_approach.try_emplace(id, false).first : g_approach.find(id);
        shoots = found != g_approach.end() && !found->second;
        if (!isFar && !shoots) g_approach.erase(id);
    }
    if (attacker) ReleaseRef(attacker);
    if (target) ReleaseRef(target);
    return shoots;
}

// Melee Only is no ban in the source: such an actor shoots at a foe far away, and fights hand to hand near it.
// See: docs/commentary/tes_runtime_guns.md#npc-melee-only
float ScoreHook(void* item, void* controller) {
    const float score = g_score(item, controller);
    void* style = At<void*>(controller, kStyle);
    if (!style || At<float>(style, kRangedWorth) > kMeleeOnly) return score;
    return TraitsOf(At<void*>(item, kItemWeapon)) && ShootsFirst(controller) ? score * kOutweighsAll : score;
}

bool InstallMeleeOnly() {
    auto* vt = reinterpret_cast<void**>(Resolve("combat ranged item vtable", ids::kCombatRangedItemVtable, nullptr));
    g_score = vt ? reinterpret_cast<ScoreFn>(PatchVtableSlot(vt, ids::kCombatItemScoreSlot,
                                                             reinterpret_cast<void*>(&ScoreHook), "combat gun score"))
                 : nullptr;
    return g_score != nullptr;
}

}  // namespace

bool InstallNpcFire() {
    if (!InstallMeleeOnly()) Log("npc fire: the combat score is unresolved; a Melee Only actor never shoots");
    const std::uintptr_t chance = Resolve("ranged attack chance", ids::kRangedAttackChance, nullptr);
    const std::uintptr_t offensive = Resolve("combat style offensive", ids::kCombatOffensive, nullptr);
    const std::uintptr_t site = chance && offensive ? FindCallTo(chance, kChanceScan, offensive) : 0;
    const std::uintptr_t range = Resolve("combat weapon range", ids::kCombatWeaponRange, nullptr);
    g_offensive = reinterpret_cast<OffensiveFn>(offensive);
    g_range = reinterpret_cast<RangeFn>(range);
    return site && range && PatchAllCalls(range, reinterpret_cast<void*>(&RangeHook), "NPC gun range") > 0 && PatchCall(site, reinterpret_cast<void*>(&RangedOffensiveHook), "NPC gun attack chance");
}

void NpcFireNote(void* actor, const GunTraits& gun) {
    if (gun.automatic || gun.fireDelayMax <= 0.0f) return;
    static std::minstd_rand rng(std::random_device{}());
    std::lock_guard<std::mutex> lock(g_lock);
    const float seconds = std::uniform_real_distribution<float>(gun.fireDelayMin, gun.fireDelayMax)(rng);
    g_next[At<std::uint32_t>(actor, kFormID)] = Now() + static_cast<std::uint32_t>(seconds * 1000.0f);
}

void NpcShotNote(void* actor) {
    std::lock_guard<std::mutex> lock(g_lock);
    const std::uint32_t id = At<std::uint32_t>(actor, kFormID);
    const auto found = g_approach.find(id);
    if (found == g_approach.end() || found->second) return;
    found->second = true;
    g_next[id] = Now() + kRatingMs;  // weapons change only between attacks
}

}  // namespace tesruntime
