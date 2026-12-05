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
item: attaching it to a weapon is not converted. Fallout3.esm has no
`RCPE`: its workbench is an ordinary script.

## <a id="benches"></a>Benches

- **Campfire** shares Skyrim's cooking pot: its recipes carry `CraftingCookpot`
  and it opens vanilla's `CraftingCookingPotInvisible` (user decision: campfires
  and cooking pots are the same list).
- **Every other category** gets its own keyword and an invisible furniture on
  vanilla's tanning-rack marker (a standing animation with a small footprint).
- `ShowRecipeMenu <category>` places that furniture at the player, activates it
  and deletes it once the player stands up. The authored activators keep their
  models, sounds and tutorial checks.
- A sub-category has no Skyrim equivalent; the menu groups by item type.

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
