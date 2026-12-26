#include "camera_frame.h"

#include <cstdint>
#include <vector>

#include "addresses.h"
#include "hook.h"
#include "ids.h"
#include "log.h"

namespace tesruntime {

namespace {

using CameraUpdateFn = void (*)(void* camera);

CameraUpdateFn g_update = nullptr;
void** g_player = nullptr;
std::vector<CameraFrameFn> g_frames;

void CameraUpdateHook(void* camera) {
    g_update(camera);
    for (CameraFrameFn frame : g_frames) frame(*g_player);
}

bool HookUpdate() {
    g_player = reinterpret_cast<void**>(Resolve("PlayerCharacter singleton", ids::kPlayerSingleton, nullptr));
    g_update = reinterpret_cast<CameraUpdateFn>(Resolve("PlayerCamera::Update", ids::kPlayerCameraUpdate, nullptr));
    if (g_player && g_update && PatchAllCalls(reinterpret_cast<std::uintptr_t>(g_update),
                                              reinterpret_cast<void*>(&CameraUpdateHook), "PlayerCamera::Update") > 0) {
        return true;
    }
    Log("camera: PlayerCamera::Update not hooked");
    return false;
}

}  // namespace

bool AddCameraFrame(CameraFrameFn fn) {
    static const bool hooked = HookUpdate();
    if (hooked) g_frames.push_back(fn);
    return hooked;
}

}  // namespace tesruntime
