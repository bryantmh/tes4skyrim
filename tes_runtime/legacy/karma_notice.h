// Fallout's karma notice on screen: the change's icon beside its text, at the
// top left for two seconds, as PlayerCharacter::RewardKarma queues it (FNV
// 0x0094fd30, QueueUIMessage with an icon and 2.0 s). Skyrim's own notice
// carries no picture, so this is an overlay menu of our own,
// Interface/fallout_karma.swf, which packaging composes from the Fallout
// install's icons (tools/generators/gen_fallout_karma_swf.py).
// See: docs/commentary/tes_runtime_karma.md#notice

#pragma once

namespace tesruntime {

// The four notices, in the movie's icon order (Icon0 .. Icon3).
enum class KarmaNotice { kMinorGained, kMajorGained, kMinorLost, kMajorLost };

// Shows `text` beside notice `kind`'s icon. False, and nothing shown, when
// the movie is not installed or the menu could not register: the caller then
// shows Skyrim's own text notice. Game thread.
bool ShowKarmaNotice(int kind, const char* text);

// Closes the notice once its time is up; call often. Game thread.
void TickKarmaNotice();

}  // namespace tesruntime
