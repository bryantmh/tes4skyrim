// A pistol in each hand. Neither Fallout has this; the clips are composed by the converter
// (gun_pair_falloutnv.py) and the graph picks them by three more gun classes: the right gun
// fires, the left gun fires, both fire. This part knows who holds a pair, which hands the
// shot under way is for, and keeps a pistol from sharing the hands with anything but a pistol.
// See: docs/commentary/tes_runtime_guns.md#pair

#pragma once

#include <string>

namespace tesruntime {

constexpr int kRightHand = 1, kLeftHand = 2, kBothHands = kRightHand | kLeftHand;

// A gun that can be one of a pair (the one-handed pistol class).
void RegisterPairGun(void* weapon);

// Whether the actor holds a pistol in each hand.
bool HoldsPair(void* actor);

// The hands the shot or press under way is for; the right alone without a pair.
int FiringHands(void* actor);
void SetFiringHands(void* actor, int hands);

// The pair's index into the converter's GUN_CLASSES for `hands`.
int PairClass(int hands);

// Once per HUD tick, on the main thread: what the player's hands may hold.
// See: docs/commentary/tes_runtime_guns.md#pair-equip
void KeepPair(void* player);

// Resolves the equip slots and natives; without them a second pistol cannot be equipped.
bool InstallGunPair();

}  // namespace tesruntime
