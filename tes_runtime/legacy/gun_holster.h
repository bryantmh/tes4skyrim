// Gun holsters: a gun draws from, and sheathes onto, the node its model names.
//
// Skyrim moves a weapon between its sheath node and the hand by node name
// (id 38000), and takes the sheath name from a table indexed by weapon type
// (id 18062), not from the model's Prn: every crossbow, so every gun, is
// looked for on WeaponBow. A pistol attached at the hip (WeaponMace) was never
// found there and never reached the hand. While that routine moves a gun, the
// table answers with the holster node the gun's sidecar names.
// (docs/commentary/asset_convert_falloutnv.md#holster-draw)

#pragma once

#include <string>

namespace tesruntime {

// Hooks the draw/sheathe routine and the sheath-name table. False when an
// address is unresolved (a gun then holsters only on its type's node).
bool InstallGunHolster();

// After DataLoaded: the sheath node a resolved gun's model hangs on.
void RegisterGunHolster(void* weapon, const std::string& node);

}  // namespace tesruntime
