// The ring of names under a flat perks menu, for another number of trees than Skyrim's eighteen: how fast it
// turns, which tree is in front, and where the names stand. VR's menu counts its trees itself.
// See: docs/plans/more_perks.md#ring

#pragma once

namespace tesruntime::mw {

// Patches the ring's functions; false when one is missing.
bool InstallPerkRing();

// Whether a player has Custom Skills Framework, which patches this menu for other mods.
bool SkillsFrameworkLoaded();

// How many trees the menu now open turns through; 0 leaves the ring as Skyrim has it.
void SetPerkRing(int trees);

}  // namespace tesruntime::mw
