// How an NPC fights with a gun, by New Vegas's rules: it keeps to the gun's authored range
// (CombatUtilities::ComputeOptimalWeaponRanges, @fnv 0x009a9180) and pulls the trigger whenever the gun is ready and
// its own delay since the last single shot is over (CombatProcedureAttackRanged::Update, @fnv 0x009d0a30).
// See: docs/commentary/tes_runtime_guns.md#npc-fire-rate

#pragma once

namespace tesruntime {

struct GunTraits;

bool InstallNpcFire();

// The NPC fired one shot of its gun: the delay to the next one starts.
void NpcFireNote(void* actor, const GunTraits& gun);

// A round left the gun of an NPC or creature: a Melee Only one may put it away and close in.
void NpcShotNote(void* actor);

}  // namespace tesruntime
