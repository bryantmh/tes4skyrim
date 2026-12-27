// The player's More Perks perks in the engine: which ranks are held, and giving each loaded game's
// perks along with them.
// See: docs/plans/more_perks.md

#pragma once

#include <cstdint>
#include <string>

namespace tesruntime::mw {

// Resolves the engine's perk natives; false leaves More Perks out.
bool InstallPerkCalls();

// How many ranks of a star (its lowercase key) the player holds, from its first.
int PerkRanksHeld(const std::string& star);

// Gives the player the loaded games' own perks of every rank held, and those every player holds.
void GiveGamePerks();

// Sets the GLOB a `level.`, `progress.` or `show.` row names.
void SetPerkGlobal(const std::string& row, float value);

// What the Unarmored tree's rating perks multiply the rating by, with armor (light or heavy)
// on the biped slots `covered`.
float UnarmoredPerkScale(std::uint32_t covered);

}  // namespace tesruntime::mw
