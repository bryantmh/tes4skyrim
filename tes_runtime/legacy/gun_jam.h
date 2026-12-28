// Worn guns jam, by New Vegas's rules: after a reload, or (chance 0 in both
// masters' settings) on a trigger pull; and a reload plays faster for an agile
// player. The chances are weapon condition's (peers.h), the clips the graph's.
// See: docs/commentary/tes_runtime_guns.md#jams

#pragma once

namespace tesruntime {

// Rolls the jam that would follow the actor's next reload and sets the speed
// that reload plays at, on every graph. `canJam` false: the gun never jams.
void PrepareReload(void* actor, void* weapon, bool canJam);

// Whether a jam clip follows the reload that just ended.
bool JamFollows(void* actor);

// Rolls a trigger pull; true when it jams, and the graph's reload entry then
// starts at the jam.
bool JamsOnPull(void* actor, void* weapon);

// The jam clip is over.
void EndJam(void* actor);

}  // namespace tesruntime
