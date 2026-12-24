#include "zoom.h"

#include <windows.h>

#include <cstdint>
#include <memory>

#include "addresses.h"
#include "engine.h"
#include "fire.h"
#include "gun_pitch.h"
#include "gun_scope.h"
#include "guns.h"
#include "hook.h"
#include "ids.h"
#include "log.h"

namespace tesruntime {

namespace {

constexpr std::size_t kCameraWorldFov = 0x13c;   // PlayerCamera world FOV
constexpr std::size_t kCameraFirstFov = 0x140;   // PlayerCamera first-person FOV
constexpr std::size_t kCameraWorldFovVr = 0x158;
constexpr std::size_t kCameraFirstFovVr = 0x15c;
constexpr float kFnvDefaultFov = 75.0f;          // FNV fDefaultWorldFOV, the Sight FOV's baseline
constexpr float kZoomSeconds = 0.2f;             // hip <-> iron ease
constexpr float kMaxFrameSeconds = 0.1f;
constexpr float kBlendEdge = 0.001f;             // never exactly on a blender child's anchor
constexpr int kMaxDepth = 64;                    // first-person skeleton plus the held gun
constexpr unsigned long kLogIntervalMs = 1000;

using SetFovFn = void (*)(void* state, float fov, bool force, void* camera, bool);
using RecomputeFovFn = void (*)(float fov);
using ObjectByNameFn = void* (*)(void* root, void** name, bool recurse);
using CameraUpdateFn = void (*)(void* camera);
using SettingChangedFn = void (*)(void* setting);

// The camera the console's `fov` command writes: the two PlayerCamera
// fields, the render state, the two cached defaults.
struct Camera {
    void** player = nullptr;
    void** renderState = nullptr;
    SetFovFn set = nullptr;
    RecomputeFovFn recompute = nullptr;
    float* defaultWorld = nullptr;
    float* defaultFirst = nullptr;
    float savedWorld = 0.0f, savedFirst = 0.0f;
    float world = 0.0f, first = 0.0f;   // what the zoom last asked for, 0 when idle
    CameraUpdateFn update = nullptr;    // PlayerCamera::Update
    SettingChangedFn changed = nullptr; // VR's setting-changed dispatch, null elsewhere
    std::size_t worldField = kCameraWorldFov, firstField = kCameraFirstFov;
};

// The blend and what it has written.
struct Zoom {
    bool target = false;      // the key
    bool ticking = false;
    bool firing = false;
    bool reloading = false;   // a reload clip, from its request to its end tag
    float blend = 0.0f;
    int selector = 0;         // iGunZoom as last written
    long long last = 0;       // SecondsSince clock
    unsigned long lastLog = 0;
};

Camera         g_camera;
Zoom           g_zoom;
ObjectByNameFn g_objectByName = nullptr;
void**         g_player = nullptr;
std::unique_ptr<FixedString> g_sightNode, g_cameraNode;

void ApplyFov(float world, float first) {
    g_camera.world = world;
    g_camera.first = first;
    void* cam = *g_camera.player;
    g_camera.set(*g_camera.renderState, world, false, nullptr, false);
    g_camera.recompute(world);
    At<float>(cam, g_camera.worldField) = world;
    At<float>(cam, g_camera.firstField) = first;
    *g_camera.defaultWorld = world;
    if (g_camera.changed) g_camera.changed(reinterpret_cast<char*>(g_camera.defaultWorld) - ids::kOffSettingValue);
    *g_camera.defaultFirst = first;
    if (g_camera.changed) g_camera.changed(reinterpret_cast<char*>(g_camera.defaultFirst) - ids::kOffSettingValue);
}

// VR's `fov` command reports each cached default to the setting-changed dispatch; read off its two calls,
// which must agree. True off VR, where the command makes no such call.
bool ResolveVrSettingChanged() {
    if (!IsVr()) return true;
    const std::uintptr_t command = Resolve("fov command", ids::kFovCommand, nullptr);
    if (!command) return false;
    const std::uintptr_t world = CallTargetAt(command + ids::kVrFovNotifyWorldCall);
    if (!world || world != CallTargetAt(command + ids::kVrFovNotifyFirstCall)) {
        Log("zoom: VR fov command's setting-changed calls not found");
        return false;
    }
    g_camera.changed = reinterpret_cast<SettingChangedFn>(world);
    g_camera.worldField = kCameraWorldFovVr;
    g_camera.firstField = kCameraFirstFovVr;
    return true;
}

bool LogDue() {
    const unsigned long now = GetTickCount();
    if (now - g_zoom.lastLog < kLogIntervalMs) return false;
    g_zoom.lastLog = now;
    return true;
}

// Adds `d` to the world translation of `object` and everything under it, except `keep`.
void Shift(void* object, void* keep, const float d[3], int depth) {
    if (object == keep || depth > kMaxDepth) return;
    float* w = &At<float>(object, kWorldTranslate);
    for (int c = 0; c < 3; ++c) w[c] += d[c];
    ForEachChild(object, [&](void* child) { Shift(child, keep, d, depth + 1); });
}

// FNV's iron-sight alignment: while aiming (not reloading) the first-person
// model is drawn from the gun's sighting node instead of Camera1st. Here the
// placed model moves by Camera1st - sight instead; Camera1st stays, so a frame
// the engine did not re-place moves nothing. VR aims with the controller.
// See: docs/commentary/tes_runtime_guns.md#sight-alignment
void AlignSights(void* player) {
    if (!player || !g_zoom.target || g_zoom.reloading || IsVr()) return;
    void* root = VCall<void* (*)(void*, bool)>(player, kVtGet3DFirstPerson)(player, true);
    if (!root || NodeHidden(root)) return;
    void* sight = g_objectByName(root, &g_sightNode->ptr, true);
    void* eye = g_objectByName(root, &g_cameraNode->ptr, true);
    if (!sight || !eye) return;
    const float* s = &At<float>(sight, kWorldTranslate);
    const float* e = &At<float>(eye, kWorldTranslate);
    const float d[3] = {e[0] - s[0], e[1] - s[1], e[2] - s[2]};
    Shift(root, eye, d, 0);
}

// PlayerCamera::Update, then the gun hand follow's frame (gun_pitch.h), the
// sight alignment and the zoom's FOV again: a camera mod that sets its own FOV inside the update
// (FirstPersonFOV) would undo the zoom every frame.
// See: docs/commentary/tes_runtime_guns.md#zoom-camera-mods
void CameraUpdateHook(void* camera) {
    g_camera.update(camera);
    GunPitchTick(g_player ? *g_player : nullptr);
    AlignSights(g_player ? *g_player : nullptr);
    if (g_zoom.ticking && g_camera.world > 0.0f) ApplyFov(g_camera.world, g_camera.first);
}

void Stop(void* player) {
    GunScopeShow(player, nullptr);
    ApplyFov(g_camera.savedWorld, g_camera.savedFirst);
    g_camera.world = g_camera.first = 0.0f;
    if (player) SetActorGraphFloat(player, "fGunZoom", 0.0f);
    g_zoom.blend = 0.0f;
    g_zoom.ticking = false;
    g_zoom.last = 0;
    Log("zoom: stop (key %s)", g_zoom.target ? "held" : "released");
}

}  // namespace

bool ZoomActive() {
    return g_zoom.ticking;
}

bool ZoomAimed() {
    return g_zoom.target;
}

// One frame: the blend moves towards the key's state; a frame on which
// the gun cannot be read (a transient during the engine's own actions)
// changes nothing, and only a released key ends the tick.
void ZoomTick() {
    void* player = g_player ? *g_player : nullptr;
    const float sightFov = PlayerGunSightFov();
    const float step = SecondsSince(&g_zoom.last, kMaxFrameSeconds) / kZoomSeconds;
    if (sightFov <= 0.0f && g_zoom.target) {
        if (LogDue()) Log("zoom: no gun read this frame, holding blend %.2f", g_zoom.blend);
        return;
    }
    const float goal = g_zoom.target ? 1.0f : 0.0f;
    if (g_zoom.blend < goal) g_zoom.blend = g_zoom.blend + step < goal ? g_zoom.blend + step : goal;
    else if (g_zoom.blend > goal) g_zoom.blend = g_zoom.blend - step > goal ? g_zoom.blend - step : goal;
    if (g_zoom.blend <= 0.0f && goal == 0.0f) {
        Stop(player);
        return;
    }
    if (sightFov > 0.0f) {
        const float inside = g_zoom.blend < kBlendEdge ? kBlendEdge
                             : g_zoom.blend > 1.0f - kBlendEdge ? 1.0f - kBlendEdge : g_zoom.blend;
        const GunTraits* gun = HeldGun(player);
        if (gun) SetActorAim(player, *gun, inside);
        if (gun && !g_zoom.firing && g_zoom.selector != static_cast<int>(goal)) {
            g_zoom.selector = static_cast<int>(goal);
            SetActorAimClips(player, *gun, g_zoom.selector != 0);
        }
        const float scale = 1.0f + (sightFov / kFnvDefaultFov - 1.0f) * g_zoom.blend;
        ApplyFov(g_camera.savedWorld * scale, g_camera.savedFirst * scale);
        GunScopeShow(player, g_zoom.target && g_zoom.blend >= 1.0f ? PlayerGun() : nullptr);
    }
}

bool InstallZoom() {
    g_player = reinterpret_cast<void**>(Resolve("PlayerCharacter singleton", ids::kPlayerSingleton, nullptr));
    g_camera.player = reinterpret_cast<void**>(Resolve("PlayerCamera singleton", ids::kPlayerCamera, nullptr));
    g_camera.renderState = reinterpret_cast<void**>(Resolve("render camera state", ids::kRenderCameraState, nullptr));
    g_camera.set = reinterpret_cast<SetFovFn>(Resolve("render SetFOV", ids::kRenderSetFov, nullptr));
    g_camera.recompute = reinterpret_cast<RecomputeFovFn>(Resolve("FOV recompute", ids::kFovRecompute, nullptr));
    g_camera.defaultWorld = reinterpret_cast<float*>(Resolve("cached world FOV", ids::kCachedWorldFov, nullptr));
    g_camera.defaultFirst = reinterpret_cast<float*>(Resolve("cached 1st-person FOV", ids::kCachedFirstFov, nullptr));
    g_objectByName = reinterpret_cast<ObjectByNameFn>(Resolve("NiAVObject::GetObjectByName", ids::kObjectByName, nullptr));
    if (!g_player || !g_camera.player || !g_camera.renderState || !g_camera.set || !g_camera.recompute ||
        !g_camera.defaultWorld || !g_camera.defaultFirst || !g_objectByName || !ResolveVrSettingChanged()) {
        return false;
    }
    g_sightNode.reset(new FixedString("##SightingNode"));
    g_cameraNode.reset(new FixedString("Camera1st [Cam1]"));
    g_camera.update = reinterpret_cast<CameraUpdateFn>(Resolve("PlayerCamera::Update", ids::kPlayerCameraUpdate, nullptr));
    if (!g_camera.update || PatchAllCalls(reinterpret_cast<std::uintptr_t>(g_camera.update),
                                          reinterpret_cast<void*>(&CameraUpdateHook), "PlayerCamera::Update") <= 0) {
        g_camera.update = nullptr;
        Log("zoom: PlayerCamera::Update not hooked; a camera mod's FOV wins over the zoom");
    }
    return true;
}

void ZoomSet(bool zoomed) {
    Log("zoom: key %s", zoomed ? "down" : "up");
    g_zoom.target = zoomed;
    if (g_zoom.ticking || !zoomed || !*g_camera.player) return;
    void* cam = *g_camera.player;
    g_camera.savedWorld = At<float>(cam, g_camera.worldField);
    g_camera.savedFirst = At<float>(cam, g_camera.firstField);
    g_zoom.ticking = true;
    Log("zoom: start (sight fov %.0f)", PlayerGunSightFov());
}

void ZoomNoteReloading(bool reloading) {
    g_zoom.reloading = reloading;
}

void ZoomNoteFiring(bool firing) {
    g_zoom.firing = firing;
    const int want = (g_zoom.target && PlayerGunSightFov() > 0.0f) ? 1 : 0;
    if (firing || g_zoom.selector == want || !g_player || !*g_player) return;
    g_zoom.selector = want;
    if (const GunTraits* gun = HeldGun(*g_player)) SetActorAimClips(*g_player, *gun, want != 0);
}

}  // namespace tesruntime
