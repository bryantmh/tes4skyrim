// Gun parts: a gun clip raises its own stem as an event, and the weapon
// mesh holds a NiControllerSequence of that name (the magazine, slide,
// bolt tracks lifted out of the FNV clip). This starts that sequence the
// way ObjectReference.PlayGamebryoAnimation does: the NiControllerManager
// on the weapon root, its name map, NiControllerSequence::Activate.
// (docs/commentary/asset_convert_falloutnv.md#gun-parts)

#pragma once

#include <cstdint>

namespace tesruntime {

// Resolves the engine entry points. False when one is missing.
bool InstallParts();

// Starts the sequence named `tag` (a BSFixedString's pointer) on the weapon
// attached to the actor's first-person 3D when the name ends in the
// first-person suffix (the first-person clips raise it), else on the one
// attached to its third-person 3D, in each of `hands` (gun_pair.h). Returns the number started.
int PlayPartSequence(void* actor, void* tag, int hands = 1);

// A drawn weapon's tread (the Ripper's chain): `drawn` starts the weaponDraw
// sequence, else the weaponSheathe rest, on the third-person weapon and the
// first-person one ("_1st"), whatever the weapon is. Returns the number started.
// (docs/commentary/asset_convert_falloutnv.md#treads)
int PlayTreadSequence(void* actor, bool drawn);

}  // namespace tesruntime
