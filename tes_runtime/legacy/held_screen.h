// One full-screen menu melting into the next: the screen as it is now stays in view, over whatever closes and
// opens beneath it, and dissolves once the next menu is there. Skyrim VR, whose menus are places rather than
// pictures, fades to black and back instead, as its perks menu does by itself when it moves the player.
// See: docs/plans/more_perks.md#transition

#pragma once

namespace tesruntime::mw {

// Resolves the renderer, or VR's fade; false leaves the menus to open and close by themselves.
bool InstallHeldScreen();

// Keeps the screen as the next frame leaves it and calls `change`, which puts the next menu beneath it. From the
// frame `ready` answers true the kept screen dissolves. In VR it only fades to black; the caller does the rest.
void HoldScreen(void (*change)(), bool (*ready)());

// VR: whether the screen is black by now, and fading back in.
bool ScreenBlack();
void ShowScreen();

// Whether a held screen is still in view.
bool HeldScreenShows();

// Draws it, from the draw of a menu that lies over all the changing ones.
void DrawHeldScreen();

}  // namespace tesruntime::mw
