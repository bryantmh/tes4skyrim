# asset_convert/havok/creature_pipeline.py - creature conversion

**Code:** `asset_convert/collision/collision.py`, `asset_convert/havok/hkx_ragdoll.py`, `asset_convert/havok/animation_data.py`, `tes5_import/actors/creature_races.py`

## Contents

- [1. The format gap](#1-format-gap)
- [2. Why generation is feasible (evidence, verified 2026-07-07)](#2-why-generation-feasible)
- [3. Resource inventory](#3-resource-inventory)
- [4. Step-by-step pipeline](#4-step-step-pipeline)
- [5. Key technical facts (verified from references)](#5-key-technical-facts)
- [6a. Implementation status (2026-07-08 / 2026-07-09)](#6a-implementation-status)
- [6. Open questions (resolve during implementation)](#6-open-questions)
- [7. Spellcasting: the magic handshake (implemented 2026-08-21)](#7-spellcasting-magic-handshake)
- [8. Ground speed: BAKED, not commanded (rewritten 2026-08-22)](#8-ground-speed-baked-not)
- [9. Clip claiming: the AnimGroup is the binding, not the filename (2026-08-27)](#9-clip-claiming-animgroup-binding)

Step-by-step plan for converting Oblivion creatures (models, skeletons, animations,
behavior, records) to working Skyrim SE actors, **fully automated and plugin-agnostic**
(the project goal). Consolidates research from: **pynifly 27.4.0**
(`references/PyNifly-27.4.0` — Skyrim-side NIF/HKX read+write), the **niftools Blender
addon** (`references/DovahNifWorkbench 2.5 Source/external/sdk_imports/blender_niftools_addon-master`
— Oblivion-side KF/skeleton semantics), the **vanilla Skyrim actor meshes**
(`references/Skyrim Meshes/meshes/actors/`), the **extracted LE animation archive**
(`references/Skyrim Animations/` — behavior projects, animation HKX, animationdata),
the **Skyrim.esm record dump** (`references/Skyrim.esm/RACE.txt`), and the Oblivion
source assets (`export/Oblivion.esm/meshes/creatures/`).

**Strategy in one line**: faithful port of everything Oblivion provides (skeleton, skinned
meshes, animations, ragdoll) + **programmatic generation of the one thing Oblivion doesn't
have — the behavior graph** — from a fixed template, because Oblivion's "behavior" is a
uniform engine convention, not per-creature data.

---

## 1. The format gap
<a id="1-format-gap"></a>

| Layer | Oblivion (TES4) | Skyrim SE (TES5) |
|---|---|---|
| Record | CREA (Model.MODL = skeleton path, NIFZ = body-part NIF list, KFFZ = special anims) | NPC_ → RNAM → **RACE** (ANAM=skeleton.nif, Behavior Graph MODL=`Actors\...\<X>Project.hkx`, WNAM=skin ARMO) → ARMO → ARMA (MOD2 = skinned body NIF) |
| Skeleton | `skeleton.nif`, NiNode "Scene Root" → `Bip01` → `Bip01 NonAccum`; per-bone `NiTransformController` + `bhkBlendController`; Oblivion-format bhk ragdoll (bhkBlendCollisionObject, Ragdoll/LimitedHinge/Malleable constraints); UPB strings carry BoneLOD/mass | `skeleton.nif`, **BSFadeNode** root; extra data: BSXFlags=**198**, BSBound, BSInvMarker, BSBoneLODExtraData, `NiIntegerExtraData 'SkeletonID'`; Skyrim-format bhk ragdoll baked into the NIF; **plus** a runtime `character assets\skeleton.hkx` (hkaSkeleton) |
| Body mesh | NiTriStrips/NiTriShape + NiTexturingProperty, `NiSkinInstance` | plain **NiNode** root (not BSFadeNode), NiTriShape + BSLightingShaderProperty, plain `NiSkinInstance` (creatures do NOT use BSDismember — that's humanoid body parts) |
| Animation | `.kf` = NiControllerSequence; bone tracks target the `Bip01` chain **by name via NiStringPalette**; interpolators are **mostly NiBSplineCompTransformInterpolator** (B-spline compressed) + some NiTransformInterpolator; text keys (`start/end`, `Sound: X`, `Enum: Left/Right` gait, `Hit`, `a: L/R`, `Blend: N`) | `.hkx` = Havok **hk_2010.2.0-r1** packfile, hkaSplineCompressedAnimation + hkaAnimationBinding; annotations for events; SE = 8-byte pointers, LE = 4-byte |
| Anim selection | Filename convention (`forward.kf`, `handtohandattackleft.kf`, `idleanims\specialidle_*.kf`) + IDLE records. **No behavior graphs — selection logic is hardcoded in the engine.** | **Behavior graph project** (`<X>Project.hkx` → character hkx → behavior hkx state machines) + `meshes\animationdata\` (per-clip triggers + root motion) + `meshes\animationsetdata\` |
| Movement/combat data | ACBS/AIDT/DATA on CREA | RACE: MTNM movement-type names (WALK/RUN1/SNEK/BLDO/SWIM → MOVT records), WKMV/RNMV, ATKD/ATKE attack events (must match behavior-graph event names), GNAM body part data (BPTD), footstep SNDD on ARMA |

**The key insight**: the only layer with no TES4 source is the behavior graph — and that's
because in Oblivion the behavior IS the engine's fixed, filename-driven animation
convention, identical for every creature in every plugin. A Skyrim behavior graph that
replicates that convention is therefore a **constant template parameterized only by each
creature's clip inventory** — exactly what automated generation is good at.

---

## 2. Why generation is feasible (evidence, verified 2026-07-07)
<a id="2-why-generation-feasible"></a>

All from `references/Skyrim Animations/` (extracted LE `Skyrim - Animations.bsa`) and
hands-on tool tests:

1. **A creature project is small and boilerplate-heavy.** Deer's complete stack:
   - `deerproject.hkx` (800 bytes): hkbProjectData + hkbProjectStringData → just points at
     `Characters\DeerCharater.hkx`. Pure boilerplate.
   - `characters\deercharater.hkx` (4 KB): hkbCharacterData/StringData → rig path
     (`Character Assets\skeleton.HKX`), behavior path, **the animation filename list**,
     character properties. Template + file list.
   - `behaviors\deerbehavior.hkx` (17 KB, ~40 objects): thin creature wrapper — ragdoll
     drive (hkbPoweredRagdollControlsModifier, hkbRigidBodyRagdollControlsModifier),
     getup (hkbGetUpModifier), death pose matching (hkbPoseMatchingGenerator), and a
     hkbBehaviorReferenceGenerator into the shared locomotion graph.
   - `behaviors\quadrupedbehavior.hkx` (79 KB, ~350 objects, ~30 hkb class types): the
     real state machine — 21 nested hkbStateMachine, 57 states, 29 hkbClipGenerator,
     blend trees, expressions, BSLookAtModifier, BSSpeedSamplerModifier, foot IK.
2. **Bethesda themselves used one shared graph across species.** `quadrupedbehavior.hkx`
   serves deer, wolf, dog, cow, sabrecat, skeever, horse, and bear — its variables include
   `iCharacterSelector`, `iState_WolfDefault`, `iState_BearDefault`, `bIsWolf`, and its
   events include per-species idles (`idleDogBarkStart`, `idleCowFeedingStart`). Our
   generator replicating one parameterized graph per creature is *simpler* than what
   vanilla does (no cross-species switching needed).
3. **The engine⇄graph interface is enumerable.** From the graph string data:
   - Variables the engine drives: `Speed`, `TurnDelta`, `Direction`, `TargetLocation`,
     `iCombatStance`, `staggerMagnitude`, `bHeadTrackingOn`, `bAnimationDriven`,
     `bAllowRotation`, `FootIKEnable`, `IsAttacking/IsStaggering/IsRecoiling/IsBleedingOut`
     + foot-IK gains (`m_*`).
   - Events the engine sends: `moveStart/moveStop`, `moveForward/moveBackward`,
     `turnLeft/turnRight/turnStop`, `cannedTurnLeft90/…180/cannedTurnStop`,
     `combatStanceStart/Stop`, `weaponDraw/weaponSheathe`, **`attackStart_<Name>`**
     (must match RACE ATKE strings — we generate both sides, so consistency is by
     construction), `staggerStart`, `recoilStart/recoilLargeStart`,
     `bleedOutStart/Stop`, `deathStart`, `IdleStop/idleExit`, `ReanimateLeft/Right`,
     `GetUpLeft/Right`, `SyncLeft/SyncRight`.
   - Events the graph emits: `preHitFrame`, `HitFrame`, `SoundPlay`, `FootFront/FootBack`,
     `attackStop`, `GetUpEnd`, `Reanimated`, `AddCharacterControllerToWorld`.
4. **The full authoring toolchain is CLI-automatable and verified**:
   - `hkxcmd convert -v:XML` dumps any LE hkx to editable XML; `-v:WIN32` compiles XML →
     binary **byte-count-identical to the original** (deerproject round-trip: 800 → 800
     bytes). hkxcmd is at `references/PyNifly-27.4.0/io_scene_nifly/hkxcmd.exe`.
     **Generation/validation happen in Skyrim LE format (32-bit WIN32); the SHIPPED
     files must be converted to 64-bit AMD64 as the final step** (`hkx_xml.
     convert_hkx_to_amd64`, wired in creature_pipeline). SSE loads LE-format NIF/
     texture assets, but its 64-bit Havok runtime CANNOT deserialize 32-bit packfiles —
     every vanilla SSE hkx has pointer size 8 (verified against the user's install),
     and a 32-bit project makes the behavior-graph load fail silently → the actor
     spawns INVISIBLE with only its collision capsule working (the 2026-07-08 bug).
     `hkxcmd convert -v:AMD64` on the LE dogproject.hkx reproduces Bethesda's shipped
     SSE dogproject.hkx BYTE-IDENTICAL, proving it is the correct LE→SSE conversion.
     The 32-bit hkxcmd cannot READ AMD64 files back, so all round-trip validation must
     run on the WIN32 file before the in-place AMD64 conversion.
   - So generation = **emit XML from Python templates (diffable, testable) → hkxcmd →
     binary**. No Havok SDK. pynifly's native hk_2010 reader doubles as a validator.
5. **The sidecar data files are plain text.** The LE BSA ships *per-project sources*:
   - `meshes/animationdata/<x>project.txt`: behavior/character/skeleton file list + one
     entry per clip (clip name, playback rate, trigger events with timestamps, e.g.
     `GetUpEnd:2.66667`).
   - `meshes/animationdata/boundanims/anims_<x>project.txt`: **per-clip root motion** as
     keyed translation/rotation rows (`1.03333 0 1.95652 0` = time x y z) — exactly what
     we'll compute from the decoded Oblivion `Bip01 NonAccum` tracks.
   - `meshes/animationsetdata/<x>projectdata/`: attack-set/weapon-state data, same style.
   - The engine consumes merged `animationdatasinglefile.txt` /
     `animationsetdatasinglefile.txt` — a concatenation with an index; we need a merge
     step in the pipeline (grammar fully visible from the extracted sources).
6. **No separate ragdoll hkx for creatures.** Deer's character assets contain only
   `skeleton.hkx`; ragdoll physics come from the Skyrim-format bhk blocks in
   `skeleton.nif` (which our `collision.py` constraint conversion already handles) driven
   by the graph's ragdoll modifiers. (Verify against draugr/werewolf during
   implementation.)

### Why NOT donor behavior graphs (the alternative considered)

Using a vanilla donor graph with faithful everything-else is coherent (graphs reference
clips by name; we could name our converted clips to match), but it fails the automation
requirement: every donor graph hardcodes its species' clip inventory and event set (deer
expects `runforwardl/r`, canned 90°/180° turns, three stagger grades — Oblivion creatures
have a different, smaller, differently-shaped set), so each creature needs hand-curated
clip mapping and donor selection — per-creature human judgment that breaks "works for any
plugin". Oblivion's KF naming convention, by contrast, is engine-fixed and identical
across all plugins, so a generator keyed on it is inherently plugin-agnostic. Donor
graphs remain useful **only as development scaffolding** (§4 Step 7) to validate mesh/
skeleton/animation conversion in-game before the generator exists — never in shipped
output.

---

## 3. Resource inventory
<a id="3-resource-inventory"></a>

| Resource | Location | What it gives us |
|---|---|---|
| Oblivion creature assets | `export/Oblivion.esm/meshes/creatures/` — 33 creatures with `skeleton.nif`, 258 body NIFs, **1068 .kf** (+ `idleanims/`, `specialanims/`) | The complete source |
| **Extracted LE animations** | `references/Skyrim Animations/meshes/` — `actors/<x>/` (projects, characters, behaviors, animations, skeleton.hkx), `animationdata/` (+`boundanims/`), `animationsetdata/`, `genericbehaviors/` | Behavior ground truth + template material + sidecar text grammars |
| Vanilla Skyrim actor meshes | `references/Skyrim Meshes/meshes/actors/` — 40+ creatures, 3391 NIFs | Target-side skeleton.nif/body-mesh ground truth |
| Skyrim RACE/ARMA/ARMO dumps | `references/Skyrim.esm/RACE.txt` (99 races, full values incl. behavior paths), `temp/esm_dump/` | Record-side ground truth |
| pynifly hkx codec (VENDORED) | `external/pynifly_hkx/` (from PyNifly 27.4.0; format docs remain at `references/PyNifly-27.4.0/docs/hkx_*.md`) | hk_2010 packfile READER (validator) + hkaSplineCompressedAnimation COMPRESSOR (used by hkx_anim.py). Its binary WRITER is bypassed — output crashes real Havok deserializers. Zero Oblivion support — Oblivion side stays on PyFFI. |
| hkxcmd.exe (VENDORED) | `external/hkxcmd/hkxcmd.exe` | XML↔binary hkx compiler (real Havok serializer — owns all binary layout), verified byte-identical round-trip; EXPORTKF for studying vanilla clips. GOTCHAS: crashes on forward-slash paths; its CONVERTKF compressor is unusably lossy (debug only). |
| niftools addon | `.../blender_niftools_addon-master/io_scene_niftools/` | Oblivion KF/skeleton semantics: Bip01 X-forward convention, string-palette targeting, B-spline API shape (`get_times()/get_translations()/…`), bhkBlendController layout |
| Our pipeline | `tools/generators/kf_animation_explorer.py` (KF parse, palette resolve, FK math — **skips B-splines**), `asset_convert/collision/collision.py` (OB→SK bhk + ragdoll constraint conversion), `nif_converter.py` (`_resolve_palette_strings`, version upgrade), `skin_retarget.py` (NOT needed for creatures — see §4 Step 3) | Most machinery exists |
| LE archives (more) | `D:\SteamLibrary\steamapps\common\Skyrim\Data\` (`Update.bsa` has animation fixes; Meshes/Misc as needed) | Additional reference data |

### Remaining gaps (action items)

1. CREA export **drops NIFZ and KFFZ** (body-part list + special-anim list) —
   `tes4_export` fix required (§4 Step 0.1).
2. `tools/nif/nif_analyzer.py` crashes on `bhkSimpleShapePhantom` (no `.mass`) — minor.
3. **ck-cmd** (github.com/aerisarn/ck-cmd) — optional cross-check only; hkxcmd covers the
   XML round-trip we need.
4. `Update.bsa` not yet extracted (animation fixes overlay some LE base files).

---

## 4. Step-by-step pipeline
<a id="4-step-step-pipeline"></a>

### IMPLEMENTATION STATUS (2026-07-09) — pipeline is LIVE end-to-end
The whole chain is implemented and wired as pipeline **Phase 4b: Creatures**
(`python convert.py -f X --creatures-only`, GUI step "5. Creatures"):

- `asset_convert/havok/creature_pipeline.py` — orchestrator: per creature folder →
  behavior project (`hkx_behavior.generate_creature_project`) + skeleton.nif/
  body-NIF conversion (`nif_converter creature=True`) + animation cache
  registration (`animation_data.write_fragment`, composed at runtime by
  `CreatureRuntime.dll` — see [runtime composition](#runtime-animation-cache-composition))
  + the `export/<plugin>/creature_projects.json` contract for the importer.
  32/32 real Oblivion.esm creatures convert (boxtest/endgame excluded: test
  asset / KFM cinematic).
- `asset_convert/havok/animation_data.py` — animationdata + boundanims +
  animationsetdata emission as a per-plugin **fragment**, plus the reference
  composition (`compose_*`) the DLL mirrors. Grammar + the Bethesda hash
  (crc32 init=0/xorout=0 of lowercase; ≤4-char strings stored as packed
  ASCII — `hkx` = 7891816; dirs hashed WITH `meshes\` prefix) byte-validated
  against the vanilla files.
- `asset_convert/havok/hkx_ragdoll.py` — the ragdoll stage inside skeleton.hkx:
  Oblivion `bhkBlendCollisionObject` bodies + ragdoll/hinge constraints →
  ragdoll hkaSkeleton + 2 hkaSkeletonMappers + hkpPhysicsData +
  hkaRagdollInstance (vanilla deer anatomy; GAME units — ob-havok ×7;
  identity mappers by folding body translation offsets into shape verts).
  Three hard contracts learned from the mangled-ragdoll saga (2026-07-20,
  verify with `tools/creature/ragdoll_validate.py`):
  - namedVariants lists the **anim→ragdoll mapper FIRST**, ragdoll→anim
    second (30/30 vanilla creature census);
  - `unmappedBones` are indices **in skeleton B**: they belong on the
    ragdoll→anim mapper (anim bones with no ragdoll part) — putting them
    on the anim→ragdoll mapper indexes past the ragdoll skeleton;
  - <a id="bind-pose-limit-legalization"></a>**bind-pose limit legalization**: Oblivion authors joints whose limit
    window excludes the bind pose (dog head hinge [23.8°,32.6°], bind 0;
    deer thigh cone axis 35° off bind, cone 15°) — Skyrim's solver yanks
    those limbs to the boundary at death (mangled corpse). Vanilla keeps
    every bind angle inside its window (deer: exactly 0.0 everywhere), so
    `_legalize_limits` widens (never shifts) each window to contain the
    measured bind angle.
  - <a id="resource-data-tree"></a>**the 'Resource Data'
    hkMemoryResourceContainer tree is load-bearing, NOT boilerplate**
    (2026-08-07, corpse-never-simulates root cause). Vanilla creature
    skeleton.hkx ships one `hkMemoryResourceContainer` **per ragdoll part**,
    named after the part, nested along the ragdoll parent tree, each holding
    two `hkMemoryResourceHandle`s — `hkRigidBody` → the part's `hkpRigidBody`
    and `hkpShapeInfo` → an `hkpShapeInfo` that names the part and carries
    its bind world transform (dog: 22 containers + 44 handles + 22
    hkpShapeInfo, under one empty-name root). We shipped a single **empty**
    root container. That was the last structural delta from vanilla and it
    is exactly the registry the engine's ragdoll-build path walks to
    resolve part-name → rigid body when it assembles the `bhkRagdoll`
    template from the graph's `hkaRagdollInstance`. With the tree empty the
    template comes back with no bodies, so `AddRagdollToWorld` never adds
    anything: the corpse plays its death/idle pose forever, is not affected
    by gravity, cannot be havok-grabbed, and its collision stays at the
    single base capsule (why a one-piece creature like the rat looked
    "fine-but-fixed" while a multi-part goblin/mountain-lion had only its
    torso selectable and sank through the floor). `_emit_ragdoll_objects`
    now builds the full per-part tree; `hkpShapeInfo`/`hkMemoryResourceHandle`
    signatures added. The engine confirms the shape: the graph's
    `Fully Ragdoll` state and its `FullyRagdollPose` clip must ALSO be
    registered in animationdata/animationsetdata (an unregistered creature
    clip never binds), and the character.hkx must carry the
    `m_worldFromModelFeedbackGain` driver properties — but none of those
    matter until the resource tree gives the ragdoll bodies to add.
- `tes5_import/actors/creature_races.py` — Phase 0f: generated RACE/ARMA/ARMO per
  unique (creature folder, NIFZ body set), layouts mirrored from real
  Skyrim.esm DogRace/SkinDog/NakedDogAA dumps; ATKE = the generated
  `attackStart_TES4_*` events; `convert_CREA` RNAM → the generated race
  (`resolve_creature_race` aliasing kept only as fallback). NPC_ humanoids
  keep the Skyrim race override system.
- `tes5_import/actors/creature_body_parts.py`: one BPTD per (folder, authored FO3/FNV
  CREA PNAM), with race variants keyed on (attack reach, PNAM); see
  [dismemberment](asset_convert_falloutnv.md#dismemberment).
- Death: Oblivion creatures ship NO death animations — death IS the
  ragdoll. The generated graph clones BOTH vanilla dogbehavior death states,
  and the split is load-bearing:
  - **AnimateToRagdoll** (vanilla state 3, entered on DeathAnimation): its
    enterNotifyEvents raises **`AddRagdollToWorld`** — the ONLY raiser in
    the entire pipeline. **The engine does NOT add the ragdoll by itself on
    the normal kill path** (2026-08-08 root cause: a "simplification" that
    dropped this state left every corpse with no ragdoll while Fully
    Ragdoll still removed the character controller — so corpses had NO
    collision at all: they fell through the floor, no part could be
    activated/selected, and the pose source played forever; multi-part
    goblins/lions made it obvious, the rat's standing blend-body ghost was
    close enough to its tiny body to look "relatively fine"). Modifiers:
    `KeyframeFullRagdoll` (all ragdoll bones — the freshly added bodies
    stay keyframed to the pose), `DriveRagdollRB`, and the
    `BSRagdollContactListenerModifier` (floor contact → `Ragdoll`); feet
    touch the ground immediately, so the corpse releases into the limp
    state right away.
  - **Fully Ragdoll** (vanilla state 4, entered on Ragdoll/RagdollInstant —
    fired by the contact listener or directly by the engine when IT already
    ragdolled the actor: killmoves, paralysis): event-driven `FullRagdoll`
    wrapper over `PoweredRagdoll No Matching` (maxForce 0,
    `WORLD_FROM_MODEL_MODE_RAGDOLL`), notifying
    `RemoveCharacterControllerFromWorld`.
  - Both states' pose source is the `FullyRagdollPose` clip,
    **MODE_SINGLE_PLAY at playbackSpeed 1.0** in both the graph and its
    animationdata entry — the exact vanilla death-state clip semantics
    (dogbehavior state 3 plays Death.hkx single-play; state 4's pose
    sources are single-play getup clips). A single play holds its last
    frame, so the corpse does not keep breathing/wagging (the 2026-08-08
    report against the LOOPING idle). A `playbackSpeed 0` MODE_LOOPING
    freeze was tried in between; **no vanilla file anywhere ships
    playbackSpeed 0** (grep of every decompiled canine behavior), so it was
    reverted to the vanilla contract the same day.
  - **The `Ragdoll` release is a CLIP TRIGGER** (2026-08-08, frozen-corpse
    root cause #2 — found immediately after the index fix landed: corpses
    stopped teleporting but stayed rigid in their death pose). Vanilla
    dogbehavior's Death clip (#0119 → triggers #0118) carries exactly one
    trigger: event 81 `Ragdoll`, `relativeToEndOfClip=true`; the wolf's
    animationdata Death block fires `Ragdoll:0.267` absolute. That event —
    not the `BSRagdollContactListenerModifier`, which never fired for our
    keyframed bodies — is what moves AnimateToRagdoll → Fully Ragdoll and
    releases the keyframed bodies into the limp powered ragdoll. Our pose
    source is a held idle rather than an authored dying animation, so the
    trigger uses the wolf's early absolute timing
    (`_RAGDOLL_RELEASE_T = 0.266667`, 8 frames — enough for the engine to
    process the `AddRagdollToWorld` raised on state entry), emitted in
    BOTH the graph's `hkbClipTriggerArray` and the animationdata block
    (clip_meta `events`).
  The `DeathWait` IDLE tree (`creature_idles.py`) routes the engine's kill
  flow into DeathAnimation (conditioned) or Ragdoll (fall-through when the
  actor is already ragdolled). The ragdoll add also requires the
  skeleton.hkx Resource Data tree to list the parts (see [the resource-tree
  contract](#resource-data-tree)).

Remaining refinements: specialidle/IDLE wiring (Step 7), foot IK / look-at /
speed-blended gait states, per-creature SNDR sound sets + ARMA footstep
SNDD, equip/unequip weapon states, in-game validation pass.

### Step 0 — Groundwork
0.1 **DONE** — CREA export emits `NIFZ[i]`/`NIFZCount` + `KFFZ[i]`/`KFFZCount`
    (`tes4_export/record_types/actors.py`).
0.2 Fix `tes4_nif_analyzer.py` `bhkSimpleShapePhantom` crash. (open)
0.3 Extract `Update.bsa` over `references/Skyrim Animations/` (BSArch) for fixed vanilla
    animation data. (open — reference-only concern)

<a id="ragdoll-mass-and-friction"></a>
### ★★ Corpses "weigh a million pounds" + 4 creatures never fall over (2026-08-08)

Two independent defects, both fixed after the
[`lockTranslation` teleport fix](#ragdoll-root-locktranslation) landed.

#### 0. ⚠️ THE TRAP: mass/friction live in BOTH skeleton.nif AND skeleton.hkx

**A creature's ragdoll bodies are described TWICE** — as `bhkRigidBody` blend
bodies in `skeleton.nif` (converted by `collision.py`) and as `hkpRigidBody` in
`skeleton.hkx` (built by `hkx_ragdoll.py`). Vanilla ships **identical** values
in both (dog: mass total 74.00 either side; every constraint friction 0.0).

Both fixes below were first applied ONLY to `hkx_ragdoll.py` and **the in-game
symptoms did not change at all**, because the engine weighs the NIF blend
bodies: they still carried Oblivion's raw mass (dog total 262, per-body 25-50)
and raw `max_friction` (10.0/12.0) while the hkx said 37.4 / 0.0. The two
representations disagreed and the heavy, high-friction one won.

**Any change to ragdoll mass, friction, inertia or motion type MUST be made in
both files, or they desync.** Verify with: our output nif total == our output
hkx total, and both in vanilla's range for a comparable creature.

#### 1. Mass was never unit-converted (`_OB_MASS_DIV`)

**Symptom:** dead creatures are nearly immovable — havok-grabbing a limb moves
it only slightly, on EVERY ragdoll.

**Cause:** `extract_ragdoll` scaled every LENGTH by `OB_TO_GAME` (7) but
carried Oblivion's authored **mass** through untouched. Oblivion tunes mass
against Oblivion-scale lengths, and Havok's rotational inertia goes as
`mass * length^2`, so unconverted mass inflates resistance-to-rotation by 49x
versus what the animators tuned.

**Fix:** divide mass by 7 (`_OB_MASS_DIV = OB_TO_GAME`). Inertia is computed
from mass in `_capsule_inertia`, so it follows automatically. Matched-pair
landing (total mass, ours vs closest vanilla creature): dog 262 -> 37.4 vs wolf
29; rat 271 -> 38.7 vs skeever 60; lion 501 -> 71.6 vs sabrecat 245; minotaur
1270 -> 181 vs giant 510. Was 1.3-9x heavy, now 0.1-1.3x.

A single divisor is deliberate — vanilla per-body masses are hand-authored
round numbers with **no** volume/density law (vanilla dog's own density varies
**46x** across its bodies; totals span wolf 29 -> dragon 4852), so there is
nothing physical to derive, only the unit scale. It also preserves each rig's
RELATIVE proportions, so heavy creatures stay heavy (stormatronach 1617 vs
goblin 25.7) — a Skyrim dragon is immovable and should be.

#### 2. ★ THE REAL "never falls over" CAUSE: the NIF ragdoll tree had ORPHAN bodies

**Symptom:** skeleton, shambles, mehrunesdagon and stormatronach never fall
over on death (user-confirmed 4/4); every other creature does.

**Root cause:** vanilla creature skeleton.nifs ship exactly **`bodies - 1`**
constraints — every body except the ragdoll root is constrained, no orphans
(dog 22/21, wolf 22/21, sabrecat 28/27, skeever 21/20). Oblivion leaves some
bodies unconstrained (its animators wanted them as collision, not joints). A
`bhkRigidBody` with NO constraint is **not part of the ragdoll's constraint
island**, so the chain through it cannot collapse and the corpse stays
standing. `hkx_ragdoll` already synthesized joints for these on the
skeleton.**hkx** side — but nothing closed the tree in the NIF, and the engine
reads the NIF (see the two-file trap above).

Census of our output before the fix — matched the reports 4/4 with zero false
positives:

| creature | bodies | constraints | missing | result |
|---|---|---|---|---|
| stormatronach | 70 | 16 | **53** | never fell |
| mehrunesdagon | 23 | 0 | **22** | never fell |
| shambles | 17 | 13 | **3** | never fell |
| skeleton | 17 | 13 | **3** | never fell |
| all 39 others | — | — | **0** | all fell |

**Fix:** `collision.add_missing_creature_constraints(data, root)`, called from
`nif_converter` after `scale_constraint_pivots` (the synthesized pivots are
built from body `center` values already in Skyrim Havok units). Each orphan
body gets a `bhkRagdollConstraint` to its nearest body-carrying ancestor, on
the vanilla atronach rock template (cone 50 deg, plane +-90, twist +-5,
friction 0) with an orthonormal twist/plane/motor basis. After: 43/43 creatures
complete, one orphan each (the ragdoll root, which vanilla also leaves bare).

#### 3. `_SYNTH_FRICTION` (contributing, not the cause)

**Symptom:** skeleton, shambles, mehrunesdagon and stormatronach never fall
over on death (user-confirmed 4/4); everything else does.

**Cause:** those are **exactly** the 4 creatures whose Oblivion rig ships
bodies with NO authored constraint (skeleton/shambles 3 each on `Head` + both
`UpperArm`; mehrunesdagon 22 of 23 — its whole spine and both legs;
stormatronach 53, its rock shell). Every other creature has exactly one
unconstrained body — the ragdoll ROOT, which needs no joint. Our planner
attaches unconstrained bodies with the atronach rock-joint template, which
carried `_SYNTH_FRICTION = 10.0`; `maxFrictionTorque` is an angular friction
torque, so a joint with 10 resists rotation hard enough that the chain through
it cannot collapse under gravity. **Vanilla creature ragdolls are friction 0
across the board (dog census: 42/42 `maxFrictionTorque` = 0.000000).**

The tell was the storm atronach: its ROCKS (the synthetic-jointed bodies)
tumbled correctly while its BODY stayed rigid, and its mainline spine/leg
joints are authored at friction 0 — the frozen links were the ones our
template gave friction to.

**Fix, BOTH sides:** `hkx_ragdoll._SYNTH_FRICTION = 0.0`, and in
`collision.py` the creature blend joints are now clamped to **0.0** instead of
being exempted from the clamp. The old comment there claimed "vanilla
skeleton.nif joints mix 10.0/0.5/0.01 so keep the authored value" — measurably
wrong: a census of the vanilla dog/wolf/sabrecat/skeever creature skeleton.nifs
is **89/89 constraints at exactly 0.000000**. Rock-joint LIMITS (cone 50,
plane +-90, twist +-5) stay: a sane vanilla-derived default for a joint
Oblivion never authored.

**Dead ends on the fall-over hunt — do not re-chase.** Nothing on the
geometry/keyframe side separates fallers from non-fallers: skeleton and zombie
have IDENTICAL free-at-death sets (`Head`, `L Hand`, `R Hand`) and 17 parts
each, yet zombie falls. Also falsified: joint-limit tightness (zombie falls
with a 1-5 deg spine vs skeleton's 15), keyframe percentages (80-83% in both
groups), mass ratios, SPHERE_INERTIA counts (boar falls at 25%, horse did not
at 23%), "a free body must be low enough to touch the floor" (10/18
mismatches), and synthetic joints blocking the load path (stormatronach's
mainline legs are unblocked). The horse was ALSO a false lead — reported
not-falling once, then confirmed falling on a retest, so its uniform 44-55
mass spread is NOT a defect.

<a id="ragdoll-root-locktranslation"></a>
### ★★★★ THE TELEPORT-ON-DEATH ROOT CAUSE (2026-08-08): `lockTranslation` on the ragdoll root's bone

**Symptom:** on death the corpse teleports — sideways, upward, or into the
ground — by a fixed distance, then settles (sometimes hovering).

**Root cause:** `lockTranslation` on an anim bone tells the engine "this
bone's translation never changes, use the reference pose". The ragdoll's ROOT
body drives its mapped anim bone's **translation** (that is how a corpse moves
as one rigid unit), so a LOCKED root bone means the translation is discarded
and snapped back to bind — displacing the corpse by exactly that bone's offset
the frame physics takes over. Vanilla ships `Canine_COM`, the dog ragdoll's
root bone, with `lockTranslation=false` for exactly this reason (bone 0
`NPC Root [Root]` is unlocked too).

`UNLOCKED_BONES` only listed `Bip01` / `Bip01 NonAccum`, so any rig whose
ragdoll roots at `Bip01 Spine0` or `Bip01 Pelvis` shipped a **locked** root.

**In-game census — 15/15 match with the offset, user-tested:**

| ragdoll root bone | lock | creatures | result |
|---|---|---|---|
| `Bip01 NonAccum` | false | scamp, rat, zombie, minotaur, skeleton | **no teleport** |
| `Bip01 Pelvis` | true | spriggan (0.29), lich (0.72) | teleports, small |
| `Bip01 Spine0` | true | mudcrab 10.3, boar 45, dog 55.8, goblin 66, lion 67, troll 74.8, deer 78, horse 106 | teleports by that exact distance |

**Fix (`hkx_skeleton.build_skeleton_xml`):** extract the ragdoll BEFORE
emitting the anim skeleton, then add `bones[parts[0].anim_index].name` to the
unlocked set. 16 creatures change; the 26 others (including every
confirmed-working one) are byte-identical.

**Dead ends ruled out on the way — do not re-chase:** the ragdoll→anim mapper
(root pair is `A0 → B<own bone>` with identity `aFromBTransform` on ours AND
vanilla — correct everywhere, working and broken alike); the ragdoll
`referencePose` root translation (making it actor-root-relative instead of
world measured as a pure NO-OP, since the broken rigs' `NPC Root` is already at
the origin); root-hub capsule size; mass/inertia scale; and "the ragdoll must
be rooted at anim bone 1" (below).

<a id="ragdoll-root-bone1-dead-end"></a>
### ✗ DEAD END (2026-08-08): "the ragdoll must be rooted at ANIM BONE 1"

**Symptoms:** on death the corpse teleports to a different frame of reference,
falls through the floor or floats above it, its limbs stay rigid, and the
PRN-attached parts (mountain-lion head) lose pick/activation geometry even
though the *standing* creature was fully selectable.

**What isolated it:** the user reported that the **rat** and the **scamp**
ragdoll correctly while the mountain lion and goblin do not. Nothing about
size, mass, capsule volume or root-hub proportion separates those two groups —
but this does:

| creature | ragdoll root part | anim bone | result |
|---|---|---|---|
| rat, scamp (+22 more) | `Bip01 NonAccum` | **1** | **correct** |
| mountainlion, goblin, dog, bear, boar, deer, horse, imp, mudcrab, sheep, troll | `Bip01 Spine0` | **2** | broken |
| lich, spriggan, mehrunesdagon | `Bip01 Pelvis` | 2 | broken |
| landdreugh / willothewisp | `Spine01` / `ContainerGoo01` | 16 / 23 | broken |

**Vanilla contract** (dog `skeleton.hkx`, mapper `#0121`): the ragdoll
skeleton's root bone `Ragdoll_Canine_COM` maps to **anim bone 1**
(`Canine_COM`, the immediate child of `NPC Root [Root]`) with an
`aFromBTransform` of identity. The ragdoll root is ALWAYS the child of the
actor root — and that is precisely the premise our mappers rely on when they
emit identity `aFromBTransform` for every pair.

`extract_ragdoll` roots the tree at whichever authored body has no outgoing
constraint. On Oblivion rigs that is often `Spine0`, up at z=50–66. The
ragdoll skeleton's root then sits at the *spine* while the engine composes the
ragdoll pose relative to the ACTOR root, so the whole ragdoll is displaced by
the `NPC Root → Spine0` vector the instant physics takes over — lion
(0,−40.5,+53.5), goblin (0,−6.2,+65.8). That is the teleport; the displaced
capsules then sit below or above the floor (clip / float) and no longer cover
the rendered body, so the attached parts have no pick geometry. The rat and
scamp escape it only because their authored root already *is* bone 1.

**REVERTED — the whole theory was wrong.** Vanilla's bone 1 `Canine_COM` is at
world z=59.3 (up in the body); the working scamp/rat have `NonAccum` as a real
trunk bone, while lion/boar/dog have `NonAccum` at the FEET (0,0,0) with
`Spine0` as the trunk. So "bone index 1" was a coincidence of where `NonAccum`
sits, and re-targeting moved the trunk body's FRAME to the ground — corpses
stopped ragdolling and stood upright. The real invariant is
[`lockTranslation`](#ragdoll-root-locktranslation). Three variants were built
and all three broke it:

**(historical) Fix (`_ensure_root_at_bone1`): RE-TARGET the existing root body
onto anim bone 1 — do NOT add a body.** The part count, the constraint tree and every
authored mass stay exactly as Oblivion wrote them; only the root part's
`anim_index` moves from the trunk bone to bone 1, with its capsule and COM
re-expressed in bone 1's frame so the collision stays put in world space. Each
child constraint's PARENT-side data (`piv_b`, `rows_b`) is mapped through the
same delta; child-side data is untouched.

**Two wrong versions of this fix shipped first, both user-confirmed broken —
do not reintroduce either:**

1. **Insert a hub part whose capsule spans bone 1 → old root.** That is a
   67-unit-long, r=16.8 vertical bar running through the whole creature. It
   enclosed the body, so corpses could not fall over and **just stood
   upright**. Vanilla `Canine_COM` is r=15.35 with a segment of only 2.91 — a
   compact hub *at* the bone, never a bridge to the ground origin.
2. **Insert a compact hub at the trunk.** Still wrong: the hub came out an
   exact DUPLICATE of `Spine0` (same radius, length, mass, position), doubling
   the trunk mass and adding a synthetic joint the authored rig never had.
   Vanilla rigs have ONE trunk body — the rat/scamp `NonAccum` root is a
   genuine authored body with a separate `Spine` below it, not a twin.

After the fix all 40 ragdoll-bearing creatures root at anim bone 1, every part
count is byte-identical to before the change, and the emitted mapper starts
`A0 → B1` matching vanilla. (`ghost` and `wraith` have no extractable ragdoll
at all — `parts is None` before and after.)

Pre-existing pivot mismatches, NOT caused by this (verified byte-identical
with the fix disabled): lich `Bip01 Head` 2.93 units; landdreugh's 16 leg
constraints 0.2–0.9 units.

Pre-existing, NOT caused by this change: the lich's authored `Bip01 Head`
joint has a 2.93-unit pivot mismatch (byte-identical with the fix disabled).

<a id="keyframe-bone-sets"></a>
### ★★ Contributing cause (2026-08-08): every ragdoll bone was keyframed

**Symptoms (all four from one cause):** on death the corpse (1) teleports to a
different frame of reference, (2) has rigid limbs that never flop — exactly
like the rigid `prisoncellchains01.nif`, (3) falls through the floor or floats
above it, and (4) loses pick/activation geometry on the PRN-attached parts
(mountain-lion head), even though the *standing* creature was fully
selectable.

**Root cause:** the three `hkbBoneIndexArray`s in the generated behavior graph
were all `list(range(ragdoll['parts']))` — **every** ragdoll bone.
`hkbKeyframeBonesModifier` **PINS** each listed ragdoll body to the animation
pose, and a pinned body is immovable by the solver *and generates no
contacts*. With all of them pinned:

- nothing can flop (rigid limbs);
- `BSRagdollContactListenerModifier` never fires, because contact requires a
  dynamic body — so the `Ragdoll` release never comes from contact (the
  earlier "the contact listener never fired for our keyframed bodies" note was
  this bug, worked around with a clip trigger instead of fixed);
- `WORLD_FROM_MODEL_MODE_RAGDOLL` derives worldFromModel from a root body that
  is itself keyframed to the anim pose — a circular definition that resolves
  to the raw bind transform, snapping the corpse (teleport);
- the pinned bodies hold the bind pose while the character controller is
  removed, so the pick geometry sits where the bind pose is, not where the
  corpse is drawn — worst at the extremities, i.e. the attached parts.

**Vanilla dogbehavior census (22-body dog ragdoll) — none is `range(n)`:**

| array | modifier | count | contents |
|---|---|---|---|
| `#0122` | `KeyframeFullRagdoll` (death state 3) | **18/22** | all EXCEPT the deepest limb leaves (LBackLegToe, RFrontLeg2, L/RFrontLegPalm) |
| `#0134` | `KeyframeLowerBody` (LIVE root state) | **17/22** | all EXCEPT the tail chain, Neck2 and Head |
| `#0120` | `CollisionListener.bones` | **8/22** | limb ROOTS + Spine1/Spine3/Neck2/Head — no toe/palm tips, no tail |
| `#0126` | `DriveRagdollRB.bones` | **0** | empty == all bodies |

The splits are load-bearing: at death the limb *tips* are already free so
gravity gets a purchase; while alive the tail/neck/head hang free so a living
creature's tail wags (vanilla's live modifier is literally named
`KeyframeLowerBody`, not `KeyframeAllBones`).

**Fix:** `hkx_ragdoll._keyframe_bone_sets(parts)` derives all three
generically from ragdoll tree topology + bone names and returns them via
`ragdoll_info()` as `keyframe_full` / `keyframe_lower` / `contact_bones`;
`hkx_behavior` consumes those instead of `range(n)`. Measured against vanilla
(dog 81%/77%/36%), our output lands at 80–87% / 55–88% / 38–66%. Bone-name
matching is by WHOLE WORD (`_bone_words`), never substring — a plain
`'ear' in name` also matches "For**ear**m" and set every forearm loose.

Regression check: no `hkbBoneIndexArray` feeding a keyframe modifier or the
contact listener may ever equal `range(parts)`.

<a id="root-bone-not-identity"></a>
#### Measured, NOT the ragdoll bug: 33/42 non-identity `NPC Root [Root]` (clips fixed, skeleton not)

Clip-side this is solved — every animation writes bone 0 as identity, see
[the accum root contract](asset_convert_falloutnv.md#accum-root-identity).
The skeleton's own referencePose[0] below is still the NIF's `Bip01`.

**This is NOT the cause of the broken corpses** — the rat is in the
non-identity group and is one of the two creatures that ragdoll *correctly*,
while the mountain lion and goblin are identity-rooted and broken. The real
cause is [the ragdoll root bone](#ragdoll-root-at-bone1). Kept here as a
separate real deviation from the engine contract, unfixed.

Vanilla requires the anim skeleton's bone 0 `NPC Root [Root]` to be **exactly
identity** (dog referencePose[0] = t(0,0,0) q(0,0,0,1); it is the node the
engine equates with the reference's world position, at the actor's ground
origin). Oblivion's `Bip01` root carries an **arbitrary authored bind
transform**, and `BONE_RENAMES` renames it in place without normalizing:

| creature | `Bip01` bind translation | rotation |
|---|---|---|
| bear, boar, deer, dog, goblin, mountainlion, slaughterfish, troll, willothewisp (9) | (0,0,0) | identity ✅ |
| daedroth | (0,0,**101.96**) | 90° |
| frostatronach | (0,−6.42,**89.14**) | 90° |
| mehrunesdagon | (0,0,**691.92**) | 90° |
| rat | (0,**−20.01**,**27.29**) | ~90° |
| …29 more | z 13.6–105.2 | mostly 90° |

Census: `for p in export/<plugin>/meshes/creatures/*/skeleton.nif:
load_skeleton_bones(p)[0]`. The rat is the extreme case — its ragdoll ROOT
part is `Bip01 NonAccum` (the motion-accumulation node) rather than a real
trunk bone like every other creature's `Bip01 Spine0`, and its whole skeleton
sits at (0,−20,+27.3) instead of the origin.

This is a real deviation from the engine contract and a plausible second
contributor to death-frame misplacement on those 33 creatures. It was NOT
changed together with the keyframe fix: normalizing the root means
re-expressing every bone transform, every animation track and every skinned
mesh bind, which would touch the 9 creatures that currently work. Do it as its
own scoped pass with its own in-game verification — do not bundle it.

<a id="ragdoll-inertia-root-cause"></a>
### THE RIGID-RAGDOLL THEORY (2026-08-08): ill-conditioned inertia tensors

(Superseded as the root cause by the keyframe-bone-set bug above, but the
capsule-derived tensor is kept: it is closer to vanilla than Oblivion's
authored diagonals either way.)

Converted creatures died with a **rigid** ragdoll (limbs never flopped) that
**teleported, fell through the floor, and lost collision on its attached
parts** — all on the frame physics takes over, while the live creature was
perfect. Four sessions of static audits (bind pose, mappers, constraints,
friction, filters, motion system, body transforms) all found the ragdoll
byte-equivalent to vanilla, because they never compared the **inertia
tensor** — the one field that was wrong.

`extract_ragdoll` carried Oblivion's authored inertia diagonals through
verbatim (×49). Oblivion's values are wildly ill-conditioned: our shipped
tensors hit **32×** principal-axis anisotropy on the forearm, 20× on the
thigh, 15× on spine2 — against vanilla Skyrim's **worst creature body at
6.6×**. A badly ill-conditioned inertia on a constrained ragdoll body makes
Havok's joint solver **diverge**: the limp ragdoll stays rigid, and the
destabilised simulation island snaps to a fallback transform and drops out of
collision. Two vanilla-parity gaps compounded it — ours emitted every body
`MOTION_BOX_INERTIA` (vanilla uses `MOTION_SPHERE_INERTIA` with isotropic
inertia on the ~4 round bodies: the COM/torso hub and the tiny leg-tip caps),
and the anisotropy was unbounded.

**Fix (`asset_convert/havok/hkx_ragdoll.py`):**
- `_capsule_inertia(shape, mass)` computes each body's tensor analytically
  from its capsule (solid cylinder + two hemisphere caps) instead of trusting
  Oblivion's diagonal.
- The principal-axis ratio is clamped to `MAX_ANISO = 6.5` (vanilla's
  ceiling) — even the *exact* capsule tensor of a long thin limb is ~31×, so
  the ellipsoid is fattened while keeping its orientation.
- `_add_rigid_body` emits `MOTION_SPHERE_INERTIA` + isotropic (min-axis)
  inertia for a "round" body (`seg_len < 0.8·radius`), else `BOX_INERTIA`.
  Dog result: 22 BOX + 4 SPHERE (vanilla's exact split), worst anisotropy
  6.5 (was 32).

Diagnostic: decompile a converted `skeleton.hkx` and read each
`hkpRigidBody`'s `inertiaAndMassInv` — any body whose max/min of the first
three components exceeds ~7 is the regression.

<a id="ragdoll-ab-bisect"></a>
### Death-ragdoll A/B bisect ESPs (2026-08-08 — superseded by the inertia fix above; kept for method)

The animationdata index fix and the `Ragdoll` release trigger below are real
contract fixes but did NOT fix the in-game ragdoll (user-confirmed): with the
release firing, corpses teleport and fall through the floor; with it absent
they freeze standing (stable, controller still present). **The failure is
therefore isolated to the ragdoll handover itself** — whatever
`AddRagdollToWorld` + `Fully Ragdoll` produce is wrong at runtime even though
skeleton.hkx / skeleton.nif / behavior / RACE all verify vanilla-contract
clean offline (do NOT re-audit them; three sessions have). Three test ESPs
exist in `output/` targeting `TES4SEUshnarDogRace` (dog rig — spawn via
console, kill, observe the corpse):

| ESP | Swaps in | Corpse ragdolls properly ⇒ | Still broken ⇒ |
|---|---|---|---|
| `TES4AB_AllVanilla.esp` | vanilla canine behavior+skeleton+body | records/cache exonerated; fault in generated assets | fault in records/cache side (or engine needs something per-race we lack) |
| `TES4AB_VanillaBehavior.esp` | vanilla behavior project only (our NIFs) | our project stack (hkx/cache) at fault | our skeleton.nif/body side at fault |
| `TES4AB_VanillaNifs.esp` | vanilla skeleton.nif+body only (our project) | our NIF side at fault | our project stack at fault |

(Judge ONLY death/ragdoll behavior; live animation will look wrong in the
mixed arms — bone names don't match across rigs.)

<a id="animdata-index-contract"></a>
### THE 2026-08-08 DEAD-RAGDOLL ROOT CAUSE: animationdata clip indices were clip ordinals, not file indices

**Symptom (persistent across ~a dozen graph/physics-side fixes that changed
nothing):** on death the corpse teleported up/sideways, limbs stayed rigid,
and the body fell through the floor.

**Root cause (`animation_data.py project_block_lines`):** the second line of
an animationdata clip block is the index into the character hkx's
`hkbCharacterStringData.animationNames` — the **deduplicated animation FILE
list** — but the emitter wrote `enumerate(manifest['clips'])` ordinals.
Clips and files stay aligned only until the first clip that SHARES a file
(CombatStance reuses idle.hkx), after which every index is off by one, and
every clip past the file count is **out of range**: all the parametric gait
children and `FullyRagdollPose`, the death-state pose source. An
out-of-range clip generator never binds, so the death states ran with a
dead pose source and the whole ragdoll handoff collapsed — regardless of
how correct the behavior graph, skeleton.hkx, skeleton.nif, RACE records,
character file and 64-bit serialization were (each was verified
vanilla-equal during the 2026-08-08 audit; the corruption lived only in the
cache text). Live creatures LOOKED fine because the first six clips (idle +
locomotion, one file each) were correctly numbered; the desync quietly made
each attack play the NEXT attack's file and the run gait play the
aware-vocal clip. `motion_block_lines` had the same bug — root-motion
blocks are keyed by animation index, one per FILE, not one per clip.

Fixed by `anim_file_index()` (mirrors the character emitter's
`dict.fromkeys` dedupe exactly). **Audit with
`python tools/validate/animdata_index_check.py`** after touching `animation_data.py`,
`clip_meta` composition, or the character animation list; the older
`animcache_validate.py` checks only the grammar and passed this corruption.

Note on the earlier "Resource Data tree is load-bearing" claim (2026-08-07,
above): ck-cmd's `build_skeleton_from_ragdoll` — the tool Skyblivion's own
working creatures come from — ships an **empty** `hkMemoryResourceContainer`
as Resource Data. The per-part tree matches vanilla and is kept, but it
cannot have been the ragdoll gate; the animationdata index corruption was
present under every experiment of that period.

<a id="animdata-plugin-collision"></a>
<a id="runtime-animation-cache-composition"></a>
### Runtime animation-cache composition (CreatureRuntime.dll)

**Code:** `tes_runtime/creature/`, `asset_convert/havok/animation_data.py`
(`write_fragment`, `compose_animationdata`, `compose_animationsetdata`).
Fragment schema: [tes_runtime_fragments.md](../reference/tes_runtime_fragments.md).

`animationdatasinglefile.txt` and `animationsetdatasinglefile.txt` are ONE
global file each, so a converter that adds projects used to rewrite the whole
file. That single-owner design failed in three measured ways:

- Two top-level plugins (Oblivion.esm and Nehrim.esm) each shipped a rival
  copy; whichever the mod manager installed last de-registered the other's
  creatures, which then froze in their idles (confirmed in game 2026-08-07).
- A child plugin built before its master had nothing to write through to,
  and a master installed before the child was converted kept a stale copy.
- `animdata_index_check` reported out-of-range indices with a perfectly
  correct `anim_file_index()`, because the block and the character hkx came
  from different plugins: Morrowind_ob's clannfear is 27 clips / 21 files,
  Oblivion's 23 / 17, so building Morrowind_ob last put a 21-file block on a
  17-file hkx (6 projects mismatched, 13 out-of-range indices, 2026-08-10).
- Nemesis and Pandora regenerate both files wholesale; a build-time patch
  over Nemesis output broke the moment the user re-ran Nemesis. Pandora's own
  README states custom projects are "Not yet implemented", so neither can
  register a brand-new project.

The converter now writes **only its own** projects to one fragment per
plugin (`SKSE\Plugins\CreatureRuntime\animation\<plugin>.json`), and `CreatureRuntime.dll`
composes `vanilla base + every fragment in Data` in memory at the moment the
engine parses each file. Load order and install order stop mattering, and a
Nemesis/Pandora-generated loose singlefile becomes the base the fragments are
appended to instead of a competitor for the path.

The engine facts this rests on (GOG/AE 1.6.659, translated through the
Address Library so the DLL never hardcodes an RVA):

| Fact | Evidence |
|---|---|
| The two path strings live in one global each (`0x2fb8828`, `0x2fb8840`), read exactly once: `0x4f7347` in the AnimData parser (`0x4f7280`, id 32571) and `0x4fb43d` in the AnimSetData parser (`0x4fb3c0`, id 32624) | rip-relative xref scan |
| Both parsers are called back to back from `0x501f40` (id 32719), each guarded by a null check on a cached global: a one-shot, once-per-process init | disassembly |
| Each parser opens its file through the shared resource-open helper `0xc7e2d0` (id 69839): `rcx` = path, `rdx` = out `BSResource::Stream*`, `r8b`/`r9` = 0, returns 0 on success | disassembly of both parsers |
| The stream is refcounted in one state word (count in bits 12+, `lock cmpxchg` ±0x1000; released with `vtable[0](this, 1)` at zero) and carries `totalSize` at `+8`. **That word is at `+0xc` on 1.6.659 and Skyrim VR but `+0x10` on 1.6.1170** — a memory stream that kept text at +0x10 had its data pointer AddRef'd, the parser read 14 bytes of garbage and every project (DefaultMale included) went unregistered: all actors froze. `DetectStreamLayout` now reads the offset off the parser's own `lock cmpxchg [rcx+disp8], edx` | wrapper ctor `0xcb0a10` (id 71015; `0xd3c8a0` on 1.6.1170, `0xcbc5a0` VR), parser teardown `0x4f7700`; live 1.6.1170 disassembly |
| Skyrim VR 1.4.15 has the same parsers (`0x4ec580` / `0x4f0860`), open helper (`0xc89d60`), vtable slots and the 659 stream layout; its prologues differ, so `ids.h` carries VR signatures as `|` alternates and `VersionDb::Load` refuses AE-space ids on any pre-AE runtime. `SKSEPlugin_Query` is exported for SKSEVR / SKSE 2.0.x discovery. Unpacked with a third-party unpacker (`SkyrimVR.exe.unpacked.exe`): .text entropy 6.37 vs 8.00 packed | static disassembly of the unpacked VR exe |
| The parser wraps it in a `BSResourceNiBinaryStream` (`0xcb0a10`), sets flag bits `0xe`, calls `vtable[1]` (DoOpen), then reads lines with `0xcb0e40` (id 71022; buffer 0x104, delimiter `\n`) which pulls ONE byte per `vtable[6]` (DoRead) call and stops when `read == 0`; teardown clears `0xe`, calls `vtable[2]` (DoClose), `0xcb0be0` (id 71016) and releases | disassembly |

So the DLL patches the single `call` to the helper inside each parser (found
by scanning the resolved parser body for the `E8` whose target is the resolved
helper — self-validating on any build). Its replacement calls the ORIGINAL
helper for the vanilla path, reads the base through the engine's own wrapper
and line reader, appends every fragment with the same dedupe-by-name rule
`compose_animationdata` uses, and hands back a memory-backed stream whose
vtable implements exactly the slots measured above. When no fragment exists
it returns the original stream untouched.

**The composition is safe to do at runtime** because the old merge was
already pure append, order-independent and dedupe-by-name; the Python
`compose_*` is the DLL's spec and `test_cpp_composer_matches_python` runs
`tes_runtime/compose_test.exe` (the DLL's own composer) against it byte for
byte, append splices included. Measured against the last build-time merge
(256 projects across every output plugin, composed in the old sorted-union
order): the animationdata file is byte-identical through line 174,278 of
327,590, where the first divergence is a project whose manifest on disk had
been regenerated since that merge (block 1,411 vs 1,474 lines) — a stale
input, not a composition difference. The same run exposed an FNV clip
(libertyprime `mtforward`) whose NiTextKey holds two `Sound:` keys joined by
CRLF; emitted verbatim it split the trigger line on the wrong colon and
desynced every project after it. `parse_kf_events` now splits multi-line
keys.

### ★★★ THE ROOT CAUSE OF "SCAMPS NEVER CAST / CAN'T MELEE": plugin path collision (2026-08-23)

Creature identity was the bare leaf folder name in ONE shared
`meshes\actors\tes4\<folder>\` tree. Oblivion's `scamp` and Morrowind_ob's
`scamp` (the Morrowind scamp — 75 bones, 2 attack clips
`handtohandattackrighta/b`, no cast clips, its own `0scampSmoan` sound) are
**different creatures** that wrote the same path, the same
`tes4scampproject` name and the same `tes4scampbehavior.hkx`. Data can hold
one; whichever plugin was deployed last won for *every* plugin.

Proven from the running game, not inferred: with the bridge, hooking
`hkbStateMachine::handleEvent` showed `sae Spell_FireForget_LH` on a Stunted
Scamp (Oblivion.esm actor) reached **zero** state machines while
`equipStart_H2H` reached five — the event died at
`BShkbAnimationGraph::SendEvent`'s name→id lookup. Dumping that map live
(`BShkbHkxDB::ProjectDBData` +0xc8, keyed by interned BSFixedString) gave
52 names: no `Spell_FireForget_LH`, no `Magic_Pre_Out`, none of Oblivion's
seven `attackStart_TES4_*` events, but `attackStart_TES4_handtohandattackrighta`
and `SoundPlay.TES4_0scampSmoan_SNDR` — Morrowind_ob's graph, loaded for an
Oblivion actor. So the engine was sending cast and attack events the loaded
graph simply did not have: `IsCasting=1` forever, no animation, no melee.

**Fix — one project per plugin, like Skyrim itself** (`hkx_behavior.
project_layout`, `creature_pipeline.plugin_namespace`):

```
meshes\actors\tes4\<namespace>\<folder>\tes4<namespace>_<folder>project.hkx
                                        characters\tes4<namespace>_<folder>character.hkx
                                        behaviors\tes4<namespace>_<folder>behavior.hkx
animationdata\tes4<namespace>_<folder>project.txt       (and its setdata dir)
```

`namespace` = plugin file stem, lowercase `[a-z0-9_]` (`oblivion`,
`morrowind_ob`, `nehrim`, `dlcshiveringisles`). The manifest now carries
every path (`project_hkx`, `behavior_hkx`, `body_dir`, `skeleton_nif`) and
the import side reads them instead of rebuilding `Actors\TES4\<folder>`
strings — RACE MODL/ANAM, ARMA MOD2, BPTD, and the IDLE DNAM that the engine
matches creature idle roots by (the CK's "resolve root behavior name" is
`<project dir> + behaviorPath + behaviorFilenames[0]`, so DNAM must equal the
shipped behavior path exactly). Record EditorIDs and every FormID key stay
on the leaf name: **no FormID drift** (`test_formid_determinism` green).

The singlefile union is now keyed on the (unique) project name, so every
plugin's block registers and no winner is chosen. `convert_creatures` also
deletes any pre-namespace `actors\tes4\<folder>` tree it finds in its own
output, so a full-folder deploy cannot reintroduce the collision — but the
user's Data folder still holds the OLD flat `actors\tes4\<folder>` copies
from every plugin; those must be removed by hand once, or the game keeps
loading them for nothing (they are no longer referenced by any record).

The `IdleStop` root wildcard was fixed in the same pass (vanilla routes
`idleStop` only out of idle states; ours yanked any state — including a cast
— back to Default). Keep both.

<a id="ragdoll-less-death"></a>
<a id="ghost-dissolve"></a>
### Ghost/wraith death dissolve — SOLVED with Skyrim's native ash pile (2026-08-26)

**Symptom (in-game):** a killed ghost stayed upright at standing height for
ever, and never left a pile of ectoplasm.

**Diagnosis.** Oblivion's ghost never falls over: `ghost/death.kf` keeps
`Bip01 NonAccum` at standing height for the whole 1.17 s clip (Z 65.01 ->
66.03, measured) and the accumulation bone only slides back in Y. The
*disappearance* is 47 non-transform controlled blocks that a Havok clip
cannot carry, so `kf_decode` drops them all:

| channel | nodes | what it does |
|---|---|---|
| `NiVisController` | `SkinAttachment`, `AttachmentsBip`, `AttachmentsHead`, `Attachments{Left,Right}Hand`, `AttachmentsShrink` | hides the body, reveals the ectoplasm |
| `NiGeomMorpherController` | `Shrinker:0` (Base->Shrunk), `Bip01 ectoplasm:0` | collapses the blob |
| `NiAlphaController` | `Shrinker:0`, `Bip01 ectoplasm:0` | fades it out |
| `NiPSysEmitterCtlr` | 10 `PArray*` | the wisp burst |

Authored timeline: body visible to t=0.33 -> **t=0.40 body hides, shrink blob
appears** -> t=0.67 ectoplasm puddle appears -> t=1.00 blob goes. With those
channels gone, no ragdoll (`has_ragdoll=False`) and a `Death` state with no
end trigger, the graph held the clip's last frame.

<a id="ghost-dissolve-solution"></a>
### <a id="pile-activation-phantom"></a>The pile's activation volume is a PHANTOM, not a rigid body

Every vanilla ash pile is built the same way (`ashpileghost01`, `ashpile01`,
`ashpileghostblack`, byte-read from `references/Skyrim Meshes`): a child NiNode
`Box01` carries `bhkSPCollisionObject`(flags 129) -> `bhkSimpleShapePhantom`
(layer 15, NONCOLLIDABLE) -> `bhkTransformShape` -> `bhkBoxShape`, the
transform shape lifting the box over the mesh (vanilla ghost pile: 64x64x16
game units, raised z 0..16).

A fixed `bhkRigidBodyT` on the same layer 15 was tried first: it shipped with
the box measured correct (half-extents 10.4/10.4/2 on the pile's own geometry)
and **the pile was still unselectable in game** — the crosshair pick never sees
the body, only the phantom.

The box covers the FULL geometry extents and the Z half-extent floors at 8 game
units, vanilla's own pick-box thickness, so a flat puddle still has a
comfortable crosshair target. The float block layout is copied from a real
Oblivion-authored phantom (`ctrigtripwire01.nif`): 7 zeros, then three
`[1,0,0,0,0]` rows. BSXFlags bit 1 (Havok) is what tells the engine the static
has collision to trace against at all — without it the converted pile is inert
even with a phantom.

**The box is written in OBLIVION havok units**, because `convert_nif` runs
collision through the usual Oblivion->Skyrim rescale afterwards
(`collision._HAVOK_SCALE = 0.1`). Oblivion havok -> game units is x7, so a
game-unit extent is divided by 7 and ends up correct after the x0.1. Writing
Skyrim-scale values instead produced a box exactly 0.10x the geometry on every
axis — the double-scale that measurement caught.

The holder's own `bhkCollisionObject` is **not** reusable: it belongs to the
living creature's rig (a limb proxy), so it is the wrong size and in the wrong
place. Measured on the shipped meshes it covered 38% of the ghost pile's width
at 2.3x its height, offset 10 units sideways, and just 4% of the wraith pile's.

### <a id="pile-transform-baking"></a>Baking the pile where the death clip leaves it

    final = parent_of_holder_world
          + holder_local_on_the_clips_last_frame
          + (shape_rest_world - holder_rest_world)

The last term keeps the shape's offset relative to its holder; the middle term
is where the clip actually parks the holder. Both source creatures land on the
ground this way (ghost pile world Z 6.7..12.9, wraith 1.6..16.6, Scene Root 0).

Two traps, both measured:

- **Dedupe by identity.** pyffi's `tree()` yields a block once per reference and
  the ghost's ectoplasm shape is referenced twice; transforming it twice moved
  the pile by the clip offset TWICE (Z 21.2 instead of 10.6).
- **Write the composed world transform straight onto the node** rather than
  round-tripping the matrix. The ghost's ectoplasm shape has a 0.57 SCALE baked
  into its rotation rows and `set_transform()` re-decomposes that, so arithmetic
  on `m_43` did not survive — again Z 21.2 instead of 10.6.

The pile is then centered on its own origin in X/Y. Whatever offset survives is
drift inside the creature's rig (the ghost's from the death clip, the wraith's
from the shape's authored rest position), and a placed object must straddle the
point `AttachAshPile` drops it at, which is also the point the engine builds the
activation target around. Z is left alone: that is the authored ground drop.

### <a id="merged-shapes-stay-at-the-root"></a>Merged shapes stay at the ROOT

Do NOT hang a skinned shape off its attachment bone. The engine applies the
shape's parent chain ON TOP of the skinned result, so a body under
`SkinAttachment` (a child of the animated `Bip01 NonAccum`) gets that animation
twice and leaves the view entirely — reported in game 2026-08-26 as the ghost
losing its whole body while still alive, with only the skeleton-owned smoke
left. Vanilla agrees: the working dog merge keeps `WolfBody` at the root, and
Oblivion's own part NIFs are standalone roots the engine attaches at runtime,
never children inside a mesh file.

The attachment node still matters for REST visibility: the authored hidden bit
is carried onto the shape (the shrink blob must not show on a living ghost)
without moving it.

### <a id="vis-gated-effect-shapes"></a>The merge drops parent `NiVisController`s

The merge lifts shapes to the root and drops every parent, so a
`NiVisController` sitting on a shape's PARENT node does not survive.

**This is NOT what made the ancestor ghost's black sphere** — that was the
missing refraction shader
([asset_convert_shader.md](asset_convert_shader.md#refraction-surfaces)).
Carrying the controller onto the shape was tried and REVERTED: it changed
nothing on screen, because nothing binds the interpolator. Neither the source
NIF nor the `.kf` files contain a `NiControllerManager` or any visibility
track, so the blend interpolator stays unbound (`bool_value 2`) forever.
Vanilla drives these from an embedded `NiControllerManager` we have no source
for. Do not re-try this without first finding what would bind it.

**The 80-bone cap runs after grafting.** SSE renders a skinned shape by
memcpy'ing one 3x4 matrix per skin bone into a fixed 80-matrix buffer (shadow
pass), so >80 bones is a CTD (imp: 85, in-game verified 2026-07-10). The merge
of the lightest leaf bones into their parents must run after grafting because
only the merged rig has bone hierarchy — Oblivion part NIFs store bones flat —
and it invalidates the parts' `NiSkinPartition`s, so those are regenerated.

### <a id="creature-mesh-merge"></a>✅ THE FIX: `Actor.AttachAshPile` — Skyrim does this natively

**Skyrim dissolves creatures into piles of goo exactly like Oblivion, and
ships a GHOST-tinted pile for it.** The pieces were already in the engine:

- `Actor.AttachAshPile(Form)` — native Papyrus. Drops a non-lootable pile at
  the actor's feet which, when activated, **passes the activation onto the
  actor**, so the corpse's inventory stays reachable. The CK wiki's own
  example for the function is a **spectre**.
- `DefaultAshPileGhost` — ACTI `0x00101048`, `Effects\AshPileGhost01.nif`.
  Vanilla also ships `DefaultAshPileDarkGhost` (`0x0010C649`) and
  `DefaultAshPileGhostBlack` (`0x0010D6EF`).

So the conversion is: keep the authored death ANIMATION, drop the pile as it
plays, then take the body out of view.
`script_convert/static_scripts/TES4_GhostDissolve.psc` does exactly that --
`AttachAshPile(AshPile)` on `OnDying`, `Utility.Wait(DeathAnimSeconds)`, then
`SetScale(0.01)`.

<a id="ghost-pile-is-oblivions"></a>
**THE PILE IS OBLIVION'S OWN, NOT `DefaultAshPileGhost`.** `AttachAshPile`
takes any base object, so the importer passes a STAT built from the ectoplasm
geometry lifted straight out of the creature's own `skeleton.nif`:

| creature | node the death clip reveals | geometry | verts |
|---|---|---|---|
| ghost | `AttachmentsBip` | `Bip01 ectoplasm:0` | 47 |
| wraith | `Attachments` | `Cloak06:0` (a flat slab UNDER the body -- its remains, despite the name) | 278 |

`creature_mesh.extract_death_pile` lifts the subtree, bakes it where the death
clip leaves it, and the pipeline runs it through `convert_nif` (the raw
extract is still Oblivion-format uv2=11 and SSE cannot load it -- the shipped
piles are uv2=83 with `BSLightingShaderProperty` + `NiAlphaProperty`).
`creature_dissolve._build_pile` wraps each in an ACTI (a STAT
cannot be activated — all six vanilla `DefaultAshPile*` are ACTI) that the
race's dissolve ability then binds
([why a race ability](tes5_import_actors.md#ghost-dissolve)). Skyrim's `DefaultAshPileGhost` survives only as the
fallback for a dissolving creature whose skeleton carries no pile.

<a id="pile-acti-record-fields"></a>
**THE PILE ACTI'S OBND IS READ FROM THE SHIPPED MESH, NEVER GUESSED.** The
engine builds the activation target from OBND, so it must match the geometry
the player sees. A guessed symmetric box put the click target beside the
visible pile in game ("I still can't activate the ectoplasm on the ground"),
and no single fixed size can serve both piles: the ghost's is ~21 units
across, the wraith's ~92. `creature_dissolve.pile_mesh_bounds` reads the emitted NIF;
`extract_death_pile` centers the mesh on its own origin in X/Y, so the bounds
are symmetric there and carry the real Z range. Only when the mesh cannot be
read does the record fall back to the `(-24,-24,-4)→(24,24,16)` box.

The other two required fields follow `DefaultAshPileGhost` (0x00101048)
verbatim: `PNAM` is the marker color, which xEdit marks `SetRequired`, and
`FNAM` is a U16 flag word of 0 — neither "No Displacement" nor "Ignored by
Sandbox". `FULL` is the crosshair prompt (see
[the phantom section](#ghost-pile-phantom) for why a nameless ACTI is
unclickable); ours reads "Ectoplasm", for what the player sees.

<a id="ghost-pile-phantom"></a>
**THE PILE'S CLICK TARGET IS A `bhkSimpleShapePhantom`, NOT A RIGID BODY.**
Byte-read from `references/Skyrim Meshes/meshes/effects/ashpileghost01.nif`
(ashpile01 / ashpileghostblack are the same shape): a child NiNode `Box01`
carries `bhkSPCollisionObject(flags 129)` → `bhkSimpleShapePhantom(layer 15
NONCOLLIDABLE)` → `bhkTransformShape(radius 0.1, z +0.1143)` →
`bhkBoxShape(0.4572, 0.4572, 0.1143)` — a 64×64×16 game-unit box raised to
z 0..16, with BSX 147. That is the only collision in the file. The
crosshair pick sees the phantom; it does NOT see a fixed `bhkRigidBodyT` on
the same layer: the first shipped version used one, measured correct on the
shipped mesh (half-extents 10.4/10.4/2 game units on the pile's own
geometry, body at z 10.2, ACTI OBND `(-11,-11,8)→(11,11,12)` read from the
mesh) — and the in-game report was still *"hitbox incredibly small and
offset from the ectoplasm"* (the tiny target was something else nearby,
presumably the 0.01-scaled corpse). `_fit_pile_collision` now builds the
vanilla chain verbatim, box = the FULL geometry extents with the Z
half-extent floored at vanilla's 8 units. **The phantom alone did not fix
it either** ("hitbox still nonexistent"): the ACTI had NO `FULL`, and a
nameless activator gets no crosshair rollover and cannot be activated by
the player at all — vanilla `DefaultAshPileGhost` is named. The record now
carries `FULL = "Ectoplasm"`. *Unconfirmed in game.* The extract writes it in Oblivion
havok units (÷7) and `collision._convert_collision`'s existing
`bhkSPCollisionObject` path (the trap-tripwire route) rescales the transform
shape and box ×0.1; layer 15 is an identity remap. The phantom float block
is copied from a real Oblivion-authored phantom (`ctrigtripwire01.nif`).

**Placement is computed, not guessed:**

```
final_world = parent_of_holder_world
            + holder_local_on_the_clip's_LAST_frame
            + (shape_rest_world - holder_rest_world)
```

Three traps, all hit in one session: (1) a *delta* leaves the wraith floating
at world Z 43-58, because its holder sits at a CONSTANT clip value so the
delta is zero; (2) using the clip value as a raw offset raises the ghost to
Z 17-24, double-counting the shape's rest position; (3) pyffi's `tree()`
yields a block once PER REFERENCE and the ghost's ectoplasm is referenced
twice, so an un-deduped loop applies the offset twice (Z 21.2 instead of
10.6). With all three handled the ghost pile lands at world Z 8.4-11.9 and
the wraith's at 1.6-16.6, with `Scene Root` at 0 -- both on the ground.

<a id="ghost-pile-no-disable"></a>
**NEVER `Disable()` THE CORPSE -- THE PILE IS ITS ENABLE CHILD.** The first
shipped version called `DisableNoWait(true)` and the in-game report was *"the
ectoplasm pile appears but then it also fades away"*. An attached ash pile is
an enable child of the actor, so disabling the corpse takes the pile with it;
the CK wiki says as much under `Disable` ("If this is an enable parent the
children will not be faded"). `SetScale(0.01)` removes the body from view and
leaves the pile -- a separate reference -- untouched. Not 0.0: `SetScale`
rejects zero. The corpse is never disabled or deleted, so its inventory,
quest aliases and the pile's activation forwarding all keep working, and the
ghost stays lootable for its Ectoplasm exactly as in Oblivion.

**THE TRIGGER IS THE AUTHORED ANIMATION, NEVER A NAME.**
`hkx_behavior.detect_dissolve` marks a project whose `death.kf` hides the
actor's own skin holder (`SkinAttachment`) with a `NiVisController` instead of
dropping the body; the flag rides the project manifest
(`dissolves_on_death`, `death_duration`) into `creature_projects.json`, and
`creature_dissolve.dissolve_abilities` turns it into the race ability
that runs the script.

Measured over every creature folder in all three test plugins the test fires
on exactly the right set and nothing else — and note it correctly REJECTS
`willothewisp`, which has a literal `Bip01 ContainerGoo01` node and
visibility channels but never hides its body. It also found four dissolving
creatures in Morrowind_ob nobody had looked at (`ancestralghost`, `bonelord`,
`dwarvenspectre`, `ascendedsleeper` — they reuse the wraith's 3.67 s death).

**Two scripts on one record.** `build_vmad_object_script` writes a fixed
"1 attached script" count, so a ghost that ALSO has a converted TES4 SCRI
(`MS02HouseGhost`, the three `WrathofSithis` actors) needs
`append_vmad_object_script`, which bumps the count and concatenates the entry.

**Shipped result:** 83 ghost/wraith NPCs across the three plugins carry the
script (38 Oblivion / 21 Nehrim / 24 Morrowind_ob), with 1,198 other scripted
NPCs untouched; every one binds `AshPile=0x00101048` and its own creature's
death-clip duration (1.167 s ghost, 3.667 s wraith).

<a id="ghost-dissolve-two-failures"></a>
### ⛔ TWO ANIMATION-SIDE FIXES FAILED FIRST. DO NOT RETRY THEM.

**Attempt 1 — re-parent merged shapes under their attachment node and
collapse that bone's SCALE.** Shipped, and the in-game report was: *"the
ghosts completely lost the main part of their body while still alive, only
the smoke effect is still visible."*

**A skinned shape still inherits its parent chain.** Vertices are placed by
bone weights, but the engine applies the shape's parent transform ON TOP of
the skinned result. `SkinAttachment` is a child of the animated
`Bip01 NonAccum`, so the torso got that animation twice and left the view.
The "smoke" is the 10 `NiParticleSystem`s that live in the SKELETON nif.

Vanilla agrees with the flat layout: the working dog merge keeps `WolfBody`
at the ROOT and only `Prn` parts under bones, and Oblivion's own part NIFs
are standalone roots the engine attaches at runtime — never children inside a
mesh file. **The body merge must parent every shape at the root.**

**Attempt 2 — keep flat parenting, hide purely by bone scale.** Killed by
measurement before shipping:

| shape | skin bones | can scale hide it? |
|---|---|---|
| `HeadMorph:0`, both hands, `Shrinker:0` | 1 attachment bone each | yes |
| `InnerBody` | **28 posing `Bip01*` bones** | no |
| `OuterBody` | **26 posing `Bip01*` bones** | no |

Oblivion attaches the skin parts *into* `SkinAttachment` at RUNTIME, and that
node is a **sibling** of the Bip01 rig, never an ancestor — so no bone scale
reaches the torso, and scaling the posing bones would destroy the death pose.
Shipping the half that works decapitates the corpse.

Hence `decode_kf(..., emit_vis_scale=False)` is the default: the visibility
curves are still decoded into `clip.vis_tracks` (which is what
`detect_dissolve` reads) but **no scale track is emitted**, so nothing
collapses. Turn it on only if you can hide the torso too.

**Kept from those attempts, and independently correct:**
- `clip_to_animation_data` MERGES tracks per bone instead of overwriting.
  `AttachmentsShrink`/`AttachmentsBip` carry BOTH a `NiTransformController`
  and a `NiVisController`; the old dict comprehension kept only the last.
- `Shrinker:0` ships with the hidden bit set, from the source skeleton's
  authored `AttachmentsShrink` `flags=21` — without it the living ghost wore
  its own shrink blob. **Read that bit from the SKELETON, never the body
  parts:** a census of every Oblivion creature skeleton found it set exactly
  ONCE, while the part NIFs set it on ~1165 ordinary `Bip01` bones.
- Ragdoll-less creatures get vanilla's WITCHLIGHT record layout: no
  `DeathWait` IDLE tree, blank ENAM on `Knockdown`/`RagdollInstant`. The
  witchlight has one `bhkRigidBody`, zero constraints, `ragdoll` appears
  **zero times** in its behavior graph, and `WitchlightRagdollInstant`
  deliberately carries no ENAM.
- Do NOT add `RemoveCharacterControllerFromWorld` to the ragdoll-less Death
  state: absent from `witchlightbehavior.hkx`, and dropping the controller
  with no ragdoll is the documented cause of corpses falling through floors.

**Scope (measured):** 29 of 186 creature projects have no ragdoll, but only 9
ship a `death.kf` under `meshes/creatures`. Of the non-dissolving ones,
`steamcenturion` lands normally (root drops 54u) and `bettynetch`, `horker`,
`shalk`, `spherecenturion` collapse via LIMB rotation with a stationary root
(horker: 19 bones rotate >15 deg). **Do not "fix" those** — a constant
`NonAccum` Z is just the creature's hip height.

<a id="rigid-part-bind"></a>
### "Attached parts have no hitbox / corpse falls through ground" — it was AddRagdollToWorld (2026-08-08)

**Symptom (in-game):** attached rigid parts (mountain-lion head, goblin
head/helmets/pauldrons — every Prn part NIF) had NO hitbox and corpses
clipped/fell through the ground; corpses kept playing their idles.  The rat
only *looked* right because its standing blend-body ghost roughly overlaps
its tiny body.

**Root cause: nothing raised `AddRagdollToWorld`** (see the Death bullet
above).  With no ragdoll in the world and the character controller removed
by Fully Ragdoll, a corpse has NO collision anywhere — so every region
"had no hitbox", and the most-visible regions (the big attached parts)
were reported first.  Two capsule-geometry "fixes" were built on the wrong
theory and both REVERTED the same day; the authored Oblivion capsules are
correct and ship unchanged:

1. `fit_ragdoll_capsules_to_mesh` wrote each part's **bone-local** mesh
   centroid into the blend body's `rb.translation` — but that field is the
   body's **BIND WORLD** position in BOTH engines (vanilla dog census:
   Canine_Head rb_t = (0, 49.6, 70.4)); capsule vertexA/B are BODY-local,
   and Oblivion's body frame == the bone frame (verified |R_body −
   R_node_world| = 0 on lion source + converted).  The fit teleported
   capsules to the model origin (shipped goblin: `Bip01 Head` rb_t z=0,
   `R UpperArm` z=−17.7 — underground).
2. `_enlarge_for_attachments` grew capsules to enclose the Prn part meshes
   (lion head r 3.8→12.5, goblin head r 7.2→22, neck spanning the
   pauldrons).  Coverage math was correct but the result was visibly
   oversized in NifSkope and pointless once the real cause was found —
   reverted; revisit only with in-game evidence that authored capsules are
   too thin to activate (they match what Oblivion shipped, and the
   "radius 0.5, 40× too small" claim was a units error — 0.54 ob-havok
   units × `OB_TO_GAME`(7) = 3.8 game units).

**Frame contracts (the traps that made both wrong fixes easy to write):**
- Blend body `rb.translation`/`rotation` are BIND WORLD in Skyrim, and
  [ignored on a plain Oblivion body](#ragdoll-body-frame); capsule
  vertexA/B are BODY-local (== bone-local on these rigs).  Never write
  bone-local values into `rb.translation`.
- `extract_ragdoll` reads the SOURCE (Oblivion) skeleton.nif; skeleton.hkx
  is generated BEFORE nif conversion, so post-conversion NIF edits never
  reach the hkx.
- skeleton.hkx works in GAME units (vanilla dog capsule radii 3.4–5.7,
  not havok metres); the converted skeleton.nif bhk fields are
  game/69.9904.
- The Prn attachment verts are bone-local after
  `_bake_node_transforms_into_verts`; only the mountain lion has a
  whitespace bone name (`'Bip01 Spine0 '`, trailing space) and it is
  consistent across skeleton.nif / hkx / BPTD, so it binds.

### Step 1 — Creature manifest (plugin-agnostic inventory)
New tool `tools/creature_inventory.py`: for each CREA record (post-0.1 export), emit a
JSON manifest: skeleton path, NIFZ body parts, clip inventory classified by the engine
naming convention (locomotion / attacks / idles / specialidles / recoil-stagger /
equip-unequip / swim), per-clip metadata (duration, cycle type, text keys, whether root
motion is present on `Bip01 NonAccum`), and skeleton bone census. This manifest is the
single input that drives records (Step 2), meshes (Step 3), animations (Step 4), and
behavior generation (Step 5) — for ANY plugin.

### Step 2 — Records (tes5_import) — DONE (see creature_races.py; notes below)
Implemented as described, with these deltas: one RACE per unique (folder,
NIFZ set) rather than per record (dog vs wolf get separate races sharing one
project); multi-part bodies get one ARMA per part NIF (slot 32-Body for the
first, creature slots 40+ for the rest) instead of a merged body NIF; GNAM
reuses the vanilla canine BPTD; ARMA SNDD omitted for now.

2.1 **RACE per creature**: ANAM = `Actors\TES4\<creature>\Character Assets\skeleton.nif`
    (our converted skeleton, both genders), Behavior Graph MODL =
    `Actors\TES4\<creature>\<creature>project.hkx` (our generated project), MTNM =
    WALK/RUN1/SNEK/BLDO/SWIM with vanilla MOVT FormIDs (WKMV/RNMV), **ATKD/ATKE generated
    from the same manifest as the behavior graph** (event strings match by construction),
    BOD2, VTCK, size/stats from CREA (BNAM.BaseScale → height, DATA → health/damage).
    GNAM (BPTD body-part data): generate a minimal BPTD per creature (or omit initially —
    verify engine tolerance). Reference layout: `WolfRace` 0001320A in
    `references/Skyrim.esm/RACE.txt`.
2.2 **Skin chain**: ARMO (`Skin<Creature>`, non-playable 0x4, BOD2 Body, RNAM) + ARMA
    (`Naked<Creature>AA`, BODT, RNAM, MOD2 = `tes4\creatures\<x>\<body>.nif`, SNDD =
    nearest vanilla footstep set by creature size class). RACE.WNAM → the ARMO.
    Multi-part creatures (deer body+antlers+eyes): merge parts into one body NIF at mesh
    convert time (simpler records; parts share one skeleton).
2.3 **NPC_**: existing convert_CREA output + RNAM → the new race.
2.4 Sounds: CREA sound-type lists → SNDR sets later; silence is acceptable initially.

### Step 3 — Skeleton + body meshes (asset_convert) — DONE
Implemented as `nif_converter creature=True`: skeleton.nif → BSFadeNode +
BSX=198 with bhkBlendCollisionObject ragdoll KEPT and converted
(`collision.py::_convert_blend_collision` — flags 137, keyframed/fixed,
layer 8 BIPED, translation scaled not zeroed); body parts keep NiNode root +
plain NiSkinInstance with regenerated partitions; Prn-attached heads/eyes
get node transforms baked into verts + rigid plain-NiSkinInstance to the
original Oblivion bone. skeleton.hkx (3.3) includes the full ragdoll stage
via hkx_ragdoll.py. BSBound/BSInvMarker/SkeletonID extra data not emitted
(engine-optional). Original notes:

Because we keep the Oblivion skeleton, **no reskinning/retargeting is needed at all** —
bone names, weights, and bind matrices in body meshes stay valid. This deletes the
hardest humanoid-pipeline problem (rest-pose retarget) from the creature path entirely.

3.1 **skeleton.nif conversion** (new `asset_convert/creature_skeleton.py` or a
    nif_converter branch): version upgrade 20.0.0.4→20.2.0.7; root NiNode "Scene Root" →
    BSFadeNode; add extra data set (BSXFlags=198, BSBound from bone extents, BSInvMarker,
    BSBoneLODExtraData from the UPB `BSBoneLOD#` strings, `SkeletonID`); keep ALL bone
    names/transforms verbatim; per-bone `bhkBlendCollisionObject`/`bhkRigidBody` ragdoll →
    Skyrim bhk format via the existing `collision.py` machinery (constraint pivots ×0.1,
    ragdoll motor basis, malleable demotion — all already implemented for world objects);
    keep per-bone NiTransformController+bhkBlendController (vanilla Skyrim skeletons have
    them too).
3.2 **Body mesh conversion**: remove `'creatures'` from `nif_converter.SKIP_PATHS`; route
    `meshes/creatures/**` through a creature-body branch: **plain NiNode root**,
    NiTriStrips→NiTriShape, BSLightingShaderProperty (`tes4\` texture prefix), keep plain
    `NiSkinInstance`, rebuild NiSkinPartition, NO skin retarget. Ground truth:
    `references/Skyrim Meshes/meshes/actors/canine/character assets wolf/wolf.nif`.
3.3 **skeleton.hkx generation**: hkaSkeleton (bone names, parent indices, reference pose
    from the converted skeleton.nif) — emit as hkx XML → hkxcmd. Small, fixed-structure
    file; vanilla examples in `references/Skyrim Animations/meshes/actors/*/character
    assets/skeleton.hkx` (dump with hkxcmd to copy the exact object layout, incl. the
    hkaSkeleton + hkbCharacterStringData conventions).

<a id="root-bone-rename"></a>
#### The rig root must be renamed to `NPC Root [Root]`

The engine binds the behavior graph to the actor's 3D through a root node
hard-named `NPC Root [Root]`; all 30 vanilla creature `skeleton.hkx` name
their anim `hkaSkeleton` AND its bone 0 exactly that. A rig whose root keeps
its authored name never binds, and the actor spawns INVISIBLE with only its
collision capsule working.

`BONE_RENAMES` (`hkx_skeleton.py`) maps every authored spelling onto it.
Source censuses over the converted skeletons:

| source | roots found |
|---|---|
| Oblivion.esm, 32 creatures | 31x `Bip01`, 1x `Bip02` (3ds Max second-biped, the horse) |
| Morrowind.esm, 47 creatures | 32x `Bip01`, 15x `Root Bone` |

`Root Bone` is the TES3 spelling and pairs with `Root Bone NonAccum`, which
joins `UNLOCKED_BONES` for the same reason `Bip01 NonAccum` is there — see
[the teleport-on-death root cause](#ragdoll-root-bone1-dead-end).

`find_skeleton_root` picks the root structurally (first NiNode child with
NiNode children), never by name, so these rigs always converted; only the
emitted NAME was wrong.

The rename must reach every site a bone name is emitted: `skeleton.hkx`
(`hkx_skeleton`), animation tracks / `originalSkeletonName` (`hkx_anim`),
ragdoll lookups (`hkx_ragdoll`), and the converted skeleton/body NIF node
names (`nif_converter` creature mode). `split_root_motion`
(`kf_decode.py`) matches accum bones by authored name BEFORE the rename, so
its `accum_bones` tuple carries the authored spellings instead.

### Step 4 — Animations: KF → Skyrim HKX
4.1 **B-spline decode** — the blocker. The KF corpus is dominated by
    `NiBSplineCompTransformInterpolator` (dog forward.kf: 43/45 bone tracks;
    `kf_animation_explorer.py:146` currently skips them). Decode: quantized-short control
    points in `NiBSplineData`, dequantized by offset/half-range, cubic B-spline eval over
    `NiBSplineBasisData`. Check PyFFI 2.2.3 for existing helpers
    (`get_times()/get_translations()/get_rotations()/get_scales()` — the niftools addon
    calls exactly this API); else port from niftools `nifgen` or NifSkope. Edge cases:
    no-basis-data interpolators (bowidle.kf) = static pose;
    `NiBSplineCompFloatInterpolator` (bone stretch) dropped; `-3.4e38` sentinel = rest
    pose (already handled).
4.2 New `asset_convert/havok/kf_decode.py`: per KF emit uniform 30 fps sampled local transforms
    per target bone (NiStringPalette resolution as in kf_animation_explorer), text keys,
    cycle type, duration. **Root motion split**: the sampled `Bip01 NonAccum` (and root
    `Bip01`) translation/rotation is extracted into a root-motion curve (→ boundanims,
    Step 6) and removed from the in-hkx track (Skyrim clips are in-place).
4.3 **Write HKX** — IMPLEMENTED (`asset_convert/havok/hkx_anim.py`, 2026-07-08): no bone
    retargeting needed (our own skeleton). Winning path after testing all three:
    tracks → pynifly's `_compress_all_blocks` spline compressor (vendored
    `external/pynifly_hkx/`) → hkaSplineCompressedAnimation as packfile XML
    (`hkx_xml.HkxPackfile`) → `hkxcmd convert -v:WIN32`. Validated: 0.0000u /
    0.0000° track error vs the decoded source (pynifly reader) AND clean reads by
    hkxcmd's real Havok deserializer (XML round-trip + EXPORTKF).
    Rejected paths, measured: (a) `hkxcmd CONVERTKF` — its compressor is broken-lossy
    (vanilla round-trips at median 7.4°/max 37.6° bone rotation error); kept as a
    debug tool in `kf_writer.py` (its Skyrim-format KF output opens in NifSkope).
    (b) pynifly's hand-rolled BINARY packfile writer — output crashes real Havok
    deserializers (unaligned allocations, layout quirks; even a rewritten vanilla
    file crashes hkxcmd). Its reader + compressor are used; its writer is not.
4.4 **Text keys → ANNOTATIONS INSIDE THE ANIMATION HKX** (root cause of silent
    creatures, CONFIRMED IN GAME 2026-08-07): the engine dispatches these
    events from **hkaAnnotationTrack entries embedded in the animation .hkx
    itself** — 58/74 vanilla wolf animations carry `SoundPlay.NPCWolfAttackA`,
    `FootFront`/`FootBack`, `weaponSwing`/`preHitFrame`/`HitFrame` as
    annotations in the binary; `idle_sitdpeck.hkx` carries
    `SoundPlay.NPCChickenPeck`. Writing the triggers ONLY into
    `animationdatasinglefile.txt` (+ declaring them in the graph event table)
    produced **zero audio**; the same events embedded as animation annotations
    produce correct audio. Worse, the old converter embedded Oblivion's raw
    text keys VERBATIM (`Sound: NPCDogGrowl`, `Enum: Left`) — meaningless to
    Skyrim. The translation (hkx_anim.parse_kf_events/event_annotations):
    `Sound: X` → `SoundPlay.TES4_<X>_SNDR`, gait `Enum: Left/Right/BackLeft/
    BackRight` → the foot_tags event (AUTHORED footfall times — use them),
    `Hit` → hit times. animationdata triggers are still written to mirror
    vanilla, but they are not the dispatch channel.

    The sound annotation MUST be `SoundPlay.<SNDR EditorID>` — a bare
    `SoundPlay` is measured and discarded by the engine before any lookup
    (handler `0x140565c90`, GOG build), so vanilla's bare entries are inert
    leftovers and must not be copied.

    **Channel split (no event may fire from two places):** SoundPlay + foot
    events live in the animation annotations; the weaponSwing/preHitFrame/
    HitFrame damage triple and end-events live in the GRAPH's
    hkbClipTriggerArray (proven live: attack states return to default through
    them). Embedding the triple in the animation too would double the damage
    window. Attack clips without an authored `Hit` key get one synthesized at
    40% duration so the triple always exists.

#### Footsteps are a RECORD chain **plus** a matching animation event (2026-08-07)

**Skyrim reads creature locomotion audio from the body ARMA — but the chain
only fires when the playing animation raises a footstep EVENT whose name
matches an FSTP.ANAM tag verbatim:**

```
ARMA.SNDD -> FSTS (per-gait footstep lists)
               -> FSTP (one per footstep tag)
                    -> IPDS (material -> impact table)
                         -> IPCT (one impact, carrying the sound)
                              -> SNDR
```

Oblivion keeps the same sounds in CREA **CSDT slots 0-3** (LeftFoot, RightFoot,
LBackFoot, RBackFoot). Those were converted to SNDRs but never wired to
anything, and every generated creature ARMA had **no SNDD at all** — measured
before the fix: 0 IPCT / 0 IPDS / 0 FSTP / 0 FSTS in the entire output, 63 of 63
creature ARMAs with `SNDD=NONE`.

Implemented in `tes5_import/actors/creature_footsteps.py`, following the vanilla
`NPCWolfFootFrontWalk*` chain exactly:
- **IPCT** = EDID + DATA(24) + DODT(36) + SNAM→SNDR. No model; footstep impacts
  are sound-only.
- **IPDS** = one PNAM(8) per MATERIAL, all pointing at the single IPCT. Wolf
  lists **60 materials** mapped to one impact, so a creature sounds the same on
  every surface — `_FOOTSTEP_MATERIALS` reproduces that list verbatim.
- **FSTP** = DATA→IPDS + ANAM tag. **ANAM is the EVENT NAME, matched verbatim
  against what the animation fires** — vanilla `NPCWolfFootFrontWalkFootstep`
  has `ANAM=FootFront`. The first implementation invented tags
  (`TES4DogFoot1`) that no event ever names: every footstep silent even with
  a perfect chain. `creature_pipeline.foot_tags()` is now the SINGLE SOURCE
  for the tag names on both sides (quadruped = back-foot CSDT slot authored →
  `FootFront`/`FootBack` like vanilla wolf; biped → `FootLeft`/`FootRight`);
  one FSTP per tag, IPCT/IPDS deduped per distinct sound.
- **FSTS** = XCNT(20) counts in **walk, run, sprint, sneak, swim** order, but
  the DATA arrays are the **REVERSE**: swim, sneak, sprint, run, walk
  (`wbDefinitionsTES5.pas:7108`). Getting this backwards silently misassigns
  every gait.

Allocated **last** (like the creature VTYPs) so no existing generated FormID
shifts, then `patch_creature_footsteps` INSERTS `SNDD` into the already-packed
ARMAs and fixes the 24-byte header's dataSize — unlike VTCK there is no
placeholder to overwrite, because SNDD is a genuinely new subrecord.

Group order matters: `IPCT`/`IPDS` must precede `ARMA`, and `FSTP` must precede
`FSTS` (xEdit canonical order `... VTYP MATT IPCT IPDS ARMA ... FSTP FSTS ...`).

Result: 41 footstep sets, 222 creature ARMAs bound, 0 broken links across the
whole chain, 125 footstep audio files all present on disk.

#### The audio file the SNDR names (silent-creature root cause, 2026-08-05)

Non-voice (creature/effect) audio is **PCM `.wav` in both games** — vanilla's
`sound/fx/npc/bear/npc_bear_idlerooting_01.wav` is `RIFF/WAVE` with
`wFormatTag=0x1`, and the Oblivion source is the same, so it needs no
transcode. **Never re-encode it to `.xwm`.**

There is **no extension substitution in the engine**: the SNDR `ANAM` is
opened exactly as written. The only exe code touching the `.wav`/`.xwm`/`.fuz`
strings (`0x140512485`) is the `sound\` / `data\sound\` path-prefix helper.
Encoding these to `.xwm` while ANAM still said `.wav` pointed all ~2000 actor
sound references at nonexistent files — every creature was silent even though
records, triggers and files each looked correct in isolation.

Only `.mp3` is transcoded (to PCM `.wav`), because the SSE exe contains no
`.mp3` string at all. `_shipped_name()` in `dialog_misc.py` mirrors that one
rename and must stay in lockstep with `audio_converter.convert_sounds`.
**Voice lines are the exception** and are legitimately `.xwm`/`.fuz` (lip data
loads only from `.fuz`) — that separate path working is what wrongly suggested
xWMA was needed everywhere.

### Step 5 — Behavior graph generation (the new core)
New `asset_convert/behavior_gen.py`: emit per-creature `Actors\TES4\<creature>\`:
`<creature>project.hkx`, `characters\<creature>character.hkx`, `behaviors\<creature>
behavior.hkx`, from Python-templated hkx XML → hkxcmd. Model the template on the deer
stack (simplest quadruped) with the draugr/troll stacks as bipedal references:

- **Project + character files**: pure boilerplate + the manifest's animation list +
  rig/behavior paths. Trivial.
- **Behavior graph template**, parameterized by the manifest's clip classes:
  - Locomotion state: blend tree over forward/backward/fastforward/runforward (+ swim
    states when swim clips exist), driven by `Speed`/`Direction`; turn states from
    turnleft/turnright (`turnLeft/turnRight/turnStop`); omit canned-turn states when no
    canned turn clips exist (Oblivion has none — vanilla transitions degrade gracefully
    to looping turns).
  - Idle state: `mt_idle` from idle.kf; `specialidle_*`/`dynamicidle_*` behind a
    hkbManualSelectorGenerator keyed by generated events (`idleTES4_<name>Start`) for
    IDLE-record wiring (Step 7).
  - Attack states: one per attack clip, entered by `attackStart_TES4_<clipname>` (the
    same strings written to RACE ATKE), emitting `preHitFrame/HitFrame/attackStop`.
  - Stagger/recoil states from recoil.kf/stagger.kf (`staggerStart/recoilStart`).
  - Equip/unequip → `weaponDraw/weaponSheathe` states (creatures with twohand/bow sets:
    minotaur etc.).
  - Death/ragdoll wrapper: clone the deerbehavior.hkx pattern verbatim (PoweredRagdoll +
    RigidBodyRagdoll modifiers, GetUp, PoseMatching, `deathStart`, `ReanimateLeft/Right`)
    — this part is creature-independent boilerplate over the skeleton's ragdoll bones
    (bone index arrays generated from the skeleton census).
  - Standard variable set (Speed/TurnDelta/Direction/…) copied from the vanilla interface
    (§2.3) — the engine drives these regardless of creature.
- Start with ONE creature (deer or rat: small clip set, no weapons) and iterate against
  in-game testing before generalizing.

### Step 6 — animationdata / animationsetdata emission + merge — DONE
`asset_convert/havok/animation_data.py`. Grammar notes that cost real digging:
- animationdatasinglefile = N + names + per project `[linecount, block]`,
  where a `[linecount, motion block]` pair follows ONLY when the flag line
  AFTER the project-file list (NOT line 1) is "1". Validated by a full walk
  of both the vanilla file (429 SSE projects) and our merged output.
- Clip block = name, uid (index into the boundanims motion blocks),
  playbackspeed, crop×2, trigger count, `Event:time` lines, blank.
- Motion block = uid, duration, translation rows `t x y z`, rotation rows
  `t x y z w` (cumulative root displacement, GAME units, quats xyzw —
  from kf_decode's split_root_motion, RDP-simplified).
- animationsetdata V3 block = attacks (event, "0", clip count, clip names)
  + CRC triples (dir/file/ext) using crc32(init=0,xorout=0) over lowercase,
  ≤4-char strings packed as ASCII, dir = `meshes\actors\tes4\<name>\animations`.
- The base MUST be the user's own game version (SSE has 429 projects vs
  LE's 327 — composing over the wrong base kills DLC creatures). That is why
  the DLL reads the base from the running game itself; the validators
  extract it from `Skyrim - Animations.bsa` via `bsa_extract.read_bsa_files`
  (v103/104/105, embedded names, zlib/LZ4-frame) and cache it.

### Step 7 — IDLE records / special idles
Oblivion `idleanims/specialidle_*.kf` are chosen by IDLE records with conditions
(`export/Oblivion.esm/IDLE.txt`). Convert IDLE: conditions via existing CTDA machinery,
DNAM/ENAM → the `idleTES4_<name>Start` events registered in Step 5. Defer until one
creature is fully proven.

### Step 8 — Development scaffolding & validation
- **Scaffold milestone (before the generator exists)**: validate Steps 3–4 in isolation
  by pointing one converted creature's RACE at a *vanilla* behavior project whose clip
  names we temporarily mimic (e.g. deer). This is a donor graph used as a test jig only —
  it never ships and needs no per-creature curation beyond the one test creature.
- **Graph milestone (before full asset conversion)**: run our *generated* graph on a
  vanilla Skyrim creature (our graph + vanilla deer skeleton/clips) to isolate graph
  correctness from asset conversion.
- Unit tests: hkx XML→binary→pynifly-read round-trips; B-spline decode vs
  NiTransformInterpolator agreement on dual-format KFs (idle.kf has both); skeleton
  conversion block census vs vanilla; manifest classification coverage over all 33
  Oblivion.esm creatures.
- Tools (multi-use, arg-driven): `tools/hkx_inspect.py` (wrap hkxcmd XML dump + pynifly
  reader: skeleton/tracks/annotations/graph summary of any hkx), `tools/creature_inventory.py`
  (Step 1), kf dump mode post-B-spline.
- In-game: spawn each creature (`player.placeatme`); check locomotion, turning, attack
  (with hit registration — HitFrame), stagger, death ragdoll, swim where applicable;
  Collision Sentinel watches the converted skeleton ragdolls.

---

## 5. Key technical facts (verified from references)
<a id="5-key-technical-facts"></a>

- **Skyrim record chain** (Skyrim.esm dump): `CreatureWolf` NPC_ has NO model — only RNAM.
  `WolfRace`: ANAM=`Actors\Canine\Character Assets Wolf\skeleton.nif`, behavior
  MODL=`Actors\Canine\WolfProject.hkx`, MTNM=WALK/RUN1/SNEK/BLDO/SWIM, WNAM=0004E886 →
  ARMO `SkinWolf` → ARMA `NakedWolfAA` (MOD2=wolf.nif, SNDD footsteps).
- **Skyrim creature skeleton.nif**: BSFadeNode root; BSXFlags=198; `NPC Root [Root]`
  present even on quadrupeds; full Skyrim-format bhk ragdoll in the NIF (capsules +
  Ragdoll/LimitedHinge constraints per bone). Draugr reuse the humanoid `NPC * [Tag]` rig
  and carry `rigPerspective/species/rigVersion` NiStringExtraData.
- **Skyrim creature body nif**: plain NiNode root + BSInvMarker; NiTriShape +
  BSLightingShaderProperty (diffuse/_n/_sk) + plain NiSkinInstance.
- **Oblivion creature skeletons vary per species** (dog: `Bip01` chain + `Canine_`-style
  bones; deer/rat/minotaur: pure `Bip01/Bip02`) — irrelevant under faithful port (bone
  names are preserved), but KF controlled blocks target the `Bip01` chain via
  NiStringPalette.
- **Oblivion KF interpolators are mostly B-spline compressed** — any pipeline ignoring
  `NiBSplineCompTransformInterpolator` loses the majority of creature motion.
- **pynifly reads AND writes Skyrim LE/SE animation HKX in pure Python**
  (`io_scene_nifly/hkx/anim_skyrim.py`, hk_2010 packfile incl. spline-compressed encode).
  Zero Oblivion support. `has_skin_instance` marked broken; scale animation not exported
  — minor, we port the writer approach, not the addon.
- **hkxcmd round-trip verified**: `convert -v:XML` ↔ `-v:WIN32` reproduces deerproject.hkx
  at identical size. (SUPERSEDED on the output side: shipped hkx are converted to
  AMD64 as the final pipeline step — SSE cannot load 32-bit hkx; see §4 above.)
- **Behavior stack anatomy** (deer): project (800 B boilerplate) → character (4 KB: rig +
  anim list) → creature wrapper graph (~40 objects: ragdoll/getup/pose-match) → shared
  locomotion graph (~350 objects, 21 state machines, 29 clips). `quadrupedbehavior.hkx`
  is shared by 8 vanilla species via `iCharacterSelector` — Bethesda's own template
  precedent.
- **animationdata is per-project plain text** in the LE BSA (`deerproject.txt` +
  `boundanims/anims_deerproject.txt` root-motion curves); engine reads the merged
  singlefiles.
- **niftools addon** confirms Oblivion conventions: Bip01 X-forward axis, string-palette
  targeting, `bhkBlendController`+`bhkBlendCollisionObject` on biped-layer bones, per-bone
  NiTransformController required on skeleton exports; its B-spline import delegates to
  `nifgen`'s `get_times()/get_translations()` API (the shape to replicate); it does NOT
  model root motion (`Bip01 NonAccum` untouched) and drops priorities on import.

## 6a. Implementation status (2026-07-08 / 2026-07-09)
<a id="6a-implementation-status"></a>

- Skyrim chain confirmed in practice: NPC_ → RACE{ANAM=skeleton.nif, Behavior Graph
  MODL=`<X>Project.hkx`, WNAM} → skin ARMO → ARMA(MOD2=body nif). Creature body NIFs use
  plain NiNode root + plain NiSkinInstance; the ragdoll lives in skeleton.nif (BSFadeNode,
  BSXFlags=198) — creatures have NO separate ragdoll hkx (deer verified).
- Because we keep the Oblivion skeleton, body meshes need NO reskin/retarget — bone
  names/weights/bind matrices stay valid. `skin_retarget.py` is NOT used for creatures.
- **`asset_convert/havok/kf_decode.py`**: KF decode incl. B-spline, uniform 30fps sampling,
  `split_root_motion` (locomotion accumulates on `Bip01` ITSELF, NonAccum static; turn
  anims carry root ROTATION, both extracted).
- **`asset_convert/havok/hkx_xml.py`**: hk_2010 packfile XML emitter + hkxcmd compile/decompile
  wrappers.
- **`asset_convert/havok/hkx_skeleton.py`**: skeleton.nif → minimal skeleton.hkx (hkaSkeleton
  only; ragdoll stage handled separately, see below).
- **`asset_convert/havok/hkx_anim.py`**: THE animation path — DecodedClip → AnimationData →
  pynifly spline COMPRESSOR → packfile XML → hkxcmd `-v:WIN32`; validated 0.0000u/0.0000°
  vs source + hkxcmd deserializer-clean.
- **`asset_convert/havok/kf_writer.py`**: Skyrim-format KF writer + CONVERTKF wrapper — DEBUG
  ONLY (see toolchain gotchas below; hkxcmd's spline compression is too lossy to ship).
- **`asset_convert/havok/hkx_behavior.py` (2026-07-08)**: full project generator —
  `generate_creature_project(ob_creature_dir, name, out_root)` emits `actors/tes4/<name>/`
  with project/character/behavior hkx (XML templates copied from the vanilla deer dumps),
  skeleton.hkx, all converted animations, and `project_manifest.json` (clips, durations,
  triggers, root-motion curves, attack events — the contract for animation_data.py +
  tes5_import). v1 graph = one root hkbStateMachine: Idle(start,loop) + locomotion states
  + single-play attack/recoil/stagger/**Death** states (death.kf on `deathStart`, no end
  event = holds last pose), wildcard event transitions in, clip-end triggers out
  (attackStop→Idle). Attack events = `attackStart_TES4_<clip>` via `build_attack_events()`
  (RACE ATKE strings use the same, in creature_races.py). Dog validated: 20/20 generated
  hkx deserialize cleanly through hkxcmd (real Havok).
- **CREATURE PIPELINE IS LIVE END-TO-END (2026-07-09)** — pipeline Phase 4b /
  `--creatures-only` / GUI step "5. Creatures": `asset_convert/havok/creature_pipeline.py`
  converts every creature folder → behavior project + converted skeleton.nif/body NIFs +
  animation singlefile registration + `export/<plugin>/creature_projects.json`. MUST run
  before import (Phase 0f consumes the json). `boxtest`+`endgame` are excluded (test asset
  / unparseable KFM cinematic).
- **A creature folder is ANY folder with `skeleton.nif` + `.kf` files, at any depth**
  (fixed 2026-07-27). Oblivion.esm uses the flat `meshes\creatures\<name>\` layout, but
  plugins nest theirs freely: Morrowind_ob ships 67 such folders under
  `meshes\morro\creatures\<name>`, `meshes\morroblivion\creatures\<category>\<name>` and
  deeper (`…\symphony\fbr\fst`). The old depth-1 scan of `meshes\creatures` found only 16
  of them, so **167 of its 307 CREA records fell through to `resolve_creature_race`
  aliasing and shipped as BASE SKYRIM creatures** (a frostbite spider or a Nord standing
  in for the converted actor). `convert_creatures` now walks the whole mesh tree. Both
  sides key on the folder's **leaf name** (the record side derives it from `Model.MODL`),
  so discovery and lookup agree for any layout. Two folders sharing a leaf name are
  disambiguated by `_crea_model_dirs()` — whichever folder the CREA records actually point
  at wins (Morrowind_ob has both `meshes\characters\draugr`, a humanoid body-part folder,
  and the referenced `meshes\creatures\aa_blood\draugr`), then shallowest path, then
  alphabetical, so the choice is deterministic.
- **A plugin inherits its MASTERS' creature projects** (fixed 2026-07-27,
  `creature_races._load_projects`). A plugin with a TES4 master re-uses the master's
  creature folders wholesale — Morrowind_ob places 86 CREA records on Oblivion.esm's
  rat/skeleton/goblin/mudcrab/… meshes, which its own BSA never ships, so the creatures
  step extracts no folder for them and its `creature_projects.json` has no entry. Without
  the master's json those records also aliased to base Skyrim races. The master's project,
  skeleton and merged body NIFs live under ITS output dir and are referenced by
  **meshes-relative paths** (`Actors\TES4\rat\tes4ratproject.hkx`), so they resolve
  identically whichever plugin ships them. Own projects win on conflict.
  Combined with the nested-folder fix: Morrowind_ob went **54/307 → 307/307** CREA records
  mapped to a real converted creature (240 own + 67 inherited), 64 local projects (was 10),
  80 generated `TES4*Race` chains. Diagnose by diffing CREA model folders against `creature_projects.json`
  (`crea_project_gap.py` did this; removed 2026-08-25).
- **animationdata/boundanims/animationsetdata + singlefile merge
  (`asset_convert/havok/animation_data.py`)**: the engine loads projects ONLY via merged
  `meshes/animationdatasinglefile.txt` + `animationsetdatasinglefile.txt`. Singlefile
  grammar: N + names + per-project `[linecount, block]`; a `[linecount, motion block]`
  pair follows ONLY when the flag line AFTER the project-file list (NOT line 1) is '1'
  (walk-validated on the vanilla 429-project SSE file AND our merged output).
  animationsetdata hash = crc32 **init=0/xorout=0** of lowercase
  (`zlib.crc32(b,0xFFFFFFFF)^0xFFFFFFFF`); strings ≤4 chars stored as packed LE ASCII
  bytes ('hkx' = 7891816); dir strings include the `meshes\` prefix. Merge base = the
  USER'S OWN game's singlefiles (SSE has 429 projects vs LE 327 — merging over the wrong
  base breaks DLC creatures), auto-extracted via `bsa_extract.read_bsa_files` (BSA
  v103/104/105: v105 = 24-byte folder recs hash8+cnt4+unk4+off8 + LZ4-frame compression,
  embedded-name flag 0x100; layouts verified vs xEdit wbBSArchive.pas) and cached in
  `export/animdata_base/`. Always merge from the vanilla base → idempotent re-runs.
- **Ragdoll stage in skeleton.hkx (`asset_convert/havok/hkx_ragdoll.py`, 2026-07-09)**: Oblivion
  skeleton.nif bhkBlendCollisionObjects + ragdoll/limited-hinge/malleable(demoted)
  constraints → vanilla anatomy (ragdoll hkaSkeleton "Ragdoll_<bone>" + 2
  hkaSkeletonMappers + hkpPhysicsData/System + hkaRagdollInstance; the constraint graph is
  DUPLICATED per owner exactly like vanilla; one shared hkpPositionConstraintMotor).
  skeleton.hkx works in GAME units (ob-havok ×7, inertia ×49) — NOT Havok metres; ragdoll
  bone frames are DEFINED = anim bone frames (body translation offsets folded into
  capsule verts/COM) → identity mappers; hkTransform XML prints ROW-convention matrix
  rows (same convention as NIF matrices); ragdoll constraint basis rows = (twist, plane,
  twist×plane), hinge = (axle, perp1, perp2), pivots ×7 + folded offset. PyFFI 2.2.3
  `bhkMalleableConstraint` attr is `sub_constraint` (`.type` 2=limited hinge, 7=ragdoll).
  Best-effort: failure falls back to anim-skeleton-only with a warning. Dog: 26
  bodies/capsules + 25 constraints compile + round-trip through real Havok.
- **Creature mesh conversion (`nif_converter creature=True`)**: skinned bodies keep NiNode
  root + plain NiSkinInstance + ORIGINAL Oblivion bone names (no retarget — same
  skeleton), NiSkinPartition regenerated in Skyrim tri format (`regen_skin_partition`);
  Prn-attached parts (doghead 'Prn'="Bip01 Head") get node transforms BAKED into verts
  (`_bake_node_transforms_into_verts` — skinning ignores node transforms and the head
  root carries a real rotation) then rigid plain-NiSkinInstance to the Oblivion bone
  (`_add_prn_skin(keep_bone_names=True, plain=True)`); skeleton.nif → BSFadeNode +
  BSX=198; `collision.py::_convert_blend_collision` KEEPS + converts
  bhkBlendCollisionObject in creature mode (vanilla creature skeletons have them: flags
  =137, motion_system 4 KEYFRAMED, quality 1 FIXED, layer 8 BIPED, translation ×0.1 and
  NOT zeroed, inertia ×0.1 here + ×0.1 in the constraint pass) — world objects still strip
  blends as phantoms; hoist/remove_empty_collision_nodes disabled in creature mode (would
  eat leaf bones). **ENGINE CONTRACT — the anim rig root must be named `NPC Root [Root]`
  (2026-07-08, the second invisible-creature root cause)**: ALL 30 vanilla creature
  skeleton.hkx name their anim hkaSkeleton AND its bone 0 exactly `NPC Root [Root]`
  (census over every species; the ragdoll skeleton is `Ragdoll_<bone>` and always second
  in the hkaAnimationContainer), and every vanilla creature skeleton.nif has the matching
  NiNode. SSE binds the behavior graph to the actor 3D through that node BY NAME — an
  Oblivion `Bip01` root never binds and the actor spawns invisible (collision capsule
  still works, because the char controller comes up anyway). Isolated with the
  `tools/creature_vanilla_ab.py` (removed 2026-08-25) A/B ESP (our records + vanilla canine assets rendered
  fine → records/cache exonerated, assets implicated). The rename `Bip01` →
  `NPC Root [Root]` is defined ONCE (`hkx_skeleton.BONE_RENAMES`) and applied at every
  emit site: skeleton.hkx bone list (`collect_bones`), animation track binding +
  `originalSkeletonName` (hkx_anim), ragdoll bone lookups (hkx_ragdoll), and the NIF
  node rename for skeleton + all body parts (nif_converter creature mode; exact-match
  only — `Bip01 Spine` etc. keep their names, and `Bip01 NonAccum` is free-form like
  vanilla's per-species COM bones). Oblivion-runtime bone controllers are STRIPPED in
  creature mode
  (`_strip_creature_bone_controllers`, 2026-07-08): Oblivion skeletons carry an ACTIVE
  (flags=12) dataless NiTransformController on every bone + a bhkBlendController on every
  ragdoll bone + a NiBSBoneLODController on Bip01 — vanilla Skyrim ships NONE of these
  (bhkBlendController: 0 across all vanilla actor meshes; the only vanilla skeleton
  NiTransformControllers carry a real interpolator+data, e.g. the dog jaw/tongue idle —
  which is also why NifSkope's play button animates vanilla skeletons but did nothing on
  ours). NiTransformControllers WITH an interpolator are kept.
- **RACE biped-slot naming is mandatory for multi-part creatures (2026-07-08, the
  missing-heads bug)**: an ARMA only attaches if its biped slot is NAMED in the race's
  biped-object NAME list (census: every vanilla multi-part creature race names its extra
  slots — spider HEAD 30/Spit 40, horse Saddle 45, giant Arms 33; unnamed slot = part
  silently never renders while slot-32 body works). `_build_race` names slot 32 'BODY' +
  every extra part slot (40+, index 10+) with the part's NIF stem, mirroring
  `_build_skin`'s slot assignment.
- **Merged body NIFs carry the FULL rig from the converted skeleton.nif (2026-07-08,
  the mangled-goblin bug)**: `merge_creature_body` builds a fresh NiNode root with the
  whole bone hierarchy copied from `character assets/skeleton.nif` (names incl.
  `NPC Root [Root]`, local transforms, NO collision/extra data) and grafts every part's
  shapes onto it, re-pointing skin bones by name. There is NO "base part": Oblivion
  body-part NIFs embed only the bone SUBSET they're skinned to (goblin hand = 14 finger
  bones, chest = 13 spine bones — the hand won the old most-bones heuristic), so
  grafting onto any single part left other parts' bones as identity placeholders at the
  origin → parts attached in wrong locations. A skin bone the rig lacks (part-local
  control nodes) is copied from the part's own tree with its true world transform.
  Merges also must NEVER read a file another merge wrote: parts are converted into
  `_parts/` staging, merged outputs get unique stems (collision-numbered), and the
  exact NIFZ-set→file mapping ships as `body_map` in the manifest /
  creature_projects.json (record side does zero name derivation — creature variants
  share parts across sets, and in-place merging compounded whole bodies into every
  later file: 82KB→6.3MB, quadratic time).
- **hkaRagdollInstance requires a CONNECTED constrained tree (2026-07-08, the storm
  atronach spawn crash)**: n ragdoll bones need exactly n-1 constraints, single root.
  Storm/frost/flame atronachs carry ~54 free-floating rock bodies
  (bhkBlendCollisionObject, NO constraints — animated orbiting rocks); making every
  body-carrying bone a ragdoll part put 70 bodies/16 constraints in the
  hkaRagdollInstance and the engine crashed at actor spawn while pairing blend bodies
  (crash stack: bhkBlendCollisionObject 'Rock Pelvis C' + hkpPositionConstraintMotor +
  hkaRagdollInstance + QueuedCharacter). `extract_ragdoll` now keeps only the largest
  constraint-connected component (atronachs: 17 parts/16 constraints); rocks stay in
  skeleton.nif as animated blend collision.
- **Creature pipeline uses ProcessPoolExecutor (2026-07-08)**: the per-creature work is
  CPU-bound pure Python (pyffi, KF decode, spline compression) — ThreadPoolExecutor
  serialized on the GIL and gave zero parallelism.
- **NiSkinData per-bone bounding spheres are mandatory (2026-07-08, the third
  invisible-part root cause)**: the engine visibility-culls skinned geometry through the
  per-bone bounding spheres in `NiSkinData.bone_list` (each sphere is moved by its live
  bone every frame); a zero-radius sphere is never visible in-game, while NifSkope
  ignores the field entirely and renders the mesh fine. Oblivion-skinned bodies carry
  real spheres from the source NIF (which is why the body rendered), but Prn-grafted
  rigid parts (heads/eyes/tails via `_add_prn_skin`) built their `NiSkinData` from
  scratch with the sphere left at 0 → dog/mountain-lion heads invisible in-game.
  `_add_prn_skin` now computes the sphere from the vertex bounds (bind is identity, so
  mesh space == bone space). Applies to the merged whole-animal NIFs too — 
  `merge_creature_body` grafts converted shapes verbatim, so the sphere must be right
  at part-conversion time.
  (`hkx_behavior.ENGINE_VARIABLES`: Speed/Direction/TurnDelta/TurnDeltaDamped/
  SpeedSampled, iState/iGetUpType/iCharacterSelector, IsAttacking/IsRecoiling/
  IsStaggering/... — the engine-bound subset of vanilla dogbehavior's 65 variables). A
  graph with NO variables leaves the movement hookup dead: the actor loops its start
  state forever (idle-only, never walks, ignores attack events). Attack clips also emit
  `preHitFrame`/`HitFrame` triggers converted from the Oblivion `Hit` text key (KF text
  keys → `clip['hits']` in the manifest) in BOTH the graph clip trigger arrays and the
  animationdata cache trigger lines — HitFrame is the engine's attack-damage contract.
- **BSSpeedSamplerModifier is the engine's movement hookup (2026-07-08, the
  stuck-in-idle root cause)**: the engine drives actor movement by SAMPLING the graph's
  animation-driven speed through a `BSSpeedSamplerModifier` (Bethesda hkb extension;
  every vanilla creature locomotion graph has exactly one, wrapped around the whole
  state machine at the root: root SM → single 'Root' state → `hkbModifierGenerator`
  { `hkbModifierList` [sampler] , inner SM }). Its members are variable-bound:
  state→iState, direction→Direction, goalSpeed→Speed, speedOut→SpeedSampled
  (`hkbVariableBindingSet`, BINDING_TYPE_VARIABLE). A graph WITHOUT it gives AI pathing
  no speed to drive → the actor never receives movement, stands in idle forever, and
  combat can't approach either — even though the event vocabulary (moveStart etc.),
  wildcard transitions, cache registration, and setdata CRCs are all correct (each was
  verified independently before finding this). Layout copied verbatim from
  quadrupedbehavior.hkx #0441/#0440/#0439/#0438/#0365/#0364 (userData values 0/1/1/2
  included). Signatures: BSSpeedSamplerModifier 0xd297fda9, hkbModifierGenerator
  0x1f81fae6, hkbModifierList 0xa4180ca1, hkbVariableBindingSet 0x338ad4ff.
- **`--names` subset runs preserve other registrations**: convert_creatures merges the
  singlefiles from ALL on-disk `project_manifest.json`s, not just the current batch
  (a subset run used to silently drop every other creature from the cache).
- **AI package substitution (2026-07-09 — necessary, but NOT the stuck-in-idle cause)**:
  PACK is in SKIP_TYPES but convert_CREA/convert_NPC_ passed the TES4 PKID FormIDs
  through, so every actor's package list pointed at records that don't exist (vanilla
  creatures each carry exactly one package, DefaultMasterPackageCreature). Fix
  (`tes5_import/packages/actor_wiring.py` + import Phase 0g): creatures get PKID
  DefaultMasterPackageCreature (0010F2A5) + DPLT DefaultMasterPackageListCreature
  (0010F2A6); humanoids get DefaultSandboxCurrentLocation1024 (000BFB6B) standing in for
  wander/eat/sleep-type TES4 packages + DPLT DefaultMasterPackageList (00021E81).
  Companion fixes: ZNAM no longer dangles on skipped CSTY (creatures: csWolf 00057BE8
  for animal/horse types, DefaultCombatstyle 0000003D otherwise; NPCs:
  DefaultCombatstyle), and TES4 aggression >5 → TES5 tier 1 (dog aggr 30 was mapped to
  0 = Unaggressive and would never initiate combat; TES4 default is 5).
  **User-tested: creatures STILL idle with the fix in place.** The decisive datapoint was
  the creature_vanilla_ab ESP: our records + vanilla canine assets MOVED AROUND (even
  when its packages still dangled) — the movement gate was inside the generated asset
  stack, not the records/AI-input side. Statically re-verified clean vs vanilla during
  this hunt: character hkx (property/capsule/axis fields), project hkx, animationdata
  motion curves (nonzero, plausible speeds), setdata attack blocks (V3 grammar walk of
  the whole singlefile), sampler wiring, variable defaults (bAnimationDriven=0).
  `tools/creature_vanilla_ab.py` (removed 2026-08-25) supported
  `--layers behavior|skeleton,body` + `--edid` lookup for per-layer bisection. Bisection results: vanilla-behavior-only ESP
  moves, vanilla-NIFs-only ESP doesn't, and console `tc` (take control) can't move the
  actor either → the movement CONTROLLER itself had nothing to drive (see next bullet).
- **IDLE records are the engine-action → graph-event routing table (2026-07-09, the
  stuck-in-idle root cause #3 — animations)**: the engine does NOT send moveStart etc.
  directly; it fires Actor Actions (AACT — ActionMoveStart/ActionDraw/...) and walks the
  IDLE records parented under each action, filtered by DNAM == the actor's root behavior
  graph path; the match's ENAM string is the event actually sent. One IDLE per action per
  creature project exists in vanilla (DogMoveStart: DNAM=DogBehavior.hkx,
  ENAM=moveStart, ANAM parent=ActionMoveStart — 36 distinct MoveStart IDLEs in
  Skyrim.esm). A behavior file with no IDLE records receives NO events at all: after the
  MOVT fix the dog translated (movement controller live) but played idle forever and
  never attacked. `sae` works regardless because it bypasses the routing. Fix:
  `tes5_import/actors/creature_idles.py` (called from build_creature_races, once per project)
  emits the vanilla-dog leaf set (move/turn/stagger/recoil/idle-stop/reset/death-wait +
  the conditioned swim root/start/stop tree, DATA bytes + IsSwimming CTDA copied
  verbatim) with DNAM = our generated behavior path. Attack events are NOT IDLE-routed —
  the combat controller sends RACE ATKE strings directly, but only after the DRAW
  HANDSHAKE: ActionDraw routes combatStanceStart into the graph and the combat
  controller waits for the graph to answer with a weaponDraw event before attacking.
  Discovery credit: the Skyrim Behavior Modding Guide ("the Idle Animations tab...
  parses events... and sends animation events to the behavior graph") + ck-cmd's
  `IDLERecord()` helper.
- **The weaponDraw reply is sent by a root-level expression-modifier pair, and combat
  additionally gates on IsAttackReady/bEquipOK == 1 (2026-07-09, the no-attacks root
  cause)**: state enter/exitNotifyEvents (first attempt) did NOT unlock attacks in-game.
  Vanilla ground truth (hkxcmd XML dump of canine quadrupedbehavior.hkx): NOTHING in
  the vanilla graph notifies weaponDraw from a state — the reply comes from an
  always-present pair in the ROOT modifier list: `StartCombat_EDM`
  (hkbEventDrivenModifier, activate=combatStanceStart, deactivate=combatStanceStop,
  activeByDefault=false) wrapping `StartCombat_EEM` (hkbEvaluateExpressionModifier)
  with expressions `iCombatStance = 1` (EVENT_MODE_SEND_ONCE) and `weaponDraw if
  (iCombatStance == 1)` (EVENT_MODE_SEND_ON_FALSE_TO_TRUE), plus the mirror-image
  StopCombat pair (activeByDefault=true) sending weaponSheathe. AND vanilla
  dogbehavior initializes `IsAttackReady = 1` and `bEquipOK = 1` — our graph had
  IsAttackReady=0, which the combat controller reads before sending any attackStart_*
  (symptom: follows/chases forever, never attacks). Both replicated verbatim in
  `build_behavior_xml` (ENGINE_VARIABLES now carries per-variable initial values);
  the CombatStance state remains as the combat-facing pose but no longer notifies.
- **Per-creature MOVT SPED from clip root motion + parametric walk/run blend
  (2026-07-09, the too-fast fix)**: shipping vanilla-dog SPED bytes (forwardRun ≈ 500
  u/s) for every creature made them slide far faster than their walk animation.
  ck-cmd `calculateMOVTs` (ConvertNif.cpp): forwardWalk = |root-motion end translation|
  / duration. `generate_creature_project` now computes `speeds` {walk/run/back/swim}
  from the motion endpoints (dog: walk 55.9, run 379.9 — vanilla dog is 74.54/500.14)
  → manifest + creature_projects.json → `creature_races.movt_sped()` packs the
  11-float SPED (left/right 0, rotate π & 3π/2 rad/s = vanilla dog; no run clip → run
  = walk). Animation side: vanilla plays the RIGHT-looking gait via a PARAMETRIC
  blender, not states — ForwardWalkBlend_Dog is an hkbBlenderGenerator with flags 17
  (SYNC|PARAMETRIC), blendParameter bound to SpeedSampled, children anchored at each
  clip's NATURAL speed (74.54 = the MOVT value, proving MOVT speeds == clip root-motion
  speeds). Our MoveForward state now wraps walk+run clips (runforward/fastforward.kf,
  previously unused) in exactly that blender, so the played animation tracks actual
  speed. Vanilla dog fact: `iState` never changes (stays 30) and both dog MOVTs are
  byte-identical — walk vs run is chosen by the AI from the forwardWalk/forwardRun
  COLUMNS of the active MOVT, not by switching MOVTs (iState/MOVT switching is for
  multi-mode creatures like horses; the values are arbitrary tags, NOT state ids).
- **Death = ragdoll for Oblivion creatures (2026-07-09, the kill-keeps-idling fix)**:
  Oblivion creatures ship NO death animations (physics death), so a deathStart-driven
  Death anim state can never fire for most creatures. Vanilla routing: ActionDeathWait
  → DogDeathWaitRoot → DogDeathWait (ENAM=DeathAnimation, 2 CTDAs) else
  DogDeathWaitRagdoll (ENAM=Ragdoll fall-through); dogbehavior's root SM handles
  DeathAnimation → AnimateToRagdoll (enterNotify **AddRagdollToWorld**, internal
  Ragdoll → Fully Ragdoll via BSRagdollContactListenerModifier floor contact) and
  Ragdoll/RagdollInstant → Fully Ragdoll (enterNotify
  **RemoveCharacterControllerFromWorld**) — those two notify events are consumed by
  the ENGINE. Replicated: creature_idles.py emits the DeathWait tree (CTDAs verbatim)
  + Knockdown (ActionKnockDown 000D1FDC → Ragdoll) + RagdollInstant (ActionRagdollInstant
  0009BB4E → RagdollInstant); build_behavior_xml adds the two wrapper states
  (hkbPoweredRagdollControlsModifier maxForce 200 COMPUTE / 0 RAGDOLL, pose-matching
  bones picked from ragdoll part depths, idle-clip pose holders) gated on
  `hkx_ragdoll.ragdoll_info()`. No getup states yet, so a knocked-down-but-alive
  actor stays down; death is unaffected. The clips DO exist, contrary to an earlier
  note here: 35 of Oblivion.esm's 44 creature folders ship
  `idleanims/getupfaceup.kf` + `getupfacedown.kf` (a few also `getupleft`/`getupright`),
  the Gatekeeper's included (counted 2026-09-25).
- **Blend-collision body rot/trans = the body's BIND-POSE WORLD transform, not a
  bone-local offset (2026-07-16, the mangled-ragdoll root cause)**: on every Oblivion
  creature skeleton, a ragdoll bhkRigidBody's translation×7 equals its bone's world
  position EXACTLY (dog 26/26) and its rotation quaternion is the body's world
  orientation — capsule vertices, COM, and constraint pivots/axes are authored in that
  body frame.  (Vanilla Skyrim skeleton.nif blend bodies use the same convention in
  metre units, so the NIF-side `_convert_blend_collision` ×0.1 pass-through was always
  right.)  hkx_ragdoll used to treat translation as a bone-local additive offset and
  ignored the rotation → every capsule/pivot displaced by the bone's world position
  and mis-rotated → the ragdoll tore itself apart on death.  Fix: per body compute the
  bone-from-body transform (row-convention `R_body_world @ R_bone_world.T` + offset)
  and map ALL body-frame data through it at extraction time (`extract_ragdoll`
  normalizes constraints into bone-space info dicts; the XML emitters do no frame
  math).  Verification: capsules land on their bones AND each constraint's
  child-frame/parent-frame pivots coincide in world space (~1e-6) — the definitive
  joint-correctness test.  Also: vanilla creature ragdoll constraints ALL have
  maxFrictionTorque 0.0 (dog census) — Oblivion descriptor frictions (≈10) freeze
  Skyrim's solver into distorted poses; converted joints now use 0.0 (synthetic
  atronach rock joints keep the vanilla 10.0).
- **Ragdoll bodies need the Havok group-filter subsystem chain + box inertia
  (2026-07-16, mangled-ragdoll round 2 — vanilla dog census)**: every vanilla ragdoll
  body carries collisionFilterInfo = systemGroup 1 (bits 16+) | subSystemId (bits 5-9,
  = part index+1) | subSystemDontCollideWith (bits 10-14, = PARENT's subSystemId),
  layer 0 (the engine ORs the live layer in at attach).  All-zero filter info lets
  every overlapping capsule collide with its constrained neighbour (Oblivion dog
  ribcage capsules overlap by design) and the ragdoll blasts itself apart on death.
  Also vanilla bodies are MOTION_BOX_INERTIA with the anisotropic tensor — our old
  isotropic MOTION_SPHERE_INERTIA (max diagonal) made long thin limbs tumble
  unnaturally; the Oblivion inertia diagonal ×49 is emitted per-axis now.  Note the
  Oblivion skeleton exporter writes body world transform == bone world transform
  (R_delta identity), so capsule verts are effectively bone-local already; the
  bone-from-body transform machinery still guards against exceptions.
- **Oblivion creature ground speed is ATTRIBUTE-driven, not animation-driven
  (2026-07-16, the slow-motion-run report)**: walk = fMoveCreatureWalkMin +
  (fMoveCreatureWalkMax−Min)×Speed/100, run = walk×fMoveRunMult (GMST 5.0/300.0/3.0
  verified from the export) — a Speed-50 mountain lion ran 457 u/s in Oblivion while
  its gallop clip's root motion is only 200 u/s (Oblivion never synced anim rate to
  speed; it just slid).  Clip-natural MOVT speeds therefore make fast predators crawl.
  The 2026-07-16 runtime fix (MOVT raise + rate-scaled blend children) FAILED in
  game — the lion still ran in slow motion.  The formula speed is now BAKED into
  the walk/run animation files at conversion instead; see §8.
- **PyFFI's NiGeomMorpherController has a phantom `unknown_2` byte at exactly
  10.1.0.106 (2026-07-16, the mountainlion-missing-head regression)**: the reference
  nif.xml has no such field; stacking it with the patch-6b Manager-Controlled byte
  made every dev-era morph-bearing NIF (mountainlion head/paws, minotaur
  head/eyelids) unreadable [RD].  The layout fixes (`nif_schema_fixes`, formerly `pyffi_monkey_patch` patch 6d) remove it.
  eyelidslord.nif is a different dev sub-revision with NO controller byte at all —
  still [RD], pre-existing, cosmetic.  Dev-era tri-less shapes that the grass
  reconstructor can't rebuild (minotaur hair01/hornsa/minotaurold — no topology in
  the file at all) raise UnreconstructibleGeometry and are DROPPED per-shape by
  nif_converter instead of failing the whole creature.
- **Ragdoll constraint motors are mandatory in the hkaRagdollInstance set (2026-07-09,
  the Storm Atronach / Skeleton Load3D crash)**: crash log showed
  EXCEPTION_ACCESS_VIOLATION dereferencing an hkpPositionConstraintMotor with a
  packed-float garbage pointer during ragdoll attach, always on creatures whose
  Oblivion skeletons use bhkLimitedHingeConstraints (atronach rock hinges, skeleton
  foot/calf hinges) — our hinges had `motor=null` everywhere. Vanilla census (dog +
  atronachstorm skeleton.hkx dumps): the hkaRagdollInstance constraint set is FULLY
  MOTORED (hinges get the single shared hkpPositionConstraintMotor, ragdoll data gets
  it ×3), the duplicate hkpPhysicsSystem set is FULLY NULL. Also the motor must emit
  `type=TYPE_POSITION` explicitly (omitted param = TYPE_INVALID, solver dispatches on
  it) with vanilla values maxForce=100/prop=5.0/const=0.2. Fixed in hkx_ragdoll.py
  (`_constraints(motor_ref)` builds the motored + null sets).
- **THE RAGDOLL-ATTACH CONTRACT: hkx part order == NIF DFS order, first body
  bare, every other body exactly ONE joint to an EARLIER body (2026-08-28, the
  Morroblivion alit Load3D crash, seven crash logs)**. Read out of the GOG/AE
  exe: frame 0 `62885+0x35` = `hkpConstraintUtils::convertToPowered`, caller
  `63792+0x4d3` = `0xb33f70` (the actor's ragdoll attach). That function (a)
  walks the skeleton.NIF in pre-order DFS (`0xe27280`, NiNode children in
  order) pushing every blend body's `hkpRigidBody` into list A and EVERY
  constraint of every body into list B (`0xe286a0`); (b) for each hkx ragdoll
  body i finds the NIF body j whose node name equals the ragdoll bone name
  (minus `Ragdoll_`), swaps the hkx body for the NIF one, and overwrites hkx
  `constraints[i-1]` with `B[j-1]` after `convertToPowered` — **no bounds
  check, no entity check**. So an hkx root that is not the NIF's first body
  makes some body i>0 match j=0 and read `B[-1]` (uninitialized stack: the last
  log's `rsi` held the tail of the behavior file's `HitFrame` string); a body
  with 2 constraints shifts every later slot; a body constrained to a LATER
  body cannot be honored. Alit: its Spine and Neck constrain EACH OTHER and
  nothing constrains `Bip01 NonAccum` (NIF body 0), so the old cycle-breaker
  rooted the tree at Spine → hkx index 1 = NonAccum = NIF index 0 → `B[-1]`.
  Census (`temp/ragdoll_order_census.py`, 110 rigs): alit + boxtest + scorpion
  + snake had a non-first root, landdreugh (both plugins) authors its FIRST
  body's joint to a later body, cliffracer has the same 2-cycle, mudcrab ships
  three bodies with TWO constraints, and stormatronach/dreugh emitted a
  permuted order (constraints on the wrong bones — no crash, mangled corpse).
  Fix: `plan_ragdoll_tree` picks each body's parent as (1) its own authored
  joint to an earlier body, else (2) an earlier body's authored joint naming
  it — the same joint with its ends exchanged (`swap_joint_ends` /
  `collision._reverse_constraint_ends`: frames and pivots swap, limits negate),
  else (3) a synthetic joint to the nearest body-carrying ancestor (fallback:
  the root). `extract_ragdoll` emits parts in NIF DFS order and
  `collision.enforce_ragdoll_tree` rebuilds every NIF body's constraint list to
  exactly that joint (extra authored joints dropped), so both files agree.
  `assert_ragdoll_invariants` rejects a parent index >= the child's.
  **The four earlier rounds (name-keyed anim-bone aliasing, duplicate bone
  names, zero-volume-body mass/radius floors, "the engine builds a powered
  constraint on a volumeless body") were NOT the crash** — each shipped and
  the game still crashed at the same site. The positional anim-bone lookup is
  kept (exact: both walks are the same DFS, so it needs no unique names). The
  mass/radius floors and the ANIM-bone name suffixing are reverted — the
  latter only ever renamed 2 of 120 rigs and the positional key then stripped
  the suffix back off to compare. RAGDOLL PART names are still suffixed
  (`extract_ragdoll`): the hkaSkeletonMapper keys parts by name.
  Alit's 12 `CollisionNode` (95%-scale
  duplicate capsule at mass 1e-4) / `EnableCollisions` (radius 0) pairs are
  still dropped as collision-toggle proxies (`is_marker_body`, applied on
  SOURCE units only — `nif_converter` strips them before collision conversion,
  and `enforce_ragdoll_tree` runs the plan with `exclude_markers=False`
  because azura's static bodies convert to mass 0). The alit is one creature
  with 12 limbs; that part of the previous analysis was right.
  Regression tests: `TestRagdollBijection` in `tests/test_creature_anim.py`.
- **iState_* graph variables ↔ MOVT records are the movement-type registration contract
  (2026-07-09, stuck-in-idle root cause #2 — locomotion/movement)**: the engine gives an actor its
  movement types by enumerating the root behavior graph's variables named
  `iState_<X>` and looking up the MOVT record whose MNAM == `<X>`. Vanilla
  dogbehavior.hkx declares `iState_DogDefault`/`iState_DogRun` (initial values 30/31,
  and `iState` itself initialized to the Default value 30) matching MOVT
  `Dog_Default_MT` (MNAM=DogDefault) / `Dog_Run_MT` (MNAM=DogRun);
  quadrupedbehavior.hkx declares one per species. ck-cmd's RetargetCreature.cpp
  (references/ck-cmd-master) is the Rosetta stone: retargeting a creature = renaming
  the `iState_*` variables AND cloning the matching MOVT records with the new MNAM. A
  graph with NO `iState_*` variables leaves the movement controller with ZERO movement
  types: the actor cannot move under AI or under console `tc`, no locomotion events are
  ever sent (`sae moveStart` still works — it's a direct graph poke), and it idles
  forever while every static layer (events, transitions, cache, CRCs, records,
  packages) validates clean. Fix: `hkx_behavior.movement_type_names()` declares
  `iState_TES4<name>Default`/`iState_TES4<name>Run` INT32 variables (value = the
  MoveForward state id, iState initialized to match), the names ship in
  project_manifest.json / creature_projects.json as `movement_types`, and
  `creature_races._build_movts` emits matching MOVT records (SPED now computed
  per creature from clip root motion — see the too-fast fix bullet above) —
  graph↔record consistency by construction, like ATKE.
- **Record side (`tes5_import/actors/creature_races.py`, import Phase 0f)**: one generated RACE +
  skin ARMO + per-body-part ARMA per unique (creature folder, NIFZ body set) — layouts
  byte-mirrored from real Skyrim.esm dumps of DogRace(000131EE)/SkinDog(0004B2C9)
  /NakedDogAA(0004B2CA); RACE DATA = the 164-byte dog template patched at offsets 36/40/44
  (health/magicka/stamina) + 96/100 (unarmed damage/reach); ANAM = converted skeleton,
  NAM3 behavior MODL = generated project hkx, ATKD/ATKE from manifest attacks, KWDA by
  creature class (animal 00013798 / daedra 00013797 / undead 00013796 / creature
  00013795), NAME×32 biped names (slot 32='BODY'). ARMA slots: first part 32-Body (0x4),
  extras creature slots 40+ (bits 10+); skin ARMO flags=4 non-playable, BOD2 = slot union.
  `convert_CREA` RNAM → generated race via `get_creature_race()`;
  `resolve_creature_race` Skyrim-race aliasing = FALLBACK only. NPC_ humanoids keep the
  Skyrim race override system (user directive).
- **Nested state-machine topology is mandatory (2026-07-16, the head-whipping +
  never-attacks root cause)**: the old v1 graph made EVERY engine event a root-level
  wildcard.  In combat the engine streams turnLeft/turnRight facing corrections
  continuously, so the whole graph got yanked into full-body turn states (visible as
  the actor "constantly scanning left and right") and any in-progress attack state was
  aborted mid-swing (attacks never landed).  Vanilla topology (quadrupedbehavior.hkx
  dump), now replicated by `build_behavior_xml`:
  * Root SM: DefaultState(0) + one state per attack/recoil/stagger/death/swim.  Root
    WILDCARDS carry ONLY recoilStart/recoilLargeStart/staggerStart/deathStart/swimStart
    + returnToDefault (FLAG_IS_GLOBAL_WILDCARD, the universal way back) — never
    movement or turn events.
  * attackStart_* transitions are LOCAL transitions FROM DefaultState (attacks can only
    start from locomotion/standing, and once inside an attack state no move/turn event
    can leave it).
  * Attack states wrap their clip in hkbModifierGenerator + BSIsActiveModifier
    (0xb0fde45a) with bIsActive0→IsAttacking, bIsActive1→bAllowRotation,
    bIsActive2→bDisableHeadTrack — the engine reads IsAttacking to stop steering
    mid-swing.  Single-play clips fire `returnToDefault` at clip end (NOT attackStop);
    the completion events the engine waits for (attackStop/recoilStop/staggerStop) are
    state exitNotifyEvents.  Attack clips also emit `weaponSwing` (~0.3s before the
    hit) like every vanilla attack clip.  (An amphibian's swim attacks sit inside the
    swim machine and end on `attackStop` instead: #swim-attacks.)
  * DefaultState → DefaultBehavior SM {StandingState(0) ↔ LocomotionState(1)} via
    local moveStart/moveStop transitions.
  * StandingState → StandingBehavior SM {StandingIdle(0), LoopingTurnRight(1),
    LoopingTurnLeft(2)} — turnLeft/turnRight/turnStop are LOCAL transitions here and
    exist nowhere else, so turn-in-place can only happen while standing (vanilla
    exact).
  * StandingIdle → StandingIdleBehavior SM {NonCombatIdle(0) ↔ CombatIdle(1)} on
    combatStanceStart/Stop (replaces the old root-level CombatStance state).
  * All SMs use START_STATE_MODE_DEFAULT (vanilla census: every SM on this path).
- **The speed blend needs a slow-creep child (2026-07-16, the gliding root
  cause; layout revised 2026-08-22 — see §8)**: the AI sandboxes well below full
  walk speed, and a blend whose bottom anchor is the walk clip at rate 1.0 plays
  wrong-rate animation there → feet slide.  Vanilla's fix is a slow child pair
  (chaurus WalkSlow@0.058 → anchor 5 u/s), which `speed_blend_plan()` keeps.
  The rest of the blend is now the vanilla monolithic 3-child layout — slow@5 +
  walk@1.0 + run@1.0 at NATURAL anchors; the 2026-07 rate-scaled ladder
  (walk@1.4, run@0.75/1.5/2.0) is gone, replaced by the clip-timescale bake (§8).
  Every blend-child hkbClipGenerator NAME must be registered in the animationdata
  cache with its playback rate (trigger times in the cache are playback-local,
  i.e. natural/rate).  A "run" clip with less root motion than the walk (wraith)
  is dropped (anchors must increase, MOVT run falls back to walk).
  iState/iState_*Default/iState_*Run use the vanilla 30/31 tag values.
- Remaining refinements: specialidle/random-idle IDLE wiring (DogIdleRoot/DogIdles
  pattern), foot IK/look-at, getup-after-knockdown (the `idleanims/getupface*.kf`
  clips exist for 35 of 44 creature types but no getup state is generated yet —
  knocked-down live actors stay down; death unaffected), canned 90/180° turns
  (impossible from Oblivion data: turnleft/turnright.kf are looping shuffles with NO
  root-motion rotation — vanilla canned turns are authored root-motion clips; looping
  TurnLeft/TurnRight states are the turn support Oblivion data allows), per-creature
  SNDR sound sets + ARMA footstep SNDD, per-creature BPTD (RACE GNAM = vanilla canine
  body-part data for now), equip/unequip weapon states, body_map misses for
  skinned-hound variants (race collapse onto one variant), in-game validation.
- **Toolchain gotchas (all cost real debugging time)**: hkxcmd CRASHES (0xC0000417) on
  FORWARD-SLASH paths — always `os.path.abspath`. hkxcmd's XML parser needs referenced
  objects defined BEFORE referencers (root container LAST). PyFFI fresh
  `NifFormat.Data()` defaults header `endian_type=0` (BIG endian) — must set 1 or every
  reader misparses the file. `hkxcmd CONVERTKF` spline compression is UNUSABLY LOSSY
  (vanilla round-trips with median 7.4°/max 37.6° bone rotation error) — never ship its
  output. pynifly's hand-rolled BINARY packfile writer produces files that CRASH real
  Havok deserializers (unaligned allocs + layout quirks; even rewritten-vanilla crashes
  hkxcmd) — its reader and `_compress_all_blocks` spline compressor are gold, its writer
  is bypassed via the XML path.
- **Vendored to `external/`** (user directive: runtime deps must be committed,
  references/ is reference-only): `external/pynifly_hkx/` (anim_fo4.py + anim_skyrim.py
  from PyNifly 27.4.0, GPL-3.0, local edits marked `# TESConversion:`),
  `external/hkxcmd/hkxcmd.exe`. README credits updated. **Target Skyrim LE 32-bit ONLY**
  (user directive: SSE loads LE-format assets — no 64-bit step ever).
- Skyrim-format KF layout (for kf_writer/EXPORTKF analysis): NIF 20.2.0.7/uv **11**/uv2
  83, DIRECT node_name strings (no palette), controller_type='NiTransformController',
  QUADRATIC quat keys + LINEAR trans keys at 30/s, `start`/`end` text keys, cycle 2.
- Animation hkx XML layout (from vanilla walkforward dump): binding
  `transformTrackToBoneIndices` EMPTY = identity 1-track-per-bone mapping;
  `originalSkeletonName` = skeleton root bone name; annotations all on track 0 with EMPTY
  trackNames; maskAndQuantizationSize = 4×tracks; single-block blockDuration constant 8.5.
- Vanilla skeleton.hkx (deer dump) = hkaSkeleton(anim) + hkaSkeleton(ragdoll) + 2
  hkaSkeletonMappers + hkpPhysicsData(capsules/rigidbodies/Ragdoll+LimitedHinge
  constraints) + hkaRagdollInstance in ONE file, root container namedVariants ×6. Havok
  quats are x,y,z,w (NIF matrices row-convention w-first —
  `hkx_skeleton._mat33_to_quat_xyzw` validated 1.2e-7 reconstruction on all 45 dog bones).
  hkaSkeleton referencePose entries are LOCAL (t)(q xyzw)(s); lockTranslation true except
  root/COM-level bones.
- PyFFI 2.2.3 HAS B-spline helpers (get_times/get_translations/get_rotations/get_scales)
  but they return raw CONTROL POINTS (curve eval unimplemented per its docstring) — real
  de Boor eval is in asset_convert/havok/kf_decode.py, algorithm mirrored from NifSkope
  glcontroller.cpp (degree 3, clamped integer knots; dequant = short/32767*half_range
  +offset; interval v=(t-start)/(stop-start)*(nctrl-3)).
- LE animation archive EXTRACTED to `references/Skyrim Animations/` (behavior projects,
  skeleton.hkx, animationdata incl. per-project sources + boundanims root-motion text,
  animationsetdata, genericbehaviors). Registration: engine reads merged
  animationdatasinglefile.txt/animationsetdatasinglefile.txt — merge step required for
  new projects.
- Oblivion creature KFs are MOSTLY NiBSplineCompTransformInterpolator (B-spline
  compressed) — kf_animation_explorer.py currently SKIPS these; B-spline decode is the
  animation blocker. Root motion = Bip01 NonAccum tracks → boundanims curves (Skyrim
  clips are in-place).
- CREA export drops NIFZ (body-part list) + KFFZ — must fix tes4_export before record
  work. convert_CREA currently aliases creatures onto existing Skyrim races
  (resolve_creature_race), creates no RACE/ARMO/ARMA. *(Superseded above — RACE/ARMO/ARMA
  generation is now implemented; this note kept for history.)*

## 6. Open questions (resolve during implementation)
<a id="6-open-questions"></a>

1. ~~Does PyFFI 2.2.3 ship the B-spline decode helpers?~~ **RESOLVED (2026-07-07)**: yes —
   `get_times/get_translations/get_rotations/get_scales` exist and dequantize correctly,
   but they return raw CONTROL POINTS (PyFFI's own docstring says curve evaluation is
   unimplemented). Proper cubic B-spline (de Boor) evaluation implemented in
   `asset_convert/havok/kf_decode.py` using NifSkope's exact algorithm (glcontroller.cpp:
   degree 3, clamped integer knots, Cox–de Boor blend).
3. Ragdoll sufficiency: deer has no separate ragdoll hkx (skeleton.nif bhk + graph
   modifiers only) — confirm the same holds for draugr/werewolf, and that our converted
   bhk ragdolls satisfy the PoweredRagdoll modifiers (bone index arrays must match).
4. `animationsetdatasinglefile.txt` requirements for creatures without weapon-draw states
   — do minimal projects need an entry at all?
5. GNAM/BPTD (body part data) — is it mandatory on RACE, and what's the minimal valid
   BPTD (dismemberment targeting)? Check what vanilla creatures without dismemberment use.
6. Does the singlefile merge require CRC-hashed project names in its index (some
   community docs mention hashed dir entries)? Derivable from diffing the vanilla
   singlefile against the per-project sources.
7. Per-variant NIFZ handling: one RACE per CREA record vs shared race + multiple skin
   ARMOs for variants sharing a skeleton (wolf/dog). Skyrim precedent supports either.
8. Character controller dimensions (hkbCharacterData capsule) — generate from creature
   bounds; verify units against vanilla values.

---

## 7. Spellcasting: the magic handshake (implemented 2026-08-21)
<a id="7-spellcasting-magic-handshake"></a>

**Symptom:** converted creatures never cast spells, despite 600 of 914 Oblivion
CREA (65.6%, measured from `export/Oblivion.esm/CREA.txt`) carrying
`SpellCount>0`.

**Two independent defects had to be fixed — one on each side.**

### 7a. The records: convert_CREA never emitted spells (fixed 2026-08-21)

Initially mis-diagnosed as "the records are fine" — that check looked at the
NPC_ path and at aggregate SPCT counts in the output ESM (1,182 subrecords,
all of which turned out to be real NPCs). **`convert_CREA` is a separate
function and emitted no SPCT/SPLO at all.**

Measured before the fix, by matching source EditorIDs against the built
plugin: **600 of 600** spell-carrying Oblivion creatures shipped with zero
spells. Nehrim adds 475 more, Morrowind_ob 250.

Worked example — `CreatureScampStunted` (source `0003E9CB`):

| | Source CREA | Built NPC_ (before) | Built NPC_ (after) |
|---|---|---|---|
| SpellCount | 2 | *(no SPCT)* | 2 |
| Spell[0] | `0002B543` AbDaedricResistWeak (SPEL) | — | SPLO `0102B543` |
| Spell[1] | `0005D4A2` LL2CreatureScampStunted100 (**LVSP**) | — | SPLO `0105D4A2` |

The second entry is a **leveled spell**, not a SPEL — it resolves
LVSP → SPEL `000A97DF` "Flare" (FIDG fire damage, magnitude 6). xEdit types
SPLO as `[SPEL, SHOU, LVSP]` (`wbDefinitionsTES5.pas:2302`), so the leveled
list is referenced directly and never needs unrolling. `convert_LVSP` already
converted the record; only the actor's reference to it was missing.

Field order is `RNAM → SPCT → SPLO[] → COCT → CNTO → AIDT`, verified against
**both** the xEdit TES5 NPC_ definition and real Skyrim.esm records.

After the fix, across all three standalone plugins: **1,325 creatures,
3,201 SPLO references, 0 dropped.** Guarded by
`tests/test_import.py::test_crea_spells_are_emitted` (+ order and
null-FormID cases).

The override path (`override_builder.py`) already handled CREA spells via
`_RUN_SPELLS` anchored after RNAM — only the base converter was affected.

### 7b. HOW A CREATURE CASTS: the engine handshake, decompiled (corrected 2026-08-22)

Two earlier theories shipped and failed in game — a single fire-and-forget
state, then an "ATKD Attack Spell is how creatures cast" model whose graph
entered its cast states from expressions that tested **event names as if they
were variables** (`Spell_Target_RH_In_Start if (BeginCastRight)`) — an
hkbExpressionData condition can only read VARIABLES, so those events never
fired and nothing ever entered the cast states. The real mechanism was read
out of the decompiled vanilla casters (atronachflame/atronachstorm behavior
graphs, hagraven/spriggan/wisp IDLE trees, chaurus for the monolithic case):

1. The AI decides to cast → the engine writes `bWantCastLeft`/`Right`.
2. The graph's `BeginCast_EEM` raises
   `BeginCastLeft if (bWantCastLeft && bMLh_Ready && !IsCasting)` (verbatim
   vanilla expression). **BeginCast\* is the graph's message TO the engine**
   — no transition in any vanilla graph consumes it.
3. The engine performs the **Left-Attack ACTION** and walks the creature's
   IDLE tree under AACT `ActionLeftAttack` (0x13004):
   `<X>ActionLeftAttackRoot → <X>ActionLeftAttackMagic →
   <X>ActionMagicFireForgetRoot → <X>ActionMagicFireForget`, whose **ENAM
   `Spell_FireForget_LH` is the state-entry event** — the transition into the
   cast states is keyed on it, never on BeginCast*. Release/Ready/Interrupt
   route the same way: `ActionLeftRelease → Spell_Release`,
   `ActionLeftReady → Spell_Ready`, `ActionLeftInterrupt → Spell_Interrupt`,
   `ActionForceEquip → Magic_Equip`. **A graph with no such IDLE records
   never receives ANY of these events** — the same action-routing gate as
   movement (`creature_idles.py` docstring).
4. In the graph, the In clip charges; its `Magic_Pre_Out` end trigger chains
   into the Loop, which parks on the charged pose. The engine commits with
   `Spell_Release` → Out plays; the Out clip's **`MLh_SpellFire_Event`
   trigger (0.233s in, vanilla animationdata) is what actually fires the
   spell**; `Spell_Stop` at its end exits.

Hand convention: vanilla creature casters are LEFT-handed — the atronach's
`Spell_FireForget_RH` state is dead code (no transition uses it) and even its
RH Out clip fires `MLh_SpellFire_Event` (animationdata, verbatim); the
chaurus declares only `bWantCastLeft`/`bMLh_Ready`. The wisp is the
exception that defines the dual case: it **blocks on the left-hand actions
and casts on the right**.

Variable inits: `bWantCast*`, `bM*h_Ready`, `IsCasting` all init **0**
(atronach wordVariableValues, verbatim). **Readiness is the GRAPH's to grant
at runtime (found 2026-08-23, the "scamps get stuck" report):** vanilla's
`BSIsActiveModifier_CombatIdle` binds `bIsActive0→bMLh_Ready` over the
combat-idle subtree (idle + combat locomotion) and `BSIsActiveModifier_Stagger`
clears it (inverted binding). A graph that never writes `bMLh_Ready` can
never satisfy `bWantCastLeft && bMLh_Ready && !IsCasting`, so the AI keeps
wanting to cast and the actor stands there. Ours holds both hands' readiness
over the whole `DefaultState` (`CombatIdle_MG`) — ready whenever not
attacking/casting/staggering/blocking/swimming, each a sibling state.

**Engine side of the handshake (measured live 2026-08-26, GOG 1.6.659 RVAs):**
the AI calls `ActorMagicCaster` slot 3 (`0x563030`): `CheckCast` then `SetWantCast`
(`0x641e30`, which only writes the graph variable `bWantCastLeft`), puts the
caster in state 1 and RETURNS. State 1 to 2 happens ONLY in
`LeftHandSpellCastHandler::executeHandler` (`0x75d950`): `GetMagicCaster(0)`, and
if the state is 1 it runs `0x571820` and slot 4 (`0x5630e0`), which calls
`PerformAction(DefaultObject 45 = ActionLeftAttack)` and walks the IDLE tree to
the ENAM `Spell_FireForget_LH`. The exe has no literal for any `Spell_*` or
`BeginCast*` event; the only cast tag it knows by name is `MLh_SpellFire_Event`.
The event-to-handler binding is a per-actor `BSResponse<BSFixedStringCI, Actor>`
map at `MiddleHighProcess+0xF8` (see `tools/live/anim_event_handlers.py`); for the
scamp `BeginCastLeft` binds to `LeftHandSpellCastHandler`.

The deadlock seen live: caster state 1, `bWantCastLeft=1`, `bMLh_Ready=1`,
`IsCasting=0` for minutes. `BeginCast_EEM` was `SEND_ON_FALSE_TO_TRUE` and the
engine never rewrites the flag while it waits, so no second edge fired
("scamps only cast when the graph is hit just right"). The fix is `SEND_ON_TRUE`
(the handler is a no-op outside state 1 and `IsCasting=1` silences it);
unconfirmed in game. Never `hook` the handlers (ids 42819/42820): the game
crashed on first firing, and `sae <event>` does not reach them (they fire on
graph-raised events only).

**What ships (2026-08-22):**

- `hkx_behavior.py`: ONE `Mag_FF_In/Loop/Out` chain per caster graph
  (`Mag_FF_Behavior` sub-machine wrapped in a `BSIsActiveModifier` holding
  `IsCasting` for the whole cycle), entered by wildcards on
  `Spell_FireForget_LH`, `Spell_FireForget_RH` and `Spell_Concentration_LH`;
  internal wildcards `Spell_Release → Out`, `Spell_Ready → In`; the root
  `FireForgetState` exits on `Spell_Stop`/`Spell_Interrupt`/`InterruptCast`.
  The `BeginCast_EEM` carries the two vanilla expressions and NOTHING else.
  The chain plays one clip, preference `casttarget > casttouch > castself`
  (the engine's entry event carries no delivery information).
- `hkx_anim.split_cast_clip`: the release moment is the clip's authored
  'Hit' key (69/69 Oblivion cast clips carry one); the cut sits
  `CAST_PRE_RELEASE` (0.25s) before it so the Loop holds the charged pose
  and the Out opens with the throw — vanilla's Out fires SpellFire 0.233s
  in. The Out's animationdata block is vanilla-shaped:
  `MLh_SpellFire_Event:<t>` + `MRh_SpellFire_Event:<t>` + `Spell_Stop:<end>`
  (both hand events because vanilla itself answers a right-hand cast with
  the LEFT event; the extra event is inert).
- `creature_idles.py`: `_build_cast_idles` replicates the atronach IDLE tree
  node-for-node (left hand; right hand when the creature also blocks — the
  wisp split), **including its CTDA gates** (2026-08-23, the "scamp chases
  but can't melee and never casts" report): the engine walks the
  `ActionLeftAttack` tree for ordinary MELEE left attacks too, so vanilla
  gates the magic branch with `HasEquippedSpell(Left) == 1` (func 570), the
  FireForget root with `GetCurrentCastingType(Left) == 1` (571), the release
  leaf with `HasEquippedSpell`, and the force-equip leaf with
  `GetEquippedItemType(Left) == 9` (597). Shipped unconditioned for one
  build, every melee left attack was routed into the cast chain and parked
  there. The block tree carries vanilla's `GetWantBlocking == 0 / == 1`
  gates on its left-attack/left-release leaves for the same reason. The
  concentration branch is omitted: every converted TES4 spell is FireForget
  (`magic._delivery_and_cast` always returns cast type 1).
- Records (`creature_races.py` / `actors.py`):
  * SPLO spells (7a) — unchanged, LVSP targets are engine-legal (2,858
    vanilla SPLO refs point at LVSP records).
  * **Magicka**: generated races now carry starting magicka 0 and the
    actor's whole TES4 `ACBS.SpellPoints` pool ships as
    `ACBS.MagickaOffset` (the race is shared, so a per-race pool was wrong
    for everyone but the founding record; an actor with 0 magicka can never
    pay a cast cost). Vanilla's atronach uses the same split
    (`MagickaOffset=50`).
  * **ATKD 'Attack Spell' kept, but only where vanilla uses it**: a pure
    TOUCH-delivery offensive spell (SPIT.Type 0, 2 or 3, ≥1 Touch effect, no Target
    effect) rides the existing melee attack entries — the flame atronach
    idiom (its four ordinary attacks each name a fire spell; 109 vanilla
    attack entries carry one). Aimed/self spells go through the cast chain,
    not the attack table. The invented `attackStart_TES4_cast*` attack
    entries are gone.
  * RACE VNAM Spell bit (`1<<9`) — unchanged (set when any creature sharing
    the race knows a spell).
  * **RACE QNAM LeftHand equip slot (0x13F43) — THE GATE (found live
    2026-08-23).** A spell is equipped into a HAND slot; VNAM only permits
    the class. Every vanilla caster race lists LeftHand (AtronachFlameRace
    LeftHand+Potion, HagravenRace Left+Right+Potion, SprigganRace/
    ChaurusRace/WispRace Left+Right); the non-caster WolfRace lists
    RightHand only — and so did our unarmed creature races. Bridge readback
    on a live scamp in combat: 100 magicka, weapon out, 77 units from the
    player, `HasEquippedSpell Left/Right = 0` → the engine never equipped a
    spell, so `bWantCast*` was never written and no graph/IDLE work could
    matter. Casters now get `[RightHand, LeftHand]`.
  * Note for testing: the Oblivion-gate template scamps
    (`MQ13TemplateGate1/2/3`, FULL "Scamp") carry NO spells in the source
    CREA records, so they cannot cast in either game; test casting against
    `CreatureScamp` / `CreatureScampStunted` (`player.placeatme 1203E9CB`
    with Oblivion.esm at load index 12).

<a id="cast-pin"></a>
### 7b-ii. Casters slide while casting — pinned with `bAnimationDriven` (2026-08-26)

**Symptom:** the scamp glides across the ground while its cast animation
plays. **Why it appeared now:** the strafe-locomotion pass (`5e868c8`) put
the `Left`/`Right` clips' root-motion speed into the MOVT strafe columns,
which were 0 before. The combat AI circles a target while it casts; with a
0 lateral max speed that command produced no movement, and now it does. The
cast slices themselves carry no root motion (`split_cast_clip` strips it;
scamp casttarget/castself measure 0.00 u/s), so any commanded velocity is a
slide. Melee attacks never slid because `BSIsActiveModifier_IsAttacking`
holds `IsAttacking`, which stops the combat controller's steering; the cast
chain held only `IsCasting`, which does not (mages walk while casting).

**The fix is vanilla's own:** `BSIsActiveModifier_Spells` now also binds
`bIsActive1 → bAnimationDriven`, so while the In/Loop/Out chain is active
the engine takes the actor's motion from the clip's (empty) root motion and
ignores the commanded velocity; the modifier clears it on exit. This is the
walking creature caster's mechanism, pointer-traced (not name-guessed) in
`chaurusbehavior.hkx`: `Casting_SpitAttack_MG` → modifier
`bAnimationDriven_IsActive` (BSIsActiveModifier, `bIsActive0 →
bAnimationDriven`) → clip `Attack_CastingA`; the same modifier wraps its
bite attacks, and the chaurus declares ONLY `ChaurusDefault_MT`. The vanilla
slaughterfish does it as an expression (`bAnimationDriven = IsStaggering ||
IsRecoiling`). Vanilla's MOVT records confirm casters never use a zeroed
movement type for this: `Hagraven_Magic_MT` and `NPC_MagicCasting_MT` carry
full speeds.

<a id="rooted-movt-failed"></a>
**⛔ DO NOT RETRY: an all-zero `TES4<x>Rooted` MOVT switched by
`iState = cond((IsCasting == 1), iState_<x>Rooted, iState_<x>Default)` at
the root.** The draugr-blocking shape (`DraugrBlocking_MT` is all-zero
SPED, and vanilla does switch iState onto it) shipped 2026-08-26 and
**broke casting entirely in game** — the scamp never cast at all. The
earlier claim that `IsActive_AnimDriven` appears only in vanilla get-up
subtrees was wrong; see the chaurus trace above. *bAnimationDriven pin
confirmed in game 2026-08-26 ("scamp sliding while casting seems better").*
`bAllowRotation` was added to the same modifier afterwards: the report also
said the scamp "has a hard time casting / throws fewer flares", and an
animation-driven actor cannot turn by itself while the AI faces its target
before releasing — falmerbehavior keeps `bAllowRotation` on for ranged
(hand type 7), as does our own attack modifier. *Unconfirmed.*

<a id="hold-carry"></a>
**A hold nobody ends is carried, not frozen (2026-12-21).** The AI charges a
spell or draws a bow first and lets go only when it has the target in its
aim. If the target runs off meanwhile, the pin kept the creature standing
there: scamp, ghost, spriggan, atronachs, minotaur, grummite and goblin
archers stood 16-20 s with 0-5 units walked, in every one of the repeated
fights. The same fight with vanilla actors: a flame atronach also holds its
spell for 9-17 s but walks 420-1924 units after the player with it, and a
skeleton archer walks with its bow drawn. Vanilla's `Mag_FF_LH_Loop2`
state blends the hold clip with the whole `LocomotionBlend`, and the falmer
bow state pins nothing.

Ours stays planted for `HOLD_SECONDS` (1.5 s; the longest aimed hold in 507
measured casts was 1.3 s, so an ordinary cast never changes), then a
`hkbTimerModifier` raises `holdTimeout` and the machine moves to a Carry
state: DefaultBehavior's own locomotion, which pins nothing. `Spell_Release`/
`attackRelease` leave it for the release clip as they leave the hold. The
charge, hold and release states each hold the pin themselves; a pin around
the whole chain cannot be undone from inside, because an outer
`BSIsActiveModifier` rewrites its variables every frame (tried first with a
`bInvertActive` in the Carry state: `bAnimationDriven` stayed 1). They hold
`bAllowRotation` with it, never the whole chain: with that left on in the
Carry state the AI commanded no movement at all.

<a id="attack-pin"></a>
**Melee attacks are pinned the same way (2026-10-08, pending in-game
confirmation).** `IsAttacking` stops the combat controller's steering but
not the velocity the actor already has: the Skyblivion land dreugh "slides a
bit after or before an attack and then starts moving". The chaurus wraps its
bites in `bAnimationDriven_IsActive` (above), so
`BSIsActiveModifier_IsAttacking` now also binds `bIsActive3 →
bAnimationDriven`. Oblivion instead walks while swiping: the land dreugh's
side swipes key legs, pelvis and root at priority 25, below the walk's 30,
and the upper body at 55 (its forward power attack keys everything at 55).
Layering such swipes over locomotion with bone weights is the faithful
alternative if pinned attacks look wrong.

<a id="strafe-direction-blend"></a>
**Strafing is a `Direction` blend, never an event-entered state
(2026-08-26).** After `5e868c8` the scamp "slides while strafing instead of
moving its legs": the StrafeLeft/StrafeRight STATES waited for
`moveLeft`/`moveRight` events that the engine never sends — a census of
every cached vanilla behavior (quadruped, wolf, chaurus, draugr, falmer,
slaughterfish) has no such event. The engine writes the `Direction`
variable and vanilla blends the gait clips on it: slaughterfish/chaurus
`DirectionalBlend` = `hkbBlenderGenerator` flags **48 (PARAMETRIC|CYCLIC)**,
min 0 / max 1, `blendParameter` bound to `Direction`, children anchored
Forward 0.0 / ForwardR45 0.125 / BackwardR45 0.375 / Backward 0.5 /
BackwardL45 0.625 / ForwardL45 0.875 (decoded from the child `weight`
fields; the speed blends are flags 17 SYNC|PARAMETRIC). So **Direction:
0 forward, 0.25 right, 0.5 back, 0.75 left, cyclic at 1.** The forward
`moveLeft`/`moveRight` events are gone.

**Second pass, same day — every direction child must be a SPEED BLEND,
and the blend goes UNDER the walk/run split.** The first pass hung bare
strafe clips beside the forward *state machine* in one flags-48 blend, and
the report was *"strafes and floats, legs move only a little, especially
at a distance"*: at a 32 u/s sideways walk the forward child's SpeedSampled
blend sits near its 5 u/s creep child, so any Direction short of a pure
strafe shows creeping legs under a translating body. Vanilla never does
that: chaurus `DirectionalBlend` (flags **49**, SYNC on) has four children
that are each `Slow@5 / Walk@nat / Run@350` blends, and draugr
`MT_Direction_Blend` (49) has eight, all blenders — never a state machine
under SYNC. Ours now: `_direction_family` wraps EACH gait family
(ForwardWalkState / ForwardRunState) in its own flags-49 blend whose
strafe/backward children are `_gait_speed_blend`s (creep@5 + clip@natural).
*Unconfirmed in game.*

Reading 64-bit SSE behavior graphs: `hkxcmd` cannot, but the packfile's
fixup tables can be walked directly — section headers at 0x40 (19-byte name
+ 7 u32: abs, local, global, virtual, exports, imports, end), local fixups
= strings/arrays, **global fixups = object pointers**, virtual fixups =
object starts with class names. That is enough to print every
`hkbModifierGenerator`'s modifier/generator by name.

### <a id="cast-idle-tree"></a>The cast IDLE tree: every caster casts with the left hand

**Code:** `tes5_import/actors/creature_idles.py` `_build_cast_idles`, `_build_block_idles`

Without this tree the AI's cast actions reach no graph event and the creature never casts, however
correct the graph and records are.

**The conditions are load-bearing.** The engine walks the same tree for an ordinary MELEE left attack.
Vanilla gates the magic branch with `HasEquippedSpell(Left) == 1` and the FireForget root with
`GetCurrentCastingType(Left) == 1`, so a melee swing falls through. Shipped unconditioned (2026-08-22),
every melee left attack went into the cast chain and the actor parked waiting for a release. The
concentration branch is omitted: every converted TES4 spell is FireForget.

**A caster that also blocks still casts with the left hand.** The guard is raised by the left-hand
actions, so until 2026-12-21 such a creature got the tree on the right hand, after the vanilla wisp.
But the AI equips a spell in the left hand whenever that hand is free, and its cast then ran
ActionLeftAttack into a tree that held only the guard: the caster sat in state 4 with `IsCasting` 0
forever. In the 2026-12-21 sweep all 12 parked Oblivion casters were blockers (minotaur lord, elytra,
gnarl, wraith, xivilai, spider daedra, goblin shaman). Vanilla's draugr is the model: one
ActionLeftAttack root, the magic branch first, `blockStart` as its later sibling.

**Not both hands.** The AI usually equips the spell in both. With a tree per hand the two casts overlap,
and the graph has one cast state: the first hand's release ends it and the other hand waits in state 4
for a fire event that never comes (minotaur lord, after 10 casts). Without a right-hand tree the right
caster's request is dropped and the left hand casts on.

**A staff casts with the right hand.** Oblivion's staves become right-hand weapons whose cast comes from
the right caster, so without a right tree a staff carrier did nothing: the grummite shaman (staff
`05E236`) went from 17 casts to 0 in two fights. The right tree is therefore built too, but every leaf
of it (release, ready and interrupt included) asks `GetEquippedItemType(Right) == 8`, a staff. A spell
the AI also holds in the right hand still finds no leaf and cannot cut into the left hand's cast.

<a id="cast-exit"></a>**Leaving the cast state raises InterruptCast.** The engine's caster waits in state 4 for the spell
fire event of the release clip. A stagger, a swing or a re-equip in that moment takes the graph out of
`FireForgetState` before the event, and the caster then waited forever: every later cast needs state 0. Seen in 1 of
48 fights of a centurion spider, and on demand by sending `Spell_Stop` during a release. Vanilla's flame atronach has
`InterruptCast` as the exit notify event of `FireForgetState` and `ConcentrationState` for this; so does our graph now.

<a id="cast-engine-protocol"></a>
### 7b-iii. WHY THE SCAMP RARELY CASTS — the engine side, measured live (2026-08-26)

Live readback (`tools/live/graph_vars.py`, read-only) of a circling scamp
that never fired: `bWantCastLeft=1`, `bMLh_Ready=1`, `IsCasting=0`,
`iLeftHandType=9` (spell in the left hand) for minutes, and the engine sent
the graph ONLY locomotion events (`moveStart/turnLeft/...` — never
`Spell_FireForget_LH`). The scamp's left-hand `ActorMagicCaster`
(`Actor+0x1A8+8*source`, state at `+0x30`) sat in **state 1** with the
flare spell loaded. Decoded from the GOG exe (all RVAs 1.6.659):

1. The AI's `CombatMagicCaster` calls `ActorMagicCaster` slot 3
   (`0x563030`): `CheckCast` ok → `Actor::SetWantCast(actor, hand, true)`
   (`0x641e30`, just `SetGraphVariableBool("bWantCastLeft")`) → state 1 →
   **return**. The engine never reads `bWantCastLeft` back and its own
   `IsCastReady` (`0x65eee0`, reads `bMLh_Ready`, refuses if actor flag
   bit 21 at `+0x204`) is only used by combat-behavior-tree nodes.
2. State 1 → 2 happens ONLY in `LeftHandSpellCastHandler::executeHandler`
   (`0x75d950`; right hand `0x75d9a0`): `GetMagicCaster(hand)`, and if its
   state is 1, `0x571820` sets state 2 and calls slot 4 (`0x5630e0`) =
   `PerformAction(DefaultObject 45 = ActionLeftAttack)` → the IDLE tree →
   `ENAM Spell_FireForget_LH` into the graph. `Spell_Ready/Release/Stop`
   are likewise IDLE ENAMs (`AtronachFlameActionLeftReady/Release/
   Interrupt`), and `MLh_SpellFire_Event` is the one cast tag the exe knows
   by name (animation-string table `+0x430`). **None of
   `Spell_FireForget_LH`, `Spell_Release`, `Magic_Equip`, `BeginCastLeft`
   is a literal in the exe** — every engine→graph cast event comes from
   IDLE records, and every graph→engine one is looked up by name.
3. Handlers are `BSTCreateFactoryManager` entries keyed by CLASS name
   (93 of them live: `LeftHandSpellCastHandler`, `LeftHandSpellFireHandler`,
   `InterruptCastHandler`, `HitFrameHandler`, `WeaponRightSwingHandler`,
   `MTStateHandler`, `MotionDrivenHandler`, …). At dispatch
   (`Actor::ProcessEvent 0x645160` → `0x657600`) the event TAG is looked up
   in a **per-actor** hash map hanging off `MiddleHighProcess+0xF8`
   (entries `+0x38`, capacity `+0x1C`, parent map `+0x40`), whose values are
   handler instances. That map is the only place the binding *event name →
   handler* exists; `tools/live/anim_event_handlers.py` dumps it for any
   loaded actor. Vanilla graphs (atronach, chaurus, draugr, falmer, human
   0_master/magicbehavior) all raise `BeginCastLeft` from a
   `SEND_ON_FALSE_TO_TRUE` expression, so the expected binding is
   `BeginCastLeft → LeftHandSpellCastHandler`; ours raises the same event
   once — and the engine did not advance. The dump will show whether our
   actor's map lacks the binding (a per-graph/per-project population issue)
   or the event never reaches dispatch. **Dumped 2026-08-26: the scamp's
   map binds `BeginCastLeft -> LeftHandSpellCastHandler` (also
   `BeginCastRight/Voice`, `InterruptCast -> InterruptCastHandler`,
   `weaponSwing -> WeaponRightSwingHandler`, `weaponDraw ->
   RightHandWeaponDrawHandler`, `HitFrame`, `preHitFrame ->
   AnticipateAttackHandler`, `StartAnimationDriven`, `MTState`, 88 in
   all; `BSResponse<BSFixedStringCI, Actor>`, case-insensitive). So the
   graph raises the right event; the failure is the EDGE: `BeginCast_EEM`
   was `SEND_ON_FALSE_TO_TRUE` (vanilla's mode), the engine never
   rewrites `bWantCastLeft` while its caster waits in state 1, and once
   the single edge is spent nothing can re-fire it. Now
   `EVENT_MODE_SEND_ON_TRUE`: the handler is a no-op outside state 1 and
   `IsCasting=1` silences it once the cast starts, so repeating the event
   costs nothing and cannot be missed. *Shipped 2026-08-26, unconfirmed.*
   (The chaurus's `(iCurrentStateID == 0)` and the falmer's `(iCombatState
   == 0)` terms are Bethesda's own re-arm hacks for the same edge problem;
   they would not have helped an actor that never left DefaultState.)
4. The `sae` console command does NOT reach these handlers (it injects into
   the graph; handlers fire on graph-RAISED events), so `sae BeginCastLeft`
   proves nothing either way.

🛑 Two crashes while probing: (a) `GetAnimationGraphManager` called ~100×
from the bridge thread preceded a CommunityShaders render-thread crash
(unproven); (b) a bridge `hook` on `RightHandSpellCastHandler::
executeHandler` crashed the game on its first firing (frame 0 = the hook
trampoline, id 42820+0x11). **Read memory; never hook engine handlers.**

### 7c. Swimming (implemented 2026-08-22)

The engine sends `swimStart`/`swimStop` (already routed by the
`ActionSwimStateChange` IDLE tree) and writes the graph variable
`isSwimming`. Vanilla's quadruped graph switches movement type on it —
`iState = cond((isSwimming ==1), iState_BearSwimDefault, iState_BearDefault)`
verbatim — which is what gives the actor its water speeds.

What ships:

- `classify_clips` claims the whole authored swim set (`SWIM_CLIPS`:
  swimforward / swimfastforward / swimidle / swimbackward / swimturnleft /
  swimturnright — previously only swimforward survived).
- The `SwimState` wraps a `SwimBehavior` sub-machine mirroring the land
  standing/locomotion split, driven by the SAME engine locomotion events:
  SwimIdle ⇄ SwimMove (a `SpeedSampled`-parametric blend of
  slow/forward/fastforward at natural anchors) ⇄ SwimBack, plus the turn
  states. Water natives (slaughterfish) finally idle, turn and back up.
- `movement_type_names` gains `TES4<x>Swim` when swim clips exist; the
  graph declares `isSwimming` + the vanilla-verbatim iState switch
  expression; `creature_races._build_movts` emits the matching MOVT with
  the swim clips' own speeds (`_movt_sped_swim`).

<a id="water-native"></a>
**Water natives get NO SwimState — the swim set IS the locomotion
(2026-08-26).** In-game: *"the slaughterfish does not attack"*. Two causes,
both measured:

1. `EQUIP_STANCES` listed no `swim*` spellings, so the fish's
   `swimhandtohandattackequip/unequip` (NiControllerSequence names literally
   `Equip`/`Unequip`) fell to the attack sweep and shipped as two of its
   five "attacks"; it was the only creature in a 235-folder census with no
   equip stance. The swim spellings are now in the table (slaughterfish ×2,
   baliwog `swimhandtohandequip`, murkdweller `swimequip`).
2. **Structural, and the real blocker:** attack transitions are LOCAL to
   `DefaultState`, but a fish spawns in water, the engine sends `swimStart`
   immediately, and the graph parks in the `SwimState` sibling for good —
   `attackStart_*` reaches no transition. Vanilla `slaughterfishbehavior.hkx`
   has no land/swim split at all: `DefaultBehavior` IS the swim gait
   (Swim_Forward/FastForward blend, canned Swim_Left90/Right90, MainIdle →
   SwimIdleBehavior), with `AttackState`/`StaggerState`/`RecoilState` as
   root siblings driven by the ordinary `moveStart`/`turnStart`/
   `attackStart_*` events and ONE movement type (`SlaughterfishSwim_MT`).
   `classify_clips._promote_water_native` now builds exactly that: when a
   creature has `swimforward` and no land gait clip of ANY spelling
   (`forward`/`backward`/`turnleft`/`turnright` substrings — grummite's
   `forwardwalk` and horker's `walkforward` keep them amphibious), the swim
   clips move into the MoveForward/run/Turn/idle slots, `swimhandtohandidle`
   becomes the combat idle, and `swim` is emptied so no SwimState, Swim MOVT
   or iState switch is built; the Default MOVT carries the swim speeds.
   Census: slaughterfish (Oblivion, Nehrim) and dreugh (Morrowind_ob) are
   the water natives.

An AMPHIBIAN had the same gap — its attack transitions lived on DefaultState,
so it could not attack while in its SwimState. One that ships swim attack
clips and has at most one weapon stance now plays them there: see
[Swim attacks live in the swim state](#swim-attacks). *Fish promotion shipped
2026-08-26, awaiting in-game confirmation.*

### 7d. Blocking (implemented 2026-08-22)

Vanilla contract (frost atronach = the unarmed-blocker layout, draugr = the
armed one): the engine sends `blockStart`/`blockStop`/`blockHitStart`/
`blockHitStop`, writes `iWantBlock`, and reads `IsBlocking` back from the
graph. An unarmed creature raises its guard by "holding the left attack" —
`AtronachFrostLeftAttack` ENAM=`blockStart`, `...LeftRelease`
ENAM=`blockStop`, plus `ActionBlockAnticipate → blockStart` and
`ActionBlockHit → blockHitStart`, all IDLE-routed.

What ships:

- `classify_clips` claims the guard/flinch pair (`BLOCK_CLIPS`: blockidle/
  block + blockhit, generic first then the stance-prefixed variants).
- Graph: looping `BlockState` + single-play `BlockHitState`, both wrapped in
  a `BSIsActiveModifier` holding `IsBlocking`; `blockHitStart` interrupts
  the guard, the flinch fires its own `blockHitStop` at clip end so the
  guard resumes even if the engine never sends the stop; `blockStop` exits.
  `IsBlocking`/`iWantBlock` declared only for blockers (vanilla splits the
  same way).
- `creature_idles._build_block_idles` replicates the frost-atronach IDLE
  routing. A creature with BOTH lanes (goblin) blocks on the left-hand
  actions and casts on the right — the wisp split.

### <a id="creature-bow-chain"></a>7d-ii. Bow attacks: vanilla's draw, hold, release chain (2026-12-02)

**Code:** `hkx_anim.split_bow_clip`, `behavior_clips.bow_phase_defs`,
`behavior_actions.build_bow`, `tes5_import/actors/creature_idles._build_bow_idles`

**Symptom:** a Morrowind skeleton archer didn't work while holding a bow: it
never fired an arrow.

**Cause:** a bow attack in Skyrim is a handshake, not a single swing clip. The
engine starts it from an IDLE under `ActionRightAttack` (event
`bowAttackStart`, gated on `GetEquippedItemType == 7`). It then waits in
attack state 9 (arrow attached) for the graph to report the draw, and releases
through an IDLE under `ActionRightRelease` (event `attackRelease`). We shipped
the bow clip as an ordinary attack, so none of those idles or events existed.

**Fix:**
- `_claim_bow` takes the first attack clip whose text keys carry `Hold` and
  `Release` (Oblivion's bow vocabulary: `Attach`, `Hold`, `Release`) as the
  bow. The Morrowind split maps `shoot attach` / `shoot max attack` /
  `shoot release` onto those keys (`creature_split_morrowind._MARKERS`).
- `split_bow_clip` cuts it into `Bow_Draw` (start to Hold), `Bow_Drawn` (the
  Hold pose held, looping) and `Bow_Release` (Hold to end). Draw fires
  `arrowAttach` at the Attach key and ends on `bowDrawn`; Release fires
  `arrowRelease` at the Release key and ends on `returnToDefault`.
- `build_bow` wraps the three in `BowAttackState`. It is entered on
  `bowAttackStart`, any state goes to Release on `attackRelease`, and it
  notifies `BowDraw` on entering Draw, `BowRelease` on entering Release, and
  `bowReset` / `attackStop` / `arrowDetach` on exit, as vanilla's Falmer
  graph does. **Without the BowDraw/BowRelease notifies the engine stuck at
  attack state 9.** With them it cycles 8 → 12 and the arrows hit.
- The IDLEs copy `DraugrBowAttackRight` / `DraugrRightAttackRelease`'s
  conditions verbatim. When the creature's cast tree already owns the
  right-hand attack and release roots, the bow idles hang under those roots.
- Morrowind names the hand attach nodes `Weapon Bone` / `Shield Bone`;
  `hkx_skeleton.ATTACH_RENAMES` maps them to Skyrim's `WEAPON` / `SHIELD`,
  without which the bow was not drawn in the hand.

Confirmed on the headless instance: the archer draws, holds, fires, and the
player's health drops. NPC archers don't use up arrows in Skyrim, so the
health drop is the measure, not the archer's arrow count.

### 7e. Still unwired (measured 2026-08-21, unchanged)

Remaining classes of authored-but-unused clips, by cost:

| Class | Files | Creatures | What is lost |
|---|---|---|---|
| Stance locomotion (`handtohand*`, `onehand*`, `twohand*`, `staff*`, `bow*`) | ~500 | 47 | An armed creature walks with the generic unarmed `forward.kf`; the authored `onehandforward.kf` etc. is never used. Vanilla drives these from `iRightHandType`, which we already declare and set. |
| ~~`left` / `right` strafe~~ | 76 | 38 | **Implemented 2026-08-26 (`5e868c8`)**: StrafeLeft/StrafeRight locomotion states + MOVT strafe columns. Side effect on casters: see [7b-ii](#cast-pin). |
| `jumpstart` / `jumploop` / `jumpland` | 9 | 3 | No jump states. |

---

## 8. Ground speed: BAKED, not commanded (rewritten 2026-08-22)
<a id="8-ground-speed-baked-not"></a>

**Symptom (twice-reported): "the mountain lion runs in slow motion."**

Oblivion moved a creature at the Speed-attribute GMST formula (walk =
`fMoveCreatureWalkMin + (Max−Min)×Speed/100`, run = `walk×fMoveRunMult`;
5.0/300.0/3.0 from the export) regardless of the animation — clips just
slid. The lion's gallop clip is only 200 u/s natural, so clip-natural MOVT
speeds made it crawl (first report). The 2026-07-16 fix raised MOVT to
`max(natural, formula)` capped at rate-scaled blend children (run@0.75/1.5/
2.0 etc.) — and the lion STILL ran in slow motion in game (second report),
so the runtime-rate-ladder theory is dead. It also had no vanilla
precedent: **every vanilla creature's commanded MOVT speed equals its run
clip's natural speed at playback rate ~1.0** (chaurus `Forward_Run`: blend
anchor 350.267 = MOVT run = clip natural; sabrecat 563 = run clip 490 ×
1.15 = MOVT; wolf 555 likewise).

**The fix: bake the formula into the animation file itself.**
`hkx_anim.timescale_clip` compresses the walk/run clips' timelines at
conversion (factor = formula/natural, capped ×1.4 walk / ×2.0 run —
`generate_creature_project` `attr_speed` = the folder's MAX `DATA.Speed`,
from `creature_pipeline._speed_attr_by_folder`), so the shipped
`runforward.hkx` REALLY IS a 400 u/s gallop. Everything downstream — root
motion, `speeds`, blend anchors, MOVT SPED — is derived from the baked file
and agrees at rate 1.0 by construction; no runtime component can ignore it.
Mountain lion: walk 23.2→32.5 u/s, run 200→400 u/s (vs 457 formula at the
×2.0 cap; vanilla sabrecat runs 563).

**Two gait families in two states (2026-08-23).** The first bake layout put
walk and run in ONE 3-child blend (slow@5 / walk / run) and the lion
"briefly broke into a bad pose while running": the gallop's only blend
neighbour was the 2.9 s stalking walk, so every dip of `SpeedSampled` below
the run anchor SYNC-blended a phase-warped walk pose into it (the old
7-child ladder never showed this because the top anchor's neighbours were
the same run clip at other rates). Vanilla's answer (sabrecat
forwardlocomotion.hkx, verbatim shape): `ForwardWalkState` (walk family:
slow@5 + walk@1.0) and `ForwardRunState` (run family: RunSlow@0.75 +
Run@1.0 — the SAME clip) as separate states in `ForwardLocomotionBehavior`,
`startStateId` bound to `iMovementSpeed = cond((Speed < 100), 0, 1)`, and
`runStart if (SpeedSampled > hi)` / `walkStart if (SpeedSampled < lo)`
switching with hysteresis (`gait_thresholds`: midway between the walk anchor
and the run-family bottom, 15% band; lion 141/166). The gallop now only ever
blends with itself. Comparison operators in expressions must be XML-escaped
(`&lt;`/`&gt;`) or hkxcmd refuses the file.

Text keys, foot enums, SoundPlay times and the root-motion curve all scale
with the bake; cast/swim/block clips are untouched (no formula applies).

**The bake must land on the 30 fps grid (2026-08-23, "limbs going every
which way").** The first bake merely compressed the sample spacing, shipping
a 60 fps file (`frameDuration` 0.0167 under a block layout still sized for
30 fps) — a timing no vanilla animation has, and the lion's limbs exploded
while running. `timescale_clip` now RESAMPLES the tracks (linear / sign-
continuous quaternion nlerp) onto exactly 1/30 s frames and snaps the
duration to the grid (lion run: 46 frames @1.5 s → 24 frames @0.767 s,
`frameDuration` 0.03333 — identical timing fields to a native clip).

---

## 9. Clip claiming: the AnimGroup is the binding, not the filename (2026-08-27)
<a id="9-clip-claiming-animgroup-binding"></a>

**Symptom:** "the Morrowind_ob nix hound slides while moving forward" — the
actor translates across the ground with the idle pose playing.

**Cause:** `classify_clips()` claimed locomotion clips by exact FILENAME stem
(`forward` / `runforward` / `fastforward`). The nix hound spells its gaits
`walkforward.kf` and `walkfastforward.kf`, so nothing matched, every gait clip
fell into the dead `extra` bucket, and the generated graph had **no
MoveForward state at all** (measured: `MoveForward` occurred 0 times in the
built behavior hkx, and all eight `speeds` in the manifest were `null`).
The engine still drives translation from MOVT, so the actor slid.

What actually binds a clip to a behaviour is the **NiControllerSequence name**
— the AnimGroup — stored inside the .kf; the CS Animation tab and the engine
both read that, and a folder is free to spell the file however it likes.
Decoded from the nix hound's own KFs:

| File | AnimGroup |
|---|---|
| `walkforward.kf` | `Forward` |
| `walkfastforward.kf` | `FastForward` |
| `handtohandforward.kf` | `Forward` |
| `handtohandstagger.kf` | `Stagger` |

**Fix:** `read_animgroup()` + `_claim_by_animgroup()` in `hkx_behavior.py`.
The AnimGroup pass runs AFTER every stem table and fills only slots still
empty, from clips no stem claim took. Three contracts make it safe:

1. **Stems stay authoritative.** An AnimGroup is deliberately NOT unique —
   `idle.kf`, `handtohandidle.kf` and `twohandidle.kf` all declare `idle`, so
   AnimGroup alone cannot tell a stance variant from the base clip.
2. **Swim clips never fill land slots.** `swimhandtohandfastforward.kf`
   declares `FastForward` too; the murkdweller ships a full land set AND a
   full swim set, and without the guard its land run gait was filled with a
   swim clip.
3. **The base gait outranks a stance variant** (sorted by
   `ATTACK_STANCE_PREFIXES`): the graph builds ONE MoveForward, and
   `walkforward.kf` is the right base for it, not `handtohandforward.kf`.

`read_animgroup()` is a header-only read — the name is the first field of
block 0, so nothing past the header is decoded (0.057 ms/file vs a full pyffi
parse). The layout is nif.xml's `Header` compound verbatim; the three traps
are that Export Info and User Version 2 share the `User Version >= 10` gate,
`Block Size` starts at **20.2.0.7** (not 20.2.0.5), and the string table at
20.1.0.3. Verified against pyffi's own header read on all **3211** creature
KFs in the three test plugins: **zero mismatches**.

**Scope (measured A/B over all 182 folders holding skeleton.nif + .kf):**
0 regressions, 124 unchanged, 58 gained states — **48 creature folders were
sliding**, not one. Nearly the whole Morroblivion tree was affected: ash
slave, ash vampire, ash ghoul, ash zombie, ascended sleeper, corprus
lame/stalker, bone lord/walker, greater bonewalker, ancestral ghost, dwarven
spectre, golden saint, daedroth, ogrim, winged twilight, frost/storm
atronach, bull netch, kagouti, hulking fabricant — plus alit, bettynetch,
cliffracer, horker, shalk, sphere/steam centurion and the `aa_blood` set.

Two extras the fallback picks up for free: `mehrunesdagon` gains its turns
(`handtohandturnleft/right`), and the ogre's run gait is claimed from a
**typo'd** `fastfoward.kf` that no stem table could ever match.

Post-build check on the nix hound: `walkforward.hkx` + `walkfastforward.hkx`
now ship, and the previously-null speeds are baked from real root motion —
walk **88.686**, run **366.768**. Of the 64 built Morrowind_ob projects, 60
have a MoveForward; the 4 without (kwamaqueen, lastdwarf, motrapanims, raven)
ship no forward clip of any spelling in the source and are stationary or
scripted actors.

Guarded by `TestAnimGroupFallback` in `tests/test_creature_anim.py`.

### 9a. MOVT lives in the ESM — `--creatures-only` is only half the build

Rebuilding creatures after the §9 fix made the nix hound walk, but
**incredibly slowly** in game. The clips were correct; the RECORD was not.

`movt_sped()` (`tes5_import/actors/creature_races.py`) reads `proj['speeds']` from
the creature project manifest and falls back to the vanilla dog's
`_DOG_WALK = 74.54` when a speed is missing. Before §9 the nix hound had no
gait clip at all, so every `speeds` entry was `null` and its MOVT shipped
**74.54 walk / 74.54 run**. `--creatures-only` regenerates the meshes and the
manifest but does NOT rewrite the ESM, so those stale dog speeds survived the
creature rebuild: the engine commanded 74.54 while the animation was baked
for 88.69/366.77, and the actor crawled.

**Any change that moves a manifest `speeds` value needs `--import-only` too.**
The MOVT/animation invariant (commanded speed == the shipped clip's natural
speed at rate 1.0) is only true when both halves are built from the same
manifest. After the import rerun: nix hound MOVT reads 88.69 / 366.77 and
agrees with its clips.

Post-rebuild census: of 143 MOVT records, exactly **4** still carry the 74.54
fallback — `raven` and `kwamaqueen`, the two built creatures that ship no
forward clip of any spelling. That is the fallback doing its job, not a gap.

**The ×1.4/×2.0 cap is GONE (2026-08-30), replaced by a frame floor.** The
flat factor cap bounded the wrong variable: resampling damage depends on the
OUTPUT frame count, not the ratio, so a long clip with samples to spare was
clipped just as hard as a short one. It also had no measured origin — the
1.4/2.0 were literals carried over from the deleted rate-scaled blend ladder
(`walk@1.4`, `run@0.75/1.5/2.0`) when `a4fdb47` replaced it with the bake.

`_bake_factor` now caps at `max(dur*fps/(MIN_BAKED_FRAMES-1), cap)` —
`MIN_BAKED_FRAMES = 15`, the MINIMUM frame count of 30 vanilla creature
locomotion clips read out of `Skyrim - Animations.bsa` (horse `runforward`
15 frames / 0.467 s; median 31; max 121 mammoth walk). Keeping the old cap as
the floor of the ceiling means the change can only ever RAISE a factor — a
first attempt that dropped it regressed 11 short run clips (imp 2.0→1.429,
fabricanthulking 2.0→1.086) before being corrected.

Effect: **105 clips across 84 creature folders speed up, 0 regress**
(Morrowind_ob 44, Nehrim 41, Oblivion 17, ElsweyrAnequina 3; 83 walk / 22
run). Ash vampire walk now reaches its full 46.30 formula (factor 2.96,
65→23 frames); mountain lion walk 1.4→6.57; wraith run 2.0→8.57.

## DEAD END: re-rooting the ragdoll at anim bone 1
<a id="ragdoll-root-bone1-dead-end"></a>

DEAD END, do not rebuild: "re-root the ragdoll at anim bone 1"

A `_ensure_root_at_bone1()` used to live here, on the theory that the ragdoll
root must map to ANIM BONE 1 because vanilla dog's mapper #0121 maps ragdoll
`A0 -> Canine_COM` (anim bone 1).  THREE variants were built and all three
were user-confirmed BROKEN (corpses stopped ragdolling entirely and stood
upright).  The theory itself is wrong:

  vanilla dog bone 1 'Canine_COM'  world z = 59.3  <- UP IN THE BODY
  scamp/rat  bone 1 'Bip01 NonAccum' world z = 71.7 / 27.3  (their NPC Root
      carries the elevation, so NonAccum IS the trunk bone -> they work)
  lion/boar/dog bone 1 'Bip01 NonAccum' world z = 0.0  <- AT THE FEET,
      and 'Bip01 Spine0' (bone 2) is the trunk, 33-53 units up.

The real invariant is "the ragdoll root is the TRUNK bone directly under
NPC Root", NOT "bone index 1".  On lion/boar/dog `Spine0` ALREADY satisfies
it, so `extract_ragdoll`'s natural root choice is correct and needs no
adjustment; re-targeting moved the trunk body's FRAME to the ground while
compensating the capsule offsets, and the engine's pose mapper /
worldFromModel work off bone frames, not capsule offsets -> no simulation.

The three variants, for the record: (1) hub inserted with a capsule spanning
bone 1 -> old root = a 67-unit r=16.8 bar through the whole creature;
(2) compact hub at the trunk = an exact duplicate of Spine0, doubling trunk
mass; (3) re-target the existing root body onto bone 1 = trunk frame at the
feet.  See docs/commentary/asset_convert_creature.md#ragdoll-root-bone1-dead-end.

## The clip claim tables

**Code:** `asset_convert/havok/behavior_clips.py`

Split out of `hkx_behavior.py` — the taxonomy references nothing from the Havok
XML builders, so the dependency is one-directional.

Each table maps a role to `.kf` basenames in priority order. Claim ORDER is
load-bearing: every pass marks what it took, so a table matched later cannot
steal a name an earlier one claimed. `handtohandattackequip` contains `attack`
and would be mistaken for an attack clip if equip were claimed after the
attack sweep.

### <a id="forward-blend-layout"></a>The MoveForward and Run blend layouts

**Code:** `asset_convert/havok/behavior_clips.py` — `speed_blend_plan`,
`run_blend_plan`, `state_defs`.

**The walk blend** is the vanilla MONOLITHIC-creature layout, verbatim from
`chaurusbehavior`'s `Forward_Blend` (a single-file project like ours): a
slow-creep child at anchor 5 u/s (the engine's sandbox creep) plus the walk and
run clips at their NATURAL anchors, all at `playbackSpeed` 1.0. Every vanilla
top anchor equals the clip's real root-motion speed AND the MOVT commanded
speed — chaurus 350.267, wolf 555, sabrecat 563.

The slow child keeps its rate-scaled form (chaurus `WalkSlow@0.058` → 5): that
pair IS how vanilla stops sandbox-creep gliding.

**REVERTED — the rate-scaled ladder.** A 2026-07 attempt used walk@1.4 and
run@0.75/1.5/2.0 to stretch slow Oblivion gaits up to the attribute-formula
speed at runtime. It had no vanilla precedent at the top anchor and the lion
still ran in slow motion in game. Oblivion's higher ground speed is now BAKED
into the shipped clips instead (`hkx_anim.timescale_clip` in
`generate_creature_project`), so the speeds reaching these planners are already
final and rate 1.0 is correct by construction. See
[§8](#8-ground-speed-baked-not).

**The creep ladder (confirmed in game 2026-10-10, Skyblivion land dreugh).**
Reported: "creature attacks, slides forward slightly, finally starts walking",
and a slide at every animation switch. The 60 s live trace
(`tools/live/graph_trace.py`) showed the engine ramping `Speed` from 5 to
199 u/s at ~580 u/s^2 after every `moveStart` (RACE accel 1.0, same as
vanilla) and commanding 49/62/88/127 u/s while closing in. A Havok sync blend
averages its children's DURATIONS, so between two anchors the clip's rate is
the harmonic, not linear, interpolation: with only creep@5 and walk@155 the
legs cycled at 23 u/s while the body moved at 127. Vanilla fills the range:
wolf `ForwardWalkBlend` walk@1.0 / walk@1.4 / trot@0.7 / trot@1.0 / trot@1.5
(anchors 74.5, 104, 201, 287, 425), sabrecat trot@1.0 / trot@2.0, horse
trot@0.704 / trot@1.0 — neighbours 1.4-1.5x apart. `creep_ladder` does the
same: the gait clip at rates stepping `LADDER_STEP` (1.5) down from natural
until the anchor would drop under twice the creep, then the creep child.
Dreugh walk: 5 / 13.6 / 20.5 / 30.7 / 46 / 69 / 103 / 155; worst leg/ground
ratio at a gap midpoint 0.12 -> 0.96 (the 5 -> 13.6 creep gap stays at 0.79,
vanilla's is 15x wide). The run-family start state now switches at the same
`runStart` threshold instead of a literal 100. Ruled out on the way:
transition-effect motion flags (changed nothing in game), `bAnimationDriven`
on locomotion (stopped walking), vanilla foot IK (`lockFeetWhenPlanted` is
false on every vanilla creature; dog/troll/mudcrab ship none), and
`FLAG_USE_VELOCITY_SYNCHRONIZATION` (no code in 1.6.1170 tests bit 0x100).

**The run blend is its own state**, never mixed with the walk clip. Vanilla
sabrecat `forwardlocomotion`: `ForwardRunBlend` = `RunSlow@0.75` / `Run@1.15` —
the SAME clip at two rates — in a `ForwardRunState` separate from the walk/trot
family, switched by `runStart`/`walkStart`.

**REVERTED — the 3-child single blend.** The first layout (2026-08-22) put the
stalking walk clip (2.9 s cycle) directly beside the gallop (0.75 s) as its only
neighbour. Every dip of `SpeedSampled` below the run anchor SYNC-blended a
phase-warped walk pose into the gallop — the lion's "briefly breaks into a
sprint then slows again".

### <a id="state-defs-end-events"></a>Clip-end events in `state_defs`

`end_evt` is the clip-END trigger registered in both the graph and the
animationdata cache. Single-play clips fire `returnToDefault` (vanilla
convention — the root state machine's global wildcard routes it back to
`DefaultState`). The completion events the ENGINE listens for —
`attackStop`/`recoilStop`/`staggerStop` — are state `exitNotify` events, not
clip triggers.

One exception: an amphibian's swim attack clip ends on `attackStop`.
`returnToDefault` would take the graph out of `SwimState`, so the clip's end
has to be an event the swim machine can answer by itself
([Swim attacks live in the swim state](#swim-attacks)). Its state still sends
`attackStop` on exit like every other attack state.

`CombatStance` is the looping combat-idle clip nested under the standing idle
switch (`combatStanceStart`/`Stop` local transitions, routed from the engine's
`ActionDraw`). The `weaponDraw` reply the combat controller waits for is sent by
the root-level `StartCombat`/`StopCombat` expression-modifier pair (vanilla
quadruped layout), not by a state.

### <a id="strafes-are-blends-not-states"></a>Strafes are Direction blends, not states

`LOCOMOTION_STATES` `StrafeLeft`/`StrafeRight` carry no enter/exit event.

Census over 53 vanilla creature folders: `left` 37, `right` 37,
`handtohandleft`/`right` 30 each — every one was landing in the dead `extra`
bucket and never reaching the output folder.

They are NOT states and NOT event-entered: no vanilla graph has a
`moveLeft`/`moveRight` event (census of every cached vanilla behavior —
quadruped, wolf, chaurus, draugr, falmer, slaughterfish: none). The engine
writes the `Direction` variable and vanilla blends the gait clips on it
(slaughterfish/chaurus `DirectionalBlend`), so these clips are children of the
forward state's Direction blend. As event-entered STATES they never played: the
forward clip kept running while the MOVT strafe columns moved the actor
sideways — "scamp slides while strafing instead of moving its legs", in game.

### <a id="swim-clips"></a>Swimming

The engine sends `swimStart`/`swimStop` when the actor enters/leaves deep water
and (vanilla `quadrupedbehavior`) the graph declares `isSwimming`
(engine-written) plus a swim MOVEMENT TYPE switched by an expression —
`iState = cond((isSwimming ==1), iState_BearSwimDefault, iState_BearDefault)`,
verbatim in the shared quadruped graph.

Oblivion ships a full swim gait set per swimming creature. Vanilla sabrecat
proves a single looping `SwimForward` is enough for a land animal, but water
natives (slaughterfish) need the idle/turn/backward states too, so the swim
sub-machine mirrors the land Default structure driven by the SAME locomotion
events — the engine keeps sending `moveStart`/`turnLeft`/… while swimming.

### <a id="block-clips"></a>Blocking

The engine sends `blockStart`/`blockStop` when the combat AI raises/drops a
guard, and `blockHitStart`/`blockHitStop` when a blocked blow lands; the graph
reports the guard back through `IsBlocking` (vanilla `draugrbehavior`:
`blockStart` → `<stance>_Block`, `blockHitStart` → `<stance>_BlockHit`,
`IsBlocking` bound in the block states, `iWantBlock` declared for the engine).

Oblivion ships `blockidle` (the held guard) and `blockhit` (the impact flinch)
for ~20 creatures; without these states the events fell into the dead `extra`
bucket and those creatures could never block at all.

**A guard must lead into the attacks (2026-12-21).** The AI does not lower its
guard before it swings: it sends `attackStart_*` while `iWantBlock` is still 1.
Vanilla's armed blockers (`draugrbehavior`, `falmerbehavior`) repeat every
attack transition on their block state. Ours left it on `blockStop` alone, so
the event was dropped, and the AI kept asking for the attack instead of asking
for `blockStop`: skeletons stood behind their guard for up to 35 s, 79-86% of
the fight, with 0-2 swings. `build_block` now takes DefaultState's attack
transitions.

Generic names come first, then the stance-prefixed variants — census across all
exports: `blockhit` 39, `handtohandblockhit` 31, `onehandblockhit` 26. Creatures
block in ONE stance, so the first authored guard wins.

### <a id="resume-locomotion"></a>Returning to a stride, not to standing

**Code:** `behavior_locomotion.build_default`.

Reported: converted creatures "sometimes slide forward without walking" (land
dreugh, others). `DefaultBehavior` entered Locomotion only on `moveStart`,
and every action (attack, recoil, stagger, equip, cast) leaves through the
root and comes back via `returnToDefault`, restarting `DefaultBehavior` at
Standing. The engine sends `moveStart` once when movement begins, so an
actor that attacked or flinched mid-stride came back standing and slid at
its commanded speed. Vanilla's graphs declare `iSyncIdleLocomotion` (wolf)
and bind the idle/locomotion machine's `startStateId` to it (the 1HM graphs
the gun patch extends do the same); a bound start state is written back as
the machine changes state, so re-entry resumes the stride. Pending in-game
confirmation.

### <a id="single-play-clips"></a>Single-play interrupts

The clip fires `returnToDefault` at its end (vanilla-verbatim; the transition
back is the root's `returnToDefault` global wildcard) and the STATE notifies its
stop event on exit, so the engine's combat/stagger controllers see completion.

`Death` is the exception: no exit notify and no end trigger, because the clip
holds its last pose (dead on the ground). Ragdoll death is handled by the outer
wrapper state machine.

Recoil and stagger are claimed by the bare stem first, then by a land-stance
copy (`handtohandrecoil`, `onehandstagger`, ...). Oblivion's land dreugh
authors only `handtohandrecoil.kf` / `handtohandstagger.kf` (AnimGroups
`Recoil` / `Stagger`), so the bare-stem table alone left it with no hit
reaction and no stagger state at all. Death takes no stance copy: it would
swap a creature's ragdoll death for an animated one.

#### <a id="hit-window-attacks-only"></a>Only an attack clip carries a hit window

**Code:** `_ClipSet._meta` in `asset_convert/havok/hkx_behavior.py`.

Oblivion's recoil and stagger kfs can carry a `Hit` text key, and the
`weaponSwing`/`preHitFrame`/`HitFrame` triple used to be derived for every clip
that had one. The engine binds those events to its swing handlers per actor
(`weaponSwing -> WeaponRightSwingHandler`, `HitFrame`, `preHitFrame ->
AnticipateAttackHandler`), whatever state the graph is in, and only `attackStop`
clears the attack. A recoil or stagger state exits with `recoilStop`/`staggerStop`,
so after the first recoil the actor stayed "mid-attack" for good: it moved and
chased but never started another attack. Vanilla never does this: of 155 recoil
and 299 stagger clips in the LE `animationdatasinglefile.txt`, none carries any of
the three.

Found on Nehrim's intro black troll (`SchattenrufAlptraumTroll01`): Celebro blocks
its first swing (contact, no damage), the engine sends the troll `recoilStart`, and
its `recoil` clip fired `weaponSwing@0.2`/`HitFrame@0.5`. The earlier trolls
fight the player, who rarely blocks. Casts, recoils, staggers and every other
non-attack clip now get no hit window; a keyless attack still gets one 40% in.
Confirmed in game: the troll attacks repeatedly.

### <a id="equip-clips"></a>Weapon draw and sheathe

The engine moves a weapon from its sheath node (`Prn=WeaponMace` etc.) into the
hand (`WEAPON`) as part of playing the EQUIP animation — it is the graph, not
the record, that arms an actor.

Vanilla proves the point: the weapon-using creature graphs carry equip states
and `iRightHandType` (`draugrbehavior` 436 KB, `falmerbehavior` 276 KB), while
the bare-handed ones do not (`wolfbehavior` 7 KB, `chaurusbehavior` 98 KB).

Each `Equip_<stance>` state fires `combatStanceStart` and `weaponDraw` at its clip's authored `Attach` key, and
`Unequip_<stance>` fires `combatStanceStop` and `weaponSheathe` at `Detach` (`hkx_anim.equip_moments`); both fire
again when the state exits, so a clip cut short still arms the actor. The engine's `weaponDraw` handler moves the
weapon to the hand every time it is raised, not only on the first draw.

The idle tree routes them (`creature_idles._build_weapon_idles`): ActionDraw and ActionSheath pick the stance's equip
event by the right-hand item, and ActionForceEquip, which the engine performs when an actor changes weapons by itself,
picks the draw of the new weapon when one is already out. Before that route existed a weapon swapped in mid-fight stayed
on its sheath node: 5 of 7 armed creatures fought with an empty hand, and 6 of 6 hold the weapon now.

### <a id="equip-node-synthesis"></a>The sheath nodes are synthesised, at the anchor's origin

**Code:** `add_creature_equip_nodes` / `strip_creature_bone_controllers` in
`asset_convert/character/equipment_rig.py`, both run by `prepare_creature_rig`.

Skyrim looks these nodes up by hard-coded name. A vanilla weapon-using rig
places them as the Draugr skeleton does: `WeaponAxe`/`Sword`/`Mace` by the
pelvis, `WeaponBack`/`Bow`/`QUIVER` after the left pauldron on the upper spine,
`WEAPON` under the right hand, `SHIELD` under the left.

Oblivion rigs have only three attachment points — Weapon, Torch, Quiver — which
the `BONE_RENAMES` pass turns into WEAPON/SHIELD/QUIVER (`hkx_skeleton.ATTACH_RENAMES`).
They already sit where Skyrim wants them (Weapon under the right hand, Torch under
the left, Quiver on the spine), so renaming in place keeps parenting and bind
transforms. The torch goes on SHIELD because Skyrim carries a torch on the
off-hand node, the same remap the weapon and torch meshes' `Prn` gets. The per-type SHEATH
nodes have no Oblivion counterpart, so the converted rig simply lacked them: a
converted weapon carries `Prn=WeaponMace`, the engine found no node by that
name, and the mesh fell back to the actor root — the weapon visibly slid around
at the creature's feet and no draw animation could reparent it.

Each entry names the anchor to hang under (first that exists on this rig wins)
and the node whose LOCAL transform is copied, so the new node lands somewhere
sensible for a rig of any size rather than at a hardcoded human offset. A rig with none of the anchors (Morroblivion's
riekling names its bones `B_Bip01 Pelvis`) takes them on its root bone: without them a second blade lay at its feet.

**A synthesized sheath node is shrunk to nothing.** Oblivion creatures
do not sheathe: all 41 armed creature folders ship equip/unequip clips whose
text keys are `attach`/`detach` (the AnimObject mechanism). The weapon is
created in the hand and destroyed, never parked on the body, and 38 of those 41
rigs carry no Quiver/Shield/BackWeapon node at all. Morrowind creatures never
sheathe either. An earlier version left the node visible at the anchor's
origin, assuming nothing renders there, but Skyrim draws a sheathed weapon on
its sheath node, and the user reported creatures showing a sheath in the wrong
place. `add_creature_equip_nodes` scales every sheath node the rig has no authored
counterpart for to `_UNSEEN_SCALE` (0.001): the sheathed weapon is not seen, as in the
source game, and drawing still moves it to `WEAPON`. The NIF hidden flag does not work
here: the engine clears it on the sheath node when it equips the weapon, and the weapon
then showed sideways through the body. Confirmed in game on both sides of the change.

An even earlier pass synthesised "proportionate" offsets from vanilla Skyrim
ratios. That was wrong twice over: the placements disagreed with vanilla anyway
(axe and mace hang on the RIGHT hip in Skyrim, the guessed offset put them on the
left), and no Oblivion creature has anything to place there.

**A rig that authors its own sheaths keeps them, visible.** Nehrim's Ivellon
skeleton paladin and standard skeleton (17 creatures) carry `SideWeapon` and
`BackWeapon`. `hkx_skeleton.SHEATH_RENAMES` renames them to `WeaponSword` /
`WeaponBack`. It is the same table the weapon meshes' `Prn` remap uses
(`equipment_rig._PRN_REMAP`), which was a separate copy before. The per-type
nodes (`WeaponDagger`/`Axe`/`Mace` beside `WeaponSword`, `WeaponBow`/`Staff`
beside `WeaponBack`) copy that authored placement.

### <a id="dead-bone-controllers"></a>Oblivion's runtime bone controllers are stripped

Oblivion creature skeletons carry an active (flags=12) but DATALESS
`NiTransformController` on every bone, a `bhkBlendController` on every ragdoll
bone, and a `NiBSBoneLODController` on Bip01 — all driven by Oblivion's engine
at runtime. Vanilla Skyrim creature skeletons ship none of these
(`bhkBlendController`: 0 across all vanilla actor meshes; their only
`NiTransformController`s carry a real interpolator and data, such as the dog's
jaw and tongue idle). Skyrim drives bones from the behaviour graph, so these
leftovers are at best dead weight and at worst engine hazards — an active
controller with a null interpolator on every bone.

A `NiTransformController` that HAS an interpolator is real embedded animation
and is kept.

### <a id="combat-idle-clips"></a>The combat-ready idle

`COMBAT_IDLE_CANDIDATES` is in weapon-class priority order. Oblivion stores the
`Idle` AnimGroup once per weapon state and the engine picks by what the actor
has drawn (CS wiki, Animation tab: the `handtohand*`/`onehand*`/`twohand*`/
`staff*`/`bow*` filename prefixes select the same group by equipment). ck-cmd
builds exactly this as a per-weapon movement set with its own idle slot
(`ConvertNif.cpp:5772` `h2h_move[idle]`, `:5875` `twoh_move[idle]`).

Decoding the minotaur's own KFs proves the point: `idle.kf`, `handtohandidle.kf`
and `twohandidle.kf` ALL declare sequence name `idle`; they differ only in pose
(relaxed vs guard-up). We build ONE combat idle, so the most-armed stance
available wins; plain `idle.kf` is the fallback for creatures that ship no
stance variant, which is what the graph used unconditionally before.

### <a id="cast-clip-preference"></a>Which cast clip the chain plays

TES4 authored one clip per delivery, but the engine's entry event carries no
delivery information, so the chain plays the most cast-like gesture available —
the aimed throw first. Hence `CAST_CLIP_PREFERENCE = ('Target', 'Touch',
'Self')`.

The `_a`/`_b`/`_c` element variants in `CAST_MODES` are alternates of the same
delivery, claimed in order.

For the engine-side handshake these clips participate in, see
[§7 Spellcasting](#7-spellcasting-the-magic-handshake-implemented-2026-08-21).

### Attack clips carry a weapon stance

Oblivion stores ONE AnimGroup per weapon class and the engine picks by what is
equipped: minotaur `handtohandattackleft` and `twohandattackleft` BOTH declare
AnimGroup `AttackLeft`.

Ungated, the graph fires whichever attack state the engine's event happens to
name, so an armed creature plays bare-handed swings — and those clips park the
animated `Weapon` node ~70 units off the hand, dragging the held weapon with it.
`ATTACK_STANCE_PREFIXES` recovers the stance from the filename prefix.

### <a id="animgroup-fallback-excludes-swim"></a>What the AnimGroup fallback excludes

Two selection rules keep the fallback from filling a land slot wrongly.

**Swim clips are excluded.** A swim clip declares the SAME AnimGroup as its land
twin — `swimhandtohandfastforward.kf` is literally named `FastForward`. The
murkdweller ships a full land gait set AND a full swim set, and without the
exclusion its land run gait was filled with `swimhandtohandfastforward.kf`.
Swim clips are claimed by `SWIM_CLIPS` on their stems, and
`_promote_water_native` moves them into the land slots for a true water native
— both of which run before this fallback.

**The base gait outranks a weapon-stance variant.** Oblivion stores one
AnimGroup per weapon state and the engine picks by what is drawn, so nixhound
`walkforward.kf` and `handtohandforward.kf` BOTH declare `Forward`. The graph
builds one MoveForward and the relaxed gait is the right base for it — the stem
tables make the same choice, since plain `forward` outranks every prefixed
spelling. Without this, alphabetical order handed the slot to
`handtohandforward.kf`.

Walk gaits are claimed before run gaits, so a `fastforward` cannot take the walk
slot while a plain `forward` is still available for it; and a run gait is only
claimed once its walk slot is filled.

### The header-only AnimGroup read

`read_animgroup` decodes only the NIF header: the NiControllerSequence name is
the first field of block 0, so nothing past the header is parsed — 0.06 ms/file
versus a full pyffi parse. The walk follows nif.xml's `Header` compound
verbatim: Export Info and User Version 2 share the `User Version >= 10` gate,
Block Size starts at 20.2.0.7, and the string table at 20.1.0.3.

Verified against pyffi's own header read on all **3,211 creature KFs** in the
three test plugins: **zero mismatches**.

### <a id="water-native-promotion"></a>Water natives: swim IS the locomotion

A creature whose ONLY gait is swimming gets its swim set AS the base
locomotion, with no bolted-on SwimState.

This is vanilla's own structure: `slaughterfishbehavior.hkx` has no land/swim
split at all — its DefaultBehavior IS the swim gait (Swim_Forward/
Swim_FastForward blend, canned Swim_Left90/Right90 turns, SwimIdleBehavior),
with AttackState/StaggerState/RecoilState as ROOT siblings driven by the
ordinary moveStart/turnStart/attackStart_* events, and a single movement type
(SlaughterfishSwim_MT).

Without this, a converted water native parked in the SwimState sibling forever
(the engine sends `swimStart` the moment it spawns in water) and its attack
transitions — LOCAL to DefaultState — were unreachable: the slaughterfish
chased the player and never attacked, reported in game.

Promoting the swim clips into the land slots routes everything (attacks, equip,
stagger, recoil) through the ordinary proven paths, exactly as vanilla
structures the same animal.

Promotion CLEARS the swim dict, and that is the point: no swim dict means no
SwimState, no Swim MOVT and no `iState` switch — the Default movement type
carries the swim speeds directly, exactly as vanilla slaughterfish does.

Amphibians (baliwog, horker, grummite: land + swim sets) keep the land graph +
SwimState split. Telling the two apart needs a stem test that ignores spelling
— grummite spells its land gait `forwardwalk`, horker `walkforward` — so
`_LAND_GAIT_MARKERS` matches ANY spelling containing the marker.

### <a id="ascii-project-names"></a>Project folders and files are named in ASCII

Nehrim's `CreatureGoblinwueste01` has its model in `Wüstengoblin`. Its project shipped under that name, spelled
alike (cp1252) in the archive and the RACE, and the archive's name hash agrees with the six umlaut names in Nehrim's own
archives, yet the actor got no animation graph in game. An hkx and the animation cache are text the engine compares
byte for byte, and hkxcmd and the JSON sidecar write UTF-8. `project_layout` therefore writes each non-ASCII letter as its
hex code (`wfcstengoblin`), which cannot meet the sibling folder `wuestegoblin`. Only that one folder of the official
games is affected.

### <a id="cast-origin"></a>A rig without hands still needs its cast nodes

**Code:** `equipment_rig._CREATURE_MAGIC_NODES`, `_add_launch_nodes`,
`nif_converter._carry_bsbound`

Skyrim casts from `NPC L/R MagicNode`. A rig with no `Bip01 L/R Hand` got neither, and
the engine then aimed from the actor's feet. The combat cast node releases a charged
spell only within 30 degrees of the target
([the same check](#caster-strafe-speeds)); from the floor to a player's chest that fails
inside about 170 units. Nehrim's spider Amanta held her charged paralyze spell for 33 s
beside the player, never casting and never biting, and let go the moment the player was
moved away.

- A rig with an authored `magicNode` (Oblivion's cast node: spider, land dreugh,
  will-o-the-wisp, scrib) gets both nodes on it.
- Otherwise they go 0.75 of the bound's height up, on the `NonAccum` node. That is the
  height Morrowind launches a creature's spell from (OpenMW
  `projectilemanager.cpp`, `TorsoHeight`) and the height Skyrim itself aims from
  ([embedded guns](asset_convert_falloutnv.md#embedded-gun-origin)).

Morrowind-format rigs had no bound to measure: Morrowind writes the box on a
`Bounding Box` node (center and half size, exactly BSBound's fields), which is now
carried across as the rig's BSBound.

### <a id="baked-normals"></a>A scaled part's normals stay unit length

**Code:** `prn_skin.bake_into_verts`

A head, helmet or pauldron hung on a bone is baked into the bone's space before it is
skinned, and its normals used to be multiplied by the same scaled matrix as its
vertices. 71 shapes of Oblivion's creatures shipped with normals off unit length: the
bear's head at 71.12, the goblins' pauldrons, horns and helmets at 0.85 to 1.39. In game
the bear's face was dark green with a hard seam at the neck. Normals now take the
transform's rotation only. The three copies of the bake (creature part, root-only and
per-shape for armor) share this function.

### <a id="rider-bodies"></a>A dependent's own parts on a master's rig get their own body

**Code:** `asset_convert/havok/creature_bodies.py` `convert_rider_bodies`,
`tes5_import/actors/creature_projects.py` `_add_rider_bodies`

Skyrim renders a creature's single BODY ARMA, so every NIFZ part set is merged into one NIF. Only the plugin
that owns the rig's folder did that, for the sets its OWN creatures wear. A dependent that hangs new meshes on
a master's rig ships no skeleton and no `.kf`, so it has no project, and `bodies_of` fell back to the master's
first body. Counted 2026-12-21, creatures wearing the wrong animal: ElsweyrAnequina 164 of 255 (leopards,
zebras, red wolves, cod), Knights 32 of 51 (every Auroran was a Xivilai), TWMP Valenwood 7 of 7,
Morrowind_ob 8 of 307 (goblin officers, the pack rat).

The creature stage now merges each part set no master has built. A part comes from the plugin's own model
folder first, then its masters', the last first; the rig is the owner's source skeleton, converted into
staging. The bodies land in the plugin's own `actors/<game>/<namespace>/<folder>`, and
`creature_bodies.json` maps set to path. The importer overlays that map on the master's project, a master's
file before the plugin's own, so a third plugin sees them too. A set none of whose parts exist anywhere
keeps the fallback.

### <a id="skeleton-part"></a>`skeleton.nif` is the rig even when a CREA wears it

**Code:** `creature_pipeline._convert_parts`

A `skeleton*` NIF that a CREA lists in NIFZ is a body part (Morrowind's
`skeleton_body.nif`). Nehrim's 33UNILarius and NQGerInius list `skeleton.nif` itself, as
does Oblivion's SQ07CreatureStormAtronach02, and treating it as a part only left the
whole project with no rig: every creature of Nehrim's `skeleton variants` stood
invisible. `skeleton.nif` is always converted as the rig, and also as a part when named.

### <a id="named-rigs"></a>A folder without `skeleton.nif` uses the rig its creatures name

**Code:** `rig_file` and `rig_names_by_folder` in `asset_convert/havok/creature_bodies.py`

A CREA's MODL names its skeleton file. Nehrim's `Imp Variants`, `Atronach Frost`, `Skeleton Standard` and `Skeleton Paladin`
ship `Skeleton Imp.nif`, `Skeleton Frost.nif` or `Skeleton Human.nif` and no `skeleton.nif`. The folder scan asked for
that one name, so they had no project and 32 creatures fell back to Skyrim's skeleton race. Such a folder now takes the
file its CREA records name most (the two frost skeletons have the same 58 bones in the same pose), and it ships as
`character assets/skeleton.nif` like every other rig. Where a folder has a `skeleton.nif`, it still serves the whole folder.

### <a id="rig-bodies"></a>A rig that carries the body itself

**Code:** `split_rig_body` in `asset_convert/havok/creature_mesh.py`; `stand_in_race` in `tes5_import/actors/vanilla_creature_swap.py`

A few creatures list no NIFZ part: their meshes hang on the bones of `skeleton.nif`. With no body there was no race, and
the import picked a Skyrim race from words in the creature's name, SkeletonRace when none matched.

- Morroblivion's scribs (43 rigid shapes) showed as skeletons. The shapes are now split into one part per bone, attached
  by `Prn` like any authored rigid part, and merged into the usual body.
- The will-o-the-wisp is particle clouds, which a merged body cannot carry. `BY_FOLDER` already named WispRace as its
  exact match, but only the creature's name was asked: Nehrim's Ahnenlicht and Lichtfunke and Elsweyr's four winds became
  draugr, Eliath and Summon7Sonne skeletons. The folder's exact match is now asked first.

### <a id="close-lunges"></a>A creature whose every attack lunges is planted

The combat AI predicts where an attack leaves the attacker, from the clip's root motion in animationdata at its
hit frame, and refuses one that would carry it into (or past) its target. Oblivion's AI does not predict: the
creature lunges and is stopped by the target. So a rig with only lunges hardly attacked at arm's length. Measured on
1.6.1170, player beside the creature for 12 s: the rat (332 units at the hit on land, 140 in water) started 13 attacks
on land, all from range, and none in water; the slaughterfish (60, 60, 65) none. With the travel taken out of the
cached motion: 86, and both swimmers bite. Travel up to 30 was accepted, 60 refused.

`close_lunges` therefore drops the travel of an attack group (land or swim, by weapon stance) in which **every**
ordinary attack covers 40 units or more by its hit. A group with one shorter attack keeps all its lunges, since the AI
picks the short one up close. A forward power attack is authored to be made from a run, so it does not decide, but in
a planted group it is planted too: with its lunge kept, the AI settled on it and waited, and the swimming rat attacked
in only 1 run of 3 (2 of 2 with it planted). The horse and donkey ship nothing else, keep it, and use it (49 starts in
12 s).

### <a id="swim-attacks"></a>Swim attacks live in the swim state

**Code:** `behavior_clips.swim_attacks`, `behavior_attacks.swim_attack_states`,
`behavior_actions.build_swim`

Oblivion ships a second attack set for a creature that fights in water:
`swimhandtohandattackleft.kf` beside `handtohandattackleft.kf`. The attack
sweep takes both sets as attacks, RACE lists one event per clip, and the combat
AI picks among all of them wherever the actor stands. With every attack a root
state reached from `DefaultState`, such a creature played a swim attack on dry
land about every second time (the murkdweller: 6 of its 13 attacks) and had no
attack at all in water — `SwimState` is a root sibling that no attack
transition leaves.

Vanilla's horker is the same animal and the model. Its RACE lists
`attackStart_HorkerSwim` beside five land events, and its graph
(`quadrupedbehavior.hkx`) splits them by state:

- the land events are local transitions out of `DefaultState`, as here;
- `HorkerSwimBehavior`, the machine inside `HorkerSwimState`, holds a
  `SwimAttack` state. The swim idle and the swim locomotion states each carry
  `attackStart_HorkerSwim -> SwimAttack`, with the same to-animation-driven
  effect the land attacks use;
- the swim attack clip's END trigger is `attackStop`, and `SwimAttack` carries
  `attackStop -> swim idle` with the from-animation-driven effect. It has no
  exit notify, where the land attack states send `attackStop` on exit and end
  their clips on `returnToDefault`.

An event the active state has no transition for is not taken, so the land
events do nothing in water and the swim event nothing on land. RACE still
lists all of them: the horker's race gives its swim event chance 1.00 beside
land events at 0.40, 0.40 and 0.20. What a refused pick costs in attack rate
was not measured. Neither the horker's race nor a converted
swimmer's carries the `No Combat In Water` flag (0x800) that 95 of
Skyrim.esm's 99 races do.

Two things differ from the horker on purpose:

- **The state sends `attackStop` on exit as well.** The horker's does not.
  Here the swim attack clips carry the hit triggers, and only `attackStop`
  clears an attack the engine has seen swing
  ([Only an attack clip carries a hit window](#hit-window-attacks-only)): a
  swim attack cut short by a stagger, or by leaving the water, could
  otherwise leave the actor mid-attack. On a normal end the event is
  sent twice, the second time into the swim idle, which has no transition
  for it. Vanilla's giant builds its nested attack state the same way: the
  clip's end trigger, the local transition and the exit notify are all
  `attackStop` (so do the atronachs and six more graphs). A cut-short leaves
  through the ROOT, so the notify is heard only if Havok sends a nested
  state's exit notify when its parent state is left; the giant's graph
  relies on the same thing.
- **The clip keeps the attack wrapper** (`AttackModifierList`: `IsAttacking`,
  rotation, head tracking, `bAnimationDriven`). The horker's swim attack
  plays its clip bare. Whether animation-driven motion suits an attack in
  water was not measured.

`swim_attacks` picks the clips: the `swim*` attacks of a creature that keeps a
SwimState and ships a land attack too. Each
becomes a state of `SwimBehavior` (ids from `SWIM_ATTACK_FIRST_ID`, after the
five gait ids), every swim gait state carries the transitions into them, and
`_attack_specs` leaves them out of the root. `state_defs` gives those clips the
`attackStop` end event, so the animation cache names the trigger the graph
fires. The events, the RACE list and the clip files are unchanged.

Oblivion.esm, by this rule: baliwog (5 land + 5 swim), dog (5 + 3),
murkdweller (7 + 6), rat (2 + 2), and since the attack sets the grummite (9 + 4). Built for the 45 animated folders of its
export, the graph XML of the other 41 is identical with and without it.

**Left as they were:**

- **A creature with swim attacks and no land attack** keeps them at the root:
  with nothing else to play on land, the old wiring is the safer guess. No
  folder of the official files is like that.
- **A swimmer with no swim attack clips** (bear, deer, horse, mudcrab) still
  cannot attack while swimming.

**Open:**

- **Root wildcards leave `SwimState` and none leads back.** For these four
  creatures there are seven: `recoilStart`, `recoilLargeStart`,
  `staggerStart`, the equip and unequip events, the aware vocal and
  `returnToDefault`. All end in `DefaultState`; only `swimStart` enters
  `SwimState`. The idle tree does not send the equip pair to a
  swimmer, which leaves five. If the engine sends `swimStart` on the change only (not
  measured), a creature that is hit or calls out while swimming stays on its
  land states in the water, and there it answers its land attack events.
  That was so before this rule. A look at a creature fighting in water
  therefore has to note WHICH clip it attacks with.
- The graphs were checked as the builder's XML; a packed `.hkx` of this
  wiring was not read back here.

*In game, on a build of our fork: a converted scalon (`murkdweller`) attacks
on land without the swimming pose it showed before, and one was seen to
attack a player in the water; which clip it played there was not seen.*

## FO3/FNV creature clip naming

**Code:** `asset_convert/havok/hkx_behavior_falloutnv.py`

`classify_clips` flat-scans a creature folder for `.kf` files and matches
bare TES4 basenames (`idle`, `forward`, `turnleft`). FO3/FNV name and nest
them differently, so every FNV creature failed with
`ValueError: creature has no idle clip`.

Census over `export/FalloutNV.esm/meshes/creatures` (42 folders) against
Oblivion's 44:

| | FalloutNV | Oblivion |
|---|---|---|
| idle clip named `idle` | **1** | 43 |
| idle clip named `mtidle` | **39** | 0 |
| folders with a `locomotion/` subfolder | **24** | 0 |
| folders with an `idleanims/` subfolder | 35 | 42 |
| folders shipping no `.kf` at all | 2 | 0 |

Two conventions differ:

- **The `mt` prefix.** FO3/FNV write `mtidle`, `mtforward`, `mtturnleft`
  where Oblivion writes `idle`, `forward`, `turnleft`. Stripping `mt`
  recovers the TES4 name for every gait.
- **The `locomotion/` subfolder.** Gaits live there rather than flat; the flat
  scan never saw them. `idleanims/` is common to both and is read elsewhere.

Vanilla ships its own misspellings — `mtfoward.kf` (2 folders) and
`mtfastfoward.kf` (1) — which are aliased explicitly rather than pattern-matched.

The two clipless folders (`failedfevsubject`, `securitron`) have no animation
to convert and are a separate concern from naming.

**Aliases never overwrite.** `setdefault` means a folder already shipping the
bare TES4 name keeps it, so Oblivion's 44 folders are untouched.

---

## 10. The generated graph, split by responsibility (2026-09-01)

**Code:** `asset_convert/havok/behavior_nodes.py`,
`asset_convert/havok/behavior_vocabulary.py`,
`asset_convert/havok/behavior_locomotion.py`,
`asset_convert/havok/behavior_attacks.py`,
`asset_convert/havok/behavior_actions.py`,
`asset_convert/havok/behavior_ragdoll.py`,
`asset_convert/havok/behavior_root.py`

`build_behavior_xml` was one 770-statement function at complexity 126 holding
both the graph TOPOLOGY and the packfile XML boilerplate for every node type,
in a 1727-line file. It is now **40 statements** over seven modules, and
`hkx_behavior.py` is under the size limit:

| Module | Holds |
|---|---|
| `behavior_nodes` | `GraphBuilder` — one method per packfile object type, owning the packfile plus the event (`eid`) and variable (`vidx`) index tables |
| `behavior_vocabulary` | The ordered event and variable tables, `graph_events`, `graph_variables`, `movement_type_names` |
| `behavior_locomotion` | `build_default` — the nested Standing/Locomotion machines and the gait blends |
| `behavior_attacks` | `RootStates` plus the single-play root states: interrupts, attacks, equips, vocal idles |
| `behavior_actions` | The optional branches: `build_swim`, `build_cast`, `build_block`, each returning `(states, wildcards)`, and the root expression modifiers |
| `behavior_ragdoll` | `live_tracking` (alive) and `death_states` (dead) |
| `behavior_root` | The root modifier list, the speed sampler, the combat handshake and the graph wrapper |

**Object ORDER in the packfile is part of the contract.** Nodes are numbered
in creation order, so a refactor that builds the same objects in a different
sequence renumbers every reference downstream. `GraphBuilder._blender` takes a
CALLABLE per child for exactly this reason: the original code built each
child's clip immediately before its `hkbBlenderGeneratorChild`, and hoisting
the clips into a list comprehension shifted every id from `#0082` on. Verified
with a 129-graph snapshot over 43 creatures (3 argument variants each):
byte-identical output, sha256 `2c09743c…`.

Ordering broke the output three times during this split and the snapshot
caught all three: the blender children above, an EEM built before its
expression array in the gait hysteresis, and the attack modifier list built
after the interrupt states instead of before them. **A split of packfile-
emitting code is not verifiable by tests alone** — assert on the bytes.

### <a id="ragdoll-bone-subsets"></a>The three ragdoll bone subsets

Each names a DIFFERENT subset and none may be widened to "all bones":

| Field | Used by | Why not all bones |
|---|---|---|
| `keyframe_lower` | `live_tracking`, while the actor is ALIVE | Vanilla's modifier is named `KeyframeLowerBody` and omits tail, neck and head so those chains hang free under physics |
| `keyframe_full` | `AnimateToRagdoll`, state 1 | Vanilla leaves the deepest limb leaves (toe/palm tips) UNPINNED so gravity has purchase the frame the ragdoll enters the world. Keyframe everything and the corpse is welded to its pose, generates no contacts, and the contact listener never fires |
| `contact_bones` | The `Ragdoll` release listener | Limb ROOTS plus spine/neck/head only (vanilla dog: 8 of 22). A scuffing toe or dragging tail must not fire the release before the body has landed |

### <a id="the-speed-sampler-hookup"></a>The engine movement hookup

The engine samples the graph's animation-driven movement speed through a
`BSSpeedSamplerModifier` bound to iState / Direction / Speed / SpeedSampled.
Without it AI pathing has no speed to drive, the actor never receives
movement, and it stands in its idle forever — combat cannot approach either.
Vanilla wraps the whole locomotion state machine in a `hkbModifierGenerator`
under a single-state root state machine; we copy that layout verbatim, userData
values included.

### <a id="the-combat-stance-handshake"></a>The combat stance handshake

The engine's ActionDraw routes `combatStanceStart` (an IDLE record); combat
then WAITS for the graph to reply with a `weaponDraw` event before it will ever
send an `attackStart_*`. Vanilla sends that reply from a root-level
`hkbEventDrivenModifier` / `hkbEvaluateExpressionModifier` pair (StartCombat /
StopCombat), NOT from state notify events — an actor without this pair chases
its target forever and never attacks.

### <a id="begincast-is-level-triggered"></a>BeginCast is SEND_ON_TRUE, not SEND_ON_FALSE_TO_TRUE

The engine binds `BeginCastLeft` → `LeftHandSpellCastHandler` (read out of
the live per-actor dispatcher map, 2026-08-26), whose whole job is: if this
hand's ActorMagicCaster is in state 1 ("want-cast issued, waiting for the
animation"), advance it to state 2 and `PerformAction(ActionLeftAttack)` →
the IDLE tree → the `Spell_FireForget_LH` that enters our cast chain. It is a
no-op in every other state.

A live scamp sat for minutes with `bWantCastLeft=1`, `bMLh_Ready=1`,
`IsCasting=0` and the caster parked in state 1: the one false→true edge had
come and gone with nothing to show for it, and the engine never rewrites the
flag while it waits, so an edge-triggered expression can never fire again
("the scamp only casts when the graph is hit just right"). Raising the event
every frame the condition holds makes the handshake un-missable; the moment
the cast starts `IsCasting=1` turns it off, and the handler ignores it in any
other state.

### <a id="istate-is-for-swim-only"></a>iState is for SWIM ONLY

While the engine-written `isSwimming` is set, `iState` points at the swim MOVT
giving the actor its water speeds; on land it points back at Default. Without
this the engine keeps the land movement type in water. Vanilla's original is
`iState = cond((isSwimming ==1), iState_BearSwimDefault, iState_BearDefault)`.

Wrapping this expression in `cond((IsCasting == 1), iState_<base>Rooted, ...)`
onto an all-zero MOVT — to pin a caster — was tried 2026-08-26 and BROKE
casting entirely in game. The working pin is `bAnimationDriven` in the cast
chain's own modifier list, which is chaurusbehavior verbatim. Why the Rooted
MOVT broke it is now measured: its strafe columns were zero
([caster strafe speeds](#caster-strafe-speeds)). The one cast switch kept is
onto a `Magic` MOVT that strafes, written as a second expression after the
swim one (vanilla graphs never nest `cond`).

### <a id="caster-strafe-speeds"></a>A pinned caster needs strafe speeds (2026-12-18)

**Code:** `behavior_vocabulary.movement_type_names` (`unstrafed_caster`),
`behavior_actions.istate_modifier`, `creature_races.movt_sped_magic`.

**Symptom:** Morrowind's Dagoth Ur (`dagothr`, no strafe clips) sometimes
held a charged spell forever after `startcombat`: left caster in state 3,
`IsCasting` and `bAnimationDriven` set, no cast and no melee. `sae
InterruptCast` freed him.

**Mechanism (SkyrimSE 1.6.1170, measured on a test instance):**
- The combat cast node (0x89fd90) calls MagicCaster::StartCast only when the
  aim check passes: 0x89f660, which calls vfunc 7 of
  CombatProjectileAimController (0x7f6da0).
  - Forcing 0x89f660 true released the spell at once.
  - Forcing the path check 0x7f7300 true did not.
  - So the gate is the angle test 0x856780 (tolerance 30 degrees).
- The angle test compares the heading from the controller's origin (+0x5c) to
  the target (+0x18) with the predicted actor heading at +0x58.
  - During a park: target = the player's chest, heading to target 77 degrees,
    +0x58 = 256.8 degrees.
  - Meanwhile GetHeading and `getangle z` read 76.2 degrees: the actor faced
    the player and the prediction pointed directly behind him.
- The prediction comes from 0x854110 (lookahead +0x98 = 0.25 s), which
  chooses between two ways to predict:
  - It clamps the turn toward the movement's facing point only when 0x694060
    passes.
  - 0x694060 fails when the actor is on a path (0x77edb0) and its cached
    movement speeds have a zero among the four strafe columns (0x11b9fd0 →
    0x11f21f0; cache at `[[actor+0xf8]+0x10]+0xf8`).
  - The facing point was set (0x6940a0 returned the player's chest).
- When 0x694060 fails, the predicted heading is the path's own direction.
  - The `bAnimationDriven` pin keeps the actor from following the path, so
    that direction never changes and the release never comes.
  - It only happens when the combat AI picks a move during a cast, which is
    why the bug is intermittent.
- **Proof:** writing forward walk/run into the four strafe floats of that
  cache during a park flipped 0x694060 to 1. He released at once and then
  cast in a 3→4→0 cycle. Patching only the MOVT form changed nothing, because
  the actor reads its cache.

**Vanilla:** every vanilla hand-caster strafes. All 36 zero-strafe MOVTs
in Skyrim.esm are animals, melee creatures, dragons or special states
(sprint, swim, block, drunk). Hagraven_Magic_MT strafes at its forward
speeds (73.79 / 116.24).

**Fix:** a caster graph with no StrafeLeft/StrafeRight speeds gets
`<base>Magic` (SPED = Default with the strafe columns set to the forward
walk/run, Hagraven_Magic_MT's pattern). `iState` points at it while
`IsCasting` is set. The pin still stops any motion, so nothing glides.
Casters with strafe clips (scamp) already strafe and get no Magic type.
The all-zero Rooted MOVT of 2026-08-26 failed for this exact reason.

### <a id="cast-readiness-is-the-graphs"></a>Cast readiness is the GRAPH's to grant

Vanilla's `BSIsActiveModifier_CombatIdle` holds `bMLh_Ready` / `bMRh_Ready`
true while the combat-idle subtree (idle + combat locomotion) is active, and
the Stagger modifier clears them. The BeginCast_EEM condition
`bWantCastLeft && bMLh_Ready && !IsCasting` can never fire without this — the
AI wants to cast and the actor just stands there (the 2026-08-23 "scamps get
stuck" report).

It is held over the whole DefaultState, so the creature is ready whenever it
is not attacking, casting, staggering, blocking or swimming — each of those is
a sibling state.

### <a id="attack-sets-gate-the-stance"></a>Attack sets gate the stance; the graph's attack states are flat

**Code:** `behavior_clips.attack_sets`, `animation_data.setdata_block_lines`,
`behavior_attacks.add_attacks`

Oblivion ships one clip per weapon class under the SAME AnimGroup and the engine picks by what is
equipped: minotaur `handtohandattackleft` and `twohandattackleft` BOTH declare AnimGroup
`AttackLeft`. An armed minotaur that plays a bare-handed swing drags the held warhammer out of its
grip, because the H2H clips park the animated `Weapon` node ~70 units off the hand.

**How the engine chooses (SkyrimSE 1.6.1170).** When a race loads, 0x3e1b20 walks every pair of
right and left hand type (0-12), skips the types whose RACE VNAM bit (race+0x428) is clear, sets
`iRightHandType` / `iLeftHandType` to the pair and asks the animation set manager (0x53c0e0) for the
FIRST animationsetdata set whose conditions hold. That set's attacks become the pair's list in the
race's table (race+0x2D0). The combat AI picks from the list for what the actor holds. A pair with no
list has no attack at all. No swap event is involved. Vanilla ships one set per weapon class
(`Draugr_1HMSword.txt`, `Draugr_2HM.txt`, ...).

`attack_sets` writes the same: one set per run of right-hand types that play the same stance,
conditioned on `iRightHandType`, with unprefixed attacks in every set. A type the creature has no clips
for gets the nearest armed stance's (a minotaur with a mace swings two-handed), and a spell in the
right hand counts as bare-handed. A creature with one stance keeps the single unconditional
`FullCharacter.txt`. An unconditional set works only when it is the project's ONLY set: as the last of
several it was never matched (minotaur, 2026-12-21: no row for a mace), so every type 0-12 is covered
by a range.

**The table is shared by every race on one behavior project.** 0x3e1b20 caches it by project path, so
the FIRST race loaded decides which pairs exist
([race flags](tes5_import_actors.md#one-attack-table-per-project)).

**What it replaced (wrong until 2026-12-21).** One unconditional set offered every stance's attacks,
and the graph gated them by nesting: one sub-machine per stance inside a selector bound to
`iRightHandType`. The attack event reached the ROOT transition into the selector and was not
delivered to the nested machine it entered, so the machine stayed in its start state and **every
attack played the stance's alphabetically first clip**. Measured on the minotaur: clips of 1.0, 1.27
and 1.63 s, every recorded swing 1.0-1.2 s, the `backpower` clip. A skeleton or minotaur holding a
weapon only ever stepped backward out of its swing, from 200-350 units, and never landed a hit.
Creatures whose first clip was an ordinary swing looked healthy.

### <a id="morrowind-synthetic-ragdolls"></a>Morrowind rigs get SYNTHESIZED ragdoll bodies

**Code:** `asset_convert/havok/hkx_ragdoll_morrowind.py`

Morrowind predates Havok. Its creature skeletons are NIF `0x4000002` (4.0.0.2)
and carry **zero** collision objects, bodies and constraints — measured across
all 51 rigs under `export/Morrowind.esm/meshes/r/*/skeleton.nif`. So
`plan_ragdoll_tree` sees fewer than two bodies, `extract_ragdoll` returns
`None`, and the creature never reaches the AnimateToRagdoll / Fully Ragdoll
wrapper. Measured with `tools/creature/ragdoll_mass_census.py`: all 50 built
Morrowind `skeleton.hkx` report `ragdoll bones: 0  bodies found: 0`, against
the Oblivion bear's 107/18 and clannfear's 143/22.

The symptom is the corpse holding its death clip's last frame with the
character controller still under it, so it is never activatable — the
"Morrowind creatures aren't lootable on death" report.

The fix synthesizes the bodies rather than special-casing the death state,
because everything downstream of "a body with a capsule and a mass" already
works: joint templates, `capsule_inertia`, the DFS ordering, and the engine
attach contract. The synthesizer also writes each body's constraint itself
(ragdoll or limited hinge, below), so `plan_ragdoll_tree` treats them as
authored joints. The 50° vanilla rock template is not used for them.

**The bodies go into BOTH files.** The engine attaches a ragdoll by pairing
each hkx body with the same-named collision body in the shipped
`skeleton.nif` (see `plan_ragdoll_tree`). `attach_synthetic_bodies` is
therefore called from `hkx_ragdoll._read_rig` AND from
`nif_converter_morrowind.run_morrowind_fixups`. A first version only fed the
hkx: the vermai shipped a 39-part hkx ragdoll over a skeleton.nif with 0
collision blocks (the Oblivion bear ships 18 bodies + 17 joints), and in game
the corpse had no ragdoll, no collision and could not be looted. After the
fix the converted vermai skeleton.nif carries 35 bodies + 34 joints against
35 hkx parts.

**Bodies are written as Oblivion authors them**: Havok units (the readers
multiply by `OB_TO_GAME` = 7) and a body frame equal to the bone's bind WORLD
transform, rotation included. The first version wrote game units and summed
translations without rotations, so every capsule came out 7x oversized and
displaced. Measured after the fix: each capsule starts at its joint and ends
on the child bone to within 3e-5 units.

**Which nodes get a body is AUTHORED: the bones the creature's own body mesh
skins to**, plus their common ancestor as the shared trunk root. Unskinned
nodes are exactly the non-anatomy (vermai: `Bip01`, `Bip01 NonAccum`,
`Bip01 Pelvis`, `Bounding Box`; guar: 15 `Dummy*`; cliffracer: 18 `*Cap`;
storm atronach: `FootHold`/`Gravity01`/`PArray01`). A body on the ground-level
rig root is a tall bar the corpse cannot fall over, the same failure as
[the bone-1 dead end](#ragdoll-root-bone1-dead-end).

**Only pre-Havok NIFs (version <= 4.0.0.2) are touched.** An Oblivion rig with
no collision is a ghost that must keep its dissolve; measured untouched: bear
18 parts, rat 21, ghost none.

Capsule proportions are measured off 176 authored bodies on 7 Morroblivion
rigs of the same creatures (`temp/probe_capsule_ratios.py`), in game units:
radius/length median 0.30, radius/extent p10 0.0084 and p90 0.047, source mass
per cubic unit median 0.0066. The total is clamped into the vanilla band
(wolf 29 .. dragon 4852) because these rigs are authored at scales spanning
400x.

**Death spasm (fixed 2026-12-02, confirmed on the headless instance).** The
first synthesis thrashed on death: the skeleton archer, nix-hound and others
jittered on the floor indefinitely. Four rules learned from Morroblivion's
hand-built ragdolls of the same creatures (alit, cliff racer, dreugh,
nix-hound, plus its ice troll) fixed it. Morroblivion is a reference only: the
converter reads nothing of it, and every rule works from the Morrowind rig and
clips alone. The census and probes are one-offs in `temp/mw_bow_death/`
(`mb_census.json`, `hinge_probe.py`).

- **No resting overlaps.** Bodies the ragdoll lets collide (all but a joint's
  two ends) overlapped at bind: 34 pairs on the skeleton, 14 on the guar,
  against 0 on every authored rig. `_plan_capsules` thins each such pair
  until it clears, and drops a body that would fall under half the rig's
  minimum radius.
- **No digit bodies.** The authored rigs give a hand or foot at most one
  finger or toe; ours gave every skinned finger and toe segment a body
  (nix-hound 46 against 26). `_drop_digits`: where three or more chains of
  at most two bodies fan out of a limb's end, only the first chain's first
  body stays. A limb's end is a body two or more joints from the root. A first
  version without that condition stripped the dwarven centurion spider's
  legs (they fan out of its trunk), leaving it 4 bodies instead of 15. A
  second version required the hand to be its forearm's only body child, but
  the Morrowind skeleton's forearm also carries decorative bones, so its
  fingers came back. Across the 51 rigs the rule drops 0 to 26 bodies a rig.
- **Mass falls off down the joint tree, not by volume.** Authored masses
  shrink per joint from the root (fitted factor per level: 0.70, 0.86, 0.59,
  0.88, 0.76; median 0.76), and the heaviest body is 5 to 40x the lightest
  (median 20). Volume-based masses gave 43 to 111x (cliff racer: a 174 tail
  segment beside 1.5 wing segments). `_normalize_mass` keeps the clamped
  volume total and spreads it as `0.76 ** depth`, floored at 1/20 of the
  heaviest.
- **Elbows and knees are hinges.** In Morrowind's own clips every forearm and
  calf turns about exactly one axis (off-axis spread 0.000), and the
  authors made those joints hinges. `_hinge` makes a joint a
  bhkLimitedHingeConstraint when its clip rotations have spread below 1% and
  bend past the ragdoll cone. The window is symmetric, ± the widest clip
  bend (capped at 150°). The authors' other hinges (nix-hound spine, cliff
  racer wing roots) don't follow from the clips, so they stay ragdoll joints.
  The hinge angle's sign convention could not be checked against the
  authored rigs (their bind frames differ from Morrowind's), which is why the
  window is symmetric.

Every other joint keeps the authored medians (cone 15°, plane ±23°, twist
±1°) around the rest pose. **Failed attempts:** fitting the ragdoll cones to
every pose the clips reach, first symmetric, then centered on the clips'
mean direction. Either way the thrashing only moved between creatures
(skeleton calm and nix-hound thrashing, or the reverse). The authored rigs'
small windows don't contain their clips' poses either, and those creatures
don't thrash.

Measured after the fix (mean frame-to-frame change of the screen around the
corpse, 0-255, seconds 4-9 after the kill): skeleton archer 0.44 on the
first build and 0.28 with clip-fitted cones, now 0.02-0.05. Nix-hound,
guar, cliff racer, kwama worker and alit all lie at 0.01-0.04, the same as an
empty scene.

### <a id="rig-root-by-name"></a>The rig root is found by name

**Code:** `asset_convert/havok/hkx_skeleton.py` `find_skeleton_root`

Four Morroblivion rigs (plague wolf, bone wolf, Hircine's Aspects of Strength and Speed) hang a small
`Foothold` / `Foothold NonAccum` chain beside `Bip01`, before it. The root used to be the first child
with children of its own, so those four shipped a two-bone skeleton: they slid, bit and died in one
frozen standing pose (2026-12-21). The root is now the child `BONE_RENAMES` names as a rig root
(`Bip01`, `Bip02`, `Root Bone`); the first-child rule remains for a rig that names none. Of 284 rigs in
Morrowind_ob, Oblivion, Nehrim, FalloutNV, Morrowind, Tribunal and Bloodmoon, only those four change.
`equipment_rig._add_launch_nodes` looks for the `NonAccum` bone under the same root.

### <a id="mesh-shaped-bodies"></a>A ragdoll body shaped as a triangle mesh gets a capsule

**Code:** `asset_convert/havok/hkx_ragdoll_morrowind.py` `capsule_mesh_bodies`

Morroblivion's spider centurion authors its `Bip01 Pelvis` body as a `bhkNiTriStripsShape`; it is the only
such body on any creature rig of Oblivion, Nehrim, Morroblivion, FalloutNV or Anequina. The nif stage turned
it into static mesh collision (a MOPP, Oblivion mass 40 beside limbs of 2 to 6). Both files now read the body
as the capsule along the mesh's longest side.

The same bone, and the bone lord's `Attachments`, hang on a plain `bhkCollisionObject`; the nif stage shipped
them as world collision, so the skeleton.nif held one blend body fewer than the hkx and the engine never
started the ragdoll: a dead spider stayed standing on its legs (capsule and body frame alone did not
change that). `blend_ragdoll_bodies` makes them blend objects before the conversion.

### <a id="ragdoll-body-frame"></a>Only a bhkRigidBodyT's transform moves its shape

**Code:** `asset_convert/havok/hkx_ragdoll.py` `body_offset`

nif.xml: "The T suffix marks this body as active for translation and rotation." A plain `bhkRigidBody`
sits on its bone whatever its two fields say; a `bhkRigidBodyT`'s are an offset FROM the bone. Until
2026-12-21 the hkx stage read both kinds as the body's bind WORLD transform. That is harmless on most
vanilla rigs, whose plain bodies repeat the bone's world position, and wrong on every other:

- **stale plain bodies** (a rig resized or rebuilt after its Havok export): 26 Morroblivion rigs, both
  land dreughs, Nehrim's `spinne` and Anequina's spider;
- **T bodies**: Morroblivion's spider centurion and 18 FalloutNV rigs (cazador, robobrain, sentry bot,
  securitron, Mister Gutsy, dog, deathclaw's brain, ...).

Mean distance from a capsule's middle to its own bone, old -> new, in game units: cliff racer 179 -> 18,
kagouti 92 -> 7, spinne 75 -> 4 (overlapping pairs 710 -> 0), kwama warrior 66 -> 5, dreugh 51 -> 2
(367 -> 0), robobrain 52 -> 9, cazador 14 -> 5. No rig's mean got worse. In game a cliff racer's corpse
stood crumpled on end and now lies flat. The nif stage already dropped the plain fields (`collision.py`), so the two files disagreed.

### <a id="ragdoll-less-creatures"></a>Ragdoll-less creatures keep their death animation

A ghost, wraith or spectre has no bhk bodies in its source skeleton, so
`hkx_ragdoll` extracts nothing and the creature never reaches the
AnimateToRagdoll / Fully Ragdoll wrapper. Its Death clip has no end trigger,
so the state holds the clip's LAST frame forever — and for those creatures the
last frame is NOT a corpse on the ground: Oblivion's ghost `death.kf` keeps
`Bip01 NonAccum` at standing height (Z 65.0 → 66.0 across the whole 1.17s
clip) because the body is meant to be HIDDEN by the NiVisController / morph /
alpha channels a Havok clip cannot carry. With the body still shown and the
character controller still under it, the corpse hovers upright at head height.

Vanilla's ragdoll-less creature is the **witchlight**: one bhkRigidBody, zero
constraints, the string `ragdoll` appears zero times in its behavior graph, it
has NO Death state at all, and its `WitchlightRagdollInstant` IDLE
deliberately carries NO ENAM (the wisp's carries `RagdollInstant`) — so no
death event ever reaches its graph and the engine disposes of the actor
itself. Note what vanilla does **not** do: it never sends
`RemoveCharacterControllerFromWorld` (the string is absent from
witchlightbehavior.hkx entirely). Dropping the controller with no ragdoll to
take over is the documented cause of corpses falling through the floor, so we
must not add it either.

We keep the death ANIMATION — Oblivion's ghosts have a real authored one the
witchlight simply lacks — and the visibility channels recovered by `kf_decode`
make it end on a hidden body plus a visible ectoplasm puddle rather than an
upright corpse. The state itself stays exactly as vanilla builds a single-play
state: no enter notify, no exit notify, no end trigger.

### <a id="csdt-to-clip"></a>CSDT slots become triggers on clips

**Code:** `asset_convert/havok/creature_sounds.py` `CSDT_TO_CLIP`

Skyrim voices a creature from ANIMATION ANNOTATIONS, not from the actor record: all 5118 vanilla NPC_ records
hold 36 CSDT entries (31 Hit, 4 Attack, 1 Left Foot) and no Idle, Aware or Death, and 23 of the 33 wolf/bear
voice SNDRs are referenced by no record, only by name from `SoundPlay.<SNDR EditorID>` triggers in
animationdata. Oblivion keeps the whole voice on the CREA, and its .kf files carry almost no sound keys (1 of
the goblin's 56). Each slot therefore becomes a trigger on the clip it stands for: 0-3 (feet) on locomotion,
6 (Attack) on attacks, 8 (Death) on the death clip where there is one.

Footfalls do not use SoundPlay: vanilla projects fire the engine's footstep events (wolf 140 of 142
FootFront/FootBack, bear 56 of 59), which go through the race's footstep set. The event must be exactly a tag
`creature_footsteps` wrote in FSTP.ANAM, so both come from `foot_tags`. A clip with authored `Enum:` keys keeps
them; any other gets two contacts per cycle placed from its duration.

Slots 4 (Idle) and 5 (Aware) must NOT go on the Idle/CombatStance clips: those loop, so the sound fires every
cycle, in life and in the ragdoll states after death (the "same squeak over and over" bug). They are
single-play vocal states instead ([below](#idlestop-is-local)). Slot 7 (Hit) is driven by the engine's own hit
event and stays on the record, as vanilla writes it.

### <a id="idlestop-is-local"></a>IdleStop is LOCAL to the vocal idle states

Vocal idles (CSDT Idle/Aware slots) are single-play, and the sound annotation
lives in the state's OWN animation file so it fires once per entry. Entry is
paced by the engine's idle system through the ActionIdle / ActionIdleWarn IDLE
records, exactly like vanilla WolfIdleHowl / WolfIdleWarn. Embedding the sound
in the looping Idle/CombatStance clips instead made it fire every cycle, in
life and in the ragdoll wrapper states after death.

Only the **Aware (CSDT 5)** slot is delivered, through the `AwareVocal` state
entered by ActionIdleWarn. The **Idle (CSDT 4)** slot is delivered nowhere for
now, because both candidate channels are disqualified:

* an annotation on the looping base idle fires every cycle (the confirmed
  squeak-spam bug; vanilla does this only for cow/goat cud-chewing, and
  predators' mt_idle carries no SoundPlay at all);
* an IDLE record under ActionIdle sent the actor into an engine-tracked dynamic
  idle over and over (authored chance 75+ per idle poll), and creatures stopped
  walking and floated in their idle. Vanilla routes ActionIdle through deep
  per-creature NonCombatIdle chains whose lifecycle our minimal graph does not
  implement. Restoring idle chatter needs that full chain first.

`IdleStop` is LOCAL to these states and **never a root wildcard**. Vanilla
routes idleStop only out of its idle states (atronach CombatIdleSpecial →
CombatIdle, MT_Idle specials → MT_Idle; sabrecat and draugr likewise). A cast
is itself an IDLE-manager action (the ActionLeftAttack tree) and the engine
cancels idles with ActionIdleStop, so a root-level `IdleStop → DefaultState`
wildcard killed every FireForget/Attack state the moment the AI wanted to
move: the actor snapped back to Default while the engine stayed in its casting
state waiting for a SpellFire / Spell_Stop that could no longer come (the
2026-08-23 "IsCasting=1, graph in DefaultState, never casts" readback).

### <a id="hkxcmd-paths"></a>hkxcmd and long paths

hkxcmd copies a path into a fixed buffer. Measured 2026-12-26 with one small file: 252 characters work, 256 fail in
`convert -v:AMD64` and 270 in `-v:WIN32`, with exit code 0xC0000417 or 0xC0000409 and no text. A Morroblivion patch
build in a 66-character folder lost 4 of its 9 creatures to it. `hkx_xml.run_hkxcmd` is the only caller of the exe:
it copies files past 240 characters through a short temporary folder. hkxcmd also crashes on `/` in a path
(0xC0000417), and takes an output that does not end in `.hkx`, `.xml` or `.hkt` for a folder.

### <a id="getup-from-ragdoll"></a>Getting up from a knockdown (2026-09-25, unconfirmed in game)

**The clips exist.** 35 of Oblivion.esm's 44 creature folders ship
`idleanims/getupfaceup.kf` + `getupfacedown.kf` (some `getupleft`/`getupright`,
spelled with or without an underscore). An earlier note here said they did not.
`behavior_clips.getup_clips` claims them. The folders without any are boar, dog,
the floaters (ghost, wraith, will-o'-the-wisp), slaughterfish, and three
scripted/test folders.

**Keep NonAccum, reset only Bip01.** Across every getup clip measured, `Bip01`
carries a horizontal slide (16-58 units) and `Bip01 NonAccum` carries the RISE
from lying to standing (Gatekeeper z 15→80, idle 82; rat 11.5→23.9, idle 22.3;
skeleton 7→60, idle 67). `split_root_motion` flattens whichever accum bone
moves most, which for the Gatekeeper is NonAccum, so a normally decoded getup
stands the creature up at ground height. Getup clips decode with
`extract_motion=False` plus `kf_decode.reset_accum_roots` (bone 0 stays
identity). Like vanilla's GetUp clips (absent from `anims_dogproject.txt`),
they register no bound motion.

**The graph is vanilla dogbehavior states 4 and 5.** State 2 'Fully Ragdoll'
plays the `PoseMatching MSG` selector (bound to `iGetUpType`) instead of the
frozen idle, exactly as vanilla state 4 does. Its two
`hkbPoseMatchingGenerator`s, Reanimate and GetUp, each hold every getup clip.
They start matching on `Ragdoll` and start playing on `GetUpStart`, so the clip
closest to the landed pose wins. The engine never sends `GetUpBegin` by name
(the string is absent from every exe): it fires `ActionGetUp` (AACT 0xD1FDD),
and a per-graph IDLE under it supplies the event, vanilla `DogGetup` (ENAM
`GetUpBegin`, DATA `000000720000`), mirrored by `creature_idles` as
`TES4<folder>GetUp`. Without that IDLE the creature stays down for good (the
first build did not have it). `GetUpBegin` switches the limp
ragdoll off and `TurnOnMatchingRagdoll` on: a 200-force COMPUTE powered ragdoll
plus a 0.5 s `hkbTimerModifier` that raises `GetUpStart`. That enters state 3
'GetUpFromRagdoll': `hkbGetUpModifier` (1.0 s blend, 0.25 s ground align),
the live keyframe/drive pair, and `BSIsActiveModifier` holding
`bAnimationDriven`. `GetUpEnd` (clip end) blends back to Root.

**When the controller comes back.** Vanilla fires `Getup`/`Reanimated` and
`AddCharacterControllerToWorld` at the clip's first footfall (`GetUpLeft`
`FootFront:0.4`, `GetUpRight` `FootBack:0.866667`). Oblivion's getup clips
author their footfalls (`Enum: Left/Right/BackLeft`), so the same moment is
`behavior_getup.landing_time`: the first footfall, else the clip end. Graph
triggers and animationdata blocks come from one `getup_clip_meta` row.

**A ragdolling creature with no getup clip** (boar, dog) rises through its
annotation-free `ragdollpose` idle copy under the same selector, so it
blend-stands over the modifier's 1.0 s instead of lying there for good.

### <a id="the-death-pose-source"></a>The death pose source

`FullyRagdollPose` is a CLEAN copy of the idle animation, written to
`ragdollpose.hkx` **without annotations** — an annotation in a looping corpse
clip voices the corpse forever (the squeaking-dead-rat bug). It must be
registered in animationdata/animationsetdata under that exact name or it never
binds, and the death state then runs with a dead pose source.

`MODE_SINGLE_PLAY` at playbackSpeed 1.0 is the vanilla death-state clip
semantics (dogbehavior state 3 plays `Death.hkx` single-play; no vanilla file
anywhere ships playbackSpeed 0). A single play holds its LAST frame, so the
corpse neither breathes nor wags.

The ragdoll release is a **clip trigger**, not only the contact listener:
vanilla dogbehavior's Death clip carries exactly one trigger, event 81
`Ragdoll` relative-to-end, and the wolf's animationdata block fires
`Ragdoll:0.267` absolute. The `BSRagdollContactListenerModifier` alone never
fired for our keyframed bodies, so corpses stayed rigid forever. Our pose
source is a HELD IDLE rather than an authored ~1s dying animation, so the
wolf's early absolute timing — 8 frames, enough for the engine to process the
`AddRagdollToWorld` raised on state entry — is the right equivalent, in both
the graph trigger and the animationdata block (`RAGDOLL_RELEASE_T`).

## 11. Rideable mounts (2026-11-19)
<a id="rideable-mounts"></a>

**Code:** `asset_convert/havok/mount.py`, `asset_convert/havok/behavior_mount.py`,
`tes5_import/record_types/world.py` (`_achr_links`), `tes5_import/record_types/creature.py`
(`_crea_keyword_subs`), `tes5_import/actors/creature_races.py` (`creature_is_mount`). Plan and feasibility: [horse_rideability.md](../plans/horse_rideability.md);
what Skyrim requires: [skyrim_mountable_actor.md](../reference/skyrim_mountable_actor.md).

**The authored indicator.** A mount's skeleton has `ActorParent` (Oblivion's rider node),
and its folder holds clips that animate a whole second biped under it. Oblivion's
ridden gaits carry the seated rider too (`backward.kf` has the `Bip01` chain), so
"has a rider" is not enough: the mount clip is the one whose rider root
(`Bip01 NonAccum`) rises most, the dismount the one it drops most (horse: `idleanims/
horsemount.kf` +61.7, `horsedismount.kf`). No filename is read.

**Paired clips bind by NAME.** Vanilla `Paired_Mount.hkx` has 159 tracks, an empty
`transformTrackToBoneIndices`, and track names on every annotation track: 102 human
tracks (`PairedRoot`, `SaddleBone`, `NPC`, `NPC Root [Root]`…) and 57 `2_Horse*`.
Both graphs' `BSSynchronizedClipGenerator` use `SyncAnimPrefix 2_`; the actor that
starts the pair (the rider, via the `HorseEnter` IDLE on 0_Master) binds the plain
tracks, the mount the `2_` ones. The rider graph (`actors/character/behaviors/
horsebehavior.hkx`) is shared by every horse and plays vanilla's file from a fixed
path, so the human half is always Skyrim's. The mount's file is vanilla's human
tracks verbatim + vanilla's two static scene nodes (`2_Horse`, `2_`) + the Oblivion
horse's own tracks as `2_<bone>`, stretched to vanilla's length (mount 1.4 → 1.667 s,
dismount 1.867 → 2.133 s, 30 fps grid).

**A mount preloads vanilla's shared paired clips.** Vanilla HorseProject's
animationsetdata `FullCharacter.txt` list includes `meshes\actors\sharedkillmoves\
human&horse\paired_mount` and `paired_dismount` (dir CRC 1343509563), so the file the
rider plays is already resident whenever a horse is loaded. Without them (user, in game)
the first mounts of a converted horse shook the horse and camera and aborted until one
finally took, and mounting worked at once only after a vanilla horse had been spawned.
`mount.shared_preload()` adds both to every mountable project's preload list
(manifest `shared_anims`); in Oblivion only the horse project changes (1 of 44).

**Mount layer of the graph.** Vanilla's horse graph has no "ridden" branch: its root
`MountBehavior` machine holds the ordinary graph (RootState) plus `MountSynced` /
`DismountSynced`, entered by `pa_HorseEnter` / `pa_HorseExit` (global wildcards),
held by `bIsSynced` through a BSIsActiveModifier, left on `PairEnd`. The rider graph
samples `Speed` into its own `HorseSpeedSampled`, so the mount's graph does not feed it.

**SaddleBone.** The engine keeps `SaddleBone` in its global node-name table (beside
`PerchFireNode`). It goes on `ActorParent`'s parent (`Bip02 Spine2`; vanilla's is on
`HorseSpine2`), appended as the LAST hkx bone so no index moves, and inserted into the
converted skeleton.nif. Position = the Oblivion rider's seat at the mount clip's end
plus `SEAT_TO_SADDLE` (0, −5.2, +4.5): vanilla's SaddleBone (1.67, −0.98, 134.92)
minus the vanilla rider root at Paired_Mount's last frame (1.7, 4.2, 130.4). Measured
in game on a vanilla horse (Weynon stable, 1.6.1170): rider root 129.75 above the
horse, 5.2 forward, which matches that end pose. The Oblivion seat lands at model
z 126.6 (SaddleBone 131.1); the Oblivion back is 6.4 lower than vanilla's (114.7 vs
121.1 at y=0).

**Records.** TES4 ACHR `XHRS` (rider → horse) is TES5 ACHR `XHOR`, which vanilla uses on
exactly its MQ101 riders (Tullius, Elenwen, Hadvar). The horse ACRE's authored `XOWN`
is its rider (Claude Maric's horse is owned by Claude Maric); `convert_ACHR` dropped
it before. Blast radius: Oblivion 35 riders, 90 owned creature refs (67 horses, 13
sheep, 10 dogs); Nehrim 6 riders, 32 owned (16 horses, 10 sheep, 6 donkeys).

**The mount keyword goes on the NPC_, not the RACE.** The engine's "Ride" activate text
(1.6.1170 0x3BA1E0) asks 0x6C0C60, which requires the actor's runtime flag `+0x204` bit 1
(IsAMount); 0x69A1A0 sets that flag from two `HasKeyword` vcalls (`vtbl+0x240`) on the
actor against default objects, one being `Keyword - Horse` (HRSK = `ActorTypeHorse`
00026110). With the keyword only on the race, the player's activate did nothing (tested
in game). Vanilla carries it on all 32 horse NPC_ records (`PKID … KSIZ KWDA CNAM`), so
`convert_CREA` writes it there for every CREA whose project is mountable.

**A paired clip needs `transformOffsets`.** Ordinary vanilla clips leave it empty and are
sampled whole; a name-bound paired clip is sampled track by track (1.6.1170 0xC32712 reads
`[anim+0x78][block*tracks + track]`), and an empty array crashed the game the moment an
NPC started mounting (access violation reading 0x8). Vanilla Paired_Mount has 159
offsets starting at 636, its mask size; `build_animation_xml` emits them for clips with
track names (the compressor records each track's start in its block).

Mount Data in the DogRace DATA template is already vanilla's (−63.479, 0, 0 /
−50, 0, 65 / 0, −300, 0), and must stay so: the rider plays vanilla's human half,
which starts at `NPC` (−63.5, 0, 0).

### <a id="creature-partitions-are-body"></a>Every creature partition is the body slot

A creature's skin ARMA claims body slot 32 alone, and Skyrim culls any skin
partition whose slot the ARMA does not claim. `regen_skin_partition` fills a
`BSDismemberSkinInstance` from the wearing record's slot, and a creature mesh
has no wearing record, so it fell through to the armor geometry-name guess:
Fallout 3's Mister Handy hull is the shape `MisterHandy:0`, which contains
"hand" and was tagged 33 (hands). Andy at the birthday party showed only his
brain and claws, could not be targeted to talk to, and his cake line (CG02
stage 15, `SayTo` Amata) never finished, so stage 16 and Amata's present never
came and the party never ended. `regen_creature_skins` and `_cap_skin_bones`
now write 32 when no record states a slot (ported from the ThyMrMan fork, `3f8d112c`; here `cap_skin_bones(body_part=)` in `skin_bone_cap.py`). Over the converted bodies, 62 of
242 in the two Fallout games had a visible partition off 32: every Mister
Gutsy/Handy body and most of New Vegas's Super Mutant armor (boots 37,
greaves 49, gauntlets 33, headgear 131).

## <a id="gestures"></a>Gestures made while speaking

A kf whose stem starts with `gesture_` is a motion a creature makes while it says a line. Each becomes a single-play state
of the root machine (`add_gestures`), entered by its name and `Start`, left when it ends or on `IdleStop`. The importer
writes one IDLE per state (`_build_gestures`: parent, sibling and DATA verbatim from vanilla `Dragon_PerchRoar`), and an
export's `Response[i].Gesture=<folder>:<state>` puts it in the response's `SNAM`. That is how Skyrim itself moves a
creature that talks: 37 responses in Skyrim.esm name `Dragon_PerchRoar` (Paarthurnax), 316 name an idle of people's.

No Oblivion, Nehrim, Morrowind or Fallout creature has a kf of that name; Redguard's N'Gasta is the one that uses it
([his rig](assets_redguard_visual_overhaul.md#ngasta-motion)).

### <a id="folders-that-add-to-a-masters"></a>Folders that add to a master's

**Code:** `asset_convert/havok/creature_masters.py`.

Old World Blues ships `creatures/dog` with its own rig (`skeleton_SonicBark.nif`), two bodies and eight `1hp` gun
clips, and nothing else: the game overlays it on New Vegas's `creatures/dog`. Converted alone it had no idle clip and
failed, its creatures fell back to the master's project, and the sonic bark was lost; the roboscorpion's laser went
the same way with `creatures/radscorpion`. A folder with no idle of its own now gets the files it lacks from its
masters' folder as aliases (`_ALIASES.txt`), except rigs, and converts whole. A folder with its own idle is untouched.
