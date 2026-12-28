// Fallout karma. The player's karma is each Fallout plugin's TES4Karma global,
// which converted conditions read and converted scripts change; this keeps the
// one value behind them all in the dialogue state (so it rides the co-save),
// takes a script's change the way Fallout's PlayerCharacter::RewardKarma does
// (FNV 0x0094fd30: clamped, a minor or major notice with its icon, a sound),
// and writes the result back to every global. The character sheet lists it.
// See: docs/commentary/tes_runtime_karma.md

#pragma once

#include <string>

namespace tesruntime::mw {

// The karma settings in effect: the loaded sidecars' `karma.<setting>` rows
// (each plugin's GMSTs over Fallout3.exe's defaults), else Fallout3.exe's.
struct KarmaSettings {
    float min = -1000.0f;
    float max = 1000.0f;
    float threshold = 250.0f;
};
KarmaSettings LoadKarmaSettings();

// What a script's change does: the karma it leaves, the notice it shows (its
// setting, "sKarmaMinorGained" .. "sKarmaMajorLost", and its kind 0 .. 3 in
// that order, karma_notice.h's), and whether it went up.
struct KarmaChange {
    float value = 0.0f;
    const char* notice = "";
    int kind = 0;
    bool up = false;
};

// RewardKarma's rule on `current` and a change `delta` (non-zero): the change
// is clamped to the range, a change under the threshold is minor, and one past
// a cap already reached moves nothing (the notice still shows).
KarmaChange ApplyKarmaChange(float current, float delta, const KarmaSettings& settings);

// Whether a loaded sidecar defines karma (a `karma.global` row).
bool KarmaActive();

// The player's karma: the stored value, else the first global's.
float KarmaValue();

// Settles every karma global once: adopts what scripts changed since the last
// call, applies it, notices and sounds through the hooks, and writes back.
void SyncKarma();

// Starts the player's karma over at 0, with no notice. Game thread.
void ResetKarma();

}  // namespace tesruntime::mw
