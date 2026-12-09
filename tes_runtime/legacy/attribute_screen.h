// The attribute screen: a FO3/FNV start's stand-in for Fallout's SPECIAL book.
//
// Every converted game shares Morrowind's eight attributes. A Fallout start
// has no race or class to set them, so it picks them here: each starts at 40
// with 10 free points (330 in all, a Morrowind start's total), and any may be
// lowered to raise another, each between 10 and 100. Opened again for the same
// character (Fallout's last chance to edit it), it redistributes what the
// character has. A character whose class another game already chose keeps its
// attributes: the request is skipped.
// See: docs/plans/character_sheet.md#special
#pragma once

#include <string>

namespace tesruntime::mw {

// Registers the window, the level-up dialog's movie under its own name.
bool InstallAttributeScreen();

// A converted script's request. The script's own attribute writes the runtime
// has not settled yet are dropped (Fallout resets SPECIAL before its book);
// the screen opens at the next tick in the world, or is skipped.
void AskAttributeScreen();

// Opens a pending screen once the player is in the world. True while one is
// pending or open, so nothing else opens over it.
bool TickAttributeScreen();

bool AttributeScreenOpen();

// A test's `pick`: "<Attribute>" raises it a point, "-<Attribute>" lowers it,
// "OK" confirms once every point is placed. False when the screen is shut or
// the step is not allowed.
bool PickAttributeScreen(const std::string& name);

// Puts each player attribute global back to what the runtime last wrote into
// it, dropping a script's write the runtime has not settled. In
// game_calls_attributes.cpp.
void DiscardAttributeGlobalWrites();

}  // namespace tesruntime::mw
