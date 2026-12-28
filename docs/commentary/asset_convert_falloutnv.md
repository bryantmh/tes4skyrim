# FO3/FNV mesh conversion

## <a id="fnv-skeleton-bones"></a>FNV skeleton bones

**Code:** `asset_convert/character/skyrim_overrides_falloutnv.py`

The FO3/FNV human skeleton (`meshes/characters/_male/skeleton.nif`) carries
**65 bones, 16 of which have no entry in `OBLIVION_TO_SKYRIM_BONE_MAP`**.
Armor weighted to an unmapped bone collapses to the origin, so those 16 were
the cause of FNV clothing deforming to a point.

FO3 kept Oblivion's `Bip01` spine, limb and finger names, so the two tables
are **merged** rather than swapped — only the renamed and added bones need
new entries:

| FO3/FNV bone | Skyrim bone | Why |
|---|---|---|
| `Bip01 L/RUpArmTwistBone` | `NPC L/R UpperarmTwist1` | FO3 renamed the twist |
| `Bip01 L/R ForeTwist` | `NPC L/R ForearmTwist1` | FO3 renamed the twist |
| `Bip01 L/R Thumb1/11/12` | `NPC L/R Finger00/01/02` | Oblivion has no thumbs |
| `Bip01 L/RPauldron` | `NPC L/R Clavicle` | shoulder plate rides the clavicle |
| `Weapon` | `WEAPON` | Skyrim's node is uppercase |

Three FO3 bones are dropped outright — they drive the FO3 rig itself and have
no Skyrim counterpart, so skinning must never target them:
`Bip01 R ForeTwistDriver` (procedural twist driver), `Camera3rd` and
`HeadAnims`.

Every target above was verified present in both
`skeleton_bones_falloutnv.json` and `skeleton_bones_skyrim_male.json` before
the table was written.

### <a id="rename-follows-the-source-table"></a>The rename pass must use the same table

`retarget_skin_to_skyrim` moved the FNV-only bones to their Skyrim positions
through the merged table, but `head_gear.remap_bone_names` looked names up in
`OBLIVION_TO_SKYRIM_BONE_MAP` alone, so the twist, thumb and pauldron nodes
kept their FNV names in the output. Skyrim's skeleton has no such bones and the
vertices weighted to them stop following the arm. On the Caravaneer Outfit
190 of the 362 `arms:0` vertices (the outer forearm and the upper arm) sat on
unrenamed bones -- the "lower arms splay outward" report -- and on the Great
Khan suit 139 of the fur vest's 331 vertices, all at the shoulders. 362 of the
686 FNV armor NIFs reference at least one of these names. The rename now picks
its table from the NiNode names the tree carries, exactly as the retarget does.

## <a id="fnv-biped-slots-mesh-side"></a>FNV biped slots, mesh side

**Code:** `asset_convert/character/wearable_plan_falloutnv.py`

