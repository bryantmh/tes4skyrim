// The converted games' own skills that Skyrim lacks: Guns, Explosives and
// Science while a Fallout game runs, Unarmored while a Morrowind-format game
// runs. Each grows by use on Skyrim's curve, with the skill's nearest Skyrim
// skill's use and improve values (Skyrim.esm AVSK), announces each point with
// Skyrim's own notice, and feeds the level bar as a Skyrim skill does.
//
// The player's levels and progress live in the dialogue state, so they ride
// the co-save; Unarmored's level is the stat store's TES3 skill 17, which
// Morrowind scripts and dialogue already read.
// See: docs/commentary/tes_runtime_custom_skills.md

#pragma once

#include <string>

namespace tesruntime::mw {

enum class CustomSkill : int { Guns, Explosives, Science, Unarmored, Count };
constexpr int kCustomSkillCount = static_cast<int>(CustomSkill::Count);

// TESGameSelect's GAME_* id of the game the player is in; -1 when unknown
// (no TESGameSelect), and every skill a loaded plugin defines is then active.
void SetCurrentGame(int game);

// Whether `skill` belongs to the game the player is in, and a loaded plugin
// defines it (its stat faction, or a Morrowind SKIL row for Unarmored).
bool CustomSkillActive(CustomSkill skill);

// Whether any loaded plugin defines a custom skill at all.
bool AnyCustomSkillDefined();

// The skill's lowercase sidecar name ("guns"), its display name and
// description, its sheet group (0 combat, 1 magic, 2 stealth), and its TES3
// skill index (-1 for none).
const char* CustomSkillKey(CustomSkill skill);
std::string CustomSkillName(CustomSkill skill);
std::string CustomSkillDescription(CustomSkill skill);
int CustomSkillGroup(CustomSkill skill);
int CustomSkillTes3(CustomSkill skill);

// The skill named `key` (lowercase), false for none.
bool CustomSkillByKey(const std::string& key, CustomSkill* out);

// The player's level in `skill`; 15, Skyrim's starting skill, before the first.
float CustomSkillLevel(CustomSkill skill);

// Gives a character that never had `skill` its start, 15.
void StartCustomSkill(CustomSkill skill);

// A write from outside use (a script, a book): no notice, no level progress.
void SetCustomSkillLevel(CustomSkill skill, float level);

// Use experience `points`, in the engine's units before the skill's use
// multiplier. Each point the skill gains shows Skyrim's notice and adds to
// the level bar through Hooks().customSkillIncreased. Returns points gained;
// 0 while the skill is inactive or at 100.
int UseCustomSkill(CustomSkill skill, float points);

// A skill book: `points` whole points, each with the notice and level
// progress a use's point gets. Returns points gained.
int TrainCustomSkill(CustomSkill skill, int points);

// What the player's active effects add to (or, negative, take from) the
// skill; the level stays what experience and the notice use.
void SetCustomSkillBonus(CustomSkill skill, float bonus);
float CustomSkillBonus(CustomSkill skill);

// The level with the bonus, 0..100: what the sheet, weapon damage, a
// terminal and the stat faction rank read.
float CustomSkillValue(CustomSkill skill);

// The player's progress toward the next point, 0..1.
float CustomSkillProgress(CustomSkill skill);

// Forgets the current game, for the headless tests.
void ResetCustomSkillsForTest();

}  // namespace tesruntime::mw
