// Test runs only: a jump at a long frame step rises as high as it does in play.
// See: docs/commentary/headless_testing.md#a-jump-is-as-high-as-in-play

#pragma once

namespace tesruntime {

// Sets the engine's jump height for the player's next jump at the running frame step; call before each Jump press.
void JumpHighAsInPlay();

// The game step one frame makes now, in ms (0: unknown).
float FrameStepMs();

}  // namespace tesruntime
