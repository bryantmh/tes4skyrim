// A gun's attack loop sound (WEAP NAM7, TESObjectWEAP::attackLoopSound):
// New Vegas plays it while an automatic weapon sustains fire, the only fire
// sound the flamer and the minigun author. It starts on the press and stops
// on the release or when the fire ends (out of rounds, a reload, a sheathe).
// See: docs/commentary/tes_runtime_guns.md#attack-loop-sound

#pragma once

namespace tesruntime {

// Starts `weapon`'s attack loop at `actor` unless one already plays. Main thread.
void StartAttackLoop(void* actor, void* weapon);

// Stops the actor's attack loop, if any; safe from any thread.
void StopAttackLoop(void* actor);

}  // namespace tesruntime
