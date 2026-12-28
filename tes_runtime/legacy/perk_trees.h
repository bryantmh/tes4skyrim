// The perks of the skills Skyrim lacks. LegacyRuntime.esp's are the ones the perk menu shows and
// sells (legacy_perks.txt, which ships with this runtime); a Fallout plugin's own perks of the same
// stars move its weapons and answer its conditions, and are given along with them. No engine calls,
// so the tables are testable without the game.
//
//   bought.<star>.<rank>=Plugin.esp|FormID    level.<skill>=, progress.<skill>=, show.<menu>= the same
//   cells.<menu>.<tree>=n,n,...  each perk's picture in a Fallout tree, in the menu's order
//   sexed.<star>=man's name|woman's name|man's picture|woman's picture
//   perk.<star>.<rank>=Plugin.esm|FormID[|male or female]      perkbase=, which every player holds
//   perkform.<name>=Plugin.esm|FormID    what a perk's own effect works with (perk_powers.cpp)
// See: docs/plans/more_perks.md

#pragma once

#include <map>
#include <string>
#include <vector>

#include "script_tables.h"

namespace tesruntime::mw {

// A loaded game's perk, and the sex of the player it is for.
enum class PerkFor { Anyone, Man, Woman };
struct GamePerk {
    FormRef form;
    PerkFor whom = PerkFor::Anyone;
};

// One rank of a star: the perk bought, and each loaded game's perk that comes with it.
struct PerkRank {
    FormRef bought;
    std::vector<GamePerk> games;
};

// A perk with a name and a picture for each sex, the man's first.
struct SexedPerk {
    std::string names[2];
    int cells[2] = {};
};

// The rows of this runtime's own file.
void LoadPerkRows(const std::string& path);
// A plugin's `perk.<star>.<rank>` row, `key` without its prefix, or its `perkbase` row, `key` empty.
void AddGamePerk(const std::string& key, const std::string& value);
// A plugin's `perkform.<name>` row, `name` without its prefix.
void AddPerkForm(const std::string& name, const FormRef& form);
// Forgets the plugins' rows.
void ClearGamePerks();

// Every star (lowercase key) and its ranks.
const std::map<std::string, std::vector<PerkRank>>& PerkStars();
// The stars (lowercase key) whose perk is another for a woman.
const std::map<std::string, SexedPerk>& SexedPerks();
// The perks every player holds.
const std::vector<FormRef>& BasePerks();
// The loaded games' forms of a `perkform.` name.
const std::vector<FormRef>& PerkForms(const std::string& name);
// Whether a loaded game has a perk for `star`.
bool GameHasStar(const std::string& star);
// The form of a `level.`, `progress.` or `show.` row, null for none.
const FormRef* PerkForm(const std::string& row);
// The pictures of tree `tree` of `menu`, null for a tree of stars, and whether the menu has any.
const std::vector<int>* PerkCells(const std::string& menu, int tree);
bool HasPerkCells(const std::string& menu);
// Forgets the picture of perk `perk` (from 0) of a tree: the menu leaves that perk out.
void DropPerkCell(const std::string& menu, int tree, std::size_t perk);

}  // namespace tesruntime::mw
