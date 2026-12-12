// FO3/FNV laser beams: a gun's Beam projectile fades over its PROJ's Fade
// Duration, as in Fallout. Skyrim fades a beam only when a fire-and-forget
// spell cast it, so a beam a weapon fired hung in the air for seconds.
// See: docs/commentary/tes_runtime_guns.md#beams

#pragma once

namespace tesruntime {

// Wraps BeamProjectile's on-3D-loaded slot. False when the vtable is unresolved.
bool InstallBeams();

}  // namespace tesruntime
