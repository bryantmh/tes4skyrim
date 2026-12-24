// Test runs only: a voice line that was cut short falls silent by game time, as it does at a player's speed.
// See: docs/commentary/headless_testing.md#a-cut-line-ends-on-game-time

#pragma once

namespace tesruntime {

// Stops the audio of every line cut short at least its own length ago; `gameMs` is the game clock.
void EndCutVoices(unsigned gameMs);

}  // namespace tesruntime