`wearable_plan._BIPED_BIT_BODY_PART` is Oblivion's bit table. Read through it,
FNV Left Hand (bit 3) became LowerBody 44, Weapon (5) became Feet, PipBoy and
Backpack (6, 7) became Ring 36, bit 13 (Earrings) read as Shield, and hats,
glasses, masks and chokers had no entry at all and fell back to filename
guessing. A partition whose slot the ARMA does not claim is culled, so a glove
partitioned 44 under an ARMA claiming 33 is invisible.
`FNV_BIPED_BIT_BODY_PART` mirrors the importer's `FNV_BIPED_SLOT_MAP` (body
part = slot number; head gear = the converter's 131) and is selected by the
per-NIF source latch. Upper Body stays a single 32 partition:
[upper-body-covers-feet](tes4_export_falloutnv.md#upper-body-covers-feet).

### <a id="gender-from-the-record"></a>Gender from the record, not the folder

Every gender decision in the retarget was `'/f/' in path`. Oblivion files
female gear under `armor\<set>\f\`; FNV names it by suffix
(`republicanF_01.nif`, `greatkhan_v2_f.nif`). Of the 153 distinct female biped
model paths in FalloutNV.esm, 99 have no `f` folder, so those outfits were
fitted to the male Skyrim body and skeleton and then written into the ARMA's
female model slot. `build_plan` now records MALE / FEMALE bits per mesh from
the record's two biped model fields, `convert_nif` latches "female-only" per
NIF, and `mesh_is_female` answers from the latch first and the folder second,
so Oblivion's layout is unchanged.

## <a id="fnv-animation-pose"></a>FNV animation pose

**Code:** `asset_convert/character/skin_retarget.py` `load_animation_deltas`

Phase B.1 of the retarget pre-deforms armor into a pose that best matches the
Skyrim rest skeleton, using per-bone delta matrices mined from the source
game's own `.kf` corpus by `kf_animation_explorer.py --build-cache`.

The deltas are only valid for the skeleton they were mined against — they are
`inv(rest_world) @ anim_world` in that skeleton's bind pose. FO3/FNV bind
poses differ from Oblivion's and the corpora are different sizes (**2,008 FNV
human clips vs Oblivion's 538**), so each source game gets its own cache:
`best_animation_pose.json` for Oblivion, `best_animation_pose_falloutnv.json`
for FO3/FNV. Which one loads is decided by the source skeleton, the same
authored-bone-name test the bone map uses.

The cache is keyed by path rather than held in a single module global, so both
can be resident when a run converts meshes from more than one source.

### <a id="selected-by-authored-bone-names"></a>Selected by authored bone names

Which table applies is decided by the **skeleton's own bone names**, never a
plugin or file name: `Bip01 L Thumb1` and `Bip01 LUpArmTwistBone` exist only
in FO3/FNV skeletons. A plugin name would break for any mod built on a
Fallout skeleton, and per the project rule the authored data is the indicator.

The bones alone are not enough: 80 of 699 skinned FO3/FNV wearables name none of the marker bones and were fitted
from Oblivion's rest pose. Most are helmets, but the MkII metal armor, ranger, legate, General Oliver, NCR power
armor and BOS underarmor bodies had their arms up to 24.8 units off. The source file's version (`is_fallout_source`)
now decides first, and the bones cover a mesh saved in another version.

## <a id="fnv-body-fitting"></a>FNV body fitting: a field of its own for women, FNV's pose deltas

**Code:** `body_wrap_build_falloutnv.py`, `skin_retarget.source_game`.

Men's gear uses Oblivion's body-wrap field (the torso and leg rest poses agree
within half a unit), women's a field of its own ([below](#fnv-female-field)). The
wrap's FK base is FNV's either way. `deform_geoms_wrap` once
called `load_animation_deltas()` with no source skeleton, so it posed every
mesh with **Oblivion's** `inv(rest) @ pose` matrices. FNV's rest pose holds the
arms lower (rest hand z 85.3 vs Oblivion 100.8, forearm 94.4 vs 101.9), so
Oblivion's arm deltas rotate FNV forearms from the wrong start and both come
out horizontal at elbow height, hands drooping (render of
`armor/antagonist/outfitm.nif`; the mangled-forearm report). The FNV pose
cache itself is right: its posed hand lands at (-28.8, 2.0, 72.6) against
Skyrim's (-28.9, 1.8, 72.8).

`deform_geoms_wrap` now takes the source skeleton, loads the matching delta
cache, and aliases FNV-only bone names (`Bip01 L ForeTwist`, the thumbs, the
twist bones) to the Oblivion bone sharing their Skyrim target for the field's
bone-centroid gate (`oblivion_alias_map`), so those weights count toward the
region instead of being skipped.

The rests, side by side:

| Bone | Oblivion z | FNV z | Skyrim z |
|---|---:|---:|---:|
| `Bip01 Pelvis` | 67.41 | 67.77 | 68.91 |
| `Bip01 Head` | 112.44 | 112.82 | 120.34 |
| `Bip01 L Foot` | 6.75 | 7.07 | 6.08 |

Under half a unit apart on the torso and legs. The arms are where the two rests
differ, and that is a pose difference the deltas own, not a shape difference for
the field.

### <a id="fnv-female-field"></a>The women's field

The bones agree but the women's bodies do not. The bust peak (|x|, y, z) is at 5.2/10.6/96.0 on Oblivion's body,
4.4/11.8/93.9 on FNV's and FO3's (the same body), and near 98 high on Skyrim's. Fitted through Oblivion's field, cups
stayed about 2 units low: the negligee's lace sat under the bust and Skyrim's underwear showed above it.
`body_wrap_falloutnv_female.npz` is fitted from FNV's `femaleupperbody.nif` and hands, gore caps left out, the
feet cut off the body by skin weight for Skyrim's separate feet.

- **The fit starts with each whole bust moved to Skyrim's height** (`match_bust`). The fit moves each point to the
  nearest surface, so on its own it left FNV's peak at z 95.1. All within 4 units of the peak (the crease under it too:
  91 on FNV, 94 on Skyrim) takes the whole shift, fading out by 9. The shift is 1.7 times the peaks' difference,
  since the fit and the field's smoothing lose part of it: at 1.0 worn cups still peaked at 95-97 (`_0`, `_1`), at 1.7
  at 97-98, on Skyrim's bust (94-103, peak 98). A wider area sat no higher and showed more of the breastbone in a crouch.
- **Above the bust it gives way to Oblivion's correction** (`lift_neckline`, z 99-104). FNV's body has no head, and
  in Oblivion's field it is the head that lifts collars to Skyrim's longer neck; without it collars sat 2-4 units
  low and left holes under the chin.

Over the 171 women's body, leg and hand meshes of FalloutNV.esm (`tools.nif.worn_sweep`), against Oblivion's field: skin
through cloth 2562 -> 1624 square units, holes 1266 -> 919 (the last figures with the [skin patch](asset_convert_armor.md#skin-patch)).

**Tried and dropped:** the same field for men measured worse (skin through cloth 844 -> 1339, holes 992 -> 1142), so
they keep Oblivion's. Splitting the reference triangles in four before the fit followed the skin more closely but
left the men no better (1570). Dropping the sleeve rule below for the new field raised the pieces over 6 from 107 to 111.

### <a id="childrens-clothes"></a>Children's clothes keep their own skin

**Code:** `child_skin_falloutnv.py`, `wearable_plan_falloutnv.with_childrens`, `equipment_rig.retarget_worn_armor`

Every outfit's bare skin was cut out and Skyrim's grown body spliced in. On a child the game then puts the child race's
skin texture on it, whose layout is another: `FemaleChild/UpperBodyFemale.dds` has an undershirt painted on, which came out as a
dark band over the girls' shoulders. The splice also gave girls a grown woman's figure.

Skyrim's child textures keep the layout of Fallout's own body. So clothes only children wear keep the skin they shipped with,
under the shader of Skyrim's `ChildBody.nif`, and are only posed on the skeleton, not stretched onto a grown body: `ChildBody` has the
proportions of Fallout's children (median gap 0.6 to 1.1 units; through the men's field 1.2 to 1.4, with a man's arms). "Only children" is a record
whose EditorID starts with `KID`, or one sharing the men's mesh of such a record (`MQ04PlayerOutfit`). MacCready's outfit names a
grown woman's vault suit for girls; that mesh stays grown.

The refit moves the skin's neck edge 0.6 to 2 units off the head's, a thin see-through crack at the collarbone, so the edge is
drawn onto the foot of Skyrim's `ChildHead.nif`. Children have one weight: `_1` is the same mesh as `_0`.

### <a id="fnv-push-clearance"></a>Sleeves: authored clearance from the posed arm

**Code:** `body_wrap._authored_clearance`, `_arm_fraction`.

The wrap's last step pushes each vertex out to its authored clearance (plus
`CLEAR_MARGIN`) from the fitted Skyrim body, fading out past `CLEAR_PROX`. The
authored clearance was measured against Oblivion's body at Oblivion's rest, and
an FNV forearm at FNV's lower rest sits nowhere near Oblivion's forearm: the
vault suit's forearm read 6-14 units clear, so enforcement faded to 0-0.4 and
the sleeve stayed where the field put it, up to 2-3 units inside the Skyrim
arm (20-40% of each forearm band). FNV clothing ARMAs claim no forearm (34) and
Skyrim draws its own forearm under the sleeve, so the skin showed through the
cuff in game.

For a source rig whose rest is not the field's (`FOREIGN_REST`: an FO3/FNV
skeleton), each vertex's authored clearance blends, by its share of skin
weight on arm and hand bones, toward the clearance of the FK-posed vertex from
the field's FK-posed Oblivion body (`fkp`), floored at zero. The floor is
needed because the posed Oblivion forearm sits up to 3.5 units off the Skyrim
forearm, so a negative reading there is the two bodies differing, not the
piece's authoring. The torso and legs (arm share 0) keep the rest measurement,
since the two rests agree there.

Visible verts beyond |x| 18 inside the real Skyrim body+hands (male, weight 1,
built output), before / after: vault suit 156/557 -> 0/557, Merc Outfit
(`wastelandclothing01`) 47/767 -> 0/763, T-45d 42/2218 -> 0/2158; leather
70 -> 60 and combat 85 -> 83, which are armor and hide the Skyrim forearm (34)
anyway. Vault suit torso and leg verts moved median 0.00 (p90 0.01), forearm
verts median 0.88. Using the posed clearance without the floor left the deep
verts inside; flooring it everywhere pushed 574 chest, waist and thigh verts of
the vault suit out by over a unit.

That left a notch of skin through the left cuff in game. The push corrects
`prox x rel` of each deficit per round (rel ~0.6 on the forearm, though the
fitted forearm matches the real skin to 0.06 units) and diffuses it, so single
verts ended 0.02-0.3 units clear and the idle pose pushed skin through them.
`_raw_floor` gives each arm vertex of a foreign-rest piece its whole gap as its
own floor under the diffused deficit (hand triangles, rel 0, excluded); the
diffused part is unchanged, so neighbours are not inflated. Visible vault suit
cuff verts now clear the real skin by at least 0.31 (p10 0.6-1.6 per band);
the 0.02 vertex is at 1.52. Raising the whole push to full strength instead
cleared the skin too but stood the cuff ~2.5 units off the arm.

In game the player's third-person skeleton has no `ForearmTwist` or finger
nodes (their child slots are empty; the first-person skeleton keeps them; same
with only the bridge DLL loaded), so skin bones naming them are null for the
Skyrim body and the sleeve alike. Matching weights therefore matter more than
the bone names.

Headless instance, idle pose, six angles (front, 45 degrees each side, both
sides, back): no skin through either vault suit cuff; the Pip-Boy (with and
without the Pip-Boy Glove, and over T-45d) draws in place with its cut sleeve
flush under it; merc and T-45d look the same.

### The raw-vertex trap

FNV body meshes look wildly out of range at first: `upperbody.nif` stores
vertices spanning **z = -102 to 111**, against the field's 0.1-126 domain, and
a naive nearest-neighbour check puts the worst FNV vertex 103 units from any
field point.

That comparison is wrong. FNV stores body vertices in **bone-local** space
where Oblivion stores them already in world space (Oblivion raw == world). The
pipeline feeds `geom_world` output to the field, and in world space FNV's body
sits at **z = 0.8 to 119.9** — inside the field's domain:

| Source | World verts | dist p50 | p90 | p99 | max |
|---|---:|---:|---:|---:|---:|
| Oblivion | 885 | 0.00 | 0.00 | 0.00 | 0.00 |
| FalloutNV | 2,532 | 1.47 | 5.47 | 12.85 | 15.12 |

Oblivion is 0.00 by construction (the field is built from it). FNV's median
1.47 units is well within the field's interpolation range.

Always measure against `geom_world` output, never raw vertices.

### Why an FNV-specific field could not be built anyway

FNV does not decompose the body the way `_OB_BODY_SETS` expects. There is
**no `lowerbody.nif` and no `foot.nif`** — one `upperbody.nif` covers the whole
body head-to-toe — hands are split left/right where Oblivion has a single
`hand.nif`, and the head lives outside `characters/_male` entirely. The FNV
body mesh also carries FO3 dismemberment gore caps (`bodycaps`, `limbcaps`,
`meatneck01`, `meathead01`) as sibling shapes, which are stumps rather than
body surface and would have to be excluded.

If FNV fitting ever does prove insufficient in game, the corrective is data
derived from the measured bind poses in this sidecar — never per-piece offsets
in `ARMOR_PIECE_OFFSETS`.

## <a id="dismemberment-gore-caps"></a>Dismemberment gore caps

FO3/FNV skinned meshes carry the stumps for limb dismemberment as their own
shapes (`limbcaps`, `bodycaps`, `meatneck`, `meathead`, `GorecapsBody`) whose
`BSDismemberSkinInstance` partitions are typed 101-113 (`BP_SECTIONCAP_*`) and
201-213 (`BP_TORSOCAP_*`). The FO3 engine hides those partition types at load
and reveals one when it severs that limb. The 1000+ values
(`BP_TORSOSECTION_*`) that share shapes with ordinary partitions are visible
torso sections and need nothing.

Census over 400 FNV armor NIFs (`temp` script, `read_nif` + pyffi):

| Shapes | Count |
|---|---:|
| dismember skin, every partition a cap | 475 |
| dismember skin, caps mixed with a stray partition 0 | 4 (135/170 and 87/126 triangles are caps) |
| plain `NiSkinInstance` | 54 |

Creatures (brahmin, centaur, deathclaw ...) ship the same cap shapes.

Skyrim has no limb dismemberment and `regen_skin_partition` rebuilds every
partition from the wearing record's slot, so the caps rendered as ordinary
body geometry: the "bloody portion always visible" report, on armor and
creatures alike. `dismember_falloutnv.hide_dismember_caps` sets the NiAVObject
hidden bit on any dismember-skinned shape whose cap partitions hold at least
half its triangles, before any skin conversion runs; `converted_node_flags`
and the geometry prep carry the bit through. The geometry is kept: hidden is
exactly the FO3 engine's own load state. The caps are deliberately not mapped
to `SBP_230_HEAD`: Skyrim's beheading stump comes from the race's decapitate
armor, and typing every limb cap 230 would reveal all of them on a beheading.

A cap shape keeps its FO3 partition numbers through the Skyrim partition
rebuild (`dismember_falloutnv.authored_cap_partitions`, passed to
`update_skin_partition` as the triangle map). The runtime reveals one by that
number when its limb comes off: `200 + type` on the body, `100 + type` on the
dropped limb, as `BGSBodyPart::HideLimb`/`ShowLimb` do. Body sections keep
their Skyrim slot numbers, because an ARMA renders only the partitions of the
slots it claims. The body loses a limb's triangles instead ([cutting the mesh](#cutting-the-mesh)). On
republicanF_01 the output cap partitions and triangle counts match the
source's exactly: 210/207/203/205 with 156/156/146/146 triangles, and
110/107/103/105, 201 and 101 likewise.

### <a id="borrowed-gore-caps"></a>Bodies without caps borrow the race's

Naked FO3/FNV NPCs wear Skyrim's body
([upper body covers the feet](../commentary/tes4_export_falloutnv.md#upper-body-covers-feet)),
and Skyrim and Oblivion bodies have no limb caps. Census of 1,142 FNV
armor/character/creature NIFs: 334 with sections carry caps and 300 with
sections do not. Of those 300, 98 are hats and the rest mostly gloves; a
single-section piece follows its limb and needs no cap. FNV's own capless
outfits are 4 child outfits, Great Khan v2/v3, the birth skirt and the
Nightkin/super mutant armor layers. FNV draws those layers over a capped base
body, and the rest stay capless in FNV too.

For bodies with no cap, the runtime borrows the caps of the playable race's
upper body (`wearable_plan_falloutnv.cap_bodies`). Every playable FNV and FO3
race names `characters\_male\upperbody.nif` / `femaleupperbody.nif`. The
mesh stage converts those two as worn meshes (`_want_cap_bodies`), so they are
fitted to Skyrim's skeleton and bone names like any outfit. The body
sidecar's `cap_bodies` names their output paths.

When a cut reveals no `200 + type` partition anywhere on the actor, the
runtime loads that mesh once (`BSModelDB::Demand`, id 75781). It clones each
cap shape (every partition 100 or over), binds it to the actor's own bones by
name, and parents it under the actor's root as `GoreCaps`, before the limb
is cut. From there the ordinary path applies: the body shows `200 + type` and
the dropped limb's clone shows `100 + type`. The RACE export writes the face
(`NAM0`) and body (`NAM1`) part lists under the same `MalePart[n]` keys, body
last, so the body model is the key's last value.

**A borrowed cap is stretched to the body it lands on** (`sever_mesh.cpp`, `FitCaps`), since a Skyrim arm is thinner
than the Fallout arm the cap was modeled for and the cap stood off it like a ring. The body's outline is where its own
mesh crosses the cap's rim, the nearest surface along 32 rays (skin or sleeve, never a loose skirt), and the cap's points
move outward or inward so the rim is 1.03 times that outline. That ratio is FO3's own: the median of every cap, stump
and limb side alike, over 130 FNV outfits and both bare bodies. A cap the body has no closed outline for stays as
modeled (the severed head's, which the head covers). It is done again when the clothes change.

## <a id="pipboy-sleeves"></a>Pip-Boy sleeves

**Code:** `dismember_falloutnv.hide_pipboy_sleeves` (meshes),
`equipment_falloutnv.write_armor_sidecar` (import), `tes_runtime/legacy/pipboy.cpp` (runtime).

FO3/FNV outfits carry the left sleeve twice: `PipBoyOff*` shapes (the sleeve
to the wrist) and `PipBoyOn*` shapes (the same stretch, cut to fit around the
Pip-Boy), with matching extents (vault suit: both x -45.9..-30.1 on the left
forearm). The engine keeps one: `BipedAnim::AttachBipedModel` (FNV 0x004ad4a0,
`references/fnv_decomp/src/fallout_shared/bipedanim.cpp`) removes every child
whose lowercased name starts with `pipboyoff` when the actor wears a Pip-Boy,
and `pipboyon` otherwise. Converted, both rendered on top of each other.

Skyrim's slot priority can hide a shape when another item is worn (a higher
priority addon claiming its partition's slot) but never SHOW one only then, so
the Pip-Boy case cannot be expressed in records. Every `PipBoyOn*` shape gets
the hidden bit, which is FO3's load state for every actor without a Pip-Boy
(all NPCs), and FalloutRuntime swaps the two for an actor that wears one.

The importer lists every ARMO on the FO3/FNV PipBoy bit (6) in
`<plugin>.armor.json` under `pipboys` (Fallout 3: `PipBoy` and `PipBoyNPC`). The runtime hooks
the two places the biped attaches worn models: `Biped::Update` (id 15678,
0x213580 on 1.6.1170; both callers patched), which attaches every slot and
refreshes the partitions of the unchanged ones, and `Biped::AttachObject`
(id 15701, 0x2166c0), through which a queued model load attaches each loaded
slot (one caller, 0x18d290). After either, an actor whose biped holds a listed
ARMO in any of its 42 entries (form at entry +0, model at +0x20, entries of
0x78 from +0x10) gets its `PipBoyOn*` shapes shown and `PipBoyOff*` hidden
under every attached model, and the reverse when it holds none. Shape walks
only, no per-frame work.

Verified on the headless instance: the vault suit's long leather `PipBoyOff`
cuff gives way to the short `PipBoyOn` sleeve under the device, and comes back
when the Pip-Boy is unequipped; power armor's forearm plating switches the same
way once the device holds slot 34
([priority 11](asset_convert_armor.md#biped-slot-conversion)).

**A glove or gauntlet hides the full sleeve too, in records alone.** The converter
gives every `PipBoyOff*` shape the forearm partition, 34 (`forearm_pipboy_sleeves`,
after the last partition pass), where they were 32 like the rest of the outfit.
Whatever wins slot 34 over the outfit's body armature (priority 5) then hides them in
the engine: the Pip-Boy at 11, any glove or gauntlet that covers the forearm at 10.
The runtime swap above still shows the cut `PipBoyOn` sleeve for the Pip-Boy alone.

<a id="worn-item-wins"></a>**A worn piece outranks the outfit's parts, in any order, as in New Vegas.**
The engine's armature placement (`Biped::PlaceAddon`, id 15677: AE `0x213210`, SE
`0x1c6c50`, VR `0x1d70b0`) runs two loops per armature. The first evicts any ARMO filed in a
slot the incoming ARMO claims itself. The second writes the armature into each of its slots
and compares priorities only when the entry holds a bare armature (`0x66`, coverage); an
entry holding an ARMO is overwritten whatever the priorities. So the last item placed won:
on a fresh equip the Pip-Boy (placed after power armor) held slot 34, but after a save was
reloaded power armor's forearm coverage (priority 5) overwrote it and the Pip-Boy was not
drawn; power armor's left gauntlet, filed as the outfit by the slot hook above, overwrote a
glove the same way. FalloutRuntime wraps the placement's one caller to note the biped and
incoming ARMO, and patches the second loop's slot test (the first `lea rcx,[reg+0x30]`
followed by a call to `HasSlot`, AE `+0x227`): it answers "no" for a slot whose entry holds
another ARMO that claims the slot itself, when the incoming ARMO does not and the held
armature's priority is at least the incoming one's. The skin (priority 0) still loses its
hand to a glove. Verified on the headless instance with fresh launches and a save/reload
after each: power armor + Pip-Boy, glove then power armor then Pip-Boy, the vault suit with
Pip-Boy and glove, and power armor alone all keep the same pieces after the reload.
Tried and dropped: detaching and re-placing the stolen slots after the call; detaching
tears down the shared attached node and power armor vanished whole.

**A Fallout hand piece covers no forearm.** Every converted glove's ARMA also claimed
34 as coverage (`ARMA_BODY_COVERAGE_EXTRA`), and with the Pip-Boy Glove worn the
Pip-Boy was not drawn at all, in either equip order, even at priority 11. In FO3/FNV
the forearm is the Pip-Boy's own slot and a hand piece ends at the wrist, so
`arma_coverage_table` drops the hands' forearm coverage for those sources. Verified on
the headless instance: power armor, Pip-Boy and Pip-Boy Glove, and the vault suit with
both, all draw the device, the glove and the cut sleeve. (A long session of repeated
`unequipall`/`equipitem` cycles on the test instance stopped drawing the Pip-Boy on
the vault suit with both runtimes; a fresh launch drew it. Test each outfit on a fresh
launch.)

Tried and dropped: making the Pip-Boy ARMO claim the left hand (33) so a gauntlet
cannot be worn beside it. The engine then stopped drawing whatever else filled 33:
power armor's left gauntlet vanished under the Pip-Boy, and the Pip-Boy itself vanished
once the Pip-Boy Glove was equipped. Also reverted: swapping the sleeve for gloves in
FalloutRuntime; the forearm partition does it without runtime code.

## <a id="multi-line-text-keys"></a>Multi-line .kf text keys

FO3/FNV pack SEVERAL text keys into ONE `NiTextKeyExtraData` value separated by
CRLF; Oblivion always writes one key per value. `parse_kf_events` matched
`sound:` against the whole value and took everything after the first colon as
the SOUN EditorID, so a two-key value became one "EditorID" holding a newline.

`project_block_lines` writes each trigger as one line of
`animationdatasinglefile.txt`, which is positional: a count, then exactly that
many trigger lines. An embedded newline wrote 2 lines where the count promised
1, so every later project in the file read the WRONG block -- the same desync
class as the singlefile poisoning, but fatal at load rather than merely silent.

Measured over `export/FalloutNV.esm/meshes/creatures/libertyprime`: 106 text
keys, 15 of them multi-line, producing 14 malformed `Sound: ` lines in the
shipped singlefile. `_classify_key` now takes one already-split key and
`parse_kf_events` splits each value on newlines first.

## <a id="fo3-havok-enums"></a>FO3/FNV Havok enums

**Code:** `asset_convert/collision/collision_material.py` (`skyrim_material`), `collision_falloutnv.py`
(`is_fallout_source`, `fo3_layer`), `collision.py` (`_packed_sub_shapes`).

FO3/FNV share Oblivion's material enum only for indices 0-13 and diverge
completely above it, so an FO3 value routed through the Oblivion table is
silently mistranslated (FNV 16 HOLLOW_METAL reads as Oblivion "Cloth Stairs",
26 TRANSPARENT_SMALL as "Line Of Sight"). The two tables are selected by
source game and never merged.

### <a id="source-game-latching"></a>Source-game latching

A material index alone does not say which enum authored it, so
`register_fallout_nif(user_version_2)` latches the source game once per NIF
from the header (`user_version_2 == 34` is FO3/FNV) and `is_fallout_source()`
routes every later material and layer lookup in that NIF to the FO3 tables.

### <a id="materials--128-values-32-bases"></a>Materials: 128 values, 32 bases

FO3 material values run 0-127: bits 0-4 pick the base material, bit 5 marks
the platform variant and bit 6 the stairs variant of the same base, so a
32-row base table plus a stairs table covers every authored value.
`skyrim_material()` returns the Skyrim material CRC; stairs variants map to the
stairs CRC of their base, defaulting to stone stairs.

This section was written 12-04 for a `collision_material_falloutnv.py` that was
never committed: until 12-05 every FO3/FNV material went through the TES4 table
(15-29 read as TES4 stairs, so Hollow Metal shipped as wood stairs and Broken
Concrete as stone stairs; 32-127 shipped as raw, invalid values). And a FO3/FNV
`bhkPackedNiTriStripsShape` keeps its sub-shapes on its `hkPackedNiTriStripsData`,
not on the shape as TES4 does, so every triangle took one material: Vault 87's
cell-block stair (`vhallsmstairsr01`: stone 0, metal 5, metal stairs 69) shipped
all stone. Census of the dungeon meshes (temp/fo3_mq/doors/material_census.py):
FO3 1,451 of 3,051 change, FNV 1,320 of 2,780 (multi-material 1,210 / 1,155;
code 16 479 / 386, 19 415 / 330, stairs codes 64-80 in about 150 / 40).

### <a id="layers--diverge-from-19"></a>Layers: diverge from 19

FO3 collision layers match Skyrim's numbering below 29 and are renumbered from
29 (DEADBIP) onward; `FO3_TO_SKY_LAYER` maps each FO3 layer to its Skyrim
`SKYL_*` value and passes unknown values through unchanged.

## <a id="collision-rules"></a>Collision rules that differ from Oblivion

**Code:** `asset_convert/collision/collision_falloutnv.py`

Three FO3/FNV behaviours differ from Oblivion's and were each producing an
in-game symptom. The source game is latched once per NIF from the header
(`fallout_header`: 20.2.0.7 with BSVER at most 34) before the Skyrim version is stamped over it.

<a id="addon-model-roots"></a>**An ADDN model's root is a BSMasterParticleSystem** (`addon_roots_falloutnv.py`).
All 89 vanilla ADDN models have that root. FO3's FireSmall01 (index 1, `Effects\ExplosionFireSmall01.NIF`,
FNV the same) is a BSFadeNode. The engine treats an attached add-on's root as a master particle system and
writes the add-on index past the end of the smaller node. That put 20001 (0x4e21) into the low dword of the
next heap object's vtable: a Museum of Technology sconce or rubble pile (MuseumTech02NEW, whose Virgo II lander
`vehicles\rocketship.nif` carries AddOnNodes 0-2). The game crashed on the next visit to that 3D (fo3 r20 on
leaving for the Washington Monument; r24 while loading a save inside the museum). A/B on loose copies of the
lander: indices 0-2 (vanilla add-ons) and 30000-30002 (no add-on) pass, and the converted 20000-20002 crash.
Such a model now gets a BSMasterParticleSystem root over its own (which becomes a NiNode) with vanilla's
values: 20 emitters, flags 14, and every NiParticleSystem listed. The ADDN records name the models.

<a id="early-bsver-meshes"></a>**Early meshes carry a lower BSVER.** 10,961 of FO3's 10,989 `.nif`
files say BSVER 34, but 28 are older: the 18 `triggers\` meshes (`trigplayerwall01`, `trigactorbox01`,
`spelltarget`... BSVER 21), 8 `interface\` meshes (14), `terminalinterfacer01` (26) and an Oblivion-format
`collisionboxstatic` (20.0.0.4); FNV ships the same 28. nif.xml gives the Fallout variants of `HavokMaterial`
and `HavokFilter` to every 20.2.0.7 file with BSVER ≤ 34, but our PyFFI patch gated them on `== 34`, so a
BSVER-21 file read neither variant and every Havok shape after it landed 4 bytes early. A trigger's
`bhkBoxShape` came out as (−431602080, 29.66, 1.64) instead of (29.66, 1.64, 20.09). Times 7 that is the
wall's OBND, 207 × 11 × 140 half-extents. So `MQ01LDstageTrig75`, a mesh trigger with no XPRM, never fired
(FO3 MQ01, headless run fo3 r18: the player walked through it at stage 71). The gates now follow nif.xml:
Oblivion is anything before 20.2.0.7, and Fallout is 20.2.0.7 with BSVER ≤ 34.

### <a id="root-rotation-ignored"></a>Root rotation is ignored, as in Skyrim

Oblivion applies a NIF root's rotation; FO3/FNV and Skyrim overwrite the
root transform with the REFR's. Rotated roots are equally common in all three
games (Oblivion architecture 22/339, FNV 24/521, vanilla Skyrim 25/489), so the
rule is per engine. Settled by a seam test (`temp/root_rot_seam_test.py`):
place each rotated-root kit piece under both hypotheses and count vertices
coinciding with unambiguous neighbours in the same cell.

| Plugin / cell | root rotation applied | root rotation ignored |
|---|---:|---:|
| Oblivion 0001C646 (castle kit) | 285 | 34 |
| FNV 000FA230 (office hall) | 5 | 31 |
| FNV 000EC3A2 (vault) | 64 | 438 |
| FNV 0013BC26 (vault) | 52 | 310 |
| FNV 00103DF9 (craftsman homes) | 25 | 268 |

So the AUTHORED root rotation of a FO3/FNV mesh is zeroed, and nothing is
baked into the collision because FNV, like Skyrim, already placed the root
body at REFR ∘ bodyT. Root translations occur only on VATS camera rigs.

<a id="fnv-weapon-flip"></a>The zeroing happens in `_convert_one_root`
BEFORE the Prn seating, not inside `wrap_root_transform`, so a seating
transform applied by `convert_prn` survives to be wrapped into the inner
NiNode. The Oblivion weapon flip itself is skipped for FO3/FNV sources
([why](#weapon-track-rename)): it briefly shipped on FNV guns and only
looked right because the weapon track was not playing.

### <a id="two-sided-welding"></a>Two-sided collision, as FNV collides it

**Code:** `cms_builder.two_sided_mesh`, `cms_builder._add_reverse_faces`

FO3's `hkPackedNiTriStripsData` (20.2.0.7) has no per-triangle normal and its
winding is random (133 of 267 horizontal road faces face down, 295 of 652 in
nv_rocks). FNV never cared: its packed shape builds every triangle with welding
type NONE and no welding info, so each one collides from both sides. Skyrim
has no such setting, so every FO3/FNV mesh-collision triangle ships twice, once
each way, with FNV's own welding values, and FO3/FNV meshes never run a winding
repair. The decomp addresses, the drop-test measurements (megatondecksupportmed
3 of 25 points falling through as shipped before, 0 after; megatoncommonhouse 5
upper-surface fall-throughs fixed) and the layout the navmesh reads are in
[two-sided collision](asset_convert_collision.md#two-sided-collision).

### <a id="static-collection-parts"></a>Static-collection parts

An SCOL hangs one fixed body per part off `HavokN` child nodes carrying
translation, rotation and scale (0.77 to 1.99 in scolparkinglotchunk03b) plus
a body transform. The engine formula is
`T_node + R_node · (s · R_body · v + t_body)`: the scale applies to the shape
only, and the GECK pre-scaled the body translation (a roadchunk03 instance at
0.91 stores 0.91 × the standalone body translation). With that formula the
union of all 14 parts matches the visual bbox within 5 units on every axis;
the Oblivion composition `R·(t·s) + T` double-scales it. Every fixed packed
part is baked into one root triangle soup, which is what the GECK did to the
render geometry, so no scaled child collision node reaches Skyrim (0 of 179
vanilla child-collision meshes carry one).

### <a id="fo3-layers"></a>Collision layers

FO3 layers 0-28 are Skyrim's own and 29+ are renumbered, but the Oblivion
table sent them through Oblivion's enum: 19 DEBRIS_SMALL (truck hulks) became
31 STAIRHELPER and 26 TRANSPARENT_SMALL (CLFenceDestroyed01, scaffold grates)
became 41 LINEOFSIGHT, a pick layer with no physical collision, so the player
walked through them. Census of 1,500 FNV world meshes: layer 1 x373, 4 x32,
3 x23, 10 x13, 13 x13, 2 x12, 19 x12, 26 x9, 5 x4, 15 x2, 6/9/14 x1.
`fo3_layer()` passes 0-28 through and renumbers 29+.

## <a id="stool-entries"></a>Sit entries an authored enter animation places

**Code:** `asset_convert/nif/furniture_travel.py` (`sit_travels`),
`asset_convert/nif/furniture_markers.py` (`marker_seats`, `_travel_seat`);
the asset stage carries the travels in its plan (`SIT_TRAVEL_KEY`), the
importer per mesh tree (`items._load_marker_seats`), so both seat consumers
use the same plugin's tree.

A plugin picks a furniture's sit-down animation through the IDLE tree: an IDLE
conditioned on `GetFurnitureMarkerID == N` (function 160) has a descendant
conditioned on `GetSitting == 2` ("getting ready to sit", function 159) whose
model is the enter animation. That animation's `Bip01` root starts at the
entry and ends on the seat, so its travel IS the entry-to-seat offset. In
FalloutNV.esm three marker ids name a .kf:

| Marker | Sit-down IDLE | Animation | Root travel (right, forward) |
|---|---|---|---|
| 15 stool | `SitDownStool` | `StoolEnter.kf` | (-18.95, 47.20) |
| 16 pod | `PodEnter` | `SitTranquilityChairEnter.kf` | (-21.40, 89.66) |
| 20 child bar | `BarEnter` | `ChildBarEnter.kf` | (0.00, 45.52) |

Chairs (11-14), beds, floor sitting and wall leaning name only the
`IdleAnims` folder: their entry animation is the engine's own, and they keep
the Oblivion walk distances. Oblivion.esm (29 marker-id idles) and Nehrim.esm
(21) use the same functions (TES4 159/160) with the parent in
`DATA.IdleParent`, and none of their getting-ready-to-sit idles names a .kf,
so no TES4 seat changes. None of the three .kf roots rotates, so the sitter
keeps facing the way it walked in.

<a id="bar-stool-keyword"></a>**Such a seat is entered from behind, so its
FURN carries `isBarStool`** (`items.furn_keywords`). Walking in and sitting
without turning is a behind entry (FNPR 0x0002). Skyrim plays a sit-down
through its IDLE tree, and the plain chair branch for a behind entry,
`EnterChairBack`, names no animation event: the player activated the stool and
nothing played. Two vanilla branches do animate a behind entry, gated by a
FURN keyword: `EnterBarStoolRoot` (`isBarStool`, `IdleStoolEnter` /
`IdleStoolEnterPlayer`) and `EnterTable` (`IsTable`). Vanilla's one bar stool,
`WoodenBarStool`, is exactly this: `isBarStool` and `FNPR 00020001`. So every
FURN with an authored-travel seat gets the keyword: in FalloutNV.esm 17 of 234
(the stools, the pod chair, the blackjack seats, and the couches and child-bar
marker carrying a marker-20 entry).

A TES4 record that leaves a sit seat open only behind gets it too. Oblivion's
`MCStool01B` enables marker 2 of `middlestool01.nif` (ref 13: walk in from
behind and sit, facing on). Once the record's restriction became NAM0
([furniture-entry-restrictions](asset_convert_nif.md#furniture-entry-restrictions)),
the player activated it from every side and never sat (run 39f, Luther
Broad's).

A bench is different: when the behind-only seat is one of several open seats
the FURN takes `IsTable` instead. Vanilla Skyrim.esm splits it exactly that
way (temp/vanilla_behind_census.py): its one single-seat behind-only sit
furniture is `WoodenBarStool` (`isBarStool`), and all 20 multi-seat
behind-only benches carry `IsTable` (CommonTableTwoBenches, NobleLongTableWindhelm,
...). Measured on Oblivion's `LCBench01BmidR` in ICImperialLegionWatchTowerN:
with `isBarStool` no behind entry seated the player; with `IsTable` both seats
the record allows did.

Only seats with a marker the record enables are open (MNAM seat bits,
`items._open_seats`): `LCBench01BmidR` enables markers 1 and 3 of
`lowerclassbench01.nif`'s three seats, so seat 0 is off, as it is in Oblivion.
A record that enables none of any seat's markers keeps every seat open.

`stool01.nif`'s single entry stands at (20.5, -41.0) facing +Y, exactly
where `StoolEnter.kf`'s root starts; the seat is (1.5, 6.2), where it ends.
The Oblivion rule (55 units straight ahead, then turn round) put it at
(20.5, 14.0), half off the 30-unit stool, facing away. Each entry's travel is
turned to its own approach, so the blackjack table's four rotated stool
entries get the same authored offset. The tree is read from the plugin's own
export, then its masters'; it needs the FO3/FNV IDLE `ANAM.Parent` the
exporter now writes ([idle-anam-data-swapped](tes4_export_falloutnv.md#idle-anam-data-swapped)).

## <a id="work-stations"></a>Wall leans and work stations stand on their entry

**Code:** `asset_convert/nif/furniture_markers.py` (`LEAN_REF`, `STATION_REF`,
`_seat_kind`), the seat's `anim` written by `nif_converter._convert_furniture_markers`
and `items.furn_markers` (FNPR), `items.COUNTER_LEAN_KEYWORDS`. Ported from
ThyMrMan's fork (commit `363c2af3`).

FO3/FNV number furniture markers their own way; the idles that pick on
`GetFurnitureMarkerID` say what each is: 1-6 beds, 11-14 chair sides, 15 stool,
16 pod, 17 floor sit, 18 restrained sit, **19 wall lean**, 20 child bar, **22
work station**. Oblivion's NIFs use only 1-4 and 11-14, so no TES4 seat changes.
Read as chair entries, 19 and 22 put a seat 55 units ahead at chair height: Butch
sat inside the wall in Vault 101 (`wallmarker.nif`), and Moira sat at her
workbench in Craterside Supply (`workbenchmarker.nif`, picked by her sandbox
`MegMoiraOfferServices8x12`). Neither id has an authored enter animation
([stool-entries](#stool-entries)); `wallmarker.nif`, `workbenchmarker.nif` and
`barkeep.nif` each hold one entry at the origin, where the actor stands.

| FO3/FNV id | Skyrim seat | Vanilla model it copies |
|---|---|---|
| 19 wall lean | on the entry, floor height, FNPR type 4 (lean), front entry | `WallLeanMarker`: marker at the origin, z 0, type 4, front, `FNPR 00010004` |
| 22 work station | on the entry, z 32, type 1 (sit), behind entry, keywords FurnitureSpecial, FurnitureCounterLeanMarker, RaceToScale | `CounterLeanMarker`: marker at z 32, type 1, behind, `FNPR 00020001`, those 3 keywords |

A work station's sitter faces the marker's own orientation (heading offset 0),
as the FO3 stool's does; a wall-lean marker points AT the wall, so the leaner
turns round (+π, the default offset). Measured on the headless instance: with
offset 0 on both, Moriarty leaned on his balcony rail correctly (`CounterLean`,
`MegMoriartyBalcony8x2`), but Butch (`CG03ButchLeanMarker`, Vault 101) leaned
face-first into the wall; with +π his back is to it. Fallout 3 meshes with id 19: `wallmarker.nif`,
`benchsuburban02clean.nif`, `furnituremarker19.nif`; with id 22: 13, among them
`barkeep.nif` (`CounterLean`), `workbenchmarker.nif`, `blackboardmarker.nif`,
`anvil01.nif`, `microscope01.nif`, `pushupsmarker.nif`, `cookingstove.nif`.
New Vegas adds the Pitt welding markers (19) and 20 meshes with 22. Skyrim has
no per-station idles, so every work station becomes the counter lean.

## <a id="gun-set-of-a-dlc"></a>A DLC's gun set holds its masters' guns

**Code:** `asset_convert/havok/gun_masters_falloutnv.py`

The runtime plays one plugin's gun set, the one with the highest [claim](../reference/tes_runtime_fragments.md#claims).
Each plugin built its set from its own guns and its own archives, which for a DLC hold only what it adds: Dead
Money ships 33 of the 636 third-person clips, `patch_master` found no draw clip for a class and the creature
stage failed (`KeyError: None`). Had it not, its claim would have tied with New Vegas's and both graphs applied.

- **The guns** are the masters' and the plugin's, and so are the clip files, the later plugin's winning.
- **The clips** a master converted stay in the master: the set names them. Only a clip built from a file no
  master holds is written (`split_plan`); the manifest's `converted` lists those.
- **The claim** is the game's plus 1000 for each step down the chain of masters, plus the plugin name's CRC below
  1000, so two mods beside each other never tie. Fallout 3's base is far below New Vegas's, DLCs included.
- **New Vegas's DLCs do not master each other**, so an official plugin's set also holds the official plugins before
  it (`core/official_plugins.py`) that are exported, and ships their clips itself.

Clips the guns need beyond the plugins before them, third person (TTW, 2026-12-27): Dead Money 12, Honest Hearts
4, Lonesome Road 18, Fallout 3 36, Point Lookout 4, Zeta 8, `TaleOfTwoWastelands.esm` 18; the others none.

## <a id="gun-graph"></a>Guns are hand type 13, not crossbows

**Code:** `asset_convert/havok/gun_anim_falloutnv.py`,
`gun_graph_falloutnv.py`, `gun_patch_falloutnv.py`, `humanoid_graph.py`,
`tes5_import/record_types/equipment_falloutnv.py` (`gun_profile`).

Skyrim's `GetHandAnimType` (Address Library id 14220) answers an anim type per
equipped form, topping out at 12 for a crossbow. A gun is given a **new type,
13**: FalloutRuntime patches every call site of that function and of the one
routine that writes the value into a graph
(`BShkbAnimationGraph::SetVariableInt`, id 63609), so a WEAP listed in
`<plugin>.guns.json` answers 13 and the write of `iRightHandType = 13` is
followed by `iGunClass`, `iGunReload`, `iGunAttack`, `iGunClipSize` and
`iGunAuto` from the same sidecar. Nothing plays a crossbow animation.

The SSE humanoid graphs are patched in place through `external/hkxconv`
(decompile to XML, edit, recompile). `1hm_behavior` gains a
`TES4Gun_AttackState` entered on `crossbowAttackStart if iRightHandType == 13`
ahead of the vanilla transition — that event is the only shot trigger the
engine sends for a ranged weapon, so it is reused as the entry signal rather
than as an animation choice.

### <a id="attack-event-idle-tree"></a>Where `crossbowAttackStart` comes from

The executable never references the `bowAttackStart` /
`crossbowAttackStart` literals except to *recognize* them (one compare each
in the attack-state receiver `ActorMediator` calls, id 39004); no RACE `ATKE`
and no animationsetdata attack block names them either (0 of 87k RACE lines,
0 of 74k set lines). The sender is the **IDLE tree**: an attack press runs
`PlayerControls` → BGSAction `ActionRightAttack` → `TESActionData` →
`ActorMediator::Process`, which finds the action's root IDLE, walks its
children evaluating their CTDAs, and sends the winner's `ENAM` string.
Skyrim.esm `BowAttack` (0005177C) is `GetEquippedItemType == 7`; Dawnguard's
crossbow idle is `== 12`; the fallthrough child is `attackStart`, the melee
attack. `GetEquippedItemType` (condition function 597, id 21677) calls
`GetHandAnimType`, so a hook that answers 13 there fails the crossbow idle
and the gun plays the melee attack with no `arrowRelease` and no ammo spent.
The hook therefore answers the vanilla type (12) to that function and to the
Papyrus `GetEquippedItemType` native (id 54685), and 13 to the graph writer
and the animation-set selectors only.

### <a id="turn-clips-are-overlays"></a>Turn clips are lower-body overlays

FNV composes a stance by per-block priority, not by whole clips. Measured
on the male rig: `mtidle` is priority 10 on every bone; `1hpaimdown` is 25
on the root/pelvis/legs, 30 on the spine and head, 35 on the arms;
`1hpturnright` has only 15 blocks (Bip01, NonAccum, pelvis, both legs, the
four twist bones) at 30; `1hpforward` is 30/31 on the body and 35 on the
arms. So standing still the AIM clip wins the whole body over the base idle
and turning overlays the legs on it. Played alone, a turn clip leaves 44
bones at the skeleton rest, a
T-pose; `ready_machine` now blends the turn clip's lower body under the aim
pose with the vanilla crossbow bone-weight arrays. `1hpaim.kf` (the level
pitch) is not in the FalloutNV BSAs; the level pose is the fire clip's
first frame ([why not the down/up midpoint](#level-aim-from-the-fire-clip)).

The jump, sprint, shout and horse selectors key on `iRightHandEquipped` /
`iLeftHandEquipped`, which the engine fills from the same hand-type routine
(id 38821) while the weapon is drawn, so they are in `HAND_TYPE_VARS` and
get a type-13 entry like the `iRightHandType` slots.

### <a id="classes-without-gaits"></a>Fallout 3's rifles have no walk clips of their own

New Vegas authors walk and run clips for every gun class in both views
(`_male/locomotion/2hrforward.kf` and so on). Fallout 3 does only in first
person. In third person its `_male/locomotion/` holds walk clips for `1hp` and
the melee classes, and the `mt*` set in `male/` and `female/`, but nothing for
`2hr`, `2ha`, `2hh` or `2hl`. Their `2hraim` and similar clips are the upper
body; the legs come from the shared `mt` walk, composed by priority as in
[turn clips](#turn-clips-are-overlays).

`loco_machine` assumed at least one direction clip and indexed an empty list,
which crashed the Fallout 3 creatures stage (`IndexError` in `loco_machine`)
before any gun graph was written. A class with no gait (`has_gait`) now returns
None, and `class_selector` gives it the vanilla slot's generator
(`HumanoidGraph.vanilla_slot`): the crossbow's direction blend in
`1hm_locomotion`, and the vanilla sprint for `sprint_selector`. `moving_gen`
then always blends that class' aim pose over the vanilla legs, as Fallout 3
layers its aim clip over `mt`. Ported from the ThyMrMan fork (commit
`3f8d112ce`), which found it in its Fallout 3 play-test.

### <a id="accum-root-identity"></a>The accum root plays as identity; NonAccum carries the 90°

**Code:** `clip_retarget.py` `_source_locals`/`retarget_clip`,
`kf_decode.py` `split_root_motion` / `ACCUM_ROOT_BONES`,
`hkx_anim.py` `_drop_unanimated_root`.

Every FNV human clip follows the exporter convention in
[asset_convert_animation.md](asset_convert_animation.md#animated-object-behaviour-graphs):
the sequence's accum root `Bip01` is absent or an identity track, and
`Bip01 NonAccum` carries the body's real transform. Census of the 94 `_male`
gun and locomotion clips: 84 have no `Bip01` track, 10 an identity one, and
all 94 author NonAccum at 83–90° yaw (the skeleton's `Bip01` rest is the
same 90°). The engine applies the identity to `Bip01`, so NonAccum's 90° is
the whole facing.

The retarget did neither. `_source_locals` posed a track-less root at the
NIF rest (90°), and `split_root_motion` flattened NonAccum's rotation to
identity whenever it held translation motion (`mtidle` breathes). The two
errors cancelled on `mtidle`, and `1hpforward` authors a `Bip01` track (so
only the NIF rest was skipped, 87.5° kept on NonAccum), but a static clip
such as `1hpaimdown` got both: 90° + 90°, the drawn pistol stood facing
90° left and turned straight the moment locomotion played. Measured
frame-0 pelvis forward axis: aimdown (-1, 0, 0), mtidle and forward
(0, 1, 0).

Now the source root is always identity, `split_root_motion` flattens the
winner to its authored first sample (NonAccum keeps its heading), and the
root is never mapped, so `NPC Root [Root]` stays at rest and
`NPC COM [COM ]` carries the yaw, as vanilla clips do. `1hpforward` had
been writing `NPC Root` at -90° with COM at +87.5° to compensate.

**Creatures obey the same contract, and it is the whole floating/facing
story.** Census over every creature skeleton with an idle KF (FalloutNV 39
of 42, Oblivion 32 of 44, Morrowind_ob 40 of 64, Nehrim ~45 of 70): the
KF's frame-0 `Bip01 NonAccum` rotation IS the NIF's `Bip01` bind rotation
(super mutant yaw 90°, centaur the (0.5,-0.5,-0.5,-0.5) axis permutation),
and its translation is the same pose (smspinebreaker NIF Z 88.13 vs KF
79.47, deathclaw 105.23 vs 96.23). The NIF stores the biped's world pose on
`Bip01` with NonAccum at identity; the KF stores it on NonAccum. The engine
plays it ONCE — the accum root is engine-owned — or every actor would stand
at double height. Two symmetrical failures came from breaking that:

| track 0 | track 1 | in-game |
|---|---|---|
| skeleton rest pose (old fallback) | authored | floats at 2× height; both-90° attacks face 180° |
| identity | flattened to identity | every super mutant 90° right; centaur on its back |
| identity | authored first sample | correct (user-verified, FNV) |

So `_drop_unanimated_root` writes bone 0 as identity when the clip has no
`Bip01` track, `ACCUM_ROOT_BONES` tracks are zeroed after motion extraction
(a static authored `Bip01` such as ashvampire `idle.kf`'s 54.2°/Z 85.17 is
a copy of the bind pose, not a pose), and NonAccum's authored frame 0 is
kept. The user's 386 hand-corrected FNV clips compose to the same pose as
ours in 365; the 21 others are their unfixed alien/mirelurk/Liberty Prime
double-heading attacks and the centaur/sentrybot, where their track 0 still
rotated NonAccum's height out of Z.

### <a id="jump-and-sprint"></a>Jump and sprint hold the gun

**Code:** `gun_moves_falloutnv.py`, `gun_patch_falloutnv.py`
(`patch_master`, `patch_sprint`).

The six `Jump*_MSG` selectors in `0_master` and the two `Sprint*Side`
selectors in `sprintbehavior` key on `iRightHandEquipped`, so a drawn gun
used to jump and sprint as the cloned crossbow entry. Vanilla's crossbow
jump is the model: a `BSBoneSwitchGenerator` whose default is the plain
`MT_Jump_Behavior` and whose one overlay plays `CrossBow_IdleHeld` on the
`RightHandAndQuiver` character property (a bone-weight array in the
character file). The gun entry copies that shape with the class' aim pose
on the `Arms` property, which the character file defines as both arms,
both hands, their fingers and the `Weapon` node, so a rifle keeps both
hands on the gun. FNV has no jump-start clip (only `jumploop`/`jumpland`)
and no sprint at all, so the overlay is the whole answer for the jump
selectors, and sprint plays the class' `fastforward` run clip in both side
selectors (the blend of two copies is the clip itself).

### <a id="sneak-layers"></a>Sneak is a layer under the gun clips

**Code:** `gun_anim_falloutnv.py` (`compose_layer`, `_sneak_plan`), `clip_retarget.lay_over` (`blend_ties`),
`gun_graph_falloutnv.py` (`loco_machine` with the `sneak` prefix, the attack and draw sneak switches),
`gun_patch_falloutnv.py` (`patch_locomotion`).

FNV composes a sneaking stance from layers by block priority. Third person ships a sneak set per class
(`sneak1hpaim` is a full-body crouch, `Bip01 NonAccum` at Z 24.9 against 64.4 standing), but its sneak walk is
`sneakmt<direction>` (every block priority 30) under the class's sneak aim (legs 25, spine 30, right arm and head
35); only `2hh` ships its own `sneak2hh<direction>`. First person ships no sneak gun clips at all: `sneakmtidle` and
`sneakmt<direction>` drive `Bip01 NonAccum` 40 units down at priority 28, over the aim clip's 25, and every
first-person bone (camera included) hangs under NonAccum. Equal top priorities share the weight evenly
(`NiBlendInterpolator::ComputeNormalizedWeights` in the FNV decomp), so a tie is a half-and-half mix.

The converter bakes the same layers: a class without its own sneak walk gets `sneak<class><direction>` from
`sneakmt<direction>` with the class's sneak (else standing) aim laid over it, and a class with no sneak set of its
own (all of first person) gets `sneak<stem>` for its aim, attack, reload and draw clips with `sneakmtidle` laid
under them. The first-person retarget keeps the drop: translated bones follow the source's world offset from the
anchor's rest. Before, the gun's sneak walk was the crossbow's (`SneakWeap_DirectionMSG` in `1hm_locomotion` had no
gun entry) and the first-person view never lowered.

A translated bone is placed at its own rest world position plus that offset (`clip_retarget._pose_frame`), never on
top of a moved parent. Skyrim's first-person `NPC COM` hangs under `NPC LookNode`, and both are translated, so the
parent-relative form counted the 40-unit sneak drop twice: the body fell 80 while the camera fell 40, and the arm
IK could not reach the hands back. The hand landed 4 units low for `1hp` and 8 for `2hr`. The rifle's hand is only
~13 units ahead of the camera, so 8 units pushed it out of view. In FNV's own rig the sneak clips keep the hands where
the standing aim has them relative to the camera, and now the converted clips do too. Third person (`COM` under
`Root` alone) and Morrowind (no `LookNode` mapping) are unchanged; a retargeted third-person clip is byte-identical.

An attack, reload or draw switches stance mid-clip, in step (`sneak_switch_gen(sync=True)`: vanilla's
`DefaultSyncBlendTransition`, `FLAG_SYNC` with `duration` bound to `blendDefault`, which vanilla's own SneakStart/
SneakStop switches use). It used to play out in the stance it began in, but the body blend's lower half (the
`AttackStand` pose) already followed the stance while the fire/reload half owns the camera. Standing up
mid-reload put `LookNode` at 120.5 and `Camera1st` at 80.5 for the rest of the reload (measured on the test
instance, `Reloadjsneak` over `AttackStand_Stand`), and the arms rose above the view. FNV plays the reload on as
the sneak layer leaves, which the synced switch reproduces.

Turns are part of the stance too. First person ships no class turn clips, only `mtturnleft`/`mtturnright`
(`Bip01 NonAccum` at priority 1, `Bip01 Translate`/`Rotate` at 31), so a class on `mt` stand-ins (every two-handed
gun) turns with `mtturn<side>` filled with its aim. The turn is the lower body of the ready machine's body blend, and
the crossbow's lower-body weights own `LookNode` and the camera, so turning in place while sneaking put the rig back
at standing height (`LookNode` and `Camera1st` 120.5, read in a live game in `TES4Gun_2hr_Turnleft` with
`iIsInSneak` 1) under the crouched aim. The gun pops up for as long as the turn plays, which mouse-look during
back-and-forth movement triggers often. In FNV `sneakmtidle`'s NonAccum (28) outranks the turn's (1), so the crouch
holds. The converter bakes `sneak<class>turn<side>` like the other stance clips (`turnleft`/`turnright` are in
`SNEAK_STANCE_ACTIONS`), and the ready machine's sneak switch plays it. That adds 14 first-person clips per game with
`LookNode` at 80.5, like the sneak aim. Third person already had them from `sneakmtturn<side>`. `1hp` has its own
first-person run, so it gets no stand-in turn; it turns in its idle pose, which already switches to sneak.

A pose-only clip (a level aim or loop synthesized from another clip's first frame, `clip_retarget.first_frame_pose`)
keeps each track's block priority. It used to drop them all to 0, so laying `sneakmtidle` under it handed the arms
to the sneak layer's unarmed crouch (priority 20) over the aim's 45: the hand sat 52.5 units below the camera in
FNV's first-person `sneak2hrattackloop`/`is` (the turrets' and sentry bot's loop) and in FO3's `sneak2haaimis` and
`sneak2haattackloopis`, so the assault rifle vanished when aiming down sights while sneaking. Those six clips now
match their standing versions (`2hr` hand at z -9.8). Every other pose clip in both games is byte-identical.

### <a id="rotation-precision"></a>Gun clips keep 48-bit rotations

**Code:** `hkx_anim.write_clip_hkx` (`rot_quant`), `gun_anim_falloutnv.convert_one`.

A gun held still in first person shook visibly. FNV's `2hraim` is steady (the weapon's turn against `Camera1st` is
0.0000° frame to frame), and so is our retarget before it is written. The jitter came from the writer: Havok's
spline compression at THREECOMP40, vanilla's default (12 bits per quaternion component), rounds every bone of the
arm chain on its own each frame. The written clip's weapon then zigzags about ±0.04° (mean 0.0376°, max 0.0958° per
frame), and in game the gun's pitch and yaw hopped by ~0.06° every frame or two. The gun is long and close to the
camera, so that reads as a fast shake. The gun clips are written at THREECOMP48 (15 bits): 0.0052° mean, 0.0104°
max per frame, 10% larger files (`2hraim` 18,720 → 20,560 bytes). Creature clips keep THREECOMP40.

### <a id="hand-follow"></a>First-person hand follow

**Code:** `gun_patch_falloutnv._hand_follow`, `tes_runtime/legacy/gun_pitch.cpp`.

Skyrim turns the first-person arms by `PitchOffset`, which the engine keeps at `f1stPitchOffsetTarget` (0.75) of the
look pitch: measured 45.4° at a 60° look. New Vegas (`PlayerCharacter::UpdateArmRotation`) follows by
`fFirstPersonHandFollowMult` (0.85, through `acos(cos²θ)`), and fully while an equip, unequip, attack or reload
group plays or in iron sights, chasing the target in `fFirstPersonHandChaseSecondsAttack` (0.05 s) up and
`fFirstPersonHandChaseSeconds` (2 s) back. The first-person 0_master gets a modifier list beside vanilla's look
twist, on while the DLL sets `bTES4GunHandFollow`: one twist undoes vanilla's (same angle, reversed axis), one turns
the look node by `fTES4GunHandPitch`, New Vegas's arm angle the DLL computes each frame.

### <a id="authored-blends"></a>Crossfades take each clip's authored blend

**Code:** `gun_anim_falloutnv._blend_times`, `GunGraphBuilder.crossfade`.

A New Vegas clip keys its crossfade in frames: `Blend: n` both ways, `BlendIn: n` and `BlendOut: n` one way (walk
and run clips `Blend: 9`, the hip aim `Blend:3`, the iron-sight aim `Blend:6`, attacks `BlendIn:1`). On a sequence
change (`Animation` play path in the decomp) the crossfade lasts the larger of the old clip's `max(Blend, BlendOut)`
and the new one's `max(Blend, BlendIn)`, over 30 (the constant at 0x0101db88), divided by `fAnimationMult` (1.0);
with neither keyed it is `fAnimationDefaultBlend`, 0.2 s (read from FalloutNV.exe at 0x0101df44; no shipped ini
sets it). The manifest keeps each clip's `blend` seconds (`in`, `out`, None when unkeyed).

### <a id="direction-crossfade"></a>Direction changes crossfade

**Code:** `gun_graph_falloutnv.direction_machine`.

Skyrim's `Direction` steps in eighths on a key change and its cyclic direction blend follows in one frame
([no ease](asset_convert_animation.md#cyclic-blend-no-ease)): a 10mm strafe left to right turned the gun 0.9° in one
30 ms sample. New Vegas crossfades movement groups. The gaits are one state per eighth of `Direction`, each a
fixed-direction blend on clips of its own; an expression assigns the band (`iTES4GunDirBand`, also the machine's
start state) and raises `TES4GunDir<k>` as `Direction` enters band k, and the wildcard transition crossfades,
synced, for the gait clips' authored blend (0.3 s).

### <a id="sprint-clips"></a>Generated sprint clips

**Code:** `gun_sprint_falloutnv.py`, `gun_moves_falloutnv._run_clip`.

FNV has no sprint, so each class's `<class>sprint` is generated from its run clip (`<class>fastforward`, or the
first-person `mt` stand-in): the spine's swing about its mean pose times `SWAY_GAIN`, and `Bip01 Neck`, which both
clavicles hang from, turned `LOWER_DEGREES` down about the line between the clavicles with `Bip01 Neck1` (the head)
kept in place, so both hands stay on the gun while it drops. In first person the spine has no motion (FNV's
`1hpfastforward` keys only `Bip01`, `Camera1st`, and `Bip01 Translate` at 0.55/0.4 units), so the sway there is
`Bip01 Translate`'s bob times `BOB_GAIN`.

The amounts come from vanilla Skyrim's crossbow, the closest gun. From `CrossBow_RunForward` to
`CrossbowSprintForward`, the first-person hand moves only 0.8 units down relative to the camera (4.4 in third person)
and turns about 22°, and its sway grows from (2.6, 1.1, 0.7) to (2.1, 2.5, 3.3). A 30° turn lowered our first-person
hand 9 units, too low. At 10° it drops 3.5 units and sways (2.2, 0, 2.0).

Only the one-handed classes ship a first-person run (`1hpfastforward`, `1hmfastforward`). The others run on
`mtfastforward`, which keys `Bip01` and NonAccum alone, so their hand never moves against the camera (range 0) and
there is no bob to amplify. A run without a `Bip01 Translate` track borrows the bob of the first gun class with its
own run (`_sprint_plan`'s `bob`, applied in `_amplify_bob` by phase about the clip's own pose). The `2hr` sprint now
sways (2.2, 0, 1.6). Third person has no `Bip01 Translate` and ignores the donor.

## <a id="gun-pair"></a>A pistol in each hand

**Code:** `asset_convert/havok/gun_pair_falloutnv.py`

Neither Fallout holds two guns, so no clip of either shows it; every clip is composed from the one-handed pistol set.
- **Mirror:** Skyrim's humanoid skeletons are exact mirror images, left and right. The left arm takes the right
  arm's model-space rotations reflected across the body's middle plane, so the left barrel points where the right
  one does. The left gun hangs on `Shield`; its model is not mirrored, so its own side axis is flipped back.
- **Torso (third person):** FNV's one-handed stance turns the right shoulder forward. Each spine bone goes halfway to
  its own mirror image, which squares the shoulders; the head keeps its model-space rotation. In first
  person the torso is not drawn, so it stays, and the left clavicle is placed at the mirror image about the look node.
- <a id="pair-arms"></a>**Arms (third person):** the clavicle turns with the squared chest, then the whole arm swings
  about the shoulder until the barrel of `1hpaim` points straight ahead (`PairComposer._face_arm`). While the arms kept
  the stance's rotations, both barrels turned in 15 degrees and nearly met, and the shoulders stood 18 units apart
  instead of the single pistol's 26.5, which pushed the elbows out around the chest. Now 26.2, barrels parallel.
- **Classes:** `2gr`, `2gl` and `2gb` (right gun fires, left gun fires, both) follow the single classes in
  `GUN_CLASSES`. Only the shots differ; `2gl` and `2gb` borrow every other clip from `2gr` (`GunClips.find`).
- **Reload:** both guns are lowered (`1hpunequip`) and brought back (`1hpequip`), stretched to the length of
  `1hpreloada`; each clip plays only while the gun is on the hand (its `prn:` key moves it to or from the hip) with its sounds. No hand is free for a magazine, so no authored reload can play.
- <a id="pair-lines"></a>**Few registrations:** the engine reads a project's line count in
  `animationdatasinglefile.txt` into 16 bits (`movzx esi, ax`, 0x536ff0 on 1.6.1170). Eight shots for each of the
  three pair classes took the human project past 65,535 lines; the count wrapped and the game died at startup in
  `atof(NULL)`. So a pair plays one shot clip and one loop (`PAIR_ATTACKS`), `2gl` and `2gb` share the `2gr`
  generator for all but the shots, the events only our graph and runtime know (`TES4Gun...`, a clip's part event) are
  not registered, since the engine looks up its own names only, and CreatureRuntime logs each project's count and refuses an append that would
  not fit.
- **Left out:** iron sights (two guns share no line of sight) and jams.

### <a id="stale-slot-13"></a>Vanilla already has a state 13

`1HM_Readied_BehaviorGraph` (in `1hm_behavior` and its first-person copy)
ships a leftover `State00` at stateId 13 holding
`CrossBow_Standing_Locomotion_Behavior`, which no vanilla type reaches.
`extend_type_slots` used to skip a machine that already had the new id, so
the gun ready machine was never installed and a drawn gun stood in the
vanilla crossbow locomotion. A pre-existing entry at the new type is now
overwritten; the census over all 24 humanoid graphs found only these two. Per class the
state runs fire (A/B alternation for automatics) → reload once the WEAP's clip
size is spent → done, over a standing/moving lower body.

The shot is FalloutRuntime's: each clip carries one `TES4GunShot` trigger at
the FNV `Hit` text key and the DLL fires the gun on it
([the shot](tes_runtime_guns.md#the-shot)); the bow event trio it used to
raise went through the engine's attack state machine, one cycle per shot,
which is why nothing fired at a gun's rate
([why not the crossbow](tes_runtime_guns.md#why-not-the-crossbow)).
`reloadStart`/`reloadStop`/`bowEnd` do not exist in the executable and
are graph-internal here. Shots are counted by idempotent per-frame
`hkbEvaluateExpressionModifier` assignments rather than by an event, so a
dropped frame cannot desync the count.

<a id="fire-rate"></a>**Fire rate is FNV's own rule: the attack clip plays
at the gun's `AnimAttackMult` and the next shot is accepted at its `a:`
key.** Measured on the 9mm: `DNAM.AnimAttackMult` 1.25, `1hpattack3` next
key `a:3` at 0.400 s, and the record's `ShotsPerSec` is 3.125 =
1.25 / 0.4. Before this a shot cost the whole clip plus two 0.3 s root
blends, about a second per trigger pull. Now the fire clips bind
`playbackSpeed` to `weaponSpeedMult`, the engine variable the vanilla
`CrossBow_Release` clip binds, filled from the WEAP's DNAM speed, which a
FNV gun imports as its `AnimAttackMult`; the fire clip triggers
`AttackWinStart` and `attackStop` at the `a:` key and `AttackWinEnd` at its
end, exactly the vanilla release clip's trio; the fire states take
`crossbowAttackStart` to the other fire state under that initiate window
(`FLAG_USE_INITIATE_INTERVAL` on events 30/31, as vanilla); and the root
leaves the gun attack state on the graph-internal `TES4GunAttackEnd` from
Done instead of on `attackStop`, so an early `attackStop` no longer cuts
the clip. A clip with no `a:` key opens the window at its last frame.

<a id="automatic-fire-rate"></a>**An automatic fires once per loop, so the
loop plays at rate × loop duration.** The 9mm SMG (`AttackAnim` 74,
`attackloop`) has `FireRate` = `ShotsPerSec` = 11 and `AnimAttackMult`
1.0, and `2haattackloop` is 0.167 s with no fire key and no `a:` key: at
`weaponSpeedMult` = 1.0 that is six loops, so six shots, per second at
best, and in game it fired far slower than that. A gun flagged automatic
(`DNAM.Flags1` bit 1) now imports its `ShotsPerSec` (else `FireRate`) as
the WEAP speed instead of `AnimAttackMult`, and each class' fire states
carry a per-frame `fGunLoopSpeed = weaponSpeedMult * <loop duration>`
assignment (a REAL graph variable, initial 1.0) that the `attackloop`
clips bind `playbackSpeed` to, so the SMG's loop runs at 1.83× and its
trigger trio fires 11 times a second. Non-loop attacks keep the
`weaponSpeedMult` binding. Whether the engine's crossbow release path
keeps up at that rate is measured in game, not assumed.

<a id="spin-attacks"></a>**A spin attack spins up, loops while held, and stops on release.** The flamer
(`AttackAnim` 86, `attackspin2`) and the minigun (80, `attackspin`) are automatic, but their attack clip is a
spin-up: `2hhattackspin2` keys `Fire` at 0.167 s and `Loop` at 1.0 s of 1.333, `2hhattackspin` `Fire` at
0.967 and `Loop` at 1.633 of 2.5 (both views also key `start` and `end`; sequence type 9 reads them as actions
0-3, decomp `tesanimgroup.cpp` ~936). The class ships a separate 0.2 s `2hhattackloop` with no keys that no
spin gun names. A spin attack whose clip has a `Loop` key and whose class has a loop clip is a small machine
(`_spin_gen`), three states:

- **SpinUp:** the spin clip cropped to `Fire`, no shot. At `Fire` (`TES4GunSpinFire`) it goes to Held while
  the trigger is held and the magazine lasts (`SPIN_HELD`), else to Stop.
- **Held:** see [the held phase](#spin-held-phase); leaves for Stop at the end of a pass (`TES4GunSpinPass`)
  once `SPIN_HELD` fails.
- **Stop:** the aim pose, entered on the clip's own blend (else `fAnimationDefaultBlend`), raising the next
  pull's window and `TES4GunFireEnd`.

The spin clips play at authored speed, not `weaponSpeedMult`: an automatic's WEAP speed is its shots per second
(`gun_speed`), so once the heavy guns converted as guns the flamer's one-second spin-up ran in an eighth of one.
Every automatic spin gun in both games authors `AnimAttackMult` 1.0. A clip generator's triggers count from its
crop's start, so every trigger time in the machine is crop-local (written in whole-clip seconds they fired
together on the last frame, and a minigun stopped firing for the rest of a session).

<a id="spin-held-phase"></a>**The held phase loops the spin clip, not the class' loop clip.** Fallout never plays
`attackloop` for a spin gun: sequence type 9 rewinds the spin clip by `Loop` âˆ’ `Fire` each time it passes `Loop`
while sustained fire holds (decomp `animation.cpp` 5964-5982), and shots come from a timer at
1/(`FireRate` Ã— mult) (`AutoFireProcess::UpdateAutoFire` @fnv 0x00929df0), not from the clip. The converter played
`2hhattackloop` while held, which has no camera track, so the minigun's first-person view rattled only during
one `Fire`â†’`Loop` pass (`2hhattackspin` keys `Camera1st` Â±3.75 units fore-aft every frame of it) and then sat
still. Held is now a blend (`timer_blend`) of the spin clip cropped to `Fire`â†’`Loop` and looping (body, camera)
over the shot timer: the loop clip looping at `fGunLoopSpeed`, one shot per pass, swapped on a mid-pass check
for the same clip without the shot once `SPIN_HELD` fails (`_shot_timer`), weighted on no bone (an all-zero
`hkbBoneWeightArray`), so the rate is the gun's from the first shot. The timer loops rather than alternating two
single-play states: each state switch cost a frame, so the minigun's 0.05 s pass took 4 frames at 60/s and it
fired 62 rounds in a 5 s hold against New Vegas's 80 (now 82-83; the check lets at most one round follow the
release). On release the spin finishes its pass; a press inside that pass resumes fire with no new spin-up. Measured on headless New Vegas (`fallout_instance`; `Camera1st` is the global at 0x11E07D0, which
`PlayerCharacter::UpdateCamera` @fnv 0x0094ae40 copies into the view): the rattle runs from 1.0 s until 0.67 s
after the release of a 5 s hold (`temp/fo3_minigun_shake/proof/`).

<a id="spin-release"></a>**A release fires nothing more, and the spin stops at the next key.** Measured on
headless New Vegas and Fallout 3 (two trials each, the barrel `##MinigunBarrel`'s rotation read every frame):
a press released before `Fire` (0.3, 0.6, 0.9 s) fires no round, the spin-up runs on to `Fire` and the barrel
stops about 0.15 s later; one released after `Fire` (1.2 s) fires only while held (4 rounds at 20/s) and the
pass runs on to `Loop` before the barrel stops; a 3 s hold the same. Neither game plays the clip's `Loop`â†’end,
and the barrel ends at rest (0Â°). The converter fired the spin-up's shots whatever the release (5 rounds per
press) and played `Loop`â†’end on release (the barrel slowing for 1.4 s). The gun's own parts follow the machine:
the spin clip's whole part sequence spins up, `<event>_loop` (`Fire`â†’`Loop`, looping) is raised just before
`Fire`, and Stop raises `<event>_stop`, the clip's first, resting frame clamped (`gun_parts_falloutnv._spin_phases`).
The Gatling laser (`attackloop`, 74) is no spin gun: both games fire it from the first frame of a press
(1, 5, 11, 19 cells for 0.1-1.0 s presses in Fallout 3; 2, 8, 17, 29 in New Vegas). Proof:
`temp/fo3_minigun_tap/proof/`.

