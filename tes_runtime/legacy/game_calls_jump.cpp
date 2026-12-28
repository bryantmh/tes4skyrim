// Jump and the Acrobatics effects: TES3 throws a jumper higher with them, and
// Skyrim's jump reads no actor value for it. As an actor takes off, the engine
// sets that actor's jump height to its scale times the game setting
// fJumpHeightMin, in one function for the Jump key and one for the graph's
// event; both scale reads are hooked, so each jumper's height grows by
// how much higher OpenMW's Npc::getJump throws that actor with its own effects
// than without them, from the same Acrobatics, load and fatigue, and by a
// converted jump potion's percent. The setting is never written. Landing and
// fall damage stay Skyrim's.
// See: docs/commentary/morrowind_runtime.md#jump-and-acrobatics

#include "game_calls_internal.h"

#include <algorithm>
#include <cmath>
#include <cstdint>
#include <string>

#include "activation.h"
#include "actor_stats.h"
#include "hook.h"
#include "ids.h"
#include "log.h"
#include "redguard_rope.h"

namespace tesruntime::mw {
namespace gamecalls {

namespace {

constexpr const char* kPlayerId = "player";

// TES3 effect indices: Jump, and Drain and Fortify Skill; Acrobatics' skill index.
constexpr int kJumpEffect = 9;
constexpr int kDrainSkill = 21;
constexpr int kFortifySkill = 83;
constexpr int kAcrobatics = 20;
// The converter's own row: the effect's magnitude is the jump height in percent of vanilla.
constexpr int kJumpPercentEffect = 1000;

// OpenMW's Constants::GravityConst * UnitsPerMeter, which getJump adds before dividing by 3.
constexpr float kGravity = 8.96f * 69.99125109f;

// getJump: Acrobatics up to 50 raises the speed along a power curve, every point past it linearly.
constexpr float kCurveCap = 50.0f;
constexpr float kCurveDivisor = 15.0f;
constexpr float kPastCapWeight = 3.0f;
constexpr float kJumpPointWeight = 64.0f;
constexpr float kSpeedDivisor = 3.0f;

using GetValueFn = float (*)(void* vm, std::uint32_t stack, void* actor, void* name);
using GetScaleFn = float (*)(void* ref);

GetValueFn g_getValue = nullptr;
GetValueFn g_getValuePercent = nullptr;
GetScaleFn g_getScale = nullptr;

// `read`, a Papyrus actor value getter, on `actor`; `missing` when it cannot be asked.
float Value(GetValueFn read, void* actor, const char* valueName, float missing) {
    void* name = nullptr;
    return read && FixedString(&name, valueName) ? read(PapyrusVm(), 0, actor, &name) : missing;
}

// The id the stat store knows `actor` by.
std::string StatId(void* actor) {
    if (actor == PlayerRef()) return kPlayerId;
    void* base = At<void*>(actor, ids::kOffRefBase);
    return base ? SpeakerId(FormIdOf(base)) : std::string();
}

// OpenMW's Npc::getJump for Acrobatics `a` and a Jump of `jump`: the take-off speed.
float JumpSpeed(float a, float jump, float load, float fatigue) {
    const float mult = GmstNumber("fJumpAcroMultiplier", 4.0f);
    const float curve = std::min(a, kCurveCap);
    const float past = std::max(0.0f, a - kCurveCap);
    float x = GmstNumber("fJumpAcrobaticsBase", 128.0f) + std::pow(curve / kCurveDivisor, mult);
    x += kPastCapWeight * past * mult + kJumpPointWeight * jump;
    x *= GmstNumber("fJumpEncumbranceBase", 0.5f) +
         GmstNumber("fJumpEncumbranceMultiplier", 1.0f) * (1.0f - load);
    x *= fatigue;
    return (x + kGravity) / kSpeedDivisor;
}

// What an actor's active effects do to its jump.
struct JumpEffects {
    float jump = 0.0f;
    float acrobatics = 0.0f;
    float percent = 0.0f;
};

JumpEffects EffectsOn(void* actor) {
    JumpEffects out;
    ForEachActiveEffect(actor, [&out](const RuntimeEffect& row, float magnitude) {
        if (row.index == kJumpEffect) out.jump += magnitude;
        if (row.index == kJumpPercentEffect) out.percent = std::max(out.percent, magnitude);
        if (row.skill != kAcrobatics) return;
        if (row.index == kFortifySkill) out.acrobatics += magnitude;
        if (row.index == kDrainSkill) out.acrobatics -= magnitude;
    });
    return out;
}

// How much higher than vanilla TES3's effects throw `actor`: getJump's speed with
// them over its speed without them, squared, as height goes with speed squared.
float Tes3HeightScale(void* actor, const JumpEffects& on) {
    if (on.jump == 0.0f && on.acrobatics == 0.0f) return 1.0f;
    const float capacity = Value(g_getValue, actor, "CarryWeight", 0.0f);
    const float load = capacity > 0.0f ? Value(g_getValue, actor, "InventoryWeight", 0.0f) / capacity : 0.0f;
    if (load > 1.0f) return 1.0f;
    const float stamina = Value(g_getValuePercent, actor, "Stamina", 1.0f);
    const float fatigue = GmstNumber("fFatigueBase", 1.25f) -
                          GmstNumber("fFatigueMult", 0.5f) * (1.0f - stamina);
    const float base = ActorSkill(StatId(actor), kAcrobatics);
    const float without = JumpSpeed(base, 0.0f, load, fatigue);
    const float with = JumpSpeed(std::max(0.0f, base + on.acrobatics), on.jump, load, fatigue);
    return without > 0.0f ? std::max(0.0f, with * with / (without * without)) : 1.0f;
}

// The scale the engine multiplies fJumpHeightMin by, for this jumper only.
float JumpScaleHook(void* actor) {
    if (actor == PlayerRef()) redguard::PlayerJumped();
    return g_getScale(actor) * JumpHeightScale(actor);
}

// Hook the one scale read within `scan` bytes of the engine function `id`.
bool HookScaleRead(const char* name, std::uint64_t id, std::size_t scan) {
    const std::uintptr_t fn = Resolve(name, id, nullptr);
    const std::uintptr_t site = fn && g_getScale
        ? FindCallTo(fn, scan, reinterpret_cast<std::uintptr_t>(g_getScale)) : 0;
    return site && PatchCall(site, reinterpret_cast<void*>(&JumpScaleHook), name);
}

}  // namespace

float JumpHeightScale(void* actor) {
    const JumpEffects on = EffectsOn(actor);
    const float height = Tes3HeightScale(actor, on) * (on.percent > 0.0f ? on.percent / 100.0f : 1.0f);
    if (height != 1.0f) {
        Log("jump: %08X jumps x%.2f as high (Jump %.0f, Acrobatics %+.0f, %.0f%%)", FormIdOf(actor), height,
            on.jump, on.acrobatics, on.percent);
    }
    return height;
}

void InstallJump() {
    g_getValue = Native<GetValueFn>("Actor.GetActorValue", ids::kActorGetValue);
    g_getValuePercent = Native<GetValueFn>("Actor.GetActorValuePercentage", ids::kActorGetValuePercent);
    g_getScale = reinterpret_cast<GetScaleFn>(Resolve("TESObjectREFR::GetScale", ids::kRefScaleFloat, nullptr));
    const bool key = HookScaleRead("Actor jump", ids::kActorJump, ids::kActorJumpScan);
    const bool event = HookScaleRead("JumpAnimEventHandler", ids::kJumpAnimEvent, ids::kJumpAnimEventScan);
    Log("jump: per-actor height, Jump key %s, graph event %s", key ? "hooked" : "NOT hooked",
        event ? "hooked" : "NOT hooked");
}

}  // namespace gamecalls
}  // namespace tesruntime::mw
