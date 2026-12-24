// FO3/FNV mines: New Vegas's own proximity trigger (Projectile::
// CheckExplosionProximity, FalloutNV.exe 0x009c39e0) runs for a converted
// mine's round in place of Skyrim's, which detonates at once. An actor in
// range the mine's owner may fight arms the countdown the engine then
// explodes the round on: fMinesDelayMin plus the round's timer scaled by the
// actor's Explosives.
// A charge (C-4) waits instead for DetonatePlacedExplosives.
// See: docs/commentary/tes_runtime_guns.md#mines

#pragma once

#include "json.h"

namespace tesruntime {

// Notes a guns sidecar's `mines` block: the plugin's mine game settings (the
// first sidecar that has them wins) and its mine projectiles, as local id + file.
void LoadMineSidecar(const Json& block);

// After DataLoaded: looks up the noted mine projectiles.
void ResolveMines();

// Sets off every charge `shooter` has placed. Main thread.
void DetonateCharges(void* shooter);

// Hooks Skyrim's proximity check. False when an address is unresolved.
bool InstallMines();

}  // namespace tesruntime
