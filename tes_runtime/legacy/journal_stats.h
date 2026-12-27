// The converted games' statistics on Skyrim's own statistics page, in the pause menu:
// a category per game, one for the character, and each realm's bounty among the holds'
// under Crime. The stats window keeps showing them too.
// See: docs/commentary/morrowind_runtime.md#journal-statistics

#pragma once

namespace tesruntime::mw {

// Starts watching for the pause menu: every game's rows, whether or not it has the stats window.
void InstallJournalStats();

}  // namespace tesruntime::mw
