// Every reference standing in the cells the engine has loaded round the player.
// See: docs/commentary/morrowind_runtime.md#detect-key-and-enchantment

#pragma once

#include <vector>

namespace tesruntime::mw {

// The references of the attached cells and of the worldspace's persistent cell, disabled ones included. The
// pointers hold until the game thread next runs the engine. Game thread.
std::vector<void*> LoadedRefs();

}  // namespace tesruntime::mw
