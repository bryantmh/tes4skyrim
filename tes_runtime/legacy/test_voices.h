// Test runs only: a voice line that was cut short falls silent by game time, as it does at a player's speed.
// See: docs/commentary/headless_testing.md#a-cut-line-ends-on-game-time

#pragma once

#include <cstdint>
#include <functional>
#include <string>
#include <vector>

namespace tesruntime {

// Takes what a response's start cost beyond a player's wait off its countdown, and ends its voice with it: the voice file
// is read, and its sound played, in real time.
// See: docs/commentary/headless_testing.md#a-response-starts-on-game-time
// See: docs/commentary/headless_testing.md#a-voice-ends-with-its-countdown
void StartVoicesOnGameTime(unsigned gameMs);

// Stops the audio of every line cut short at least its own length ago; `gameMs` is the game clock.
void EndCutVoices(unsigned gameMs);

// Puts the audio listener at the player (x, y, z) when it is far from them: the audio thread moves it in real time.
// See: docs/commentary/headless_testing.md#the-listener-stays-with-the-player
void KeepListenerAt(const float* player);

// Calls `fn` for every actor a line is set up on, with that line: its subtitle comes only once its voice plays.
// See: docs/commentary/headless_testing.md#a-line-over-before-its-voice-is-read
void EachLineOnLips(const std::function<void(void* actor, const std::string& text)>& fn);

// A line set up on a speaker: the speaker's FormID and its text.
struct BegunLine {
    std::uint32_t speaker;
    std::string text;
};

// The lines set up since the last call. One read late is cut to a moment, and is over before the next look.
// See: docs/commentary/headless_testing.md#a-line-over-before-its-voice-is-read
std::vector<BegunLine> TakeBegunLines();

// Stops every one-shot sound the engine still holds after its own length of game time.
// See: docs/commentary/headless_testing.md#a-sound-ends-on-game-time
void EndOverdueSounds(unsigned gameMs);

// Lets the audio thread keep the pace of the test clock.
// See: docs/commentary/headless_testing.md#the-audio-thread-on-the-test-clock
void QuickenAudio();

}  // namespace tesruntime
