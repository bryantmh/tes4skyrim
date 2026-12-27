// Fallout's panel beside the character sheet: a tab each for the player's
// limbs (the Vault Boy), radiation, factions and the radio, over one list of
// rows. A tab shows only where its game's data is loaded.
// See: docs/commentary/tes_runtime_side_panel.md

#pragma once

#include <functional>
#include <string>
#include <vector>

#include "menu.h"

namespace tesruntime::mw::side_panel {

// One line of a page; `lit` marks the one chosen or playing.
struct Row {
    std::string name;
    std::string value;
    bool lit = false;
    // What a click does, on the UI thread; empty for a line that only tells.
    std::function<void()> click;
    // Drawn faint: a station out of reach.
    bool faint = false;
};

struct Page {
    std::vector<Row> rows;
};

// An item the player carries, as a page lists it.
struct CarriedItem {
    std::string name;
    int count = 0;
};
CarriedItem Carried(void* form);

// Uses an item as from the inventory. UI thread.
void UseItem(void* form);

// `text` over rows of a page's width.
std::vector<std::string> Wrapped(const std::string& text);

// Fills the panel in the sheet's movie, or hides it with no page to show. UI thread.
void Push(CustomMenu& menu);

// Fills it again when what it shows has changed. UI thread.
void Tick(CustomMenu& menu);

// A click at a stage point; true when the panel took it.
bool Click(double x, double y);

// ------------------------------------------------------------- the limb page ----

bool LimbsShown();
Page LimbPage();
// The Vault Boy, by the limbs and health of the moment; hidden on another page.
void DrawVaultBoy(CustomMenu& menu, bool shown);
// The Vault Boy's state, so a change draws him again.
std::string VaultBoyState();
// A click on one of his limbs.
bool ClickVaultBoy(double x, double y);

// --------------------------------------------------------- the factions page ----

// New Vegas is loaded, whoever knows the player yet.
bool FactionsShown();
Page FactionsPage();

// ------------------------------------------------------------ the radio page ----

bool RadioShown();
// The stations found, the one tuned to lit, one out of reach faint; a click tunes to one or turns it off.
Page RadioPage();

}  // namespace tesruntime::mw::side_panel
