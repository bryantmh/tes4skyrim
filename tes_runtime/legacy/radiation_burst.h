// FO3/FNV explosions that leave radiation behind: the converted explosion
// places an object whose script (TES4_RadiationBurst) sends the mod event
// "TES4RadiationBurst" with "level|dissipation|radius"; each burst is a placed
// source at that object whose level falls to nothing over its dissipation time
// (Explosion_UpdateRadiation, FNV 0x009b13a0).
// See: docs/commentary/tes_runtime_radiation.md#explosions

#pragma once

#include "skse_abi.h"

namespace tesruntime::mw {

// Listens for bursts; false when the mod event dispatcher is missing.
bool InstallRadiationBursts(SKSEMessagingInterface* messaging);

// Advances every burst by `seconds` and returns the strongest exposure one
// gives the player at `player` (x, y, z), before rad resistance. Game thread.
float BurstExposure(const float player[3], float seconds);

}  // namespace tesruntime::mw
