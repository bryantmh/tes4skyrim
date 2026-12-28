# asset_convert/ui/item_icons.py - SkyUI icons and type names for converted items

**Code:** `asset_convert/ui/item_icons.py`, `asset_convert/ui/item_glyphs.py`,
`tes5_import/record_types/item_ui_keywords.py`, `tes_runtime/legacy/item_icons.cpp`,
`tools/release/package_runtime_dll.py`. Tests: `tests/test_item_icons.py`.

## Contents

- [What it fixes](#what-it-fixes)
- [How SkyUI picks an icon and a type name](#how-skyui-picks)
- [The design: keywords, two movies, one runtime hook](#skyui-item-icons)
- [The keywords](#keywords)
- [The movies](#movies)
- [The hook script](#hook-script)
- [The runtime loader](#runtime-loader)
- [Known limits](#known-limits)

<a id="what-it-fixes"></a>
## What it fixes

Skyrim has no slot names for pieces the source games split up, and no gun
type, so SkyUI's item lists showed them wrong:

| Item | Converted slot / type | SkyUI showed |
|---|---|---|
| Oblivion greaves and pants, Morrowind greaves, pants and skirts | 49 (pelvis) | no type, the default icon |
| Morrowind left / right pauldron | 57 / 58 | no type, the default icon |
| Morrowind right gauntlet, bracer or glove | 59 | no type, the default icon |
| Morrowind left gauntlet, bracer or glove | 33 | "Hands", no side |
| Fallout 3 / New Vegas guns | Crossbow anim type (see [guns become crossbows](tes4_export_falloutnv.md#weapons-guns-become-crossbows)) | "Crossbow" |
| Fallout 3 / New Vegas ammunition | bolts | "Bolt" |

Elder Scrolls pieces get our own drawn symbols; Fallout items get the Pip-Boy
picture their record names (`ICON` / `Male.Icon`).

<a id="how-skyui-picks"></a>
## How SkyUI picks an icon and a type name

Read from SkyUI's source (`references/skyui`, cloned from
`github.com/schlangster/skyui`):

- Every item menu (inventory, container, barter, gift) adds three data
  processors to its item list, in order: `InventoryDataSetter` (sets
  `subTypeDisplay`, the type column's text, from form type, weapon type and the
  armor's highest-precedence body slot), `InventoryIconSetter` (sets
  `iconLabel` and `iconColor`), then `PropertyDataExtender` (the config.txt
  rules icon add-ons use).
- With SKSE, every entry carries `keywords`, an object keyed by each keyword's
  EditorID. SkyUI itself reads it (`VendorItemClothing`, the material keywords).
- `InventoryListEntry.initialize` loads ONE icon movie (`iconSource`, from
  SkyUI's config) into each row's `itemIcon` clip; `formatItemIcon` then calls
  `gotoAndStop(iconLabel)` on it and tints its child clips with `iconColor`
  (`changeIconColor`). A label the movie lacks shows nothing useful, so new art
  cannot be reached through `iconLabel` alone.

<a id="skyui-item-icons"></a>
## The design: keywords, two movies, one runtime hook

Nothing of SkyUI's is replaced or patched on disk, so SkyUI updates and
other icon add-ons keep working, and the user installs nothing new.

1. **The importer tags each item** with two keywords of our own: a type
   (`TESRT_Type_<Key>`) and an icon (`TESRT_Icon_<Movie>__<Frame>`). Only
   converted items carry them.
2. **Icon movies hold the art**, one picture per frame label:
   `Interface/TESRuntime/ItemIcons/TESRuntime.swf` (our drawn Elder Scrolls
   symbols, shipped in the SKSE mod) and
   `Interface/TESRuntime/ItemIcons/<plugin>.swf` (Pip-Boy pictures, shipped
   in that Fallout plugin's own archive).
3. **TESRuntime.dll loads `Interface/TESRuntime/item_icons.swf`** into any open
   menu whose movie defines SkyUI's `InventoryIconSetter`. That script wraps
   SkyUI's icon step and row drawing; entries without our keywords pass through
   untouched.

<a id="keywords"></a>
## The keywords

Written by `item_ui_keywords.py`, one KYWD per distinct EditorID, FormID from
`derive_formid` keyed on the EditorID (authored data: the type key, or the
picture's path). A master's keyword with the same EditorID is adopted.

- **Type** comes from the authored record: Morrowind's armor/clothing type
  (`MorrowindWearableType`), Oblivion's biped flags (lower body without upper
  body), Fallout's weapon anim type (`DNAM.FalloutAnimType`, guns only) and
  record type (AMMO).
- **Icon:** Elder Scrolls types name a frame of `TESRuntime.swf`; Fallout items
  name their own Pip-Boy picture in their plugin's movie. The frame name is
  the picture's path below `pipboyimages\`, lowercased, non-alphanumerics as
  `_`.

The type names follow SkyUI's own: armor is named by **body slot**, never by
piece ("Hands" covers gauntlets, bracers and gloves). So gauntlets, bracers and
gloves read Left Hand / Right Hand, pauldrons Left Shoulder / Right Shoulder,
and greaves, pants and skirts Legs. That also covers Morroblivion's 20 skirts,
which are in Oblivion's format, where nothing tells a skirt from pants. The
symbols still differ per piece, as SkyUI's own icons separate armored hands
from cloth gloves. Fallout guns keep a weapon name (Pistol, Rifle, ...): they
replace a wrong weapon type, not a slot. Anim type 8 (Two Hand Handle: the minigun, the Gatling laser,
the flamers, the Rock-It Launcher, New Vegas's CZ57 Avenger, plasma caster and incinerators; 9 records in
Fallout 3, 12 in New Vegas) reads Big Gun, Fallout 3's own name for their skill; without a type it read
SkyUI's Crossbow, the engine weapon type every gun carries.

The type names live in the script movie (`TYPE_LABELS`), not in translation
files: SKSE reads `Interface\Translations\<plugin>_<LANG>.txt` only for
enabled plugins, and the runtime mod has none.

<a id="movies"></a>
## The movies

Every icon movie stops on an empty frame 1; each later frame is labeled and
places one 128 px square sprite (a clipped bitmap fill) named `icon`, so
SkyUI's `changeIconColor` tints it like its own icons. Both art sets are white
on transparent: the Pip-Boy pictures already are (FNV `pipboyimages`, 256 px,
RGB 255, alpha only), and the drawn symbols are made that way.

Each picture is cropped to its drawn (non-transparent) area before it is fitted
to the square. The Pip-Boy pictures carry wide transparent margins, and uncropped
they rendered at a fraction of SkyUI's icon size in game. New Vegas: 516 of the
518 pictures its items name are in its archives, about 4 MB of movie.

<a id="hook-script"></a>
## The hook script

Assembled with `avm1.py`. On load it:

- wraps `InventoryIconSetter.prototype.processList`: after SkyUI's own pass it
  reads each entry's keywords, sets `subTypeDisplay` from the type key, and
  stores the icon movie and frame on the entry;
- wraps `InventoryListEntry.prototype.formatItemIcon`: for a tagged entry it
  hides SkyUI's icon (`_alpha = 0`, bounds kept), centers a row-owned clip
  `TESRT_Icon` on the icon's bounds as a square as wide as their longer side
  (SkyUI's frames differ in bounds; the shorter side of a diagonal crossbow is
  thin), loads the icon movie into it once per
  row, goes to the frame and tints it with SkyUI's own `changeIconColor`;
- calls `InvalidateData` on every open item list so the menu already on screen
  redraws.

Both wraps are guarded, so a second load is a no-op.

<a id="runtime-loader"></a>
## The runtime loader

`item_icons.cpp` polls on a main-thread tick while an item menu is open and, at
UI time, visits every open menu movie. A movie with `_global.InventoryIconSetter`
and `_global.InventoryListEntry` and no `_root.TESRT_ItemIcons` gets
`createEmptyMovieClip("TESRT_ItemIcons", depth)` called on its `_root`, then
`loadMovie("TESRuntime/item_icons.swf")` on the clip that returns. Without
SkyUI the classes are absent and nothing happens.

- `InventoryListEntry` is defined by `skyui/inventorylists.swf`, which the menu
  loads after it opens, so the loader waits for both classes.
- The calls go through `GFxValue::ObjectInterface::Invoke` (Address Library
  82256) on the `_root` value, not `GFxMovieView::Invoke("_root.createEmptyMovieClip")`.
  Measured in game: the view's Invoke by path returned true and made no clip on
  `_root`, because it does not bind `this` to the path's owner.

<a id="known-limits"></a>
## Known limits

- The favorites and crafting menus use their own icon setters and are not
  hooked.
- Our icon fits the bounds of the SkyUI icon it covers, so it follows SkyUI's
  column size and position.
- Verified in game on SkyUI 5.2 SE (headless instance, inventory menu): New
  Vegas guns read Pistol / Rifle / Automatic Rifle and ammo reads Ammo, each with
  its Pip-Boy picture; Morrowind pauldrons, gauntlets, bracers, gloves, greaves,
  pants and skirts show their type and drawn symbol. The container, barter and
  gift menus share the same classes but were not screenshotted.
