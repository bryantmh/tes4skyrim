# tes_runtime/legacy/condition*.cpp, repair*.cpp - weapon and armor condition, and repair

**Code:** `tes_runtime/legacy/condition_math.{h,cpp}` (the rules), `condition.{h,cpp}` (the store
and the engine hooks), `condition_ui.{h,cpp}` (the item menus), `repair.{h,cpp}` and
`repair_menu.{h,cpp}` (tools, sellers and the window), `tes5_import/record_types/weapon_condition.py`
(the sidecar), `tes5_import/record_types/repair_service.py` (who sells repairs).
**Test:** `condition_test.exe` (`build.bat test`), `tes_runtime/tes/testdata/features/oblivion_repair.tes4test`,
`falloutnv_repair.tes4test`, `tes_runtime/morrowind/testdata/ingame/90_repair.mwtest`, `tests/test_weapon_condition.py`.

Condition is a second value beside Skyrim's tempering. A weapon keeps its tempering, and its
condition only scales the finished damage, so a Legendary sword at half condition deals half of a
Legendary sword's condition range. Nothing repairs a weapon past 100%: Oblivion's Expert (125%) is
left out, because above "as new" is what tempering is for.

- [The source games' rules](#source-rules)
- [What repairs what](#what-repairs-what)
- [Who sells repairs](#who-sells-repairs)
- [One condition per item](#one-condition-per-item)
- [Damage and price hooks](#damage-and-price-hooks)
- [The item menus](#item-menus)
- [Worn from the start](#authored-condition)
- [The repair window](#repair-window)
- [Script commands](#script-commands)
- [Skyrim's own weapons](#skyrims-own-weapons)
- [Armor](#armor)

<a id="source-rules"></a>
## The source games' rules

| | Damage at condition `c` (0-1) | Wear |
|---|---|---|
| Morrowind | `c` | `max(1, int(fWeaponDamageMult 0.1 * damage))` points a hit |
| Oblivion, Nehrim | `fDamageWeaponConditionBase 0.5 + Mult 0.5 * c` | `fDamageToWeaponPercentage 0.06 * damage` points a hit |
| Fallout 3 | guns `0.66 + 0.34 * c`, melee `0.5 + 0.5 * c` | `damage *` 0.03 guns, 0.04 energy, 0.06 launchers, 0.05 melee |
| New Vegas | as Fallout 3 | `fDamageToWeaponValue 0.2` points a use, whatever the damage |

Sources: OpenMW `mwmechanics/combat.cpp`; `Oblivion.exe` 0x5482f0, 0x548330 and 0x5483c0; the
New Vegas decompilation (`CombatFormulas_CalcDamageToWeapon` 0x646260) and Fallout3.exe's setting
defaults. The importer writes each plugin's own GMST values over these.

- **Price of a worn item:** Morrowind and Oblivion scale the value by condition. Fallout uses
  `value * (base + (1 - base) * mult * (10c)^exp)` with 0, 0.0316 and 1.5 (`ComputeItemValue`).
- **Morrowind's hammer:** `x = (0.1 * Strength + 0.1 * Luck + Armorer) * fatigue term`; a roll of
  0-99 at or under `x` restores `max(1, int(fRepairAmountMult 3.0 * quality * roll))`. Every try
  costs one use.
- **Oblivion's hammer** always succeeds and restores
  `int(Armorer * fRepairArmorerMult 1.0 + base 0 + Strength * 0.1)`. It then breaks at
  `fRepairSkillBreakBase 30 - 0.2 * skill` percent, half that from Apprentice, never for a Master.
  Enchanted weapons need skill 50.
- **Fallout's spare weapon** (`GetRepairedCondition`), conditions in tenths: `max(a, b) +
  fRepairMin 0.5 + (fRepairMax 2 - fRepairMin) * skill / 100 + 0.05 * min(a, b)`, at most 100%.

**Sellers' prices** for a full repair: Morrowind `max(1, int(fRepairMult 1.0 * int((max - cur) / r)))`
with `r = max(1, int(max / value))`; Oblivion `max(1, int(value * (max - cur) / max *
fRepairCostMult 0.9))`; Fallout `fItemRepairCostMult 2.0 * value * (cap - c)`, up to the cap its
skill allows, `(4 + 6 * skill / 100) * 10%`. `ShowRepairMenu n` sets that skill, else the seller's
own Repair does.

<a id="what-repairs-what"></a>
## What repairs what

One rule for every game, taken from authored data:

| Weapon | Repaired with |
|---|---|
| Any Morrowind, Oblivion or Skyrim weapon | a repair hammer |
| ... that is a crossbow | a hammer, or another crossbow |
| Fallout melee that is not powered (DNAM type 1-2, not Automatic) | a hammer |
| Fallout guns, and powered melee (Automatic: Ripper, chainsaw) | the same weapon, one from its Repair List (`REPL`), parts, or a Weapon Repair Kit |
| Thrown weapons, mines, staves, bound weapons | nothing: they do not wear |

Parts are Scrap Metal, and Scrap Electronics for energy weapons where the game has it. A part counts
as a spare weapon at 0%, so it restores 5-20% by skill through Fallout's own formula. Fallout names
no hammer rule, so a hammer on a Fallout blade uses Oblivion's.

<a id="who-sells-repairs"></a>
## Who sells repairs

- **Oblivion, Nehrim:** every actor whose AIDT offers service bit 17 joins `TES4JobRepairFaction`,
  and the engine's Repair topic (DIAL 0x111, voiced) is gated on it. The global
  `TES4RepairOffered` is 1 only while LegacyRuntime runs weapon condition, so the topic never shows
  without it.
- **Fallout:** the authored lines that run `ShowRepairMenu`.
- **Morrowind:** a Repair row in the conversation window, service bit 17.

All three reach the DLL as the mod event `LegacyRuntimeRepair`, sent from the seller, with the
seller's skill (-1: its own).

<a id="one-condition-per-item"></a>
## One condition per item

The store maps an item's identity to its condition, 0 to 1. The identity is Skyrim's own: the
unique id an owner gives an item (`ExtraDataList::GetUniqueID` 12030, `InventoryChanges::SetUniqueID`
16147) with that owner's FormID. The first blow gives the weapon an id, so only that one of a stack
wears.

An id changes when an item changes hands, and the engine sends `TESUniqueIDChangeEvent` for it, the
event scripts on inventory items rely on. The runtime listens on the script VM's own sink (vtable
217147, handler 54003) and moves the condition with it. An item dropped in the world, or whose owner
died, has the world reference as its owner and id 0; the store keeps it under that pair.

The way back is not free. `InventoryChanges::AddReference` (16052), which every pick-up goes through,
gives the item an id only when the reference or its base form has form flag bit 22 (`0x400000`, a
script is attached; tested at `+0x1ea`). Without it no event is sent and a dropped weapon came back at
the condition its plugin gave it (a rifle mended from 56% to 100%, dropped and taken, read 56%). The
runtime wraps that function and flags a reference its store knows, so a drop, a stolen or
script-placed item (`AddWornItem`) and one from an earlier save all keep their condition.

The co-save record `COND` holds `{owner, id, condition}` rows. A row is dropped at a save only when its
owner was spawned (`FF`) and is gone: a placed chest or an item on the ground in an unloaded cell is
not in memory, and its weapon must not come back whole. A hammer's uses left are in `RPTL`, by hammer
form.

An NPC's weapon wears but stops at its last point: nobody would mend it, and a disarmed NPC is no
rule of any source game. The player's is put away at 0 and cannot be drawn until it is mended.

<a id="damage-and-price-hooks"></a>
## Damage and price hooks

| Hook (id) | What it scales |
|---|---|
| every call of `InventoryEntryData::GetDamage` (16016) | melee blows |
| the call of `GetHealth` (15990) in a projectile's setup (44100) | keeps the launcher's factor, which the skill hook on the damage formula (26410) then takes (`TakeLauncherFactor`) |
| every call of the actor's entry damage (40253), and the right hand's in the hands total (40252) | the menus' damage numbers |
| every call of `InventoryEntryData::GetValue` (15995) | the price, in menus and barter |

The projectile setup's damage call was already patched for custom skills, so the factor is handed
over rather than patched twice. Hits come from the shared hit hook (`hit_hook.cpp`); a gun wears by
the shot (`PeerCalls().gunShot`), hit or miss. The gun spread formula reads the same condition
(`PeerCalls().heldCondition`).

<a id="item-menus"></a>
## The item menus

- **SkyUI:** an entry the menu builds gets `TESRT_condition` (percent), and `item_icons.swf` adds a CND
  column to the weapon view and the All view. The entries are filled through SKSE's own
  inventory-entry callback; asking for extended data by a dotted path reaches SKSE with no arguments
  and crashes, so it is called as a method of the `skse` object, once data is loaded.
- **Skyrim's own menus** have no column, so a worn weapon's name ends in its percent.

Prices and damage in both are the hooked, scaled ones.

<a id="authored-condition"></a>
## Worn from the start

Fallout authors most found guns worn. New Vegas: 3,381 list and inventory entries (`COED` Item
Condition) and 677 placements (`XHLP`); Fallout 3: 1,906 and 1,081; Oblivion and Nehrim: none. Both
fields exist in Skyrim and are written verbatim, `COED` without an owner.

On 1.6.1170 a `COED` condition becomes the item's `ExtraHealth` (type 0x25, `ContainerItemExtra`,
id 11535). A placement's `XHLP` stays as `ExtraHealthPerc` (type 0x76, id 12003), and the placement's
setup (id 19507) sets `ExtraHealth` to form health x percent, which is 0 for every Skyrim form; a
pick-up then keeps `ExtraHealth` and drops the percent. The runtime patches that one call to set the
percent itself, Skyrim's scale being 1.0 for a whole item. An item health below 1.0 tempers nothing:
`InventoryEntryData::GetHealth` (id 15990) is never below 1.0. An item without a condition of its
own starts at an `ExtraHealth` between 0 and 1.

<a id="repair-window"></a>
## The repair window

`LegacyRepairMenu` is Morrowind's repair window (`openmw_merchantrepair.layout`,
`openmw_repair.layout`), drawn by `tools/generators/gen_morrowind_repair_swf.py`: the weapons that
need repair, worst first, each with its bar, points and price or means. It opens

- from a seller (mod event `LegacyRuntimeRepair`): each row is that seller's price;
- from a repair tool clicked in the inventory, or the repair key (`RepairKey`, X) while the inventory
  is open: each row is one way to mend that weapon with what the player carries.

An item counts as carried by its full count (`GetItemCount`). The inventory entry's own count is relative to the
character's base record: the player's record holds an iron sword, whose entry says 0, and the window once left it out.

The spare used up is the cheapest, and a gun with mods only when no other will do: a modded gun is priced as the
plain one.

It does not open in combat. A repair pays Smithing experience (Fallout: the Repair skill) by the
value it put back, on Skyrim's tempering settings (`fTemperingSkillUseItemVal*`).

<a id="script-commands"></a>
## Script commands

| Fallout | Papyrus |
|---|---|
| `ShowRepairMenu [skill]` | mod event `LegacyRuntimeRepair` from the seller; -1 is the seller's own skill |
| `GetWeaponHealthPerc` | the global `TES4WeaponCondition`, which the runtime keeps at the held weapon's 0-100 |
| `SetWeaponHealthPerc`, `ModWeaponHealthPerc` | mod events `LegacyRuntimeSetCondition`, `LegacyRuntimeModCondition` from the actor |
| `AddItemHealthPercent form count condition` | `TES4Polyfill.AddWornItem`: the item is placed, given its condition as a world reference, then picked up |

Without the runtime the global stays at 100 and the events reach nobody.

<a id="skyrims-own-weapons"></a>
## Skyrim's own weapons

Off by default (`SkyrimWeapons` in `LegacyRuntime.ini`, one switch for Skyrim's own weapons and
[armor](#armor)). On, every weapon no
sidecar names, a mod's included, follows Oblivion's rules on a health of 20 points per point of base
damage, the median of Oblivion's 1,156 weapons (about 330 hits). Bound weapons, staves and fists
never wear. A sidecar lists the converted weapons that never wear too, at health 0, so they are not
taken for Skyrim's.

- **Hammer:** Skyrim's Blacksmith's Hammer (MISC 0005CAE1) works as Oblivion's repair hammer.
- **Sellers:** LegacyRuntime.esp adds "I need something repaired." for the members of
  JobBlacksmithFaction while they offer services (`tools/release/smith_repairs.py`). Its lines borrow
  vanilla's voiced answers to "What have you got for sale?" through `DNAM`. The global
  `LegacyRuntime_SmithRepairs` lists it only while both settings are on; the runtime sets it again
  after each load, since a save brings back its own value.

<a id="armor"></a>
## Armor

Armor is one system with weapons and one for every game: the same store, hit hook, tools, sellers,
window and switches. Each item brings only its own game's numbers, so a New Vegas vest and a
Morrowind cuirass wear side by side by their own rules, in any game. The sidecar's `armor` lists each
ARMO's authored health, what mends it and, for Fallout, its Repair List.

A blow that armor softened wears one piece by a share of what the armor kept off the wearer (HitData
`+0x60`):

| | Points lost | Protection at condition `c` |
|---|---|---|
| Morrowind | all of the damage kept off, a whole number, at least 1 | `c` |
| Oblivion, Nehrim | `fDamageToArmorPercentage` times it (Oblivion.esm 9, `Oblivion.exe` 0.5); half more below skill 25 in that weight, half as much from 50 | `c` |
| Fallout 3, New Vegas | `fDamageToArmorPercentage` 0.35 times it | `min(1, 0.5 + c)` |
| Skyrim's own, when switched on | Oblivion's rules, 57 points of health per point of rating (the median of Oblivion's 972 pieces) | `c` |

- **New Vegas's damage threshold:** 207 of its pieces protect by a threshold and not by a rating, which Skyrim has no
  place for. The hit hook takes the worn pieces' total, each by its condition, off the hit, which keeps at least
  `fMinDamMultiplier` 0.2 of its damage (`HitData_ReduceDamage`). The armor wears by the smaller of the threshold and
  what the hit kept above that fifth, so a blow it turned away costs it nothing. An effect that raises the threshold
  (a radscorpion's shell, Rex, Nerd Rage; 23 uses) adds to it, on anyone. An automatic melee weapon, the chainsaw or the
  Ripper, deals `1 - threshold / clip size` of its damage instead, as its blows share the threshold.
- **Which piece:** by the source game's own chances. Morrowind: cuirass 30, shield, helmet, greaves, boots and
  each pauldron 10, each gauntlet 5, and a roll on a bare spot wears nothing. The others: shield 30, cuirass 25,
  greaves 15, helmet, gauntlets and boots 10, up to 7 rolls until one hits something worn.
- **Morrowind also:** a blocked blow wears the shield by what it blocked, and bare hands and claws wear no armor.
- **At 0** the player's piece comes off and cannot be worn until it is mended. An NPC's stops at its last point.
- In New Vegas only the player's armor wears. Here everyone's does, as every game's weapons do.

### <a id="ammunition"></a>Ammunition

New Vegas's 54 `AMEF` records change what 58 kinds of ammunition do. The sidecar's `ammo` gives each AMMO its
multiplier and addend for each value: `ComputeAmmoEffectValue` runs every multiplication before any addition.

| Type | Changes | Where the runtime applies it |
|---|---|---|
| 0 | the damage left after the threshold (hollow point 1.75) | the hit hook |
| 2 | the threshold the hit meets (armor piercing -15, hollow point x3) | the hit hook |
| 3 | the cone of the shot, in degrees | `FireRound` |
| 4 | the gun's wear for a shot | the shot |
| 5 | Fatigue the hit deals (bean bag 250) | the target's Stamina |

As in `HitData_ReduceDamage`, the round is the one in the attacker's gun when the hit lands, and the hit keeps
`fMinDamMultiplier` of what it had before either change. Fallout 3 has no `AMEF`. No ammunition uses type 1
(Damage Resistance).

### <a id="cases"></a>Cases and drained cells

An AMMO names what a round leaves behind and the percent chance of it (`DAT2` at 12 and 16; 52 of FalloutNV.esm's 92
rounds, 20 to 35%). As in `TESObjectWEAP::Fire`, each shot of the player's rolls 0 to 99 and, at the chance or below,
puts one in the inventory without a notice (`case` in the sidecar's `ammo`, `SaveCase` in `condition.cpp`). Hand Loader
doubles the chance for Guns and Vigilant Recycler for Energy Weapons (perk entry 57).

### <a id="perk-threshold"></a>Perks and the threshold

A hit meets the target's own threshold, less Shotgun Surgeon's 10, plus Hit the Deck's 25 (weapons of the Explosives
skill) and Nerd Rage!'s 15, never below 0: `HitData_ReduceDamage`'s order. The perks' part also counts with weapon
condition switched off, when armor has no threshold.

Sources: OpenMW `files/data-mw/scripts/omw/combat/local.lua`; `Oblivion.exe` 0x547260, 0x5e5a00, 0x5f3870 and
0x5ffc1b; the New Vegas decompilation (`CombatFormulas_CalcDamageToArmor`, `HitData_ReduceDamage`,
`Actor_GetRandomWornArmor`).

Morrowind's [Disintegrate Armor](morrowind_runtime.md#disintegrate-and-extraspell) lowers the same condition.

A piece gives its rating times its protection: OpenMW `Npc::getArmorRating`, and Oblivion's
`fArmorRatingConditionBase 0` and `Mult 1`, the values `Oblivion.exe` starts them at. The runtime wraps
the engine's rating of one worn piece (16017), whose two callers total what an actor wears. The actor
keeps that total at `+0x270` and works it out anew only while it is below 0, so a change of condition
resets it. Measured on a bandit in Morrowind's iron under Disintegrate Armor 60: the rating falls to 0
piece by piece, shield first.

Measured on the player in Morrowind's iron, struck by a bandit's sword for 20 s: 66 falls to 58, the cuirass
at 97% and the greaves at 81%.

A hammer and every seller of repairs mend armor as they do weapons; Fallout's takes another of its kind, or one of
its Repair List.
