// FO3/FNV thrown rounds (grenades, mines): New Vegas throws them as Havok
// bodies that arc, bounce, roll and settle; Skyrim's GrenadeProjectile never
// moves itself (its update only counts the fuse down), so a launched round
// hung where it left the hand. Once the round's 3D is loaded it is handed to
// Havok the way the engine hands a dropped arrow over: dynamic motion and the
// launch velocity. A fused round also gets its countdown.
// See: docs/commentary/tes_runtime_guns.md#flight

#pragma once

#include <cstdint>

namespace tesruntime {

// Resolves the engine calls. False when one is unresolved.
bool InstallThrown();

// On the main thread, from the frame after its launch: the round of `handle`
// counts `fuse` seconds down (0: no fuse) and flies as a Havok body.
void ReleaseThrownRound(std::uint32_t handle, float fuse);

}  // namespace tesruntime
