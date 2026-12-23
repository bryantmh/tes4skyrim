// Test runs only: a conversation menu's movie advances by game time, as it does at a player's speed.
// See: docs/commentary/headless_testing.md#the-dialogue-menu-fades-on-game-time

#pragma once

namespace tesruntime {

// Advances the movie of `menu`'s class by the frame's fixed step when that is longer than the real time it is given.
// Takes effect once; later calls do nothing.
void RunMovieOnGameClock(void* menu);

}  // namespace tesruntime
