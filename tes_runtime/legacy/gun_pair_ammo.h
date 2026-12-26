// Ammo for each gun of a pair. The engine equips one ammo; that one is the right gun's. The left gun's is kept
// here: the inventory's left-hand equip chooses it, its row carries the engine's own left mark, and it goes with
// the left gun. A round only one of the two guns takes goes to that gun whichever button is used.
// See: docs/commentary/tes_runtime_guns.md#pair-ammo

#pragma once

#include <cstdint>
#include <string>
#include <vector>

struct SKSESerializationInterface;

namespace tesruntime {

// The round the pair's left gun loads from `rounds`, the ones it takes: the chosen one while it is carried, else
// one the player carries, which is then the chosen one. Null when none is.
void* LeftRound(void* player, const std::vector<void*>& rounds);

// Once per HUD tick, on the main thread: ammo equipped past the inventory (a favorite, a script) goes to the gun it
// fits, and a left gun that has moved to the right hand takes its round along.
void KeepPairAmmo(void* player);

// A row's `equipState` for a round while a pair is held (0 none, 2 left, 3 right, 4 both); -1 for anything else.
int PairRoundState(void* form);

// Hears the inventory's item clicks.
bool InstallPairAmmo();

// The left gun and its round: a load leaves the left hand empty, and both are put back.
void PairAmmoSave(SKSESerializationInterface* intfc);
bool PairAmmoLoadRecord(SKSESerializationInterface* intfc, std::uint32_t type, const std::string& body);
void PairAmmoRevert();

}  // namespace tesruntime
