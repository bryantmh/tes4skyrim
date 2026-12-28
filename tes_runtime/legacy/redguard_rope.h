// Redguard's ropes: the player hangs on a rope, climbs it, pumps a swing and
// lets go with the swing's momentum, as Cyrus did. Papyrus (TMRgMove) names the
// ropes near him ("RGRopeNear"/"RGRopeFar", strArg "x|y|z|length": a rope's top
// and length, numArg a jump's height; "RGRopeClear") and passes on Activate
// ("RGRopeActivate"); the Jump key is read natively. A jump or a let-go catches the rope his hands pass.
// Each physics step the player's character controller is given the velocity
// that carries it to the hold point on the swinging rope, so
// collision and the release's flight are Skyrim's own physics.
// See: docs/commentary/tes4_export_redguard.md#movement

#pragma once

#include "skse_abi.h"

namespace tesruntime {

namespace redguard {

// Listens for TMRgMove's rope events; false when the listener cannot be added.
bool InstallRopes(SKSEMessagingInterface* messaging);
// A loaded or new game: no rope held, no flight under way.
void RevertRopes();

// The player took off from the ground: a rope the hands pass is caught until the landing.
void PlayerJumped();
// One physics step of the player's character controller; true when the
// player is on a rope or just let go of one and the step's velocity was written.
bool RopeSteer(void* controller);

}  // namespace redguard
}  // namespace tesruntime
