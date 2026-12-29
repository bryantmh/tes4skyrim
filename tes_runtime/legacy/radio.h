#pragma once

struct SKSEMessagingInterface;

namespace tesruntime::mw {

// Starts looking, once a second, for stations that come into and go out of the player's reach, and hears the scripts
// that start one.
void StartRadio(SKSEMessagingInterface* messaging);

}  // namespace tesruntime::mw
