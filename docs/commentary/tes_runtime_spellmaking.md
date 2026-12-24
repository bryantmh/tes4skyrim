# tes_runtime/legacy/spellmaking*.cpp - making spells at an altar or with an NPC

**Code:** `tes_runtime/legacy/spellmaking.{h,cpp}` (the effects, the recipes, the blank spells),
`spellmaking_math.{h,cpp}` (costs), `spellmaking_menu.cpp` (the window),
`tes5_import/record_types/spellmaking.py` (the sidecar), `tools/release/spell_slots.py` (the blank spells),
`tools/generators/gen_morrowind_spellmaking_swf.py` (the movie).
**Test:** `tes_runtime/tes/testdata/features/oblivion_spellmaking.tes4test`, `spellmaking_test.exe`
(`build.bat test`), `tests/test_spellmaking.py`.

One window serves every game: any effect of a spell the player knows, from Skyrim, a converted game or another mod.

- [Blank spells](#blank-spells)
- [Mixed ranges](#mixed-ranges)
- [Which effects are listed](#which-effects)
- [Which numbers an effect takes](#duration)
- [The sidecar](#sidecar)
- [Costs](#costs)
- [The window](#window)
- [Engine layout](#engine-layout)
- [Saving](#saving)

<a id="blank-spells"></a>
## Blank spells

Papyrus cannot change which effect a spell uses, and a spell made at run time is not saved. So `LegacyRuntime.esp`
ships blank SPELs with 8 effect slots each, and a made spell is written into one: its name, its effects, its casting
type, delivery and cost. The spellbook, favorites, hotkeys and the save hold an ordinary spell of that plugin. A
deleted spell's record goes back to blank and is used again.

<a id="mixed-ranges"></a>
## Mixed ranges

The engine gives every effect of a spell to the spell's target, so Restore Health on Self beside Fire Damage on
Target healed the enemy (measured in game). Of the 256 blank spells, number i + 128 is the Self half of number i: the
spell in the book keeps the effects that leave the caster, and when the player casts it (SKSE's spell-fire action
event) the runtime casts the Self half on the player. The first effect listed as the spell's main one matches its
delivery, since the engine takes the missile from it. Touch and Target effects of one spell share its delivery.

<a id="which-effects"></a>
## Which effects are listed

- Every effect of a Spell the player knows; a power's too when its effect is a converted game's.
- Copies are one row with a range choice. A converted effect's copies carry the same `TES4FX_` keyword; Skyrim's own
  are grouped by plugin, name and behavior.
- Rows whose behavior, visuals and base cost are all equal merge (Morrowind's and Arktwend's). Names are never
  compared: Nehrim's fire is "Feuerschaden".
- Rows left with one name show the plugin each comes from: "Fire Damage (Oblivion)", "Fire Damage (Morrowind)".
- Left out: effects hidden in the UI, effects that need a perk, and effects the source game keeps out of spellmaking.

- The chosen effect has a line that says what it does: its own description, else the actor value it moves. It tells
  Morrowind's Fire, Frost and Shock from Skyrim's, which also burn, slow or drain magicka.

<a id="duration"></a>
## Which numbers an effect takes

A converted effect's sidecar row says. For a Skyrim effect the game does not: a duration written on Fire Damage makes
it burn its whole magnitude every second. So a Skyrim effect takes a duration only when some spell of the loaded
plugins gives it one, and a Self effect takes an area only when some spell does, 5 feet at least: a Self effect with an
area reaches everyone but its caster ([self area](tes5_import_magic.md#self-area)).

<a id="sidecar"></a>
## The sidecar

`<plugin>.spellmaking.json`: `effects` by family keyword (name, base cost, which numbers it takes, and per attribute
or skill the MGEF for each range, with a second one carrying the area burst), and `closed`, the families the source
game does not offer. Skyrim keeps the range on the MGEF, so the importer writes the copies no authored spell needed.
`amount` is the magnitude of an effect that takes none but does nothing at 0, such as Silence
([value direction](tes5_import_magic.md#value-direction)).

<a id="costs"></a>
## Costs

Each effect is priced by its own game, since their base costs are on different scales (fire: Skyrim 1.2, Morrowind 5,
Oblivion 7.5).

| Game | Magicka |
|---|---|
| Oblivion | `base / 10 * magnitude^1.28 * duration * area * 0.15`, each at least 1, times 1.5 for Target |
| Morrowind | OpenMW `calcEffectCost(PlayerSpell)`, times 1.5 for Target |
| Skyrim | `base * (magnitude * duration / 10)^1.1`, duration 10 when it takes none |

Skyrim's formula reproduces the stored cost of 240 of Skyrim.esm's 284 auto-cost spells within 2%; most of the rest
are a half-cost or zero-duration spell. Gold is 3 times the magicka, bartered when an NPC makes the spell. The spell
needs 25, 50, 75 or 100 in its school from 26, 63, 150 or 400 magicka.

<a id="window"></a>
## The window

Clicking a known effect adds it; clicking one in the spell chooses it, and its range, attribute or skill and
numbers change below. Every effect of a Skyrim spell shares one casting type, so an effect that is only cast by
concentration (Detect Life) cannot join a fire-and-forget one. "Your spells" lists the made ones for deleting.

<a id="engine-layout"></a>
## Engine layout

`EffectSetting` DATA starts at +0x68 (flags) and a spell's effect items are a BSTArray of pointers at +0x58, its
count at +0x68. `TESDataHandler` keeps one form array per type from +0x10, 0x18 bytes each.

<a id="saving"></a>
## Saving

A recipe is saved by plugin name and local FormID, so it does not depend on the load order. The engine restores
active effects while it loads a save, before SKSE hands out the co-save, so the recipes are read from the `.skse` file
at `kMessage_PreLoadGame`. A recipe whose plugin is gone is kept, and its spell stays blank until the plugin is back.
