// The ray a projectile of the player would fly, and New Vegas's use of it: a round whose muzzle is already past
// something starts at the eye instead.
// See: docs/commentary/tes_runtime_guns.md#point-blank

#pragma once

namespace tesruntime {

// Resolves the engine calls both functions need.
void InstallShotRay();

// Whether a projectile of the player flying `step` from `from` strikes anything, and how far along (0 to 1).
bool ShotRay(const float (&from)[3], const float (&step)[3], float* fraction);

// Projectile::CheckShotBehindWall (FalloutNV.exe 0x009c40c0) for a Projectile::LaunchData about to be launched:
// when something stands between the player's eye and the muzzle, the round leaves the eye along that line.
bool StartAtEyeWhenBlocked(void* launchData);

}  // namespace tesruntime
