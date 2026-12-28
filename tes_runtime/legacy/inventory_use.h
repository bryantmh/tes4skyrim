// What a click on an inventory item does when the item is a tool with a window
// of its own: alchemy apparatus and repair tools. InventoryMenu's ItemSelect
// callback is swapped once, as the menu registers it, and each feature is
// asked in turn; an item nobody takes goes to the engine.
// See: docs/commentary/tes_runtime_alchemy.md#alchemy-apparatus

#pragma once

namespace tesruntime {

// Handles a click on `form`; false leaves it to the next feature.
using UseItemFn = bool (*)(void* form);

// Adds a handler and swaps the callback in with the first one. False when an address is missing.
bool OnInventoryUse(UseItemFn handler);

// The item the open inventory has highlighted, or null. Works once a handler was added.
void* HighlightedItem();

// Does what a click on `form` in the inventory does; false when no handler takes it.
bool UseItem(void* form);

// Whether the click being handled is the left hand's equip. From a handler only.
bool ClickedLeftHand();

// Rebuilds every row of the open inventory.
void RefreshInventory(void* owner);

// Closes the inventory the way its own full exit does, the TweenMenu under it included. From a handler only.
void LeaveInventory();

}  // namespace tesruntime
