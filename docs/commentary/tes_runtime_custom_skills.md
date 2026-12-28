# Custom skills: Guns, Energy Weapons, Explosives, Science, Medicine and Unarmored

**Code:** `tes_runtime/legacy/custom_skills.cpp` (definitions, experience,
storage), `game_calls_skills.cpp` (engine hooks), `game_calls_attributes.cpp`
(`AdvanceSkillHook`, `CustomSkillIncreased`), `stat_tip.cpp` (the attribute tooltip's
governed skills), `more_perks.cpp` / `perk_trees.cpp` ([their perks](../plans/more_perks.md)), `plugin.cpp` (`TESCustomSkillUse` export); `tes5_import/actors/stat_factions.py`,
`attribute_tables.write_skill_table`, `base/conditions._stat_faction_rank`;
`script_convert/stat_access.custom_skill_call`, `TES4_Attributes.psc` (`ReadCustomSkill`);
`tes4_export/record_types/falloutnv.py` (NPC_ DNAM skills, WEAP DNAM skill, AVIF). Built
2026-11-29; unconfirmed in the user's game.

**Goal.** Six skills Skyrim lacks are real skills of the converted games:
Guns (Small and Big Guns as one), Energy Weapons, Explosives, Science and Medicine
from the Fallout games, Unarmored from the Morrowind-format games. Each one
is on the character whenever a loaded plugin defines it, whatever game the
player is in, so a load order with Morrowind and Fallout 3 shows all six.
(Built first as "only while that game is the current one", from a misread of
"when a fallout game is running in the save"; the user wanted every
installed game's skills, so the `TESGS_CurrentGame` filter was removed.)
Each one:

- shows on the character sheet (the window over Skyrim's skills menu), and has a perk tree of its own
  ([More Perks](../plans/more_perks.md));
- grows by use, with Skyrim's skill-increase notice and Skyrim's experience
  curve, and counts toward character level exactly as a Skyrim skill does;
- is read by converted scripts and dialogue/recipe/perk conditions;
- is what the items that use it read (a gun's damage scales with Guns, a
  terminal's lock with Science);
- exists for every NPC at its authored value.

The numbers come from the nearest Skyrim skill, so the systems fit inside
Skyrim the way the attributes do ([character sheet](../plans/character_sheet.md)).

## Which skill, which game, which numbers

| Skill | Source games | Skyrim model | AVSK use mult, use offset, improve mult, improve offset | Use |
|---|---|---|---|---|
| Guns | FNV 6, FO3 7 | Archery (`AVMarksman`) | 4.185, 0, 2, 0 | the engine's own Archery experience for a hit with a weapon whose authored skill is Guns, Small Guns or Big Guns, a pellet paying its share of the shot |
| Energy Weapons | FNV 6, FO3 7 | the same | the same | the same for its own weapons |
| Explosives | FNV 6, FO3 7 | Archery for damage; Archery for experience | 4.185, 0, 2, 0 | once per blast that hits an actor (not the player): the authored damage of the weapon's explosion as points, never more than the victim's Health, as a Skyrim area spell pays once per cast ([why](#explosives-experience)) |
| Science | FNV 6, FO3 7 | Lockpicking (`AVLockpicking`) | 135, 30, 0.25, 300 | a terminal hacked: Skyrim's lockpicking experience for the same difficulty (`fSkillUsageLockPick{VeryEasy..VeryHard}` 2, 3, 5, 8, 13) |
| Medicine | FNV 6, FO3 7 | Restoration (`AVRestoration`) | 7.2, 0, 2, 0 | the Health an item heals whose effect is Fallout's Stimpak archetype (`heal.medicine` rows), when it is used up |
| Unarmored | Morrowind 2, Morroblivion 3, Arktwend 5 | Light Armor (`AVLightArmor`) | 4, 0, 2, 0 | the hit's armor experience when the engine's slot roll lands on an uncovered slot |

AVSK values are Skyrim.esm's (`references/Skyrim.esm/AVIF.txt`). A skill is
active whenever a loaded sidecar defines it (its stat faction, or Morrowind's
SKIL row 17 for Unarmored). A player starts each skill at 15, Skyrim's base skill; a character from before Energy Weapons and Medicine were
their own starts them at the level of Guns and of Restoration, which stood in for them.

### <a id="pace"></a>How fast they rise

Each keeps Skyrim's curve; the use multiplier is set so the same play earns what Skyrim's model skill does
(measured from the records 2026-12-26).

- **Guns, Energy Weapons, Explosives: 9.3 x 0.45.** Archery pays for the bow's damage alone, and the bow is 43-47%
  of a hit from Long Bow to Daedric; a gun's damage is all its own. At 9.3 a gun earned about 2.2 times Archery's
  experience for the same harm. The engine hands every pellet the whole gun's damage as points, so a pellet pays
  its share of the shot.
- **Science: 3 x Lockpicking.** Skyrim.esm's locks hold 207,590 experience, where 15 to 100 takes 91,601. All 73
  New Vegas terminals hold 19,855 at Lockpicking's rate (15 to 51), all 187 of Fallout 3's 43,990 (to 73).
- **Medicine: 3 x Restoration (2.4) per point of Health.** A Stimpak heals a few times a fight, a healing spell
  all through it.

**What each does.**
- **Guns, Explosives:** a converted weapon's damage reads the skill where it
  read Archery (the engine's own `fDamage(PC)Skill{Min,Max}` formula), for the
  player and for an NPC in the skill's stat faction.
- **Science:** opens terminals ([hacking](tes_runtime_terminals.md#hacking)).
- **Unarmored:** OpenMW's armor rating per uncovered slot,
  `(fUnarmoredBase1 * skill) * (fUnarmoredBase2 * skill)`, over the uncovered
  share of OpenMW's weights folded onto Skyrim's slots (body 0.6 for the cuirass,
  pauldrons and greaves; head, hands, feet and shield 0.1 each), held on the
  player's `DamageResist` (Skyrim's armor rating bonus) as a permanent
  modifier: the engine keeps no written base for it (`player.setav
  damageresist 50` reads back 0, `modav` holds), unlike the attribute buffs'
  values, which are held on their base. A Morrowind armor point is one Skyrim armor point
  (tes4_export morrowind ARMO). The player only.

## Engine facts (1.6.1170)

| What | Where | Notes |
|---|---|---|
| Skill-increase notice | `PlayerSkills::AdvanceSkill` id 41561 (0x77ae60) +0x31a..+0x35c | `sprintf(buf, sSkillIncreased, SkillName(av), level)` then `ShowHUDMessage(20, buf, null, null)`, id 51646 (0x9201c0). Type 20 is `HUDData::kType_SkillIncreased`; the HUD queues it (0x91cfd2) and its notification (0x920af0) draws the level bar from the player's level points |
| Level progress per skill-up | same, +0x2a3..+0x2db | `levelPoints += newLevel * fXPPerSkillRank` (setting 0x2005908). levelPoints is PlayerSkills data +0x00 (`kLevelPoints`) |
| Skill experience curve | same, +0x251..+0x273 | points needed = improveMult * level^fSkillUseCurve + improveOffset; below the cap only. A use adds useMult * points + useOffset (+0xf1), then the perk entry Mod Skill Use (0x16), which custom skills have no perks for |
| Weapon damage skill | `GetWeaponDamage` id 26410 (0x417630) | skill AV = WEAP +0x190; value read by the direct `call 0x43fd00(owner, av)` at +0x153; scaled by fDamagePCSkillMin/Max (player) or fDamageSkillMin/Max (NPC). Callers: 0x417619, 0x4178fa, 0x728147, 0x7e4128 |
| Weapon experience | hit function id 38627 (0x6ba870) +0x2d2 | `AdvanceSkill(av, points, weapon, 0)`; the block XP site in id 38586 also passes the weapon |
| Armor experience | id 38627 +0x3ef..+0x460 | counts worn ARMO (body 2, else 1) by skill (Heavy 11, Light 12) over 42 biped slots, rolls rand%6; below light count -> Light, below total -> Heavy, else NOTHING; a total of 0 skips the roll. Points at the caller's `[rsp+0xa4]`, player target only |
| Current game | `TESGameSelect.esp` GLOB 0x807 | GAME_* ids: 0 Skyrim, 1 Oblivion, 2 Morrowind, 3 Morroblivion, 4 Nehrim, 5 Arktwend, 6 FNV, 7 FO3 |

**The hooks** (`game_calls_skills.cpp`), all call-site patches (`hook.h`):
- every caller of id 26410 notes the weapon for the call; the skill read at
  +0x153 answers the custom skill when that weapon trains one;
- `PlayerCharacter::AdvanceSkill` is hooked in the player's vtable (slot 247, VR 249), not by its address. Custom
  Skills Framework replaces that slot too, and with an address swap ours never ran once it was installed: Guns and
  Energy Weapons stopped leveling. The hook now keeps whatever the slot held and calls it. It pays the custom skill
  instead of Archery for such a weapon (Explosives pays nothing there: its
  blasts pay through the hit sink);
- the hit's first biped call (id 15695, the last call to it before the armor
  roll) is replaced: it repeats the engine's tally, makes the roll itself, pays
  Unarmored on an uncovered slot with the frame's points (the disp32 of the
  `movss xmm2,[rsp+disp32]` after the roll), and hands the same number to the
  engine's own roll (id 68276), so the two always agree;
- the one call of `Actor::DrinkPotion` in the item-use code pays Medicine for the item used. The inventory's own
  "item left the player" event paid a Stimpak twice, and paid for ones dropped or sold;
- `ShowHUDMessage` is called with the game's own `sSkillIncreased` text.

## Data facts

- FO3/FNV WEAP DNAM +104 is the weapon's Skill (s32 actor value;
  wbDefinitionsFNV/FO3). FalloutNV.esm: Guns 67, Energy Weapons 55, Explosives
  32, Big Guns 6; Fallout3.esm: Small Guns 43, Energy Weapons 28, Big Guns 26,
  Explosives 11.
- FO3/FNV NPC_ DNAM holds 14 skill values then 14 offsets: Barter, Big Guns,
  Energy Weapons, Explosives, Lockpick, Medicine, Melee Weapons, Repair,
  Science, Guns (FO3: Small Guns), Sneak, Speech, Survival, Unarmed. An NPC's
  Guns is the highest of Guns, Big Guns and Energy Weapons.
- FO3/FNV actor values: 33 Big Guns, 34 Energy Weapons, 35 Explosives, 40
  Science, 41 Guns/Small Guns. An AVIF's FormID is 0x490 + its actor value;
  its FULL and DESC are the skill's name and description on the sheet. Guns
  takes only the DESC of AV 41: its FULL is "Small Guns" in Fallout 3, and the
  merged skill keeps the runtime's name "Guns".
- Morrowind NPCs already carry all 27 skills in the runtime's NPC_ rows;
  Unarmored is TES3 skill 17. Its description is its SKIL record's DESC, now
  the SKIL row's fourth field.

## Design

- **Storage.** The player's level and progress are the runtime's
  (DialogueState under `customskill|player`, co-save). Every actor's value is also its rank in a hidden
  stat faction (`TES4SkillScience`, ...) so Papyrus and conditions read it
  without the DLL; the runtime keeps the player's rank equal to its level and
  adopts a script's write, as it does the attribute globals. Morrowind's
  Unarmored needs no faction: its scripts and dialogue run in the runtime, and
  the stat store's skill 17 is now DLL-owned (no longer Light Armor).
- **Code.** MorrowindRuntime owns the skills (it owns the sheet, the store and
  the AdvanceSkill hook, and loads for every converted game). FalloutRuntime's
  terminal pays Science through MorrowindRuntime's `TESCustomSkillUse`
  export.
- **The sheet** installs when a loaded sidecar stages a SKIL table or a custom
  skill. The skills are not on it: their levels and perks are in More Perks, and
  an attribute's tooltip names the ones it governs.
  The attribute panel and the level-up attribute step need a SKIL table, so a
  game with only custom skills shows neither.
- **NPC Guns** comes from the NPC's stat faction rank in the damage hook.

## <a id="explosives-experience"></a>Explosives experience: one blast, the explosion's damage

The first rule paid the weapon's base damage at Archery's 9.3, once per actor
the blast hit. A user's Explosives went 15 to 39 in one minute from Fallout 3's
quest mine `MQ04Mine`. Its WEAP damage is 300, and each blast paid it again for
every raider in range. The authored weapon damage means the thrown object's own
impact, not the blast. Every other FO3/FNV grenade, mine and charge has 1 there
(`WeapGrenadeFrag`, `WeapMineFrag`, C4, dynamite). Under that rule a normal
grenade earned 9.3 points per actor, and the quest mine earned 2,790.

What a blast deals is the explosion's `EXPL DATA.Damage`, reached through the
weapon's `DNAM.Projectile` and that PROJ's `DATA.Explosion`. In FO3, frag is
100, plasma 150 and pulse 10. In FNV, frag is 125, C4 250 and the Fat Man 600.
The importer writes it as a third field on the weapon's skill row,
`weapon.explosives=Fallout3.esm|00028172|100`. MorrowindRuntime pays it once
per blast: the first actor hit by that weapon in a 250 ms window. The rate is
Destruction's AVSK use multiplier (1.35, `references/Skyrim.esm/AVIF.txt`).
Destruction is Skyrim's area-damage skill, and an area spell pays once per
cast, not per victim. A frag grenade then earns 135 points. A Daedric bow hit
earns 19 Ã— 9.3 = 177. A weapon whose projectile does not explode (a trap's
baseball) pays nothing.

## <a id="books-and-effects"></a>Books and effects

**Code:** `tes5_import/actors/custom_skill_items.py`; `game_calls_skills.cpp`
(`ReadSkillBook`, the fortify tick).

- **Skill books.** A FO3/FNV BOOK's DATA Skill is a skill index (xEdit
  `wbSkillEnum`: actor value - 32), not Oblivion's: before this, Fallout 3's
  Big Book of Science (index 8) converted as an Alteration book. A book of a
  Skyrim-mapped skill now teaches that skill through
  `conditions_falloutnv.FALLOUT_AV_TO_TES5` (Barter and Speech: Speech, Repair:
  Smithing, Melee Weapons and Unarmed: One-handed, ...).
  A book of a custom skill (Science, Medicine, Explosives, a gun skill; a Morrowind
  book of Unarmored, TES3 skill 17, which the export now carries as
  `DATA.Skill`) teaches nothing in Skyrim's DATA and is a `book.<skill>` row
  instead. The runtime raises that skill by one point when the book first
  opens, the way a Skyrim skill book does: Skyrim's notice, level progress,
  once per book (kept in the co-save). The Comprehension perk makes it two points.
- **Effects.** 19 FNV ingestibles (the skill magazines), 48 apparel
  enchantments and 60 abilities across both games raise or lower Science,
  Explosives or a gun skill. The converted MGEF is a script-less Script effect (inert in
  Skyrim). Each copy an item points at is a `fortify.<skill>` row, or
  `damage.<skill>` when its source MGEF is Detrimental (flag 0x4). While one
  is active on the player, the runtime adds (or takes) its magnitude on top
  of the skill's level: the sheet, a gun's damage, a terminal and the stat
  faction rank (scripts, conditions) read the sum; experience and the notice
  use the level alone.
- **Effect conditions.** A FO3/FNV effect carries its own conditions: each
  New Vegas magazine lists four Science effects (+10 or +20, 60 or 180 s)
  gated on the Comprehension and Retention perks, so one applies. Until
  2026-11-29 the importer dropped every per-effect condition
  (`equipment._pack_effects` now writes them after the EFIT), and a
  Programmer's Digest gave +60 instead of +10.

## Not ported, or not yet known

- NPCs' Unarmored armor rating (the player's only).
- Fallout creatures' skills (their DATA Combat/Magic/Stealth skills are not
  exported; a creature keeps Skyrim's Archery for a gun's damage).
- Effects that raise a skill on an NPC (the player's only).
