// The key hints for Redguard's ropes: "Grab rope" while one is in reach, and
// how to swing, climb, leap off and let go while the player hangs on it. They
// name the controls the player has bound, for the device used last, in an
// overlay menu of its own (no pause, no input), Interface/redguard_rope_prompt.swf.
// See: docs/commentary/tes4_export_redguard.md#rope-prompt

#pragma once

#include <cstddef>

namespace tesruntime::redguard {

enum class RopePrompt { kNone, kNear, kHeld };

// Where a ButtonEvent holds its value; the seconds it was held follow at +4.
std::size_t ButtonValueOffset();

// Watches which device the player uses, through the CanProcess of JumpHandler's
// `vtable`, which is handed every input event; false when it cannot be hooked.
bool InstallRopePrompt(void** vtable);

// What the player can do now, told each physics step; it lapses when no step tells it again.
void TellRopePrompt(RopePrompt prompt);

}  // namespace tesruntime::redguard
