// FO3/FNV terminals on Fallout's terminal screen (Interface/fallout_terminal.swf).
//
// A converted terminal's script sends the mod event "FalloutTerminal" from its
// reference; the screen then shows that terminal as the game's ComputersMenu
// does, and hands each picked item's result script back to the script by
// number. Everything it shows comes from <plugin>.terminals.json.
// See: docs/commentary/tes_runtime_terminals.md

#pragma once

#include "skse_abi.h"

namespace tesruntime::fallout {

// Reads every terminals sidecar; at load, before DataLoaded.
void LoadTerminals();

// Resolves the sidecars' forms, registers the screen and starts listening for
// the mod event; at DataLoaded. False, logged, when any part is missing.
bool InstallTerminals(SKSEMessagingInterface* messaging);

// Whether `base` is a converted terminal's base form; after InstallTerminals.
bool IsTerminal(void* base);

// The test runner's `pick <text>`: clicks the screen's row reading `text`
// (without its "> "), once the screen has finished typing. False while there
// is no such row, so the runner tries again.
bool TestPick(const char* text);

}  // namespace tesruntime::fallout
