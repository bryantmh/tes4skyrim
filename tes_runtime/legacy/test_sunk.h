// Test runs only: an NPC a long step has pressed under the terrain is found and put back on it.
// See: docs/commentary/headless_testing.md#an-npc-under-the-terrain

#pragma once

namespace tesruntime {

// Logs each NPC near the player the moment it goes under the terrain. Every main-thread tick.
void WatchSunk();
// How high the terrain lies at `ref` when it stands still just under it, out of doors, for good; false when it does not.
bool SunkUnder(void* ref, float at[3]);

}  // namespace tesruntime
