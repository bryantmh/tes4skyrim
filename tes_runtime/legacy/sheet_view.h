// What the character sheet draws and does while it is open: the attributes at the left, a tab per topic and its
// page of lines at the right (sheet_page.h), in the movie tools/generators/gen_sheet_swf.py writes.
// See: docs/commentary/tes_runtime_side_panel.md

#pragma once

#include "custom_menu.h"

namespace tesruntime::mw::sheet {

// Fills `menu`'s movie. Each time it opens; the rest act on the menu opened last. All on the UI thread.
void Open(::tesruntime::CustomMenu& menu);
void Close();
void Tick();

// The mouse, in stage pixels.
void Hover(double x, double y);
void Click(double x, double y);
void Release();
void Wheel(double x, double y, double delta);

// A menu control by its user event (Up, Down, Left, Right), from the keyboard or a controller; false for any other.
bool Press(const char* event);

}  // namespace tesruntime::mw::sheet
