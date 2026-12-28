// SkyUI icons and type names for converted items.
//
// While an item menu is open, any open movie that defines SkyUI's InventoryIconSetter and InventoryListEntry
// classes and has no
// `_root.TESRT_ItemIcons` gets that clip, with Interface/TESRuntime/item_icons.swf loaded into it. That script
// reads the type and icon keywords the converter gave each item. Without SkyUI the class is absent and nothing
// is loaded.
// See: docs/commentary/asset_convert_ui_item_icons.md#runtime-loader

#pragma once

namespace tesruntime {

// Resolves the movie calls; false (logged) when one is missing.
bool InstallItemIcons();

// After DataLoaded: starts the tick that equips open item menus.
void StartItemIconsTick();

}  // namespace tesruntime