<a id="reload-on-the-window"></a>**The empty-magazine check sits on the
re-attack window too.** The reload transition was only on
`TES4GunFireEnd`, but a held or spammed trigger takes the
`crossbowAttackStart` window transition to the other fire state at the
`a:` key, before the clip ends, so the magazine count ran past the clip
size until the player stopped firing. The window now carries a second
`crossbowAttackStart` transition to Reload at higher priority, without
`FLAG_DISABLE_CONDITION`, conditioned on `RELOAD_COND`.

<a id="fire-transitions-are-instant"></a>**The fire machine's transitions
carry no blend effect, and the graph no longer counts shots.** Two builds
counted the magazine inside the graph with per-frame
hkbEvaluateExpressionModifier assignments (`iGunShots = iGunBaseB + 1`,
re-based by Done and Reload). Under the shared 0.3 s crossfade FireA and
Done were both active for ~18 frames and every frame counted a shot ("two
shots then reload"); with instant transitions (`instant=True`, a null
transition) the count still ran past a 13-round clip after one shot, a
reload clip playing straight after the fire clip's `TES4GunFireEnd`.
FalloutRuntime already counts shots for the HUD, so it now writes
`iGunShots` into every graph of the actor on each shot and resets it on
`TES4GunReloadEnd` (`SetActorGraphInt`); the fire states carry only the
automatic's loop-speed assignment. The transitions stay instant since the
fire clips end at the aim pose.

