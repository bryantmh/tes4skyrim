// Shell casings: a gun throws its casing model from its ShellCasingNode, an automatic at
// every shot, any other at its clip's Eject key (TES4GunEject).
// See: docs/commentary/tes_runtime_guns.md#casings

#pragma once

#include <string>

namespace tesruntime {

// Resolves the engine calls and settings; false (and guns throw no casing) when one is missing.
bool InstallGunCasings();

// Throws one `model` (relative to meshes\) out of the gun in one hand of `actor`, on the main thread.
// `model` must outlive the game's use of it: a registered gun's own string.
void EjectCasing(void* actor, const std::string& model, bool left = false);

}  // namespace tesruntime
