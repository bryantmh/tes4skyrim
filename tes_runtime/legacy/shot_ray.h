// The ray a projectile of the player would fly, and New Vegas's uses of it: a round whose muzzle is already past
// something starts at the eye instead, and any other turns towards the point under the crosshair.
// See: docs/commentary/tes_runtime_guns.md#point-blank

#pragma once

namespace tesruntime {

// Resolves the engine calls these functions need.
void InstallShotRay();

// Whether a projectile of the player flying `step` from `from` strikes anything, and how far along (0 to 1).
bool ShotRay(const float (&from)[3], const float (&step)[3], float* fraction);

// Projectile::CheckShotBehindWall (FalloutNV.exe 0x009c40c0) for a Projectile::LaunchData about to be launched:
// when something stands between the player's eye and the muzzle, the round leaves the eye along that line.
bool StartAtEyeWhenBlocked(void* launchData);

// Where the screen's center meets the world within `reach`, as PlaceAtReticle (FalloutNV.exe 0x005df040) finds it:
// a projectile's ray from the camera that passes the player. On a miss `out` is the ray's end; false then.
bool ReticlePoint(float reach, float (&out)[3]);

// PlayerCharacter::ApplyAutoAimActor (FalloutNV.exe 0x00965620) for the player's Projectile::LaunchData: the round
// turns from the barrel's line towards the point under the crosshair. VR aims with the hand, so nothing turns there.
// See: docs/commentary/tes_runtime_guns.md#crosshair
void TurnToReticle(void* launchData);

}  // namespace tesruntime
