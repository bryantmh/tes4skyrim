# Crippled limbs

**Code:** `tes_runtime/legacy/limbs.cpp`, `tes_runtime/legacy/sever.cpp` (which part a hit strikes),
`tes_runtime/legacy/gun_spread.cpp`, `tools/release/limb_records.py`, `tes5_import/record_types/magic_falloutnv.py`,
`script_convert/static_scripts/TES4_LimbEffect.psc`

Every actor whose body has a Fallout part list (the people of every game, and the converted creatures) has limbs that
wear down with hits. At 0 a limb is crippled until something heals it. The setting is `[Limbs] Enabled`
([settings](tes_runtime_settings.md)); with no value in the ini it is on when a converted Fallout game is installed.

## <a id="store"></a>The store is the engine's own

Skyrim still registers Fallout's seven limb conditions: actor values 46 to 52, in Fallout's order (25 to 31).

| Fallout | Skyrim | Name in scripts and the console | Limb |
|---|---|---|---|
| 25 | 46 | PerceptionCondition | head |
| 26 | 47 | EnduranceCondition | torso |
| 27 | 48 | LeftAttackCondition | left arm |
| 28 | 49 | RightAttackCondition | right arm |
| 29 | 50 | LeftMobilityCondition | left leg |
| 30 | 51 | RightMobilityCondition | right leg |
| 31 | 52 | BrainCondition | a robot's combat inhibitor |

Measured on 1.6.1170: each starts at 100, `damageav` and `restoreav` move it, it does not heal by itself, and it is in
the save. The engine never damages one itself: 8 gun hits left all seven at 100. So hits, falls, spells, scripts and
conditions share one number, and the co-save holds nothing. A save from an older build still has the runtime's own
table (`SEVL`); it is read once, moved to the values, and logged `DEPRECATED`.

