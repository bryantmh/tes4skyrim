#include "radiation_water.h"

#include <cmath>
#include <cstdint>
#include <vector>

#include "activation.h"
#include "addresses.h"
#include "dialogue_state.h"
#include "engine.h"
#include "game_calls_internal.h"
#include "ids.h"

namespace tesruntime::mw {

namespace {

// A worldspace or cell whose water lies at `height`, giving off `rads` per second at full immersion.
struct WaterBody {
    void* form = nullptr;
    float rads = 0.0f;
    float height = 0.0f;
};

// A placed water volume: its reference and its box in the reference's own frame (x1 y1 z1 x2 y2 z2).
struct WaterVolume {
    FormRef ref;
    float rads = 0.0f;
    float box[6] = {};
};

// Actor state bit set while the actor swims (SKSE's IsSwimming).
constexpr std::uint32_t kSwimming = 0x400;
constexpr float kDegrees = 3.14159265f / 180.0f;

using ParentCellFn = void* (*)(void* vm, std::uint32_t stack, void* ref);
using CellQueryFn = bool (*)(void* vm, std::uint32_t stack, void* cell);

std::vector<WaterBody> g_worlds, g_cells;
std::vector<WaterVolume> g_volumes;
float g_swim = 0.0f, g_wade = 0.0f;

void AddBodies(const Json& rows, FormRef (*form)(const Json&), std::vector<WaterBody>* out) {
    for (const Json& row : rows.items()) {
        const FormRef ref = form(row);
        void* resolved = tesruntime::FormFromFile(ref.formId & 0x00FFFFFF, ref.plugin);
        if (resolved) {
            out->push_back({resolved, static_cast<float>(row["rads"].asNumber()),
                            static_cast<float>(row["height"].asNumber())});
        }
    }
}

const WaterBody* Find(const std::vector<WaterBody>& bodies, void* form) {
    for (const WaterBody& body : bodies) {
        if (body.form == form) return &body;
    }
    return nullptr;
}

// The volume the player at `at` stands in, and its surface's height; null when in none.
const WaterVolume* VolumeAt(const float at[6], float* surface) {
    for (const WaterVolume& v : g_volumes) {
        const std::uint32_t id = Hooks().loadedRef(v.ref.plugin, v.ref.formId);
        float pose[6] = {};
        if (!id || !Hooks().refPose(id, pose)) continue;
        const float a = pose[5] * kDegrees;
        const float dx = at[0] - pose[0], dy = at[1] - pose[1], dz = at[2] - pose[2];
        const float lx = dx * std::cos(a) - dy * std::sin(a);
        const float ly = dx * std::sin(a) + dy * std::cos(a);
        if (lx < v.box[0] || lx > v.box[3] || ly < v.box[1] || ly > v.box[4] || dz < v.box[2] || dz > v.box[5]) {
            continue;
        }
        *surface = pose[2] + v.box[5];
        return &v;
    }
    return nullptr;
}

// The player's cell's own water, else its worldspace's; null when neither irradiates.
const WaterBody* CellWater(void* player) {
    static const auto parentCell = gamecalls::Native<ParentCellFn>("ObjectReference.GetParentCell",
                                                                   ids::kRefGetParentCell);
    static const auto worldSpace = gamecalls::Native<ParentCellFn>("ObjectReference.GetWorldSpace",
                                                                   ids::kRefGetWorldSpace);
    static const auto isInterior = gamecalls::Native<CellQueryFn>("Cell.IsInterior", ids::kCellIsInterior);
    void* cell = parentCell ? parentCell(PapyrusVm(), 0, player) : nullptr;
    if (!cell) return nullptr;
    if (const WaterBody* own = Find(g_cells, cell)) return own;
    if (!isInterior || isInterior(PapyrusVm(), 0, cell) || !worldSpace) return nullptr;
    return Find(g_worlds, worldSpace(PapyrusVm(), 0, player));
}

}  // namespace

void AddRadiationWater(const Json& water, FormRef (*form)(const Json&)) {
    if (!water.isObject()) return;
    g_swim = static_cast<float>(water["swim"].asNumber(0.5));
    g_wade = static_cast<float>(water["wade"].asNumber(0.1));
    AddBodies(water["worlds"], form, &g_worlds);
    AddBodies(water["cells"], form, &g_cells);
    for (const Json& row : water["volumes"].items()) {
        WaterVolume v;
        v.ref = form(row);
        v.rads = static_cast<float>(row["rads"].asNumber());
        const auto& box = row["box"].items();
        for (std::size_t i = 0; i < 6 && i < box.size(); ++i) v.box[i] = static_cast<float>(box[i].asNumber());
        g_volumes.push_back(v);
    }
}

float WaterRadiation() {
    void* player = gamecalls::PlayerRef();
    float at[6] = {};
    if (!player || !Hooks().refPose || !Hooks().loadedRef || !Hooks().refPose(0x14, at)) return 0.0f;
    float surface = 0.0f;
    float rads = 0.0f;
    if (const WaterVolume* v = VolumeAt(at, &surface)) {
        rads = v->rads;
    } else if (const WaterBody* body = CellWater(player)) {
        rads = body->rads;
        surface = body->height;
    }
    if (rads <= 0.0f || at[2] >= surface) return 0.0f;
    const bool swimming = (At<std::uint32_t>(player, ActorField(ids::kOffActorState1)) & kSwimming) != 0;
    return rads * (swimming ? g_swim : g_wade);
}

}  // namespace tesruntime::mw
