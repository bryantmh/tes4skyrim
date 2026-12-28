// Test runs only: a voice line that was cut short falls silent by game time, as it does at a player's speed.
// See: docs/commentary/headless_testing.md#a-cut-line-ends-on-game-time

#pragma once

namespace tesruntime {

// Takes what a response's start cost beyond a player's wait off its countdown: the voice file is read in real time.
// See: docs/commentary/headless_testing.md#a-response-starts-on-game-time
void StartVoicesOnGameTime(unsigned gameMs);

// Stops the audio of every line cut short at least its own length ago; `gameMs` is the game clock.
void EndCutVoices(unsigned gameMs);

}  // namespace tesruntime
