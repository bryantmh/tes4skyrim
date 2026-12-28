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
  Detrimental Value Modifier on Health for its Health damage (Fatal: 10000, death). New Vegas's Regen
  on it (2 to 8 a second, for a holder of Rad Child) becomes a healing effect under the same HasPerk condition. The
  spell's other effects (Agility, Strength) stay on the converted source spell, which nothing gives the player.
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
| `fAVDRadResistEnduranceOffset`, `fAVDRadResistEnduranceMult` | -1, 2.0 | — | base Rad Resistance `(Endurance + offset) x mult` (`AiFormulas_AVDeriveResistance`): the `TES4RadResist` global starts there, from the player's own NPC_ Endurance (5 in both games, so 8) |
| `fSwimRadiationDamageMult`, `fWadeRadiationDamageMult` | 0.5, 0.1 | — | radioactive water ([water](#water)) |
| `sRadiationIncrease` .. `sRadiationNotSick`, `sHUDRads` | exe text | — | notices, meter label |

The decomp's `originalRuntimeFloatSetting1045/1046` and `g_011d1314` are `fRadiationReevaluationRate`,
`fRadiationAccumulationRate` and `fRadiationDecayRate`: their name strings sit 28, 28 and 20 bytes apart, the
padded lengths of those three names, in FO3's table order.

## <a id="effects"></a>Effects

A FO3/FNV MGEF with archetype 0 on AV 54 or 20 becomes archetype Script carrying `TES4_RadiationEffect`
(`magic.mgef_parts`). Detrimental on Rad Level adds rads (Damage Rads, food, water), not detrimental removes them
(RadAway); on Rad Resistance the sign flips (Rad-X raises, Damage/Reduce lower). Recover gives the change back when
the effect ends; a non-Recover effect with a duration applies every second (the engine's `SetRadsSec(magnitude)`,
FNV 0x0082c000), the first at once, so a 3-second Coyote Meat gives 3 ticks. An effect whose ResistValue is 20 is
scaled by `1 - resist/100`.

**Instant effects last one second.** Food, water and RadAway's first slot author duration 0 (91 of
FalloutNV.esm's 95 ALCH rad entries). Skyrim ends a 0-second script effect before its `OnEffectStart` reads `GetMagnitude()`, so it read 0:
measured in game, Dirty Water, a cast of `WaterHeal3Average` and RadAway's instant 50 all moved nothing while
3-second Coyote Meat worked. The importer writes every rad-effect entry with a duration of at least 1
(`radiation_falloutnv.effect_duration`, used by `equipment._pack_effects`), and the script applies once at the
start, then once per remaining second. Constant effects (the Radiation Suit's enchantment, Rad Resistance perk
abilities) keep 0, as every vanilla constant effect does; they last while worn or held.

The MGEF's VMAD must be a packed `VMAD` subrecord (`pack_subrecord`). A bare payload made every rad MGEF malformed,
and no rad effect ran at all.

**Testing note:** `tgm` blocks hostile effects, and Damage Rads is Hostile|Detrimental. Test rad gain with god mode
off.

## <a id="scripts-and-conditions"></a>Scripts and conditions

- `GetAV RadiationRads` / `RadResist` on the player (or with no reference) reads the global; `RestoreAV` takes rads
  away, `DamageAV`/`ModAV` add, `SetAV`/`ForceAV` set; another actor's stays inert. FNV: 9 sites (CGTutorial's
  200-rad check, Doc Mitchell's and the DLC cures).
- A condition `GetActorValue` 54 or 20 is `GetGlobalValue` of the global whoever the subject is (FNV: 6, the
  MS03PerkMutation limb-healing perk at 400 rads).
- `GetRadiationLevel` (function 503: the sum of the actor's three exposure slots, FNV
  `Script_GetRadiationLevelConditionFunction`) reads `TES4RadExposure`, which LegacyRuntime writes each tick with
  the player's exposure (placed sources, bursts and water, after resistance). Skyrim has no such function, so
  `fallout_function` carries 503 past the remap as `0x10000 + 503` until `fallout_global` replaces it. A script's
  `[player.]GetRadiationLevel` reads the same global; another actor's stays inert. Neither game uses it (0
  conditions, 0 scripts in FalloutNV.esm and Fallout3.esm); a plugin may.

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
  after the last rads is 2,000 ms: `UpdateHUDRadiation` adds `DAT_01073490` to the millisecond clock, and
  fnv_decomp's `build/units.json` names that address `__real@409f400000000000`, the double 2000.0.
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

## <a id="water"></a>Water

**Code:** `tes5_import/actors/radiation_water_falloutnv.py`, `tes_runtime/legacy/radiation_water.cpp`.

A water irradiates through its actor effect (WATR `XNAM`, exported as `XNAM.ActorEffect`): the sum of the
spell's detrimental Rad Level (AV 54) magnitudes, which `TESWaterForm` caches when it loads
(`m_iRadiationMagnitude`). FalloutNV.esm: most of its waters carry one, magnitudes 4 to 20 (even the Colorado's
`NVCleanWater02` is 10); used by 77 cells, 13 worldspace defaults and 18 placeable waters (PWAT `DNAM`, 63 placed),
and by the water sources ([drinking](#drinking)). The sidecar lists 13 worldspaces, 715 cells and 63 volumes.

Where the player is in it, each sidecar lists:

- **worlds**: a worldspace whose default water (`NAM2`) irradiates, at its default height (`DNAM`);
- **cells**: a cell whose water is its own: an interior with Has Water (DATA 0x2), or an exterior with its own
  `XCWT` or a real `XCLW` (FLT_MAX and -2147483648 mean "the worldspace's"). A safe own water over a radioactive
  worldspace is kept at 0 rads. The type is `world.cell_water_type`, the height `world.cell_water_height`, the
  rules the cell and lava import use. The water module imports them inside `_water_rules`, because
  `world` -> `world_morrowind` -> `script_convert.pipeline` -> `context_setup` -> `dialogue.converter` ->
  `base.conditions` -> `conditions_falloutnv` -> `radiation_falloutnv` -> the water module is a cycle;
- **volumes**: a placed placeable water (PWAT) whose water irradiates, its object bounds times its scale. A water
  activator's `WNAM` (sinks, toilets, fountains) is the water drunk from it, not a volume, so it is left out. The player is in it when inside the box, turned by the reference's Z angle.

Each tick the runtime takes the volume the player stands in, else the player's cell's own water, else the
cell's worldspace's, and counts the player in it below the water's surface: swimming (actor state 0x400) at
`fSwimRadiationDamageMult`, otherwise wading at `fWadeRadiationDamageMult` (both ESMs author 0.1 for each; the
exe's own swim default is 0.5). The rads per second,
times the resistance multiplier, go straight onto the player's rads and into the exposure (the meter, the Geiger
loop, `GetRadiationLevel`). Not traced: where FalloutNV.exe reads the cached magnitude per second. Applying it
through `fRadiationAccumulationRate` would give Fallout 3 (0.01) a hundredth of a rad a second in a hot pool, so
the rate goes on directly.

## <a id="drinking"></a>Drinking

**Code:** `tes5_import/actors/water_source_falloutnv.py`, `object_scripts.add_object_script`,
`script_convert/static_scripts/TES4_WaterSource.psc`.

An FO3/FNV activator with a water type (ACTI `WNAM`, exported as `WNAM.WaterType`) is a water source: sinks,
toilets, urinals, fountains, hydrants, pipes (31 in FalloutNV.esm, every one naming a water with an actor effect).
Activating one drinks: the water's actor effect applies (the HUD's crosshair shows its effects on these two base
types, `hudmainmenu.cpp`), e.g. `WaterHeal3Average` +6 rads and +5 health, `WaterHeal1Purified` health only. It is
not a volume to stand in. Each source gets `TES4_WaterSource` (after any script of its own, so both run), whose
`OnActivate` by the player casts the water's spell on the player; the rads go through `TES4_RadiationEffect` like
any other rad effect. Not ported: `fDrinkRepeatRate` (1 s between drinks while the key is held) and a "Drink"
prompt (`sTargetTypeDrink` is not readable from Fallout3.exe); Skyrim's own activate prompt shows.

## <a id="lead-belly"></a>Lead Belly

New Vegas's Lead Belly multiplies the Rad Level a food's effect adds by 0.5 (perk entry 44, read by
`MagicCaster` only for an ALCH with the Food Item flag, `ENIT` flags 0x02). So `perks_falloutnv.food_doses` writes each
such effect twice: whole for who lacks the perk, half for who has it. A water source casts a spell, not a food, and is
not halved, as in New Vegas (Fallout 3's own perk, entry 26, halved those instead; New Vegas's rule is used for both).
Until 2026-12-28 the runtime halved wading and swimming, which neither game does.

## <a id="explosions"></a>Explosions

**Code:** `tes4_export` `EXPLOSION_FIELDS`, `tes5_import/actors/radiation_burst_falloutnv.py`,
`impact_falloutnv.convert_EXPL`, `script_convert/static_scripts/TES4_RadiationBurst.psc`,
`tes_runtime/legacy/radiation_burst.cpp`.

An FO3/FNV EXPL carries a radiation block in DATA (offsets 36, 40, 44: level, dissipation time, radius). The
blast is then a radiation source: `Explosion_UpdateRadiation` (FNV 0x009b13a0, staging) sets the explosion's
radiation to `level x (1 - elapsed / dissipation)` each update, and the placed-source pass measures it like any
`XRAD` reference (falloff over the radius, resistance, accumulation).

Skyrim's EXPL places one object (DATA "Placed Object"); no FNV EXPL authors one (`INAM`, 0 of 154). A blast with
radiation places a model-less activator `TES4RadBurst<EDID>` (526 of Skyrim.esm's 1870 ACTIs have no model) whose
`TES4_RadiationBurst` script sends the mod event `TES4RadiationBurst` with `level|dissipation|radius` on init and
deletes the object once the dissipation time has passed. LegacyRuntime keeps each burst by its sender, ages it by
the tick's own seconds (not while paused) and takes the strongest of it and the placed sources.
