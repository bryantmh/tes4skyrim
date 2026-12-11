// New Vegas's first-person hand follow for the player's Fallout gun. Each
// frame the arm pitch FNV's PlayerCharacter::UpdateArmRotation gives goes to
// the first-person graph's fTES4GunHandPitch, and bTES4GunHandFollow swaps it
// in for Skyrim's own twist (0.75 of the look pitch): the arms follow by
// fFirstPersonHandFollowMult (0.85), and fully while a fire, reload, draw or
// sheathe plays or in iron sights, chased at FNV's two rates.
// (docs/commentary/asset_convert_falloutnv.md#hand-follow)

#pragma once

namespace tesruntime {

// The player's gun started (true) or ended (false) a fire or reload clip.
void GunPitchNoteAction(bool acting);

// One frame for `player`, on the main thread (PlayerCamera::Update).
void GunPitchTick(void* player);

}  // namespace tesruntime