A limb stops at 0. A script or a spell can take the value below (the dart gun's 1000), so the tick brings it back to
0; otherwise no medicine would ever cure it.

## <a id="numbers"></a>Fallout's numbers

Read from New Vegas (the decomp for the rules, the running game's settings for the values).

| Rule | Value |
|---|---|
| Limb damage: damage / (part's health % x base health) x 100 x the weapon's limb multiplier | |
| The player's limbs take less (`fCombatPlayerLimbDamageMult`) | x 0.5 |
| Melee and bare hands: base + mult x arm condition; both arms' mean for fists and two hands, the right arm alone for one hand (`fDamageArmConditionBase`, `Mult`) | 0.2, 0.8 |
| Spread a crippled arm adds: one-handed gun, right arm / both | 0.2 / 0.4 |
| Two-handed gun, one arm / both | 0.4 / 0.6 |
| That spread shrinks with the skill (`fWobbleToSkillConversion`) | x (1 - skill x 0.005) |
| Speed with one leg crippled / both; both also prevent running | x 0.85 / x 0.75 |
| A later hit on a crippled torso staggers (`iCombatCrippledTorsoHitStaggerChance`) | 50% |
| A concussion while the head is crippled (`fConcussionTimer`) | every 40 s |
| A fall hurts each of the player's legs (`iFallLegDamageChance`, `fFallLegDamageMult`) | 50%, half the damage |
| Limb medicine with no limb chosen (`fMagicVACNoPartTargetedMult`) | x 0.1 on every limb |

A hit that cripples staggers. An NPC, unless essential, drops its weapon when its right arm goes, or its left arm with
a two-handed weapon. A robot whose combat inhibitor goes attacks everyone.

The Perception a crippled head costs the player is in the converted `PlayerConcussed` ability, whose condition reads
value 46.

### <a id="notices"></a>The notices

`[Limbs] Notices` (on by default, "Crippled Limb Messages" on the MCM page) shows "Pirate: Left leg crippled" when the player
cripples someone's limb and "Left leg crippled" for the player's. New Vegas has the first as text, with a happy Vault Boy
(`Actor::ConditionModifiedCallback`, 0x008b9240). For the player's limb it shows no text but the Vault Boy on the HUD
(`HUDMainMenu::ShowCrippledGuy`, 0x0077eaf0), which is not built yet: our text stands in for it.

## <a id="engine"></a>In the engine

- **Speed** is an ability the player can see among their active effects (below). The runtime gives it when a leg is
  crippled and takes it away when none is. The engine keeps an actor's speeds until something tells it of a change,
  and an ability whose conditions flip does not, so the tick has them worked out again (37592, 37941) when the value
  moves. Without that the value read 75% while the player ran as fast as before.
- **No running** answers "no" to the engine's own "can this actor run" (id 37235), for the player and NPCs alike. The
  engine then gives the actor its walking speeds for its running ones (0x69b860), as it does an overloaded player. The
  sprint check (39002) asks `Actor::IsOverEncumbered` instead and is answered there. The other callers of that one (fast
  travel, the "carrying too much" messages) are left alone.
- **Falls** wrap the engine's fall damage function (38273).
- **Blows and staggers** change the hit before it lands: its damage (`HitData` +0x50) and its stagger (+0x68).

## <a id="records"></a>The records

`LegacyRuntime.esp` holds the ability `LegacyRuntime_CrippledLeg` (two effects with opposite conditions: one leg, 15%;
both, 25%) and the spell `LegacyRuntime_Concussion` (the effect's name for 11 seconds, and Skyrim's smallest stagger).
The sound is Fallout's `FXCrippleHead`, which the import names in the body part sidecar.

### <a id="concussion"></a>What a concussion shows

Both Fallouts trigger the image space modifier 0x164 `ImageSpaceConcussion` (`ConcussionEffect::CheckApplyConcussion`):
11 seconds of faint double vision and blur, an orange tint, half the contrast and less brightness. Skyrim's IMAD has the
same subrecords, so `LegacyRuntime_ConcussedScreen` (0xC05) carries the original's keys. Contrast and brightness go to
Skyrim's slots for them (0x13, 0x52); Fallout's emissive multiplier, bright scale and bright clamp have no counterpart in
Skyrim's HDR and stay neutral. The runtime shows it with `ImageSpaceModifier.Apply`, as a magic effect's own screen
modifier did not appear when the runtime cast the spell (the picture stayed sharp for 8 s after the cast).

## <a id="panel"></a>The Vault Boy

The character sheet's Limbs page is Fallout's own ([tes_runtime_side_panel.md](tes_runtime_side_panel.md#limbs)):
`tes_runtime/legacy/limb_page.cpp`. A click on a limb uses the chosen Stimpak on it: the whole magnitude to the
limb, a tenth to Health, as on the Pip-Boy (`ValueAndConditionsEffect`). The items come from the import's rows
`heal.medicine` and `limb.medicine`.

## <a id="medicine"></a>Healing

- **Sleep** heals every limb of the player and of anyone following them.
- **A Doctor's Bag** heals every limb whole, by its own script (`RestoreAllBodyPartsSCRIPT`): what it does outside
  hardcore mode.
- **Stimpaks and Hydra** carry `TES4_LimbEffect`, which heals every limb by a tenth of the magnitude, as Fallout does
  when no limb is chosen. A Stimpak used on a limb in the panel gives it the whole magnitude.
- **Every other healing item or spell of the player's** heals as a Stimpak does: a tenth of what it restores to every
  limb. What it heals past full health is shared among the hurt limbs, so a Healing spell held on mends them all. It
  wraps `Actor::RestoreActorValue` (38468), which every heal goes through, and asks that the player used an item or was
  casting in the last 2 seconds. Without that, New Vegas's Vault 13 canteen, which sips by itself, uncrippled a leg
  every few minutes. A Stimpak brings its own tenth and is not counted twice.
- The 12 plain effects (`DamageLeftLeg`, `RestoreLimbHead`...) are ordinary value effects on 46 to 51, and scripts use
  the values by name.
- `IgnoreCrippledLimbs` (Fallout's value 72, Med-X in the medical suit) has no Skyrim value. Its effects are listed for the
  runtime under index 1002, and cancel the penalties, not the damage.
