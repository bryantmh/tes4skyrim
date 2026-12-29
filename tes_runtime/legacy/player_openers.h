// The player character addressing somebody who has no conversation, only a
// greeting: Cyrus says "Excuse me." as he uses them, and then they answer.
// See: docs/commentary/tes_runtime_player_voice.md#openers

#pragma once

namespace tesruntime::mw {

// Reads the sidecars and readies the engine's calls, once the game's data is loaded and before InstallActivation.
void LoadOpeners();

// Whether any loaded game has somebody its hero addresses.
bool AnyOpeners();

// Whether the hero speaks first: `ref`, placed from `base`, is then used once more when he has spoken. Using them
// again meanwhile cuts him short. Main thread.
bool OpenerTakesActivation(void* base, void* ref, void* activator);

}  // namespace tesruntime::mw
