// The gun bash key: Skyrim's own bash with a gun in hand. Neither Fallout game
// has one, and the mouse buttons are taken (fire, aim), so a key of its own
// performs the engine's left attack, which a ranged weapon answers with a bash.
// See: docs/commentary/tes_runtime_guns.md#gun-bash

#pragma once

namespace tesruntime {

// False, logged, when the engine's action call is unresolved.
bool InstallGunBash();

// The [Guns] BashKey going down or up, on the main thread, with a gun in the player's hands.
void BashKeyChanged(void* player, bool down);

// Whether the action the engine is performing now is the bash key's.
bool BashKeyActs();

}  // namespace tesruntime
