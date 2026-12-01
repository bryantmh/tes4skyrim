// FNV's terminal hacking puzzle (HackingMenu) on the terminal screen's
// hacking layer: the words, the junk, the bracket pairs, the likeness log, the
// attempts and the lockout, ported from the FNV decomp.
// See: docs/commentary/tes_runtime_terminals.md#hacking

#pragma once

#include <cstdint>
#include <string>

#include "custom_menu.h"
#include "json.h"

namespace tesruntime::fallout {

// How a puzzle stands after a tick.
enum class HackOutcome {
    Playing,    // still guessing, or showing a result
    Granted,    // the password was found and its message shown: open the terminal
    LockedOut,  // the last attempt failed: the terminal is locked out
};

// A sidecar's `hacking` block: its settings, and its words when no earlier
// sidecar gave any (masters load first, so a plugin without a dictionary of
// its own uses its master's).
void LoadHacking(const Json& block);

// Starts on `screen`: a puzzle of `length`-letter words for a terminal of lock
// level `difficulty` (0..4) and the player's Science `science`, or the locked
// display when `lockedOut`; a hovered word types out at `letterMs` a letter.
// False when there are no words of that length.
bool StartHack(CustomMenu& screen, int length, int difficulty, float science, bool lockedOut, unsigned letterMs);

// Whether the hacking layer is showing.
bool HackActive();

// The menu's input while it is; stage pixels.
void HackHover(double x, double y);
void HackClick(double x, double y);

// The puzzle's clock; each outcome other than Playing is reported once.
HackOutcome HackTick(std::uint64_t nowMs);

// The test runner's player, one move: an unused bracket pair while more than
// one word fits, else the fitting word whose worst answer leaves the fewest.
// False when there is nothing to do.
bool HackSolveStep();

// Blanks the hacking layer.
void EndHack();

}  // namespace tesruntime::fallout
