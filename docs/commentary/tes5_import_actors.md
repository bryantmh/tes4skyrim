# TES4 → TES5 actor conversion

**Code:** `tes5_import/record_types/actor_common.py`, `npc.py`, `creature.py`

Why the actor converters are shaped the way they are. `actor_common.py` holds
what NPC_ and CREA both need; `npc.py` and `creature.py` hold what only one of
them does.

## Contents

- [ACBS flags: the same bit means three different things](#acbs-flag-collision)
- [NAM5 and NAM8: widths taken from the binary](#nam5-nam8-widths)
- [Crime factions are derived from the scripts](#crime-factions-derived)
  - [Members of an Evil faction are no crime victims](#evil-factions)
- [Faction reactions and player disposition](#faction-player-disposition)
- [Aggression and confidence are TIERS, not scalars](#aggression-tiers)
- [Confidence: only Cowardly or Foolhardy, plus an own-health threshold](#confidence-tiers)
  - [Oblivion's flee rule](#oblivion-flee-rule)
  - [The attack score the flee score must beat](#attack-score)
  - [The flee margin](#flee-margin)
  - [Morrowind: Flee 100 or never](#morrowind-flee)
- [Combat styles: Oblivion's percentages inverted onto Skyrim's multipliers](#combat-styles)
- [Vendor factions](#vendor-factions)
- [A vendor faction without PLVD is never selected](#vendor-faction-needs-plvd)
- [A Morrowind merchant sells what it owns nearby](#morrowind-merchant-stock)
- [A dependent adopts its masters' vendor factions](#vendor-factions-in-a-dependent)
- [The merchant marker faction: a CTDA ceiling](#barter-gate-ctda-limit)
- [Spell merchants sell tomes](#spell-tomes)
- [The plugin-origin marker faction](#origin-faction)
- [It also unlocks AI barrier doors](#barrier-door-ownership)
- [Doors a script locks get the same exemption](#scripted-locks)
- [Open by Default: unlocked refs only](#open-by-default)
- [FACT relations: Ally and Friend are not interchangeable](#faction-relations)
- [Trainers](#trainers)
- [Health is written as an OFFSET, not a pool](#health-offset)
- [Morrowind health is absolute — the same manual-NPC rule](#morrowind-health-is-absolute)
- [Corpses carry Starts Dead, not just 0 health](#corpses-start-dead)
- [Hair color: a generated CLFM per authored RGB](#hair-color)
- [NAM5/NAM6/NAM7/NAM8 are all required](#required-nam-subrecords)
- [Head parts: RNAM decides who can see the hair](#hdpt-valid-races)
- [A plugin's own race stands in by its shared face parts](#new-races-by-face-parts)
- [Morrowind faces: authored head and hair, measured sliders](#morrowind-faces)
- [A creature race is a caster only for a castable spell](#caster-race-needs-a-castable-spell)
- [Every race on a rig carries the same equipment flags](#one-attack-table-per-project)
- [Attack reach is per creature: reach-variant races](#reach-variant-races)
- [A creature writes no bounds of its own](#creature-bounds)
- [A creature race allows PC dialogue only when a creature on it talks](#creature-talk-prompt)
- [Voice type resolution](#voice-resolution)
- [Morrowind vampirism is Skyrim's vampirism](#morrowind-vampirism)
- [Diseases pass on through Skyrim's creature-disease mechanism](#disease-contact)
- [Outfits: one inventory split into worn and carried](#outfit-split)
  - [The upper-body piece is chosen first](#upper-body-first)

## <a id="npcs-use-skyrim-rigs"></a>Only creatures get converted rigs; NPCs use Skyrim's

`RACE` is in `SKIP_TYPES` (`tes5_import/registry.py`, "NPCs map to Skyrim
races") and every NPC_ is re-pointed at a stock Skyrim race through `RACE_MAP` /
`DEFAULT_RACE` in `skyrim_overrides.py`. `creature_races.py`, the only code that
assigns `skeleton_nif` / `behavior_hkx`, runs for CREA alone. NPCs therefore
already have Skyrim's skeleton, animations and `magicbehavior` casting graph:
casting art on an NPC needs only an ARTO naming a stock graph
(`Magic\CastingBasic.hkx`), and no skeleton/behavior work exists "for NPCs".
Creatures use our generated graphs, so creature casting is the case that can
break.

## <a id="acbs-flag-collision"></a>ACBS flags: the same bit means three different things

A TES4 CREA ACBS bit, a TES4 NPC_ ACBS bit and a TES5 NPC_ ACBS bit with the
same number mean unrelated things (xEdit `wbDefinitionsTES4` CREA ACBS vs
`wbDefinitionsTES5` NPC_ ACBS). A raw `flags & mask` therefore reinterprets
creature data as unrelated NPC behaviour. The old `& 0x4C9B | 0x10` did exactly
that:

| TES4 CREA bit | became TES5 | effect |
|---|---|---|
| 0 Biped | 0x01 Female | every biped went female |
| 4 Swims | 0x10 Auto-calc stats | swimmers got autocalc |
| 11 No Blood Spray | 0x800 Protected | unkillable by NPCs |

It also dropped bit 9 "No Low Level Processing" entirely. The conversion is
therefore written as an explicit bit-by-bit mapping between named constants,
never a mask.

## <a id="nam5-nam8-widths"></a>NAM5 and NAM8: widths taken from the binary

`NAM5` is `wbUnknown` in xEdit, so its width comes from the binary: every NPC_
in the real Skyrim.esm writes exactly 2 bytes, `FF 00` (verified over 60
decompressed records). Writing it as a u32 would desync the subrecord stream.

`NAM8` "Sound Level" is `wbSoundLevelEnum` (0 Loud, 1 Normal, 2 Silent).
Vanilla writes Normal on 5,116 of 5,118 NPC_ records.

## <a id="crime-factions-derived"></a>Crime factions are derived from the scripts

Oblivion's crime functions read per-faction flags the engine maintains for any
faction the player can offend; there is no TES4 "this is a crime faction" flag
to carry across. Skyrim instead requires Track Crime (DATA bit 6) plus nonzero
CRVA amounts before it accumulates crime gold at all, so the set has to be
derived.

Scanning the scripts is the generic way: whatever faction a plugin actually
tests with `Get/SetPCFaction{Murder,Attack,Steal}` is by definition one whose
crimes it tracks. Matching is on EditorID rather than FormID, so a plugin
defining its own crime faction gets the same treatment as vanilla's `0005D556`.

SCTX arrives with `\r\n` still escaped; the regex only needs the function name
and its first argument, so no unescaping is needed.

These are the GUILD factions a script asks about. The bounty guards act on is
a separate crime faction per realm, which every NPC reports to through `CRIF`;
see [tes_runtime_crime.md](tes_runtime_crime.md#bounty-realms).

### <a id="evil-factions"></a>Members of an Evil faction are no crime victims

TES4, FO3 and FNV FACT `DATA.Flags` bit 1 is Evil (xEdit `wbDefinitionsTES4`,
`wbDefinitionsFO3`): any crime against a member carries no bounty (UESP
Oblivion talk:Factions). Skyrim has no such flag; an actor is a crime victim
exactly when it has a crime faction. So an NPC whose factions, this plugin's
or a master's, are ALL Evil gets no `CRIF` and no crime-faction membership,
the same treatment as one that attacks on sight. Guard classes keep theirs.

🛑 **One non-Evil faction makes the actor a victim again** (same UESP page:
"as soon as they are in a single non-evil faction they cause a bounty").
Morroblivion puts nearly every actor in `0factMorrowind` (Hidden + Evil) beside
its town or guild faction. Testing ANY Evil faction stripped crime status from
3,120 of Morrowind_ob's 3,146 NPCs; only 749 are in Evil factions alone. In
Oblivion.esm the two readings give 886 and 770, and in Nehrim.esm 325 and 269.
All of `AbtruennigeMagier`'s members are in that faction alone.

Aggression alone cannot catch this: Nehrim's `AbtruennigeMagier` mages in
`NQ00Karick` have Aggression 5, so they were written as crime victims and the
player got a bounty for the hit the quest asks for. Census: 117 Evil factions
in Oblivion.esm, 25 in Nehrim.esm, 44 in FalloutNV.esm, none in Morrowind.esm.

### <a id="fallout-track-crime"></a>Fallout: only Track Crime factions make a victim

FO3/FNV adds a second rule. `Actor::HasFactionThatCaresAboutCrime`
(`references/fnv_decomp/src/fallout/ai/actor.cpp` ~78642) is true only when one
of the actor's factions has Track Crime (FACT DATA byte 1, bit 0; xEdit
`wbDefinitionsFO3` "Flags 2"), and the kill path (~143600) adds crime only when
it is. The Evil-only test above still applies on its own. So a FO3/FNV NPC gets
`CRIF` and crime-faction membership only when a faction it holds (template
factions included: they are flattened first) is Track Crime. Oblivion, Nehrim
and Morrowind keep the Evil rule alone.

Raiders broke on the Evil rule: `RaiderFaction` is Hidden + Evil, but raiders
also sit in non-Evil utility factions (`SmokerFaction`, `GeneralIdleFaction`,
`RaiderHumanVoiceFaction`, `MS13CanMez`), so every raider was a crime victim and
killing one added a bounty. Fallout3.esm has 112 Track Crime factions.

## <a id="faction-player-disposition"></a>Faction reactions and player disposition

`_FACTION_PLAYER_DISP` maps a faction's low 24 bits to its Relation disposition
toward PlayerFaction, populated in Phase 0 before any actor converter runs. An
empty map is a safe default: `_player_disposition` then falls back to
Personality alone, which is the TES4 base disposition.

TES4 PlayerFaction is `0x0001DBCD` — the same FormID in Oblivion.esm and
Nehrim.esm, since a Nehrim record over the same master layout keeps the id.

Disposition adds a player-Personality term: +1 per 4 points the player's
Personality exceeds the actor's (UESP Oblivion:Disposition).

## <a id="aggression-tiers"></a>Aggression and confidence are TIERS, not scalars

Both games gate combat on the SAME two axes, only renamed, so the mapping
models the TES4 rule directly rather than bucketing aggression alone.

**TES4** (UESP Oblivion:Aggression / Oblivion:Disposition): an actor attacks a
target when `disposition(actor→target) < aggression - 5`. Starting disposition
toward the player ≈ the actor's Personality, shifted by race/faction reactions;
"enemies are programmed to have NEGATIVE dispositions towards you." Aggression
≤ 5 never attacks; ≥ 106 attacks anyone regardless of disposition.

**TES5** replaces the 0-100 disposition scalar with a discrete combat reaction
(Enemy/Neutral/Friend/Ally) and makes aggression a TIER saying which reactions
it will attack:

| Tier | Name | Attacks |
|---|---|---|
| 0 | Unaggressive | nobody unless provoked |
| 1 | Aggressive | Enemies on sight |
| 2 | Very Aggressive | Enemies AND Neutrals on sight |
| 3 | Frenzied | anybody on sight |

**The key point:** aggression is not "how hostile is this actor", it is "WHICH
REACTION TIER does it attack". Who it is hostile TO lives in the faction graph,
in BOTH games. UESP Skyrim:NPCs#Aggression states it directly: "Together with
the FACTION RELATIONSHIP COMBAT MODIFIER this governs whether the NPC initiates
combat". The player is a Neutral to anyone with no relation to PlayerFaction,
so tier 2 is the line between "hunts its faction enemies" and "hunts you".

Worked through for Nehrim's Benno, a dog in MarauderFaction + BanditFaction
with aggr=30, Personality=10:

    Benno → a bandit : 10 + (-100) = -90 < 25   → attacks   (Enemy)
    Benno → player   : 10 +     0  =  10        → no faction relation at all

MarauderFaction and BanditFaction relate ONLY to each other (-100) and to
CreatureFaction (+20); NEITHER has any relation to PlayerFaction. Benno is
aggressive toward MARAUDERS, not toward you — and Oblivion's own CreatureDog
carries byte-identical data, which is why UESP lists Dog under "Aggressive
Animals" while the dog still never mauls the player on sight.

That is the whole bug the current rule avoids: collapsing a per-target rule
onto one global tier and then resolving it against the player. Any actor whose
hostility is expressed purely as faction relations must land on tier 1 — the
faction graph (converted faithfully into XNAM Group Combat Reaction) then does
the targeting exactly as it does in vanilla Skyrim, whose own horses, deer,
elk, cows, goats, foxes and sabre cats are ALL Aggression 0 for the same reason.

### <a id="calm-aggression"></a>The attack line is a game setting: 5 in Oblivion, 30 in Nehrim

**Code:** `actors/disposition.py` (`calm_aggression`, `fighting_aggression`), `script_convert/converter.py` (`_scale_enum_av`)

Oblivion.exe 0x546190 computes the wish to fight as `fFightDispBase - disposition + fFightAggrBase + aggression +
fFightDistanceBase - 0.005 * distance` and attacks above 0; aggression 0 never attacks. The exe defaults are 50, -80 and
1, and 0x5ea800 never returns a disposition below 0. So no actor whose aggression is at most `-(50 + fFightAggrBase)`
ever starts a fight, whatever its factions say. **Oblivion.esm sets `fFightAggrBase` to -55 (the "aggression - 5" of
UESP); Nehrim.esm does not set it, so its line is 30.** Such an actor is Aggression 0, and its TES4AggressionFaction rank
at most 5, the value the shared Papyrus rule compares with.

Found in MQ18 (2026-12-25): Callisto (aggression 7, his faction dislikes `Creatur` by 50) attacked Arantheal's, Taranor's
and his own horse at the gate of the north, chased one across the country and MQ19 could not go on. Nehrim has 372 actors
with aggression 6 to 30. A fight with a stated target (`StartCombat`) and defending itself are untouched.

### Rejected: gating tier 2 on player-enemy factions

Gating tier 2 on "does a faction make the player an enemy" was tried and is
WRONG. Oblivion's wolves/bears/trolls/mountain lions sit in CreatureFaction,
which has no PlayerFaction relation either, so that rule dropped every predator
to tier 1 and made the wilderness passive.

Skyrim separates these two cases with AIDT's Aggro Radius fields (EncWolf is
Aggression 0 but carries `aggroRadiusBehavior=1`, attack radius 1500) — fields
TES4's AIDT does not have at all (xEdit wbDefinitionsTES4: AIDT is
Aggression/Confidence/Energy/Responsibility/Services/Teaches/MaxTraining only).
The discriminator therefore has to be reconstructed from the TES4 margin below;
no converted actor sets the aggro radius.

### The calibrated rule

UESP Oblivion:Animals draws the exact distinction needed for the dogs: randomly
generated dogs "are Bandit or marauder dogs ... that are hostile towards you,
ALTHOUGH THEY WILL NOT NECESSARILY ATTACK ON SIGHT", while "the other dogs in
the game are all pets of townspeople and are friendly". "Hostile but not on
sight" is precisely tier 1; "on sight" is tier 2.

Two terms decide it:

* **Prey membership** — vanilla's marker for harmless. Its 43 members are
  horses, deer and sheep, several at aggression 100, so no aggression threshold
  can exclude them (this is what broke earlier attempts).
* **The attack MARGIN**, `(aggr-5) - disposition`: how decisively the TES4 rule
  fires. Measured across Oblivion's creatures, known predators have a median
  margin of 48 and tame animals -47, while Benno scores just 8 — hostile in
  principle, not a threat on sight.

### <a id="race-locomotion-flags"></a>Swims, Flies and Walks: a flier walks

**Code:** `creature_races._race_locomotion_flags`

The AI keeps an actor where its race says it can go. Vanilla: SlaughterfishRace
0x00100040 (Swims, no Walks), WolfRace 0x00108948 (Swims, Walks, No Combat In
Water), HorkerRace 0x00100148 (Swims, Walks, fights in water). The DogRace
template carried the wolf's set for every creature, so slaughterfish walked out
of the water and bounced around on land (2026-08-23).

**TES4 Flies becomes Walks (2026-12-21).** It used to be copied to RACE Flies
(0x80). In Skyrim.esm only DragonRace, AlduinRace and UndeadDragonRace carry
that bit: it hands the actor to the dragon flight system, which needs an FLMV
movement type. Everything else that hovers (flame atronach, wisp, ice wraith,
ghost) is a walker whose clips hold it off the ground, as TES4's clips do. With
the bit set, both Oblivion imps of the creature sweep walked 0 units in 50 s of
combat. The copied bit was on the races of 333 actors: Oblivion and Nehrim
imps, cliff racers, netches, Morrowind ancestor ghosts, cazadores, bloatflies,
eyebots, Mister Handies.

**No bit at all means Immobile only in Morrowind.** OpenMW's `Creature::canWalk` needs the bit or Biped, so the Kwama
Queen and the Heart of Lorkhan never move. Oblivion has no such rule: `SE02Gatekeeper1`, the Gatekeeper of a low-level
player, has flags 0 and walks. Nehrim's seven bats and `CreatureGoblinwueste1` have none either, and as Immobile races
they hung at their spawn point for the whole fight (700 units away for 15 s). FO3 and FNV have a separate Immobile bit
(0x800000, FNV `TESActorBase::IsImmobile`), which every turret and ZAX eye carries.

### <a id="tes3-fight-targets-the-player"></a>TES3: Fight targets the player and nobody else

Morrowind's Fight is not a per-target rule. OpenMW's `Actors::engageCombat`
applies `isAggressive` only when the target is the player or a player
follower (actors.cpp:721-731). The one other on-sight fight is a guard
against a hostile creature already in combat. A goblin never attacks an NPC,
and a bystander never joins someone else's fight.

Tier 2 attacks every neutral, and to Skyrim every NPC is a neutral. Before
this rule, a leveled goblin in Arktwend's Upper Mines killed Irfl before his
quest greeting. So a TES3 source never gets past tier 1, and the actor that
OpenMW calls aggressive joins `TES4DispositionHostileFaction`, an Enemy of
PlayerFaction alone. Vanilla does the same: DragonFaction (31 of its members
at tier 1), MQ202EnemyofPlayerFaction and TG09NightingaleEnemyFaction are
tier 1 plus a faction that is the player's enemy. TES3 faction reactions are
-3 to 3, and only -50 or below becomes an XNAM Enemy, so no TES3 faction
makes another TES3 actor an enemy.

"Aggressive" is `Fight + iFightDistanceBase + (50 - disposition) *
fFightDispMult >= 100`, OpenMW's `getFightTerm` at distance 0. Morrowind.esm
and Arktwend both author 20 and 0.2. Disposition is the NPDT's
(`ACBS.Disposition` in the export); a creature counts as 50, as in OpenMW.
This is the same 0-100 faction system the TES4 sources use: a TES3 run makes
all three factions, ranking each actor in `TES4DispositionFaction` at its
disposition and in `TES4AggressionFaction` at its Fight, so a `GetDisposition`
condition reads the faction rank on both games. Only the line differs: OpenMW's
rule here, Oblivion's `disposition < aggression - 5` there. At run time
MorrowindRuntime owns the numbers. Every `SetFight` and every disposition
change (`SetDisposition` re-applies Fight) writes both ranks and joins or leaves
the hostile faction by the same rule, using the runtime's live disposition.
The factions reach it as the `disposition`, `aggression` and `hostile` rows of
`effects_formid.txt`.

Not matched: OpenMW's distance term, `iFightDistanceBase - 0.005 * distance`,
so a Fight-87 wolf engages only within about 1,400 units. Skyrim has no
falloff, and its aggro radius cannot stand in. The CK wiki says a radius makes
the actor attack "a Neutral/Enemy" inside it, and to Skyrim every NPC is
Neutral: vanilla's radius wolves (EncWolfRed, Aggression 0, attack 1500) attack
travelers. So a TES3 hunter engages at Skyrim's detection range.

### <a id="tes3-guards-attack-hostile-creatures"></a>TES3: guards attack hostile creatures

OpenMW's one on-sight fight that does not target the player (actors.cpp:733-780):
an NPC whose class is `Guard` attacks a creature that is in combat within
`fAlarmRadius`, when that creature's Fight term toward the player is >= 100 and
no follow package sides it with someone. The guard's own Fight does not enter
into it. Without this, Arktwend's Nordrand snow wolves (`LandSchneewolf01`)
fought the player beside two dwarf guards who never moved. Tier 2 used to hide
this, because the guards attacked every neutral.

A TES3 run makes two more hidden factions. `TES3GuardFaction` marks every
Guard-class NPC. `TES3HostileCreatureFaction` replaces the hostile faction for
a creature, and like it is an Enemy of PlayerFaction alone. Hostile NPCs stay
in the general hostile faction, because OpenMW's guards leave them alone.
MorrowindRuntime applies the rule itself (`GuardsEngage`, `game_calls_combat.cpp`).
Three times a second it walks the engine's high-process actors. Each guard
that is not already fighting is set (`StartCombat`) on the first member of the
creature faction that is in combat within `fAlarmRadius` (default 2000). At
run time `SetFight` picks the creature faction from the `creature` flag in the
actor table. The factions reach the runtime as the `hostile_creature` and
`guard` rows.

Two static versions failed, measured at Nordrand with the player 4,880 units
away. With the guard and creature factions Enemies both ways, the snow wolves
attacked the guards the moment the cell loaded. With only the guards naming
the creatures, the guards went after the idle wolves themselves. Either way a
guard died before his quest greeting. A faction relation cannot say "only once
the creature is fighting", which is the whole rule.

Not matched: werewolf NPCs, which OpenMW's guards also attack, and its
exception for a creature that a follow package sides with someone.

FO3/FNV does not go through any of this: it already stores both axes in the
TES5 enums. See
[tes5_import_falloutnv_actors.md](tes5_import_falloutnv_actors.md#aggression-is-already-a-tier).

## <a id="confidence-tiers"></a>Confidence: only Cowardly or Foolhardy, plus an own-health threshold

**Code:** `tes5_import/actors/confidence.py`, `attack_score.py`; scripted
changes in [script_convert.md](script_convert.md#confidence-through-the-polyfill).

The two engines mean different things by confidence, so no tier ladder can map
one onto the other:

- **Oblivion** (Oblivion.exe, below): an actor flees when its flee score beats
  every attack it could make. Confidence, its own health and its own best attack
  all count; the enemy plays no part. UESP's "percentage of health lost before
  fleeing" is wrong: Confidence 60 or more never flees in Oblivion.esm, and a
  weak Confidence 10 animal flees on sight.
- **Skyrim** (CK wiki AI Data Tab; 1.6.1170): tiers 0-3 flee when the actor's
  strength divided by its enemy's falls below the tier's setting.
  `fConfidenceCowardly/Cautious/Average/Brave` are 1000 (exe default) / 0.375 /
  0.15 / 0.0375 in Skyrim.esm; the table at 0x1fd51e8 maps tier to setting.
  Strength (0x6b66b0) is current Health ÷ (1 − armor reduction), so it is an
  effective-hit-point ratio; the flee test at 0x70ac60 is
  `setting > own ÷ enemy`, and the combat group re-sums both sides every
  `fCombatThreatRatioUpdateTime` (5 s, 0x80a5f0). Only Foolhardy (4) never flees.

The Nehrim intro shows the difference. The twelve trolls at the Shadowshriek
Mine exit (`MQ00troll01Ausgang`) are authored with Health 1 and Confidence 80 so
they charge through Merzul's wall of fire and die at it (their script kills any
troll within 300 units of a fire marker). Under the old ladder (80 → Brave) a
1-HP troll against the player or Merzul (365 HP) scored far below 0.0375 and ran
away at once, and Merzul walked through the fire after them.

So every converted actor is Cowardly or Foolhardy, which switches Skyrim's
strength comparison off, and Oblivion's own rule decides between them.

### <a id="oblivion-flee-rule"></a>Oblivion's flee rule

Oblivion.exe 0x621b40 picks each combat action by score; the highest wins. The
flee score (0x546cc0) is

`F = Confidence × fAIFleeConfMult + fAIFleeConfBase + (1 − health/max) × fAIFleeHealthMult`

and the actor flees when F is strictly above `fAICombatFleeScoreThreshold` AND
above every other action's score, unless its combat style has Fleeing Disabled
(0x20) or it is over-encumbered (vfunc 0x25c zeroes F). Confidence is the current
value (Demoralize and scripts count). Settings (exe default / Oblivion.esm):
ConfMult −0.5, ConfBase 40 / 30, HealthMult 20 / 10, threshold 10. Nehrim has
no master and overrides none of them, so it runs on the exe defaults.

Two things switch fleeing off for the rest of a fight (CombatController +0x4d):
being over-encumbered when the flee starts (0x620e80), and a counter kept while
fleeing passing `iAIFleeMaxHitCount` 3 (0x624dd9).

### <a id="attack-score"></a>The attack score the flee score must beat

**Code:** `tes5_import/actors/attack_score.py`.

| Action | Score | Where |
|---|---|---|
| Weapon | `fAIMeleeWeaponMult` (2.0) × damage + `fAIMagicSpellMult` (3.0) × enchantment cost, the enchantment only when hostile | 0x612560, 0x547140 |
| Creature natural attack | `fAIMeleeHandMult` (1.3) × int(AttackDamage × fatigue) | Creature vfunc 0x34c = 0x624f90 |
| NPC unarmed | 1.3 × int(`fHandHealthMin` + (`fHandHealthMax` − Min) × min(1, strength term × fatigue × skill term)) | 0x60e270, 0x547280 |
| Touch / Target spell | 3.0 × the spell's cost to this caster | 0x616980 |

- Weapon damage (0x547070) = `fDamageWeaponMult` × base × condition ×
  (`fDamageSkillBase` + `fDamageSkillMult` × skill%) × (`fDamageStrengthBase` +
  `fDamageStrengthMult` × min(Str, 100)%) × fatigue. Skill is clamped
  skill + Luck × `fActorLuckSkillMult` + `iActorLuckSkillBase` (0x547b90). The
  weapon skill is Blade for types 0-1, Blunt for 2-4 (staffs too), Marksman for
  bows (table 0xb086a0). Arrows add nothing.
- A creature reads Armorer to Heavy Armor and Marksman as its Combat skill,
  magic skills as Magic, the rest as Stealth (Creature vfunc 0x284 = 0x6253c0).
  Only a creature with Weapon & Shield uses a weapon.
- An armed NPC considers unarmed only when its Hand to Hand skill is higher
  than its weapon skill; an armed creature never does (both read Combat).
- Fatigue at full is `fFatigueBase`; condition at full is
  `fDamageWeaponConditionBase` + `fDamageWeaponConditionMult`.
- Spell candidates (0x61b1b0): the actor's own spells of SPIT type Spell, an
  NPC's race spells, and carried scrolls. Powers enter only on a random roll
  (`iAINPCRacePowerChance`), abilities and diseases never. A spell counts when
  it has a hostile effect and no summon/bound effect (MGEF 0x70000): with a
  Target effect it is a ranged spell, else with a Touch effect a touch spell
  (0x414fe0, 0x415030). Touch spells score only when unarmed; ranged spells when
  unarmed or the style Prefers Ranged. Each evaluation picks one spell per list
  at random, and fleeing is re-checked every evaluation, so the cheapest spell of
  each list is the one the flee score has to beat.
- Spell cost: a Manual Spell Cost spell pays SPIT.Cost × (`fMagicCasterSkillCostBase`
  + `fMagicCasterSkillCostMult` × (1 − skill%)), skill of the costliest effect's
  school (0x41d320). Otherwise each effect costs max(1, floor(0.1 × BaseCost ×
  max(1, Duration) × Magnitude^`fMagicCostScale` × max(1, 0.15 × Area) × 1.5 if
  Target) × the caster factor for its own school) (0x413890, 0x548b50). No
  Magnitude/Duration/Area flags drop their term. An enchantment pays its ENIT
  cost when No Autocalc is set, else the effect sum with no caster factor.

Not reproduced, because it changes during a fight: a melee actor that cannot
reach its target scores 0 for melee, lower fatigue and weapon condition lower
the attack, a castability check drops spells the actor cannot cast now. A
level-scaled actor is scored at the stats the export stores for it, and its
leveled weapons and spells at the level a level-1 player meets it.

### <a id="flee-margin"></a>The flee margin

With M = max(threshold, best attack score), solving F > M for health gives

`flee when (1 − health) × Q > margin`,  `Q = fAIFleeHealthMult ÷ −fAIFleeConfMult`,
`margin = Confidence + (M − fAIFleeConfBase) ÷ −fAIFleeConfMult`.

Q is 20 for Oblivion.esm and 40 for Nehrim. Margin ≤ 0 flees on sight
(Cowardly), margin ≥ Q never flees (Foolhardy), and in between the actor is
Foolhardy until health falls to 1 − margin/Q. Margin rises by exactly the change
in Confidence, so a script's SetAV only shifts it.

- Every TES4 actor joins hidden `TES4ConfidenceFaction` at rank = its authored
  Confidence and `TES4FleeMarginFaction` at rank = its margin. The attack term
  is capped at Q (it can only mean "never"), and Fleeing Disabled sets it to Q.
- An actor inside the window carries the `TES4ConfidenceFlee` ability: one
  effect per rank k = 1 … ⌈Q⌉−1, conditioned `GetFactionRank(margin) == k AND
  GetActorValuePercent(Health) <= 1 − k/Q`. The engine re-evaluates ability
  conditions itself.
- Each effect's script (`TES4_ConfidenceFlee`) calls
  `TES4Polyfill.ApplyConfidence` on start and finish, which picks Cowardly or
  Foolhardy from the live margin, health and Q. Changing the tier mid-fight
  restarts the fight ([why](script_convert.md#confidence-restarts-combat)).
- Q lives in the Constant global `TES4FleeHealthScale`, read by the effect
  script and by `TES4Polyfill.SetConfidence`.

The factions, global and ability are created by the masterless plugin and
adopted by a dependent through `master_index.find_by_edid`, like
`TES4NoFallDamage`. Vanilla has no constant-effect Demoralize to copy (all 21
of its Demoralize effects are cast), which is why the flee goes through the
Confidence tier instead.

### <a id="morrowind-flee"></a>Morrowind: Flee 100 or never

The Morrowind exporter writes Confidence = 100 − Flee. OpenMW's
`vanillaRateFlee` (`aicombataction.cpp`) scores
`(1 − health%) × fAIFleeHealthMult + Flee × fAIFleeFleeMult` plus a distance
bias of at most `iFightDistanceBase`, and flees only at 100: below Flee 100 the
score tops out near 57, and Flee ≥ 100 flees at once. So a Morrowind actor is
Cowardly (Flee ≥ 100) or Foolhardy and gets no threshold; FO3/FNV already author
the Skyrim tier. Neither source creates the faction or ability.

Redguard (`Source=Redguard`) takes the same path: its export is TES4
vocabulary but authors no Strength, Luck or Oblivion flee rule, so the attack
score came out near zero and every armed actor flee-margined to Cowardly. In
game the opening's pirates crouched and cowered, sabres sheathed (2026-12-15).
Its actors are Foolhardy (Confidence 50) and fight sword in hand.

## <a id="combat-styles"></a>Combat styles: Oblivion's percentages inverted onto Skyrim's multipliers (2026-09-27, confirmed in game: Nehrim mine exit, Charactergen)

**Code:** `tes5_import/actors/combat_style.py`; export layout in
`tes4_export/record_types/actors.py` (`_CSTD_FIELDS`, xEdit wbDefinitionsTES4).

Every TES4 CSTY converts to a Skyrim CSTY with the same FormID, and an actor's
ZNAM points at its own converted style. Before this, CSTY was skipped: creatures
got csWolf (flanking, circle 0.5, walk-back 0.4) or DefaultCombatstyle by
`DATA.Type`, so every authored style was lost, and the exporter read CSTD at
wrong offsets (Flags read at 84, not 80).

**No style means Oblivion's game settings.** An Oblivion actor without ZNAM
fights by `iAIDefault*`/`fAIDefault*` (CS wiki Combat Style). Their compiled-in
values come from Oblivion.exe's setting initializers (`push value; push name`):
dodge 75, left/right 50, block 30, attack 40, power attack 25, stagger bonuses 5,
and so on; Oblivion.esm overrides the stagger attack bonus to 30. The masterless
plugin writes `TES4DefaultCombatStyle` from exe values plus master and own
GMSTs; a dependent adopts it, rewriting it only when it authors one of those
settings.

**Skyrim's side, from SkyrimSE 1.6.1170.** Each chance is
`min + (max − min) × mult` (0x1408dc070, unclamped), with the Min/Max settings
read from their static `{vtable, value, name}` objects
(`tools/disasm/ck_settings_dump.py --pattern`):

| Chance | Multiplier (style offset) | Min–Max |
|---|---|---|
| Attack (0x8dcc20) | Offensive (+0x20), × group term when several attack the player | 0.05–1.0 |
| Block (0x8dce60) | Defensive (+0x24) | 0–1 |
| Circle (0x8dc3c0) | CSCR Circle (+0x68) | 0–0.75 |
| Fallback (0x8dc300) | CSCR Fallback (+0x6c) | 0–0.5 |
| Strafe (0x8ddb30) | CSLR Strafe (+0x78) | 0–0.75 |

An attack against a staggered target is multiplied by
max(Attack Staggered, Power Attack Staggered).

**The mapping** inverts Oblivion's per-decision chance onto the multiplier that
gives the same Skyrim chance. CSAD values come from the record only when the
Advanced flag is set (Oblivion's getters at 0x4a9e70 test it), else from the
settings:

- Attack: (Attack% + attack skill base) × Attack Not Under Attack Mult.
- Block: (Block% + block skill base) × Block While Under Attack Mult.
- Circle: Dodge% × Dodge Not Under Attack Mult × Left/Right%. Strafe copies it.
- Fallback: the non-left/right dodges × back ÷ (back + forward), using the
  Not Under Attack / Not Attacking multipliers. Oblivion's direction chooser
  (0x546e10) weights back and forward by those multipliers times a 1–5 roll.
- Attack Staggered: the chance with the Recoil/Stagger bonus ÷ the chance
  without; Power Attack Staggered: (PA% + its bonus) ÷ PA%.
- Prefers Ranged: vanilla csHumanMissile's 3.2 ranged, 0.83 melee, with the
  ranged mult on magic and staff too.
- Fleeing Disabled: the actor never flees ([flee margin](#flee-margin)).
  TrollStyle carries it, so Nehrim's exit trolls never flee.
- Bash mults are 0 (Oblivion has no bash). Group offensive, avoid threat,
  special attack, flanking and flight keep the TESCombatStyle constructor
  values. DATA is Dueling.

Not expressible per style: actor skill, fatigue and speed terms, timers,
power-attack direction chances, standoff and switch distances, range mults,
rushing attacks, yield and Do Not Acquire. Morrowind sources keep the old vanilla
fallback.

### <a id="fallout-combat-styles"></a>FO3/FNV styles (2026-12-24)

**Code:** `combat_style.py` (`_equipment`, `_is_fallout`), export in
`tes4_export/record_types/combat_style_falloutnv.py`.

Fallout keeps Oblivion's `CSTD` and `CSAD` numbers, so they convert as above, with `CSAD` always applied and none of
Oblivion's flags (Fallout reuses the bits). An actor without a style fights by `DefaultCombatstyle` (0000003D), as
`TESCombatStyle::GetDefaultCombatStyle` has it.

`CSSD` is new. Its Weapon Restrictions (852 New Vegas NPCs name a Ranged Only style) divide the worth of the wrong kind
of weapon by 10,000 (`CombatFormulas::CalcCombatWeaponDPS`, @fnv 0x00646060): a last resort, not a ban, which is what
the `CSGD` equipment multipliers do in Skyrim. A Melee Only actor still shoots at a far foe, which the runtime adds
([why](tes_runtime_guns.md#npc-melee-only)). Not expressible: the cover chance and timers, targeting FOV, combat
radius, and the range multipliers (33 New Vegas snipers author 0 to 3, every common style 1).

The attack chance is for melee only: a Fallout NPC with a gun rolls none
([NPC fire rate](tes_runtime_guns.md#npc-fire-rate)).

### <a id="combat-style-stance"></a>Defensive is capped at Offensive (2026-09-29, confirmed in game: Nehrim trolls)

**Symptom:** Nehrim's trolls backed away as the player closed in, before they
could swing.

**Cause:** Skyrim reads Defensive − Offensive (TESCombatStyle +0x24 − +0x20) as
a stance. Defensive is read only through the getter 0x8dc050, which has 14
callers in SkyrimSE 1.6.1170:
- **On its own** it sets block chance (0x8dce60), block start/stop distance,
  block time, bash chance and cover search distance.
- **The stance** sets the advance radii (0x8dc190), cover wait/attack time,
  `fCombatMaximumOptimalRange*` and `fCombatInventoryDesiredRangeScoreMult*`.
  Above 0, the inner advance radius grows to `fCombatAdvanceInnerRadiusMax`
  (512).
- **The back-up:** 0x870260 walks the actor backward, still facing its target,
  whenever the target is closer than `fCombatBackoffMinDistanceMult` (0.75) ×
  (base + inner radius). The flat `fCombatBackoffChance` 0.25 is just a getter
  (0x8dc580).

Mapping Oblivion's block chance onto Defensive therefore invented a keep-away
distance Oblivion never had. `TrollStyle` (attack 50 → 0.474, block 30 × 2.0 →
0.600) stood 65 units off. With Nehrim's troll reach of 32 edge to edge, that
put the troll outside its own swing.

**Fix:** Defensive = min(Offensive, block) for a style that attacks, so the
stance is never positive. Attack chance is exact, and block only drops where it
exceeded attack. A style with Offensive 0 keeps its full Defensive, as vanilla's
trainers do (`MG01TolfdirWard`, `csHumanMelee_AllD`: 0 / 1.0). Without that,
Oblivion's `HelviusCeciaTraining` block partner lost all blocking.
- **Vanilla:** 19 of 145 styles run Defensive > Offensive: tanks, bosses,
  horses, wisps and the all-defensive ones. `csTroll` is 0.88 / 0.0.
- **Blast radius:** 26 of 127 Oblivion.esm styles and 10 of 44 Nehrim styles
  change. The no-style default drops 0.60 → 0.37 and `TrollStyle` 0.60 → 0.47.
  The largest drops are `CombatKim` 0.80 → 0.37 and `CombatMage` 0.50 → 0.16.
  An actor without a shield blocks at only `fCombatBlockChanceWeaponMult`
  (0.25) of that anyway (0x8dce98).
- **Tests:** `TestCombatStyleConversion::test_defensive_never_exceeds_offensive`,
  `test_never_attacking_style_keeps_its_block`.

## <a id="vendor-factions"></a>Vendor factions

TES4 `AIDT.Services` is a bitmask on the actor; Skyrim expresses the same idea
as membership in a vendor FACT carrying a VEND formlist of item keywords. A
vendor only trades items whose keywords appear in its faction's VEND formlist,
so `_TES4_SERVICE_BIT_TO_SKYRIM_KEYWORDS` MUST stay in sync with the keywords
the item converters emit (`VENDOR_KYWD` in `record_types/common.py`).

Training (bit 14), Recharge (bit 16) and Repair (bit 17) have no vendor keyword
equivalent — Training is handled by CLAS, the others are TES4-only.

Every merchant gets its own vendor FACT, `TES4Merchant_<id>`
(`_merchant_faction_by_npc`); merchants with the same services share only the
keyword FLST. Its VENC (Merchant Container) is the actor's own converted
Oblivion merchant chest when it links one, else a minted chest
([vendor-chest](#vendor-chest)). Until 2026-12-12 chestless merchants shared
one faction per service bitmask, which a shared chest would have turned into
one shared stock across the map.

### <a id="fences"></a>Fences

An actor whose export says `Vendor.Fence=1` gets the vendor faction of Skyrim.esm's nine fences (`ServicesThievesGuild*`,
read 2026-12-25): VENV with Only Buys Stolen Items and Not Sell/Buy both 1, and VEND `VendorItemsMisc` (06CB48), whose two
keywords, `VendorNoSale` and `VendorItemKey`, are then what the fence refuses. No other converted game marks one yet.

### <a id="vendor-faction-needs-plvd"></a>A vendor faction without PLVD is never selected

`Actor::CalculateCurrentVendorFaction` (ID 37383, 1.6.1170 RVA `0x66c250`)
walks the actor's factions and takes the FIRST vendor faction whose VENV hours
contain the current hour, whose conditions (+0xC0) pass, and whose PLVD
location (+0xB8, written by `TESFaction::Load` at `0x3acdab`) is non-null and
within the VENV radius. **A null PLVD skips the faction outright.** All 145
vanilla vendor factions carry PLVD. A faction the selector skips leaves the
actor with no vendor faction: the barter menu still opens, but only on the
actor's carried inventory and gold, so its VENC chest is never read.

So every vendor faction copies vanilla's anywhere-vendors (ServicesDBBabette,
the caravans, the hunters — 26 factions use PLVD type 12 Near Self): VENV open
0-24h, PLVD Near Self. Oblivion merchants barter wherever you talk to them. A
merchant joins ONLY its own vendor faction: the selector takes the first match.

The barter menu copies the merchant's own inventory (`0x1bcd40` → `0x237860`)
and counts form `0xF` in it (`0x234350`), and adds the VENC chest's only when a
vendor faction resolved. So carried gold is SHOWN as vendor gold either way,
but it is not traded: BarterMenu's `ItemSelect` callback (1.6.1170
`0x8eb740`) takes the merchant side from the resolved faction's VENC
(`[actor+0x168]` → faction `+0xD0`). With a faction but no VENC that is null:
a sale pays the player nothing and the sold item vanishes, and a purchase's
gold goes nowhere. Measured 2026-12-12 on Morrowind.esm (GitHub #130): Arrille
(In Cell faction, no VENC) bought an iron dagger; player gold stayed 140,
Arrille's 800, and neither held the dagger. 144 of Skyrim.esm's 149 vendor
factions carry a VENC. Of the five without, Update.esm gives the hunters'
(`WEServicesHunterFaction`) one: an empty respawning `WEMerchantHunterChest`
placed persistent in the `WEMerchantChests` cell, shared by every hunter.
Selling a wolf pelt to a spawned `EncHunterNordF` then paid the player 3 out
of the hunter's own carried gold (10 to 7), and the pelt went into that chest.
So the chest only has to exist; gold stays on the merchant.

### <a id="vendor-chest"></a>Every vendor faction we write has a chest

**Code:** `record_types/vendor_chests.py`

As Update.esm does for the hunters, each merchant's faction with no authored
chest gets one: a persistent placed `TES4MerchantChest` (empty, Chest01,
Respawns), 2000 units under the merchant's first own placement. The reference
is keyed on the faction's EditorID and held back until the navmesh pass is
done, like the NPC markers. One chest per merchant, so what is sold to one is
never on offer at another (Update.esm's hunters share theirs). A merchant not
placed in this plugin gets none. Measured on Morrowind.esm after the fix:
Arrille paid 3 for a dagger (player 140 to 143, Arrille 800 to 797) and it
went into his chest; buying it back moved 10 gold from the player into it.

### <a id="morrowind-merchant-stock"></a>A Morrowind merchant sells what it owns nearby

**Code:** `record_types/vendor_stock_morrowind.py`

TES3 trades the merchant's inventory plus every container with capacity > 0 and
every loose item in the loaded cells whose owner is the merchant (OpenMW
`TradeWindow::setPtr` → `World::getContainersOwnedBy` / `getItemsOwnedBy`). A TR
smith like TR_m4_Ulran_Teryon carries 8 items and owns 115 refs, 16 of them
containers; 611 of TR's 680 ref-owning merchants own a container.

Skyrim's barter builder (`0x1bcd40`, 1.6.1170) has the same rule. When the
resolved vendor faction's PLVD is Near Reference (type 0) or In Cell (type 1)
it walks refs within 10000 units of the merchant (`0x177d728`) and, through the
callback `0x1bd630`, keeps each ref OWNED BY THE VENDOR FACTION (not the VENC
chest): a CONT adds its contents, a loose ARMO/BOOK/INGR/LIGH/MISC/APPA/WEAP/
AMMO/KEYM/ALCH adds itself, anything else is skipped. Near Self (type 12)
walks nothing.

So each merchant of a TES3 source (`is_tes3_export`) that owns stock gets its
own `TES4Merchant_<id>` vendor faction with PLVD In Cell at its placement cell,
and its owned containers (capacity > 0), carriable lights and loose items are
re-owned from the NPC to that faction (`stock_owner`, read by `convert_REFR`).
The merchant is a member, so taking them is still theft. Away from that cell
the faction does not resolve and the Morrowind runtime's ShowBarterMenu trades
the carried inventory only, as TES3 does when the shop is not loaded.

TES3 restocks through respawning containers; the exporter writes their FLAG
0x02 as TES4 `DATA.Flags` Respawns 0x02, which Skyrim reads as the same bit.

### <a id="vendor-factions-in-a-dependent"></a>A dependent adopts its masters' vendor factions

`ACBS.BarterGold` is written only for an actor in a vendor faction, so a plugin
that built none lost every merchant's gold: 20/20 Tribunal, 11/11 Bloodmoon and
778/778 TR_Mainland (Morroblivion mode) merchants with authored gold carried
none. `create_service_records` now runs for every plugin. A support root
(`is_support_root()`: a root master, or the Morroblivion patch) creates all its
records as before, so its FormIDs do not move. A dependent adopts each keyword
FLST, the merchant marker and the trainer FACT by EditorID from its masters and
creates only what they lack, plus a vendor faction for each of its merchants.
Trainer classes are also looked up in the masters' export.

### <a id="barter-gate-ctda-limit"></a>The merchant marker faction: a CTDA ceiling

Every merchant joins one marker faction purely so the Barter topic can be gated
with a SINGLE `GetInFaction` condition.

The barter gate used to OR over every per-service vendor faction (25 of them),
which pushed each Barter INFO to 25-30 CTDAs. Vanilla Skyrim never exceeds 22
conditions on an INFO (max OR-run 20), and past that the engine silently drops
the line — so every Barter INFO failed and merchants lost the topic entirely,
while Training (a 1-condition gate) kept working.

Membership in the marker is what the dialogue asks about; the per-service
factions still do the actual vending via the VEND keyword filter and VENC chest.

### <a id="spell-tomes"></a>Spell merchants sell tomes

**Code:** `record_types/spell_tomes.py`, `record_types/spell_tomes_morrowind.py`

Both games sell a spell straight into the spellbook from a service menu Skyrim
lacks, so every spell a merchant offered becomes a BOOK with DATA flag Teaches
Spell (0x04) in the merchant's CARRIED inventory -- the barter menu always
lists that, chest or no chest. The shape copies vanilla's tomes: FULL
`Spell Tome: <spell>`, KWDA VendorItemBook + VendorItemSpellTome, weight 1.0,
and the model and INAM of the first effect's school
(`SpellTome<School>LowPoly.nif`, `0002FBB3`-`0002FBB7`). Mysticism folds to
Alteration, as the effects do. The value is the spell's base price in its own
game; Skyrim's barter markup then applies as to every other converted item.

**Oblivion rule:** the ordinary spells (SPIT.Type 0) in the merchant's own
list, at `SPIT.Cost x fSpellmakingGoldMult`. Oblivion.esm sets 3.0, which is
UESP's "three times the magicka cost"; `Oblivion.exe` constructs the setting
from `fld1`, so a chain that sets none (Nehrim) prices at 1.0. It is the only
GMST in the executable tying spells to gold. Measured: Oblivion.esm 36 spell
merchants, 588 list entries, all SPEL (one ability); Nehrim has 2 LVSP entries,
which are not sold.

**A dependent's `Spell[]` edit of a master's merchant** is an override of the master's
converted record, so the tomes are a rebuilt run of their own (`_RUN_TOMES` in
`overrides/builder.py`): the master's tomes, told by their BOOK EditorID, leave the
CNTO run and the merchant's own come in; every other item stays.

**Morrowind rule:** OpenMW `SpellBuyingWindow::setPtr` -- the merchant's known
spells of type Spell, minus its race's powers, at
`calcSpellCost x fSpellValueMult`. An NPC whose NPDT is the 12-byte form also
knows what `autoCalcNpcSpells` picks from the whole spell store in store order,
so the chain's binaries are read (the export keeps only mean magnitudes). The
cost port, in float32, reproduces the CS-stored cost of all 708 autocalc spells
of Morrowind.esm and 715 of the TR chain. TR_Mainland has 23 autocalc spell
merchants with no list of their own; every autocalc NPC's AIDT services equal
its class's (6,712 of 6,712), so the vendor factions need no change.

A tome's EditorID is `TES4SpellTome_` or `TES3SpellTome_` plus the spell's, and
a dependent adopts its masters' tome only under its own rule: TR's merchants
price vanilla spells by Morrowind's rule, Morrowind_ob's by Oblivion's.
Measured: Oblivion.esm 311 tomes / 33 merchants, Morrowind_ob.esm 350 / 94,
TR_Mainland 452 / 154.

## <a id="origin-faction"></a>The plugin-origin marker faction

Every actor a file defines joins it, and dialogue that states no plugin-scoped
audience of its own is gated on it (see `dialog_conditions.needs_origin_gate`).

Without it, two converted plugins loaded together cross-talk: Oblivion's
guard/crime/directions/rumour lines are scoped only by `GetIsRace` (or by a
NEGATIVE `GetIsID`), and conversion rewrites `GetIsRace` to a VANILLA Skyrim
race every plugin shares, so Nehrim NPCs passed them. Race was Oblivion's
plugin boundary only because Oblivion was the only file loaded.

EVERY converted plugin creates its own, root or dependent, and gates its own
new lines on it -- unless it defines no actor of its own (a dialogue-only
add-on, or one that only overrides its masters' actors). Then nobody can join
its faction, so its lines gate on the factions of the masters its header lists
instead, the only speakers its author could have meant. Measured on every
dependent exported here, none is such an add-on, so no current build changes.
A plugin's actors join its own and every converted master's
(`origin_memberships`, found by EditorID through
`ChainedMasterIndex.find_all_by_edid`), so dialogue flows DOWN the master chain
and never up or across: Oblivion's generic lines reach Morroblivion's actors,
Morroblivion's never reach Oblivion's, and neither reaches Nehrim's or
vanilla Skyrim's. Dependents' actors used to join nothing: measured on
TR_Mainland, 0 of 9,264 NPCs carried the compatibility patch's origin faction
while 4,322 of the patch's 4,647 voiced barks were gated on it, so nearly every
vanilla Morrowind bark was silent on every Tamriel Rebuilt actor.

A Redguard export joins no master's: Oblivion only lends it creatures
([its own greetings](tes4_export_redguard.md#own-greetings)).

🛑 **Only the masters the plugin's own header lists count, never the inherited
ones.** A plugin also indexes its masters' masters so it can adopt their support
records (see [phase 0](tes5_import_pipeline.md#phase-0-dependent-skips-support-records)).
Those inherited masters sit below the header's first slot (`get_formid_index_offset`),
and `reset_origin_faction` skips their factions. When they were joined, every
Tamriel_Data, TR_Mainland and Sky_Main NPC (633, 9,243 and 950) became a member
of Oblivion.esm's faction. Oblivion's greetings then passed for them, since they
share Oblivion's voice types. Those greetings sit in quests up to priority 90 and
the Morrowind barks in `TES4GenericHELO` at 0, so the Oblivion line won and the
Morrowind ones went unheard.

Dependents used to stay ungated, so a DLC could hand the master's NPCs new
generic lines. Measured on the Morroblivion build before the change: 95 new
lines were scoped only by an Oblivion.esm class or faction, 624 only by a voice
type Morroblivion shares with Oblivion, and 14 non-scene lines by nothing at
all, so vanilla Skyrim followers qualified too. A line that names a master's NPC
with `GetIsID` is still ungated: naming an individual is deliberate. An
OVERRIDE of a master's INFO keeps the master's audience and is never gated.

A barrier door is owned by the origin faction only in the plugin that creates
the support records (see below).

#### What counts as naming the speaker

`needs_origin_gate` looks for one condition that POSITIVELY tests the SPEAKER's
membership: `GetIsID` on any actor, or `GetInFaction`/`GetFactionRank`/
`GetIsClass` on a form at the plugin's OWN index. In an OR group every member
must qualify: Morroblivion's skooma line is `GetIsClass(own) OR
GetIsClass(Oblivion's)`, and the second half lets Oblivion's actors in. Three
more traps, each measured against the Oblivion/Nehrim exports:

- Race and cell look like an audience but name no plugin-owned form:
  `GetIsRace` becomes a vanilla Skyrim race every converted plugin shares. This
  was the cause of Oblivion guard/crime/directions lines on Nehrim NPCs.
- A NEGATIVE test is an exclusion. Oblivion's Rumors channel (1,854 lines) is
  built from `GetIsID(SomeNPC) == 0`; counting it as pinned let 395 rumour lines
  (plus 77 with no conditions) reach Nehrim NPCs.
- A Run On = Target test is about the LISTENER. `GetIsID(PlayerRef)[Target]`
  holds in every conversation; counting it left 55 greeting/rumour/guard lines
  open to any actor.

It is a plain membership marker: no flags, no relations, no vendor data, so it
can never affect crime, combat reaction, or the barter menu.

### <a id="barrier-door-ownership"></a>It also unlocks AI barrier doors

**Code:** `tes5_import/record_types/world.py` `convert_REFR`

Skyrim's AI only passes a locked door it OWNS or holds the key for — the 255
vanilla doors NPCs path through are exactly those (guards with gate keys,
homeowners). Oblivion's AI ignored locks entirely, so a Requires-Key keyless
barrier door with a consume script stranded actors: the CharacterGen back gate
stranded Glenroy.

Owning those doors to the plugin-origin faction grants every converted actor of
a root master the engine's own owner exemption, and costs nothing elsewhere
because the faction carries no crime data. The player is not a member, so the
lock still reads Requires Key and activation stays blocked; the OnActivate
preamble restores the lock after each AI passage.

### <a id="scripted-locks"></a>Doors a script locks get the same exemption

**Code:** `tes5_import/base/scripted_locks.py`, `convert_REFR`

A quest can lock a door its own NPCs still have to use. FO3 CG02 stage 42
runs `CG02ReactorStairDoor.Lock 100`, and at 44 Dad leads the player to the
target range. FO3's own navmesh has no other way there: with the door's
triangles cut out, the range is unreachable from the reactor level. So FO3's
AI walked through the locked door. In our build Dad planned a partial path to
the platform above the range and stood there (MovementBlocked) for good.
Unlocking the door by console sent him to the range marker within 8 s.

A placed door that any script locks by EditorID, and that has no authored
owner, is owned to the plugin-origin faction, like a barrier door. For an
FO3/FNV source a door the script locks at Requires Key (255, or a bare `Lock`
on a door authored at 255) is left alone: FNV's `DoorAccessData::CanUnlockDoor`
refuses that tier without the key, so the source's AI stopped there too
(Vault101ExitDoor, MQ08CaptureDoor). Oblivion's AI ignored every lock, so a
TES4 source has no such exception. Ownership is
static, so it also applies while the door is unlocked, which changes nothing
there. While a script holds it locked, the player sees an owned lock.

### <a id="open-by-default"></a>Open by Default: unlocked refs only

**Code:** `tes5_import/record_types/world.py` `_refr_open_by_default`

TES4 `ONAM` ("Open by Default") is written as vanilla writes it: `XACT` = 13
right after `NAME`, an empty `ONAM` right before `DATA` (all 354 vanilla ONAM
refs). Both engines load it the same way, as bit 8 of the ref's action extra
data, and pose the door open when its 3D loads (1.6.1170: the REFR loader's
ONAM case at `0x2d8436`; Oblivion.exe: `0x4d9f94`, pose at `0x4df54a`).

A LOCKED ref is written closed. Confirmed in-game: CharacterGen's
`CGAmbushCBackGate` portcullis (level 100, `ONAM`) must start closed and
stood open when ONAM was passed through; the party passes it through the
barrier-door ownership above. No vanilla ONAM ref carries `XLOC` (0 of 354).
Unlocked refs need it: Nehrim's `SchattenrufGitterTuer01Ref` trap gate
(`SchattenrufGitterTuerScript`) only acts while `GetOpenState == 1`, so a
closed start left it permanently shut. Counts: 106 ONAM refs in Oblivion.esm
(4 locked), 45 in Nehrim.esm (3 locked).

## <a id="faction-relations"></a>FACT relations: Ally and Friend are not interchangeable

TES4 Relations become TES5 XNAM — `Faction(FormID) Modifier(S32)
GroupCombatReaction(U32)`. The enum is xEdit `wbFactionRelations`
(wbDefinitionsCommon): **0 Neutral, 1 Enemy, 2 ALLY, 3 FRIEND**.

Ally and Friend were previously swapped here (3 written for Ally, 2 for
Friend). Confirmed two ways: the xEdit definition, and a census of Skyrim.esm
where 160 of 200 faction SELF-relations use 2 — a faction is Ally to itself,
never merely Friend.

**Why the swap was a live bug, not cosmetic.** Ally is the tier that makes
members ASSIST each other into combat (UESP Skyrim:Factions — reaction combines
with aggression and Assistance to decide who joins a fight). Oblivion's CG data
has `BladesCG → MythicDawnCG` at +100, which in TES4 is only a disposition
bonus ("these people like each other"); TES4 starts the intro fight with
`StartCombat`, not with the faction graph. Converted with the swap, that +100
became Ally, so the Emperor's guards assisted the Mythic Dawn and turned on the
player — who is a Neutral — instead of on the assassins.

**Reaction thresholds also tightened.** TES4 dispositions are a 0-100 SCALAR
shifting how much an actor likes a target, whereas TES5's Ally is a hard "fight
alongside them" contract. Reserving Ally for a faction's relation to ITSELF
(Oblivion's universal idiom for "we are one group", 147 of 660 relations) keeps
the assist graph vanilla-shaped; a positive relation to a DIFFERENT faction
means "friendly", which is Friend. This is what stops a converted plugin from
silently wiring bystanders into someone else's fight.

<a id="a-weak-liking-that-stops-an-attack"></a>**A weak liking that stops an attack is Friend too.** **Code:**
`actors/faction_truce.py`. Nehrim's three groups of arcane guards (MQ15GolemFaction01 to 03, Aggression 40, Personality
10) like each other by 40: 10 + 40 is above 40 - 5, so in Oblivion they never fight each other, while the player at 10
is attacked on sight. The second puts them on tier 2, which attacks Neutrals, and 40 became Neutral: all nine were
fighting each other and had set MQ15 to 25 before the player reached the hall (2026-12-24). A relation of 1 to 49 is
Friend when no tier 2 member of the faction would attack across it by TES4's own rule. It changes 7 relations in
Nehrim (the 6 guard ones and Dremora to creatures) and 1 in Oblivion (ImperialWatch to
ImperialLegionFriend). A relation some members would attack across stays Neutral.

**FO3/FNV author the reaction itself**, so the modifier thresholds apply only to
TES4. Their XNAM carries the same third field (xEdit omits it only for TES4);
the exporter writes it as `Relation[i].Reaction` and the importer copies it
verbatim. Fallout3.esm sets nearly every modifier to 0 (106 Enemy, 219 Ally,
219 Friend and 122 Neutral reactions), so deriving from the modifier made them
all Neutral: `RaiderFaction → SuperMutantFaction` (Enemy) and `RaiderFaction →
RaiderFaction` (Ally) both read 0 in game, and an Aggressive actor, which
attacks only Enemies, never fought.

### FACT DATA flags are numbered differently in the two games

The old straight passthrough mis-landed every bit: TES4 bit 1 is "Evil" but
TES5 bit 1 is "Special Combat", and TES4 bit 2 (Special Combat) became TES5
bit 2 (unused). Bit meanings per xEdit `wbDefinitionsTES4`/`TES5`:

| Game | Bits |
|---|---|
| TES4 (U8) | 0 Hidden from Player, 1 Evil, 2 Special Combat |
| TES5 (U32) | 0 Hidden From NPC, 1 Special Combat, 6 Track Crime, 7-11/13/16 Ignore Crimes, 12 Crime Gold Use Defaults, 14 Vendor, 15 Can Be Owner |

Crime tracking was inverted too. The old code set the *Ignore* Crimes bits
(7-11, 13, 16) off the Evil flag — the exact opposite of the intent, telling
the engine to ignore murder, assault, stealing, trespass and pickpocket — and
never set Track Crime (bit 6) on anything. Oblivion has no per-faction
crime-tracking flag; see [crime factions](#crime-factions-derived).

XNAM Modifier is written as 0: it is 0 in 1,035 of 1,036 vanilla Skyrim
relations, because the TES4 disposition scalar has no meaning in TES5 and the
reaction enum carries the whole signal.

### <a id="crva-layout"></a>CRVA: the layout that made every crime test false

Layout per xEdit `wbDefinitionsTES5`, verified byte-for-byte against
Skyrim.esm's `WERoad12HorsemanFaction`
(`0101 E803 2800 0500 1900 0000 0000003F 6400 E803`):

    Arrest U8, Attack On Sight U8, Murder U16, Assault U16, Trespass U16,
    Pickpocket U16, Unknown U16, Steal Multiplier Float, Escape U16, Werewolf U16

The old `'<HHHHIfI'` packing was the same 20 bytes but misaligned every field:
the leading U16 swallowed both U8 booleans, so no converted crime faction ever
arrested, and murder/assault/trespass/pickpocket were all left at 0 — meaning
`GetCrimeGoldViolent()` and `GetCrimeGoldNonViolent()` returned 0 forever and
every converted crime-flag test was permanently false.

Amounts follow the vanilla census: all 14 real Skyrim crime factions use
exactly murder=1000, assault=40, trespass=5, pickpocket=25, escape=100. The
25x murder/assault gap is what lets converted scripts tell the two apart (see
`TES4_HasFactionMurder` in the script converter). Werewolf is left 0 — a
converted Oblivion plugin has no werewolf crime.

## <a id="trainers"></a>Trainers

A TES4 trainer advertises a skill and a maximum level in AIDT. Skyrim reads
both off the actor's CLAS, so a trainer needs a CLAS clone carrying its taught
skill — which is why `create_trainer_records` mints one per trainer and
`get_trainer_class_fid` maps the remapped NPC FormID to it.

A trainer therefore no longer has the source class, so each converted `GetIsClass(X)` also asks for every copy of X
(`class_copies.py`): any of them for `== 1`, none of them for `== 0`. Without that, a clothier who also trains never said a
clothier's lines.

## <a id="health-offset"></a>Health is written as an OFFSET, not a pool

**Code:** `tes5_import/record_types/npc.py` (`_health_and_level`),
`actor_common.py` (`convert_CLAS`), audited by `tools/audit/actor_health_audit.py`.

Every playable/Dremora RACE that `RACE_MAP` targets ships Starting Health 50.0
(verified: all 11 target races in Skyrim.esm decode to 50.0/50.0/50.0). The
engine's max health depends on ACBS bit 0x10, **Auto calc stats**
(SkyrimSE 1.6.1170 disassembly):

| NPC | Health | Where |
|---|---|---|
| manual (0x10 clear) | `StartingHealth + HealthOffset` — no level term | TESNPC ActorValueOwner getter `0x3c0130`, Health case → `0x3a9000` reads the ACBS offset |
| auto-calc (0x10 set) | `StartingHealth + HealthOffset + (L-1)*fNPCHealthLevelBonus + (L-1)*iAVDhmsLevelUp*wH/(wH+wM+wS)` | `0x3bf630`, run only when vtable slot 62 (`0x3a8e10`: form type NPC_ and ACBS & 0x10) is true |

`fNPCHealthLevelBonus` = 5.0, `iAVDhmsLevelUp` = 10 (Skyrim.esm GMSTs); `wH/wM/wS`
are CLAS DATA bytes 32–34, the class's Health/Magicka/Stamina weights. The player
(FormID 7) reads a different GMST at the same site. The auto-calc formula matches
935 of 935 vanilla auto-calc, non-PCLM, untemplated NPCs (899 exact, 34 off by one
from the distributor's rounding, and 2 corpses whose negative pool is stored as a
wrapped uint16). The class share goes to magicka and stamina too; a total weight of
0 skips the distribution entirely (checked at `0x3c516b`).

`ACBS.HealthOffset` (int16 at byte 20) is the AUTHORED control; `DNAM.Health` is
only a cache — vanilla proves it is not a function of the record at all (52 groups
of NPCs with identical race/class/level/offset carry different DNAM.Health, e.g.
55 / 51 / 0 / 20971), matching UESP's "otherwise seems to be random".

TES4 `DATA.Health` is the actor's FINAL hit-point pool: typed into the CS for a
fixed-stat NPC, or the CS's calculated result for an auto-calc one (UESP
Oblivion:NPCs#Health). So a faithful conversion solves for the offset:

- **manual**: `offset = pool − 50`, Level untouched.
- **auto-calc**: `offset = pool − 50 − (L−1)*5`. Converted classes write zero HMS
  weights, so no class share lands on top (creatures wear vanilla classes, [which do add one](#creature-levels)).
- **PC Level Mult**: `offset = pool − 50`; the level term tracks the player.

The old rule subtracted `(L−1)*5` from every NPC. A manual NPC got that much less
health, and every one whose pool was below `50 + (L−1)*5` spawned dead: Oblivion
had 9 (Thaurron, level 10, pool 40 → −5; Torbern; Tandilwe) and 299 more low, and
Nehrim had 67 dead and 975 low. The 1/1/1 class weights meanwhile added
`(L−1)*10/3` to each auto-calc NPC (Oblivion 397 of 440 too high, e.g. Umbra
394 → 557). After the fix, `actor_health_audit.py` measures 1,410 of 1,413
fixed-level Oblivion NPCs exact and 0 spawning dead.

When an auto-calc offset overflows int16, Level is raised so its bonus absorbs
the surplus and the offset is re-solved for the remainder, capped at the U16
field limit. That division rounds UP: too few levels leaves the remainder above
the int16 cap and the final clamp would silently lose it. A manual NPC has no
level term to spend, so its pool caps at `50 + 32767`; the three remaining
Oblivion mismatches are the 100,000-health `TestStair`/`TestArena01`/`TestArena02`.

DNAM offsets 36/38/40 are the engine's calculated Health/Magicka/Stamina cache,
not authored stats. The TES4 totals are written there so the cache agrees with
what the engine computes from the offsets (it recomputes on load regardless).
Magicka is Oblivion's SpellPoints; stamina is Fatigue.

## <a id="morrowind-health-is-absolute"></a>Morrowind health is absolute — the same manual-NPC rule

**Code:** `tes5_import/record_types/npc.py` (`_health_and_level`, shared with TES4)

This section once justified a Morrowind-only function that dropped the level term.
The real cause was the general one in [the offset section](#health-offset): the
engine gives only an auto-calc NPC a level term, and TES3 flag 0x10 (autocalc)
maps straight to ACBS 0x10. One rule keyed on the written flag now covers both
games, and it also fixes Morrowind auto-calc NPCs, which the old function left
with the engine's level bonus added on top. The TES3 evidence below still holds.

OpenMW's `MWClass::Npc::ensureCustomData`
(`apps/openmw/mwclass/npc.cpp`) takes the two NPDT layouts apart:

| NPDT | branch | health |
|---|---|---|
| 52-byte (authored) | `setHealth(mNpdt.mHealth)` | used verbatim |
| 12-byte (autocalc) | `autoCalculateAttributes` | `floor(0.5*(Str+End)) + multiplier*(Level-1)` |

An authored TES3 NPC's health is the whole final pool and carries no level term
at all. Subtracting a second, Skyrim-shaped level bonus from it double-counts.

An autocalc NPC's record holds no pools at all. The exporter is a pure dump,
so it writes no `DATA.Health`, `ACBS.SpellPoints` or `ACBS.Fatigue` for one,
and the import used to fall back to 50 health, 0 magicka and 100 fatigue
whatever the level. Arktwend's level-30 Nordrand guard (`NordrandWache01`) had
50 health and was dead, 180 units down the slope from his post, before his
quest greeting could fire.
`npc_morrowind.tes3_pools` now derives the pools at import from the run's TES3
tables, the way OpenMW does. Health is `autoCalculateAttributes`' formula
above. The multiplier is 3, plus 2 for a Combat class or 1 for a Stealth class,
plus 1 when Endurance is a class attribute. Fatigue is
`Str + Wil + Agi + End`, and magicka is `fNPCbaseMagickaMult * Int`
(`CreatureStats::setAttribute` / `recalculateMagicka`). The pools then go
through the same offset rule as an authored one. Not matched: a race or
birthsign Fortify Maximum Magicka ability, which OpenMW adds on top.

The damage is proportional to level. High Bishop Derminus (Arktwend intro,
health 397, level 100) solved to `397 - 50 - 99*5 = -148`, i.e. −98 effective
health: dead on load, before the intro's force-greet. Across Arktwend,
652 of 2,053 NPCs converted to ≤ 0 health, city guards and quest actors
included (a further 50 are authored corpses, which stay dead).

Vanilla Skyrim corroborates that a large negative offset is not how the format
is used: of 5,118 NPC_ records, 395 carry a negative offset, all small and all
on actors meant to be weak or already dead (`CurweDead`, `VeezaraDead`,
`MS06Victim`, the summons). `MS13FrostbiteSpider` sits at level 1200 with offset
−90, which only makes sense if the level term is not being relied on to add
6,000 health back.

Derminus is a manual (52-byte NPDT) NPC, so he now converts to `397 − 50` with
his level untouched, which is what the engine needs.

## <a id="corpses-start-dead"></a>Corpses carry Starts Dead, not just 0 health

**Code:** `tes5_import/actors/starts_dead.py`, `record_types/world.py` (`convert_ACHR`)

TES4 authors a corpse prop as an actor whose base has `DATA.Health=0`. The
health offset reproduces that pool exactly, so the actor loads with 0 health —
but alive: it dies on its first update and never equips its outfit, so it lay
naked (Nehrim `Leiche01Startcelle`, ref `xx1A9288`). The outfit record itself
was correct throughout.

Bethesda's own CK tutorial (`Bethesda_Tutorial_Clutter`) states that "simply
setting the health of an actor doesn't actually cause it to be dead at game
time"; a corpse needs the reference's **Starts Dead** flag, ACHR record flag
`0x200`. Vanilla agrees: ~1,140 of Skyrim.esm's 10,504 ACHRs carry it, and no
vanilla NPC starts at 0 health (the lowest offset is −49). No TES4 ACHR uses
`0x200`, so setting it collides with nothing. Counts: 905 refs in Nehrim, out
of 915 that place a 0-health base (212 bases); 787 such refs in Oblivion.

**A corpse a script resurrects keeps the health path.** The Papyrus
`Resurrect` native (1.6.1170 rva `0x9e99f0`) calls a check at `0x2dd710` —
form type `0x3E` (ACHR) and record flag bit 9 — and on a hit logs "is dead from
the editor and cannot be resurrected" and returns. So a ref named in any
`X.Resurrect` call site (by ref or base EditorID), or placing a base whose own
script calls a bare `Resurrect`, is left unflagged. Nehrim has 10 such refs
(Daromith, the Bestiarium minotaur, the Schattenruf Verbranntes Wesen …); they
still lie unclothed until raised. A resurrect through a ref variable cannot be
resolved statically.

<a id="fallout-starts-dead"></a>**FO3/FNV mark the corpse on its base** (ported
from the ThyMrMan fork, `01162ca0`). The note here used to say Fallout authors
the flag on the reference, and its refs were left as exported. No FNV ACHR
carries `0x200` (xEdit lists only Persistent, Initially Disabled and No AI
Acquire for it); the mark is NPC_/CREA record flag bit 19 (`0x80000`, xEdit
"Unknown 19"). The fork counted 280 such bases in FalloutNV.esm (218 named
`...Dead...`, the rest corpses too) and 399 placements. Their placements now
get Starts Dead, the resurrect rule above included; before, every one loaded
alive.

Creatures share the rule: `creature_levels.health_and_level` pins a 0 pool at
−32768, and their refs get the same flag.

## <a id="hair-color"></a>Hair color: a generated CLFM per authored RGB

Oblivion authors a FREE RGB per NPC (2,482 actors, 571 distinct colors spanning
the whole cube), while Skyrim's HCLF is a FormID into CLFM and vanilla ships
only 15 swatches, all dark and desaturated. Snapping to the nearest vanilla
swatch loses the authored color badly — measured over Oblivion.esm, mean RGB
error 26.9, max 274.5.

So the authored color gets its own generated CLFM, and the vanilla table is
only the fallback for when no writer is available.

## <a id="required-nam-subrecords"></a>NAM5/NAM6/NAM7/NAM8 are all required

All four are `SetRequired` in the TES5 NPC_ definition and present on every one
of the 5,118 vanilla NPC_ records. NAM5 and NAM8 were missing entirely, and
NAM8 "Sound Level" is what lets the engine voice an actor at all — without it
an NPC is silent.

NAM6/NAM7 are Height/Weight, which TES4 keeps on RACE rather than the NPC, so
neutral 1.0 defaults are written and the race's own scale applies.

## <a id="vtck-placeholder"></a>Every actor writes VTCK, even when the voice is 0

**Code:** `tes5_import/record_types/creature.py` (`convert_CREA`),
`tes5_import/actors/creature_races.py` (`patch_creature_voices`)

Creature voices use placeholder-then-patch: `patch_creature_voices` does
`blob.find(b'VTCK', 24)` and SKIPS a record that has no such tag. A creature's
humanoid voice chain (`VOICE_TYPE_MAP[(race, gender)]`, Imperial fallback) yields
0, because no TES4 creature race is in the map, so the old
`if voice: pack VTCK` emitted nothing and all 442 creature NPC_ records ended up
with no voice type. The whole creature sound channel was dead however correct the
SNDRs, animationdata triggers, event tables and `.wav` files were, while the build
log still said "42 generated, 1132 records bound": those were the RACE records,
which carry an 8-byte male/female VTCK and patch fine. A healthy-looking patch
count can cover only one of two record types.

Rule: emission of a subrecord a later pass patches never depends on the value that
pass supplies. After the fix 909 creature actors bind to one of 42 `TES4Cr*Voice`
VTYPs with 0 dangling VTCK. The 442 records still without a VTCK are the `*_Lvl`
TEMPLATE actors (`TPLT` set, `ACBS=0`), which inherit from their template, as
vanilla LCharacter records do. Census: all 3,887 vanilla Skyrim.esm NPC_ records
carry a non-zero VTCK.

## <a id="hdpt-valid-races"></a>Head parts: RNAM decides who can see the hair

Skyrim gates which races may wear a head part on the RNAM Valid Races FLST, and
getting it wrong makes the hair INVISIBLE in the race menu for every race not
on the list.

`000A8023` is `HeadPartsHumansandVampires` — **humans only**, despite the name
this constant used to carry. Pointing every converted hair at it is why only
Nords and the other human races saw the new hairstyles while
Argonian/Khajiit/Orc/Elf saw none of theirs. The FLST names are read out of
Skyrim.esm:

| FLST | Meaning |
|---|---|
| 000A8023 | HeadPartsHumansandVampires |
| 000A8024 | HeadPartsElvesandVampires |
| 000A8032 | HeadPartsOrcandVampire |
| 000A8039 | HeadPartsArgonianandVampire |
| 000A8036 | HeadPartsKhajiitandVampire |
| 000A803B | HeadPartsRedguardandVampire |
| 000A8027 | HeadPartsDremora |
| 000A803F | HeadPartsAllRacesMinusBeast (19 races) |

Which list an Oblivion hair belongs on is matched on its EditorID. Oblivion
names every hair for the race it was authored for, and the mesh filename agrees
with the EditorID on all 57 records (checked), so this is the plugin's own
statement rather than a guess. Order matters: `DarkElf` and `HighElf`/`WoodElf`
must be tested before the bare `Elf` substring.

Vanilla routes its own hair exactly this way — censused over Skyrim.esm's hair
HDPTs: every Khajiit hair uses 000A8036 (x21), every Orc 000A8032 (x43), every
Elf 000A8024 (x36), plus Argonian 000A8039 and Dremora 000A8027.

A variant for a family other than the hair's home family carries that
family's list (`FAMILY_RNAM` in `npc.py`); see
[Hair variants follow the wearer](asset_convert_armor.md#hair-variants-follow-the-wearer).

### NAM0 races-tri does not apply to hair

`HDPT.NAM0` Part Type is 0 Race Morph, 1 Tri, 2 Chargen Morph. All 123 vanilla
hair HDPTs that carry a part use NAM0=1. A NAM0=0 races tri was tried on
converted hair and **the engine does not apply it to type-3 (Hair) parts** —
vanilla only ships one on heads (type 1) and beards (type 4), and in game the
hair rendered unmorphed.

Per-race conformance is instead BAKED: one mesh per race GROUP, gated by the
RNAM race lists, which is vanilla hair's own architecture. Generic hair (no
race in its EditorID) is emitted once per group, because the in-game head is
base mesh + the wearer race's races-tri morph and the scalp measurements split
cleanly (`head_fit.GROUP_MORPHS`): all five human races plus Dremora wear the
BASE scalp (morphs <= 0.15 there), the three elf races share one shape (2.6 off
base), Orc its own (1.5). The human mesh serves two HDPTs — the humans+vampires
list and the one-race Dremora list, which share that base scalp.

## <a id="new-races-by-face-parts"></a>A plugin's own race stands in by its shared face parts

**Code:** `tes5_import/base/race_lookup.py`

An NPC's Skyrim race comes from its TES4 race FormID (`TES4_RACE_FID_TO_EDID`
-> `RACE_MAP`). A race a plugin adds has an id no table knows, and used to fall
back to Imperial whatever it looked like. Nehrim's playable Halb-Aeterna (215
NPCs, plus three RenMysticElf variants) are authored with Wood Elf ears, so they
became Imperials with a human head and human-fitted hair.

The authored data answers it: the new race is matched to the KNOWN races by the
face-part meshes they author, and takes the one sharing the most paths. The
Halb-Aeterna share `EarsWoodElf.nif` (and the mouth/teeth/tongue) with Nehrim's
Sternling, which carries Oblivion's WoodElf FormID, so they become Wood Elves.
When the best matches name different races — every human-eared new race ties
across all the human races — the race keeps the Imperial fallback, so
Alemanne1 and the other Nehrim human variants are unchanged. In
Morrowind_ob, Dagoth Ur and the Ash Ghoul/Zombie/Slave/Vampire races are
authored with `EarsWoodElf.nif` and become Wood Elves the same way.

Only the actor's race uses it (`_actor_race_edid`, leveled-actor shells);
`GetIsRace` on a plugin's own race is already a marker-faction test
(`race_factions.py`), and voice types resolve from the plugin's own race
EditorIDs first, so neither moves.

## <a id="morrowind-faces"></a>Morrowind faces: authored head and hair, measured sliders

**Code:** `tes5_import/actors/npc_face_morrowind.py`, `asset_convert/character/morrowind_head.py`,
`tes5_import/generated/morrowind_faces.json`; export lines from `_emit_head_parts` in
`tes4_export/record_types/morrowind_actors.py`.

A TES3 NPC names a head and a hair BODY part (`BNAM`, `KNAM`), each reused by
many NPCs: the top Dark Elf male heads carry about 110 NPCs each in
Morrowind.esm. Across Morrowind, Tribunal, Bloodmoon, Tamriel_Data, TR_Mainland
and Arktwend, 12,939 NPCs use 846 heads and 678 hairs. Before this, the
exporter dropped both, so every NPC was bald with the race's neutral face.

The export writes `MorrowindHead`, `MorrowindHair` and each part's mesh
(`...Model`). The import builds:

- **Hair and beard** from a hand-made table of the closest vanilla head part,
  keyed by BODY id. It was made by rendering every part (`tools/nif/nif_render.py`
  contact sheets, hair on its paired head), matching against the playable
  vanilla hairs and beards rendered on Skyrim heads, then hand-reviewing every
  low-confidence row (62 of 167 hairs and 21 of 50 beard picks corrected). An
  empty pick means bald / clean-shaven. Morrowind paints beards into the head,
  so the beard is keyed by the HEAD id. Arktwend reuses 34 vanilla ids with
  its own meshes; the Morrowind answer wins.
- **Validity per race**: a pick is written only if its vanilla FLST lists the
  NPC's Skyrim race. Tamriel Data marks some heads with a race other than the
  NPC wearing them (a Dark Elf head filed as a beast race). A hair that fails,
  or is missing from the table (another plugin's part), takes a hair from the
  race's playable pool, chosen by the hair id's CRC — the same part always
  gets the same hair.
- **Sliders (NAM9)**: seven proportions of the head mesh (nose reach, nose
  drop, jaw width, chin reach, chin length, brow reach, cheek width), each
  divided by head height. Each becomes a z-score against the other heads of
  its Morrowind race and sex in this run (all heads when a group has fewer
  than 6), clamped to ±2.5, and lands on Skyrim's slider as
  `vanilla mean + z × vanilla spread`. Slider directions come from SKSE's
  `FaceMorphList` enum (`kMorph_NoseShortLong`: positive is long, and so on).
  Vanilla means and spreads are a census of Skyrim.esm's non-templated NPCs
  per playable race and sex (spreads 0.3–0.8 everywhere). Unmeasured sliders
  sit at the race mean. Each NPC then adds noise of 0.1 × spread seeded by the
  CRC of its EditorID, so NPCs sharing a head look related, not identical.
- **Skin** is the median color of the head's texture, written as the
  skin-tone tint layer — Morrowind's head textures carry their own tone
  (a Nord head samples pink, a Dark Elf head gray).
- **Hair color** is the hair texture's median, mapped to the nearest vanilla
  CLFM (`map_hair_color`). A generated CLFM would be keyed on a computed
  color, which the FormID rules forbid.
- **Weight (NAM7)** is the race's vanilla mean (vanilla writes 0–100; the
  census means run 15–64) with the same 0.1 × spread noise. Other sources
  still write 1.0.

Meshes resolve through the plugin's and its masters' asset trees, then the
Morrowind install's archives (`morrowind_assets`); a head that cannot be read
keeps the race mean plus noise. Measuring takes about 12 ms per part.

## <a id="package-order"></a>AI packages keep TES4 order

Both engines run the first package whose conditions pass, so the ORDER is the
behaviour. Quest packages are excluded from the PKID list: they reach the actor
through a QUST reference alias (ALPC), which is what lets them outrank this
standing schedule.

## <a id="creature-sound-channels"></a>Creature sound: only Hit rides the record

Both games use the SAME enum for CREA sound types 0-9 (xEdit
`wbSoundTypeSounds` is one shared struct), but the census of all 5,118 vanilla
Skyrim NPC_ records is the contract for which slots the TES5 ENGINE actually
reads from the record: **31 Hit, 4 Attack, 1 Left Foot, and ZERO of everything
else**. So only Hit rides the record; the rest travel the channels vanilla uses:

| TES4 slot | Channel |
|---|---|
| 0-3 feet | ARMA.SNDD footstep chain (`creature_footsteps`) + FootFront/FootBack animation events |
| 4 Idle / 5 Aware | single-play vocal states entered via ActionIdle/ActionIdleWarn IDLE records (`hkx_behavior` vocal states + `creature_idles`) |
| 6 Attack | SoundPlay annotation at the swing frame of each attack clip |
| 8 Death | annotation on the death clip when one exists |

Idle and Aware must NEVER be per-loop clip annotations or chance-100 record
slots: both made the creature vocalize non-stop, continuing after death.
Writing the Death slot vanilla never writes risks untested engine paths in the
kill flow. Attack is annotation-driven even though vanilla has 4 record entries
— writing both channels would double the bark.

CSDC is the AUTHORED TES4 play-chance, not a hardcoded 100. CSDI is written as
the TES4 SOUN FormID and patched to the real SNDR after Phase 3
(`patch_actor_sounds`): the descriptor does not exist yet, and pre-allocating
its id would shift every other generated FormID — which is what broke the
Slot44 patch and left NPCs unarmoured.

A creature with no own sounds falls back to CSCR inheritance, exactly as both
games do (817 of 909 Oblivion CREA and 725 of Skyrim's NPC_ records inherit
rather than define).

### An OVERRIDE's CSDI is already resolved

An override of a master's actor takes its bytes from the master's
already-converted record, so the CSDI already holds a real SNDR **in the
master's id space**. `sndr_map` is keyed on the low 24 bits only, so masking
such an id looks it up in the wrong space, finds nothing, and the whole
CSDT/CSDI/CSDC group is dropped — which silently stripped the sound block from
all six creature-derived NPC_ overrides in Knights.esp (CreatureWolf's
`CSDI 016D9202` is `TES4_NPCWolfInjured_SNDR`).

A CSDI whose index byte names a MASTER is therefore left alone.

### CSCR chains are flattened

TES4 lets inheritance CHAIN (rat variant → base rat → …); vanilla Skyrim CSCR
always points ONE hop to an actor with a direct array, and the sound-commit
regression window is exactly when non-vanilla record shapes entered the kill
path. So the chain is resolved at convert time and the sounds written directly,
after the CSDI→SNDR patch so the inlined bytes carry real descriptor ids.

## <a id="creature-scale"></a>Creature scale rides NAM6, not the RACE

TES4 sizes a creature with a PER-RECORD BNAM base scale; only humanoids take
their height from the RACE (Male/Female Height in RACE DATA). The creature
converter used the NPC_ default of 1.0, so every creature shipped at 1.0x no
matter what it was authored at: Anequina's bull elephant (BNAM 3.5) rendered a
third of its size and Nehrim's chickens (0.4) two and a half times theirs.
**754 of the 1,903 CREA records** across Oblivion/Nehrim/Anequina carry a
non-1.0 BNAM.

NAM6 is the direct equivalent — both engines multiply the base height by the
placed ref's XSCL, so the per-ref scale (already preserved by `convert_ACHR`)
keeps layering exactly as in TES4. Vanilla uses the field the same way, up to
3.3 on a giant and down to 0.6.

The scale must live on the RECORD, not the generated creature RACE: one race is
shared by every CREA with the same mesh folder, so a race-level height would
collapse the elephant bull/cow/calf to a single size.

## <a id="creature-stat-offsets"></a>Creature stats ride per-record offsets

A creature's generated RACE is SHARED across every CREA with the same mesh
folder, so it carries only a flat base and the per-record ACBS offsets carry
the creature's whole TES4 pool (`creature_levels.health_and_level`).

Magicka is the same split: the shared race's starting magicka is 0, so the
actor's whole TES4 SpellPoints pool rides in `ACBS.MagickaOffset`. Without it a
spell-knowing creature has 0 magicka, cannot pay any cast cost, and never casts
— vanilla's atronach carries the same split (race base + MagickaOffset 50).

TES4 flag 0x80 "PC Level Offset" makes Level an additive offset from the
player's; TES5 reuses the bit as "PC Level Mult", where Level is a fixed-point
multiplier (1000 = 1.0x). A raw TES4 offset (0..5) read as a multiplier is
0.000x..0.005x, which the CK clamps to the 0.10 minimum, so a PC-levelled actor
defaults to 1.0x, and [its ability](#creature-levels) carries the offset.

### <a id="creature-levels"></a>A creature that levels with the player authors its stats per level

**Code:** `tes5_import/actors/creature_levels.py`

Flag 0x80 means the same thing in Oblivion, Fallout 3 and New Vegas: DATA.Health, SpellPoints and Fatigue are multiplied
by the creature's level, and its attack damage gains 1 and its three skills 2 per level (`fCreatureCalcDamage` 1.0,
`fCreatureCalcCombat/Magic/Stealth` 2.0). Oblivion.exe: health 0x51ca10, magicka 0x51caa0, fatigue 0x51cad0, damage
0x51c980, skills 0x51cb00/0x51cb80/0x51cc00, the level 0x4677f0 (the player's plus ACBS.Level, held between CalcMin and
CalcMax, never under 1). FNV decomp: `TESCreature::GetFormHealth`, `GetAttackDamage`; its level is the player's times
ACBS.Level / 1000. These creatures used to ship the per-level stat as the whole pool. Beside a level-16 player an ogre
(26 a level) had 176 health for Oblivion's 416 and hit for 22 instead of 38. It touched 284 of Oblivion's 914 CREA, 21 of
Knights' 51, 19 Nehrim, 46 Morrowind_ob, 36 Elsweyr and 45 New Vegas.

TES5 has no per-level stat and no level offset, only a multiplier, so:

- Skyrim adds its own 5 health a level (at the player's level within the bounds, with no offset) **and** the class's share
  to a PC Level Mult actor, with or without Auto calc stats: measured 566 for an ogre meant to have 416, exactly 10 x 15
  too much, on a build that cleared the flag. So these creatures wear `TES4LevelledPredator` / `TES4LevelledCaster`, the
  vanilla class with its health, magicka and stamina weights zeroed, and only the 5 a level is left to solve out.
- The record carries the least health it needs at any player level, and its magicka at player level 1. One constant Ability
  per distinct set of authored stats adds the rest with vanilla's own fortify effects, each conditioned on
  `PlayerRef.GetLevel`, so the offset and both bounds come out exact for player levels 1 to 100.
- Magicka, stamina and damage come in binary steps (at most 7 each). **Health must not**: effects re-check their conditions at
  their own moments, and an ogre with 5 health left died 6 times out of 6 as the player went from 16 to 17 or 32 to 33, the
  small steps gone before the large one came. Each health step switches once, on for a gain and off for a loss.
- FO3/FNV's level multiplier is written as authored; a TES4 offset has no TES5 field, so `GetLevel` reads the player's level.
- Skyrim's own 5 a level is a floor. A weak creature whose level lies well under the player's has up to 15 health too much
  (21 of 458 records; two of them, both rats, more: `SE11SanctifiedRat` has 4 a level and gains 1 too much each). Skills are not
  carried: an auto-calc actor's come from its class and level.

**A fixed level** keeps Auto calc stats, and its class adds health too: the vanilla classes these creatures use weigh
health, magicka and stamina 3/0/3 (`EncClassAnimalPredator`: 5 health a level) and 2/3/0 (`EncClassBanditWizard`: 4). The
offset used to solve out only the engine's own 5 a level, so a level-10 mountain lion had 205 health instead of 160, and the
median creature above level 1 had 21 to 32 percent too much, by plugin. The wizard class's 6 magicka a level still comes on top.

### <a id="outsize-health"></a>More than 32,767 health needs a race of its own

**Code:** `tes5_import/actors/creature_levels.py` (`outsize_pool`), `creature_races.py` (`_race_shape`, `start_health`)

An auto-calc actor's health is summed in 16 bits (1.6.1170 `0x3bf8ce`: `add ax`, race start + offset + level bonus, stored
at `TESNPC+0x1b4`) and read back signed (`0x3c01c5`: `movsx`), so none can have more than 32,767. Raising the level until the
bonus made up the pool, the old rule, summed to the right number and wrapped: Nehrim's 51,000-health arcane golems read
-14,536 and loaded dead, so MQ06 stopped at stage 21. Before the class share was solved out they had read about 3,600, alive
by luck. Without auto-calc the engine reads the race's start as a FLOAT plus the offset (`0x3c01e6`), so such a creature
clears the flag, keeps its authored level, and wears a variant race `TES4<Edid>RaceHealth<pool>` that starts at its pool.
The group's own race keeps 50 and its FormID. Nehrim has 13 (the six golems and Melvin's summoned creature of MQ06, the MQ16
rat, five late bosses); Oblivion and Knights none. A creature with no converted project wears a vanilla race and stops at
that race's start + 32,767 (MQ34Seelenlicht and MQ38Seelenlicht, 43,136; MQ34Eliath, 34,464).

**Testing by level:** a level-up opens the Morrowind character sheet's level-up screen, which pauses the world, and a creature
spawned while it is open never gets its abilities. Set `[CharacterSheet] Enabled=0` in the instance's LegacyRuntime.ini first.

### <a id="creature-unarmed-damage"></a>Unarmed damage: race base plus a per-creature ability

**Code:** `tes5_import/actors/creature_unarmed.py`

Unarmed damage has no per-NPC field, and the shared race used to take its
DATA unarmed damage from whichever creature founded it. The eight SE02
Gatekeepers share one race and are authored 10/15/20/25/31/40/49/58; all
eight shipped hitting for 40 (Gatekeeper 6's).

Vanilla splits it the same way it splits dragons, vampires and werewolves: the
race carries a base and each stronger NPC lists an Ability of
`AbFortifyUnarmedDamage` (Skyrim.esm 0x000424E2, PeakValueModifier on
UnarmedDamage) for the rest — `crDragonUnarmedDamage02..05` are +25/+75/+125/+175.
So the race now carries the WEAKEST authored `DATA.AttackDamage` of the
creatures sharing it, and every stronger creature gets
`TES4<race founder>UnarmedDamage<N>` (+N − base) appended to its SPLO. The
FormID is keyed on the race key and the authored damage, so creatures of one
race that hit equally hard share an ability. Oblivion.esm: 202 abilities,
0 existing FormIDs moved. Confirmed in game (SE02 Gatekeeper scene).

## <a id="fallout-creature-voices"></a>A FO3/FNV creature keeps its authored voice type

**Code:** `tes4_export/record_types/actors.py` `export_CREA` (`VTCK.Voice`), `creature_races.patch_creature_voices`.

FO3/FNV CREA records name a voice type (VTCK) as NPC_ records do: robots are creatures with voices like
`RobotRoboBrain`, `RobotProtectron` and `RobotMisterHandy`. The exporter wrote VTCK for NPC_ only. A talking
creature therefore fell through the race chain to `TES4MaleImperial`: its lines were gated `GetIsVoiceType
TES4MaleImperial`, their voice files moved to that folder, and `patch_creature_voices` then gave the actor its
generated creature voice (`TES4CrRobobrainVoice`). The gate never matched, so the line could never be said. FO3
MQ03: the Vault 112 robobrain's "Welcome to Vault 112, Resident!" (GREETING 0009296B, which sets 65) stayed
silent, and activating it opened nothing (headless fo3 r31). VTCK is now exported, the dialogue pass maps it
through `FALLOUT_VTYP_BY_SOURCE` as for NPCs, and the creature-voice patch leaves an authored FO3/FNV voice type in
place. Oblivion creatures have no VTCK, so nothing changes for them.

## <a id="crea-vtck-always"></a>A creature's VTCK is ALWAYS emitted

Even when the humanoid chain yields nothing — the normal case for a creature,
since no TES4 creature race is in `VOICE_TYPE_MAP`. Skipping it broke two
things:

* Vanilla never ships an actor without one: all 3,887 Skyrim.esm NPC_ records
  carry a non-zero VTCK.
* `creature_races.patch_creature_voices` rewrites this slot in the packed bytes
  once the creature VTYPs exist, and it can only patch a subrecord that is
  already THERE — it finds VTCK or skips the record.

Omitting it left all 442 converted creatures with no voice type at all, so
every creature sound channel was dead no matter how correct the descriptors,
triggers and audio files were.

## <a id="crea-spells"></a>Creatures carry spells through SPLO

Exactly as NPCs do — the stunted scamp's fireball, a summoner's summon, an
atronach's touch attack. `convert_CREA` simply never emitted them, so all 600
of the 914 Oblivion CREA that know a spell shipped with none and could not cast
whatever the behavior graph offered them.

Order is RNAM → SPCT → SPLO[] → COCT → CNTO, verified against both the xEdit
TES5 definition (`wbDefinitionsTES5.pas`) and a real Skyrim.esm dump.

## <a id="race-weapon-bits"></a>A race's weapon bits are its weapons' animation types

**Code:** `tes5_import/actors/creature_races.py` `_item_vnam_bits`, `equipment.weapon_anim_type`.

RACE VNAM ("Equipment Flags") is a hard gate in front of a creature's inventory. The
template value, DogRace's hand-to-hand only, once left armed goblins, dremora and
skeletons fighting bare-handed with their weapons in CNTO. Bits 13 and up are set in
every vanilla race (`FFFFE…`); the low bits vary (FalmerRace `FFFFEE8B`,
DraugrRace / SkeletonRace `FFFFE6FF`, NordRace `FFFFFFFF`).

The engine tests the bit numbered by the weapon's own AnimationType, and it reads the
weapon's raw type, so FalloutRuntime's hand type 13 does not apply: in SkyrimSE
1.6.1170 the ranged combat item's factory (0x812910, which builds
`CombatInventoryItemRanged`) first calls 0x678190, and that function returns false
for a flagged weapon (+0x198 bit 0), else takes the anim-type byte (+0x19d) and asks
the race at 0x3e11f0, `bt dword [race+0x428], animType`. So a crossbow (type 9)
needs bit 9, which xEdit labels "Spell" (and bit 12 "Crossbow"). The converter
used to map the TES4 weapon type to bits after xEdit's names, and read FO3/FNV
WEAPs through the TES4 enum: Liberty Prime's laser (FO3 type 5) counted as an
Oblivion bow, bits 7 and 12. A gun converts to type 9, the race lacked bit 9, and
no converted creature could use a gun: the AI never built a ranged item, never
equipped it, and never attacked (fo3 m11_8 .. m11_15). Each carried weapon now
sets `1 << weapon_anim_type(rec)`, the same function the WEAP converter writes
DNAM from, so race and weapon cannot disagree.


## <a id="ranged-races-do-not-tilt"></a>Race tilt does not set the aim pitch (theory dropped)

Tried and reverted (fo3 m11_37 .. m11_39): clearing DogRace's Tilt Front/Back on races that carry a ranged
weapon, read as the source of Liberty Prime's body pitch (angle X 8.72) at bus 01. With the bit cleared his
angle X still read 8.24: the engine pitches an aiming actor toward its target from 0.75 of its bound height.
The working fix places an embedded gun's `WEAPON` node there:
[embedded gun origin](asset_convert_falloutnv.md#embedded-gun-origin).

## <a id="caster-race-needs-a-castable-spell"></a>A creature race is a caster only for a castable spell

**Code:** `tes5_import/actors/creature_races.py` `_creature_equip_flags`.

A generated creature race is shared by every CREA with the same mesh folder and
body set, so its VNAM equipment flags are the union over all of them: goblin
berserkers, warlords and shamans share one skeleton but carry blades, bows and
staffs. Hand-to-hand is always set, the one bit even DogRace carries. A census of
99 Skyrim.esm races: 60 set the Spell bit, 31 are exactly `FFFFE001` with neither
spells nor weapons.

The Spell bit (and with it the LeftHand QNAM slot a caster needs) used to follow
`SpellCount > 0`. That counts Oblivion Diseases (SPIT.Type 1) and Abilities
(Type 4), which are passive and never equipped. Nehrim's nightmare-troll race
turned into a caster because two of its ten creatures carry
`KrankheitTrollpest` (Disease), `MobGhostEffectGreenNoAlpha` and
`MobEigenschaftWaffenresistenz100` (Abilities), although no creature on it knows
a castable spell and its graph has no cast states. The bit now requires a spell
the actor casts (resolved through leveled spell lists by `_spell_effect_ranges`),
so that race is fists-only with the RightHand slot, like the plain troll race.
Cast means Spell (Type 0), Power (2) or Lesser Power (3): the first version
required Type 0 alone and left 163 Oblivion creatures whose only attacks are
Lesser Powers (ghosts, atronachs, spriggans, Shivering Isles creatures) without
the Spell bit, so they never attacked
([powers in hand](tes5_import_magic.md#actor-powers-in-hand)).

<a id="castless-rig"></a>**A rig without a cast animation is no caster either.** Oblivion fires a spell at the Hit key of the
CastSelf, CastTarget or CastTouch animation, so a creature whose folder has none of the three never casts, whatever
its spell list says: the Shambles carries `SEShambleFrostTouch` and only claws. Skyrim's AI
put the spell in the creature's hand, walked to spell range and waited there for a cast its graph cannot play.
Morroblivion's snow wolf (`0BMwolfsnowunique`) and netches stood 574 units from the player for the whole fight.
Clearing the race's Spell bit changed nothing: the AI weighs the spell list whatever the race says. What it obeys is
the combat style's magic equipment multiplier (CSGD +16). `creature_combat_style` gives such a creature
`<its style>NoMagic`, the same style with that multiplier at 0; the spell list stays, for scripts that cast from it.
Morrowind-format rigs always have a cast
([cast without a cast group](tes4_export_morrowind.md#cast-without-a-cast-group)).

<a id="unaffordable-spells"></a>**A creature whose magicka pays for no spell it knows is no caster either.** Morrowind and
Oblivion refuse a spell that costs more than the caster has (OpenMW `getSpellSuccessChance`; Oblivion.exe 0x5f44a0, which
its AI asks of every candidate spell, compares the cost with actor value 9), and a creature's pool is fixed, so the centurion spider
(20 magicka, `poisonbloom` at 39) only ever bites. Skyrim discounts the cost by the caster's skill: the converted spider
paid about 13 of the 32 it has, regained that in 2.5 s, and stood 1,656 units away throwing poison for 50 health a cast for the
whole fight. From 700 units or less such creatures close in and swing, so a fight started close hides it. They
get the same `NoMagic` style. `affords_a_spell` (`spell_budget.py`) weighs each Spell at the source game's price for that caster (TES3: the
flat cost), a leveled spell in every form it can take. A PC Level Offset
creature's SpellPoints are per level (UESP: an ogre's 26 health is 26 x its level), so `CreatureGoblin4Shaman` with 15
pays for its spells at level 13. Powers and Lesser Powers are free, so knowing one is enough.

**A caster that empties its pool far away waits there, in vanilla too.** Skyrim's AI picks what to hold by score and
does not ask whether the magicka is there. Drained 1.5 s into a fight 1,600 units off, vanilla's `EncAtronachStorm`
(50-damage bolt, 30 unarmed) closed in 0 of 6 times and `EncAtronachFlame` (20-damage bolt) 6 of 6; converted casters split
the same way (`SummonXivilai` 6 of 6, `SummonLich` 1 of 6, `OGCreatureDaedroth` and `KvatchScampStuntedPatrol` 0 of 6).
With the player beside them all of these swing. `SummonAtronachFlame` and `SE05Ghost` do not, but their attack spells are
free and a natural fight never drains them.

This was found while chasing the intro black troll (`SchattenrufAlptraumTroll01`)
that swung once and never again, but it was NOT that bug's cause: the troll still
refused after this change. The cause was a hit window on its recoil clip
([asset_convert_creature.md](asset_convert_creature.md#hit-window-attacks-only)).

## <a id="one-attack-table-per-project"></a>Every race on a rig carries the same equipment flags

**Code:** `tes5_import/actors/creature_races.py` `_rig_equip_flags`, `_equip_slots`, `_race_shape`.

VNAM does two jobs. It says what a race may equip, and it decides which (right hand, left hand) pairs
get an attack list at all ([how the engine builds the table](asset_convert_creature.md#attack-sets-gate-the-stance)).
SkyrimSE 1.6.1170 (0x3e1b20) builds that table once per behavior project and hands it to every later
race on it. Oblivion's rigs are shared by many generated races, each of which used to carry only its
own creatures' bits, so the first race loaded decided for the whole rig. Read from memory on
2026-12-21: no grummite or goblin race had an entry with a shield, no minotaur race one with a mace.
A creature holding such a pair closed in and never swung. Every race on a rig now carries the union.

What a creature may HOLD is then limited by the race's equip slots (QNAM): a race whose creatures
wield nothing lists the right hand alone, plus the left for a caster.

**Loot is not a weapon.** TES3 and TES4 creatures use what they carry only with the CREA flag
Weapon & Shield (ACBS 0x4). Oblivion.esm has 272 creatures carrying a weapon or shield, 5 of them
without it (an ogre boss, a slaughterfish with a shield); Nehrim 141 and 13. Their items open no VNAM
bit, and one that shares a race with real wielders gets a `Bare` variant race without the extra slots.
FO3 and FNV leave the flag clear on nearly every armed creature, so it is not read there.

<a id="pack-animal-arms"></a>**A Fallout creature is armed only on a rig that can hold a weapon.** Fallout has no Weapon &
Shield flag, so every creature was taken for a wielder. A caravan's pack brahmin carries guns and frag mines as goods:
it equipped one, had no clip for it and stood still while it was attacked, instead of fleeing (its Confidence is 0).
The rig decides now: a project with neither `has_gun` nor `has_bow` never wields. Among all rigs of `FalloutNV.esm` and
`Fallout3.esm` whose creatures carry arms, the brahmin is the only one with neither.

<a id="loot-shield"></a>**A loot shield still opens the Shield bit.** Skyrim's actors wear the armor they carry
whatever their race's slots say, so a non-wielder's shield ends up on its arm. Morroblivion's rieklings are all
non-wielders: their races had no shield entry, and the Boarmaster (`0bmRieklingBoarmaster`) stood beside the player
without ever swinging. The bit adds the fists-and-shield entry to the attack table. Carriers without the flag:
2 creatures in Oblivion.esm, 1 in Nehrim, 5 in Morrowind_ob, 1 in Bloodmoon.

## <a id="reach-variant-races"></a>Attack reach is per creature: reach-variant races

**Code:** `tes5_import/actors/creature_races.py` `_build_race_chain`.

Skyrim has unarmed reach only on the RACE (DATA +100, `handReach` at
`TESRace+0x14C` in 1.6.1170), but TES4 authors `RNAM.AttackReach` per CREA. A
generated race is shared by every CREA with the same mesh folder and body set, so
it used to take the founding record's reach and every other creature lost its own.
Now the race keeps the founder's reach (and its FormID), and each other authored
reach among its creatures gets a variant race `TES4<Edid>RaceReach<n>`, identical
but for DATA +100, derived from `('CREA_RACE_REACH', (key, reach))`. Variants share
the skin: the body ARMA lists them as Additional Races (`MODL`, before the `SNDD`
that `patch_creature_footsteps` appends). Nehrim: 75 variants. Its nightmare-troll
race carries 32 from `DaromithTroll02`, while the intro black troll authors 42,
`38Troll` 164, `42Helmut` and `NQ15W02Enemy01` 255. Confirmed in game: the black
troll lands far more of its swings on Celebro.

Both engines measure reach the same way, so the TES4 value copies across
unscaled (disassembly, measured):
- **Skyrim** (`0x851520`, used by the target picker `0x5c0b80`): the gap is the 2D
  center distance minus both actors' radii (`0x8518c0`; radius = bound max.y ×
  scale, `0x694fb0`, cached on the process). It is compared against
  `handReach × ref scale × NPC height` (`0x6749d0` × `0x2e09c0`).
- **Oblivion** (`0x625220`, Creature vtable slot `0x26c`): the raw RNAM byte, ×
  `fCombatGiantCreatureReachMult` (2.2) for creature type 5 only. NPCs use
  `fHandReachMult × fCombatDistance` = 0.6 × 128 = 76.8. The caller (`0x699500`)
  multiplies by the actor's scale and compares against `0x612f50`: center distance
  minus both bound half-extents × scale.

Bethesda's own values differ between the games with no fixed ratio (Oblivion →
Skyrim race: troll 100→128, skeleton 36→96, mudcrab 32→120, deer 32→96, rat
96→64, NPC 76.8→96), so no rescale is applied. Not yet traced: whether
`0x5c0b80` is the HitFrame hit test itself or the combat AI's approach check.

## <a id="small-creature-reach"></a>A small creature stops outside its own reach

**Code:** `tes5_import/actors/creature_races.py` `_attack_reach`; `bite_travel` in `asset_convert/havok/behavior_clips.py`.

Nehrim's giant bats, small imps, small spiders and a small boar came up to the player and never attacked. Three engine
constants do not scale with the creature (1.6.1170, read in the running game):

- an attacker takes a slot between 0.67 (`fCombatTargetLocationMinDistanceMult`, `0x844784`) and 1.0 of its reach, and has
  arrived within 10 units of it (`fCombatTargetLocationPathingRadius`, `0x847e43`);
- the swing test (`0x8a2ee0`) wants the gap within reach Ã— scale;
- it adds the attack's own travel, but only past 5 units (`fCombatAttackStationaryAttackDistance`).

So a short scaled reach leaves the creature standing just outside it. Measured, 4 fights each (reach Ã— scale, fights with an attack):

| creature | scale | reach Ã— scale | longest standing travel Ã— scale | fights |
|---|---|---|---|---|
| bat, imp rig | 0.6 | 12 / 36 / 48 | 0 | 0 / 1 / 4 |
| small imp | 0.5 | 32 | 0 | 1 |
| spider | 0.25 | 16 / 40 / 48 | 0 | 0 / 3 / 4 |
| spider | 0.3, 0.4, 0.5 | 19, 26, 32 | 0 | 0, 1, 2 |
| boar | 0.65 | 21 | 4.7 | 0 |
| boar | 0.8 | 26 | 5.8 | 4 |
| mudcrab | 0.5 | 16 | 8.4 | 4 |

The boar pair is the 5-unit rule itself. So a creature under scale 1 that carries no blade, axe, mace or bow (a staff has no reach of its own), whose longest attack made
standing (a forward power attack is made from a run; it counts for a donkey, which has nothing else) stays within 5 scaled units, and whose scaled reach is under 36, gets
the reach that scales to 48. Every other creature keeps its authored value: full-size ones with reach 32 attack normally, and so do Fallout's
small ones (New Vegas's geckos at 20 and 28 scaled units: 4 of 4 fights with the authored reach and with a raised one).

## <a id="creature-bounds"></a>A creature writes no bounds of its own

**Code:** `tes5_import/record_types/creature.py` `convert_CREA` (`pack_obnd()`).

An actor's body radius is its bounds' y times its scale (1.6.1170, `0x694fb0`). The bounds are the skeleton's `BBX` once
the model is loaded, and the base record's OBND before that (`0x65f010`, `0x2e8a30`). The first nonzero answer is kept for as long
as the actor stays in high process, so a made-up OBND that is asked for too early becomes the creature's body for the whole fight.

We used to write `-12,-12,0,12,12,60` on every creature. Nehrim's black troll (MQ00, the one that kills Celebro) then had radius 41.33
in most fights and 13.78 in the others, as chance had it. Combat adds the two radii and the attacker's reach and compares that with the
distance it can close to: 84.4 against 78.1 with the right radius, 56.8 with the wrong one. An attacker that cannot reach and has
been hurt within the last second goes to hide (`0x841ef0`), so the troll ran to a dead end of the mine and took the beating there.

Vanilla writes the skeleton's box, or all zeros (its own TrollRace, 8 wolves, 18 horses, 3,030 NPC_ in all). A zero box is never kept:
the engine uses a default until the model is loaded. TES4 authors no bounds, so ours are zeros.

## <a id="own-race-chain"></a>A plugin whose creatures need more than the master's race builds its own chain

**Code:** `tes5_import/actors/creature_races.py` `_chain_name`.

A dependent's creature with a master's rig and parts reuses the master's generated race and skin, whose records are
not written again ([generated records](tes5_import_override.md#generated-records-reuse-the-masters)). Two things
the dependent needs could then be missing, and both broke silently:

- **A new variant race.** The skin's ARMA lists the races it fits. A reach the master never used made a variant race
  the master's ARMA does not name, so the creature was invisible: 8 creatures of Morrowind_ob.esm (its Hungers, reach
  64, and small rats, reach 96) and 2 of Knights.esp.
- **An equip slot.** Morroblivion's apprentice scamp shares the body set of Oblivion's Staff Scamp, whose own
  creatures know no spells, so that race has no left hand. The scamp charged its fireball in the right hand, over and
  over, and never threw it.

When the master's chain lacks either, the plugin now builds race, variants and skin itself, under the master's name
plus `Own`. A plugin on top of that one adopts the `Own` chain, or adds another `Own` if that does not serve either.

## <a id="creature-talk-prompt"></a>A creature race allows PC dialogue only when a creature on it talks

**Code:** `tes5_import/actors/creature_speakers.py` `talking_creatures`,
`creature_races.py` `_race_data`.

Skyrim shows the "Talk" prompt from RACE DATA flag `0x00200000` Allow PC
Dialogue (xEdit `wbRACE_DATAFlags01`), not from whether the actor has any lines.
The creature race template is vanilla `DogRace` (`0x00308948`), so every
converted creature showed "Talk" and opened an empty menu. Vanilla sets the bit
only where an animal talks: `WolfRace` is `0x00108948`, and of 89 non-playable
races the only animals with it are the talking dog races and `WerewolfBeastRace`.

The bit is now cleared unless a CREA sharing the race is the named speaker of a
line the player can reach. A single talking creature turns it on for its whole
shared race; there are no talking-only race variants.
- **TES4 INFO** (plugin and masters): a positive `GetIsID(creature)` under
  `GREETING` or a topic that is neither a bark (`classify_topic`) nor a
  Conversation (type 1, NPC-to-NPC and Say).
- **TES3 MWIN** (the plugin's own): `Actor=<creature id>` on a Topic, Greeting
  or Persuasion line. OpenMW's `Filter::testActor` gives a creature only lines
  that name its own id, so this is complete.

Measured: Oblivion.esm 0 of 914 CREA, Nehrim.esm 0 of 734, Morrowind.esm 33 of
260 (Yagrum Bagarn, `vivec_god`, the Dagoth brothers, `scamp_creeper`,
`mudcrab_unique`), TR_Mainland 139 of 721. No TR talk line names a Tamriel_Data
creature, so reading only the plugin's own MWIN loses nothing. The Morroblivion
compat patch's Yagrum has only barks in our build and loses "Talk". Confirmed
in game.

## <a id="creature-class-and-package"></a>A creature needs a CLASS and a PACKAGE

**CNAM.** 5,118 of 5,118 vanilla NPC_ carry a class; a converted creature never
did. Under ACBS AutoCalc the engine derives skills and attribute growth from
the CLASS weights, so a classless actor is a skill-less one — and the class is
where a vanilla caster's magic profile lives: `EncAtronachFlame` uses
`EncClassBanditWizard` (Magicka weight 3, Destruction 3), `EncHagraven` its own
mage class, while wolf/sabrecat/skeever/spriggan/wisp share
`EncClassAnimalPredator` (Magicka weight 0). A creature that knows an offensive
spell gets the atronach's class; everything else the predators'.

**PKID.** TES4 PACK records are skipped (`SKIP_TYPES`), so a raw pass-through
gave creatures NO working packages — the AI layer made no decisions and the
engine never sent the graph movement/attack events. That was the stuck-in-idle
root cause. Every vanilla creature carries exactly ONE package,
`DefaultMasterPackageCreature`, so converted creatures get the same hookup.

Once PACK records were converted, that single package became the bug: it threw
away the creature's authored AIPackage list. Nehrim's black troll
(`SchattenrufAlptraumTroll01`) is walked across a rope by its own Travel
packages, and its script advances a state per marker it reaches. With only the
default package, the troll stood at the rope's start forever (save: script
`myState = 5`, position = marker 03), so MQ00 never got it into its cave. So
`PKID` is now the creature's own packages in TES4 order, through the same
`npc_packages` filter NPCs use (quest packages stay on the QUST alias),
followed by `DefaultMasterPackageCreature` as the fallback. Confirmed in game
2026-09-26.

**ZNAM.** CSTY is skipped, so the vanilla styles stand in, chosen off TES4
`DATA.Type` (0 Creature, 1 Daedra, 2 Undead, 3 Humanoid, 4 Horse).

**NAM8** matters here specifically: every vanilla actor carrying a CSDT sound
array (31 of 31) also carries NAM8, so a creature without it has sound
descriptors the engine never voices.

## <a id="ghost-dissolve"></a>TES4_GhostDissolve: death animations that hide the body

**Code:** `tes5_import/actors/creature_dissolve.py`, `script_convert/static_scripts/TES4_GhostDissolve.psc`

A creature whose AUTHORED death animation dissolves it — ghosts, wraiths, whose
`death.kf` hides `SkinAttachment` via NiVisController rather than dropping the
body — gets `TES4_GhostDissolve` through its generated RACE: per mesh folder,
the pile ACTI, a hidden constant Script MGEF carrying the script (`AshPile`,
`DeathAnimSeconds`) and an ability SPEL the race lists in SPLO. The script
(an ActiveMagicEffect) reproduces the effect with Skyrim's native ash pile.
Without it the corpse stands upright in mid-air forever, because those
visibility channels cannot survive into a Havok clip.

**Why a race ability, not a script on the CREA's NPC_ (the first version).**
Nearly every Oblivion ghost spawns from a leveled list: the placed ref's base
is a `<LVLC>_Lvl` shell whose TPLT names the LVLN. A leveled actor never gets
the VMAD of the NPC its list picks, even with Use Script set: the Rielle ghost
`050A0B79` (shell `LL1UndeadEtherealLvl100_Lvl`) died with `sv` reporting "No
papyrus scripts attached" and stood upright (Discord report, 2026-12-13), while
a directly placed `CreatureGhost` dissolved. Skyrim.esm agrees: none of its 508
leveled shells relies on a scripted list entry. The race does flow through the
template (Use Traits), and vanilla uses exactly this for creatures that leave
an ash pile: IceWraithRace `AbIceWraithFX`, WispRace `AbWisp`, DragonPriestRace
`AbDragonPriest`.

## <a id="voice-resolution"></a>Voice type resolution

`_npc_voice_map` maps a (remapped) NPC/CREA FormID to a VTYP FormID, built by
`build_npc_to_vtyp_map` from the VNAM-resolved voice the actor actually used in
Oblivion. `import_main` sets it in Phase 0 so VTCK matches the
`GetIsVoiceType` gates and audio folders the dialogue pass emits.

The (race, gender) computation is only the fallback for actors the map has no
entry for.

## <a id="morrowind-vampirism"></a>Morrowind vampirism is Skyrim's vampirism

**Code:** `tes5_import/actors/vampirism_morrowind.py`, `record_types/equipment.py`, `record_types/npc.py`;
runtime `tes_runtime/legacy/game_calls_spell.cpp` (`LeftToSkyrim`, `CuredBySkyrim`, `PlayerIsVampire`)

Confirmed in game 2026-11-12 (all three clan lines, two full runs each; the cure three times).

- **Catching it.** The import finds the clan bloods from the scripts: a disease the turn script tests
  for and answers with an AddSpell of a spell carrying the Vampirism effect (Morrowind.esm: 3). Each
  blood carries Skyrim.esm `DisDamageHealthVampire` (Sanguinare Vampiris: 10% a hit, three days, then
  `PlayerVampireQuest.VampireChange`). Its carriers -- NPCs whose own script AddSpells a blood on
  themselves (Morrowind.esm 64, Tribunal 1) -- get per-NPC ATKD attack spells (27 humanoid events,
  flag 0x80000000, ATKR = the NPC's race): disassembly shows attack spells apply on every melee hit,
  weapons included, and a Disease rolls against 100 - DiseaseResist.
- **Turning.** A turn script's gifts that no script tests (`GetSpell`) are stand-ins Skyrim's change
  already grants (Morrowind.esm: attributes, immunities, skills, sun damage, touch); the runtime skips
  them, and the one carrying Vampirism casts `TES3VampireChange` (Skyrim's `VampireChangeEffect`)
  unless Skyrim has turned the player already. The clan Specials still come from the scripts.
- **Never twice.** Skyrim's vampire races carry `AbResistDisease` 100, so a vampire cannot catch it
  again; `PcVampire` reads the player's race against the import's `vampire_race:` rows.
- **The cure.** Morrowind's `Vampire_Cure_PC` (Molag Bal's shrine, `MS_VampireCure`) RemoveSpells the
  stand-ins; removing the Vampirism one from a Skyrim vampire sets Skyrim.esm `PlayerVampireQuest`
  stage 10, whose fragment runs `VampireCure` -- the function every vanilla cure calls (Falion's
  `QF_VC01`, `C03RampageQuest`). The script still sets `PCVampire` -1, so the player cannot turn again.
  Checked through dialogue: the Mages Guild greets a vampire "Your kind is not welcome here, vampire".
- **No Morrowind notices.** No "You have contracted" message: Skyrim's own disease and change UI
  presents it.

## <a id="disease-contact"></a>Diseases pass on through Skyrim's creature-disease mechanism

**Code:** `tes5_import/actors/disease_contact.py`, `record_types/equipment.py` (`_pack_effects`),
`record_types/creature.py` (`_crea_spell_subs`), `record_types/npc.py` (`_identity_subs`)

Confirmed in game 2026-11-12 (Morrowind `rat_diseased` Witbane and `alit_blighted` Black-Heart Blight,
3/3 each; case `quests/morrowind_disease`).

- **Vanilla's mechanism.** A Skyrim race names its disease as the ATKD Attack Spell (BearBrownRace on 7
  attacks, WolfRace Rockjoint on power and lunge attacks, ChaurusRace Rattles on claws and a poison on
  bites). The chance sits on each disease effect as `GetRandomPercent <= 2.0` (16 vanilla MGEFs); the
  game checks an MGEF's conditions once, when the effect is added (1.6.1170 0x5c30c0, per effect), so a
  failed roll drops only that effect. Disease Resist rolls on top, as in both source games.
- **Carriers.** Any CREA or NPC_ whose spell list holds a Disease (SPIT.Type 1) gets per-actor ATKD
  overrides (flag 0x80000000, ATKR = its race; NPCs on the 27 NordRace humanoid events) that cast its
  diseases in turn, plus the attack's own spell where the race has one. Morrowind.esm: 85 carriers
  (76 creatures, 9 NPCs). Oblivion.esm: 132 (5 creatures, 127 NPCs, mostly Ataxia beggars and
  prisoners) -- Oblivion passes an attacker's diseases on melee hits too.
- **The chance.** TES3: `fDiseaseXferChance` (2.5, OpenMW `diseaseContact`). TES4: `fMagicDiseaseTransferMult`
  x 100 + `fMagicDiseaseTransferBase` (Oblivion.exe 0x5490c0; Oblivion.esm sets Mult 0.15). Fallout: none.
  Each disease spell's effects are clones (`TES4Disease<Name><n>`): the first rolls the chance, each
  later one requires `HasMagicEffect` of the first, so a disease lands whole.
- **The clone's DATA must be vanilla's.** With the source effect's DATA (flags 0x00200007, skill
  Destruction) the disease never landed, even at a forced 100% chance (293 hits). Every vanilla disease
  effect that rolls a chance writes flags 0x00400A06 (No Duration, No Area, Recover, Detrimental, Power
  Affects Duration) and skill Restoration; with those the player catches it.
- **Not ported:** Morrowind's disease from looting a carrier's corpse. Oblivion is not yet reimported
  with this change.

## <a id="outfit-split"></a>Outfits: one inventory split into worn and carried

**Code:** `tes5_import/actors/outfits.py`

A TES4 actor has one CNTO inventory holding everything (armor, clothing, weapons, keys, potions, loot
lists), and the engine picks what to wear from it at runtime, best item per slot. A TES5 actor wears
exactly what its DOFT outfit lists, equips every item of it with no scoring, and adds the outfit ON TOP
of CNTO at load. Feeding the raw inventory into both broke three ways:

1. **CK errors.** Loot lists, keys, potions and gold in an OTFT ("LeveledItem ... contains non-armor
   objects", "Unable to find valid outfit form"), thousands of lines.
2. **Duplicates.** Every wearable in CNTO and the outfit gave two of each on the corpse.
3. **Random equipping.** 205 Oblivion NPCs carry armor AND clothes for the same slot
   (SE32TestJoelGhost: an iron set and shirt/pants/shoes); Skyrim equips all and an arbitrary one wins.

So every entry is classified once: wearables go to the outfit after per-slot conflict resolution, the
rest stays in CNTO, and the two are disjoint. Nothing is dropped: an outranked wearable stays carried.

- <a id="outfit-no-weapons"></a>**Only ARMO/CLOT (and all-wearable LVLI) enter an outfit.** All 481
  vanilla OTFTs in Skyrim.esm list only ARMO or all-armor LVLI, never WEAP/AMMO/LIGH; Skyrim's combat AI
  equips the best weapon from CNTO. Putting weapons in the outfit broke NPC combat equipping entirely.
- <a id="outfit-index"></a>**The item index holds only carryable types**, masters' included. Indexing
  all of `by_type` took the plugin's ~1M REFRs too: hundreds of MB in the parent, then 31 navmesh workers
  forked from it sent the machine to swap ("Generating 8228 navmeshes" looked hung). A dependent plugin
  dresses its actors from its master's wardrobe: DLCBattlehornCastle draws 155 of 165 NPC inventory
  entries from Oblivion.esm, and indexing only its own 45 records left all 22 NPCs undressed. Keys are
  the low 24 bits, the plugin's own records loaded last (an override wins); lookups mask the load-order
  byte, or every item reads as non-wearable.
- <a id="outfit-lvli-repeats"></a>**A repeated sublist is a weight, not a cycle.** Oblivion weights an
  entry by listing it twice (LL2NPCStaff25 names LL1NPCStaff1Normal100 twice); a visited set shared
  across siblings marked the staff list non-wearable and disarmed every leveled-weapon actor
  (TESTVampireMage). Cycle detection tracks ancestors only.
- <a id="outfit-lvli-slots"></a>**A leveled list claims the union of its leaves' slots.** Treating
  lists as slotless put Azzan in LL0NPCClothingShirt/Pants/ShoesMiddle over his steel set.
- <a id="outfit-use-all"></a>**A sure Use All list is a bundle, unpacked before the split.** FO3/FNV
  LVLF bit 0x04 (xEdit `wbDefinitionsFO3.pas` "Use All"; Oblivion has it only on LVSP) makes the
  engine roll ChanceNone once and then give EVERY entry, level ignored, each count scaled by the list's
  own (FNV decomp `tesleveledlist.cpp`, `PopulateContainerWithLeveledItems`). Fallout 3's Escape!
  guards carry only `CG04SecurityInventoryWithHelmet` → `CG04SecurityInventoryNoHelmet` (baton,
  security armor, both Pip-Boy pieces): the baton made the list non-wearable, so all of it was carried
  and every CG04 guard stood in underwear with the armor in his pockets. With ChanceNone 0 the entries
  are split one by one (weapon carried, armor worn); a list with any ChanceNone stays one entry, since
  its contents may not arrive.
- <a id="outfit-guaranteed"></a>**Only a guaranteed winner closes a slot.** A plain ARMO/CLOT, or an
  LVLI with ChanceNone 0 down to every slot-filling leaf. Bandits carry chance armor
  (LL0NPCArmorLightGreaves25, ChanceNone 75; the `NN` in the name is the equip odds) over a guaranteed
  base (LL0NPCClothingPantsLower); letting the greaves evict the pants left ~75% of bandits bare-legged.
  Both are kept, as vanilla bandit outfits are authored. A guaranteed item is kept only if EVERY slot it
  could need is still free: LL0VampireShirt spans body and legs, lost body to a cuirass, and would have
  been equipped anyway for the legs, re-covering the chest. But a winner CLOSES only the slots it fills
  whatever it rolls (the slots all its leaves share): one long shirt among LL0NPCClothingShirtLower's 15
  leaves (LowerShirt09, body + legs) made the whole list close the legs, and 31 Oblivion NPCs carrying
  such a shirt list beside LL0NPCClothingPantsLower / PantsMiddle or LL0VampirePants100 stood
  bare-legged.
- **Ranking:** armor beats clothing (any ARMO leaf makes a list armor), then the higher gold value, then
  FormID for reproducible output. Trace an actor with
  `python -m tools.audit.trace_outfit export/Oblivion.esm <EditorID>`.

### <a id="upper-body-first"></a>The upper-body piece is chosen first

The engine does not rank all wearables against each other. Its default-equipment pass (FNV decomp,
`references/fnv_decomp/src/fallout_shared/tesnpc.cpp` lines 965-988, Oblivion's lineage) walks the
biped slots in order; the upper-body winner is remembered, and a later slot's item is skipped when the
upper-body item already covers that slot or when the item itself covers the upper body. So a garment
that covers the upper body keeps every slot it spans, whatever it is worth.

Ranked by value alone, Oblivion's Mythic Dawn Robe (upper body, lower body, hands, feet; value 0) lost
the feet to any pair of shoes (value 1+) and with it its place in the outfit: Ruma Camoran, Eldamil,
Raven Camoran and every Mythic Dawn guard stood in hood and shoes (2026-11-17 recording, 7:08 and
21:01). A census found 35 Oblivion NPCs whose only upper-body garment was dropped this way, including
the four Black Hand speakers (DBBlackHandRobe) and five shirts (Wumeek, Edgar Vautrine, Severius Atius,
Erissare Arenim, MS13FallenKnightF). Items covering the upper body are now resolved before the rest.

## <a id="a-script-spawned-leveled-list"></a>A leveled list a script spawns gets the same shell as a placed one

**Code:** `actors/leveled_actors.py` (`plan_spawned_shells`, `spawned_shell`, `_add_shell`),
`base/object_scripts._bound_formid`, `script_convert/constants.py` (`LVLC` -> `ActorBase`).

A placed leveled creature already spawns through a shell NPC_ whose TPLT is the LVLN and which carries the
scripts of the list and of its TNAM template (the template's script is where Oblivion keeps the gameplay:
death counters, stage gates). A script that SPAWNS a list (`Marker.PlaceAtMe SomeList`) skipped all of
that: its property was typed `LeveledActor` and bound to the bare LVLN. Run si_15d (SE08, Passwall): the
battle script placed nine knights from `SE08LL1KnightOfOrderBattle`, whose template
`SE08KnightOfOrderPasswallBattleTEMPLATE` carries `SE08KnightOfOrderSCRIPT` (it counts the deaths that
bring the next wave and stage 30); no knight ever fought or died near the markers, and SE08 stood at 26.

Now every LVLC a compiled script names (its SCRO list) gets the shell before the script plans bind
properties (`plan_spawned_shells`: a list that is also placed keeps its `derive_formid('LVLN_SHELL', list)`
shell; a list only a script spawns derives under its own site `LVLN_SPAWN_SHELL`, because the first build
under `LVLN_SHELL` hashed 2 of 27 new shells onto existing ids -- SNDR TES4_NPCSkeletalHoundIdle_SNDR and a
REFR -- and moved them),
the property is typed `ActorBase` and binds to that shell, and the shell builder writes it even when no
REFR places the list. Census (Oblivion.esm): 82 PlaceAtMe calls on 41 lists, 33 of them with a template;
no other script use of an LVLC; Nehrim none. Not carried yet: the template's AI packages, factions and
AI data (a placed shell does not carry them either).
