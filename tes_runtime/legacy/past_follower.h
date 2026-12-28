// The test runner's walk past a companion who stands in the player's way.
// See: docs/commentary/headless_testing.md#a-follower-in-the-way

#pragma once

namespace tesruntime::mw::gamecalls {

// Places the player past a follower standing within reach, to its far side; false when none does.
bool PlayerPastFollower();

}  // namespace tesruntime::mw::gamecalls
