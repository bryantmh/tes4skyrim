// Hold to skip for the movies scripts play (Game.PlayBink). Skyrim's own skip needs its input poll, which runs on
// the main thread, and that thread waits for as long as the movie plays; so the movie's thread reads the key here,
// and a prompt over the picture names it and fills while it is held.
// See: docs/commentary/tesgameselect.md#skipping

#pragma once

namespace tesruntime {

// Hooks the movie player; false leaves every movie to play to its end.
bool InstallMovieSkip();

}  // namespace tesruntime
