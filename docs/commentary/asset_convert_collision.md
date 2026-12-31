# asset_convert/collision/collision.py — Havok collision

**Code:** `asset_convert/collision/collision.py`, `asset_convert/collision/collision_constraints.py`, `asset_convert/collision/collision_winding.py`, `asset_convert/collision/collision_hulls.py`, `asset_convert/collision/collision_material.py`, `asset_convert/collision/collision_stairs.py`, `asset_convert/collision/collision_extract.py`, `asset_convert/collision/mopp.py`

## Contents

- [NIF bhkRigidBody field mapping (PyFFI ↔ newer nif.xml)](#nif-bhkrigidbody-field-mapping)
- [NIF dynamic clutter physics (Havok)](#nif-dynamic-clutter-physics)
- [Morrowind dynamic clutter: synthesizing Havok from nothing](#morrowind-dynamic-clutter)
- [Morrowind stand-in boxes: a shelf's collision that ejects its own books](#morrowind-stand-in-boxes)
- [A hull that seals a door's pick](#hull-seals-a-door)
- [MO_SYS_FIXED (7) statics simulated as clutter — "floating / spinning / on its side" (SOLVED 2026-07-28)](#mosysfixed-statics-simulated-as-clutter)
- [Skyrim APPLIES rotation/translation on non-T bhkRigidBody (THE fundamental havok bug, found 2026-07-15)](#skyrim-applies-rotationtranslation-non-t)
- [Hoisted collision dropped the child node's ROTATION (SOLVED 2026-08-27)](#hoisted-collision-dropped-child-nodes)
- [Two-sided collision (FO3/FNV, Morroblivion, or the toggle)](#two-sided-collision)
- [Inverted collision winding — "I fall through the floor" (SOLVED 2026-07-20; **rewritten 2026-08-20, see round 3 below**)](#inverted-collision-winding-i-fall)
- [bhkPackedNiTriStripsShape sub-shapes MOVED between formats — load CTD (SOLVED 2026-07-28)](#bhkpackednitristripsshape-sub-shapes-moved-between)
- [Constrained objects: chains, swinging traps, gates, trigger phantoms (2026-07-15)](#constrained-objects-chains-swinging-traps)
- [Swinging signs: layer 4 and the joint on the board (2026-12-16)](#swinging-sign-layout)
- [Activation pick region (HUD rollover "too big" on clutter) — SOLVED 2026-07](#activation-pick-region)
- [NIF bhkMultiSphereShape (dead in Skyrim, fixed 2026-07-05)](#nif-bhkmultisphereshape)
- [FO3 bhkConvexListShape (no class in Skyrim)](#convex-list-shapes)
- [FO3/FNV bhkLiquidAction (corrupts memory in Skyrim)](#liquid-action)
- [Stepped stairs need the stairs material on their treads](#stairs-material)
- [Held bodies: pieces a script releases to fall](#held-bodies)
- [A STAT with a simulated body ships as MSTT](#stat-simulated-mstt)

## NIF bhkRigidBody field mapping (PyFFI ↔ newer nif.xml)
<a id="nif-bhkrigidbody-field-mapping"></a>
- `unknown_int_1` → bhkWorldObjCInfo.Unused01 (4 bytes binary padding) — **zero for safety**
- `unknown_int_2` → BroadPhaseType(1B) + Unused02(3B) — set to 1 (BROAD_PHASE_ENTITY)
- `unknown_3_ints` → bhkWorldObjCInfoProperty (Data=0, Size=0, CapFlags=0x80000000)
- `unknown_byte` → bhkEntityCInfo.Unused01 — set to 116 (matching external NIFConverter)
- `unknown_2_shorts` → bhkRBCInfo padding — set to [29541, 23659]
- `unknown_6_shorts[2:4]` → bhkRBCInfo2010.UnknownInt1 — **MUST be 0** (Skyrim interprets as pointer)
- Static objects: quality_type=1 (MO_QUAL_FIXED), motion_system=5 (SYS_BOX_STABILIZED)
- Dynamic/clutter: quality_type=4 (MO_QUAL_MOVING), motion_system=3 (MO_SYS_SPHERE_INERTIA)
- Animated: quality_type=1 (MO_QUAL_FIXED), motion_system=4 (MO_SYS_KEYFRAMED)

## NIF dynamic clutter physics (Havok)
<a id="nif-dynamic-clutter-physics"></a>
- **Mass**: Keep Oblivion mass as-is. Oblivion clutter (0.1–8.0) is already in Skyrim's range (0.5–100). The legacy converter's `mass *= 6` is WRONG — makes items too heavy and causes them to "hang in the air."
- **Inertia tensor**: Must scale by `HAVOK_SCALE² = 0.01`. Oblivion inertia (2.3–8.8) is ~100× Skyrim (0.02–0.32) because inertia ∝ mass × distance² and collision shapes are scaled 0.1× for Skyrim Havok units.
  - The full ×0.01 is applied EXACTLY ONCE, in `_convert_collision` (dynamic + keyframed branches) and `_convert_blend_collision`. `scale_constraint_pivots` must NOT rescale again — a leftover ×0.1 there had every constrained body's inertia 10× too small (fixed 2026-07-15).
- **Skyrim clutter standard values**: friction=0.50, restitution=0.40, max_linear_velocity=104.4, max_angular_velocity=31.57, deactivator_type=1, solver_deactivation=2
- <a id="authored-damping"></a>**What the author set on a moving body stays.** Damping is copied. Friction and restitution are copied when they differ from the exporter's default 0.3/0.3; the default becomes the Skyrim standard above. Census of Nehrim (11,419 meshes, about 3,800 moving bodies): some 3,300 carry the damping default 0.1/0.05, which is also Skyrim's; 62 files do not, all on purpose (chains, hanging lamps, flags, falling crates). The case that showed it: Erothin's falling bell (`BellHavok.nif`: angular damping 4.05, friction 1.0). It appears tilted and slightly sunk into the belfry floor, pops up, rolls, and is then blown out of the window. With the standard values it rolled 70 units toward the jamb first and hit it: MQ14 stopped at stage 23, the bell in the next courtyard. Repeated drops: with damping alone 15 of 20 stayed in the belfry; with friction and restitution as well 0 of 30 did, and most came down by the author's three impact markers. Open: about 1 drop in 8 still comes to rest outside their 900 units.

## Morrowind dynamic clutter: synthesizing Havok from nothing
<a id="morrowind-dynamic-clutter"></a>
**Code:** `asset_convert/collision/clutter_plan.py`, `nif_converter_morrowind.build_collision`.

A Morrowind NIF (4.0.0.2) carries no Havok data whatsoever — no `bhkCollisionObject`,
no rigid body, no layer, no mass. There is nothing to translate, so unlike the
Oblivion path every field is synthesized. `build_collision` originally shipped one
static body (mass 0, `motion_system=5`, layer 1) over the RootCollisionNode geometry,
which left every cup, ingredient and weapon welded to the world.

- **Static vs dynamic is decided by RECORD TYPE, never the filename or the mesh.**
  The rule is *anything that can be added to the player's inventory has physics*:
  MISC / INGR / ALCH / APPA / WEAP / BOOK / KEYM / AMMO / SLGM, plus the wearables
  ARMO / CLOT. ACTI / CONT / DOOR / STAT are placed fixtures. The plugin states
  this, so `clutter_plan` maps model path -> record type straight from the export
  text, exactly as `wearable_plan` does for biped slots.
- **LIGH is NOT in the list, though a torch is carryable.** The record type covers
  both carried torches and fixed fixtures -- chandeliers, lanterns, hanging
  braziers -- and Tamriel Data's chandeliers (`pc_com_chandelier_01`, weight 0.0)
  came out as 1 kg dynamic bodies hanging from a ceiling. Being an inventory item
  is a property of the RECORD, not of the type, wherever a type spans both.
- **A wearable contributes only its WORLD model.** ARMO/CLOT carry two meshes: the
  biped model the armor path rigs to the body, and the world (`_GND`) model that is
  the dropped item. Only the latter is a loose object. `_loose_item_mass` enforces
  this structurally as well -- a tree with any skinned geometry never gets a body,
  whatever the record says -- because a rigid body on a worn mesh would detach the
  gear from the actor. Measured on Tamriel Data: 5,116 item models, of which only 2
  are named as both a worn and a dropped mesh (tower shields).
- **Mass is `DATA.Weight`**, the authored value, kept as-is per
  [dynamic clutter physics](#nif-dynamic-clutter-physics). Weight 0 (quest items)
  clamps to 0.1 kg — a mass-0 dynamic body is what Havok reads as immovable.
- **A dynamic body cannot use the MOPP/`bhkCompressedMeshShape` the static path
  builds**: Havok will not simulate concave triangle soup. Dynamic clutter gets a
  `bhkConvexVerticesShape` over the same triangles, reusing the hull builder that
  already serves Oblivion's clutter decomposition.
- **Inertia** is the solid-body tensor over the hull's AABB in Havok units. The
  Oblivion path scales an authored tensor by `_HAVOK_SCALE**2`; there is no authored
  tensor here, so it is computed directly in Havok units and needs no rescale.

**Vanilla census, `meshes/clutter`, 700 files / 248 layer-4 bodies with mass > 0:**

| Field | Measured |
|---|---|
| mass | min 0.5, p50 8.0, p95 30.0, **max 100.0** |
| `inertia.m_11` | min 0.00047, p50 0.217, max 30.96 |
| `motion_system` | 3 (225), 2 (23) |
| `quality_type` | 4 (248/248, zero exceptions) |
| shape | ConvexVertices 118, Box 81, Capsule 22, Mopp 15, List 10, Sphere 2 |

Max mass 100.0 is why `_MAX_MASS` clamps: Morrowind authors Stendarr's Hammer at
weight 1000, which is a real authored value but ten times heavier than anything
Havok simulates in vanilla. Convex shapes (ConvexVertices + List = 128 of 248)
dominate; the 15 Mopp entries are the reason a synthesized dynamic body is built
from `build_clutter_hull` rather than the static MOPP path.

A thing with no thickness at all (a poster, a feather) has no hull: until 2026-12-23 it got no body and could not be
dropped or moved. Its points are now set on both faces of a slab as thick as its inertia already assumes
(`_MIN_INERTIA_EXTENT`); anything that had a hull keeps it.

## Morrowind stand-in boxes: a shelf's collision that ejects its own books
<a id="morrowind-stand-in-boxes"></a>
**Code:** `asset_convert/collision/resting_items_plan.py`,
`nif_converter_morrowind.collision_source`.

Many Morrowind RootCollisionNodes are ONE closed box -- 8 corners, 12
triangles -- over a whole model. `furn_com_bookshelf_01` collides as a single
158 x 37 x 181 box. Morrowind never simulates items, so the books placed inside
it never noticed; converted items are dynamic clutter
([above](#morrowind-dynamic-clutter)), and Havok pushes every one out of the
solid box.

**The box's shape cannot say whether its volume is open.** Census of the 266
single-box nodes in `Morrowind.esm`'s 6,342 meshes:

- 224 stay inside the model's outline and cover its center -- bookshelves,
  tables, benches, beds, wine racks -- but so do the ramps over
  `ex_de_docks_steps` / `_01`.
- 7 do not cover the model's center: they collide one part only, like a tree
  trunk (`furn_web00`/`10` anchor the web, `in_cave_plant00`/`10` the stem).
- 35 stick out past the model: `torchfire`, `chimney_smoke02` and `lavasteam`
  are deliberate blockers around particles; the stair meshes
  (`in_t_stairs_strt_256`, `in_cavern_stairs00`, `ex_ship_stair`) are ramps.
- How much of the outline a box fills runs continuously from 0.0 to 1.0
  (bookshelf 0.79, dock-steps ramp 0.88), and how far it sticks out runs
  continuously through any tolerance (a tapestry 0.97 units, shack steps 1.15),
  so every threshold is a tuning knob.

**The authored answer is the placements.** An item whose origin lies inside a
placed fixture's box proves the author treated that space as open, so a
single-box collision with an item inside it is replaced by the collision the
render geometry builds (the path a mesh with no RootCollisionNode already
takes). Every other box -- ramps, anchors, blockers, and shelves nobody stocks --
ships as authored. A false positive costs nothing: render-geometry collision is
the shape the player sees -- unless the render mesh has nothing collidable.
`editormarker_box_01` (an `MRK` root, used as an invisible blocker) is placed
with an item inside it by a plugin mastering the Morroblivion patch; its render shapes are all markers, so
replacing its box shipped no collision at all. A box is replaced only when the
render mesh yields at least one collidable shape.

Measured on `Morrowind.esm` (2,680 meshes with a RootCollisionNode, 289 of them
a single 12-triangle node -- the 266 above plus those whose corners are not
exactly 8 distinct points): **85 replaced** -- beds, benches, bookshelves, tables, stools, wine
racks, altars, chests, closets, drawers, sacks, corpses and the
`in_de_shack_02`-`05` interiors. Unchanged: `furn_web00`, the stair and
dock-steps ramps, `torchfire`, `flora_tree_gl_01`, `in_r_l_int_bridge_02`. The
one ramp replaced, `ex_de_shack_steps`, has an item placed on a step inside it.

- **Placements come from the plugin AND the plugins that master it**
  (`_dependents`: any `export/*/_HEADER.txt` or `export/*/*/_HEADER.txt`
  naming it). The mesh converts with the plugin whose record names it, and that
  plugin may place none of it: `Furn_De_R_Bookshelf_02` is a STAT the
  Morroblivion compatibility patch defines (`029EE724`) and places 0 times;
  the vanilla ESMs place it 235 times. Reading the patch alone kept the box.
- The generated patch reads its source ESMs (Morrowind, Tribunal, Bloodmoon)
  straight from the registered Data Files folder, as `export_patch` does
  (`resting_items_morrowind`), never their exports: the patch is built before
  any plugin placing its records, and the authored-mode Morrowind.esm export
  masters nothing and carries its own FormIDs (the shelf is `00D736AB` there),
  so a FormID join against it found 0 fixture models. Matching is by
  Morrowind object id, which the patch keeps as EditorID; cells are keyed by
  interior name or exterior grid; deleted references are skipped. 146 fixture
  models in 2.6 s.
- A raw FormID's index byte counts into ITS dump's master list, so every id is
  compared as (owning plugin, object id): the byte names `Master[i]`, or the
  dump itself when it equals the master count. Items are the CLUTTER/WEARABLE
  records of every dump read and of each one's masters. A dependent overriding
  the fixture's model is not followed; the fixtures are the plugin's own records.
- Cost, measured under other load: Oblivion.esm 12.5 s (8 dependents) against 7.9 s own-only. Only a REFR whose
  base is wanted is parsed; its base and cell are sliced out by `str.find`, and
  fixtures are parsed in a second pass only in cells an item occupies.
- `Morrowind.esm`: 312,901 REFRs, 264,524 of them fixtures and 35,734 items,
  parsed in 0.9 s. Fixture-by-item pairs sharing a cell come to 4.3 million,
  which is why the index is written once beside the record dump
  (`resting_items.pkl`) and loaded per worker on first use instead of riding
  in the per-task plan.
- Placement frame: `tes5_import.navmesh.world.rot_matrix`, the transform the
  navmesh already applies to these refs; the box is taken relative to the
  converted root, whose own transform Skyrim replaces with the ref's.

## <a id="hull-seals-a-door"></a>A hull that seals a door's pick

**Code:** `nif_converter_morrowind._RENDER_COLLISION_MODELS`, `collision_source`

Morrowind picks the activation target against RENDERED geometry (OpenMW
`World::getFacedObject` casts `castCameraToViewportRay`, `worldimp.cpp:1725`),
so a `RootCollisionNode` hull never hides a door. Skyrim's crosshair pick is a
Havok ray against collision, so a hull face in front of a door makes the door
unusable.

The case: the outer door of the Palace of Vivec (Morrowind ref `00B8964A`,
base `ex_velothi_loaddoor_01`, lock 100). `Ex_Vivec_pd_01`'s hull covers the
alcove with a sloped face 26-42 units in front of the panel center from 35
units below the center to the top (measured on the shipped collision, placed at
both refs). The door's own collision, deepened by
[`LOAD_DOOR_REACH`](asset_convert_nif.md#a-load-door-needs-reach), reaches
18-20. In game the door showed no prompt at point blank; disabling the dome
ref, or shipping the dome with render-geometry collision, brought it back
(2026-12-16, headless instance; reported on Discord).

No general rule was found: the furniture rule
([stand-in boxes](#morrowind-stand-in-boxes)) tests an item inside one closed
box, but this hull is an open shell (ray parity is mixed at the door). So the
model is listed by hand, and a listed model
collides with its render geometry, the path a mesh with no hull takes.

## MO_SYS_FIXED (7) statics simulated as clutter — "floating / spinning / on its side" (SOLVED 2026-07-28)
<a id="mosysfixed-statics-simulated-as-clutter"></a>
Third-party plugin statics (streetlights, beds, tables, shrines, chests, torches) tipped onto their sides, drifted, or spun off through the air on cell load.
- **Cause**: `_convert_collision`'s static-vs-dynamic branch dispatched on **mass alone** (`elif rb.mass == 0:` → static, `else:` → dynamic). Oblivion `MO_SYS_FIXED` (7) — nif.xml: *"used for the static elements of a game scene, e.g. the landscape"* — was never consulted, so any fixed body with a non-zero mass field became a fully-simulated Skyrim prop with a mesh collision shape.
- **Why base Oblivion never showed it**: a 300-NIF census of `Oblivion.esm` found **198 ms=7 bodies, 0 with mass>0** — Bethesda always zeroes mass on fixed bodies, so mass alone happened to classify every one correctly. The inference was wrong but indistinguishable from correct on vanilla data.
- **Why Morroblivion did**: the same census over `Morrowind_ob.esm` found **186 ms=7 bodies, 157 with mass>0** (its idiom is `mass=1000` + `layer=1 OL_STATIC` for "static"). The majority of its statics were being converted into 1000 kg dynamic clutter.
- **Fix**: before the mass dispatch, `rb.motion_system == 7 and rb.num_constraints == 0` → `rb.mass = 0.0`, falling into the existing static branch (ms=5 BOX_STABILIZED, quality 0, mass 0). Constraint-owning fixed bodies are left alone — they are real trap/chain parts handled by the constraint branches.
- Measured: 125/227 sampled Morroblivion meshes corrected, 0 left dynamic; base-Oblivion clutter (ms=1/2/4, real masses) verified unchanged and still dynamic.
- **Motion 0 (MO_SYS_INVALID) is fixed too (2026-12-27).** Havok's `createDynamicRigidMotion` (fnv_decomp, `0x00ca8240`) has no case for it and its default builds an `hkpFixedRigidMotion`. Better Cities' `woodwalltop.nif`, 80 wall roofs of Cheydinhal, is motion 0 with a leftover mass of 0.05, so it shipped as a loose body: the roofs flew up to 690 units off the walls and cost the frame rate. Census: 12 bodies in Better Cities and 22 in a third of Nehrim's meshes are motion 0, all others with mass 0 and so already static; Unique Landscapes has 57 (mass 0); none in Oblivion, Morroblivion, ElsweyrAnequina, TamRes, Knights or 737 New Vegas meshes. The rule is `collision._is_scene_static`.
- **General lesson**: the source's declared motion type is the authoritative statement of static intent — never re-derive it from mass. A heuristic that is *accidentally* total on vanilla data will silently misclassify third-party content.

## Skyrim APPLIES rotation/translation on non-T bhkRigidBody (THE fundamental havok bug, found 2026-07-15)
<a id="skyrim-applies-rotationtranslation-non-t"></a>
The single most important havok-conversion fact, and the root cause of both "constrained objects act completely rigid" AND the longstanding "havok interactions feel weird on normal misc items":
- **Oblivion ignores the translation/rotation fields on plain (non-T) `bhkRigidBody`**, so Oblivion NIFs ship arbitrary leftover values there (chain links carried rotations up to ~115°).
- **Skyrim applies BOTH fields on BOTH body classes.** Proof: vanilla `trapmace01.nif` Base01 — the node is rotated +0.5° about X and the plain bhkRigidBody carries exactly the inverse quaternion (-0.0044,0,0,1) so its root-space MOPP stays aligned; every other vanilla non-T body is exactly identity/zero, unlike Bethesda's genuinely-garbage padding fields.
- Consequence of passing them through: every constraint frame and collision shape is rotated out from under the solver → constraint assemblies act welded solid; ordinary clutter collision sits askew from the visual mesh.
- Fix in `_convert_collision`: non-T bodies get translation=(0,0,0,0) AND rotation=(0,0,0,1). bhkRigidBodyT keeps its (scaled) transform. NOTE: field-level dumps looked "fine" for months because everyone (and the docs) believed the non-T fields were dead — when a converted mesh matches vanilla on every OTHER field, byte-diff the remaining "ignored" ones.

## Hoisted collision dropped the child node's ROTATION (SOLVED 2026-08-27)
<a id="hoisted-collision-dropped-child-nodes"></a>
"citadelballconystandardendleft02.nif has no collision" — but the output carried a
complete `bhkCollisionObject` + MOPP + CMS with 373 non-degenerate triangles. The
collision was **present and correctly formed, just parked in the wrong half of the
world**, so nothing the player walks on ever touched it.

Measured (game units): render Y `-956.8..-494.2`, collision Y `+508.7..+1035.6`,
Z off by ~286. X matched exactly — the tell that this is a transform bug, not a
geometry one.

Cause: Skyrim requires collision on the root, so `hoist_collision` moves it up from
a child NiNode — but it read **only `child.translation`**, and only for the two
strips shape types via `_offset_collision_shape_verts`. This mesh hangs its
collision on `collisionCitadelBallconyStandardEndRight04`, whose rotation is
`diag(1,-1,-1)` (180° about X). That flip was silently discarded, negating Y and Z.

**The A/B that isolates it**: sibling `citadelballconystandardendleft.nif` — same
author, same geometry, same 373-tri hull, same code path — converts correctly, and
its collision node's rotation is identity. The node rotation is the only
discriminator; the shape type, mesh and plugin are all constants across the pair.

Fix: `hoist_collision` now composes the child's FULL `(R, T, s)`:
- **`bhkRigidBody(T)`** → `bake_node_transform_into_body` (promotes to
  `bhkRigidBodyT`). Shape-agnostic, so it also fixes convex hulls, list shapes and
  primitives — none of which have a vertex array the old path could rewrite, so
  they had been dropping the translation too.
- **`bhkSimpleShapePhantom`** (trap-damage volumes, trigger zones) has no body
  transform field and cannot be promoted → `_wrap_shape_in_node_transform` composes
  `L` into a `bhkTransformShape` wrapper instead (composing into an existing
  transform shape rather than double-wrapping).

Safe against the bodyT+CMS CTD above: mesh collision folds any bodyT back into the
triangles in `_bake_body_transform_into_tris` and demotes the body to plain
identity, so no shipped CMS mesh gains a `bhkRigidBodyT`.

**Blast radius, measured over 28,470 exported NIFs**: 645 reach the hoist path; 55
have a non-identity rotation/scale there; 19 are creature assets (`creature=True`
skips the hoist) and 15 more take the `wrapped` path (which already baked rotation
correctly) — leaving **14 meshes that actually changed**, across Oblivion.esm and
Nehrim.esm. Verified: collision/render overlap ≥0.97 on the balcony pair, 0 issues
from `collision_sanity.py`, and the phantom's composed transform matches a hand
computation to 4 decimals.

The `wrapped` gate in `nif_converter.py` still skips hoisting — not because
rotation is unsupported any more, but because that case would have to compose the
WRAPPER's transform too.

## <a id="actor-trigger-twin"></a>Trigger boxes only actors touch (2026-12-22)

**Code:** `asset_convert/nif/trigger_volume.py`, `tes5_import/base/actor_triggers.py`

**The crash.** Nehrim's MQ08 battle ended the game in 7 of 9 runs. Skyrim updates each projectile as its own job on
a worker thread. A spell that hits a reference that is not an actor adds its effects to that reference's
`NonActorMagicTarget`, a list with no lock. Two spells hitting the same trigger box in one frame corrupt it. The
boxes were `MQ08Performance01TrigBox` (0021FEA7) and `SanktumRemovePlayerTrigBox` (00232828).

**Why ours were hit.** Oblivion authors a trigger box as a mesh whose phantom is on TRIGGER (12), and 12 touches
spells and arrows in Skyrim. Skyrim's own trigger boxes are primitives: `ExtraCollisionData` (`XTRI`) picks the layer
and, when there is none, the engine uses ACTORZONE (22; 1.6.1170, 0x2e639d). Layer 22 touches character controllers
only. Vanilla keeps 12 for trap parts. `XTRI` is read for primitives only, so it cannot move a mesh's phantom.

**The rule.** A trigger volume is a mesh that draws nothing in game (an `EditorMarker` does not count), has no rigid
body and has every phantom on 12: `trigzone01`, `trigzone02`, `triggerareacylinder01`, `triggermobile`, `killbox01`,
`spelltarget` and the Fallout trigger boxes. The mesh itself is unchanged; the converter also writes
`<name>_actorzone.nif` with the phantom on 22. An ACTI takes the twin only when its script has trigger blocks and
an actor raises every one of them: `OnTriggerActor`, `OnTriggerMob`, or `OnTrigger*` filtered to the player or a
placed actor. An unfiltered `OnTrigger`, an object filter, `OnHit*`, `OnMagicEffectHit` or no trigger block at all
keeps the original (`spelltarget` boxes exist to be hit by spells). Fires, gas clouds and tripwires draw something
or have a body, so they never match.

### <a id="twins-ship-with-the-import"></a>An import builds the twins it names

**Code:** `asset_convert/nif/twin_meshes.py`

**What broke (12-25).** The importer names a twin, only the meshes stage writes it. Oblivion was imported with
`--import-only` after the twins came in, so its plugin named 12 meshes no archive held (10 trigger and trap twins, 2
`_moved`), Fallout 3's 5 and Nehrim's 1. A trigger box without its mesh has no phantom and never fires:
`mq16_to_temple_district` stopped before stage 29, `se06_battle` at 30, `se08_passwall` at 10.

**Now.** After every import `build_new_twins` converts the twins the plugin names whose original mesh is already
shipped; a first build has no meshes yet and leaves them to the meshes stage. `python -m
asset_convert.nif.twin_meshes <plugin>` lists what is missing.

### <a id="twins-ship-with-the-import"></a>An import builds the twins it names

**Code:** `asset_convert/nif/twin_meshes.py`

**What broke (12-25).** The importer names a twin, only the meshes stage writes it. Oblivion was imported with
`--import-only` after the twins came in, so its plugin named 12 meshes no archive held (10 trigger and trap twins, 2
`_moved`), Fallout 3's 5 and Nehrim's 1. A trigger box without its mesh has no phantom and never fires:
`mq16_to_temple_district` stopped before stage 29, `se06_battle` at 30, `se08_passwall` at 10.

**Now.** After every import `build_new_twins` converts the twins the plugin names whose original mesh is already
shipped; a first build has no meshes yet and leaves them to the meshes stage. `python -m
asset_convert.nif.twin_meshes <plugin>` lists what is missing.

## <a id="idle-trap-twin"></a>A trap volume without a trap script touches nothing (2026-12-23)

**Code:** `asset_convert/nif/trigger_volume.py` (`write_idle_trap_twin`), `tes5_import/base/actor_triggers.py`

**The crash.** `SkyrimSE+0x3FF101` (1.6.1170), a read through a freed collidable in `TESTrapListener`. The listener keeps
one entry per trap volume an actor touches and drops it when the actor's contact ends or the volume's body is removed.
An actor who leaves through a load door while inside the volume ends no contact, and a phantom's removal is not
reported (the listener hears entities only), so the entry outlives the volume and the next pass over it faults.
Nehrim's MQ13: `MQ13MagiegeschossWolke` (`obcloud01.nif`, scale 3.03) covers the sewer grate `MQ13CahbaetKanaltuer`, so
every player leaves the town inside it. The entry read from memory was still there 9 s after the door; two rounds of
grate, sewer and far away ended the game 3 times out of 3.

**What the source does.** A volume on TRAP (14) or CLOUD TRAP (16) hurts through its script's `fTrapDamage`
([physical-trap damage](script_convert.md#trap-damage)). Without that script it does nothing in TES4, and in Skyrim too,
but Skyrim still makes the entry. Such volumes are common decoration: magic clouds (`OBCloud01B`, 372 placed in
Nehrim), teleport effects, the MQ09 barriers.

**The rule.** The converter writes `<name>_idletrap.nif` beside every mesh with a phantom on 14 or 16, those phantoms on
15 (NONCOLLIDABLE). An ACTI whose script does not declare `fTrapDamage` takes it. The mesh itself is unchanged, and so
is a real trap: a player who leaves one through a load door while inside it still meets the engine's fault.

## <a id="two-sided-collision"></a>Two-sided collision (every plugin but Oblivion's own, or the toggle)

**Code:** `cms_builder.two_sided_mesh`, `cms_builder._add_reverse_faces`, `cms.decode_cms_authored`,
`collision_winding.authored_facing`, `core/collision_options.py`

**How the source engines collide a mesh triangle.**

- **FNV** (decomp): `hkPackedNiTriStripsShape_getChildShape` (0x00ca3c40) builds each triangle with the
  constructor at 0x00ca39a0, which sets welding info 0 and welding type 6 (NONE). The file's welding
  words are never read, and welding (0x00d203f0) returns at once for NONE, so every triangle collides
  from both sides.
- **Oblivion** (`Oblivion.exe`): the packed shape's child builder (vtable slot 10, 0x8c4ad0) builds an
  `hkNormalTriangleShape` carrying the stored normal. The Havok 3 triangle has no welding fields at all.
  The class overrides only the ray cast (0x9154e0), which drops rays arriving from behind the stored
  normal. Contacts use the plain triangle, so they are two-sided; rays are one-sided by the stored normal.
- **Morrowind/OpenMW**: static collision is a Bullet `btBvhTriangleMeshShape`
  (`nifbullet/bulletnifloader.cpp`), which collides both sides.

**Skyrim has no setting for it.** Its collision is one-sided by winding whatever the CMS welding byte
says. Measured with a drop test on the headless instance (megatondecksupportmed spawned in mid-air,
the player dropped from 60 units onto a 5x5 grid over its closed slab):

| Collision | Fall-throughs of 25 |
|---|---:|
| raw source winding, welding type 0 | 5 |
| raw source winding, welding type 6 + zero welding words | the same 5 |
| the old render-mesh repair | 3, two through both skins |
| every flat face wound outward | 0 |
| two-sided (shipped) | 0 |

**So the data carries it.** For a two-sided mesh every triangle is written twice: each chunk's (and the
big-tri list's) first half in the authored facing, the second half reversed, with welding type NONE and
zero welding words, FNV's own values. A face Skyrim meets from behind lets the actor through without
pushing, so the reverse copy only adds the missing side. Measured on megatoncommonhouse too: 5 of 25
points that dropped through an upper surface hold with it, and none lands lower.

**Morroblivion, measured against the shipped repaired build** (6 meshes: inuhlaaluuroomuside,
inuaru08, exubmutombu03, exudeuship, exuvudocku01, exudeushacku01). No
floor that held before fails two-sided. inuhlaaluuroomuside's roof became solid from above (the
repaired build dropped the player through it onto the floor, 18 of 25 points), as Morrowind's
two-sided collision has it. Grid points that disagreed between the two builds (an arch rim, a dock
end) land identically on a fresh drop: `setpos` keeps the player's fall speed, so a grid point after
a long fall can tunnel; recheck any single-point difference from rest before calling it a regression.

**Which meshes.** FO3/FNV sources (`is_fallout_source`) and Morroblivion's own meshes
(`is_morroblivion_mesh`, wherever a hybrid build copied them) always; any other plugin by default, unless
`OBLIVION_PLUGINS` names it: Oblivion's official plugins. `--two-sided-collision`,
`--no-two-sided-collision` and the GUI's "Two-sided collision" override it. A mod's winding cannot be trusted
(Better Cities, below), and the source engines collide both sides anyway, so the default costs only data.

<a id="better-cities-floors"></a>**Better Cities 6.6.0, the reported case (2026-12-22).** Built one-sided, 40 of the 732
architecture meshes with a walkable drawn surface had over 20% of it with collision facing only down; half of
`icprisonplaza01`'s floor was. Set down from rest on 16 such points of it, the player had sunk over 40 units after
one second at 2, and watched for longer fell 610 to 3,247 units at 3; none of 16 up-facing points dropped him.
Two-sided: 0 of 32 fall, and no mesh has any down-only floor. Drop from REST: `setpos` keeps the fall speed, and a
first test without it gave one false fall.

<a id="nehrim-floors"></a>**Nehrim (two-sided since 2026-12-22).** Its own dungeon pieces have floors whose collision faces only
down. In 622 of its interiors, 4,622 of 706,908 walkable samples did (worst `tunnel01stair01`, `tunnel01junction02`,
`rfpitbaseexithalllong`, `cathedral01intapsis`). In game: 9 of 12 drops fell through ErothinKathedrale's floor and 6
of 24 through the AlteZwergenwachtPart01 stairs; two-sided, 0 and 0. The navmesh input reads the authored half, so
2,465 of 2,501 sampled meshes give it the same triangles and the other 36 differ by at most 0.0002 units.

**A master's mesh is not Morroblivion's (fixed 2026-12-22).** `is_morroblivion_mesh` asks whether
Morrowind_ob's tree holds the mesh. Since source views (8436f32b, 2026-12-13) that tree also answers with
its masters' files, so every Oblivion mesh passed and Oblivion.esm shipped two-sided from 2026-12-14
(210 of 216 sampled meshes with collision). The check now reads only files the plugin owns
(`source_files.owned_source`): Morrowind_ob owns 6,787 meshes, none of them among Oblivion's 9,472.

<a id="wrong-sided-mod-meshes"></a>**Wrong-sided faces in mod meshes (2026-12-22).** Share of judged
collision area whose only drawn surface within 6 units faces the other way (clothes, armor, creatures and
`_far` left out; not checked in game):

| Meshes | Judged | Area facing wrong | Meshes over 20% |
|---|---:|---:|---:|
| Oblivion archives (sample) | 359 | 0.60% | 15 |
| Loose replacers of Oblivion meshes (all) | 2,050 | 1.06% | 69 |
| Nehrim (sample) | 155 | 2.15% | 7 |
| ElsweyrPelletine (sample) | 165 | 2.30% | 9 |
| ElsweyrAnequina (sample) | 171 | 2.78% | 11 |
| Morrowind_ob (sample) | 177 | 27.87% | 86 |

Of 1,990 replacers judged beside their originals, 11 are worse by over 10% of area and 12 are better.
Single pieces are plainly inverted: Elsweyr's `palacearcadetop01interior`, `alwalltownarazz2`,
`buildingloweroriel04`. Those plugins are built two-sided by default.

**The navmesh still reads one facing.** Its inside-an-object test (`native/src/navgrow/world.cpp`,
a generalized winding number) is zero everywhere on a shell stored both ways, so
`collision_extract` reads `decode_cms_authored`: the first half of each part when welding type is 6,
the whole shape otherwise (vanilla writes 0). The authored facing is the stored per-triangle normal
(`authored_facing`, the old step 0), so Oblivion and Nehrim navmesh input is unchanged.

**The render-mesh winding repair is deleted** (rounds 2-4c below), with its Morrowind-original lookup,
its audit tools (`tools/nif/collision_winding*.py`) and its toggle. It guessed a facing from the
render mesh; on megatondecksupportmed it matched the down-facing plank underside 10 units below the
deck top instead of the top skin. Two-sided collision makes the guess unnecessary. The sections below
are kept as the record of why it existed.

## Inverted collision winding — "I fall through the floor" (SOLVED 2026-07-20; **rewritten 2026-08-20, see round 3 below**)

> **Superseded 2026-12-04.** Only step 0 (the authored normal, `collision_winding.authored_facing`) still ships; the render-mesh repair this section describes was deleted in favor of [two-sided collision](#two-sided-collision).
### <a id="packed-shape-vertex-scale"></a>A packed shape stores verts at 1/7 scale

`_offset_collision_shape_verts` must handle BOTH mesh shape types, and they
store vertices at DIFFERENT scales:

- `bhkNiTriStripsShape` — game units (x7 Havok units) -> add the offset as-is.
- `bhkPackedNiTriStripsShape` — 1/7 game units (Oblivion Havok units) -> the
  offset must be divided by 7 first.

Handling only the strips case silently dropped the offset for every
packed-shape mesh, leaving its collision centered on the origin while the
visual mesh sat elsewhere. Battlehorn's `stackstairsmid02b` is the case in
point: a `collisionStackBalconyMid02b` node at Z=+394.5 whose collision came
through at z[-332.8..332.8] instead of z[61.7..727.3] — the shape ends up half a
storey low, which on a stair/balcony wedge reads in-game as the collision being
flipped upside-down. Its sibling `stackbalconymid02.nif` has the identical node
offset but ships a `bhkNiTriStripsShape`, so it was always converted correctly
— the pair is the A/B that isolates the shape type as the discriminator.

<a id="inverted-collision-winding-i-fall"></a>
Falling through floors in Nehrim (worst in caves) that are solid in Oblivion. **Source-data corruption, not a conversion bug** — the converter faithfully reproduced broken input.

> **⚠ Read [round 3](#rewritten-2026-08-20-round-3--the-winding-is-authored-stop-inferring-it) before changing anything here.** Two claims in the sections below are now superseded: the repair is **no longer Nehrim-specific** (vanilla Oblivion has the same damage — `seisland.nif` ships 1480 inverted triangles, `meshes/rocks` measures 14.5%), and **"vanilla Oblivion is the control test for any detector" is FALSE**. The winding is recorded per-triangle in the NIF itself, so the primary repair no longer infers anything; the inferred steps described below still exist but are now gated to Morroblivion alone.
- **Symptom shape matters**: you fall through *half* a floor, not all of it. Collision is present, MOPP is clean, layer/material/orientation all correct.
- **Cause**: Nehrim re-exported collision as `bhkPackedNiTriStripsShape` (Oblivion ships `bhkNiTriStripsShape`). Flattening strips → triangle lists dropped the parity flip on odd-indexed triangles, so one half of every floor quad has reversed winding. **Havok mesh collision is single-sided** → a down-facing triangle is walked straight through from above.
  - `priorychapelinterior.nif` floor: Oblivion `(37,35,34)`+`(35,36,34)` both UP; Nehrim `(37,35,34)` UP + `(35,34,36)` **DOWN** (last two indices swapped). Floor area 719k → 359k, exactly half.
  - `rfrmfloor.nif` (fort/cave tileset, used in hundreds of cells): Oblivion `(0,1,2)`+`(1,3,2)` UP; Nehrim `(0,1,2)` UP + `(1,2,3)` DOWN.
- **Scale**: 1065/4485 Nehrim meshes vs 10/4199 vanilla Oblivion (~100×). Vanilla-Oblivion cleanliness is the control test for any detector here — if a scanner flags lots of Oblivion meshes, the scanner is wrong.
- **Fix**: `_repair_inverted_floors()` in `asset_convert/collision/collision.py`, called from `_rebuild_mesh_collision` after the body-transform bake (so triangles are in final orientation). Counter via `inverted_floor_flip_count()`.
- **Verify**: A/B a mesh with `_repair_inverted_floors` monkeypatched to a no-op and compare output hashes; count up/down near-horizontal faces in the decoded CMS (`asset_convert.collision.cms.decode_cms`) before/after.

### Rewritten 2026-07-28 (round 2) — it is a STRIP-PARITY bug, so solve it structurally
The first rewrite (coplanar contradiction + co-located visual face) scored 35.8% recall against ground truth and left `priorychapelinterior`, `skbridgesmall` and `rockgreatforest645lichen` unwalkable. Both it and the original z-band rule were **geometric guesses at a structural defect**.

- **What the data actually says.** Score a Nehrim mesh triangle-by-triangle against its Oblivion original (same relative path, identical vertices — the vanilla winding is ground truth) and print the correct/reversed flag in *packed triangle order*:

  ```
  priorychapelinterior  ++++++++++++++++++++-+-+-+-+-+-+-+-+-+-...-+-+-+-..+-+-+-
  skbridgesmall         ++++++-+-+-+-+-+-+-+-+-++-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+
  ```

  It **strictly alternates**. 97.2% of reversed triangles are explained purely by position within a flattened strip, and of 301 decided strip runs, **301 have the same phase** (first triangle correct, alternating after). This is exactly the dropped `bhkPackedNiTriStripsShape` parity flip the section above describes — no geometry required to find it.
- **New design — two steps, the first exact.**
  1. **Relative orientation (`_orient_components`).** Two triangles sharing an edge are consistently wound **iff they traverse that shared edge in opposite directions** — the standard manifold-orientation test. Weld coincident vertices, BFS the shared-edge graph, flip whatever disagrees. No thresholds, no normals, no flatness. It undoes the dropped parity exactly and is **completely inert on correctly wound input**.
  2. **Absolute sign (only where step 1 cannot help).** Step 1 makes a component self-consistent but cannot tell outward from inside-out, because flipping *every* triangle of a component is also self-consistent. So per component: a **closed** component must enclose positive volume; otherwise the **render mesh** decides (artist winding is correct by construction). Undecided ⇒ leave alone.
- **Weld per geometry group** (`shape_tri_groups`). A shape can hold several independent pieces — one `NiTriStripsData` block each, or one packed sub-shape each — that merely touch in space. Welding across that seam fuses them into one component and forces a single orientation on both.
- **The visual vote needs a quorum, not more geometry.** Every false positive measured on already-correct collision had `cov == 1`: a single stray facet (the far skin of a slab, or a decorative mesh passing nearby) condemning a whole component. Requiring **half the component to have seen evidence**, with trust radius `0.30` hu, removes them and still fixes uniformly-reversed floors. Attempts to separate the cases by *geometry* instead (signed-volume floor, area-normalized "solidity") both failed — volume is meaningless on the open sheets that dominate here.
- **Result** (shipped code, scored against the Oblivion originals):

  | Tree | recall | broken |
  |---|---|---|
  | dungeons (114 meshes, 33k tris) | **99.9%** (13,123/13,135) | **0** |
  | architecture (155 meshes, 53k tris) | **99.7%** (17,310/17,354) | 112 (0.32%) |
  | rocks (147 meshes, 51k tris) | 99.1% (24,467/24,693) | 268 (1.00%) |
  | the 3 reported failures | **99.8%** (494/495) | **0** |

  Previous code scored **35.8%** on the same corpus. Floor-regression sweep (`--floor-regress`): **0** walkable floors turned into fall-throughs across 300 vanilla Oblivion and 300 Nehrim architecture meshes. `inuhlaaluuroomuside` still converts walkable (the sign step flips its 4-triangle floor component).
- **"Vanilla is clean" is FALSE for the SI bridges.** `dementiabridge01` has **242 of 324 shared edges inconsistently wound** in vanilla Oblivion. A safety harness that counts "triangles the repair changed" on vanilla will report ~1.4% false positives that are actually genuine repairs. Measure the invariant that matters instead — *does a walkable floor become a fall-through one* — which is what `--floor-regress` does.
- **Do not weld across strip-data blocks when auditing.** An early safety test flattened `bhkNiTriStripsShape` into one soup and reported 272 vanilla "false positives"; evaluating each `NiTriStripsData` separately (as the shipped code does) gave **0**. The artifact was the harness, not the algorithm.
- **Known limit — 3 Morrowind_ob meshes lose a floor** (`morro/f/actubmurootu01`, `morro/i/actusothautenderizer`, `morro/i/actusothauoilbridge`; the same sweep *fixes* 2 others). Cause is the **relative pass**, not the sign step: `--floor-regress` still reports them with the visual oracle disabled entirely, and the visual radius makes no difference (swept 0.10→0.30, identical outcome). The BFS anchors each component on whichever triangle it reaches first, so when the floor is the minority of a large component the whole component comes out inverted. For `actubmurootu01` this is arguably correct anyway — its render skin at distance 0.000 faces **down** (`agree = -1.00`), i.e. the source mesh is self-inconsistent.
- **Two tie-breaks were tried against this and BOTH were reverted** — record them so they are not re-attempted:
  1. *Minority-flip in the relative pass* (choose whichever sign flips fewer triangles, since orientation is only defined up to a global sign). Did **not** fix the Morrowind meshes and cost Nehrim recall: 99.7%→98.6%, broken 112→273.
  2. *Floor-preserving tie-break in the sign step* (when volume and visual both abstain, pick the sign that keeps the lowest surface up-facing). Also did not fix them — the visual vote **does** reach quorum on these components (`cov=80/80`) so it never abstains and the tie-break never runs — and it hurt Nehrim badly: 99.7%→97.5%, broken 112→818.

  The lesson both times: these components are decided by *confident* evidence, so a fallback cannot reach them, and any rule strong enough to override the evidence damages the 99.7% case. Fixing this properly needs a better component seed, not another tie-break.
- **Morrowind_ob scale check** (400 `morro/` meshes, `--floor-regress`): 1 fixed, 3 regressed — all three in the `morro/f/` flora family (`actubmurootu01`, `floraurootuwgu01`, `floraurootuwgu05`), i.e. root/plant props rather than walkable architecture. For context `--floor-orientation` shows **58 of those meshes already fall-through in the source before any repair**, so this tree is broadly broken upstream and is not the case the repair is tuned for. Nehrim and vanilla Oblivion — the trees with real ground truth — regress **0** floors across 600 architecture meshes.
- **Tooling**: `tools/nif/collision_winding.py --ab <ref_tree>` (exact recall/breakage vs ground truth) and `--floor-regress` (the in-game invariant). Run both before shipping a change here.

### Rewritten 2026-08-20 (round 3) — the winding is AUTHORED; stop inferring it

Round 2 solved Nehrim but was gated per-plugin and off for vanilla, on the
premise that "vanilla Oblivion is authored correctly". **That premise is
false**, and the gate hid a signal that was in the file the whole time.

- **Vanilla Oblivion falls through its own floors.** `rocks/seisland/seisland.nif`
  (the Shivering Isles island, `STAT 00078C2C`, placed at scale 1.0 in two
  worldspaces) ships **1480 of 3590** collision triangles wound against their
  own recorded normal. Downward-raycast over its top surface: **538 walkable /
  432 fall-through**. Across `meshes/rocks`, **14.5%** of decidable floor faces
  are inverted in vanilla. The converter reproduced this faithfully — it was
  never a conversion bug, and the per-plugin gate meant it was never repaired.

- **THE AUTHORED INDICATOR: every collision triangle records the direction it is
  meant to face, independently of the winding that produces that facing.**

  | format | field |
  |---|---|
  | `hkPackedNiTriStripsData` | `triangles[i].normal` — one per triangle |
  | `NiTriStripsData` | `normals[]` — per **vertex**, averaged per face |

  A strip flatten reverses the winding and carries the stored normal through
  **unchanged**, so `dot(face_normal(tri), stored_normal) < 0` is the file
  stating which of its own triangles are damaged. No adjacency walk, no oracle
  mesh, no thresholds, and inert wherever the two already agree. On seIsland it
  identifies 1480 triangles — matching the 1487 the round-2 heuristic flips —
  and rewinding to it alone gives **970 walkable / 0 fall-through**.

  Cross-checked against the render-skin oracle (`collision_winding_truth.py`,
  which is independent of both winding and normals):

  | tree | authored normal agrees with render truth |
  |---|---|
  | Oblivion architecture | **98.6%** |
  | Nehrim architecture | **97.9%** |
  | Morroblivion `morro/i` | **60.0%** |

- **This is now STEP 0 and it is UNGATED.** `_shape_tri_normals()` extracts the
  normals index-aligned with `_shape_tri_soup` (**same degenerate-triangle
  filtering — edit the two together or normals bind to the wrong faces**), and
  `_repair_inverted_floors` applies them before consulting the toggle at all.

- **The navmesh extractor applies step 0 too** (`collision_extract._primitive_tris`,
  2026-11-23). Every triangle it returns faces the side Havok collides on: a mesh
  triangle by its stored normal (`_mesh_shape_tris`; per-triangle for packed data,
  the per-vertex average with the same `_AUTHORED_NORMAL_MIN_LEN` test for strips),
  a box, capsule, sphere or convex hull outward (`_outward`), and a mirroring
  transform shape turned back. Its own classifier reads `abs(nz)`, so nothing here
  changed; OBRConversion builds a one-sided Unreal navmesh from it. Over Nehrim's
  interior collision meshes the topmost flat face mixed up and down faces in 1,629
  of 3,926 meshes before, 25 after; built two-sided, the navmesh had walkable
  floors inside every solid taller than an actor (`test_collision_extract_winding.py`).

- **Steps 1-3 are INFERENCE and stay gated, because inference costs false
  positives.** Step 1 seeds each welded component from an arbitrary triangle and
  propagates that choice, so a component seeded inward inverts wholesale:
  `architecture/castle/leyawiin/leyawiincastle02.nif` is ONE `NiTriStripsData`
  block of 1849 triangles that welds into **40 disconnected components**; step 1
  flipped **274 of 284** triangles in one of them (96% — the tell that the seed
  was in the 4%) and cost **806 walkable raycast cells on a vanilla mesh**.
  Step 2 nearly caught it (visual vote 11:1 against, well past `_VIS_MARGIN`)
  but abstained: the component is not closed, and coverage was **137/284**,
  five short of the quorum. Measured over Oblivion architecture, step 1 alone
  takes 43 inverted faces to **103**.

- **Nehrim no longer needs the gate.** Its exporter left the normals intact, so
  step 0 alone does the job and the inference risk is not worth taking:

  | tree | raw | step 0 only (SHIPPED) |
  |---|---|---|
  | Nehrim dungeons | 46.07% inverted | **0.09%** |
  | Nehrim architecture | 24.17% | **0.70%** |

- **Morroblivion still needs it, and is the ONLY default member.** Its exporter
  rewrote each normal to match the winding it emitted, so both agree while both
  are wrong and step 0 has nothing to detect. `morro/i/inuhlaaluuroomuside.nif`:
  all 10 triangles score `dot = +1.0` over a floor (`z = -123`, under a ceiling
  at `z = +97`) you fall straight through. Across `morro/i` the authored normals
  change **0 of 5496** inverted faces; steps 1-3 take it to **20**.

- **⚠ MEASURING AN ENCLOSED MESH: a downward raycast sees the CEILING.** This
  cost two wrong conclusions in one session — that `inuhlaaluuroomuside` was
  unrepaired (it is repaired; its floor is simply under a roof) and that the
  round-2 docstring was stale (it is accurate). For a room, score the **lowest**
  surface, or use the render-skin oracle. Never read a top-down "fall-through"
  count on interior geometry.

- **Result, scored on the SHIPPED output against the source render skin:**

  | tree | raw | shipped |
  |---|---|---|
  | Oblivion rocks | 17.8% | **0.10%** |
  | Oblivion architecture | 0.81% | **0.43%** |
  | Oblivion dungeons | 0.10% | **0.10%** (inert) |
  | Nehrim dungeons | 46.07% | **0.09%** |
  | Nehrim architecture | 24.17% | **0.70%** |

  `leyawiincastle02` ships **847 walkable / 0 fall-through**, identical to its
  source — zero false positives.

- **Caveat on the numbers above.** The render-skin oracle shares its signal with
  step 2's `_component_visual_vote` (same coincidence rule, same constants), so
  scores for variants *containing step 2* are partly self-graded and read high.
  The step-0 figures do not depend on it — they come from reading normals
  directly out of the files. The oracle also has a documented thin-slab trap
  (chairs, benches, stairs), which is why Oblivion clutter/furniture measure
  ~9-12% "inverted" raw while `lowerclasschair01` and `lowerclassbench01` in
  fact have **0** triangles disagreeing with their normals.

### <a id="concave-hull-decomposition"></a>Concave clutter hull decomposition

**Code:** `asset_convert/collision/collision_hulls.py`

One convex hull over a concave prop — a chair, a cart, a rack — blocks every
gap the shape should leave open. The hull is therefore cut recursively along
whichever axis wastes the most volume and shipped as a `bhkListShape` of
convex pieces.

- **The cut must pay for itself.** A split is accepted only when the two piece
  hulls together lose at least `1 - _DECOMP_SPLIT_GAIN` of the parent's volume,
  so a genuinely convex shape stays a single piece.
- **An axis under 3 game units is too thin to split**, and a piece under
  `_DECOMP_MIN_PIECE_VERTS` vertices is rejected.
- **Points near the cut are shared by BOTH halves**, so the piece hulls overlap
  slightly and leave no gap. Each half has to reach past the first vertex
  "ring" on the far side of the cut — sparse vertex rows otherwise leave an
  unfilled band of collision between the two hulls.
- **Vertices are quantised to a grid** (0.004 / 0.008 / 0.015 havok units =
  0.28 / 0.56 / 1.05 game units) to keep hull vertex counts in the vanilla
  range, taking the first grid that lands under `_DECOMP_MAX_HULL_VERTS`.
- **scipy facet equations are triangulated**, so coplanar planes are deduped.
  The convention is `n·x + d <= 0` inside, with `n` an outward unit normal.
- **Face planes are pushed out by the convex radius.** The plane sits at
  `n·x = -w`, and vanilla stores face distance = vertex distance + radius.

### <a id="havok-material-crc"></a>Material values: enum index vs CRC

**Code:** `asset_convert/collision/collision_material.py`

Oblivion stores a havok material as a small enum index (0-31); Skyrim stores a
CRC of the material's name. Values ≤ 31 are therefore Oblivion indices and
anything larger is already a Skyrim CRC, which makes `convert_materials`
idempotent — safe to call on a partially converted tree.

`set_havok_material` assigns `it._value` directly instead of calling PyFFI's
`set_value()`. **`EnumBase.set_value` only logs a warning and RETURNS when the
value is not in its enum list**, and every Skyrim CRC is outside the
Oblivion-era list PyFFI matched at read time, so `set_value` would silently do
nothing. PyFFI also instantiates one enum item per read context, typed as
whichever variant matched the source version, which is why the write loops over
`_items` rather than touching a single field.

### <a id="winding-repair-steps"></a>The four steps, and what each one can see

**Code:** `asset_convert/collision/collision_winding.py`

> **⚠ Steps 1-3 below were REPLACED in round 4** by the render-mesh twin/nearest
> rule ([Morroblivion round 4](#morroblivion-collision-is-copied-render)), which
> scores 99.87% against the Morrowind oracle where these scored far worse and
> actively damaged correct input. `_orient_components`, `_component_sign`,
> `_repair_inverted_walkables` and the welding they needed are DELETED. The
> shipped steps are now **0 (authored normal, ungated)** and **the render-mesh
> repair (gated)**. The rest of this section is kept for the false-positive
> measurements, which still constrain any future detector.

| Step | Question it answers | Gated |
|---|---|---|
| 0 — authored normal | Does this triangle contradict its own recorded normal? | no |
| ~~1 — relative orientation~~ | ~~Do edge-neighbours traverse the shared edge in opposite directions?~~ | removed |
| ~~2 — absolute sign~~ | ~~Which way does this whole COMPONENT face?~~ | removed |
| ~~3 — walkable repair~~ | ~~Which way does this ONE floor triangle face?~~ | removed |
| render twin / nearest | Which render face is this collision face a copy of, or nearest to? | yes |

Step 1 is exact and threshold-free: two triangles sharing an edge are
consistently wound if and only if they traverse it in opposite directions, so a
breadth-first walk of the shared-edge graph settles a whole connected component
from whichever triangle it starts on. It undoes a dropped strip parity exactly
and is inert on correctly-wound input.

Step 2 supplies the absolute reference step 1 cannot: flipping every triangle
of a component is also self-consistent. A CLOSED component must enclose
positive volume; otherwise the render mesh decides, since the artist's visual
winding is correct by construction. The visual vote needs a quorum — at least
half the component's triangles must have seen a qualifying visual face. Every
false positive measured on already-correct vanilla collision came from a single
stray facet (typically the far skin of a thin slab: an altar top, a shelf, a
step tread) condemning a whole component. Where neither test is decisive the
component is left alone: a lone down-facing surface is a perfectly valid ceiling
or overhang, and flipping it would punch a new hole.

### <a id="step-3-walkable-repair"></a>Step 3 — per-triangle walkable repair

Step 2 decides one sign for a WHOLE component, which is right for a uniformly
reversed surface but blind to a small patch inside a large one.
`exUdeUship`'s raised foredeck is 12-22 triangles inside hull components of
384-610, so the hull's correct faces outvote it ~1000:1 and the deck stays
inverted — you fall through the front of the chargen ship.

It is blind for a second reason too: the deck is a ZERO-THICKNESS double-sided
sheet in the render mesh, so its up skin and down skin share a plane (measured
mean z 3.6533 vs 3.6787). Step 2 weights votes by 1/distance, so the coincident
down skin scores ~200000 against the real walkable skin's ~33 and "nearest face
wins" picks the wrong one.

So step 3 asks the question that actually matters for a floor, and asks it PER
TRIANGLE: of the render faces **coincident** with this down-facing collision
face, which way does the nearest one point? Coincident, not merely nearby — the
render face has to BE this surface for its normal to settle the question, which
is what makes the double-sided sheet decidable (the true skin sits ~0.004 away,
any other surface is 0.2+). A face with no coincident render skin is a genuine
underside or overhang and is left alone.

The test is COINCIDENCE, not proximity, so the tolerances are tight. Measured on
`exUdeUship`'s foredeck the walkable skin sits at dxy 0.003-0.006 / dz 0.002
from its collision face, while the nearest DOWN skin is 0.2-1.6 away — three
orders of magnitude of separation, so this is a wide margin, not a knife edge.

Only near-horizontal faces are considered: a wall's sidedness is not decidable
this way, and Havok single-sidedness only strands the player on floors.

**Measured on `exUdeUship` by downward raycast** (the engine's own test):
fall-through cells 10 → 0, walkable 92 → 102. Vanilla control sweeps (400
architecture + 400 dungeon + 61 ship meshes) report 0 regressions.

Candidate visual faces are bucketed into an XY grid at `_FLOOR_XY` cell size so
a collision face tests the handful of visual faces above and below it rather
than all of them — the whole-mesh scan is O(collision × visual) and this runs
inside the per-mesh worker.

### <a id="morroblivion-collision-is-copied-render"></a>Morroblivion round 4 — the collision triangle IS a render triangle

The repair follows the MESH, not only the plugin: a Morroblivion mesh copied
into another plugin's tree (the [hybrid mode](tes4_export_morrowind.md#hybrid-mode))
is still Morroblivion's collision. `is_morroblivion_mesh` turns the gated repair
on for any converting mesh byte-identical to the file at the same path in a
converted Morroblivion plugin's tree.

**Measured against the Morrowind authored `RootCollisionNode`**, which is the
only ground truth for Morroblivion: 24 oracle-matched meshes, 12,882 collision
triangles matched to an oracle face by exact vertex set (5,948 of them, 46%,
wound against it).

The per-triangle fields say nothing. Every candidate scores at chance against
that key: `triangles[i].normal` (the round-3 signal) **53.8%** — it agrees with
the winding in all 12,882 cases, so step 0 is inert here; every `welding_info`
bit 50.2–53.8%; triangle-index parity 47.3/47.1; within-strip-run parity
46.9/47.6. Morroblivion's exporter recomputed the normal from the winding, so
the round-3 contradiction never exists.

**The authored signal is the RENDER mesh, matched by identity rather than
proximity.** Morroblivion built collision by copying render triangles, so:

1. **Twin** — the collision triangle's vertex set IS a render triangle's
   (quantized 0.02). That render face's winding is the answer. Resolves
   **9,700 / 12,882 (75%)** with **0 genuine errors**.
2. **Nearest surface** — otherwise the collision is an independent
   simplification; the parallel, projection-overlapping render face at least
   **vertex-set** distance decides. Resolves the remaining 3,181.

Combined: **99.868%** (17 genuine errors; 6 further mismatches are answer-key
artifacts where the oracle itself carries both windings on one vertex set).
21 of 24 files are perfect; 15 of the 17 errors are in `exubmutombu03`, whose
collision is a coarse remodel sharing no vertices with its render mesh.

Three measurement traps, each of which cost a wrong conclusion:

- **Node transforms must be applied to render vertices.** `NiTriShapeData`
  vertices are in the shape's own frame; collision is in the root's.
  `exuggu02` has 6 of 8 nodes translated, putting its render mesh at
  x[-797..-217] against collision at x[-284..295] — 254 of its 300 triangles
  read as unmatched until `get_transform(root)` is applied, then 300/300.
- **Area voting among coincident faces is wrong.** A large distant face at
  plane offset 0.0071 outweighs the exact coincident face at 0.0000. Switching
  the fallback from area vote to nearest-vertex-set took 41 errors to 22.
- **Proximity matching on centroids fails on coarse collision.** A 25–58 havok
  unit collision triangle's centroid is ~6.7 units from the nearest render
  centroid, against `_VIS_RADIUS` 0.30, so steps 2 and 3 abstain.

Do NOT reach for a census of vanilla or Morroblivion meshes to support a claim
here — collision-winding censuses over these trees have repeatedly produced
confident wrong answers (a vanilla-Skyrim sweep reporting ~47% down-facing
faces invites the conclusion that winding is irrelevant, which the oracle
disproves). The oracle is the only admissible evidence.

### <a id="round-4b-the-rule-must-abstain"></a>Round 4b — the rule MUST be able to abstain

Round 4 as first shipped broke `inuaru08` (a cave arch): source raycasts **0
fall-through**, the shipped output **152**. It had no abstain path, so on a
coarse shell far from any render skin it flipped 30 triangles on what were
coin flips — the two nearest candidates sat **within 1 unit of each other
pointing opposite ways** (t8: dist 164.2 align -0.998 vs 165.1 align +0.999).
Only 3 of its 48 horizontal faces are decidable at all by the directional skin
test; 45 have no evidence.

Three additions:

- **Directional slab gate** (`_wrong_side_of_slab`) — a skin may only decide a
  face it could BE: an up-facing face by a skin at or above it, a down-facing
  face by one at or below. This is the rule `collision_winding_truth.py`
  already documents as the THIN-SLAB TRAP; round 4 simply failed to carry it
  over. These are thin PLANKS, so both skins are real surfaces a thickness
  apart, and raw proximity picks between them at random.
- **Consensus abstain** (`_CONSENSUS_MARGIN` 0.05) — when the candidates within
  5% of the nearest disagree, return None and leave the source winding alone.
- **`_SLAB_EPS` IS IN GAME UNITS, AND THIS CODE IS IN HAVOK UNITS.** The 0.005
  slack was copied from `collision_winding_truth.py`, which works in game
  units; the repair works in havok units (7x smaller), so the tolerance meant
  to absorb float noise was effectively ZERO. The gate then rejected the truly
  coincident skins 1.6-3.8 units below a near-flat face and left only a face
  **7x further away** to decide it unopposed — `inuaru09` lost 3 cells to
  exactly that. At **1.0 game unit** it is right, and fixing it improved BOTH
  metrics at once: oracle wrong **20 -> 12**, cells lost **22 -> 18**, gained
  518 -> 527. It also dissolved an apparent tradeoff (dz 8 vs 10) that was
  never real — raising dz had only been compensating for the broken gate.
- **Absolute slab thickness** (`_MAX_SLAB_DZ`, 8 game units) — a plank is
  THIN, so a skin further than this along z is a different surface even when
  it is on the side the directional test wants. `exuvelothiustriderportu01`
  lost 87 of 96 standable cells to a skin 46 units above it: its authored
  oracle stands at z 66.9 with 196 cells, the repair put it at z -138.3 with
  12. Measured over `morro`, 8 beats both 10 (88 lost) and uncapped (94).
- **Relative distance cap** (`_MAX_MATCH_WIDTHS` 2.0) — a winner further than
  two of the collision triangle's own mean edge lengths is a DIFFERENT
  surface. Relative, not absolute, so it scales from a 26-unit plank to a
  1000-unit floor slab. On `morro/i` by raycast this removes every regression:
  standable cells **lost 105 -> 0**, net **+288 -> +393**, keeping all 393
  gains.

Result: `inuaru08`/`09`/`10` lose **0 standable cells**, and the oracle key
wrong answers go **41 -> 12** (81 abstaining). Over 60 `morro` meshes,
standable cells **lost 138 -> 18, gained 527, net +509**, regressing files
13 -> 6. Abstaining is the right trade: a wrong flip is a hole in the floor,
an abstention is the source winding, which is mostly right.

### <a id="round-4c-the-render-mesh-can-be-wrong-too"></a>Round 4c — the render mesh is not always an oracle

Checking the SHIPPED files (not a simulation) found two more, both invisible
to the oracle key because the key only covers 24 meshes:

- **`inuvelothismalludju01` lost all 62 standable cells.** Its render mesh has
  **0 up-facing and 40 down-facing** horizontal triangles — the visible
  geometry is itself wound backwards, so it cannot be the orientation oracle.
  64 of its 129 collision faces twin-match a render face pointing the opposite
  way, and the twin rule dutifully inverted a floor that was correct.
  `_render_states_a_floor` now refuses a render mesh with no up-facing floor
  at all. Across the whole oracle corpus every mesh has real up-faces (lowest
  ratio 0.05, `furnucomushelfu01`), so this is categorical, not a threshold.
- **`inudweuend00uexp`'s "196 of 196 lost" was a MEASUREMENT bug**, not a
  pipeline one: source and shipped are identical (2 triangles, normal
  (0,-1,0), a vertical wall). The probe counted vertical faces as floors
  because `-0.0 <= 0`. A standable-cell probe must require a real upward
  slope (`n[2] > 0.05`), not merely a non-negative one.

**Ranking candidates by |dz| instead of vertex distance is WORSE** — tried
because the arch family's bad winners sat at dz +6.93 while a dz +1.27 face
pointed the other way. Measured: cells lost **26 vs 18**, net +491 vs +509,
abstentions 154 vs 81, oracle unchanged at 12 bad. Rejected; whole-triangle
vertex distance stays.

**Not every "lost" cell is a defect.** `inumusewerucapu02` loses all 31 of
its standable cells, and that is CORRECT: its authored Morrowind collision
has 0 up-faces and 0 standable cells of its own — a sewer cap is a ceiling.
Check the oracle before treating a loss as a regression. The `inuaru*` arch
family is the opposite case: 18 cells lost of 653 with **0 gained**, so the
repair has nothing to offer there and every flip is neutral or harmful; they
are the regression fixture in `TestWindingRepairNeverRemovesFloor`.

**What the cap does NOT fix**: `barracks01` (FNV) stays at -117 net. Its
collision triangles are over 1000 units across against a 6423-triangle render
mesh, so two triangle-widths is a huge allowance and the cap never binds; its
15 bad up-face flips are decided by render faces 469-739 units away that all
agree with each other, so the consensus check passes too. Left as measured
rather than tuned away with an absolute threshold, which would cost the
Morroblivion gains. FNV overall is still net **+288**.

**FO3/FNV get the same rules** — no special case. The first FNV numbers said
otherwise (0 -> 150) but were measured with a scorer that CALLS
`_nearest_says_inverted`, so adding the slab gate moved the instrument and the
before/after were not comparable across runs (the "before" itself shifted
815 -> 728). Re-measured two ways, gated wins on both: residual inversions
**137 vs 150**, and by raycast — which shares no code with the repair —
**146 standable cells lost vs 205**. Score a winding change with a raycast,
never with the repair's own predicate.

**A raycast probe must ignore down-facing faces.** Taking the highest hit of
any orientation counts a legitimate underside sitting above the walkway as a
fall-through, which reported the ramp as 900/900 broken when it was correct.
The engine's question is "descending from above, is there an up-facing face to
land on?". With that fixed, the repaired ramp's walkable surface is
z -379.7..-132.3 over 900 cells — **identical to the authored Morrowind
collision**, while the Morroblivion source floats ~145 units above its own
visible ramp (render walkable z -384.0..-30.2).

**Scope.** The render-mesh repair sits behind the same `winding_fix_enabled()`
gate the removed steps 1-3 did, and `WINDING_FIX_DEFAULT_PLUGINS` holds only
`morrowind_ob`, so it is unreachable for Oblivion, Nehrim, Morrowind (native
mode) and plugin ESPs — measured per plugin, flips 0 for each. Those keep step
0 alone, which is what took Nehrim dungeons 2710 inverted -> 14. FO3/FNV still
reach it through `is_fallout_source()`.

**It supersedes step 0 where it reaches a verdict**, because a normal the
Morroblivion exporter recomputed from the winding is not evidence, while the
render face the collision was copied from is. Step 0 still runs first and is
the whole repair when the gate is off or the node has no render geometry.

Re-measured on the PRODUCTION soups (`_shape_tri_soup` +
`_bake_body_transform_into_tris` + `_visual_tri_soup`, i.e. the exact inputs
`repair_inverted_floors` receives): **3,092 / 3,106 correct (99.55%), 0
undecided**, same failure set. (That figure predates round 4b; the shipped
rule scores 20 wrong on the oracle key with 96 abstaining.)

**Score a winding change by RAYCAST, not by the repair's own predicate.** The
first FNV numbers here were measured with a scorer that calls
`_nearest_says_inverted`, so each rule change moved the instrument and the
before/after were not comparable between runs — the "before" itself drifted
815 -> 728 -> 630. The standable-cell raycast in `walk2.py` shares no code
with the repair and is the metric that matched the user's in-game report.

### <a id="the-render-oracles-grid"></a>The nearest rule's grid: the same verdicts, a fraction of the work

From issue #94 (fork commit `b2498fdf`). `_nearest_says_inverted` used to
scan every render face for every collision face without a render twin.
`RenderOracle` builds the render side once per call, on first use (a mesh
that never reaches the render repair builds nothing): the faces, the twin
index, and a grid of the faces' centers with the median face width as cell
edge. The nearest rule is handed only the faces whose center lies within
`(_MAX_MATCH_WIDTHS * width * (1 + _CONSENSUS_MARGIN) + 1e-9) / 3` of its
own, in the original face order.

**Why the verdicts cannot change.** A face's vertex-set distance is at least
three times the distance between the two centers: the corner distances sum
to at least the length of the summed corner offsets, which is three times
the center offset. A face beyond the reach therefore has a vertex-set
distance beyond `_MAX_MATCH_WIDTHS * width` and beyond the consensus limit
of any nearest candidate within that cap, so it can neither be the nearest
nor join the agreement check. If the true nearest is beyond the cap, the
result is None either way. `_REACH_SLACK` widens the reach by a millionth
so float rounding never drops a face. A query spanning more cells than are
occupied reads every cell. Cell size and slack only decide how much work is
skipped, never a verdict.

**Measured** by replaying every mesh-collision body of randomly sampled
architecture/dungeon NIFs through the full-scan and grid versions, render
repair forced on, comparing `repair_inverted_floors` results with `==`:

| Sample | Bodies | Results differing | CPU full scan -> grid |
|---|---|---|---|
| Oblivion.esm, 150 NIFs | 119 | 0 | 150.6 s -> 18.5 s (8.1x) |
| Morrowind_ob.esm, 150 NIFs (`morro`, `morroblivion`) | 99 | 0 | 26.0 s -> 4.8 s (5.4x) |
| Nehrim.esm, 120 NIFs | 80 | 0 | 161.9 s -> 14.6 s (11.1x) |
| FalloutNV.esm, 120 NIFs | 103 | 0 | 29.5 s -> 6.2 s (4.7x) |

The slowest single body, `leyawiinhouseinteriorupper11.nif`, went from
23.6 s to 1.95 s. `tests/test_collision_winding_oracle.py` checks the grid
against a full scan on random collision/render pairs, including a face
whose reach spans every occupied cell.

### <a id="welding-is-per-group"></a>Welding is scoped PER GROUP

The packed triangle list stores each triangle's corners independently, so
without welding to shared vertex indices no two triangles ever share an edge and
step 1 is a no-op.

Welding is scoped per group (see `shape_tri_groups`). Independent pieces of a
shape frequently touch — a bridge deck resting on its posts, a stair block
against a landing — and welding across that seam would fuse them into one
component, forcing a single orientation on both.

## `bhkPackedNiTriStripsShape` sub-shapes MOVED between formats — load CTD (SOLVED 2026-07-28)
<a id="bhkpackednitristripsshape-sub-shapes-moved-between"></a>
Three crashes in converted Morrowind_ob traced to one mesh, named directly in the crash log's stack strings (`inputFilePath: "data\MESHES\tes4\morro\i\inucaveuplant00.nif"`). Exception was `vmovntdq [rcx+0x40], ymm3` in VCRUNTIME140 (a `memcpy`) writing off the end of a heap page, with `bhkPackedNiTriStripsShape` + `bhkRigidBody` + `BSResource::LooseFileStream` on the stack — i.e. **a crash while reading the NIF, before anything renders**.
- **Root cause — the sub-shape list changed owner between the two NIF versions** (`references/nif 0.10.0.0.xml`):
  - `bhkPackedNiTriStripsShape.Num Sub Shapes` — `until="20.0.0.5"` (Oblivion)
  - `hkPackedNiTriStripsData.Num Sub Shapes` — `since="20.2.0.7"` (Skyrim)

  Our builders wrote the count onto the **shape** (the Oblivion field, not even serialised at Skyrim's 20.2.0.7), so the **data** block shipped `num_sub_shapes = 0` while carrying real geometry. Skyrim sizes its sub-part allocation from that count, then memcpys the vertex/triangle payload into the undersized buffer → access violation on load.
- **Fix**: `_set_packed_sub_shape()` in `asset_convert/collision/collision.py` writes the covering sub-shape to **both** fields (correct at either version). Called from `_packed_from_tris`, `_ni_strips_to_packed`, and the `bhkListShape`-child path.
- **Three independent defects, same symptom** — all had to be fixed:
  1. `_packed_from_tris` / `_ni_strips_to_packed` set only the Oblivion-side count.
  2. `_convert_shape` returned a `bhkPackedNiTriStripsShape` **completely unconverted** (`return shape`) when it appeared as a `bhkListShape` child — no rescale, no sub-shape migration. This is how `crescentblade.nif` and 4 Oblivion.esm meshes were hit; the standalone case never reached it because `_rebuild_mesh_collision` handles that first.
  3. Degenerate hulls (below).
- <a id="degenerate-hulls-mopp-retry"></a>**Degenerate collision hulls crash the MOPP bridge**: the bridge access-violates (`rc 3221225477`) inside "computing two-sided welding" on very small hulls — Havok divides by near-zero edge lengths. Verified by scale sweep on `inucaveuplant00`: ×1 crashes, ×10/×100/×1000 all succeed. The duplicated reversed triangle in that mesh is *not* the trigger (A/B tested — crashes with and without it). **This is not Morroblivion-specific**: vanilla Oblivion `paintbrush01/02/03` (0.034 hu) hit it too.
  - **Fix is a scaled rebuild, not a drop** (`cms_builder.build_cms_collision`): MOPP encodes geometry as `(v - origin) * scale`, so building the bytecode over vertices scaled by `k` and storing `origin/k` with `scale*k` is an **exact** restatement for the original geometry — no approximation, and the CMS chunk data stays at native scale. Retries k=10/100/1000. Verified on paintbrush01: MOPP origin reproduces the source AABB minimum on all 3 axes, decoded CMS AABB matches the source, `walk_mopp` returns 0 errors and its terminal key set equals the CMS key set.
  - **Dropping is now only for sub-viable hulls**: `_MIN_HULL_EXTENT = 0.01` hu (≈0.07 game units, sub-millimetre) — far below the smallest vanilla Skyrim hull (**0.179 hu**, censused from vanilla clutter CMS). Morroblivion's `inucaveuplant00` is 0.0098 hu against a 73.5-game-unit visual mesh (~1000× too small), so its collision is meaningless and the collision object is removed (`collision_object = None`). Counter: `degenerate_hull_drop_count()`. Do **not** raise this to catch things like the paintbrush — that clutter must stay grabbable, and the scaled retry already gives it real MOPP.
- **Vanilla control**: **0 of 17,216** vanilla Skyrim meshes contain `bhkPackedNiTriStripsShape` at all — Skyrim always ships MOPP+CMS. That was read here as "our fallback must at least be structurally valid"; **2026-08-22 corrected it to "never emit it"** — a structurally-valid shape of a type the engine does not support still corrupts the heap on load.
- **Scale of the bug**: 3 meshes in Morrowind_ob, 4 in Oblivion.esm; 0 in Nehrim/SI. After the fix the paintbrushes and `crescentblade` get real MOPP+CMS (collision preserved), the two `inucaveuplant` hulls are dropped, and the only remaining packed shape is `gnarlspawner.nif`'s **`bhkSPCollisionObject` trigger phantom** — a deliberately-preserved type (see the constrained-objects section) that goes through `_convert_shape`, not the rebuilder. It now ships `data.num_sub_shapes = 1`, so it is structurally safe even though it keeps the fallback shape. **SUPERSEDED 2026-08-22:** keeping the fallback shape at all was wrong -- Skyrim never loads that type, and it caused the 2 GB-memcpy heap corruption documented below. `gnarlspawner`'s phantom now carries MOPP+CMS (the `bhkSPCollisionObject` / `bhkSimpleShapePhantom` types are still preserved; only the shape inside changed, geometry exact at 120->120 and 124->124 triangles), and the packed shape is no longer emitted anywhere.
- **Verify**: `python tools/nif/nif_block_scan.py output/<plugin>/meshes --has bhkPackedNiTriStripsShape`; any hit must have `data.num_sub_shapes >= 1` covering all vertices. Note the scanner reads the header block-type *table*, so it flags a file whose table still lists the type — confirm with a block walk before concluding a real shape is present.

<a id="mopp-bridge-job-loop"></a>

## The MOPP bridge job loop (2026-12-14)

**Code:** `asset_convert/collision/mopp_bridge.py` (`LOOP_PATCH`), `core/job_loop.py`.

A bridge launch costs ~20 ms before any work: a trivial `whoami.exe` takes 18.9 ms on
the same machine, the bridge's `--help` 20.0 ms, a one-triangle job 20.8 ms. It is
Windows process creation, not Havok start-up. The source needs the Havok SDK (not
available), so the 32-bit exe (SHA-1 `1419672e…`) is patched instead; a copy goes in
`<data>/temp/moppbridge_loop_<hash>.exe` and each converter process keeps one live.

- The CRT's `call main` at `0x43cb72` calls a cave in the `.text` slack at `0x4620e0`
  (`.text` VirtualSize raised to `0x61200`): it reads frames from stdin (u32 length,
  then `input\0report\0`, at most `0xbc0` bytes, into `.data` slack at `0x47a440`;
  `.data` VirtualSize raised to `0x4000`), calls `main(6, {argv0, --input, in,
  --output, out, --no-stdout}, envp)`, and writes `\n@0\n` or `\n@1\n` to stdout.
  EOF or an oversized frame returns 0. `DYNAMIC_BASE` is cleared so the cave's
  absolute addresses hold. Progress text goes to stderr, so stdout carries only the
  done lines.
- `main` wraps the job in a try/catch and initializes and quits Havok per call; a
  failing job (missing input) answers `@1` and the next job runs normally.

Measured on 75 captured jobs from two Oblivion samples: every report from one looping
process equals the fresh-process report (paths aside); 304 jobs (4 passes plus a
failing job per pass) ran in one process with private memory flat at ~2 MB; 27 ms per
job against 42 ms fresh. Tiny hulls that crash the bridge (see above) end the live
process; the next job starts a new one, and all 75 real jobs still matched when 30
crashing jobs were mixed in. Another thread, a path outside the ANSI code page, or
an unknown build runs one process per job as before.

<a id="mopp-bridge-unavailable"></a>

## A bridge that cannot run stops the conversion (2026-12-26)

**Code:** `asset_convert/collision/mopp_bridge.py` (`BridgeUnavailable`), `core/job_loop.py`
(`JobLoop.run`), `asset_convert/nif/nif_batch.py` (`batch_results`), `convert_pipeline.py` (`main`).

Windows Defender quarantined the patched copy in `<data>/temp` during an Oblivion.esm
build. Every launch failure read as "this hull has no MOPP", so 216 of 5,393 meshes
with mesh collision were written without it and the run still reported 0 errors.

- **A job that fails** (degenerate hull, bridge crash) still returns None: the scaled
  retry and the drop above are unchanged.
- **A patched copy that cannot be written or started** (blocked, quarantined) raises
  `OSError`, and that converter process runs the bundled exe once per job from then on:
  the same MOPP code, only slower. In the build above only the patched copy was
  quarantined.
- **A bundled exe that cannot be started** is tried again after 0.5 s and 2 s, because a
  machine short of handles recovers, then `BridgeUnavailable` ends the run with exit code 1.
- `BridgeUnavailable` is a `BaseException`, as the per-mesh `except Exception` handlers
  (mesh worker, beast variants, SpeedTree trunks, creature parts, hair) exist to carry
  on past one bad mesh, and this is not one.
- The mesh pool cancels its queued meshes, or each would first wait out its own retries.

## Constrained objects: chains, swinging traps, gates, trigger phantoms (2026-07-15)
<a id="constrained-objects-chains-swinging-traps"></a>
Besides the non-T rotation root cause above, the "chains/traps look right but never move when touched/grabbed" cluster had four more independent causes, all in `asset_convert/collision/collision.py`:
1. **Constraint max_friction**: Oblivion ships 3.0 (limited hinge) / 10.0 (ragdoll); in Skyrim that much joint friction locks the joint solid. Vanilla Skyrim prop constraints use **0.01** (desecratedimperial.nif ragdolls, spitpot hinges, tavern signs). Clamp >0.5 → 0.01 in BOTH `_fix_limited_hinge` AND `_fix_ragdoll` (the sign fix originally only covered limited hinge — chains use ragdoll constraints).
2. **Collision-filter layer remap** (`_remap_world_filter`): Oblivion layers 0-18 equal Skyrim's, but 19+ diverge and Oblivion authored world props on ragdoll bone layers (cellchain01 anchor = 42 OL_L_FOOT → Skyrim PATHPICK = raycast-only, NO collision). Body-part layers 33-57 → 10 SKYL_PROPS (vanilla trapmace links' layer); pick layers shift +15; stairs 19→31, char controller 20→30, avoid box 21→34.
3. **Filter flags/part byte + group must be zeroed** on world objects: Oblivion chains ship 0x80|partnum ("Linked Group" bit 7 + biped part); vanilla Skyrim constrained props ship 0 and rely on runtime per-reference group assignment. Biped part numbers only mean anything on layer 8/32/33.
4. **Oblivion MO_SYS_KEYFRAMED (6) is a THREE-WAY split** (this took three in-game test rounds to get right — both simpler rules made things worse):
   - node driven by animation (`_node_is_animated`: sequence controlled-blocks, NiMultiTargetTransformController extra targets, or a transform controller on the node) → Skyrim KEYFRAMED (ms 4, quality 1, collObj 137, node flag |0x80, **mass forced to 0**). Gate leaves (mass=100, no constraints, Open/Close sequences) — treating gates as dynamic made them "fall off their hinges" (they have NO hinge constraints; they swing by animation). **The mass-0 forcing is mandatory**: a keyframed body with non-zero mass is an active simulated island, so physics overwrites the animated transform every step and the object never visibly moves even though the sequence plays normally (vanilla: 11/11 keyframed bodies are mass 0). See "A keyframed body MUST have mass 0" above.
   - mass>0 AND owns a constraint → DYNAMIC. Oblivion marks entire swinging traps keyframed ("Unyielding=1" links) because ITS engine holds traps rigid until the trap script enables havok; Skyrim's trapmace01 ships the same links DYNAMIC (ms 3, quality 4). Keyframing them = trap welded solid.
   - everything else (constrained-island anchors cellchain01/cellChainMiddle mass=100, unyielding props) → STATIC with mass forced to 0. Vanilla chain/noose/trap anchors are ALWAYS static mass-0 bodies (NooseRopePiece01 root, trapmace Base01), NEVER keyframed — a keyframed body with anim flags on a non-animated object flips the engine into the baked path and the whole compound (all its dynamic children included) acts welded solid.
- **Trigger phantoms are SUPPORTED by Skyrim** — do NOT strip `bhkSPCollisionObject`/`bhkSimpleShapePhantom`: vanilla ships 31 under meshes/traps alone (tripwire, pressure plates, bear trap), always collObj flags=129 + layer 12 TRIGGER. Convert the inner shape (×0.1 + material) and keep. Stripping them killed every Oblivion trigger volume (tripwire never fired).
- Vanilla reference meshes: `traps/macetrap/trapmace01.nif` (swinging mace analogue), `traps/tripwire/traptripwire01.nif`, `clutter/woodfires/spitpot*.nif` (hinge), `clutter/deadsoldiers/desecratedimperial.nif` (prop ragdoll constraints).
- Debug tool: `python tools/nif/havok_constraint_dump.py <nif|dir>` prints per-body filter (layer/flags/group), inertia, motion/quality, damping, and full constraint descriptors (pivots/axes/limits/friction) — the scene-tree analyzers hide all of this.

## <a id="swinging-sign-layout"></a>Swinging signs: layer 4 and the joint on the board (2026-12-16)

**Symptom** (TODO "Havok feels off"): hanging shop signs swing a little, then
stay tilted in one position, defying gravity.

**Authored data.** A typical Oblivion hanging sign is laid out like this: the
swinging board is a simulated body (mass > 0, MO_SYS_BOX) on layer 2
OL_ANIM_STATIC, and the fixed mass-0 anchor holds the limited hinge
(entities `[anchor, board]`). Census of `Oblivion - Meshes.bsa` (6,435 NIFs
with a rigid body; one, `creatures/boxtest/skeleton.nif`, does not parse):
63 simulated bodies on layer 2 and 49 joints held by a mass-0 body whose
partner is simulated, in 58 files. They are the 42 `clutter/signs`
signs, the Chorrol signs, `sign02`, `signcopiouscoinpurse`, `signillomeninn`,
`middlebrewersign01`, `targetheavy01`, `chaindoll01/02`,
`hallwaytrackbladetrap02`, `shingleonfire01` and `roothavok02`. Only limited
hinges and ragdoll joints occur. Oblivion (an older Havok version) runs this
layout fine.

**Vanilla Skyrim does it the other way.** Census of vanilla world meshes:
0 of 355 simulated bodies are on layer 2, and 286 of 287 joints are held by
the simulated body. `signwrbanneredmare01` is the reference: the board holds
the hinge (entities `[board, anchor]`, `pivot_a` = 0) and sits on layer 4
SKYL_CLUTTER.

**In game (QASmoke, SkyrimSE 1.7.104).** Four copies of
`signthecountsarms`, each moved with `setpos`:

| Copy | Board layer | Holds the hinge | Board after the move |
|---|---|---|---|
| A (old converter output) | 2 | anchor | left behind, hanging about 45° off vertical, still 4 s later |
| B | 4 | anchor | followed |
| C | 2 | board | followed |
| D (vanilla layout) | 4 | board | followed |

Disabling A removed the stranded board, so it was A's own board. Left alone, a
fresh A swings and settles vertical within about 4.5 s after both a gentle and
a strong push. So the stuck pose comes from the reference being placed or
moved, not from the hinge values.

**Fix.** Both changes, giving vanilla's layout (D):
- `collision.move_simulated_bodies_to_clutter`, run on the converted NIF:
  a simulated body (mass > 0, not keyframed) left on layer 2 goes to layer 4,
  on both filter copies. Keyframed bodies keep layer 2 (see the keyframed
  branch); mass-0 bodies are untouched.
- `collision_constraints.hand_joints_to_moving_body`: a joint held by a mass-0
  body moves to its simulated partner, re-expressed by
  `reverse_constraint_ends` (frames and pivots swap, limits negate). Creature
  skeletons are left out, because `enforce_ragdoll_tree` sets their joint
  order. Kinds `reverse_constraint_ends` cannot handle (ball-and-socket,
  stiff spring, prismatic) stay where they are; Oblivion has none held by a
  mass-0 body, and copy B shows the layer change alone keeps the board
  attached.

**The cup half of the same TODO line needs no change.** An offline replay of
the stock `hkMouseSpringAction::applyAction` (the same code in Oblivion.exe
0x8b8b60 and SkyrimSE 1.7.104 0xb99e20), with Skyrim's grab values (damping
0.5, elasticity 0.2, object damping 0.75, max force 250), gives the same
grab-point lag for the converted cup and vanilla's glazed cup: 9, 18 and 36
units at 250, 500 and 1000 u/s. In game, a vanilla glazed cup and the
converted cup trail a 1200-unit mouse turn the same way: well behind at
224 ms, close at 329 ms, on the crosshair at 435 ms. The drag is Skyrim's own
grab behavior. The converted cup only tumbles more while held (6–11 rad/s
against 0.6–2) because its inertia (Oblivion's authored value × 0.01) differs from the
glazed cup's.

## Activation pick region (HUD rollover "too big" on clutter) — SOLVED 2026-07
<a id="activation-pick-region"></a>
- Skyrim's crosshair activation is a PRECISE raycast against the Havok collision shape (user-verified: vanilla prompts appear only when the cursor is exactly on the mesh; `fActivatePickRadius` INI had no effect). An earlier theory blaming engine INI slop was WRONG.
- Root cause: Oblivion clutter ships ONE bhkConvexVerticesShape hull per object. A convex hull FILLS EVERY CONCAVITY — a goblet's hull fills the waist around the thin stem (collision radius 2.7-3.0 vs visual 1.6), a pitcher's hull fills the entire handle gap (y ±4.7 where the visual handle is ±0.53). AABB comparisons hide this (hull AABB == visual AABB exactly); compare CROSS-SECTIONS at concave features instead. Vanilla authors compound shapes instead (glazedgoblet01 = bhkListShape of cup box + stem box).
- Fix (`_decompose_clutter_hull` in collision.py): dynamic (mass>0) plain-bhkRigidBody single-convex-hull clutter is rebuilt as a bhkListShape of per-piece hulls: recursive binary split of the VISUAL vertices along the axis-aligned cut minimising total hull volume (scipy ConvexHull; accept cut if ≥10% volume gain, depth ≤3 → ≤8 pieces). Each half extends past the first vertex ring on the far side of the cut, or sparse vertex rows leave unfilled collision bands between pieces. Piece planes = scipy hull equations deduped, w = d − radius (vanilla stores planes pushed out by the convex radius). bhkRigidBodyT excluded (shape frame ≠ node frame). Frame sanity check vs the original hull AABB bails out when collision was authored differently from visuals. Result: goblet stem 2.7-3.0 → 1.8-2.4 (tighter than vanilla's box corners), pitcher handle strip y ±0.6.
- **Havok material conversion (was missing entirely)**: Oblivion materials are a 0-31 enum; Skyrim materials are CRC32 hashes (SkyrimHavokMaterial, values in references/nif 0.10.0.0.xml). `_convert_materials()` in collision.py maps them (`_OB_TO_SK_MATERIAL`); unmapped values leave the engine with an unknown material (no impact sounds/decals/stair-walk flag). **PyFFI trap: EnumBase.set_value() only LOGS "invalid enum value" and returns** for values outside its old enum list — must write `item._value` directly. PyFFI instantiates ONE material item per read context (typed OblivionHavokMaterial even when reading Skyrim CRC files — repr shows `<INVALID (...)>`, harmless; read/write via `_get_havok_material`/`set_havok_material`).
- **Inertia scale regression**: collision.py had drifted to `_INERTIA_SCALE = 0.1` with a bogus justification comment ("Havok normalizes by body scale internally"). Correct value is `_HAVOK_SCALE**2 = 0.01` (inertia ∝ mass·length², lengths scale 0.1) — verified: vanilla silverjug01 stores I_x=0.031 = m(3r²+h²)/12 exactly in SI/Havok metres. The 0.1 scale left inertia ~10× too large → sluggish rotation / "too much inertia" feel when grabbing or knocking clutter. (tests/test_asset_convert.py `_INERTIA_SCALE = 0.1` still asserts the old value and needs updating.)
- Note on masses: Oblivion authored masses differ per-item from Skyrim equivalents with no consistent ratio (OB silver pitcher 8.0 vs vanilla silver jug 0.8, but OB ceramic goblet 0.4 ≈ vanilla goblets 0.5-0.8) — masses stay unconverted.
- tes4/tes5_nif_analyzer print `BoundSphere` (NiTriShapeData center/radius) and bhkConvexVerticesShape vertex `extents` for this kind of investigation.

## NIF bhkMultiSphereShape (dead in Skyrim, fixed 2026-07-05)
<a id="nif-bhkmultisphereshape"></a>
- **0 of 17,216 vanilla Skyrim meshes ship bhkMultiSphereShape** (deprecated Havok path). The only Oblivion source that has one is `clutter\magesguild\apparatusalembicnovice.nif`, and shipping it converted CRASHES SSE at cell load (Anvil Mages Guild) with no crash log. Vanilla expresses the same thing as ConvexTransform+Sphere children in a list shape (`clutter\kitchen\woodenladle01.nif`).
- `_expand_multisphere()` in collision.py expands it: each sphere → a `bhkSphereShape` (radius ×0.1) wrapped in a `bhkConvexTransformShape` (identity rotation, sphere center ×0.1 in the 4th column, 4th matrix row all zeros incl. m_44 — matches vanilla). 1 sphere → bare wrapper, N → bhkListShape. `_convert_shape`'s bhkListShape branch now FLATTENS a nested list produced by the expansion (a list shape has no transform of its own so flattening is safe; vanilla never nests list shapes).

## FO3 bhkConvexListShape (no class in Skyrim)
<a id="convex-list-shapes"></a>

**Code:** `collision._convex_list_to_list`, `collision_hulls.list_shape_over` (ported from the ThyMrMan fork, `3f8d112c`)

`bhkConvexListShape` has no RTTI in SkyrimSE 1.6.1170 (its `bhk*Shape` class
names list no such class), and 0 of 17,216 vanilla meshes carry it, so the
engine cannot construct it. A mesh that carries one fails to load, and the game
draws its red missing-model marker in its place. Nothing converted the block,
so it passed through unchanged. The fork counted 51 of Fallout3.esm's 11,148
converted meshes with one, none in FalloutNV.esm: the Overseer's desk
`VRmOverseerDesk01.nif`, the party hat `PartyHatGO.nif`, `VDoor01.nif`,
`OperatingLight01.nif` and the Megaton walkway ramps. It holds a list of convex
shapes, as `bhkListShape` does, so it is rebuilt as one over the same pieces,
keeping its material. The list converter then converts each piece.

`_convert_shape` looks the converter up by class name along the shape's MRO
(`_SHAPE_CONVERTERS`), so a subclass takes its parent's converter as the old
`isinstance` chain did.

## FO3/FNV bhkLiquidAction (corrupts memory in Skyrim)
<a id="liquid-action"></a>

**Code:** `collision_constraints.drop_liquid_action`, called by `collision._convert_rigid_body`

The action makes a small body stick to what it touches and pulls its neighbors in (burning droplets). It sits in the
rigid body's constraint list. Skyrim still has the class, but its `hkLiquidAction` step (0xf28130 on 1.6.1170) only
pushes the body with a stored force: no stick, no neighbors. None of 15,838 vanilla meshes scanned carries one.

A blast with the action crashed the game 2 to 10 seconds later, in unrelated pathing code whose objects had been
zeroed (two dumps: `0x11aba52` and `0xd384d4`). One to three `placeatme` of the Incinerator's explosion were enough;
the same mesh without the action survived 100. So the action is unlinked and the body falls as an ordinary one.
Which engine write does the damage was not traced.

Three converted meshes had one: `effects/nukagrenadeexplosion01.nif` (Fallout 3 and New Vegas) and
`dlc03/effects/dlc03flamerexplosion.nif` (New Vegas), out of 13,544 and 9,037 scanned.

## Constraint descriptor conversion
<a id="constraint-descriptors"></a>

**Code:** `asset_convert/collision/collision_constraints.py`

Oblivion's constraint descriptors are missing fields Skyrim's Havok 2010
layout requires. PyFFI leaves them zero, which ships a degenerate or singular
basis, so each joint kind needs its own derivation.

### <a id="limited-hinge-fix"></a>Limited hinge

1. **`perp_2_axle_in_b_1` does not exist in Oblivion's descriptor.** Left zero
   the sign spawns at a wrong tilt. Derive as `perp_b2 × axle_b`, normalized.
   Vanilla Skyrim stores `w=-1` on both `perp_2_axle_in_a_1` and
   `perp_2_axle_in_b_1`.
2. **Clamp `max_friction`.** Oblivion stores 3.0; Skyrim signs use 0.01. At
   3.0 the hinge has enough rotational friction to lock the sign at any angle
   against gravity, so it stops at a wrong tilt instead of swinging back to
   vertical.

### <a id="ragdoll-descriptor-fix"></a>Ragdoll descriptor

In the Havok 2010 layout twist / plane / motor are the three columns of an
orthonormal basis — **motor = twist × plane** (verified on vanilla
`desecratedimperial.nif`: twist=(1,0,0), plane=(0,1,0), motor=(0,0,1)).
Oblivion's layout has no motor fields at all.

`max_friction`: Oblivion chain and trap ragdoll constraints store 10.0, at
which the joint locks solid — chains and swinging traps LOOK fine but never
move when touched. Vanilla Skyrim prop ragdoll constraints use 0.01, the same
value the limited-hinge clamp uses.

`friction_target` selects the contract: **0.01 for props, 0.0 for creature
blend joints** — vanilla creature skeleton.nifs are 89/89 constraints at
exactly 0.0 (dog / wolf / sabrecat / skeever census 2026-08-08), matching
their skeleton.hkx ragdolls. Earlier code exempted creature joints from the
clamp entirely on the false premise that "the vanilla creature census mixes
10.0/0.5/0.01"; carrying Oblivion's 10.0 through is what stopped corpses
falling over.

### <a id="hinge-descriptor-fix"></a>Plain hinge

Oblivion stores only `pivot_a`, `perp_a1`, `perp_a2`, `pivot_b`, `axle_b`.
Skyrim also needs `axle_a` and `perp_2_axle_in_b_1/2`; left zero the hinge
axis is degenerate. Frame convention (per nif.xml) is `perp2 = axle × perp1`,
so `axle_a = perp_a1 × perp_a2`. For the B side only `axle_b` is known, and
any orthonormal complement works because a plain hinge has no angle limits —
build `perp_b1` by Gram-Schmidt from `perp_a1`, then
`perp_b2 = axle_b × perp_b1`. When `perp_a1` is parallel to `axle_b`, fall
back to whichever world axis is not.

### <a id="plain-hinge-promotion"></a>Plain hinges are ILLEGAL in a ragdoll — promote to limited hinge

A `bhkHingeConstraint` on a ragdoll body crashes SSE at actor Load3D
(2026-09-07, the FalloutNV sentry turret). Read out of the GOG/AE exe:
the ragdoll attach (id 63792) calls `hkpConstraintUtils::convertToPowered`
(id 62885, `0xb04e80`), which dispatches on the constraint data's `getType()`
and accepts **only type 2 (limited hinge) and type 7 (ragdoll)** — the
`0xb04ebb`/`0xb04ec4` compares. Every other type takes the error path, which
emits

    Cannot convert constraint "<name>" to a powered constraint.
    Only limited hinges and ragdoll constraints can be powered.
    Constraint\Bilateral\hkpConstraintUtils.cpp

and returns **NULL** (`0xb04faa xor eax,eax`). The caller stores that in `rdi`
(`0xb34443`) and immediately calls `hkReferencedObject::removeReference`
(id 57011) on it **unguarded** at `0xb34459`, so `rcx = 0` and the crash lands
on `cmp word ptr [rcx+8], 0` — id `57011+0x6`, returning to `63792+0x4EE`.
Note the sibling call at `0xb344ea` guards the same call with `test rbx,rbx`;
this one does not.

The crash is therefore about the joint's TYPE, not its geometry (the turret's
hinge has fully populated axes and pivots) and not the tree order (its tree is
a clean chain: 4 bodies, bare root, each joint to the previous body).

**Census.** 50 vanilla actor skeletons carry 853 ragdoll constraints: 453
`bhkRagdollConstraint` + 400 `bhkLimitedHingeConstraint` and **zero** plain
hinges. Skyrim never ships one in a ragdoll. Ours had 3 of 5,006 across 296
rigs, all FalloutNV: `sentryturret`, `minisentryturret`, `zaxeye`.

**Fix** (`promote_plain_hinge`, applied from `_chosen_joints` so it runs on
exactly the joints the shared `plan_ragdoll_tree` keeps): rewrite the block as
a `bhkLimitedHingeConstraint` with limits ±pi. The seven frame vectors are
common to both descriptors, so it is a field copy; `_fix_limited_hinge` then
derives the B-side perpendicular as for any other limited hinge. ±pi is a full
circle, which is the free rotation a plain hinge means — the joint binds only
at the wrap point, which a corpse never reaches under the motor.

The hkx side already did this implicitly: `_joint_info` has no `plain_hinge`
branch, so a plain hinge fell through to the `else` and got ±pi limits inside
an `hkpLimitedHingeConstraintData`. That made the two files disagree on the
joint's type while the ENGINE USES THE NIF's copy (it overwrites hkx
`constraint[i-1]` with NIF `B[j-1]`), so the well-formed hkx constraint was
discarded and the illegal NIF one converted. `plain_hinge` is now deleted as a
kind: a plain hinge classifies as `hinge` everywhere, with the limits carried
in the descriptor.

### <a id="prismatic-descriptor-fix"></a>Prismatic

Oblivion stores `pivot_a`, `pivot_b`, `sliding_b`, `plane_b` and a rotation;
Skyrim also wants `sliding_a` / `plane_a`, the same axes in body A's frame.
Without the body world transforms at this point we copy the B-frame axes —
constrained prop pairs sit at near-identity relative rotation in practice.
Sliding distances are lengths, so they scale by 0.1.

**Vanilla Skyrim ships zero `bhkPrismaticConstraint` meshes**, so this path is
inherently untested by Bethesda.

### <a id="malleable-demotion"></a>Malleable demotion

A `bhkMalleableConstraint` wraps an inner descriptor of any type. Skyrim
expects the plain block, so each is replaced by a constraint of its inner
type, and every rigid body's `constraints` array is repointed at the
replacement. The `bhkConstraint` header's entities and priority come from the
OUTER block — the SubConstraint's own entity list is "usually NONE".

### <a id="enforce-ragdoll-tree"></a>Rebuilding the NIF constraint tree

`enforce_ragdoll_tree` rewrites every creature ragdoll body's constraint list
to exactly the joint `hkx_ragdoll.plan_ragdoll_tree` chose — the tree the
skeleton.hkx ships — so the NIF satisfies the engine's ragdoll-attach
contract. The contract, and the 2026-08-28 alit crash it explains, are
documented on `plan_ragdoll_tree`.

Per body:

- **The chosen authored joint is kept and every other one dropped.** The
  mudcrab ships bodies carrying 2, which shifts every later slot the engine
  indexes.
- **A joint authored on the parent's side moves to the child**, with its ends
  exchanged. The landdreugh's first body is constrained to a LATER body.
- **An unconstrained body gets the synthetic vanilla rock joint** to its
  nearest body-carrying ancestor. This is the 2026-08-08 "corpse never falls
  over" fix: an unconstrained `bhkRigidBody` is not in the ragdoll's
  constraint island, so the chain through it cannot collapse. Vanilla ships
  exactly bodies−1 constraints (dog 22/21, wolf 22/21, sabrecat 28/27,
  skeever 21/20); stormatronach, mehrunesdagon, shambles and skeleton were
  the incomplete rigs.

Markers are stripped before collision conversion, while values are still in
source units, so `enforce_ragdoll_tree` passes `exclude_markers=False`: every
body left is real, and the converted mass/radius would fool the source-unit
predicate (azura's static bodies convert to mass 0).

A synthesized joint registers on the CHILD body — the Havok convention is that
the constrained body is entity A — as well as in the block list.

### <a id="creature-blend-body-contract"></a>Creature blend bodies are not props

Creature-skeleton blend bodies follow the vanilla CREATURE contract, not the
prop one: the broadphase byte stays 0, not the dynamic-prop 10, and
`max_friction` is FORCED to 0.

An older comment claimed "vanilla skeleton.nif joints mix 10.0/0.5/0.01 so
keep the authored value". That is measurably wrong: a census of the vanilla
dog / wolf / sabrecat / skeever creature skeleton.nifs is **89/89 constraints
at exactly 0.000000**, matching their skeleton.hkx ragdolls.

### <a id="synthesized-ragdoll-joints"></a>Synthesized joints

An orphan body — one no constraint reaches — gets a synthesized
`bhkRagdollConstraint` to its parent, on the vanilla atronach rock-joint
template shared with `hkx_ragdoll`: cone 50°, plane ±90°, twist ±5°,
friction 0. Pivots sit at the child body's own center expressed in each body's
local space (both `center` fields are already in Skyrim Havok units by then).
Frames are axis-aligned — twist = X, plane = Y, motor = Z — the orthonormal
basis the 2010 layout requires, since a zero motor ships a singular basis.

Dismemberment on death is not a body-part-data flag: a census of all 35 vanilla
Skyrim BPTD records finds ZERO with BPND `Severable` (byte 4 bit 0) or
`Explodable` (bit 3) set (the Draugr head's `0x32` is IK Data / Is Head /
Headtracking with a 50 degree tracking angle). Oblivion drops a constraint-less
`bhkRigidBody` as an independent body on death (how its skeleton sheds a head);
Skyrim needs a connected constraint island or the body never collapses, which is
why every orphan gets the joint above. Havok units are 0.1 of game units while node
`translation` is not scaled, so any pivot mapped between body frames after
`convert_all_collisions` mixes the two spaces (an unscaled mapping shipped
`pivot_b` 240x too large). Check a synthesized joint in WORLD space: `pivot_a`
through the child node's world transform and `pivot_b` through the parent's must
coincide; authored joints show large apparent errors under the same check and
must not be "fixed". A `bhkBreakableConstraint` wrapper (threshold 25.0) and a
nearest-body re-anchor of over-long joints were tried; the re-anchor gave no
in-game gain and crashed the goblin and grummite builds (`BrokenProcessPool`), and
neither exists in the tree now.

## <a id="nested-and-multiple-collision"></a>Nested and multiple collision

**Code:** `asset_convert/collision/collision.py` (`collision_owner`,
`hoist_collision`), `asset_convert/nif/nif_converter.py`
(`_hoist_root_collision`), `asset_convert/collision/collision_falloutnv.py`
(`merge_static_parts`)

Skyrim reads the `bhkCollisionObject` on the root BSFadeNode. Oblivion and
FO3/FNV meshes hang collision off child NiNodes, sometimes several and
sometimes several levels down. `hoist_collision()` moves ONE of them, the
first `collision_owner()` finds depth-first, onto the root; any others stay
on their own nodes. For an FO3/FNV source, `merge_static_parts()` runs first
and, when every collision part is a fixed packed body, merges them all into
one root body instead.

<a id="every-collision-owner"></a>**The animation gate checks the node the
hoist will move.** `_hoist_root_collision` skips the hoist when that node is
moved by animation, so a swinging part keeps its collision on the node its
animation drives. The gate used to run its own search, reverse depth-first,
while the hoist searched forward. Where the two met different owners the gate
approved a still frame and the hoist then moved the moving leaf's collision
onto the static root: the leaf swung open and its collision stayed shut.
Census of every exported mesh with two or more collision owners, one of them
animated (unconstrained): the hoist took an animated owner past a still check
in 14 Oblivion meshes (the five `ruininteriors/doors` gates, `rfswitch01`,
`arfloorsmasher01`, `obturretbig01`, `obminetrap01`, the siege crawler
activator, the Kvatch `postsmash01`/`woodpilecrumble01`, `blackwoodpump02`, a
citadel ground plate), 12 Nehrim and 22 FalloutNV (`nv_fencepickburntgate01`,
the vault sliding doors, office doors, `junkdoor`, `vendortrunk01`). Both now
call `collision_owner()`. The reverse case also changes: 17 Oblivion, 10
Nehrim and 14 FalloutNV meshes (torture cages, display cases, door frames,
fridges) where the old gate hit a moving part first and skipped the whole mesh
now hoist their first, still part, as the 40 Oblivion meshes whose two searches
already agreed on a still part always did.

<a id="nested-owner-transform"></a>**A nested owner carries its whole
transform relative to the root** (`_frame_in_root`). The hoist baked only the
owner's own local transform, so an owner under a moved parent lost that
parent's offset. `ctorturecage01`'s wall sits on `wall02` (z -296.7) under
`chain01` (z -798.1): hoisted, its collision landed 798 units above the cage.
`arwelkydcage01`'s cage collision sat at z -93..1 while the cage hangs at
-522..-428. A direct child is still baked from its own node, so its output is
byte-identical; only a nested owner under a moved ancestor changes. Census:
30 Oblivion, 33 Nehrim and 19 FalloutNV meshes have one; the animated ones
and creature skeletons never reach the hoist.

**The extractor applies a body's own transform** (`collision_extract._body_transform`).
It placed a body by its node chain only, on the assumption that conversion
folds every `bhkRigidBodyT` into the shape. That holds for CMS, which
`_bake_body_transform_into_tris` folds and demotes to a plain body, but not
for convex hulls and primitives, which keep the transform on the body. So
every hoisted non-CMS body with an offset reached the navmesh at its owner's
origin: the hoisted cage wall extracted at z -6..222 while the converted file
holds it at -1100..-873. The body transform now applies before the node
chain; a CMS body carries none, so its extraction is unchanged. The fix bumped
`COLLISION_SCHEMA_VERSION` to 7 (`TESCOL10`).

## <a id="collision-extraction-scale"></a>Collision extraction scale

**Code:** `asset_convert/collision/collision_extract.py`

`extract_nif_collision()` runs on CONVERTED meshes, where every shape already
sits in the same units: `collision.py` multiplies primitive vertices, box
half-extents, sphere/capsule radii and `bhkConvexTransformShape` translation
columns by `_HAVOK_SCALE` (0.1) on write, and `decode_cms()` returns havok
units divided by 7. Both therefore reach game units through the same factor,
`70.0` (7 game-per-havok / 0.1), so `CMS_TO_GAME == PRIM_TO_GAME`.

`PRIM_TO_GAME` was previously `10.0`. Against converted output that
extracted every primitive shape exactly 7x too small, so navmesh generation
saw a collision body far inside the render geometry and walked straight
through it. Measured on `furniture/middleclass/middletable02.nif`
(`bhkListShape` of a box plus two convex hulls): render geometry spans
+/-57 units, extracted collision spanned +/-8.11, a collision/geometry size
ratio of 0.141 on x, 0.146 on y, 0.143 on z. The three sibling tables
(`middletable05/06/08`), which convert to `bhkCompressedMeshShape` and so take
the CMS path, measured 0.997-1.010 on the same test and were never affected.
2,327 meshes under `output/Oblivion.esm/meshes/tes4` carry a primitive
collision shape and were all extracted undersized.

**An unconverted TES4 NIF** (OBRConversion reads the mod's own meshes) passes
`havok_to_game=TES4_HAVOK_TO_GAME` (7.0): its primitives, `bhkRigidBodyT` and
transform-shape translations and `hkPackedNiTriStripsData` vertices are plain havok
units, while `bhkNiTriStripsShape`'s `NiTriStripsData` is already in game units.
Measured as collision/render extent per axis on Nehrim's meshes:
`rocks/colovianhighlands/chrock050.nif` (packed strips) 0.94/0.96/0.99,
`architecture/farmhouse/farmhouseconstruction05.nif` (packed) 1.00/0.90/0.89,
`furniture/middleclass/middletable02.nif` (box + convex) 1.04/0.97/1.00,
`furniture/lowerclass/lowerclassbench01.nif` 1.00/0.99/1.01. The converted NIFs this pipeline reads never hold those two shapes
(conversion rebuilds them as MOPP + `bhkCompressedMeshShape`), so the default path is unchanged.

<a id="body-placement"></a>**A rigid body is placed at its OWNING NODE's world transform** (`collision_from_data`, `_body_placements`). The extractor read every `bhkRigidBody` out of `data.blocks` and emitted its triangles in the body's own frame, on the stated assumption that conversion moves collision to the root node. That holds for most meshes but not all: `tes4/dungeons/chargen/prisonsecretwall01.nif` keeps its two boxes on the child nodes `bed` (translation 12.8, 170.0, -125.8) and `wall` (-61.6, 214.7, -64.0), so both were emitted ~200u from where they belong -- a phantom 171x94x227u box at the mesh origin that the navmesh then built against, while IN GAME the collision sits correctly because the engine honours the node chain. The walk accumulates rotation, uniform scale and translation per node and records a placer only for a chain that is not the identity, so the common root-mounted body pays nothing. The shape's own transform is already baked in by `_primitive_tris` / `decode_cms` and is not re-applied.

<a id="transparent-layer"></a>**Layer 3 (OL_TRANSPARENT) is invisible collision and blocks actors** (`_PATHING_LAYERS`). The extractor drops a body whose layer is not on that whitelist, and layer 3 was left off along with clutter, biped and trigger. But transparent is the layer Oblivion's invisible walls and walkways are authored on: `dungeons/misc/collisionbox01.nif` (STAT `CollisionBox01`) is a single `bhkBoxShape` on layer 3, and in Nehrim's `SchattenrufMinePart02` a long pathgrid edge runs over placed `CollisionBox01` references. With the layer dropped the box extracted to nothing and the navmesh never saw the floor the pathgrid was authored on. It is now whitelisted and the box yields 4 walkable + 8 blocking triangles. The conversion keeps the layer (Skyrim's layer 3 is also L_TRANSPARENT), so the converted mesh reads the same. The fix bumped `COLLISION_SCHEMA_VERSION` to 6 (`TESCOL09`); `tools/navmesh/rescan_mesh_caches.py` refreshes existing caches without an import.

## <a id="keyless-transform-stubs"></a>Keyless transform stubs must not count as animation

**Code:** `asset_convert/collision/collision_anim.py` (`node_transform_is_animated`)

Oblivion's exporter writes a `NiTransformController` entry into the `Idle`
sequence for the root and `NonAccum` node of nearly every mesh, whether or not
the node ever moves. On a static the entry's `NiTransformInterpolator` has
`data = None` -- no rotation, translation or scale keys at all -- so it only
restates the node's fixed base transform.

`_hoist_root_collision` skipped any mesh whose root owned a
`NiControllerManager`, which those stubs guarantee. The collision then stayed
on the child `NonAccum` node instead of moving to the root, where Skyrim
expects a static's `bhkCollisionObject` (vanilla `candlehornfloor01.nif` puts
it on the root `BSFadeNode`).

Measured over 500 source NIFs that keep collision on a child node: 13 carry
REAL transform keys (a correct skip), 6 are keyless stubs (a wrong skip), and
28 have no transform entry at all. In converted output, 21 of 400 meshes
(5%) kept collision on a child while their body was not keyframed.

`ctrapswingmacelong01.nif` is the case that proves the test must be the KEYS
and not the entry: its transform interpolators are keyless stubs too, because
the mace swings on a `bhkRagdollConstraint` rather than an animation. It stays
unhoisted through the separate `has_constraints` gate, not this one.

This was found while chasing the Bosmora Temple doorway CTD but did NOT cause
it; the cause is [float32-collinear triangles](#float32-collinear-triangles).

## <a id="animated-ancestor"></a>A body rides the clip that moves any node above it

**Code:** `asset_convert/collision/collision_anim.py` (`moving_ancestor`, `node_moves_with_clip`),
`collision._node_is_animated`, `nif_converter._hoist_root_collision`

A body sits in the world at its node's WORLD transform, so a clip that moves a
parent carries every collision object below it, in the source game and in Skyrim
(a keyframed body follows its node each frame). Both tests asked only whether the
owner node ITSELF had keys: the hoist moved such a body onto the static root, and
the motion-system rule turned its keyframed body static.

FO3's sliding utility door (`dungeons/utility/rooms/utldoor01.nif`) hangs a
128 x 14 x 189 slab across the doorway on `UtlDoor01@#1`, a child of
`IKTrainMain`, which the `Open` sequence drops 181.6 units below the floor. Hoisted
onto the root, the slab stayed in the open doorway: Doctor Li walked into it at
the Taft Tunnel door (MQ05) for minutes, and disabling the door freed her. Now the
slab stays on `UtlDoor01@#1` as a keyframed body (flags 137, motion 4, like the
panels; vanilla `farmhousejaildoor01` / `orcdoor01` keep a keyframed CMS on a child
node the same way). In game (fo3 full_j) Li walked through to Garza.

An ancestor counts only when its keys really move it (`clip_moves_node`), so
[keyless stubs](#keyless-transform-stubs) on `NonAccum` still do not. Census over
every source NIF (temp/fo3_end/anim_ancestor_census.py): FO3 8 meshes change, FNV 13,
Oblivion 25, Nehrim 32, each a body under a moving parent (doors, gates,
drawbridges, torture cages, traps, Rivet City's bridge, the Liberty Prime elevator).

## <a id="float32-collinear-triangles"></a>A triangle collinear at float32 precision crashes the crosshair pick

**Code:** `asset_convert/collision/cms_builder.py` (`float32_collinear`, called from `_quantize_bucket` and `_add_big_tris`)

Havok's closest-point-on-triangle (`hkpCollideTriangleUtil`, cache setup at
1.6.1170 RVA `0xc79720`) computes `det = |Q|^2 |R|^2 - (Q.R)^2` in float32 and
stores `1/det` with no guard. For `inumhudoorjambu02.nif` shape key
`0x00040054` -- vertices (-0.7607, 0.1783, 0.0004), (-1.4857, 0.1783, -1.8286),
(-0.5627, 0.1783, 0.5014), a 2.5 hu sliver 0.0004 hu tall -- the exact det is
+1.17e-6 but the float32 replay gives **-1.9e-6**, so `1/det = -524288` and the
engine sees the triangle inside out. Every one of the six crash logs carries
that key at `+0x38` (`shapeKeyB`) of both garbage collector entries:
`0x40054 = (chunk 0 + 1) << 18 | index offset 84`.

Census, float32 det at all three corners: vanilla
`references/Skyrim Meshes/meshes/architecture` **0 of 174,261** triangles (439
meshes) are non-positive; converted `Morrowind_ob.esm/.../morro/i` had 7 of
302,423. Thinness alone is NOT the invariant -- vanilla ships 13 triangles with
altitude under the 0.001 hu CMS quantum (`hhlgbaylangle` 0.000433) and all of
them keep a positive float32 det.

The builder drops such a triangle where it already drops ones collapsed by
quantization, testing the vertices as the engine decodes them. The hole is
narrower than the 0.005 hu shell radius.

The determinant test alone misses an exactly collinear triangle: Redguard's
`island\jfrbook.nif` (J'ffer's counter book) kept chunk 0 triangle 97, three
vertices on one vertical line at (1.0289, 1.9860), whose float32 replay rounds
the determinant to a small POSITIVE value at all three corners, while the edge
cross product is exactly (0, 0, 0). A linear cast against it returns a NaN
contact (dump 2026-12-15: key `0x40123`, position and normal NaN, distance NaN
among 27 sane hits), the hit sort's pivot landed on it and the scan ran
79,000 elements below the array: the same `+0x7D4C4B` crash, each time the
crosshair came to rest on the book (3 of 3 runs that turned the camera onto it,
0 of 2 that did not). `float32_collinear` therefore also drops a triangle whose
float32 edge cross product is zero. Redguard: 44 shipped meshes were rebuilt;
afterwards no chunk triangle of any Redguard mesh fails the test. Oblivion's
output before the fix: 12 such triangles in 3 of 11,495 meshes
(`leyawiinroominterior01`/`02`, `weaponrackwide01`).

Verified on Oblivion (2026-12-15, headless instance, BravilFightersGuild, player
at 340,-150, view turned down onto the shipped `weaponrackwide01`'s end corner):
the game crashed at `+0x7D4C4B` 2 of 2 times; the dump's two NaN hits were shape
key `0x40282` (triangle 642/3 = 214, one of the 8) on a compressed mesh whose
bounds are the rack's plus the 0.005 shell. The rack rebuilt with this test
(412 triangles, the shipped 420 less exactly those 8), loaded loose, survived
the same view and a sweep of the pitch over 40 to 70 degrees.

**A margin, not a replay (2026-12-23).** Replaying the engine's float32 steps for one rounding order let slivers
through. Nehrim's `treewhitepinefree.nif` key `0x8064b` is 1.66 hu long and one 0.001 quantum wide (sin^2 1.2e-7);
its replayed determinant is positive at all three corners, two rounding steps above 0, yet the dump of a silent game
exit (`+0x7D4C4B`, test run mc151) holds a NaN hit with that key. `float32_collinear` now drops every triangle with a
corner whose exact sin^2 is at most 1e-6, the relative rounding noise of the determinant. The solid trees
([which trees are solid](asset_convert_speedtree.md#which-trees-are-solid)) are where these are common: 137 of
Nehrim's 152 solid trees and 90 of Oblivion's 142 had some, against 127 of Nehrim's 5,791 other collision meshes.
In game (MQ13's way to the camp, tree `001EC6E6`) the old tree closed the game in 4 of 4 sweeps of the view, before
the 357th look; the rebuilt one ran all 6,273.

### How the bad triangle becomes a crash

The crosshair pick (`CrosshairPickData::Pick`, 1.6.1170 RVA `0x402c60`) sweeps
a phantom with `hkpWorld::linearCast` (string `TtworldLinCast`
at 1.6.659 RVA `0xab20dc`), which fills an `hkpAllCdPointTempCollector`, then sorts
the hits with a recursive introsort (`0x77a790`, entered via `sort(hkArray&)`
at `0xe42610`). Elements are `0x40` bytes and the sort key is the float at
`+0x1C`. The partition loop at `0x77a831` scans downward with `comiss` + `jb`
and no bound check, and `comiss` sets CF=1 for unordered operands -- so a NaN
PIVOT makes `jb` always taken and the scan runs off the array. A NaN merely
present in the data terminates normally; only the pivot is fatal.

Measured from `crash-2026-09-20-21-07-16.log`: `R13 = 2` (3 elements), array
base `R15 = RSP+0x750`. Element 2 is a real hit (position 63.75, 62.46,
227.39; normal -0.999978, 0.00667, 0.00333; key 0.5656), while elements 0 and
1 hold `0xFFFFFFFF` geometry with live heap pointers at `+0x20`/`+0x30`. The
midpoint `(0+2)>>1 = 1` is therefore the NaN element, and
`R15 + 0x1C + (-16080 * 0x40)` lands exactly on the faulting address `RCX`.
Windows reports `EXCEPTION_STACK_OVERFLOW` because the underrun walks about
1 MB below `RSP` into the stack guard page.

## <a id="keyframed-velocity-caps"></a>Keyframed doors need the UNLIMITED velocity cap

**Code:** `asset_convert/collision/collision.py` (keyframed branch of `_convert_collision`)

A keyframed body is moved by the engine, not the solver, so vanilla removes the
solver's velocity ceiling on it: `max_linear_velocity` and
`max_angular_velocity` are both `1000002.0`.

Census of `references/Skyrim Meshes/meshes` (2000 NIFs, 78 keyframed bodies):
every one of the 37 CLAMPED bodies (104.4 / 31.57) is a `bhkCapsuleShape` in a
`skeleton.nif` -- an actor ragdoll bone. Every non-skeleton keyframed body --
`wrcastledoor01`, `shouseintdoor01`, `ruinsmediumdoor01`, `dweptndoor01`,
`riftenrwdoorspecial01`, `spatiogate01`, `rtmercerramp01`,
`trapstonepressureplate01` and the rest -- uses `1000002.0`. There is no
vanilla door with 104.4.

Our keyframed branch wrote the ragdoll pair onto everything, so 0 of the
converted doors carried the unlimited cap: `inumhudooru02`, `inuciudooru01`,
`exusudoorudouble`, `inumhujaildooru01` and ~30 more all shipped 104.4.

The skeleton case is handled separately in `_convert_blend_collision`, which is
why the door branch can take the unlimited pair unconditionally.

## <a id="stairs-material"></a>Stepped stairs need the stairs material on their treads

**Code:** `asset_convert/collision/collision_stairs.py`, `_shape_tri_soup` / `cms_builder.build_cms_collision` (per-triangle materials)

**Symptom:** Oblivion stairs, and Morroblivion's stepped stairs, are not smoothly
walkable by the player or NPCs; Morrowind.esm stairs are.

**Mechanism.** A Skyrim MATT record has a `Stair Material` flag (FNAM bit 0).
The CK wiki: it "allows proper IK movement when walking up or down stair
collision. (Note: Failing to do this will result in stuttering)". The CK names
the lookup `bhkUtilFunctions::GetMaterialIsStairs()`. Oblivion's own character
controller climbed steps without any marker, so its authors never set one.

**Vanilla does one of two things** (census of the 75 `*stair*` NIFs under
`references/Skyrim Meshes/meshes/architecture`):

- stepped collision with a stairs material on the treads (`hhstairs01`: 24u
  rises, all StairsStone; `walkwaystairs*`, `rtcanalsstairs01`,
  `whintstairs01`). Stairs material sits on 6.95M u² of flat treads.
- a ramp with a plain material (`sovintstairsmain01/02`, `wrcastlestairs01`,
  `wrpondstairs01/02`).

Stairs material on a ramp is also legal: `mrkdocksideplatforms03stairs` is a 40°
StairsStone ramp. Do not strip it.

**What we shipped.**

- Oblivion: **150 of 155** `*stair*` NIFs carry no stairs material and no
  OL_STAIRS layer, and their collision is stepped (`castlestairs01`: 12-13u
  rises, HAV_MAT_STONE). Stepped + plain = the stutter.
- Morroblivion: 27 of 78 `*stair*` NIFs are stepped, 19 of those with no stairs
  material (`exutustair*`, `exuimpuwallustairs*`, `inudaeuhallulstair*`). Their
  Morrowind.esm originals (`ex_t_stair_01`, `ex_imp_wall_stairs_01`,
  `in_dae_hall_l_stairs_01`) are RAMPS, which is why Morrowind.esm works. The
  Morroblivion ramps are the same ramps and material as Morrowind's.
- Every packed shape lost its per-sub-shape materials: `_shape_tri_soup` took
  `sub_shapes[0]` for the whole shape and the CMS held one material
  (`inucustairuplainutallu01`: source parts 24/9/0/12 all shipped StairsWood).

**Fix.** Triangles keep their own sub-shape's material (the CMS carries one
chunk material per distinct value, and a chunk or big tri indexes it, as
vanilla does: `wrjorvaskr01` big tris index 0 of [Wood, StairsStone]).
`cms_builder.build_cms_collision` then runs `stairs_materials`, so every static
CMS the converter writes (TES4 mesh collision, Morrowind render-geometry
collision, SpeedTree) gets it. It switches the treads of every stepped flight
to the stairs variant of their material, using TES4's own enum pairing
(i → i + 15):

- a tread is up-facing triangles tilted < 10°, joined when they touch and sit
  < 4u apart in height (a nosing lip, a rug);
- two treads are one step apart when they rise 4-48u (Morroblivion's
  `exutustairu01` rises 31-44u), sit no farther apart horizontally than 8u plus
  the rise (a riser at 45° or steeper: `exutustairu90ulushort`'s chamfered
  risers leave 28-32u between 32u steps), and share at most half
  the smaller tread's footprint. Overlap is summed per TREAD, not per
  triangle: a shelf board is a quad split on its diagonal, and the halves of
  two stacked boards touch along it without overlapping;
- a flight needs at least two inner treads (a step both below and above), so
  a bed's mattress-pillow-headboard (one inner) is not one;
- only treads up to twice the flight's median inner tread are tagged, which
  leaves a room floor or a wide landing at a flight's foot or head plain;
- the RISERS are tagged too: every non-level face whose height lies within
  one step of the flight (± 4u), within 8u of one of its treads and within
  8u plus the rise of the other (a chamfered step's riser sits a rise from
  the lower tread). The steps onto the floor above and below count. Vanilla
  does the same: on the 43 vanilla stair NIFs with stairs treads, short
  (≤ 40u) vertical faces carry 3.17M u² of stairs material against 1.63M
  plain, and pure stair pieces (`hhstairs01`, `whintstairs01`,
  `rttempleplazastairs01`, `skyhaventmpextplatstairmid01`) have no plain
  riser at all. Tagging treads alone made `anvilhousemcinterior02`'s lower
  flight easier but the player still caught on the steps in-game; tagging the
  risers as well cured it (confirmed in-game).
- the two ENDS of a flight are tagged too. Tagging only what lies between two
  treads of one mesh left the first and last step hard to climb, worst for
  NPCs (fixed, confirmed in-game):
  - the first riser climbs from a floor another mesh owns, so no step band
    covered it (`arstairs01` -1→19, `stackstairsmid01` -63→-52,
    `bravilintstair01` -111→-91). Faces up to 48u below any tread and within
    8u of it are now tagged. Vanilla pure stair pieces tag the same faces
    (`whintstairs01`, `rifrmsmsecondfloorstair01`: floor→first tread riser is
    stairs);
  - the landing above the top tread is left plain by the twice-the-median
    rule, so the edge a climber steps over last was plain. Landing triangles
    within 8u plus the rise of the top tread are now tagged. Vanilla puts a
    stairs strip on the landing edge (`rtdockstairsturn01`: ~2,350u² of
    stairs on otherwise plain landings) or tags the whole landing
    (`whintstairs01`, 27,525u²). Tagging is per triangle, so a landing made of
    a few big triangles is tagged whole (`stackstairsmid01`: 162,452u²).

  Why a plain face there matters: the CK's `bhkCharacterController::IsStep`
  returns true at once when the contacted triangle's material is stairs, and
  otherwise falls back to its raycast step test, the path that stutters.

<a id="first-step-off-the-floor"></a>**The first step off the floor counts.**
A tread whose step below is the floor the mesh stands on (z 0, owned by
another mesh) used to have no step below in the flight count, so a two-step
piece (floor, one tread, a landing) was never a flight. Oblivion's
`sewerRoomWallMid02` is exactly that: two 14.7u risers into a tunnel, all
plain stone. In the Waterworks (ImperialSewersElvenGardens03) Baurus walked
into the first riser and stood there for good (5 of 9 runs of
mq05_sewer_plan); live, his controller reported flat support and a full
walking velocity into the riser; given a 70u run-up he climbed it. Vanilla
tags such steps: Ratway's `riftenrwroombstairs01` treads and risers are
StairsStone.

`_grounded` now gives a tread that step when a near-vertical face runs from
z 0 up to it and its rise off the floor matches the next step up (± 4u).
Such a flight needs only one inner tread and takes its size limit from its
smallest inner tread, so a wide landing stays plain; a flight that already
qualified keeps its old limit. Its tread must be at least 256u²: real ones
are 645u² and up, a statue's ledges (`minotaurhead01`) 3-30u².
The rise test is what keeps beds out: `middlesinglebed01`'s mattress is 37u
off the floor but 7u below its pillow. Census of all 10,126 Oblivion meshes
(temp/grounded_census.py): 37 change, none loses a tag -- the Ayleid hall kit
(`arwhall*`, `arrm*`: side strips 10u off the floor, the raised centre 14u
higher), castle transitions, `kvatchinthallwayentrya`, two Cheydinhal
interiors, the SE10 aqueduct pieces, `sewerroomwallmid02`.

Measured on converted output: every flight in `castlestairs01`,
`bravilintstair01`, `stackstairsmid01`, `kvatchspiralstair01`, `arstairs01`,
`exutustairu01`, `exuimpuwallustairsu01`, `inudaeuhallulustairsu01` and vanilla
`hhstairs01` / `walkwaystairs8` is tagged; the Morrowind-style ramp
`inutustairsustrtu256` and Oblivion's authored ramp `rfwstairs01` get nothing.
In `furniture/` (142 NIFs) only `middlebrewersteps01` (real steps),
`middlechair04/05` and `middledesk01` are tagged. After a rebuild, 90 of the
101 stepped `*stair*` NIFs in Oblivion, 26 of 27 in Morroblivion and 2 of 4 in
Morrowind.esm carry the stairs material. The misses are two-step pieces (one
inner tread, the same shape as a bed) and the Telvanni pod stair, whose 4u
rises make it a ramp. The Anvil interiors (76 NIFs) tag only their
built-in staircases, at 0.00-0.02 s per mesh.

## <a id="held-bodies"></a>Held bodies: pieces a script releases to fall

Oblivion authors a piece that breaks off and falls as an MO_SYS_KEYFRAMED (6)
body with real mass. It stays rigid until the object's script runs
`playgroup`, then Havok drops it. We ship it keyframed but KEEP its mass (and its
authored layer); the converted script's `TES4Polyfill.ReleaseBreakaway` then
switches it to `Motion_Dynamic`. A mass-0 body switched to dynamic just hangs
there, and a body shipped as a fixed static can never be released at all.

The authored indicator is the collision LAYER plus whether a clip really moves
the body. The artist picks the layer in the exporter, so it is a statement of
intent. Census of every ms=6 + mass>0 body in the 293 Oblivion and 322 Nehrim
meshes that have both a clip and a rigid body ("moved" = a clip's keys change
the transform; "pinned" = keys hold one pose; "undriven" = in no clip):

| Layer | Clip | Meshes | Ship as |
|---|---|---|---|
| 10 OL_PROPS | moved, pinned or undriven | mwallplankbreakaway01, idcrumblewall01, cpbrick01-15, cpgenericbrick01-03, cplog01/02, artrapbridgecrumble (1 pinned + 6 undriven), obeliskbarrier01, roperock01 | held |
| 14 OL_TRAP | pinned or undriven | ctrapcavein01 (22 pinned + 2 undriven rocks), ctraplogs01 (1 + 5 logs), statuedagoncrumble01 (1 + 17), arcrumblewallmalada01 (7), siegecrawlerdeath / deidricseigecrawleractivator debris | held |
| 14 OL_TRAP | moved | ruinshallnxceilingtrapa, ruinsroomceilingtrapa/b, ruinsroomcolmatrap, ruinshallwcolumna03trap, spiketrap, cprollingrock01, artrapbridgeblade01 | keyframed, mass 0 |
| 2 / 3 anim-static | any | gates, portcullises, arpitstairs, dreamstairs, arenclosedcircle01 | keyframed, mass 0 |

Gates swing and portcullises slide precisely because they are NOT on the props
or trap layer. The old rule required layer 10 AND an animated node, or a
constraint island. ctrapcavein01 and ctraplogs01 have zero constraints and sit
on layer 14, so their rocks and logs shipped mass-0 keyframed (clip members) or
fixed static (the rest). The Schattenruf mine cave-ins and log trap played
their sound, and nothing fell.

Held bodies are also never hoisted onto the root: `hoist_collision` takes the
first child collision, which for ctraplogs01 was one loose log. Released, it
would have carried the reference's root node with it.

Constrained trap islands (ctrapswingmacelong01, ctrapswingloglong01) are
the other held case, keyed on the constraints (`_node_is_held_trap`).

### <a id="a-loose-body-enabled-in-the-air"></a>A loose body enabled in the air falls

**Code:** `tes5_import/record_types/loose_bodies.py`, `script_convert/static_scripts/TES4_LooseBody.psc`.

Nehrim's MQ14 swaps the great bell of Erothin's belfry for a loose one (`0000DC58`, `BellHavok.nif`: a dynamic body, mass
95) and waits until it is near the courtyard. Oblivion starts such a body awake. Skyrim loads a dynamic body asleep, so the
bell stood in its window and stage 24 never came. The CK wiki (`SetMotionType`, `ApplyHavokImpulse`): a dynamic object may
hang in the air until bumped, and an impulse of magnitude zero wakes it. A placement that starts disabled, on an activator
or static whose mesh has a free simulated body (`physics_flags_from_data` bit 0), carries `TES4_LooseBody`, which gives it
that impulse when it loads.

**And a blast throws it.** The bell falls onto the belfry's floor; the scene then casts a 90-foot area spell behind it,
and that throws it out of the window. Oblivion.exe (`0x6997a0`, power `0x548cd0`) gives every loose object in the area
min(`fMagicExplosionPowerMax` 100, `PowerBase` 100 + `PowerMult` 0.4 x magnitude x falloff) x `ClutterMult` 6.5 = 650
units a second away from the center, plus half that upward, times its mass: the speed does not depend on mass. Skyrim's
explosion (1.6.1170 `0x7d3430`, scale `0x3fd450`) gives speed = force x 150 x min(1, mass / 5) / mass, and
`fExplosionMaxImpulse` 8000 caps the impulse, so the bell (GetMass 58.9 at its 0.62 scale) could get 136 at most. Papyrus
`ApplyHavokImpulse` (`0xa2c3d0`) uses the same scale without the cap, so `TES4_LooseBody` answers `OnHit` by an Explosion
with 650 / 150 x max(mass, 5) from the explosion reference. Measured in game: the bell flies out and lands in the
courtyard (-38053 100552 3692), stage 24 comes. Our `EXPL` records still have force 0 (`magic_art.explosion`), so area
spells do not move other clutter: open, force 21.7 would give light clutter the same 650.

Locals named `x`, `y`, `z` abort a script on a reference: SKSE's `ObjectReference` has read-only `X`, `Y`, `Z` properties.

Placements with the script: Nehrim 201 of 1,785 disabled ones (181 burning shingles and boards, 7 crates, the bell, signs),
Oblivion 5 of 1,778, Knights 0. Fallout 3 (3) and New Vegas (22, among them planted C4) are left out: not checked there.

<a id="motion-system-cases"></a>How an Oblivion MO_SYS_KEYFRAMED (6) body converts

Oblivion's ms=6 means different things depending on context; `_convert_collision`
decides per body:

1. **Driven by animation** (gate leaves in Open/Close sequences, animated
   display-case lids): Skyrim KEYFRAMED, mass 0, layer 2, like vanilla
   farmhouseanimdoor01. Keyframed is only valid on animated nodes: a keyframed
   body with anim flags (137/142) on a non-animated object flips the engine into
   the baked/anim-static path and the whole compound acts welded solid.
2. **Anchors** (constrained-island anchors: cellchain01 root, cellChainMiddle,
   mass=100 "Unyielding"; unyielding props): STATIC, mass 0. Vanilla
   chain/noose/trap anchors are always static mass-0 bodies (NooseRopePiece01
   root, trapmace Base01), never keyframed.
3. **Breakaway pieces** ([held bodies](#held-bodies)): mwallplankbreakaway01's 8
   planks, whose clip only creaks them off their mounting (15.19 deg, zero
   translation keys). The visible break is Havok letting them fall. Forced onto
   the plain keyframed path (mass zeroed), the planks tilted and then hung in the
   half-broken pose as a solid wall. Shipped dynamic instead, they dropped the
   instant the cell loaded. They ship KEYFRAMED, like Oblivion's
   `Unyielding = 1`, but keep their mass, so the script-side
   `SetMotionType(Motion_Dynamic)` hands Havok a body that can fall.
4. **Held trap islands** (ctrapswingmacelong01's chain + mace,
   ctrapswingloglong01): ms=6 bodies with mass in a CONSTRAINED island. The old
   "mass>0 and owns a constraint → dynamic" rule made every swinging trap swing
   freely on cell load. Oblivion authors the whole island `Unyielding = 1`: held
   rigid until the trap script fires, exactly like a breakaway piece. Skyrim's
   trapmace01 ships its links dynamic (ms=3, quality 4) because a Skyrim trap has
   no script-held phase; ours reproduces Oblivion's held phase instead.

## <a id="stat-simulated-mstt"></a>A STAT with a simulated body ships as MSTT

Oblivion simulates a dynamic body even on a STAT reference: the log trap in
Nehrim's Schattenruf mine knocks the loose `MiddleChestBrokenTop03` lid (a STAT,
one free 10 kg body on OL_CLUTTER) off its chest. Skyrim never simulates a
body on a STAT, only on MSTT/ACTI. Skyrim.esm census: 122 of 671 readable MSTT
models carry a free dynamic body (`NorHavoKDebris01-04`, the bloody bones,
`WagonWheel`, the oil barrels); the 208 STATs that do are things meant to stay
frozen (load-screen art, first-person weapons, `RuinsPot05StaticIce`, a STAT
twin of a havok pot).

`physics_flags_from_data` bit 0 marks such a mesh and `items.convert_STAT`
writes the base as MSTT (FormID unchanged, so placed REFRs keep resolving).
Vanilla routes all such content through MSTT (every swinging inn sign, e.g.
SignBraidwoodInn01, MSTT DATA=0) or ACTI (TrapBoneAlarmHavok01). Bit 0 originally covered only
constrained islands (PrisonCellChains01, the root/chain dolls); free bodies were
added as bounds schema 4. Measured before the change: 73 Nehrim STAT bases
(993 refs, 23 persistent) and 41 Oblivion bases (2,109 refs, 28 persistent)
carry a simulated body, the constrained ones among them already MSTT.

Never widen it to "the mesh has an animation graph". That was tried on
2026-08-18 and reverted: promoting every BGED-bearing STAT moved 107 Oblivion
bases / 4,568 placed refs and crashed on save load with a null TESObjectREFR in
the ExtraPromotedRef / QueuedPromoteQuestTask path (SKChamberSecretDoor,
NightMotherBaseRef). The premise was wrong anyway: 94 vanilla STATs carry a
BGED, including self-animating scenery (WRJovaskrBanner02 → IdleRandomized.hkx,
PowShrine01, SFarmhouseMill), so the record type is not what stops an animation.

**Retyping a STAT to MSTT does NOT by itself crash a save load.** The
simulated-body widening retyped 73 Nehrim bases (993 refs, 23 persistent) and an
existing save loaded cleanly in-game (2026-09-26). So the 2026-08-18 crash came
from something specific to that BGED set (its quest-referenced refs such as
NightMotherBaseRef, or the animation graphs themselves), not from the record
type change. Its cause is still unisolated.

## <a id="script-moved-stat-mstt"></a>A STAT a script moves ships as MSTT

**Code:** `tes5_import/record_types/script_moved.py`, `items.convert_STAT`.

Both runtimes turn and slide a script-moved object with `TranslateTo` glides
(`docs/commentary/morrowind_runtime.md#move-and-rotate-are-rates`). The CK
wiki's TranslateTo page: the collision box "is properly updated for moveable
statics" and "is not moved for other static objects". Arkngthand's gate shows
it: the crank's `Arkn_doors` script turns `arkn_door00`/`arkn_door01` (STATs on
`door_dwrv_main00.nif`, whose body is already keyframed) through a gap the
player must run through, and the closed dome's collision stayed put while the
halves turned. The settle `SetAngle` at the end of a glide only fixes the pose
it comes to rest in.

A STAT base is written as MSTT (same FormID) when EVERY placement of it is
moved by name: `id->Rotate`/`RotateWorld`/`Move`/`MoveWorld`/`SetPos`/
`SetAngle` (TES3, SCPT and dialogue results) or `RefId.SetPos`/`SetAngle`
(TES4). A shared base keeps STAT, so unmoved placements never change type.

| Export | Bases retyped | Placements |
|---|---|---|
| Morrowind.esm | 7: `arkn_door00/01`, `akula_door00/01`, `dagoth_door00/01` (`door_dwrv_main00.nif`), `in_dwrv_wall_nchuleftingth1` (`in_dwrv_wall10.nif`) | 7 |
| Morrowind_ob.esm | 6: the same three gates' halves | 6 |
| Oblivion, Nehrim, Knights, Tribunal, Bloodmoon, Arktwend | 0 | 0 |

Redguard's scripts are translated Papyrus, not TES3/TES4 text, so its export
marks the placement itself: a prop some script moves or turns (its own
program, or another's by script name or RANM label,
`redguard_attach.moved_objects`) with no
activation label keeps its STAT and carries `ScriptMoved=1`, which counts as
moved here. START's `SBOAT` and ISLAND's `BOATSTAR` ship are such props: as
activators their decks stayed where they were placed while the ships sailed
(2026-12-15: after ISLAND's ship reached its berth the player still stood at
z 214 over open water where its deck had been).

The every-placement rule is what keeps it narrow: counting any moved
placement would retype Nehrim's `XMarkerHeading` (13,418 placements) and
Oblivion's `GrommiteStatue` (64) because one named reference of each is moved.

### <a id="moved-twin"></a>A base moved only in places gets a movable twin (2026-12-24)

**Code:** `script_moved.moved_among_others`, `tes5_import/record_types/moved_twins.py`,
`nif_converter_morrowind.write_moved_twin`.

Nehrim's great cavern (MQ16) raises four bridges out of the lava, three pieces each, with `SetPos`. The pieces stand on
`MQ16BridgeEnd` (106 placements, 8 moved) and `MQ16BridgeMedium` (92, 4 moved), so the every-placement rule left them
STATs. Seen in game: the bridge rose 509 units, a player dropped onto any part of it landed at its old height (4821 to
4841) and the walk across ended in the lava. The way on needs all four.

Each placement a script names, of a base others of which stand still, now stands on an MSTT of its own
(`derive_formid('MSTT_MOVED', <base FormID>)`, EditorID `<base>Moved`), with the mesh `<name>_moved.nif` that the mesh
stage writes beside the original with a keyframed root body. The base, its mesh and its other placements are unchanged,
and the navmesh still reads the export's own base. A base whose source mesh has no rigid body (`XMarkerHeading`, a light
beam) takes no twin. Census: Nehrim 28 placements, Oblivion 4 (`GrommiteStatue`).

**A placement the export marks counts too (2026-12-28).** `moved_among_others` first counted only placements a script
names, so Redguard's `ScriptMoved=1` ones were left on the STAT when their base also stood unmoved elsewhere. The rack
gate of the catacomb's round room (`CTRAKDOR`) shares `ctdoorc1.nif` with a sealed door: it swung open on screen while
its collision stayed shut, and a player pushing into the open gate stopped at (-2800, 2056), one body radius short of
it. The mark alone gives a base its twin, with no look at the source mesh: Redguard's are NetImmerse files, whose
shapes are their collision. Census: 15 bases, 221 placements (two of the observatory's doors, the necromancer's isle
planks and ropes, lanterns, awnings); every other export unchanged. `Redguard Visual Overhaul` redraws all 15, so its
`publish` writes a twin of the remodeled mesh wherever the converted archive holds one.

**A moved activator names the twin mesh itself.** The cavern's second lift (`MQ16Lift03`, `elevator01.nif`) is an ACTI
moved with `MQ16Lift02Ref.SetPos`. It rose from 5,195 to 10,131, and after it had settled there a player dropped onto it
fell through to 5,195, where its collision still was; the first lift's mesh, already keyframed, carries its rider. An
activator whose own script moves it, or one placement of which a script names, so takes `<name>_moved.nif` as its model.
No record is added. In Nehrim 94 such activators had a static body: water wheels, lifts, boats, sliding stones.

### <a id="moved-body-keyframed"></a>Its mesh gets a keyframed body

**Code:** `door_anim_morrowind.keyframe_moved_body`, `nif_converter_morrowind.keyframe_moved`,
`fixture_plan.build_moved_models`.

MSTT alone is not enough: `TranslateTo` carries collision only when the body is keyframed. Redguard's
`boat2up.nif` was written with a static body (motion_system 5, quality 0, BSX 130), and its MSTT ship
still left its deck behind (2026-12-15). Vanilla's moving machinery shows the shape to copy:
`mrkmillgearassembly01.nif` has a root body with motion_system 4 (keyframed), quality 1, layer 2
(ANIMSTATIC), collision flags 137, BSX 131, and no controller. So the mesh stage looks up every STAT
model the import retypes (`script_moved.moved_models`, the same rule), and keyframes that mesh's root body
and sets BSX's animated bit. Measured: Redguard 264 models, Morrowind 2. `door_dwrv_main00.nif` (Arkngthand's
gate) is already keyframed and rebuilds byte-identical. `in_dwrv_wall10.nif` (Nchuleftingth, Test of Pattern) turns
keyframed and behaves the same in game, old mesh and new: after its crank slides it 400 units, a player dropped
over its old spot lands on the floor (z 192.35) and one dropped over its new spot on top of it (z 463.98). The
Morrowind runtime's moves already land its collision where it ends.
