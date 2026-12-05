# Radiation (Fallout 3, New Vegas)

**Code:** `tes4_export/record_types/radiation_falloutnv.py` (RADS, MGEF archetype and actor value, XRAD);
`tes5_import/actors/radiation_falloutnv.py` (globals, stage abilities, effect VMAD, sidecar),
`base/conditions_falloutnv.fallout_global`, `script_convert/stat_access.radiation_call`,
`script_convert/static_scripts/TES4_RadiationEffect.psc`; `tes_runtime/legacy/radiation.cpp`,
`radiation_math.cpp`, `radiation_meter.cpp`; `tools/generators/gen_fallout_rads_swf.py`.
Built 2026-12-04; unconfirmed in game.

**Goal.** Rads are a real stat of a converted Fallout game: food, water, chems and attacks add or remove them,
placed radiation irradiates the player, each sickness stage takes its toll with Fallout's notices, the HUD shows a
rad meter, and the stage's max-health cut shows on the health bar beside Survival Mode's cold penalty.

## <a id="authored-data"></a>Authored data (FalloutNV.esm)

| Data | Count | Where it goes |
|---|---|---|
| RADS (threshold, stage SPEL) | 5: 200, 400, 600, 800, 1000 | one ability per stage |
| MGEF Value Modifier on AV 54 Rad Level / AV 20 Rad Resistance | 11 | Script effect `TES4_RadiationEffect` |
| REFR `XRAD` (rads/s at centre) + `XRDS` (radius) | 119, all `RadiationMarker` | the sidecar's `markers` |
| EXPL radiation block (level, dissipation, radius) | 24 | **not ported** (below) |
| WATR actor effect (its AV-54 magnitude) with `fSwim/WadeRadiationDamageMult` | 78 waters | **not ported** (below) |

Before this, the MGEF export carried no archetype or actor value (TES4's layout stops at byte 64), RADS was an
unknown type, and XRAD was not read, so every rad effect was an inert Value Modifier on no actor value.

## <a id="design"></a>Design

- **The player's rads and rad resistance** are the float globals `TES4Rads` and `TES4RadResist` (each Fallout
  plugin its own, adopted from a master that has them). A global, not an actor value: no state on vanilla AVs.
  Only the player's are tracked: New Vegas applies stages to the player alone.
- **A stage** is an ability `TES4RadStage<RADS EditorID>`, named after the stage's spell (FULL, e.g. "Minor Rad
  Poison."). Its effects: a Recover+Detrimental Value Modifier on Health (max health down) of the stage spell's
  Endurance loss × `fAVDHealthEnduranceMult` (FNV 20: Minor -1 END = -20, Advanced -40, Critical/Deadly -60), and a
  Detrimental Value Modifier on Health for its Health damage (Fatal: 10000, death). The spell's other effects
  (Agility, Strength, Regen) stay on the converted source spell, which nothing gives the player.
- **LegacyRuntime gives the stage**, as `OnActorValueStageChange` (FNV 0x008c5350) does: the stage is the last
  whose threshold the rads reach (`GetStageForLevel`, 0x00592220); on a change the old ability goes, the new one
  comes, and two notices show: `sRadiationIncrease`/`sRadiationDecrease`, then `sRadiationSick` + the stage name or
  `sRadiationNotSick`. Skyrim's text notice; New Vegas's Vault Boy icons are not drawn. The new ability goes on
  one tick (250 ms) after the old one comes off: `RemoveSpell` ends its effect on a later frame while `AddSpell`
  applies at once, so doing both together briefly held both cuts. Going from stage 1 to 2 at 52 of 60 health,
  that took max health to 0 and current health to -7.6, which killed the player even in god mode. The applied
  stage is kept apart from the announced one (`applied` beside `stage`), so the notices still read as one change.
- **The value** lives in the dialogue state (co-saved, load-safe) as karma's does: each tick the runtime adopts what
  scripts changed on any game's global, adds placed radiation, holds it at 0 or more, and writes it back to all.

## <a id="settings"></a>Settings

Defaults are Fallout3.exe's own (its static `Setting` objects: `{vtable, value, name}`, the value before the name);
FalloutNV.exe is not available, and FalloutNV.esm overrides what it changes:

