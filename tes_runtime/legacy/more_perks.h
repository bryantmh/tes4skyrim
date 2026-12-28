// More Perks: the perk trees of the skills Skyrim lacks, in Skyrim's own perk menu. This picks the trees
// of the games loaded, sets the player's levels, and turns the one perks menu into the other.
// See: docs/plans/more_perks.md#menu

#pragma once

namespace tesruntime::mw {

// Loads the trees' forms; false when the perk natives are missing.
bool InstallMorePerks();

// Whether any skill of a loaded plugin has a tree to show and the menu can show it.
bool MorePerksAvailable();

// Whether the perks menu shows these trees, or is about to.
bool MorePerksOpen();

// Whether one perks menu is turning into the other.
bool PerksSwitching();

// Leaves Skyrim's perks for these trees.
void OpenMorePerks();

// Leaves these trees for Skyrim's perks.
void BackToSkyrimPerks();

// Follows the menu, and gives the loaded games' perks after it closes and now and then in play.
void TickMorePerks(bool perksOpen, bool inPlay);

}  // namespace tesruntime::mw
