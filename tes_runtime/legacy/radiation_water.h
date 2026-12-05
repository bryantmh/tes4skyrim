// FO3/FNV radioactive water on the player: the worldspaces, cells and placed
// water volumes each radiation sidecar lists, and the rads per second the
// player takes standing or swimming in one.
// See: docs/commentary/tes_runtime_radiation.md#water

#pragma once

#include "json.h"
#include "script_tables.h"

namespace tesruntime::mw {

// Adds one sidecar's `water` part; `form` reads a {file, id} entry.
void AddRadiationWater(const Json& water, FormRef (*form)(const Json&));

// Rads per second the water the player is in gives off now, swimming or
// wading, before rad resistance; 0 out of radioactive water. Game thread.
float WaterRadiation();

}  // namespace tesruntime::mw