| Setting | Fallout3.exe | FalloutNV.esm | Use |
|---|---|---|---|
| `fRadiationAccumulationRate` | 0.01 | 1.0 | rads/s per unit of exposure |
| `fRadiationDecayRate` | 1.0 | 0.01 | taken off per second while exposed |
| `fAVDHealthEnduranceMult` | 5.0 | 20.0 | health per Endurance point |
| `fPlayerMaxResistance` | 85 | — | resistance cap |
| `sRadiationIncrease` .. `sRadiationNotSick`, `sHUDRads` | exe text | — | notices, meter label |

The decomp's `originalRuntimeFloatSetting1045/1046` and `g_011d1314` are `fRadiationReevaluationRate`,
`fRadiationAccumulationRate` and `fRadiationDecayRate`: their name strings sit 28, 28 and 20 bytes apart, the
padded lengths of those three names, in FO3's table order.

## <a id="effects"></a>Effects

A FO3/FNV MGEF with archetype 0 on AV 54 or 20 becomes archetype Script carrying `TES4_RadiationEffect`
(`magic.mgef_parts`). Detrimental on Rad Level adds rads (Damage Rads, food, water), not detrimental removes them
(RadAway); on Rad Resistance the sign flips (Rad-X raises, Damage/Reduce lower). Recover gives the change back when
the effect ends; a non-Recover effect with a duration applies every second (the engine's `SetRadsSec(magnitude)`,
FNV 0x0082c000). An effect whose ResistValue is 20 is scaled by `1 - resist/100`.

## <a id="scripts-and-conditions"></a>Scripts and conditions

- `GetAV RadiationRads` / `RadResist` on the player (or with no reference) reads the global; `RestoreAV` takes rads
  away, `DamageAV`/`ModAV` add, `SetAV`/`ForceAV` set; another actor's stays inert. FNV: 9 sites (CGTutorial's
  200-rad check, Doc Mitchell's and the DLC cures).
- A condition `GetActorValue` 54 or 20 is `GetGlobalValue` of the global whoever the subject is (FNV: 6, the
  MS03PerkMutation limb-healing perk at 400 rads). `GetRadiationLevel` (exposure, 2 on ghouls) is not ported.

## <a id="sidecar"></a>The runtime sidecar

`<plugin>.radiation.json`: `rads`, `resist`, `accumulation`, `decay`, `max_resist`, `texts`, `stages`
(threshold, name, health, spell), `markers` (ref, level, radius), `geiger` (the SNDR of `UIPipBoyRadiationTestLP`).

## Placed radiation

Every 250 ms in gameplay, `MemoryLevelManager::ResetActorReferences` (FNV 0x009777a0): each loaded marker gives
`level × clamp((radius - distance) / radius)` (`ScaleByInverseRatio`), the strongest counts, times the resistance
multiplier; `HighProcess::UpdateReferenceTime` (0x00903620) then adds `exposure × accumulation - |decay|` per second,
nothing while unexposed. The Geiger loop plays while exposed (`UpdateRadiationHUD`, 0x007738c0).

## <a id="meter"></a>The meter and the health bar

