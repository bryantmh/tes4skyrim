// More Perks: the perk trees of the skills Skyrim lacks, in Skyrim's own perk menu. Custom Skills
// Framework (CustomSkills.dll) opens that menu on the trees its JSON files describe; this picks the
// file for the games loaded, tells it the player's levels, and closes the perks menu for it.
// See: docs/plans/more_perks.md#menu

#pragma once

namespace tesruntime::mw {

// Loads the trees' forms; false when the perk natives are missing.
bool InstallMorePerks();

// Whether any skill of a loaded plugin has a tree to show.
bool MorePerksAvailable();

// Whether the perks menu now open shows these trees.
bool MorePerksOpen();

// Leaves Skyrim's perks for these trees, or says what is missing.
void OpenMorePerks();

// Follows the menu, and gives the loaded games' perks after it closes and now and then in play.
void TickMorePerks(bool perksOpen, bool inPlay);

}  // namespace tesruntime::mw
