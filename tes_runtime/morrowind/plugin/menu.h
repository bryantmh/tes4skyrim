// Morrowind's windows, built on the shared CustomMenu (common/custom_menu.h).
//
// What the fields say and what a click means belongs to each window's owner --
// conversation.cpp for dialogue, stats_sheet.cpp and levelup_menu.cpp for the
// character windows -- which registers itself through MenuInput. This file adds
// the dialogue window's calls, key binding names, and the rules for when a
// window may open.
// See: docs/commentary/morrowind_runtime.md#menu-registration

#pragma once

#include <cstddef>
#include <cstdint>
#include <string>

#include "custom_menu.h"

namespace tesruntime::mw {

using ::tesruntime::CustomMenu;
using ::tesruntime::EngineMenu;
using ::tesruntime::EngineMenuObject;
using ::tesruntime::EngineMenuOpen;
using ::tesruntime::EngineMenusQueryable;
using ::tesruntime::MenuInput;
using ::tesruntime::MovieGetText;
using ::tesruntime::MovieInvoke;
using ::tesruntime::MovieSetNumber;
using ::tesruntime::MovieSetText;
using ::tesruntime::PausingMenuCount;

// The dialogue window, Interface/morrowind_dialogue.swf.
CustomMenu& DialogueMenu();

// The dialogue window's calls, which conversation*.cpp make throughout.
bool InstallMenu();
void OpenMenu();
void CloseMenu();
void SetMenuText(const char* variable, const char* text);
void SetMenuNumber(const char* path, double value);
bool GetMenuNumber(const char* path, double* out);
bool InvokeMenuNumber(const char* path, const double* args, std::size_t count,
                      double* result);
void SetMenuInput(const MenuInput& input);
bool MenuInstalled();
const char* MenuName();

// The name of the key or mouse button the player bound to Skyrim's gameplay
// user event `userEvent` ("Forward", "Activate"), or "None" when unbound, as
// OpenMW names an action binding.
std::string BoundKeyName(const char* userEvent);

// A pausing menu the runtime asked to open, from the asking call until the
// engine opens it (or a few seconds pass). TES3 opens a menu at once, so its
// scripts must be in menu mode from the asking frame on; the engine opens
// ours a frame or more later, and a chargen script that waits on `MenuMode`
// would race through every menu in that gap. ForgetOpenedMenus drops the
// ones now open; it runs every frame, so a menu is forgotten while it shows.
// See: docs/commentary/morrowind_runtime.md#the-tick-stops-while-the-game-is-paused
void NoteMenuOpening(const char* name);
void ForgetOpenedMenus();
bool MenuOpening();

// The player is being moved. TES3 moves them at once, so a script's
// `PositionCell` then `ForceGreeting` talks at the destination; the engine
// lands the move a frame or more later and closes a menu opened before it.
// Menus asked to open from here wait until the move's loading screen has come
// and gone, or a second passes with none; ReleaseHeldMenus, run every frame,
// opens them. A held menu counts toward MenuOpening, as it would be open in TES3.
void HoldMenusForPlayerMove();
void ReleaseHeldMenus();
// Whether a player move is still landing, as the hold above measures it.
bool PlayerMovePending();

}  // namespace tesruntime::mw
