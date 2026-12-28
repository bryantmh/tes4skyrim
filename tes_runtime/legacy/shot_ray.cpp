#include "shot_ray.h"

#include <algorithm>
#include <cmath>
#include <cstdint>

#include "addresses.h"
#include "engine.h"
#include "ids.h"
#include "log.h"

namespace tesruntime {

namespace {

// bhkWorld::PickObject (0xe86560) and the fields of bhkPickData it reads and writes.
constexpr std::size_t kVtPick = 0x33;
constexpr std::size_t kPickSize = 0xd0;
constexpr std::size_t kPickTo = 0x10;
constexpr std::size_t kPickFilter = 0x24;
constexpr std::size_t kPickFraction = 0x40;
constexpr std::uint32_t kLayerProjectile = 6;
constexpr float kHavokScale = 0.0142875f;

// Projectile::LaunchData: where the round starts and who fires it.
constexpr std::size_t kLaunchOrigin = 0x08;
constexpr std::size_t kLaunchShooter = 0x28;

constexpr std::size_t kCameraRoot = 0x20;     // TESCamera::cameraRoot
constexpr std::size_t kCameraState = 0x28;    // TESCamera::currentState
constexpr std::size_t kFirstPersonState = 0xb8;  // PlayerCamera::cameraStates[first person], SE and AE
constexpr std::size_t kWorldRotate = 0x7c;    // NiAVObject world rotation, row-major
constexpr float kLongestReach = 50000.0f;     // PlaceAtReticle's own limit

// fAutoAimMaxDistance and fAutoAimMaxDegrees as both games author them, and fAutoAimMaxDegrees3rdPerson, which
// neither does: FalloutNV.exe's own default.
constexpr float kReticleReach = 1800.0f;
constexpr float kTurnFirstPerson = 3.0f * 0.0174532925f;
constexpr float kTurnThirdPerson = 10.0f * 0.0174532925f;

using CellWorldFn = void* (*)(void* cell);
using ActorFilterFn = std::uint32_t* (*)(void* actor, std::uint32_t* out);
using PickFn = bool (*)(void* world, void* pick);
using Get3DFn = void* (*)(void* ref, bool firstPerson);
using ObjectByNameFn = void* (*)(void* root, void* const* name, bool recurse);

CellWorldFn g_cellWorld = nullptr;
ActorFilterFn g_actorFilter = nullptr;
ObjectByNameFn g_objectByName = nullptr;
void** g_player = nullptr;
void** g_camera = nullptr;

// Moves `angle` towards `wanted` the short way round, by `limit` at most.
void TurnTowards(float& angle, float wanted, float limit) {
    angle += std::clamp(std::remainder(wanted - angle, 6.2831853f), -limit, limit);
}

}  // namespace

void InstallShotRay() {
    g_cellWorld = reinterpret_cast<CellWorldFn>(Resolve("TESObjectCELL::GetbhkWorld", ids::kCellHavokWorld, nullptr));
    g_actorFilter = reinterpret_cast<ActorFilterFn>(
        Resolve("Actor::GetCollisionFilterInfo", ids::kActorCollisionFilter, nullptr));
    g_objectByName = reinterpret_cast<ObjectByNameFn>(
        Resolve("NiAVObject::GetObjectByName", ids::kObjectByName, nullptr));
    g_player = reinterpret_cast<void**>(Resolve("PlayerCharacter singleton", ids::kPlayerSingleton, nullptr));
    g_camera = reinterpret_cast<void**>(Resolve("PlayerCamera singleton", ids::kPlayerCamera, nullptr));
}

bool ShotRay(const float (&from)[3], const float (&step)[3], float* fraction) {
    void* player = g_player ? *g_player : nullptr;
    void* cell = player ? At<void*>(player, ids::kOffRefCell) : nullptr;
    void* world = cell && g_cellWorld ? g_cellWorld(cell) : nullptr;
    if (!world || !g_actorFilter) return false;
    alignas(16) unsigned char pick[kPickSize] = {};
    for (int i = 0; i < 3; ++i) {
        At<float>(pick, 4 * i) = from[i] * kHavokScale;
        At<float>(pick, kPickTo + 4 * i) = (from[i] + step[i]) * kHavokScale;
    }
    std::uint32_t filter = 0;
    g_actorFilter(player, &filter);
    At<std::uint32_t>(pick, kPickFilter) = (filter & 0xffff0000u) | kLayerProjectile;
    VCall<PickFn>(world, kVtPick)(world, pick);
    *fraction = At<float>(pick, kPickFraction);
    return *fraction < 1.0f;
}

bool StartAtEyeWhenBlocked(void* launchData) {
    static const FixedString* const headNode = new FixedString("NPC Head [Head]");
    void* player = g_player ? *g_player : nullptr;
    if (!player || !g_objectByName || At<void*>(launchData, kLaunchShooter) != player) return false;
    void* body = VCall<Get3DFn>(player, kVtGet3DFirstPerson)(player, false);
    void* head = body ? g_objectByName(body, &headNode->ptr, true) : nullptr;
    if (!head) return false;
    float eye[3], step[3], fraction = 1.0f;
    for (int i = 0; i < 3; ++i) {
        eye[i] = At<float>(head, kWorldTranslate + 4 * i);
        step[i] = At<float>(launchData, kLaunchOrigin + 4 * i) - eye[i];
    }
    if (!ShotRay(eye, step, &fraction)) return false;
    for (int i = 0; i < 3; ++i) At<float>(launchData, kLaunchOrigin + 4 * i) = eye[i];
    At<float>(launchData, ids::kOffLaunchYaw) = std::atan2(step[0], step[1]);
    At<float>(launchData, ids::kOffLaunchPitch) = -std::atan2(step[2], std::hypot(step[0], step[1]));
    LogVerbose("fire: something stands %.0f%% of the way to the muzzle; the round leaves the eye", 100.0f * fraction);
    return true;
}

bool ReticlePoint(float reach, float (&out)[3]) {
    void* camera = g_camera ? *g_camera : nullptr;
    void* root = camera ? At<void*>(camera, kCameraRoot) : nullptr;
    if (!root) return false;
    float from[3], step[3], fraction = 1.0f;
    reach = (std::min)(reach, kLongestReach);
    for (int i = 0; i < 3; ++i) {
        from[i] = At<float>(root, kWorldTranslate + 4 * i);
        step[i] = At<float>(root, kWorldRotate + 4 * (3 * i + 1)) * reach;
    }
    const bool hit = ShotRay(from, step, &fraction);
    for (int i = 0; i < 3; ++i) out[i] = from[i] + step[i] * (hit ? fraction : 1.0f);
    return hit;
}

void TurnToReticle(void* launchData) {
    void* camera = g_camera && !IsVr() ? *g_camera : nullptr;
    if (!camera || !At<void*>(camera, kCameraRoot) || At<void*>(launchData, kLaunchShooter) != *g_player) return;
    float point[3], step[3];
    ReticlePoint(kReticleReach, point);
    for (int i = 0; i < 3; ++i) step[i] = point[i] - At<float>(launchData, kLaunchOrigin + 4 * i);
    const bool firstPerson = At<void*>(camera, kCameraState) == At<void*>(camera, kFirstPersonState);
    const float limit = firstPerson ? kTurnFirstPerson : kTurnThirdPerson;
    TurnTowards(At<float>(launchData, ids::kOffLaunchYaw), std::atan2(step[0], step[1]), limit);
    TurnTowards(At<float>(launchData, ids::kOffLaunchPitch), -std::atan2(step[2], std::hypot(step[0], step[1])), limit);
}

}  // namespace tesruntime
