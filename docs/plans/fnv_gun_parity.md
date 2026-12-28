# FO3/FNV gun parity: what the converted guns still do differently

**Status: BUILT, a short list left (2026-12-24).** The gap census of 2026-11-28 against the FNV decomp
(`references/fnv_decomp`, FalloutNV.exe 1.4.0.525) listed iron sights, scopes, dropped record fields, handle and
thrown weapons, pellets, rounds per shot, spread, condition, jams, casings, the bash key, weapon mods and NPC use.
All of that ships: [tes_runtime_guns.md](../commentary/tes_runtime_guns.md#the-shot),
[asset_convert_falloutnv.md](../commentary/asset_convert_falloutnv.md#gun-graph),
[tes_runtime_condition.md](../commentary/tes_runtime_condition.md).

## Still different

- **Critical hits.** `CRDT` (critical damage, chance multiplier, critical effect) is not exported, and the importer
  writes 24 zero bytes for every weapon, so no gun lands a critical by itself. Skyrim's criticals come from perks.
- **A pair of pistols** ([gun pair](../commentary/asset_convert_falloutnv.md#gun-pair)): no iron sights, no jams, and
  a reload put together from the one-pistol clips. New Vegas has no pairs to copy.
- **Combat styles.** Cover, wait-to-fire timers, field of view and the range multipliers of 33 snipers have no
  Skyrim counterpart ([styles](../commentary/tes5_import_actors.md#fallout-combat-styles)).
- **Weapon mods in leveled lists.** The chance to hand out a gun with mods already on it is not carried over.
- **NPC burst length** (Flags2 0x800, 13 FNV and 6 FO3 weapons, all automatic): an NPC holds the trigger as long as
  Skyrim's AI does.
- **Ammo-saving perk** (every fourth round free) and the recoil kick on the shooter's body.
- **VATS.**
