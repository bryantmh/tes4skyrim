// What the race menu alone does to the player's looks, for a script (TMRgStart), which sets the rest through SKSE:
// "RGOwnRace", sent by a race, makes it the player's own, not one changed into; "RGWearTints", sent by a face
// preset's NPC, gives him its skin tone and face paint; "RGRebuild" draws him anew.
// See: docs/commentary/tes4_export_redguard.md#new-character

#pragma once

#include "skse_abi.h"

namespace tesruntime::redguard {

bool InstallLook(SKSEMessagingInterface* messaging);

}  // namespace tesruntime::redguard