Every other humanoid graph (bash, block, sprint, stagger, magic, mounted,
first person) has its type-12 slots cloned to 13, so no graph is short an
entry; vanilla ships 12-entry left-hand selectors against 13 types and the
engine clamps. Iron-sight variants are skipped — no zoom variable exists in
the graphs to blend them — and first person keeps the cloned crossbow entries,
since no FNV first-person clips are converted.

## <a id="creature-guns"></a>Creature guns: a shot clip per gun class

**Code:** `hkx_behavior_falloutnv.claim_gun_clips`, `behavior_gun_falloutnv.build_gun`.

A FO3/FNV creature plays the attack set of its equipped weapon's animation type, so its clip names carry the
class: Liberty Prime `1hpattackright` (the laser) and `1gtattackthrow` (the bomb), the protectron
`specialanims/1hpattackright` (hand laser) and `2hlattackright` (head laser). The creature graph used to claim
every `*attack*` clip as a melee swing (weaponSwing / preHitFrame / HitFrame at RNAM reach), and `specialanims/`
was never read, so no FO3 gun creature fired a round: the converted protectron punched with the unarmed form, and
Prime, whose race reach is 32, never reached a target (fo3 m11_8). Census of the FO3 creature graphs before the
fix: eyebot, mistergutsy, protectron, robobrain, sentrybot, sentryturret, minisentryturret and libertyprime carried
HitFrame only.

