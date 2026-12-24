// What condition_rules.cpp and condition.cpp share with each other.

#pragma once

#include "condition.h"

namespace tesruntime::condition {

// Reads every *.condition.json; no form is looked up yet.
void ReadSidecars();

// Resolves what they name and follows the [Condition] settings. After DataLoaded.
bool ResolveRules();

// Sets the globals that list the repair topics to what the settings say; a loaded save brings back its own values.
void PublishSellers();

// Keeps Fallout's GetWeaponHealthPerc global at the player's drawn weapon's condition.
void PublishHeldCondition(float condition);

}  // namespace tesruntime::condition