- **Meter**: `Interface/fallout_rads.swf`, an overlay menu (no pause, no input) in the top right corner, built from
  the game's own HUD art. Fallout 3 and New Vegas author the same `RadiationMeter` in `menus/main/hud_main_menu.xml`
  and ship the same two textures, so either install supplies it: the bracket
  `glow_messages_radiation_seperator_right.dds` (512x128 drawn 567x120 at x -135), the needle
  `..._arrow.dds` (46x24 at y 25, slid from x 15 to 315 over 0 .. 1000 rads by `UpdateRadMeter` 0x00774090),
  "+N" right-justified to x 237 and the label (`sHUDRads`) from x 245, both at y 65. Fallout tints it with its HUD
  color (`systemcolor` hudalt); Skyrim's HUD is white, so the art stays untinted. Its screen position is set by
  Fallout's code, not the XML: HUDMainMenu's setup (FNV `hudmainmenu_ctx_variant.cpp`) puts the 367-wide rect at
  x = `screen width - 2 x iSafeZoneX - 367 - 20`, y = `2 x iSafeZoneY`, the top right corner (safe zones 15 in
  both games' `Fallout_default.ini`). Fallout's HUD is 960 units tall (`InterfaceManager::UpdateInterfaceState`
  0x00715d40: width = aspect x height), so the movie keeps every number in Fallout's units inside `Meter` and
  scales `Meter` by 720/960 = 0.75 at (967, 22) on the 1280x720 stage. Both texts are font 7's 36-unit line
  (`Baked-in_Monofonto_Large.fnt`); font 8's 52 holds a glow Skyrim's font does not draw.
  Packaging reads the textures from the first exported game with a `RADS` export, loose files before archives (a
  UI replacer's art wins); the art is Bethesda's, so no built copy is committed and with no install the meter is
  skipped. It shows while exposed or after rads were taken and fades out over 0.25 s (the engine's fade). The hold
  after the last rads is 2 s, the time New Vegas's radiation notices last: the real hold is a FalloutNV.exe
  constant (`DAT_01073490`) not readable here.
- **Health bar**: Skyrim's `hudmenu.swf` draws Survival's cold penalty through
  `HUDMovieBaseInstance.SetColdPenaltyMeter(percent 0 .. 100, instant)` (fed by `ShowSurvivalElements` from the
  exe). It is a class method that writes `this.HealthPenaltyPercent`, so the runtime calls it on the object through
  GFxValue's `ObjectInterface::Invoke` (82256): the view's Invoke by path runs it without `this`, and the old
  `MovieInvoke` slot (0x16) was the `fmt, ...` overload, so the first build's call "succeeded" and changed nothing.
  `UpdatePenalty`, called by the HUD every frame, eases the meter's penalty clip toward `TargetPenaltyPercent`,
  which the instant path does not set, so the runtime also calls `HealthMeterLeft.SetPenaltyTargetPercent`;
  without it the cut drew for one frame and eased back to nothing. The runtime puts a native function in place of
  `HUDMovieBaseInstance.SetColdPenaltyMeter` (the movie's own is kept as `TES4SetColdPenaltyMeter`), so every
  caller -- the engine's `ShowSurvivalElements`, Survival's scripts, an SKSE rebuild of Survival -- hands it
  Survival's percent and the bar gets the combined one; reading the meter back each tick instead fought any writer
  between ticks. The percent already on the meter when the function goes in is Survival's. The bar shows
  `1 - maxPermanent x (1 - survival) / (maxPermanent + radCut)`, so both cuts show as one penalty and the red fill
  is squeezed into what is left. The stage's ability is a permanent health modifier; Survival's cold cut is a
  temporary one, scaled to the permanent max it sees, and `GetActorValuePercentage` divides by that permanent max,
  so `current / percent` is it. Measured with Survival on (cold need 600, outdoors): base 100, stage 1 `Perm -40`,
  cold `Temp -34.57`, max left 25.43; the HUD showed Survival at 54%. The first formula took `current / percent`
  for the max after both cuts and wrote 64.8% where the cuts were 74.6%; this one gives 72.4%, as the game showed (the gap is
  Survival's own: its first -4 at its starting cold need, and it reports 54% for a 56.4% cut). With no stage the bar is
  Survival's percent unchanged. Nothing is wrapped in a game without radiation. Survival's own `Variable04`
  is never read or written. A `hudmenu.swf` without that function (a HUD replacer, VR) gets nothing wrapped, and only
  the meter shows. The live check: Survival switched on outdoors (its gate is `MQ101` completed, or fighting
  controls on and the player outside), its cold penalty arriving through the wrapper mid-radiation.

## Not ported yet

- **Explosions' radiation** (24 EXPLs, nukes and Glowing Ones): the engine makes a timed radiation source at the
  blast; Skyrim gives the runtime no hook on an explosion without new Address Library work on every exe.
- **Water**: swimming or wading in water whose actor effect adds rads (78 waters; magnitude × `fSwim/Wade
  RadiationDamageMult`; `TESWaterForm`'s load caches the magnitude). Needs the player's water type and immersion.
- `GetRadiationLevel` (exposure) in conditions; base rad resistance from Endurance (`fAVDRadResistEnduranceMult`).
