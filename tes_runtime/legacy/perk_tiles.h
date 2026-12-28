// The Fallout trees of More Perks: each perk a Pip-Boy picture in a box, each link a wire. The perk menu clones one
// star and one line model for every tree; ours (gen_perk_tiles.py) carry a hidden tile and wire, played by the same
// sequences. This gives the menu those models, shows the tiles of the Fallout trees, points each at its perk's
// picture, and moves what no sequence can: the size of a tile as the camera nears, the frame of the chosen one, and
// a tree opening out of its skill's picture as it is turned to.
// See: docs/plans/more_perks.md#tiles

#pragma once

#include <string>

namespace tesruntime::mw {

// Finds the menu's model names and starts the clock; false leaves the trees as stars.
bool InstallPerkTiles();

// The perk menu is about to open on `menu` (a `cells.` row's name), or, empty, on Skyrim's own trees.
void UsePerkTiles(const std::string& menu);

// The sky the perk menu opens under next, a model's path; empty for Skyrim's own.
void UsePerkSky(const std::string& model);

// Another perks menu has taken the last one's place, at its address or not.
void ForgetPerkMenu();

}  // namespace tesruntime::mw
