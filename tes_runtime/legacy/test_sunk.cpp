// Test runs only; see test_sunk.h.

#include "test_sunk.h"

#include <windows.h>

#include <cmath>
#include <cstdint>
#include <map>

#include "addresses.h"
#include "engine.h"
#include "game_calls_internal.h"
#include "glide.h"
#include "ids.h"
#include "log.h"

namespace tesruntime {

namespace {

using mw::FormIdOf;
using mw::PapyrusVm;

// TES::GetLandHeight(point, height) (1.6.1170 0x19ffc0; AE, the runner never runs on another build): false off the
// loaded terrain.
constexpr std::uint64_t kLandHeight = 13344;
using LandHeightFn = bool (*)(void* tes, const float* point, float* height);

// Feet this far under the terrain are under it, not in a dip between two of its points; deeper than the second they are
// in a cave below it.
constexpr float kUnder = 25.0f;
constexpr float kCave = 150.0f;
// An NPC who has moved less than this in as many real milliseconds stands still.
constexpr float kStill = 8.0f;
constexpr std::uint64_t kStillMs = 1000;
constexpr int kWatchTicks = 4;

struct Stand {
    float at[3] = {};
    std::uint64_t since = 0;
};

std::map<std::uint32_t, Stand> g_stands;
std::map<std::uint32_t, float> g_depth;

// How far under the terrain `ref` stands (below 0: above it), its point in `at`; false off the loaded terrain.
bool Depth(void* ref, float at[3], float* depth) {
    static const auto landHeight = reinterpret_cast<LandHeightFn>(Resolve("TES::GetLandHeight", kLandHeight, nullptr));
    static void* const* tes = reinterpret_cast<void* const*>(Resolve("TES", mw::ids::kTesSingleton, nullptr));
    if (!ref || !landHeight || !tes || !*tes) return false;
    for (int axis = 0; axis < 3; ++axis) at[axis] = RefPositionAxis(PapyrusVm(), ref, axis);
    float land = 0.0f;
    if (!landHeight(*tes, at, &land)) return false;
    *depth = land - at[2];
    return true;
}

}  // namespace

void WatchSunk() {
    static int tick = 0;
    if (++tick % kWatchTicks) return;
    mw::gamecalls::ForEachHighActor([](void* actor) {
        float at[3];
        float depth = 0.0f;
        if (!Depth(actor, at, &depth)) return;
        float& before = g_depth[FormIdOf(actor)];
        if (before <= kUnder && depth > kUnder && depth < kCave) {
            const auto state = At<std::uint32_t>(actor, mw::ids::kOffActorState1);
            Log("test: %08X goes %g under the terrain at (%g, %g, %g), from %g; state %08X", FormIdOf(actor), depth, at[0],
                at[1], at[2], before, state);
        }
        before = depth;
    });
}

bool SunkUnder(void* ref, float at[3]) {
    float depth = 0.0f;
    if (!Depth(ref, at, &depth) || depth <= kUnder || depth >= kCave) return false;
    Stand& stand = g_stands[FormIdOf(ref)];
    const std::uint64_t now = GetTickCount64();
    const float moved = std::hypot(at[0] - stand.at[0], at[1] - stand.at[1], at[2] - stand.at[2]);
    if (!stand.since || moved > kStill) {
        for (int axis = 0; axis < 3; ++axis) stand.at[axis] = at[axis];
        stand.since = now;
        return false;
    }
    if (now - stand.since < kStillMs) return false;
    stand.since = 0;
    at[2] += depth;
    return true;
}

}  // namespace tesruntime
