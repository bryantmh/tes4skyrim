# Fallout crafting recipes

**Code:** `tes4_export/record_types/recipe_falloutnv.py`,
`tes5_import/record_types/recipe_falloutnv.py`,
`script_convert/commands_falloutnv.py` (`show_recipe_menu`),
`script_convert/static_scripts/TES4_Recipes.psc`, `TES4_RecipeBundle.psc`.

FNV's recipes become Skyrim `COBJ` records, crafted in Skyrim's own crafting
menu. No runtime DLL is involved.

## <a id="records"></a>Source records

FalloutNV.esm has 105 `RCPE` and 10 `RCCT` (3 benches: Campfire 36 recipes,
Workbench 32, ReloadingBench 37; the rest are sub-categories). Only bit 0 of
the category's DATA byte marks a sub-category: the benches hold 0, 60 and 254,
the sub-categories 1, 107 and 255. 14 recipes have
2-4 outputs. Skill requirements: Repair 39, Science 31, Survival 30,
Explosives 3, Medicine 1. Conditions are only `HasPerk` (17) and `GetHasNote`
(9). Caps are Skyrim gold in recipes as everywhere else.

## <a id="items"></a>Money, chips, cards and weapon mods

`CMNY` (NCR and Legion money), `CHIP`, `CCRD` and `IMOD` are inventory items
with their own signatures. They are exported as `MISC`, so containers, placed
references, scripts and recipes treat them as any item. A weapon mod is only the
item: attaching it to a weapon is not converted. An older export wrote these
types to their own files; the export deletes those, since the import reads every
type file in the folder and would see the items twice. Fallout3.esm has no
`RCPE`: its workbench is an ordinary script.

## <a id="benches"></a>Benches

- **Campfire** shares Skyrim's cooking pot: its recipes carry `CraftingCookpot`,
  so its menu is the cooking pot's list (user decision: campfires and cooking
  pots are the same list).
- **Every other category** gets its own keyword.
- Every category gets an invisible furniture copied from vanilla
  `CraftingCookingPotInvisible` (its mesh, `FNAM` 2 and `KNAM` ActorTypeNPC,
  which all vanilla crafting furniture carries), and **one persistent placed
  reference** of it, `TES4BenchRef<category>`. That reference copies the cell and
  position of the category's first interior activator, 10,000 units lower so the
  crosshair never finds it.
- `ShowRecipeMenu <category>` activates that reference. Skyrim opens the
  crafting menu at once, wherever the reference stands and wherever the player
  is, with no animation, which is how FNV's menu behaves. The authored activators
  keep their models, sounds and tutorial checks.
- A sub-category has no Skyrim equivalent. The menu (`craftingmenu.swf`) has
  only two item categories, `ICT_FOOD` and `ICT_MISC`: ammo, weapons and
  breakdown tokens list under MISC.

### <a id="created-furniture"></a>Why a placed reference, not one made by script

Measured on the headless instance (2026-12-04). Crafting furniture made with
`PlaceAtMe` is never usable by the player:
- vanilla's own invisible cooking pot, created and activated by Papyrus or
  the console, at 0, 80 or 100 units, in navmeshed and plain cells, persistent
  or not: `Activate` returns False, or True with no menu;
- the same pot placed by Bethesda opens the menu from 80 units;
- a created sit marker does seat the player.

A persistent placed crafting reference opens the menu when activated from
another cell, or from 3,700 units away in its own cell.

## <a id="conditions"></a>Requirements

- Science, Explosives and the gun skills read the custom skill's stat faction.
- Repair reads Smithing and Medicine Restoration, as every other condition does.
- Survival has no skill to read and nothing would ever raise a bare faction, so
  it is not required.
- Perks are not converted. `HasPerk` reads a global that is always 0 (the
  player has no such perk, as converted scripts read it), so perk-only
  recipes are hidden and their no-perk variants show.
- `GetHasNote` reads the note's own flag, set once the player has the note
  ([notes](tes5_import_notes_falloutnv.md#design)), so a note-gated recipe
  opens when the player gets its schematic.

## <a id="outputs"></a>Several outputs

A `COBJ` creates one form. A recipe with several outputs creates a weightless
token item carrying `TES4_RecipeBundle`, which swaps itself for the authored
outputs when it reaches the player.
