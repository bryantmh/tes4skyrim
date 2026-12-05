// A held weapon's extra collision bodies. The engine moves the body on the
// root of the model in an actor's hand onto the holder's biped layer and
// collision group, so the holder's own shots pass through it, and leaves any
// other body alone: a FO3/FNV heavy gun's Backpack kept the weapon layer and
// every round fired inside it died there (the flamer showed no flame).
// See: docs/commentary/tes_runtime_guns.md#held-bodies

#pragma once

namespace tesruntime {

// Gives every body under each model hanging off `weaponBone` its root body's
// collision filter, as the engine gives the root.
void MatchHeldBodies(void* weaponBone);

}  // namespace tesruntime
