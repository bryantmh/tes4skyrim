// Test runs only; see test_camera.h.

#include "test_camera.h"

#include <cstddef>
#include <cstdint>

#include "addresses.h"
#include "hook.h"
#include "log.h"

namespace tesruntime {

namespace {

// The third-person camera's collision step (1.6.1170 0x8e48d0; AE, the runner never runs on another build) and its
// call to Actor::FadeOut (0x67ef80) for the actor between it and the player.
constexpr std::uint64_t kCameraCollision = 50832;
constexpr std::size_t kCollisionBytes = 0x740;
constexpr std::uint64_t kActorFadeOut = 37575;

void LeaveUnfaded(void* /*actor*/) {}

}  // namespace

void KeepActorsUnfaded() {
    const std::uintptr_t camera = Resolve("camera collision", kCameraCollision, nullptr);
    const std::uintptr_t fadeOut = Resolve("Actor::FadeOut", kActorFadeOut, nullptr);
    const std::uintptr_t site = camera && fadeOut ? FindCallTo(camera, kCollisionBytes, fadeOut) : 0;
    const bool patched = site && PatchCall(site, reinterpret_cast<void*>(&LeaveUnfaded), "the camera's fade-out");
    Log("test: the camera %s", patched ? "fades out no actor in its way" : "still fades out an actor in its way");
}

}  // namespace tesruntime
