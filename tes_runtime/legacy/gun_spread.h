// Gun spread: New Vegas's cone of fire, from the engine's own formula.
//
// Skyrim still carries the FNV gun spread formula, compiled but uncalled
// (id 26440): an accuracy in [0, 1] from the shooter's weapon skill and
// stance. As FNV's TESObjectWEAP::Fire does, a shot's cone is the gun's
// Min Spread plus its Spread times that accuracy, in degrees, and the shot
// leaves at a random point inside it.
// (docs/commentary/tes_runtime_guns.md#spread)

#pragma once

#include <string>

namespace tesruntime {

// Resolves the formula and points its skill read at the gun's custom skill.
// False when an address is unresolved (guns then fire without spread).
bool InstallGunSpread();

// After DataLoaded: a gun's DNAM Min Spread and Spread (degrees) and the
// custom skill it trains ('' = the weapon's own Skyrim skill), and whether it takes both hands.
void RegisterGunSpread(void* weapon, float minSpread, float spread, const std::string& skill, bool twoHanded);

// The cone half-angle (radians) `actor` fires `weapon` with now; 0 for a
// weapon with no spread or before InstallGunSpread succeeded.
float GunSpreadRadians(void* actor, void* weapon, bool player);

// Rolls one shot inside the cone: Projectile::LaunchData's yaw and pitch
// move by a random point of a disk of `radians`.
void ApplyGunSpread(void* launchData, float radians);

}  // namespace tesruntime
