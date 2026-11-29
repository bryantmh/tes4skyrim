# FO3/FNV gun parity: what the converted guns still do differently

**Status: PLAN, unimplemented; gap census measured 2026-11-28** against the FNV
decomp (`references/fnv_decomp`, FalloutNV.exe 1.4.0.525), SkyrimSE 1.6.1170, the
`export/Fallout3.esm` / `export/FalloutNV.esm` dumps and the built
`output/Fallout3.esm`. What ships today is in
[asset_convert_falloutnv.md](../commentary/asset_convert_falloutnv.md#gun-graph) and
[tes_runtime_guns.md](../commentary/tes_runtime_guns.md#the-shot).

FNV fires a gun in one routine, `TESObjectWEAP::Fire` (0x523150,
`src/fallout_shared/tesobjectweap.cpp`). Per trigger pull it picks an origin and a
direction, rolls a spread cone, launches `ProjectileCount` projectiles per shot
through `CreateProjectile` (0x9bca60), spends `AmmoUse` rounds, wears the weapon,
kicks the shooter and ejects a casing. Each section below is one piece of that
routine (or of the record it reads) that our port does not reproduce yet, in
priority order. Counts are guns (WEAP anim types 3-13) in the two masters.

## 1. Point-blank shots miss

The reported "10mm never hits a radroach" was not this: every FO3 bullet was a
tracer, and a tracer hits no actor. Fixed by writing tracer chance 0
([no tracers](../commentary/tes4_export_falloutnv.md#no-tracers)). What follows is
a separate, unreproduced difference.

**FNV.** The projectile's initializer (`projectile.cpp:4736`) runs
`Projectile_CheckShotBehindWall` (0x9c40c0,
`staging/blk_009c0000_o2_od_oy_noo2_variant.cpp`) when impact flag `0x100` is set.
For a player shot it casts a ray from the player's position plus eye height to the
projectile's spawn point, on layer 6 with the player's collision filter. If
anything is in between (the target standing inside the barrel's reach, a wall,
water), it applies the impact there and sets the range to 0. The missile setup
`MissileProjectile::UpdateBeamFlags` (0x9b7cc0) sets `0x100` on every missile,
unconditionally.

**Skyrim.** The same setup routine survives as 0x7e0480 (1.6.1170). It sets the
same bits in the same order (`0x10, 1, 8, 0x20, 2, 0x40, 0x8000, 0x2000` on
`+0x1d4`), except that the `0x100` line is gone. So no Skyrim missile runs the
eye-to-muzzle check.

**Ours.** `FiringNodeHook` moves the launch point to the gun mesh's
`ProjectileNode`, 20-plus units ahead of the hand (22 on the 10mm SMG). At point
blank that point is inside or past the target's collision, and a missile that
starts inside a body never registers a hit on it. Vanilla bows get away with this
because they launch from `NPC R MagicNode`, at the hand.

**Fix.** Port the check into `fire.cpp`: for the player, cast the ray from the eye
to the `ProjectileNode` before `Fire`; on a hit, launch from the eye instead (or
apply the hit at the contact point, as FNV does). First find out whether
1.6.1170 still has the routine behind `+0x1d4 & 0x100` (a byte test on `+0x1d5`
in the projectile init). If it does, setting the bit on our missiles is the
whole fix. **Not reproduced on the headless instance yet.**

## 2. Iron sights

| Piece | FNV | Ours |
|---|---|---|
| Sight alignment | While aiming, the first-person **render camera** is moved so its position is `##SightingNode`'s world position (`main.cpp:9519`, `:10013`; the node is cached by `PlayerCharacter::SetActiveState` 0x8bb650 from the first-person 3D, gated on an INI preference). The model is not moved. | Not built. The earlier attempt moved the first-person model root and flickered ([sight alignment](../commentary/tes_runtime_guns.md#sight-alignment)). FNV shows the hook point: Skyrim's first-person camera placement, offset by `SightingNode - camera`. |
| Which guns align | Only meshes that carry `##SightingNode`. | FO3 meshes have none: `10mmpistol.nif` and `huntingrifle.nif` in `export/Fallout3.esm` carry `##Clip/##Slide/...` and `ProjectileNode`, no sighting node; FNV's `10mmpistol.nif` and `9mm.nif` have one. So FO3 guns cannot align even in FNV without TTW-style meshes. |
| Per-gun IS animation switch | `DNAM.Flags1` 0x40 *Don't Use 1st Person IS Animations*, `DNAM.Flags2` 0x100 *Don't Use 3rd Person IS Animations*, and scoped guns skip the IS clip (`SetActiveState`). | The zoom blend is built per class, so every gun of the class plays its IS clips. Flags1 0x40 is set on **27 FO3 / 50 FNV** guns; Flags2 is not exported. |
| Shot origin while aiming | In first person with sights up, the shot starts 5 units behind the camera, not at the muzzle (`Fire`, `tesobjectweap.cpp:3609`); the projectile's own update uses 15 (`projectile.cpp:8297`). This alone makes point-blank shots hit while aiming. | Always the `ProjectileNode`. |
| Scopes | *Has Scope* (Flags1 0x04) shows the scope overlay (`MOD3` scope model, `EFSD` scope effect) instead of an IS pose; Flags2 0x1000 adds night vision. | Not exported, not built. **5 FO3 / 26 FNV** guns (sniper rifle, Victory rifle, .44 scoped, ...). |
| IS clip coverage | FO3 ships IS clips for `1hp`, `2hr` and `2ha` (12 first-person, 34 third-person including sneak); none for `2hh`/`2hl`, and first-person `2ha` has no `aimis`. | All shipped ones are packed (`1hpaimis`, `1hpattackrightis`, ... in `Fallout3.bsa`); a class without them zooms the FOV only. |

## 3. Record data the exporter drops

`_emit_weap_deltas` / `_emit_weap_fire` (`tes4_export/record_types/falloutnv.py`)
dump only Flags1, reload/attack anim, ammo use, projectile, projectile count, sight
FOV and the three rate fields. Missing, by the xEdit `wbDefinitionsFNV` layout:

- `DNAM` 16 **Min Spread**, 20 **Spread**, 44/48 Min/Max Range, 56 **Flags 2**, 92
  **Reload Time**, 96 **Jam Time**, 100 Aim Arc, 104 **Skill**, 116 Limb Dmg
  Mult, 120 Resist Type, 124 Sight Usage, 128/132 Semi-Auto Fire Delay, the
  mod effects (FNV), Strength/Skill Req.
- **`CRDT`** (crit damage, crit % mult, on-death flag, crit effect): the importer
  writes 24 zero bytes for every weapon (`equipment.py:499`), so no gun has crit
  data.
- **`VATS`**, **`MOD2`** (shell casing model), **`MOD3`/`EFSD`** (scope),
  `WNAM`-mod variants and `WMI1-3` (weapon mods, FNV).

The export is also not a pure dump: `DATA.Type` is mapped through
`_FALLOUT_WEAPON_TYPE` there, which belongs in the importer.

## 4. Whole weapon types that are wrong

- **Anim type 8, the `2hh` handle guns (minigun, flamer, gatling laser): 9 FO3 / 12
  FNV.** `_GUN_TYPES` (`equipment_falloutnv.py`) leaves out 8, so `is_gun` is false
  and the record keeps the exporter's type 1. Built `Fallout3.esm`: `WeapMinigun`,
  `WeapFlamer` and `WeapGatlingLaser` are `DNAM.AnimationType=5 (TwoHandSword)`.
  The sidecar still lists them (`ANIM_TYPE_CLASS` has 8), so the DLL answers hand
  type 13 for a greatsword record: the gun graph plays, but the record has no
  crossbow ammo handling and `gun_speed` never applies.
- **Anim types 10-13, thrown weapons and mines: 12 FO3 / 23 FNV.** They are in
  `_GUN_TYPES` (made crossbows) but not in `ANIM_TYPE_CLASS`, so `gun_profile`
  returns None: no sidecar entry, no gun graph, hand type 12. A grenade is a
  crossbow that plays crossbow animations and loads no bolt. FNV throws them
  through the same `Fire` (type 10-13 branch: muzzle from the biped, power from
  the release timer in `CreateProjectile`).

## 5. Per-shot behavior in `Fire` we do not reproduce

- **Pellets.** `OnShot` calls `Fire` once. FNV launches `ProjectileCount`
  projectiles per shot, each with its own spread roll. Shotguns fire one pellet:
  **9 FO3 / 14 FNV** guns have a count above 1.
- **Ammo per shot.** FNV spends `AmmoUse` rounds per shot; ours spends 1. **1 FO3 /
  17 FNV** guns use more.
- **Spread.** FNV adds `(MinSpread + Spread x accuracy)` degrees, scaled by ammo
  effects and mods, plus, for NPCs, an aim-error setting and the process spread;
  each projectile rolls a random point in that cone. Ours is laser-accurate (the
  fields are not exported).
- **Aim direction.** In first person FNV fires along the camera (player heading
  and look pitch), in third person along the muzzle node's rotation, and for NPCs
  at the target. Which direction Skyrim's `Fire` uses for our redirected
  `ProjectileNode` has not been measured.
- **Condition.** Each shot wears the weapon (`CalcDamageToWeapon`); condition
  scales damage and spread and drives jams. Skyrim has no condition; the plan
  needs a DLL-side value per weapon instance (an extra-data or co-save entry).
- **Jams.** The jam clips exist (`1hpjama`..`1hpjamk` in FO3) and the clip
  vocabulary recognizes `jam`, but the fire machine has no jam state.
- **Shell casings** (`MOD2`, ejected for automatics in `Fire`, by clip text key
  otherwise), **recoil kick** on ballistic types 3-9, and the ammo-saving perk
  branch (every 4th round free).
- **Damage scaling.** FNV scales with the gun's `Skill` (Guns / Energy Weapons)
  and condition; ours scales as a crossbow (Archery and its perks).

## 6. The magazine is per actor, in memory

`g_shots` (`fire.cpp`) counts shots per actor, not per weapon, and is not saved.
Swapping guns carries the count to the next gun; loading a save refills every
magazine; a reload with fewer rounds left than the clip size still shows a full
clip. FNV keeps the loaded count on the weapon's inventory entry.

## 7. Out of scope here, listed so nothing is forgotten

VATS, weapon mods (FNV `IMOD`), gun bash (the `bashStart` actions are dropped on
purpose, see [bash events](../commentary/tes_runtime_guns.md#bash-and-reload-events)),
NPC burst fire (Flags2 0x200 / 0x800) and *NPCs Use Ammo* (Flags2 0x02). That last
one decides whether an NPC without rounds may fire at all. Ours dry-fires an NPC
with no rounds; FNV's rule has not been read yet.

## Order of work

1. Point blank (section 1): find the Skyrim routine, reproduce on the headless
   instance with the FO3 10mm, fix, rerun.
2. Export the missing `DNAM`/`CRDT`/`MOD2`/`MOD3` fields as a pure dump; move the
   `DATA.Type` mapping to the importer.
3. Type 8 and types 10-13 (section 4).
4. Pellets, ammo per shot, spread (section 5): all in `OnShot`, from the sidecar.
5. Iron sights: the render-camera offset, per-gun IS flags, the aiming shot origin.
   Then scopes.
6. Per-weapon magazine in the co-save; condition and jams on top of it.
