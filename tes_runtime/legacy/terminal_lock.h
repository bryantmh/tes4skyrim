// A locked terminal's lock on the HUD, as a locked door's: the crosshair reads
// "Unlock", the terminal's name and its lock level.
// See: docs/commentary/tes_runtime_terminals.md#lock-on-the-hud

#pragma once

namespace tesruntime::fallout {

// Swaps the activator's activate text for one that words a locked terminal
// placement as Skyrim's door does; at DataLoaded, after the terminals resolve.
// False, logged, when an address is missing: terminals then show no lock.
bool InstallTerminalLocks();

}  // namespace tesruntime::fallout
