#include "gun_spread.h"

#include <cmath>
#include <cstdint>
#include <random>
#include <unordered_map>

#include "addresses.h"
#include "engine.h"
#include "gun_npc_aim.h"
#include "hook.h"
#include "ids.h"
#include "limbs.h"
#include "log.h"
#include "peers.h"
#include "perk_trees.h"
#include "zoom.h"

namespace tesruntime {

namespace {

// The formula's arguments (0x418a20 on 1.6.1170): the shooter's ActorValueOwner,
// the weapon (its skill at +0x190; -1 returns 0), condition and drift, then
// iron sights, sneaking, walking and running.
using SpreadFn = float (*)(void* avOwner, void* weapon, float condition, float drift, bool ironSights,
                           bool sneaking, bool walking, bool running);
using SkillValueFn = float (*)(void* avOwner, std::uint32_t av);
using ActorTestFn = bool (*)(void* vm, std::uint32_t stack, void* actor);

struct GunCone {
    float minSpread = 0.0f;
    float spread = 0.0f;
    std::string skill;
    bool twoHanded = false;
};

constexpr std::size_t kFormulaScan = 0x80;       // the skill read sits at +0x70
// Skyrim keeps no aim drift: the gun is held steady.
constexpr float kNoDrift = 0.0f;
// This formula's walk and run terms are 1 whatever the flags (fGunSpreadWalkMult and RunMult 0 in both games).
constexpr bool kMoves = false;
// FalloutNV.exe's own settings, by name: what moving adds to the spread, by what Run 'n Gun divides that, and how
// far skill takes it and a crippled arm's back.
constexpr float kWalkPenalty = 0.1f, kRunPenalty = 0.2f;   // fWalkingSpreadPenalty, fRunningSpreadPenalty
constexpr float kRunNGun = 2.0f;
constexpr float kSkillSteadies = 0.5f;                     // fWobbleToSkillConversion
constexpr std::size_t kActorState1 = 0xc8;                 // on 1.6.x (ActorField)
constexpr std::uint32_t kMoving = 0xF;                     // its bits back, forward, right, left
// A star only New Vegas has: Fallout 3's moving shooter aims as well as one who stands.
constexpr const char* kNewVegasStar = "cowboy";
constexpr float kDegToRad = 0.01745329238f;
constexpr float kTwoPi = 6.28318548f;

SpreadFn g_formula = nullptr;
SkillValueFn g_skillValue = nullptr;
ActorTestFn g_isSneaking = nullptr;
ActorTestFn g_isRunning = nullptr;
std::unordered_map<void*, GunCone> g_cones;
// The custom skill the formula's skill read answers with, for the length of one call.
thread_local const char* t_skill = nullptr;

void* ActorOf(void* owner) {
    return static_cast<char*>(owner) - ActorField(kActorValueOwner);
}

float SkillHook(void* owner, std::uint32_t av) {
    const auto level = PeerCalls().customSkillLevel;
    float value = 0.0f;
    if (t_skill && owner && level && level(ActorOf(owner), t_skill, &value)) return value;
    return g_skillValue(owner, av);
}

bool Test(ActorTestFn fn, void* actor) {
    return fn && fn(nullptr, 0, actor);
}

// What moving adds to the spread of a gun, as New Vegas's CombatFormulas::GetGunSpread has it.
float MoveSpread(void* actor, bool steady) {
    if (!mw::GameHasStar(kNewVegasStar) || !(At<std::uint32_t>(actor, ActorField(kActorState1)) & kMoving)) return 0.0f;
    return (Test(g_isRunning, actor) ? kRunPenalty : kWalkPenalty) / (steady ? kRunNGun : 1.0f);
}

std::minstd_rand& Rng() {
    static std::minstd_rand rng(std::random_device{}());
    return rng;
}

}  // namespace

bool InstallGunSpread() {
    const std::uintptr_t formula = Resolve("gun spread formula", ids::kGunSpreadFormula, nullptr);
    const std::uintptr_t value = Resolve("weapon skill value", ids::kWeaponSkillValue, nullptr);
    g_isSneaking = reinterpret_cast<ActorTestFn>(Resolve("Actor.IsSneaking", ids::kActorIsSneakingNative, nullptr));
    g_isRunning = reinterpret_cast<ActorTestFn>(Resolve("Actor.IsRunning", ids::kActorIsRunningNative, nullptr));
    const std::uintptr_t read = formula && value ? FindCallTo(formula, kFormulaScan, value) : 0;
    if (!read || !PatchCall(read, reinterpret_cast<void*>(&SkillHook), "gun spread skill")) {
        Log("spread: an address is unresolved; guns fire without spread");
        return false;
    }
    g_skillValue = reinterpret_cast<SkillValueFn>(value);
    g_formula = reinterpret_cast<SpreadFn>(formula);
    Log("spread: installed");
    return true;
}

void RegisterGunSpread(void* weapon, float minSpread, float spread, const std::string& skill, bool twoHanded) {
    if (minSpread <= 0.0f && spread <= 0.0f) return;
    g_cones[weapon] = GunCone{minSpread, spread, skill, twoHanded};
}

float GunSpreadRadians(void* actor, void* weapon, bool player) {
    const auto it = g_cones.find(weapon);
    if (!g_formula || !actor || it == g_cones.end()) return 0.0f;
    const GunCone& cone = it->second;
    const bool aimed = player ? ZoomAimed() : NpcAims(actor);
    const auto conditionOf = PeerCalls().heldCondition;
    const float condition = conditionOf ? conditionOf(actor, weapon) : 1.0f;
    const bool steady = player && !cone.twoHanded && PerkHeld("runngun");
    t_skill = cone.skill.empty() ? nullptr : cone.skill.c_str();
    void* const owner = static_cast<char*>(actor) + ActorField(kActorValueOwner);
    const float skill = t_skill ? SkillHook(owner, 0) : 0.0f;
    const float added = limbs::ArmSpread(actor, cone.twoHanded) + MoveSpread(actor, steady);
    const float accuracy = added * (1.0f - skill * kSkillSteadies * 0.01f) +
                           g_formula(owner, weapon, condition, kNoDrift, aimed, Test(g_isSneaking, actor), kMoves, kMoves);
    t_skill = nullptr;
    return (cone.minSpread + cone.spread * accuracy) * kDegToRad;
}

void ApplyGunSpread(void* launchData, float radians) {
    if (!launchData || radians <= 0.0f) return;
    std::uniform_real_distribution<float> radius(0.0f, radians);
    std::uniform_real_distribution<float> angle(0.0f, kTwoPi);
    const float r = radius(Rng());
    const float a = angle(Rng());
    At<float>(launchData, ids::kOffLaunchPitch) += std::sin(a) * r;
    At<float>(launchData, ids::kOffLaunchYaw) += std::cos(a) * r;}

}  // namespace tesruntime
