# Worn armor sweep, 2026-12-22

**Tool:** `python -m tools.nif.worn_sweep scan|report|sheet`. Every distinct worn mesh of each game, both sexes, in
rest, reach and crouch poses, drawn over Skyrim's body with only the slots its ARMA claims. A hole is background seen
where the naked body would be; a poke is skin up to 1.5 units in front of cloth. Counts are pieces over 6 square units.

| Game | Pieces | Holes before -> after | Pokes before -> after | Pieces that regained undrawn parts |
|---|---|---|---|---|
| Oblivion | 959 | 109 -> 80 | 199 -> 178 | 50 |
| Nehrim | 1882 | 153 -> 121 | 346 -> 327 | 69 |
| FalloutNV | 938 | 86 -> 66 | 215 -> 178 | 2 |
| Fallout3 | 496 | 25 -> 16 | 87 -> 65 | 2 |
| Morrowind | 1014 (1098 with jewelry) | 91 -> 91 | 283 -> 283 | 0 |

Fixed: [slots claimed by all wearers](../commentary/asset_convert_armor.md),
[skin files](../commentary/asset_convert_armor.md#body-splice-files),
[ringed skin and bare openings](../commentary/asset_convert_armor.md#ringed-skin),
[sunk armor](../commentary/asset_convert_armor.md#sunk-armor),
[jewelry](../commentary/asset_convert_armor.md#worn-jewelry),
[Fallout women's own fit](../commentary/asset_convert_falloutnv.md#fnv-female-field),
[skin over a mostly covered bust](../commentary/asset_convert_armor.md#skin-patch).

## What got worse

20 pieces poke over 6 units more than before (Oblivion 3, Nehrim 10, FalloutNV 7); 2 Oblivion shirts
(`SEManiaLowerShirt01/02`, male) gained 7.5 units of hole. The largest pokes are on cloth that was not drawn at all
before (`EnchClothingShirtResistNormalWeaponsCommon` 18 -> 192, `3UNIMagiewindeKomplett` 0 -> 110).

The Fallout women's fit left small losses of its own (FalloutNV 9 pieces by holes, 9 by pokes; Fallout3 2 and 1), against
23 and 23 better (Fallout3 9 and 11): `OutfitCass` knee 13 -> 38, the slave dresses 50 -> 72. `OutfitMerc06` 47 -> 100 is
its authored open neckline.

## <a id="originals"></a>Body replacers and the original meshes

Loose files in the game's Data folder win over its archives, so on an install with a body replacer 376 of
Oblivion's 551 worn meshes are the replacer's. The fixes were checked on the 413 original pieces as well (archives
only), old code against new: holes over 6 units 63 -> 63 with none worse, pokes 142 -> 134 (22 pieces better, 8 worse). Seven of
the worse ones are small neckline or hem changes; `EnchClothingShirtResistNormalWeaponsCommon` was not drawn before. A
ninth, `EnchClothingShirtlShield` (6 -> 134), had gained briefs its slot does not cover and is fixed
([claimed slots](../commentary/asset_convert_armor.md#ringed-skin)).
Replacer and original come out alike with today's code (holes 71 against 63, pokes 128 against 134).

The arena raiments without legs came from a replacer mesh whose whole skin uses the foot texture, read since loose
files began to win (`8436f32b`). The original mesh always kept its legs.

## Left open

- Morrowind shirts and cuirasses without trousers: buttocks through the back hem, mostly crouched (up to 201).
- Shoulder blades through Fallout women's tops (`Underwear` 79, `ArmorNVGKSimple` 150).
- Women's greaves without a cuirass show a gap at the back of the waist from above (`TemplarGreaves` 60).
- Calves missing over Nehrim's `BMBoots` and `5UNIStiefelDerNachtklinge` (99).
- Beast heads through Morrowind's `bonemold_armun-an_helm` (62).
- The source ships no mesh for Nehrim's `telimaltath` set, `CHelm.nif` and `TestRock`.
- Authored, not faults: the Ring of Disrobing (`SE38MuseumItem11`) claims the body slots with only a ring mesh.

## <a id="enchantment-glow"></a>Enchantment glow turns bare skin white or blue

The arena raiments show chalky or blue skin in game. The mesh is not at fault: a plain shirt's mesh on the enchanted
raiment record goes white, and the raiment's mesh on an unenchanted shirt record looks normal. A fortify ring does
nothing, so it is the glow on the item's own mesh (MGEF enchant shader), not a hit shader. Vertex colors and vertex
normals on the skin were both tried and change nothing.

`effectEnchantRestoration` as converted has an edge effect at full strength (persistent alpha 1, additive); Skyrim's
own `EnchArmorMagickaFXS` has 0.05-0.1, and an enchanted vanilla iron cuirass with bare arms looks normal. Not fixed:
the record is shared by every item enchanted with that school.