Melee clips a rig keeps only in `specialanims/` are read too (`add_special_melee`, 2026-12-22). One rig in each game
does, Mister Handy / Mister Gutsy: `1hmattackleft_chop`, `right_chop`, `right_stab` and `right_uppercut` are its
buzzsaw. Without them `CrMisterHandyNV` and REPCONN's eyebots stood beside the player with the saw out and never hit.

Now the `<class>attack*` clips of the shot classes (`1hp`, `2hr`, `2ha`, `2hh`, `2hl`) leave the melee set. Each
class keeps one shot clip (its `attackright`, else its first), and the graph's `GunFireState`, entered on the
`TES4GunFire` that FalloutRuntime sends a gun holder for the AI's or the player's attack press
([own the click](../commentary/tes_runtime_guns.md#own-the-click)), selects the clip by `iGunClass` (the runtime
writes it on every graph of the actor) and raises `arrowRelease` at the clip's hit key (40% in without one), the
trigger the runtime fires the gun on. The clip's animationdata carries the same `arrowRelease` instead of a melee
hit window. Throw classes (`1gt`) keep the bow path.

A creature also needs what the humanoid gun graphs got from FalloutRuntime's hand type 13
([gun-graph](#gun-graph)): (1) a draw, the `Gun` equip stance (`<class>equip` / `<class>unequip` of the first
shot class), which the equip dispatch plays for `iRightHandType == 13` and which replies `weaponDraw`; and (2) an
attack route, an `ActionRightAttack` IDLE leaf on `GetEquippedItemType == 12` (the crossbow the runtime answers
for a gun) sending `TES4GunFire`, beside the bow leaf (`creature_idles._build_bow_idles`). Measured on Prime and a
protectron before (fo3 m11_14): the laser drawn by console stayed out, but the AI never attempted an attack
(graph_trace: ActionIdle only), and an armed protectron refused combat; unarmed it punched at once.

The AI's attack is that leaf only once the race may equip the gun: the race VNAM bit is the weapon's
converted animation type ([race weapon bits](tes5_import_actors.md#race-weapon-bits)). Then (fo3 m11_16) Prime
drew the laser in combat and fired ONE round, and the trace showed `ActionRightAttack` refused on every frame
after it: FalloutRuntime fires once per press and releases the press only on the graph event
`TES4GunAttackEnd` ([one press](tes_runtime_guns.md#one-press)), which the humanoid gun graphs raise and the
creature shot clip did not, and the AI never sends `ActionRightRelease`. The shot clip now raises
`TES4GunAttackEnd` at its end beside `returnToDefault`.

## <a id="creature-aim-stance"></a>A creature holds its gun up: the authored aim stance

**Code:** `asset_convert/havok/creature_aim_falloutnv.py`, `behavior_gun_falloutnv.gun_stance` / `stance_modifier`,
`behavior_locomotion.build_default`.

New Vegas plays `<class>aim` (`2hraim`, `2hhaim`, `1hpaim`, ...) over the idle and the gaits for as long as a gun is
out, each bone taken by the sequence with the higher controlled-block priority. 16 of its creature rigs author one.
The converted graph had only the bare idle, so a super mutant stood slumped between shots with the rifle hanging:
its muzzle sat 13 units under his feet as a shot was released and 133 above them half a second later. The AI aims
from the muzzle, so it aimed 3.5 degrees up for a shot that then left from the shoulder: 1 hit in 62 rounds at a
standing player 930 units away. A bandit with the same rifle, whose humanoid graph has the aim, hit 6 of about 30
from 1,850. Guns fired from the hip or built into the body (Gatling laser, robobrain) barely moved and hit anyway.

- `gunaim<class>.hkx` is the idle with the aim's pose on every bone where the aim outranks it. It replaces the combat
  idle of a second standing machine.
- A bone switch keeps the same pose over the walk on the bones where every aim of the rig outranks `mtforward`: the
  super mutant's head, arms and hands (43 of 55), never the legs.
- `iGunStance` picks that machine while the hand type is a gun (13) and `iCombatStance` is 1.

## <a id="creature-aim"></a>Creature aim: a graph aim modifier was the wrong fix (reverted)

Liberty Prime drew the laser at bus 01 and UseWeapon sat in state 5 because the aim check read his body
pitch, set from 0.75 of his height while the check measured from his hand. The fix is the
[embedded gun origin](#embedded-gun-origin).

Tried first and reverted (fo3 m11_31 .. m11_37): declaring `bAimActive`, `AimPitchCurrent`,
`AimHeadingCurrent` on gun-creature graphs with a BSDirectAtModifier, as 0_master's dragon-rider modifiers do.
The check (0x69b190) takes the actor's heading MINUS `AimHeadingCurrent` with no `bAimActive` test, so any
non-zero report turns the aim away from a target the body already faces. Measured: from the `WEAPON` bone,
heading 90 (the limit); from an actor-frame bone, 90 with `targetLocation` bound to the engine's world-space
`TargetLocation` (read as model space; vanilla never binds it, `directAtTarget` takes the target from the
engine), then 70 unbound. Vanilla humans run no aim modifier on foot: `bAimActive` stays off and the check
reads the actor's own pitch.

## <a id="embedded-gun-origin"></a>An embedded gun fires from Skyrim's aim height

**Code:** `asset_convert/havok/weapon_node_falloutnv.py`; `hkx_behavior.generate_creature_project` (`gun_node`),
`creature_pipeline._seat_nodes`, `hkx_anim._merged_tracks` (tracks follow a bone's authored `source`).

Skyrim's UseWeapon (SkyrimSE 1.6.1170 0x6ed080) takes its start point from the `WEAPON` node (0x286b70),
turns the actor toward the aim point (0x693fa0, a movement-controller look-at), and fires only when the
heading and pitch from `WEAPON` agree within 5 degrees (0x852f10; `fAIUseWeaponToleranceDegrees` 10 x 0.5,
which Skyrim.esm does not override). The look-at pitches the actor from 0.75 of its bound height: Liberty
Prime (BSBound top 709) read angle X 8.72 at 1,376 and 8.24 at 1,406 from his bus-01 trigger, both an
origin of 532 (0.75 x 709 = 531.8; his nearest node, `Bip01 Spine3`, at 552 would read 9.0). His `WEAPON`
node was FO3's `Weapon` hand bone at 297, where the trigger sits 1.3 degrees up: the check failed by about
9.5 degrees, UseWeapon sat in state 5, and the shots it did fire (along angle X from the hand) went into the
ground (m11_28). For a human the hand and 0.75 of the height nearly coincide.

FO3 fires an embedded weapon (WEAP DNAM Flags1 0x20, no model in a hand) from its NNAM projectile node
(Prime: `ProjectileNode_Laser`, his head, +673) and has no aim gate (FNV decomp `ProcessUseWeapon`
0x008f7730). So a creature folder whose CREA carry an embedded gun gets a `WEAPON` bone under the root, in
the actor's frame, on that node's x / y at 0.75 of the skeleton's BSBound top, written into both the
skeleton.hkx and the converted skeleton.nif. The authored hand keeps its animation as `TES4WeaponHand`
(Skyrim's names are case-blind, so `Weapon` would clash). FO3: 13 creature folders (Prime, protectron,
Mister Gutsy, robobrain, eyebot, sentry bot, both turrets, giant ant, queen ant, mirelurk king, bloatfly,
centaur); none skins a vertex to `Weapon`.

## <a id="creature-shot-attack-state"></a>A creature shot walks the engine's bow handshake

**Code:** `behavior_gun_falloutnv.build_gun` (GunFireState's enter / exit events),
`gun_vocabulary_falloutnv.SHOT_ENTER_EVENTS` / `SHOT_EXIT_EVENTS`.

Skyrim's UseWeapon counts a shot from the actor's attack state (bits 28-31 of the actor flags at +0xC8;
SkyrimSE 1.6.1170 UseWeapon tick 0x48a470): after its attack press (exec state 0x11) it waits for attack state
2, 4 or 12 (bow released), then counts the shot when the state comes back as 0, 3, 5, 13 or 14 (exec 0x12 ->
0x0a, `inc word [exec+0x36]`). Otherwise it drops to exec state 0x0b and presses again. A gun creature's shot
clip raised only `arrowRelease` and `attackStop`, which leave the attack state at 0: Liberty Prime fired MQ11's
scripted `UseWeapon libertyPrimeLaser ... MQ11Partybus02 3 0 0` (one burst of three) 69 times and more at a bus
already destroyed, exec state 0x0b, actor flags 0x41, and never went on to bus 03 (fo3 m11_42, MQ11LD 23).

GunFireState now raises vanilla's bow handshake as the Falmer bow chain does: `BowDraw`, `arrowAttach`,
`bowDrawn`, `BowRelease` on entry (attack states 8 -> 11), `arrowRelease` at the shot (12), `bowReset` and
`attackStop` on exit (13, then 0).

## <a id="gun-animations"></a>Gun clip selection

**Code:** `asset_convert/havok/gun_anim_falloutnv.py` (`select_stems`,
`weapon_bindings`), `gun_vocabulary_falloutnv.py`.

The gun/clip binding is authored on the WEAP `DNAM`, so the exporter must
emit all three fields the graph keys on. Their offsets (`wbDefinitionsFNV`,
`wbStruct(DNAM…)`) are **12 Flags1**, **15 Reload Animation**, **41 Attack
Animation** — note 13 is Grip Animation, not attack. The exporter originally
read only the first 12 bytes, so all 265 FalloutNV WEAPs exported without
them; every gun then fell back to `reload=0` (`ReloadA`) and `attack=-1`.

`DNAM.ReloadAnim` indexes `RELOAD_LETTERS` (`abcdefghijklmnopqrswxyz` —
`wbReloadAnimEnum` order: A..S, then W, X, Y, Z), and `DNAM.AttackAnim` is a
sparse enum (26 AttackLeft, 32 AttackRight, …, 255 DEFAULT) whose values are
listed in `ATTACK_ANIMS`.

**The weapon bone is `Weapon` in the Havok skeleton, `WEAPON` in the NIF.**
`FALLOUT_TO_SKYRIM_BONE_MAP` names the NIF node, and `Skeleton.index` is
case-sensitive, so the FNV `Weapon` track (`1hpequip.kf` carries one: the
draw from the holster turns the bone 100°+ over 12 frames) was dropped on
retarget and the gun sat rigid at Skyrim's rest offset in the hand. `_rig`
resolves map targets case-insensitively against the hkx bone names; a
mapped bone whose source is rigid to the hand retargets to exactly the rest
local, so the change only adds the authored relative motion.

<a id="weapon-bone-verbatim"></a>**The weapon bone keeps the source's world
transform.** The gun mesh is authored in FNV's `Weapon` frame: `9mm.nif`
runs along the bone's +X (extent −4.4..15.4 on X, 12.7 on Y, 2.5 on Z),
where a Skyrim blade runs along the WEAPON node's +Y (`1handsword.nif`
−11.6..58.1 on Y). The rotation retarget writes every bone as Skyrim's rest
times the source's deviation from its own rest, and the two rests disagree
by that quarter turn, so the drawn pistol pointed back at the holder. Bones
in `VERBATIM_BONES` (`Weapon`) now take the source's world rotation and
the source's offset from the parent unchanged, which puts the FNV mesh
exactly where FNV's hand held it. Vanilla clips still pose the node the
Skyrim way, so a gun held through a vanilla state shows the quarter turn.

<a id="level-aim-from-the-fire-clip"></a>**The level aim is the fire
clip's first frame, never the down/up midpoint.** With the weapon bone
verbatim the drawn pistol still pointed straight back, unchanged, because
the held pose was not the verbatim bone at all: base FNV ships no
third-person `1hpaim.kf` (only `1hpaimdown`/`1hpaimup`; the DLC and TTW
archives add one for the classes they touch), and the pose blender's level
was the 50/50 blend of down and up. Measured on the retargeted clips, the
`Weapon` X axis (the barrel) is (−0.11, −0.19, −0.98) in `1hpaimdown` and
(−0.29, 0.12, 0.95) in `1hpaimup`: 180° apart, so their quaternion
midpoint is equally forward or backward, and the hand and weapon took the
backward path while the body bones, which move far less, blended sanely.
`1hpattack3` frame 0 has the barrel at (−0.007, 1.0, 0.0), exactly
forward: every FNV attack clip starts from the level aim pose, which is
also the pose the partial clips are filled from. So a class (per stance
prefix) with `aimdown` and no `aim` now converts its first attack clip's
first frame as the `aim` stem (`first_frame_pose`, a looping two-frame
clip with no keys), and `_fill_clip` and the locomotion stand-ins fall
back to the same clip. The pitch blender then has a real level child, and
its neighbours are only 90° away.

<a id="weapon-track-rename"></a>**The weapon track never reached the file.**
With the level aim fixed the pistol still pointed backwards, and flipping
the mesh 180° (`_apply_axe_flip`, [below](#fnv-weapon-flip)) "fixed" the
pistol while the shotgun sat pitched into the ground, off the hands
(screenshot 114, first person). Offline every class agrees, in both views:
the retargeted `Weapon` X axis (the barrel) is (0, 1, 0), and the node sits
where FNV's hand held it (2hraim: 8 units from the right hand, as
authored). So the game was not playing the track. `clip_to_animation_data`
renames every track bone through `BONE_RENAMES`, the Oblivion-creature
table, which maps `Weapon` to `WEAPON`; the Skyrim `skeleton.hkx` bone is
spelled `Weapon`, so the renamed track matched nothing and the writer
emitted the skeleton's reference pose for it: Skyrim's rest offset under
the hand, whatever the hand does. For the pistol that rest offset is 180°
about the bone's Y from FNV's frame (hence the flip looked right); for a
rifle it is a different rotation, hence the pitch. A track already named
for a skeleton bone now keeps its name (`_merged_tracks`); the rename
applies only to names the skeleton lacks. The flip is skipped for FO3/FNV
sources: FNV attaches the weapon NIF to `Weapon` with identity, and the
barrel is the mesh's +X, which is the bone's X.

<a id="clip-file-names"></a>**Every game's clip files carry the game's name.** Skyrim binds a clip
generator to its animation by the file name alone, not the folder: with Morrowind's thrown weapons and New
Vegas both installed, New Vegas's `TES4Gun_1gt_Idle_Stand` (animation `Animations\FALLOUTNVGuns\1gtaim.hkx`,
composed index 885 in `firstperson.hkx`) was bound live to index 1082, `Animations\MORROWINDGuns\1gtaim.hkx`
(bridge read of the clip generator's `+0x70`, its local time stuck at 0). That clip is in Morrowind's
hand-type-14 set, not New Vegas's, so it was never loaded and the drawn throwing spear stood in the reference
pose: no arms in first person, hanging arms in third (screenshot 261); moving looked right only because
locomotion took over. Removing Morrowind's two sidecars from the test instance fixed it; putting them back broke
it again; Fallout 3's sidecar alone did not (its project fragment was left out). Fallout 3 and New Vegas share
every gun clip name (`1hpaim.hkx` ...), so the same collision hits them. `clip_file` now names each clip
`<namespace>_<stem>.hkx` (`falloutnv_1gtaim.hkx`, `morrowind_1gtaim.hkx`), the manifest records it as `file`,
the set's preload hashes use it, and a full rebuild discards the old names, loose or archived
(`drop_stale_clips`).

<a id="held-weapon-bone"></a>**A clip without a weapon track holds the draw's
grip, not the skeleton rest.** FNV never resets a bone no playing clip keys:
it keeps the last clip's value. Many clips carry no `Weapon` track (census of
the export: third person, every `2hh` aim at every pitch and stance,
`2hlaimdown`/`up`, the `2hr` and `2ha` iron-sight pitches, `1hpaim`, `1lmaim`;
first person, `2hhaim`), so in FNV the gun stays where `<class>equip` left
it. The retarget filled them with the skeleton's rest instead, and for `2hh`
the rest is 35° off the held grip (hand-relative barrel (0.99, −0.05, −0.12)
at rest against (0.88, −0.02, 0.47) at the end of `2hhequip` and the first
frame of every `2hh` attack): the flamer pointed at the floor and its left
hand sat 19 units off the handle, and in first person the drawn flamer was
below the view (headless New Vegas shows it at the bottom center, level).
`held_kf` names the stance's equip clip (else the standing one), and
`retarget_gun_clip` fills a still-missing weapon bone from its last frame,
after the aim fills. After: `2hhaim` level, the left hand on the handle at
the attack clips' place (27.2, −5.0, −15.7 in the weapon frame).

The walk and turn clips a class borrows from the generic `locomotion/mt*.kf` (every first-person class but
`1hp`: 7 classes, 10 clips each, in both games; third person, the turns of 7 FO3 and 3 FNV classes) have
no class in their name, so `held_kf` found nothing for them and their Weapon bone fell back to the rest
again: walking tipped the flamer 35° out of the left hand and below the view (live, Weapon's local rotation
changed from the aim's the moment `2hhforward_1st` started). A borrowed clip now takes the held pose of the
aim clips it is filled from; live, Weapon's local transform no longer moves when the player starts walking.

**A declared reload letter need not exist for the class.** All 12 `2hh`
handle weapons (minigun, flamer, gatling laser, plasma caster) declare
`ReloadA`, but the authored `2hh` corpus runs `b`..`g` — there is no
`2hhreloada.kf`. Selection therefore falls back to the class' first available
letter (`_reload_fallbacks`), and a class with no reload clip at all builds a
fire machine with no reload state, which is also the correct behaviour for a
belt-fed weapon. A class with no *attack* clip is dropped from
`present_classes` entirely and reuses the first class' machine.

## <a id="first-person-rig"></a>First-person gun clips

**Code:** `gun_anim_falloutnv.py` (`_rig`, `fill_missing_tracks`,
`convert_gun_clips`), `gun_patch_falloutnv.py` (`VIEWS`),
`tools/generators/skeleton_hkx_json.py`.

The first-person project is its own graph set (`_1stperson\behaviors`),
character file (`_1stperson\characters\firstperson.hkx`, rig
`CharacterAssets\skeletonFirst.hkx`) and animation-cache project
(`FirstPerson.txt`). It used to get only the cloned crossbow slots, so a
drawn gun showed the vanilla crossbow arms. Now the four patched graphs and
the registration run once per view over a per-view clip set. The
first-person clips come from `characters\_1stperson` and land under
`_1stperson\animations\<game>guns`: **a project's animation names resolve
relative to the project's own folder** (vanilla keeps `1HM_1stP_Run.hkx`
under `_1stperson\animations`), so the same `Animations\<GAME>Guns\<stem>`
name serves both projects. Written under the third-person folder instead,
the first-person graph reached our states (live: both graphs at
`iRightHandType` 13 with the gun variables) but every bone sat at the bind
pose, arms out of the camera's view.

**The two rigs share the 99-bone order** (`skeleton_hkx_json.py` dumps
both; the first-person one differs in proportions: calves 31.3 vs 35.6,
forearms 20.3 vs 22.8, hands rotated a few degrees) but not the hierarchy
above the pelvis: `NPC Root → LookNode (z 120.5) → Translate (−56.37) →
Rotate → COM`, with `Camera1st` under the root at 120.5. FNV's first-person
skeleton is the same idea, `Bip01 → NonAccum → Looking (118) → Translate
(−118) → Rotate → Bip (67.77) → Pelvis`, `Camera1st` under Looking at
y −3.74, and every shared body bone has the SAME world transform as the
male rig, so the mined pose deltas apply unchanged. The map adds
`Looking→LookNode`, `Translate`, `Rotate`, `Bip→COM`, `Camera1st`, and drops
`NonAccum` (at the origin here; mapping it would put COM on the floor).

**Translations are anchored on the look node.** Only the camera-relative
geometry is visible, and the rigs differ in camera-to-COM height (56.4 vs
50.2), so the translated bones (`LookNode`, `COM`, `Camera1st`) take the
source's offset from `Bip01 Looking` added to `NPC LookNode`'s rest, not the
target's own rest plus the source deviation as the third-person retarget
does. `Translate`/`Rotate` keep their vanilla rest locals so the engine's
pitch pivot stays where vanilla puts it.

**Partial clips are overlays on the aim pose.** FNV's first-person
locomotion clips carry five tracks (`Bip01` root motion, `Camera1st`,
`Translate`, `Rotate`), attacks 38 of 71, reloads 60; every absent bone kept
whatever the higher-priority aim clip held. A Havok clip plays an absent
track at the skeleton rest, a T-pose, so missing tracks are filled with the
class' level aim clip's first frame before the retarget. `1hpaim.kf` exists
only in `Update.bsa`
([asset_convert_mod_ingest.md](asset_convert_mod_ingest.md#update-bsa)).

**Only the pistol has first-person locomotion of its own.** The
`_1stperson\locomotion` folder holds `1hp*`, `1hm*` and `mt*` (plus a
`sneak2hh` set); a rifle walks on the base `mt<direction>` camera bob over
its aim. `_plan_view` converts those eight `mt` clips once per class that
lacks a `<class>forward`, filled with that class' aim and named
`<class><direction>`, so `loco_machine` needs no special case. FalloutNV:
67 selected + 40 stand-in first-person clips, 138 clip generators in the
FirstPerson project against 310 in DefaultMale/DefaultFemale.

<a id="first-person-hands-spread"></a>**The rotation retarget spreads the
hands and moves the sight.** Measured in each rig's `Camera1st` frame, frame
0 (scratch script, FNV source vs `retarget_gun_clip` output): FNV's own
iron-sight poses already center the `##SightingNode` side to side (0.03
units off in `1hpattackleftis` with `9mm.nif` and in `2hraimis` with
`varmintrifle.nif`) and stack the hands (5.8 and 24.9 units apart). After
the retarget each hand sits 2-3.5 units further to its own side (hand-to-hand
error 4.7-5.5 in all four clips measured), and the sight moves with the right
hand, 2.9 units (pistol) and 8.8 (rifle), because `Weapon` keeps FNV's
offset from the Skyrim hand. Every arm segment pushes outward: Skyrim's
clavicle-to-shoulder offset is 14.04 against FNV's 11.24 and points
outward, the upper arm is 20.26 against 17.36, and the forearm, the segment
that brings each hand in towards the middle, is 16.05 against 18.13. The
rifle adds a whole-torso shift: Skyrim's spine starts 6.7-7.6 units behind
FNV's from the same COM, which the aim's torso twist turns into a sideways
move of both shoulders. So both the sight offset and the loose left hand are
the retarget keeping Skyrim's proportions, not a missing runtime step.

The first-person retarget now ends with a two-bone IK per arm
(`FIRST_PERSON_ARMS`, `clip_retarget._chain_fix`): after the rotation pass,
each Skyrim upper arm and forearm bend and swing so the hand reaches the
FNV hand's position (look-node anchored, like the camera), then roll about
the shoulder-to-hand line so the elbow points the way FNV's does, projected
onto that line's plane (the unprojected elbow direction rolled the hand off
target by 5-6 units). The hands keep their own rotation, so `Weapon` and
the sight follow. Measured after: hands, `Weapon` and `##SightingNode` at
0.00 units from FNV's camera-relative positions in `1hpattackleftis`,
`1hpattack3is`, `2hraimis` (frames 0 and 20) and `2hraim`; the pass adds
0.13 s to a 91-frame clip. The third-person rig has no camera anchor and
keeps the rotation-only retarget.

<a id="support-hand-on-the-gun"></a>**The support hand sits on the gun, not
on FNV's camera or arm angles.** The gun hangs on the right hand (`Weapon`
keeps FNV's world rotation and its offset from the hand), so where the left
hand lands on it depends on the arms. Measured in the weapon's own frame,
frame 0, FNV rig vs our clip: third person (rotation-only) put the left
wrist 3.9 units off in `2hraim` and 5.0-5.4 in `2haaim` (the hand floating
off or sinking into the forend), first person (camera-anchored IK) about 2.
A clip whose name says the left hand holds the gun (a `2h*` class, or an
iron-sight `is` clip) now gives the left arm an IK chain against the
`Weapon` bone (`SUPPORT_ARM`, `arm_chains`): its target is our `Weapon`
position plus FNV's weapon-to-left-hand offset, solved after the other arm
so the gun is already in place (`retarget_clip`'s second IK pass). After:
both wrists 0.00 units from FNV's place on the gun in `2hraim`, `2haaim`,
`2hraimis` and `1hpaimis`, both views. What is left is 1.3 (third person)
and 2.1-2.2 (first person) units at the finger joints, the same on both
hands: Skyrim's longer fingers. A one-handed clip's free left hand keeps the
old chains.

An iron-sight clip is composed over its own stance first (`_fill_clips`:
iron aim, then hip aim), as is a synthesized iron aim; the hip-only fill
dropped `1hpattack3is`'s left forearm and hand (no tracks) 41 units below
the camera. That clip's authored left upper arm still hangs, as in FNV.

<a id="camera-kick"></a>**The fire clips move the camera.** Skyrim's
first-person camera is the `Camera1st [Cam1]` node's world transform
(`FirstPersonState` +0x58 is `GetObjectByName("Camera1st [Cam1]")`; its
GetTranslation reads the node's world translation, GetRotation its world
rotation plus the look pitch), as FO3's is (the camera code reads the
`Camera1st` node's position and rotation, `fFirstPersonCameraMult` 1.0
only blends toward `Camera3rd` while switching views). FNV's fire clips
animate that bone (`2haattackloopis`: 3.4 units forward, 1.4 degrees per
shot) and the retarget keeps it exactly, but the attack machine's
upper/lower blend reuses the vanilla crossbow weights, which give
`Camera1st` (with the root, look node and COM) to the standing pose: the
camera never moved. The first-person fire and reload states now take
copies of those weights with the camera bone on the fire clip
(`_camera_on_upper`; the manifest records the rig's camera bone index,
97). Confirmed in game on the 10mm pistol.

## <a id="gun-parts"></a>Gun parts: the magazine, slide and bolt

**Code:** `asset_convert/nif/gun_parts_falloutnv.py`,
`asset_convert/havok/gun_anim_falloutnv.py` (`parts` in the manifest),
`asset_convert/havok/gun_graph_falloutnv.py` (`GunGraphBuilder.clip`),
`asset_convert/havok/gun_patch_falloutnv.py` (`_prepare`).

FNV animates a gun's moving parts from the ACTOR clip: `1hpreloada.kf`
carries tracks for `##Clip` and `##Slide`, `2hrreloada.kf` for `##HRBolt`,
`##HRClip`, `##HRTrigger`, and `1hpequip.kf` for 24 such nodes; the `##`
prefix marks a node shared by every weapon mesh that has it, and no FNV
weapon mesh holds a NiControllerSequence of its own (0 of the exported
weapon meshes). The clip conversion keeps only skeleton bones, so those
tracks were dropped and the magazine never moved. Skyrim animates a
weapon's parts the other way round: a sequence inside the mesh, started
by an animation event of the same name, through the sub-graph an
attached mesh gets from its BGED (the crossbow string; Papyrus
`PlaySubGraphAnimation` "sends the event to the actor's sub graphs, used
for objects attached to actors"). So each FNV weapon mesh gains, for
every gun clip whose `##` tracks name one of its nodes, a
NiControllerSequence named after the clip stem (transform interpolators
sampled from the clip, `start`/`end` keys, a managed
NiTransformController per node), and the actor clip raises the stem as a
trigger at its first frame (the manifest records `parts` per clip; the
patch registers those stems as graph events). FalloutRuntime starts the
sequence on that event (`parts.cpp`): the weapon root under the actor's
`WEAPON` bone, its NiControllerManager, the name map and
`NiControllerSequence::Activate`, the exact path of
`ObjectReference.PlayGamebryoAnimation`; only a gun holder's events are
looked up, and only NiNodes (vtable slot 3, `AsNiNode`) are walked, since a
build that read the child array off every object crashed on a nocked
vanilla bow's trishapes. A first build gave each weapon
mesh a BGED sub-graph instead (the animated-object pass); attached to the
player it broke the actor's own graph: T-pose in third person, invisible
arms in first, no gun animation at all. The sequence plays at 1.0 while a
fire clip plays at `weaponSpeedMult`; reload and equip clips play at 1.0,
so only the slide of an automatic can drift.

<a id="gun-part-states"></a>**A clip also shows, lights and scrolls parts.** Besides moving a part, New Vegas's gun
clips hide and show it (`NiVisController`), light it (`NiMaterialColorController` SELF_ILLUM,
`BSMaterialEmittanceMultController`), fade it (`NiAlphaController`) and scroll or scale its texture
(`NiTextureTransformController`, the C-Finder's messages, the grenade launcher's counter). 134 of New Vegas's weapon
meshes take such a track, 102 of them a visibility, and no source mesh hides any of those parts at rest:
until `gun_part_states_falloutnv.py` carried them, a fired missile stayed in its launcher and every speed loader and
spent shell showed all the time. Each track becomes an entry of the part's sequence on the finished Skyrim shader or
node.

A clip belongs to a gun class, so it carries tracks meant for other guns: the Gatling laser's white glow names
`##GatlingLaserGun:0`, which on the Plasma Caster is its whole body. New Vegas binds a track only where the mesh's node
or property already has a controller of that type and id (`NiControllerSequence::StoreTargets`, `@fnv 0x00a32c70`; no gun
clip brings its own), so `source_parts` reads those from the source mesh and every other track is left out.

Not carried: the specular color (14 constant blacks), the refraction pair (constant, 20 meshes), a rubber
band's morph and two particle emitters.

<a id="gun-part-aim"></a>**The aim clip poses the parts too.** A drawn FNV weapon's parts are where
its class's aim clip keys them, not at the mesh's rest: the throwing knife's whole body is the part
`##Throwingkinfe`, whose rest lies 10.6 units and 63.8 degrees away from where `1gtaim` holds it, so an
offline replay of the aim (skeleton, clip, mesh, 55 degree first-person FOV) missed the headless New
Vegas screenshot until the part track was applied, and then landed on it exactly. Measured over New
Vegas's weapon meshes against their own class's level aim (`temp` census by WEAP model and anim type):
24 of the 273 meshes with `##` nodes have a part off its rest by more than 0.5 units or 2 degrees,
17 by more than 3 units and 17 by more than 20 degrees (the knife, the dynamite's lighter at 170 degrees,
the binoculars, cocked hammers, the BB gun's carton, triggers and shotgun shells). The aim clips were
left out because their frame-0 trigger restarts the mesh sequence every cycle; a static pose restarted
looks the same, so they now raise it like every other clip.

<a id="gun-part-views"></a>**Each view's weapon model plays its own view's part tracks.** The mesh
sequences were built from the `_male` clips only, and both weapon models (the third-person one and the
first-person one) played them, so a part the hand carries followed the third-person hand while the
first-person hand moved elsewhere. The tracks differ most exactly there: per frame, `_male` against
`_1stperson`, the Fat Man's `##NifRound` in `2hlreloada` is up to 55.5 units apart, the 9mm's `##Clip`
in `1hpreloada` 58.3, the rifle's `##HRClip` in `2hrreloada` 47.0, while fixed parts (bolts, triggers,
shuttles) agree within 1.5. In first person the mini nuke stayed out of view and the sniper's magazine
hung away from the hand (screenshots 257, 260). Each mesh now also holds the first-person clips'
sequences, named `<stem>_1st` (`FIRST_PERSON_PART_SUFFIX`); a first-person clip raises that name
(`part_event` in the manifest), and FalloutRuntime plays a `_1st` name on the first-person weapon model
only and any other on the third-person one only.

**Starting a part sequence stops the others.** The sequences are CLAMP: one that has ended stays active
on its last key, and Gamebryo blends every active sequence of a manager by weight. So each clip played
since the draw kept pulling on the parts. Measured on the live first-person Fat Man (bridge probe of
`##NifRound`'s local translation): at rest after a shot it sat at (−1.3, −19.8, −11.2), the exact
mean of the fire clip's last key (−1.0, −46.3, −11.2) and the reload's rest (−1.6, 6.7, −11.2), and
through the reload it never reached the hand. `parts.cpp` now stops every playing sequence of the
manager before starting the next (`sequence::StopAll`); a stopped sequence leaves its nodes where it
last set them. The attack machine's standing lower body is the class' aim pose, whose clip raised its own
part event every loop; with the stop in place that froze the reload's round mid-way (frame 41 of 91,
probe), so that pose raises none (`pose_gen(parts=False)`).

<a id="part-missing-channels"></a>**A channel a part track does not key leaves the node alone.** FNV keys
many parts with only some channels: the plasma rifle's `##PLRHarness` rotation only (its rest translation is
(11.7, −2.0, 0.2)), the Fat Man's `##NifRound` translation only in `2hlattackleft` and the sneak fire clips
(its rest rotation is 90°). The part sequences once built their interpolators with their own copy, which
wrote a missing translation as zero and a missing rotation as the identity, so the harness sat at the
gun's origin with the cell buried in the body (live: harness 0.0 from `WEAPON`, now 11.7 as in New Vegas)
and a shot turned the nuke 90° out of its cradle. They now use `kf_writer.transform_interpolator`, which
marks a missing channel with Gamebryo's −FLT_MAX "no value", as the actor clips always did.

<a id="euler-keys"></a>**XYZ Euler keys turn the way the FNV decomp's key interpolation turns them.** A KF
track may key its rotation as three float curves (`rotation_type` 4) instead of quaternions: 171 of the 437
first-person and 698 of the 2,055 third-person FNV clips do, on gun parts (hammers, levers, cylinders,
`##PLRHarness`) and on `Bip01 Rotate`, `Weapon`, `HeadAnims` and the pauldrons. The Euler key interpolation
(`@fnv 0x00a29b10`) samples the three curves and builds the quaternion with `FromAngleAxesXYZ` (w = cx·cz·cy
+ sx·sz·sy, x = sx·cz·cy − cx·sz·sy, ...; the plasma harness's −1.584 about X gives x = −0.712), and
`euler_xyz_to_quat` is that formula, the same for every game. A build that took the matrix path instead
(`NiMatrix3::FromEulerAnglesXYZ`, which no key reaches) flipped every Fallout Euler key: the plasma harness
swung its cell out to the gun's right, beside the right hand, where New Vegas hangs it on the far side
under the gun.

A retarget collision showed up while that flip was live: the skin map hangs `Bip01 L/RPauldron` on `NPC L/R Clavicle`, and
the retarget keeps the last source mapped to a target, so the pauldron track had been driving the clavicle in
every third-person clip (with the flipped pauldron rotation the left wrist landed 20 units off in
`1hpreloada` and `2hraimis`). The gun rig maps the pauldrons onto Skyrim's own `NPC L/R Pauldron` (`ANIM_BONE_MAP`); the
skin map is unchanged.

### <a id="treads"></a>Treads: the Ripper's chain runs while drawn

**Code:** `asset_convert/nif/tread_falloutnv.py`, `tes_runtime/legacy/parts.cpp` (`PlayTreadSequence`).

The Ripper's chain did not move in Skyrim. In Fallout 3 the chain is a tread: the drawn idle `1hmidle.kf`
(and `sneak1hmidle`, in both views) carries a `BSMultiTargetTreadTransfController` with a
`BSTreadTransfInterpolator` over 36 `##ripperTooth` nodes. Each tooth has two transforms, its own (T1)
and the one two teeth ahead (T2). Per the decomp, each frame sets every tooth to lerp(T1, T2, phase)
(rotation slerped), with the phase from the interpolator's float keys accumulated and wrapped to 0..1:
(0, 0) → (0.333, 1) linear, a 0.333 s period. The only other user is Liberty Prime's `1gtequip.kf`
(a creature). Skyrim has no tread controller, and the actor clips carry only bones.

A held weapon whose drawn idle has a tread gets two more part sequences on the gun mesh, per view:
`weaponDraw` (each tooth T1 → T2 over the period, looping) and `weaponSheathe` (T1 held, clamped). The
names are Skyrim's draw and sheathe animation events. FalloutRuntime starts them for any weapon:
`weaponSheathe` straight from the event, while the weapon is still in the hand; `weaponDraw` from a
main-thread task, because the engine's draw moves the model from the sheath to `WEAPON` after the event
returns (started inside the event, the third-person sequence never played). A third-person name plays on
`Get3D(false)`'s weapon, not `Get3D()`'s: `Get3D()` answers for the current camera, so a draw in first
person started both names on the first-person weapon (the second call's StopAll ended the first) and the
third-person chain stayed still after switching views. Measured on the headless instance
(`temp/fo3_gun_anims/tooth_series.py`, ~150 reads a second): drawn in first person and then viewed in
third person, `##ripperTooth01` sweeps 22.86 → 25.68 along the blade and wraps every 0.333 s in both views;
with the old mesh it stays at 25.695. A draw with the camera in third person, and a redraw, move it too;
after the sheathe it rests at 22.86. Proof: `temp/fo3_ripper_chain/proof/`.

## <a id="weapon-prn"></a>A weapon mesh with no `Prn` is invisible in hand

**Code:** `asset_convert/character/wearable_plan.py` (`fallout_weapon_prns`), `equipment_rig.convert_prn`.

Fallout attaches every weapon model to its `Weapon` bone whether or not the mesh says so, and most FO3/FNV
weapon meshes author `Prn = "Weapon"` anyway. Skyrim does not: a held weapon whose root names no `Prn` drew
nothing at all, the hand closed on air. Measured on the headless instance with Fallout 3 alone: the Alien
Blaster (`weapons\1handpistol\alienblaster.nif`, also the Firelance's) was invisible in first person while
the 10mm pistol (`Prn = "Weapon"` authored) drew; the same Alien Blaster mesh with only `Prn = "Weapon"`
added drew in hand. Census of the source meshes WEAP records name (world model and the `WNAM` first-person
STAT's model): 4 of 61 in Fallout 3 author no `Prn` (the Alien Blaster, the brass and spiked knuckles, the
trap baseball), 10 of 171 in New Vegas (C4, the shock baton, the boxing gloves and tape, Lily's gauntlet, the
dog-tag fist, the alien power cell, the Rorschach test). Every FO3/FNV WEAP model gets a Prn through the
same weapon-Prn map Morrowind weapons use, and the map's value replaces the mesh's own. This was hidden while
the test instance carried New Vegas's leftover graph ([stale mod files](headless_testing.md#stale-mod-files)),
which drew no first-person arms or gun at all.

### Guns holster on the hip or back, never in the hand

`Weapon` was wrong for a gun. Skyrim hangs a **sheathed** weapon on the node its `Prn` names, so an NPC that
loaded with its gun holstered held it in the hand at Skyrim's rest pose: upside down (Lucas Simms's rifle in
Megaton). After a real draw and sheathe the engine falls back to the crossbow's default node, `WeaponBow`, so
the same gun "fixed itself" once the NPC drew or the player holstered. Measured live on 1.6.1170.

The source's answer is the `prn:` key of each class's `<class>holster.kf` / `<class>unequip.kf`: FNV
reparents the Weapon bone to `Bip01 Pelvis` for 1hp, 1gt, 1lm, 1md (and 1hm) and to `Bip01 Spine2` for 2hr,
2ha, 2hl (and 2hm); 2hh stays on `Bip01 R Hand`. `HOLSTER_NODE` (`gun_vocabulary_falloutnv.py`) maps the
pelvis classes to `WeaponMace` (right hip) and the spine classes to `WeaponBow`; heavy guns take the back too,
since Skyrim has no holstered-in-hand pose. Melee and hand-to-hand keep `Weapon`. Creature rigs get both nodes
([equip-node synthesis](asset_convert_creature.md#equip-node-synthesis)).

The converter also used to **append** its Prn beside the mesh's own on an already-`BSFadeNode` root, so every
FO3 gun carried two. With two, the Rock-It Launcher and Gatling Laser still went to the hand on equip; with
one, every gun stows. Fallout 3 after the change: 21 meshes on `WeaponMace`, 16 on `WeaponBow`, none
duplicated. No Morrowind, Tamriel Data, Oblivion or Nehrim mesh is affected (0 weapon meshes author a Prn;
0 fade-node roots carry one).

#### <a id="holster-draw"></a>A hip gun never reached the hand: the draw ignores `Prn`

**Code:** `tes_runtime/legacy/gun_holster.cpp`; the sidecar's `holster` from `gun_profile`
(`tes5_import/record_types/equipment_falloutnv.py`).

The `Prn` only places a weapon when it is equipped. The draw and the sheathe (id 38000, 1.6.1170
`0x69f780`) move every child of the sheath node to the hand node `WEAPON` and back, and take the sheath
node's **name** from a table indexed by the weapon's anim type (id 18062, `0x283020`): Sword, Dagger, Axe,
Mace, `WeaponBack` for both two-handers, `WeaponBow` for the bow **and the crossbow**. Every gun is a
crossbow, so a drawn gun was looked for on `WeaponBow`. A rifle (`WeaponBow`) moved back, hand, back; a
pistol attached at `WeaponMace` was never found and stayed on the hip through any number of draws, its
hand empty in both views: the 10mm pistol and SMG "invisible when held". Measured on the instance by
reading the player's live 3D (`tools/live/nif_live.py tree`).

The runtime hooks both: while 38000 moves a gun listed with a `holster` in its guns sidecar, 18062
answers with that node instead of its type's. `holster` is `HOLSTER_NODE[class]`, the same table the
model's `Prn` comes from, so the two cannot disagree. Measured on the instance (New Vegas, 10mm pistol):
before, drawn, `WeaponMace` holds the gun and `WEAPON` is empty; after, draw puts it on `WEAPON` and
holster back on `WeaponMace` in both views, and the pistol shows in the first-person hand. A sidecar from
before this field holsters guns only on their type's node.

## <a id="material-alpha-blend"></a>A fade with no NiAlphaProperty still blends

**Code:** `asset_convert/nif/material_alpha_falloutnv.py` (`blend_faded_shapes`, from `_run_source_fixups`).

The Fat Man's explosion (`effects\explosionlarge01.nif`, EXPL `FatManNukeExplosion`) turned into a
black, hard-edged mushroom for about four seconds after the fireball. That was `SmokeGeo:0`: a billboard of
`FXNukeCloud02.dds` with grey vertex colors whose `NiMaterialProperty` alpha an `NiAlphaController` fades
(0 to 0.99 at 1.8 s, back to 0 at 4.9 s), and no `NiAlphaProperty` on it or any parent. Skyrim draws a shape
without an alpha property opaque, so the fade did nothing and the smoke's dark texels drew solid. Fallout's
renderer blends it anyway: `BSShader` (@fnv `bsshader.cpp` 1361) turns blending on whenever the shader
alpha (the material alpha) is below 1, even with no alpha property, and then uses SRC_ALPHA / INV_SRC_ALPHA
(6/7). So every FO3/FNV shape with no `NiAlphaProperty` whose material alpha is below 1 or is animated by an
`NiAlphaController` gets an `NiAlphaProperty` with that blend (flags `0x00ED`) before conversion. Morrowind
is the opposite case ([morrowind material alpha](asset_convert_nif.md#morrowind-material-alpha)): it blends
nothing without the property. Confirmed on the headless instance (Fallout 3 alone, `TestQANavMesh`): before,
a dark mushroom until ~6 s; after, grey smoke that thins out.

## <a id="weapon-biped-models"></a>Open: weapons drawn as worn armor (`BIPL` on a WEAP)

The Deathclaw Gauntlet is invisible in hand because nothing converts how Fallout draws it. Its WEAP
(`WeapDeathclawGauntlet`, 0000432B) has no `MODL` at all: only `MOD4` (xEdit "World Model",
`DeathClawGauntletWorldObject.NIF`, the dropped item) and `BIPL` (xEdit `wbBIPL`, "Biped Model List"), a
FormList (`WeaponDeathClawGauntlet`, 0003729C) holding the ARMA `ARMADeathClawGauntlet` (biped flags 16,
the right hand; `Weapons\Hand2Hand\DeathClawGauntlet.NIF`). Fallout wears that addon on the hand while the
weapon is equipped. The exporter writes neither field for a WEAP (the export has no model for it at all).
A raw scan of Fallout3.esm: 9 WEAPs carry `BIPL` (the power fists, the knuckles, the Shocker, the
Shishkebab); 3 have no `MODL` and draw only through it (the Deathclaw Gauntlet, the brass knuckles, the
spiked knuckles). Skyrim has no weapon that wears an armor addon, so converting it is a design decision
(an equipped stand-in ARMO driven by the runtime, or the addon's mesh as the weapon model); not built yet.

## <a id="fist-weapons"></a>Hand-to-hand weapons: worn on the fist

**Code:** `asset_convert/character/fist_weapon_falloutnv.py`, `wearable_plan.build_fist_weapons`,
`equipment_rig.convert_prn`, `tes5_import/record_types/equipment_falloutnv.py` (`refine_anim_type`).

FNV's hand-to-hand weapons (anim type 0: power fist, ballistic fist, boxing gloves, zap and displacer gloves)
hang a rigid mesh on the `Weapon` bone, and every hand-to-hand clip moves that bone onto the fist: `h2haim`,
`h2hequip` and `h2hattack3_a` all key it at (29.29, 0, −6.5) from the right hand, unrotated, against its rest
of (6.17, 1.99, 0.76) and a near-90° turn. The one-handed melee aim keeps it at its rest (`1hmaim`
(6.96, 2.26, 1.43)), which is why only the fists were wrong. The exporter wrote anim type 0 as TES4 blade, so
the importer made every fist a OneHandSword: held in the grip like a sword, in the sword stance. A fist is now
Skyrim's HandToHand (the mapping table above always said so), and its mesh root takes `h2haim`'s `Weapon`
pose retargeted onto Skyrim's hand exactly as a gun clip carries `Weapon` (`retarget_gun_clip`, verbatim
bone), times the inverse of Skyrim's own `WEAPON` rest. Measured on the power fist's shell: its centroid sits
10.4 units from the hand bone and 2.8 from the middle knuckle, against New Vegas's 10.4 and 3.6 (live on the
test instance before this, 5.4 and 7.9). A first seat taken relative to FNV's own `Weapon` rest, the frame the
other FNV melee meshes ride in, left the shell 5 units back over the palm: that rest and Skyrim's `WEAPON`
differ on the hand. A mesh counts only when every WEAP using it is hand-to-hand (`dlc04shovel.nif` is also the
two-handed `WeapShovel`).

## <a id="dismemberment"></a>Limb dismemberment at runtime

**Code:** `tes4_export/record_types/falloutnv.py` (`export_BODYPARTDATA`, `export_DEBRIS`, `DNAM.OnHit`),
`tes4_export/record_types/actors.py` (CREA `PNAM`), `tes5_import/record_types/bodypart_falloutnv.py`,
`tes5_import/actors/creature_body_parts.py`, `tes5_import/actors/creature_races.py`,
`tes_runtime/legacy/sever.cpp`, `tes_runtime/legacy/sever_effects.cpp`.

**No BPTD record is written.** TES5's BPTD cannot hold FNV's limb data (the engine keys
dismemberment on six part types; FO3/FNV author many more), so humans keep vanilla
Skyrim's `DefaultBodyPartData` (0x1D) and the FNV data goes to a sidecar,
`SKSE/Plugins/LegacyRuntime/<plugin>.bodyparts.json` (version 4). `convert_BPTD` was
never registered after commit cae7d5d7 and was deleted with its tests; the
"0x1D override" it described never shipped. Each sidecar record carries `is_form`:
true only for the record keyed on a form the game has (FNV's humans, keyed on 0x1D).

The import mints one **MSTT per limb and debris model** so a severed piece has a form
to place: `derive_formid('BPTD_LIMB', <model path>)`, keyed on the authored path.

### Creatures

A CREA's `PNAM` (body part data) is exported and inherited through the template's
"Use Model/Animation" flag (xEdit `wbActorTemplateUseModelAnimation`; `_MODEL_KEYS`).
Each (creature folder, authored PNAM) gets a generated BPTD
(`creature_body_parts.py`): keyed on the folder when the folder has one PNAM, else on
(folder, PNAM) with the EDID suffix `{pnam:08X}`. Creatures sharing a folder but not a
PNAM get a race variant keyed on shape = (attack reach, PNAM)
(`'CREA_RACE_PARTS'`); a reach-only variant keeps its old `'CREA_RACE_REACH'` key, and
Oblivion/Nehrim creatures (PNAM 0) keep every key and id. The sidecar's `aliases` map
each generated BPTD to the authored record, which the runtime resolves by file and
local id. FalloutNV.esm: 44 generated BPTDs, 226 races bound, 68 race variants;
runtime: "44 of 44 creature aliases".

### When a limb comes off: FNV's rule

The sidecar lists every WEAP's authored **On Hit** (DNAM offset 52, FO3 and FNV alike).
FalloutNV.esm's 265 WEAPs, by DNAM animation type (xEdit `wbWeaponAnimTypeEnum`):

| Type | Normal | Dismember Only | Explode Only | None |
|---|---:|---:|---:|---:|
| 0 Hand to hand | 26 | 1 | 0 | 6 |
| 1 Melee (1 hand) | 4 | 17 | 6 | 3 |
| 2 Melee (2 hand) | 6 | 2 | 9 | 5 |
| 3-7 Pistols and rifles, ballistic and energy | 58 | 19 | 27 | 10 |
| 8-13 Handle, launcher, grenade, mines, thrown | 20 | 5 | 5 | 36 |

Machetes, knives, the cleaver, fire axe and Shishkebab sever; sledges, lead pipe and
tire iron explode; fists, bats, the pool cue, shovel and straight razor never do.

The runtime follows the decomp (`references/fnv_decomp`):

Every hit on an actor with Fallout body part data, alive or dead, runs New Vegas's hit
path (`Actor::ApplyHit` hook, id 38586):

- **The struck part** (`Actor::GetClosestBone`, `Actor::GetDamageLocation`): the bone
  nearest the hit point (each bone the segment to its child bones), within 200 units,
  walked up to the first ancestor that is a part node. The hit point is HitData +0x00, the
  attacker's `WEAPON` node for a melee hit without one.
- **Health damage** (`HitData::DetermineOutcome`): a ranged weapon's hit (On Hit sidecar
  `melee` false: DNAM animation type not 0-2, `TESObjectWEAP::IsMeleeWeapon`) is multiplied
  by the part's BPND damage mult (offset 0; FalloutNV.esm humans: head 2.0, the rest 1.0),
  written into HitData +0x50 (measured: health drops by exactly that field).
- **Limb damage** (`HitData::SetTargetedLimb`): `CombatFormulas::CalcTargetedLimbDamage` =
  health damage before that multiplier / (BPND health % x base health) x 100, times the
  weapon's Limb Dmg Mult (DNAM 116, 0 or less read as 1.0). `Actor::HitMe` takes it off the
  part's limb condition (BPND byte 7; starts at 100) whether the actor is alive or dead.
  Conditions persist past death and in the co-save (record `SEVL`).
- **The roll** (`HitData::DetermineOutcome`, `CombatFormulas::CheckDismemberOrExplode`):
  only on a hit that kills, which every hit on a corpse does. roll = rand % 100; explode
  when roll < (absolute ? chance : int(iCombatExplodePartChance x chance x 0.01)), chance =
  BPND byte 9 for an explodable part; else dismember when roll < iCombatDismemberPartChance.
  If either hit, On Hit 1 makes it a dismember, 2 an explode, 3 nothing. The GMSTs come from
  the plugin (FalloutNV.esm: 50 and 75) into the sidecar's `settings`, else the exe defaults
  25 and 5. A part that always explodes (explodable, flag 0x40, chance >= 100) explodes.
- **`Actor::DismemberLimbs`** (no Bloody Mess), after any hit that leaves the actor dead
  (`Actor::DamageHealthAndFatigue` returns `IsDead`): the struck part comes off when its
  condition is <= 0 and the roll came up; the torso only when it always explodes.
  `Actor::Dismember` takes every part with the same actor value not already off; an explode
  on a part that is not explodable becomes a sever. So a corpse's limb that was not cut at
  death can still come off under later hits, as in New Vegas.

`Actor::ApplyHit` is reached twice per projectile hit: on a worker thread it only queues
the hit (`ShouldQueue3DTask`, id 39033, true; the queue 0x655390) and the queued copy comes
back on the main thread. The hook passes the queuing call straight on; acting on both
counted every hit's limb damage twice (measured: two plans per bullet, the first leaving
health unchanged) and would have squared the head multiplier.

The roll uses a per-thread `std::mt19937` (`RandomBelow`): the CRT's `rand()` restarts
from seed 1 on every thread and repeated the same roll (53) three kills running.

A **killmove** kills without a damaging hit (measured: health 5 -> 5, and the bandit still
died); a death that begins outside any hit (the shared `TESDeathEvent` sink,
`legacy/game_calls_query.cpp`) rolls the last Fallout-weapon hit's part as a killing blow.

Skill experience: New Vegas's `Actor::HitMe` gives none for a hit on a dead target, and
neither does Skyrim's weapon-XP site (hit function id 38627, +0x2d2: `IsDead` vtable +0x4c8
checked first). Measured 2026-12-12: corpse hits with the 10mm paid no Guns experience.

The part comes off by its triangles; no bone moves ([cutting the mesh](#cutting-the-mesh)). As in
`Actor::Dismember`, a child (`Actor::IsChild`) is never cut.

### <a id="cutting-the-mesh"></a>Cutting the mesh

**Code:** `tes_runtime/legacy/sever_mesh.cpp`; `dismember_falloutnv.authored_sections` / `write_sections`.

FO3/FNV never move a bone for a cut: `BGSBodyPart::HideLimb` stops drawing the limb's body sections. The
runtime used to fold the limb into the joint instead (bone scale 0). Every stump cap is weighted to that same
bone (cap 207 is 99% left thigh), so each stump folded to a point with it and no wound was ever seen, on
Fallout outfits and borrowed caps alike.

The runtime now takes the limb's triangles off: the shape gets a `NiSkinPartition` of its own with index buffers
that leave them out. Skyrim shares one partition between every actor in the same armor, so the original is never
written. Which triangles are the limb's:

1. **The authored section.** A converted mesh carries Skyrim's slot numbers, so the converter also writes each
   triangle's FO3 section as `NiIntegersExtraData` named `TESSections`: `section << 16 | triangles` runs, in the
   order the partitions list them.
2. **The plane of the stump cap's open rim**, 5 units past it, in the space of the bone the cap hangs on, for every
   other game's mesh. The caps lap over the skin: over 323 cuts of 160 FNV outfits the body's edge lies 4.6 to 4.9
   units past the rim on arms and 6.6 to 7.1 on legs. Points across the plane are drawn in to it. A mesh without that
   bone is reached through any bone it shares with the cap: Skyrim's body has no head bone, where the neck's cap hangs.
3. **The weights**, for a shape that shares no bone with the cap or whose points the CPU does not keep.

A face (`BSDynamicTriShape`) keeps its points in its own buffer (0x160, VR 0x1a0), written anew as it moves, so they
cannot be drawn in: the triangles across the plane go, under the lap of the caps. Hair, and a face part that only the limb's bones move (a beard), goes whole with the head, as FNV hides it: with the
limb as soon as any of its points is past the plane. A worn shape is hair when every partition is 31, 41, 131 or 141; a part
of the head when any is, since vanilla numbers some hair in part as body (HairLine04 is 132 and 141, the Khajiit's 31 and 32)
and left a fringe on the neck.

Measured over 929 FNV meshes, as wrong triangles per limb triangle: people's outfits 26% by plane and 47% by
weight, creatures 13% and 17%, plain bodies 7-12% by plane. Hence the authored sections.

Two things of Skyrim's hide a limb's parts from a naive walk. Fingers and toes have no node: the engine folds
them into the skeleton's `BSFlattenedBoneTree` and the skin's bone pointer is null, so a bone is found through
the tree's entry for its world transform. And heads and hair use partitions 130, 131 and 230, so only 100-114
and 200-214 are caps.

SE 1.5.97 and VR 1.4.15 were read side by side with 1.6.1170 (2026-12-26): `NiSkinPartition` (0x28, partitions of
0x50 at +0x18) and `NiIntegersExtraData` are the same on all three; `BSFlattenedBoneTree`'s count and entries are at
0x128/0x130 on AE and SE, 0x150/0x158 on VR (destructors 0xd30bf0, 0xc69a60, 0xcafca0), with the same entries.

### <a id="a-cut-body-loads-again"></a>A cut body loads again

A cut takes the lost limb's bodies out of the havok world (id 77864), as `Actor::DismemberLimb` does in both games. Both
games also flag them disabled (id 77878), and that flag must NOT be copied for a limb. Loading a save in the cell of a
cut corpse reuses its 3D, and the engine's havok setup (id 37652) then puts back every joint of the ragdoll that has no
world. The flag keeps the limb's bodies out, so the joint to one of them reads a null world: an access violation at
AE 0xb42484 (id 61508, called from 63632). Skyrim itself never meets this because it only takes heads off, and nothing under
a head has a body. Measured 2026-12-26 on AE 1.6.1170: a whole corpse loads in place, one without its left arm and head
crashed 4 of 4 times; without the flag it loads.

Without the flag a load puts the bodies back with the joints, unseen where the limb was, so `ReapplyAllTask` takes them
out again after each load of a cut actor's 3D.

### <a id="what-a-cut-leaves-behind"></a>What a cut leaves behind

**A sever drops the actor's own limb where it was** (`Actor::DismemberLimb`,
`legacy/sever_limb.cpp`). Skyrim keeps FNV's code: its dismember (id 37640) clones a limb
under a `DismemberedLimb<n>` node. But it is wired to Skyrim's six body part slots, so the
runtime runs the same sequence with the same engine calls:

1. The limb bone is cloned (`NiObject::Clone`) and placed at the original's world transform
   under a new node on the 3D root.
2. Every skinned shape bound to the limb, clothing included (`FillBoneArray` 37635,
   `IsSkinnedToLimb` 37634), is cloned, cut to the limb's triangles and re-bound to the
   cloned bones; a bone outside the limb gets a node of its own where it was.
3. The clone shows only `100 + type` of its caps (`BGSBodyPart::ShowLimb`). It is parented
   beside the piece, as the engine parents its own: a skinned shape draws relative to its
   skin's root.
4. The body's own limb bodies leave the havok world. The piece's collision is enabled, set
   up (id 78000 with `0x20`), made dynamic and added to the cell's world.
5. The piece gets `TESHavokUtilities::AddVelocity` of (piece - body center) x
   fCombatDismemberedLimbVelocity 10 game units/s (the FalloutNV.exe default at 0x1017b78; no
   ESM sets it), through `NiAVObject::SetLinearVelocity` (26008; 26010 beside it sets the spin).
   On 2026-12-12 six heads came to rest 330 to 690 units away. Measured again on 2026-12-26 with the cut above, a head
   came to rest 31 units from its neck, and every one photographed since lies beside it.

The body then loses the limb's triangles and shows its `200 + type` cap (`BGSBodyPart::HideLimb`). Caps come from
the worn meshes ([gore caps](#dismemberment-gore-caps)); a body with none borrows the race's
([borrowed caps](#borrowed-gore-caps)). Skyrim shows every cap again and rebuilds a worn mesh whenever what the actor
wears changes (looting a corpse), so the cuts are checked every 100 ms and made again on what is new.

**An explode** (`Actor::ExplodeLimb`) leaves no limb. The BPND limb replacement model (meat)
is placed at the old limb's transform and scale with the same push, and the body shows the
cap.

**An explosion** (a Fat Man nuke, a grenade) reaches the hit as HitData whose source
(+0x20) is the explosion reference (base type 87); its position is the reference's (+0x54),
since the hit point is zero. As `Explosion::CheckLimbTarget` / `AddLimbTarget` keep them,
the actor's 2 parts nearest the blast are struck. Each takes limb damage = damage / (BPND
health % x base health) x 100, with no weapon limb mult (`Actor::HitMe`'s explosion branch).
`Actor::DismemberLimbs`' explosion branch sends each non-torso part to `Actor::Dismember`,
which rolls the weapon's On Hit with no condition requirement. An explosion's death is
decided after the hit returns, so the blast parts are kept with the last hit for the death
handler.

The rest comes from BPND's severable or explodable effect set (`sever_effects.cpp`):

- **Debris** (`DEBR`, exported by `export_DEBRIS`): `BGSDebris::SpawnDebris` gives each model
  percent x count / 100 pieces, at least one while fewer than count are out, at rest
  (`NiPoint3::ZERO`) in a random orientation; models without collision are skipped.
- **The explosion**, placed at the limb (else the first debris piece, else the actor).
- **The impact data set** (blood, or a robot's sparks), as `Actor::DismemberLimb` does it, once from the stump and
  once from the piece. Its model is spawned at the wound along the cut's normal, riding the bone
  (`BSTempEffectParticle::Spawn`, id 30071). Its decals are `BGSDecalEmitter::Update`'s: one each tick for a second
  until BPND's decal count is used up, along the same direction x fSprayDecalsDistance 64, up to 20 units aside on each
  axis, falling up to fSprayDecalsGravity 128 over the second. FNV lays each flat on whatever it meets; Skyrim plays a set
  only on the materials it lists, so the import mints one IPCT and IPDS per set (`gore_sprays`) that names every
  material and lies along the surface's normal. The sidecar's `impacts` has the model and that set.

Placed pieces load their 3D some frames later, and the SKSE task queue reruns a requeued
task in the same frame, so pieces wait on a 50 ms main-thread tick (`StartMainThreadTick`,
up to 10 s).

### Setting

`LegacyRuntime.ini` `[Dismemberment] Enabled`, switchable mid-game from the MCM
([settings](tes_runtime_settings.md#applied-live)). With no value in the ini it is on when a converted Fallout game is
installed (one with a `bodyparts.json` sidecar, `FalloutInstalled`). The hooks install either way; off, a hit
records nothing, no death severs, and a 3D load puts no severed part back, so bodies stay whole.
Switched back on, the actors already loaded get their severed parts back at once.

### Verified

2026-12-12, headless instance (FalloutNV.esm, QASmoke), the player's 10mm (fired through
`TESObjectWEAP::Fire`, `temp/fnv_limb/shoot.py`) at a bandit's corpse: 10 hits, 10 rolls; the
right upper arm went at condition -144 after one 21.3-damage hit. Proof:
`temp/fnv_corpse_limbs/proof/`. Earlier, Uthgerd with the Super Sledge
(On Hit 2): a gecko lost its left calf, then its right upper arm (explode -> sever, neither
explodable); vanilla bandits in Skyrim armor lost a thigh, "exploded, limb dropped, 6
debris, explosion placed", with the impact set on the body; the armor stays on. A machete kill
(condition -426) rolled 88 against 50 and cut nothing, as in FNV. Before: the committed DLL had no
severing at all. Proof: `temp/fnv_creature_gore/proof/`.

2026-12-12, same instance, borrowed caps: Trudy stripped (Skyrim body, no caps of her own),
her corpse shot with the 10mm. Before: both thighs came off by bone with "0 cap partition(s)
shown" and bare skin at both ends. After: "borrowed 4 of 4 cap shape(s) from
falloutnv\Characters\_Male\FemaleUpperBody.NIF"; the dropped thigh carries 8 skinned shapes
(6 before) and a bloody end, and the hip shows its stump. Proof: `temp/fnv_borrowed_caps/proof/`.
Dressed in her own FNV outfit, she borrowed nothing and showed her outfit's 3 caps.

SE 1.5.97 and VR addresses come from `tes_runtime/fallout/ids_pre_ae.h` (mapped 2026-12-12).
VR's `NiNode::AttachChild` is vtable slot 0x1b0, one slot later than AE/SE's 0x1a8 (id 37640:
SE `0x5f25f0`, VR `0x5fad30`); `BSModelDB::Demand` returns its entry with the model at +0x28
on all three (Biped::Update's calls).

Severed parts persist in the SKSE co-save (record `SEVR`) and are re-applied
on the engine's own 3D-load re-apply call (`ReapplyDismemberment`, id 37644)
and after a game load, so a limb does not grow back when the cell unloads.

Both sidecars carry plugin-local FormIDs plus the owning file, resolved
through the running load order at DataLoaded, so no load position is assumed.

## <a id="ammo-prn"></a>An AMMO model hangs on QUIVER

Skyrim attaches an equipped AMMO's model to the actor at the node its NIF
names in the `Prn` NiStringExtraData (Oblivion arrows carry `Quiver`,
remapped to `QUIVER`); a NIF without one attaches at the skeleton root, so
FNV's ammo boxes, which never hang on an actor in FNV and carry no `Prn`,
appeared at the player's feet. The wearable plan now flags every `AMMO` record's
`Model.MODL` (`QUIVER`), and `convert_prn` gives such a root without an
authored `Prn` the value `QUIVER` with no seating transform or inventory
marker, so the box sits under the quiver. LegacyRuntime hides it
there ([no quiver](tes_runtime_guns.md#quiver)).
