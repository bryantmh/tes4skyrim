// Gun routing: a WEAP listed in a *.guns.json sidecar gets hand type 13 and
// the iGun* graph variables the patched humanoid graphs branch on.
//
// The engine computes a hand type from the equipped form (one function,
// every caller patched) and writes it into the graph through one setter
// (also every caller patched); the setter hook writes the gun's class,
// reload letter, attack and clip size right after it. iGunAuto is the
// button: only the press and the release write it.
// Two callers keep the vanilla answer: the GetEquippedItemType condition
// function, which the attack IDLE tree uses to pick crossbowAttackStart,
// and the Papyrus native of the same name
// (docs/commentary/asset_convert_falloutnv.md#attack-event-idle-tree).

#pragma once

#include <cstdint>

namespace tesruntime {

// Loads the sidecars and installs both hooks. False when there is nothing
// to route or an address is unresolved.
bool InstallGuns();

// After DataLoaded: resolves every sidecar entry to its runtime form.
void ResolveGunForms();

// Writes an int variable on every behavior graph of the actor (the
// player's third and first person) through the engine's own
// SetVariableInt; the number of graphs written.
int SetActorGraphInt(void* actor, const char* name, int value);
int SetActorGraphFloat(void* actor, const char* name, float value);

// What GetEquippedItemType answers on this thread: a gun is a crossbow, unless it is to be a one-handed sword; an
// empty hand is empty, unless it is to be the crossbow's other hand.
enum class ItemTypes { kOwn, kOneHanded, kBothHands };
void AnswerItemTypes(ItemTypes types);

struct GunTraits;

// The aim blend (0 hip .. 1 iron sights) of the actor's poses, and which of its
// fire clips the next shot plays; a view whose iron-sight clips the gun bars
// keeps the hip's. Graph 0 is the third-person body's, 1 the first-person arms'.
// See: docs/commentary/tes_runtime_guns.md#sight-flags
void SetActorAim(void* actor, const GunTraits& gun, float blend);
void SetActorAimClips(void* actor, const GunTraits& gun, bool aimed);

// Resolves the two setters SetActorGraph* call, for a caller that needs them
// without guns loaded; false when one is missing.
bool ResolveGraphSetters();

// A routed gun with the Fallout hand type (not a Morrowind thrown weapon).
bool IsFalloutGun(void* weapon);

// Writes the gun's hand type on both hands and its iGun* values on every graph
// of the actor; false when `weapon` is not a routed gun.
bool ApplyGunHand(void* actor, void* weapon);

}  // namespace tesruntime
