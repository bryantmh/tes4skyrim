// An NPC gunner's iron sights, by New Vegas's rule (HighProcess::AimAtTarget,
// @fnv 0x008f74c0): aimed while the target is farther than the gun's Sight
// Usage times fCombatIronSightsRangeMult, from the hip up close.
// See: docs/commentary/tes_runtime_guns.md#npc-sights

#pragma once

namespace tesruntime {

// An NPC is about to fire its gun: the rule is applied, and the shot's clip chosen.
void NpcAimNote(void* actor);

// Moves every noted NPC's pose towards its aim. Main thread, several times a second.
void NpcAimTick();

// Whether the NPC fires down the sights, which tightens its spread.
bool NpcAims(void* actor);

}  // namespace tesruntime
