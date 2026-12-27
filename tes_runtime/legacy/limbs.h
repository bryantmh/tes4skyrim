// Crippled limbs, as Fallout keeps them. A limb's condition is the engine's own
// actor value (46 to 52, which Skyrim still registers), so the save, spells,
// scripts and conditions all see one number. Hits and falls take it down; at 0
// the limb is crippled: it staggers, disarms, slows, weakens or concusses
// until something heals it. Limbs are named by Fallout's numbers, 25 to 31.
// See: docs/commentary/tes_runtime_limbs.md

#pragma once

#include <string>

#include "skse_abi.h"

namespace tesruntime {
class Json;
}

namespace tesruntime::limbs {

enum Limb { kHead = 25, kTorso, kLeftArm, kRightArm, kLeftLeg, kRightLeg, kBrain };

// [Limbs] Enabled. Off, no limb of the player's is hurt and nobody is slowed or weakened.
bool Enabled();

// The limb's condition, 0 (crippled) to 100; 100 for a number that is no limb.
float Condition(void* actor, int limb);

// Takes `points` off a limb, never below 0; the player's lose half. `attacker` may be null. Any thread.
void Damage(void* actor, int limb, float points, void* attacker);

// Whether `points` more on `limb` make the body flinch: it cripples the limb, or strikes a crippled torso.
bool Flinches(void* actor, int limb, float points);

// What the attacker's arms leave of a melee or bare-handed blow's damage: 1 for any other weapon.
float BlowShare(void* attacker, void* weapon);

// What crippled arms add to a gun's spread, for a shooter of that skill (0 to 100).
float ArmSpread(void* actor, bool twoHanded, float skill);

// The limb's name; heals it by `points`, never past whole. Game thread.
const char* Name(int limb);
// How much of the player's health is gone, 0 to 1, and whether a drug's withdrawal is felt.
float HealthLost(void* actor);
bool Withdrawn(void* actor);
void Heal(void* actor, int limb, float points);

// The player is about to use an item or is casting: what it heals mends limbs too. `shares` is false for a Stimpak, whose
// own effect gives every limb its tenth.
void NoteMedicine(bool shares);

// The sound of a concussion, from a bodyparts sidecar.
void ReadSidecar(const Json& doc);

// The player slept: every limb is whole again, the followers' too. Game thread.
void Rest();

// Hooks falls and running and starts the tick; once the game's data is loaded.
void Install();

// A load or a new game: who is slowed is looked at anew.
void Forget();

// A save has loaded: with crippling off, limbs it left hurt are healed.
void Loaded();

}  // namespace tesruntime::limbs
