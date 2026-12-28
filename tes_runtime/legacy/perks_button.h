// The ways out of Skyrim's perks menu, laid over it while it is open: two key hints of
// Interface/morrowind_perks_button.swf. The character sheet's stands in the screen's bottom-left
// corner, over Enderal's Hero Menu too, and opens its window over the perks; the same again goes
// back to them. More Perks' in the bottom-right turns them into the trees of the other skills and back
// again, with the game's own Cancel beside it over those trees. In VR both stand in the menu's own bar.
// See: docs/commentary/morrowind_runtime.md#perks-button

#pragma once

namespace tesruntime::mw {

// What the player asked for since the last tick.
struct PerksClicks {
    bool sheet = false;
    bool more = false;
};

// What the hints lead to now: whether each can open, whether the sheet is open, and whether More Perks' trees are.
struct PerksWindows {
    bool sheet = false;
    bool sheetOpen = false;
    bool more = false;
    bool trees = false;
};

// Registers the hints.
bool InstallPerksButton();

// The sheet's hotkey (a virtual-key code), shown on the key cap from the next time the button shows.
void SetPerksButtonKey(int hotkey);

// Whether Skyrim's perks menu is open.
bool PerksMenuOpen();

// Shows the hints while the perks menu or the Hero Menu is open, and hides them after. While the
// sheet is open its hint is labelled for going back and the other is hidden.
PerksClicks TickPerksButtons(const PerksWindows& windows);

}  // namespace tesruntime::mw
