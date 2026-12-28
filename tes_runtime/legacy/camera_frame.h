// What runs each frame once the camera and the first-person model are placed: after PlayerCamera::Update, on the main
// thread. Before it the player's model still stands where the last frame left it.

#pragma once

namespace tesruntime {

using CameraFrameFn = void (*)(void* player);

// Calls `fn` every frame from now on; the first call hooks the update. False when it could not be hooked.
bool AddCameraFrame(CameraFrameFn fn);

}  // namespace tesruntime
