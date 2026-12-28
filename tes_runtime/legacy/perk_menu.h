// More Perks' trees in Skyrim's own perks menu (StatsMenu), on every build: the menu that opens next is lent
// the trees, levels, texts and sky its file describes (SKSE/Plugins/LegacyPerks/Legacy*.json).
// See: docs/plans/more_perks.md#menu

#pragma once

#include <string>

namespace tesruntime::mw {

// Resolves what the menu is lent through; false when a piece is missing.
bool InstallPerkMenu();

// Whether the menus can be shown here.
bool PerkMenuReady();

// Lends the perks menu that opens next the trees of `menu`, a file's name without its extension.
bool LendPerkTrees(const std::string& menu);

// The perks menu that opens next has Skyrim's own skills again.
void ReturnPerkTrees();

// Puts a new perks menu in the open one's place, between two frames, and has it build itself at once.
void ReplacePerksMenu();

// Whether the perks menu that opened last has built every tree.
bool PerksMenuBuilt();

}  // namespace tesruntime::mw
