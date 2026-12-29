// "Hold [E] to skip" over a movie: Skyrim's menus stand still while one plays, so it is drawn on the movie's own
// frame. The key's cap fills from the left while the key is held.
// See: docs/commentary/tesgameselect.md#skipping

#pragma once

#include <string>

namespace tesruntime {

// Resolves the renderer; false when there is none to draw with.
bool InstallSkipPrompt();

// Draws the prompt for `key` (UTF-8) on the bound render target, `shown` and `filled` from 0 to 1.
void DrawSkipPrompt(const std::string& key, float shown, float filled);

// Drops the prompt's picture once the movie is over.
void ForgetSkipPrompt();

}  // namespace tesruntime
