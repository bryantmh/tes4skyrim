// Enchanting at an altar (Oblivion's) or by a Morrowind enchanter, on Skyrim's enchanting menu.
// See: docs/commentary/tes_runtime_enchanting.md

#pragma once

#include "spellmaking.h"

namespace tesruntime::enchanting {

// Hears the altars and gates the menu's craft button. After the crafting hook.
void Install(SKSEMessagingInterface* messaging);

// Opens the enchanting menu. A seller enchants at the NPC's skill, for gold; nobody means the player does it.
void Open(const spellmaking::Seller& seller);

// Forgets the enchanter at work: another save is about to load, with its own skill.
void Revert();

// Told of every use of a skill by the player: true when it was the enchanter's work, which teaches the player
// nothing. A finished item is paid for here.
bool TakeSkillUse();

}  // namespace tesruntime::enchanting
