// What the player's character says outside a conversation, as Redguard's Cyrus
// does: of an item looked at closely (the inventory's zoom, a book opened, a
// script's ShowItem), when hurt, killed or parrying, and when he strikes
// somebody unarmed.
// See: docs/commentary/tes_runtime_player_voice.md#remarks

#pragma once

#include "skse_abi.h"

namespace tesruntime {

// Hooks what the remarks answer to; `sound` is whether a recording can be played.
void InstallRemarks(SKSEMessagingInterface* messaging, bool sound);

// Reads the sidecars, once the game's data is loaded.
void LoadRemarks();

}  // namespace tesruntime
