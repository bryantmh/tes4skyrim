# asset_convert/character/body_wrap.py — worn armor, skin and fitting

**Code:** `asset_convert/character/body_wrap.py`, `asset_convert/character/skin_retarget.py`, `asset_convert/character/skin_replacement.py`, `asset_convert/nif/inv_marker.py`, `asset_convert/character/bow_rig.py`

## One offset per NIF, and which slot picks it
<a id="armor-offset-slot"></a>

**Code:** `_offset_slot` in `asset_convert/nif/nif_converter.py`

ONE offset applies to the whole NIF, so a record claiming a SINGLE biped slot
answers the question outright. A multi-slot record has no single stated answer —
the Knight of Order armour is helmet, torso, legs and feet in one mesh, flags
`0x003D` — and taking its head-ward slot **lifted the entire suit by the
helmet's dz=+7**: its Foot shape floated from z -1.3 to +5.9.

Those are resolved instead by where the mesh's skinned vertex MASS actually
sits, which is the rig the artist authored. Per-SHAPE slotting is handled
separately inside the retarget.

The same rule governs the body-splice fill: a fill partition takes the piece's
primary biped slot, because an ARMA only renders partitions for slots it claims
— a slot-49 pants ARMA culls a partition-32 fill, leaving invisible skin holes.

## <a id="clothing-in-the-shield-slot"></a>Clothing in the shield slot (2026-12-22)

**Code:** `asset_convert/character/worn_flags.py`, read by `equipment.convert_ARMO` and `wearable_plan`

Five pieces of Nehrim's eyewear (Dorian's gold monocle, goggles, spectacles, two eyepatches; all CLOT) sit in TES4's Shield
slot, so they can be worn under a hood or helmet. The meshes are skinned to the head. Skyrim's loader for slot 39 takes the
model's first child as a node, not a skinned shape: loading Dorian in Erothin's dungeon (`ErothinKerker01`, the first
cell of MQ09) read the child list of the shape "Arms" and crashed the game (1.6.1170, `SkyrimSE+0x21A197`, null read).

A shield is an ARMO in every plugin; clothing never is one. So a CLOT's shield bit is read as the Left Ring bit, in the
ARMO/ARMA slots and in the mesh's skin partition alike, and the item no longer takes the left hand. Nehrim wears about 55
other pieces of the same eyewear set in the ring slots, one of them on the very mesh Dorian's monocle uses, and a mesh
has one partition; a slot of its own (44 was tried) left the monocle on a partition its armature does not claim. Census:
Nehrim 5, Morrowind_ob 1 (`fbmwbmdraugrcloth`, a whole-body costume that lists every slot), Oblivion and Knights 0.

## <a id="biped-slot-conversion"></a>Biped slots: equipment conflicts vs body coverage

**Code:** `tes5_import/record_types/common.py` `_convert_biped_flags`

The source record's biped flags become the TES5 BOD2 first-person flags, and
the conversion adds **equipment-conflict** extras only: a helmet also claims
the Circlet slot so the two cannot be worn together (`BIPED_SLOT_EXTRA`).

**Body-coverage** extras are deliberately NOT added here — a cuirass covering
the forearms goes on the ARMA via `ARMA_BODY_COVERAGE_EXTRA` instead. Putting
coverage on the ARMO would make the ARMO occupy slots it does not equip, so it
would conflict with every other item using them. The ARMA slots decide which
body partitions are hidden; vanilla derives them the same way: IronCuirassAA
Body(32) + ForeArms(34) + Calves(38), IronBootsAA Feet(37) + Calves(38),
IronGlovesAA Hands(33) + ForeArms(34), IronHelmetAA Hair(31) + Ears(43).
Converted lower-body pieces take LowerBody(49) + Calves(38).

Headgear also claims LongHair(41), unlike vanilla helmets: slot 31 alone does not
fully hide hair, it swaps the hair headpart for its "hairline" extra part, whose
meshes carry partitions [141, 131]. Vanilla helmets are modelled around that
hairline but tight Oblivion helms are not (crown hidden, sides poke through the
shell). Covering 41 suppresses the partition-141 geometry so all hair is hidden:
`BIPED_SLOT_EXTRA` (ARMO) and `ARMA_BODY_COVERAGE_EXTRA` (ARMA), Hair-slot helm
ARMA adds 41, and [43-Ears](#ears-slot) where the mesh covers them.

When two worn addons claim one slot, the higher ARMA DNAM priority draws it
(CK wiki `ArmorAddon`: naked body 0, torso 5, gloves over sleeves 10).
Skyrim.esm: 111 body-armor ARMAs at 5 and 92 skins at 0, against 51 hand
ARMAs at 10. Every converted ARMA was written at 10, so a converted cuirass
tied a vanilla gauntlet for ForeArms(34) and won it, hiding the gauntlet's
forearm; body and lower-body armor (slots 32, 49) are now written at 5, so
gloves win 34 and boots win Calves(38).

A piece whose OWN slot is ForeArms(34) without Hands(33), the FO3/FNV Pip-Boy,
is written at 11. Every glove and gauntlet claims 34 as coverage at 10, and on
a tie the addon equipped later holds the slot: power armor put on over the
Pip-Boy took 34 with its left gauntlet, so the device was not drawn at all
and FalloutRuntime saw no Pip-Boy worn
([Pip-Boy sleeves](asset_convert_falloutnv.md#pipboy-sleeves)).

Oblivion hands claim both hands (33 and the right hand, 59) as an equip
conflict, so a glove hides both split hand files
([body slots](#body-slot-layout)).

Which table supplies the bits depends on the source game: Oblivion's 16-bit
set uses `BIPED_SLOT_MAP`, FO3/FNV's 20-bit set `FNV_BIPED_SLOT_MAP` — they
share only bits 0-2, see
[tes4_export_falloutnv.md](tes4_export_falloutnv.md#fnv-biped-slots).

### <a id="ears-slot"></a>The Ears slot goes to gear that covers the ears

**Code:** `asset_convert/character/ear_cover.py`, `_hides_ears` in `equipment.py`.

Slot 43 hides partition 143 of Skyrim's head mesh, the upper half of both ears. Every converted hat claimed it, so the sky
showed through Boone's head under his beret, and likewise under every cowboy hat, fedora and party hat.

A hat claims it when at least half of that partition's 50 points have the fitted mesh beside them (a ray straight out from
each). Vanilla does the same: over its 64 human head gear armatures the 26 that claim slot 43 cover 0.56 to 1.00 of the
points (Yngol's helmet, skinned elsewhere, aside) and the 10 open hats that cover none do not. By this rule 22 of 61
hats of New Vegas free the ears, 5 of 20 of Fallout 3, 5 of 107 of Nehrim and none of Oblivion's 46. Morrowind gear, whose part list
names what it covers, is not measured.

A record that names its own slots (`Skyrim.BipedSlots`, the garments of Redguard's overhaul) is not measured either: it hides the
ears when it names 43. Until 2026-12-27 its mesh was looked for in the export, where the overhaul's is not, so it counted as covering
them, and the sky showed through Avik's head under his turban (slots 31, 41 and 42) and through three people's under the headscarf.

## <a id="arma-race-lists"></a>Armature race lists: every race AND its vampire race

**Code:** `tes5_import/base/equivalents.py` (`ARMA_ADDITIONAL_RACES`,
`ARMA_BEAST_RACES`, `ARMA_ADDITIONAL_RACES_NONBEAST`),
`tes5_import/record_types/equipment.py:_arma_races`.

An armature renders only on a race it names: its `RNAM` or one of its `MODL[]`
additional races, or a race whose armor-race link (RACE `RNAM`) leads to one
(SKSE `TESObjectARMA::isValidRace`). Skyrim's vampire races are separate RACE
records with **no** armor-race link (`NordRaceVampire` 0x88794 carries no
`RNAM`), so a vampire wears only armatures that name its vampire race directly.

The default armature used to list only the ten base playable races, and every
converted armor rendered wrong on vampires (the player after contracting
vampirism) while working on everyone else. Vanilla `IronBootsAA` lists each base
race followed by its vampire race (plus ElderRace, ElderRaceVampire and
ManakinRace, which converted content never uses), so the default list is now
built pairwise from `SKYRIM_VAMPIRE_RACES`.

Head gear also gets one armature per beast race (see "BEAST RACES GET THEIR OWN
HEAD-GEAR MESH" under "Body-wrap armor fitting" below).
Each beast armature names its own race (`RNAM`) and that race's vampire race,
exactly as vanilla. The default armature then drops **both** the beast races and
their vampire races (`ARMA_ADDITIONAL_RACES_NONBEAST`), or a khajiit vampire would
match the human-fitted armature first and never reach the khajiit mesh.

The race lists change no FormID: armature ids are keyed on the source FormID
(and race for beast variants), never on the list contents.

## Head gear is fitted by MEASUREMENT, not by a scale
<a id="head-gear-fit"></a>

**Code:** `_apply_head_and_offsets`, `_retarget_worn_armor` in
`asset_convert/nif/nif_converter.py`

The two skulls differ in SHAPE, not by a factor. In world space the Oblivion
head spans z **106.84..126.04** (19.20 tall) and the Skyrim head z
**109.33..131.85** (22.52) — the Skyrim skull reaches **5.4 further down AND 2.1
higher at the crown**. No single scale expresses that, which is why the old
`ARMOR_PIECE_OFFSETS_PRN['helmet']` affine could never stop the back of the head
poking through.

Every Prn block hanging on the HEAD bone — helmets, hoods, hair — is instead run
through `head_fit`: each vertex keeps its authored signed distance from the
Oblivion skin, measured against the real Skyrim head. A helmet authored 2 units
off the skull stays exactly 2 units off, and the skull can no longer poke
through anything that covered it in Oblivion. Converted hair is fitted upstream
in `hair_pipeline.bake_hair_variant` and must not be touched again.

Skinned head gear is fitted inside the body wrap (`body_wrap._fit_head_gear`),
head-local about the **mesh's own `Bip01 Head` node** (`body_wrap.authored_head`),
falling back to the source rig's head (`body_wrap.head_origin`). The verts were
just baked onto those same nodes (`bake_geoms_to_bind_pose`), so the node is
exactly the origin they were authored about: posed on Oblivion's real skeleton
with the bind matrices, the node origin reproduces the in-game head-local
position to 0.000 units, where the skeleton's head was 1.504 off on the
Shivering Isles hood and helmet and 0.253 off on the Daedric helmet.

The rig itself is chosen by Fallout-only bone names (`_source_skeleton`), which a
piece bound to `Bip01 Head` alone does not have: FO3's surgical mask was taken
about Oblivion's head (0, -1.19, 112.44) instead of its own (0, 0.29, 112.84).
Morrowind's head sits at z 118.98: measured about Oblivion's, every Morrowind
helmet landed ~6.5 units high and floated above the head in game.

135 of Oblivion's 227 armor/clothes meshes with a `Bip01 Head` node store it off
the skeleton's head (every Shivering Isles piece by 1.512), so their head gear
moved: verts more than 0.5 inside the Skyrim head went 37 -> 27 (Zealot hood)
and 28 -> 12 (Order helmet); the Daedric helmet kept 12. Meshes whose node is
on the skeleton (amber, Blades helmets) stay byte-identical. Fallout head gear
is also fitted from the plugin's own head (see
[the nose shift](#source-head-nose-shift)). Regression:
`tests/test_armor_source_rigs.py`.

Everything else keeps the previous rules: skinned geometry is exact under the
wrap (offsets suppressed), non-head Prn pieces such as shields keep their
near-zero PRN offsets, and the FK-tuned constants remain the fallback whenever
the fit or field data is unavailable.

**Beast races get their own mesh**, exactly as vanilla ships one. A hood is ONE
Oblivion record worn by every race, so unlike hair — whose EDID names its race —
there is nothing on the record to read: the only way to serve a khajiit and a
human from one source is to write a mesh per race and let the per-race ARMA
pick. It must be a re-RUN of the whole conversion, not a re-fit of the finished
mesh: a hood is multi-bone SKINNED geometry (Bip01 Head + Neck + Clavicles), so
its head fit happens inside the retarget wrap, and there is no later point where
the head verts can be displaced again without redoing the skin solve.

Ordering inside the retarget is fixed: bones are renamed to Skyrim names only
AFTER the skin transforms are correct, and the body skin is collected after that
again, once the vertex positions are in Skyrim skeleton space — the section
bounding boxes must localise the armour hole in post-retarget coordinates,
including arm openings that shift ~20 z units.

## Hair variants follow the wearer
<a id="hair-variants-follow-the-wearer"></a>

**Code:** `asset_convert/character/hair_plan.py` (the plan both stages read),
`_plan_jobs` in `hair_pipeline.py`, `_resolve_hair_part` in
`tes5_import/actors/npc_face_mapper.py`, `convert_HAIR` in
`tes5_import/record_types/npc.py`

A hair variant is **(length step, gender, head family)**, and the family is the
**wearer's**, from the NPC's race (`RACE_FAMILY`). It used to come from the
hair's EditorID: a race-named hair (`ElfPonytail`, `HighElfpony`) was baked once,
fitted to its named race's head, and every wearer got that one mesh. Oblivion
and Nehrim give those hairs to other races constantly — measured 268 of 1,448
Oblivion NPCs and 621 of 1,584 Nehrim NPCs on race-named hair fitted for a
different head. Rendered on the head he actually has, Nehrim's Celebro (human,
`HighElfpony`) showed skin on **38%** of his hair's pixels against 0.24% on the
elf head it was fitted to (`tools/nif/head_fit_metrics.py --views`).

Only what is needed is baked:

- every (step, gender, family) an NPC of this plugin wears;
- each hair's base variant (step 0, base gender, home family), which keeps the
  source FormID;
- step 0 for every gender and family of the playable races whose authored RACE
  hair list (`Hair[i]`) offers the hair, so the race menu never lists a hair
  with no mesh for that head.

A hair with no .tri has no length morph, so its NPCs all wear step 0. Lengths
are quantized to **4 steps** (was 8). Measured mesh counts, before -> after:
Oblivion 721 -> 410, Nehrim 1,547 -> 603, Fallout NV 1,074 -> 61.

The **home family** (the race the EditorID names, else human) only decides
naming: its variants keep the unsuffixed file name, the unsuffixed EditorID and
the FormID key without a family tag, so a generic hair's human variants and a
race-named hair's own-race variants keep the ids they always had. Other
families add `__hu/__ev/__or/__kh/__ar` to the mesh, `Hum/Elf/Orc/Dre/Kha/Arg`
to the EditorID and `H/E/O/D/K/A` to the FormID key. Dremora wear the human
mesh under their own HDPT.

**Dependents bake only what their master lacks.** A hair first defined by a
master (or overridden here) takes the master's plan as given: an NPC wearing a
variant the master baked points at the master's HDPT, found by EditorID in the
converted master (`master_index.find_by_edid`); a variant the master never
baked is baked and emitted by the dependent itself. Before, every master-owned
hair resolved to its base mesh whatever the NPC's length or race.

Old variant files a previous build wrote but the plan no longer asks for are
deleted from the plugin's hair folder on the next hair bake.

## Each game's hair is fitted from its own head
<a id="hair-source-head"></a>

**Code:** `source_heads` in `hair_plan.py`, `register_source_pack` and
`relaxed_deltas` in `head_fit.py`, `_fit_blocks_to_head` in `hair_pipeline.py`

The shipped fit maps **Oblivion's** head (`OB_HEAD_MESH`) onto Skyrim's. Fallout
NV hair was pushed through it as if authored on that head, but Fallout's scalp
sits 0.61 inside Oblivion's on average (p10 -2.01, p90 +1.67, max 3.03 units),
so shipped `hairbase` had its front hairline sunk under the forehead (3.1% of
hair pixels showing skin) while the crown and back floated 1.2-1.5 units off.

The source head is the one the plugin's playable races author
(`MalePart[0]`/`FemalePart[0]` on Fallout, `FacePart[0]` on Oblivion), most
common first. When it is not the fit's own head, the bake builds a field from it
onto the Skyrim target (`relaxed_deltas`, the same steps the shipped field and
the beast race packs use) and fits through it exactly like a race pack; it
builds in 0.25 s, once per worker. Nehrim's Halb-Aeterna heads (`Ren_Head001/2`)
match Oblivion's within 0.07 over the scalp, so Nehrim keeps the shipped field.

Head gear uses the same source head (`source_head.fit_race`, shared with the
hair bake): the mesh plan carries it per gender (`wearable_plan.SOURCE_HEAD_KEY`,
filled by `hair_plan.plugin_source_heads`), and both the skinned path
(`body_wrap._fit_head_gear`) and the rigid Prn path
(`head_gear.fit_prn_head_blocks`) fit through it when the destination is Skyrim.

### <a id="children-hair"></a>Children's hair sits on Skyrim's child head

Fallout's child races (RACE `DATA` flag 0x4: Caucasian, Hispanic, Asian and African
American child) wear hair modeled on `HeadChild.NIF`/`HeadChildFemale.NIF`. Fitted to
the grown Skyrim head like every other hair, it sank into `ChildHead.nif`: Little
Lamplight's girls were bald with a few dark patches. A child is now a head family of
its own (`hair_plan.CHILD`), so a hair a child wears gets an extra variant (`__ch`,
EditorID suffix `Kid`: `HairMessy01Child` is a hair of its own, valid races `HeadPartsChildren` 0x000A803C). Its mesh is
carried by the same head-to-head mapping the baked faces use
(`HeadTransfer.seated`), which keeps each vertex's distance from the skin. The hairs
grown people share with children (`HairBun`, `HairDefault`) keep their grown variant.

### <a id="race-packs"></a>Race packs: beast hair fits through its own head pair

**Code:** `asset_convert/character/race_packs.py` (read by `head_fit` and `hair_plan`).

Oblivion authors race-specific heads (headkhajiit/headargonian/headorc), and Skyrim ships its own
khajiit and argonian head meshes while every other race chargen-morphs the shared
malehead/femalehead (censused over all 766 vanilla HDPTs: wood elf, high elf and orc all share it).
A hair authored for one of these races (race-restricted records, routed by the same EditorID tokens
as the HDPT RNAM lists) is fitted by its own pair's displacement field. There is no orc pack:
Skyrim orcs use the shared human head, and the Oblivion orc scalp differs from the human one by only
0.36 mean (the orc-specific differences are brow and jaw, where hair never sits), so orc hair fits
through the human pair. The table lives in its own module so the import stage can route hair by
it without loading the fitting code and scipy.

### <a id="source-head-space"></a>A source head is measured about its own head bone

**Code:** `read_head`, `head_bone_origin` in `source_head.py`

Vanilla Fallout heads store their vertices about `Bip01 Head` (z -7.4..15.1)
and carry the skeleton offset in the skin data. A replacer may store the same
head in skeleton space: the one in this New Vegas install (`HeadMaleHD`) spans
z 105.4..127.9. Read as face space, that threw every pair of glasses about 117
units down. `read_head` subtracts the place the shape's own bind puts the head
bone, which is ~0 for the vanilla heads.

### <a id="empty-bone-bounds"></a>A worn shape's bone bounds are always refitted (2026-12-28)

**Code:** `_fit_bone_spheres`, `_bind` in `skin_retarget.py`

Skyrim culls a skinned shape by the bounding spheres of its bones. Nehrim's goggles and spectacles hang on one bone
whose sphere is empty in the source file (center 0, radius 0), so the whole shape had no size and never drew: the item
read as worn (`GetEquipped` 1) and nothing was on the face. Of the test variants made of one pair of goggles, only the
one with fitted spheres drew. A monocle on two bones drew all along, because two empty spheres at different places
still span something. Every worn mesh now gets its spheres fitted around the vertices each bone moves; before, only
Morrowind pieces did. Census of worn meshes with a shape on a single empty sphere: Nehrim 58, Oblivion 0, New Vegas 0.

### <a id="eyewear-seat"></a>Eyewear is seated by the nose (2026-12-28)

**Code:** `_face_race` in `equipment_rig.py`, `face_pack` in `head_fit.py`

A piece in Oblivion's ring slot that hangs on the head is eyewear (Nehrim's goggles, spectacles and monocles). The head
fit aligns the two heads by the skull, which left the lenses about two units above Skyrim's eyes. These pieces use a
head pair whose noses are met first, the rule Fallout's glasses already follow
([below](#source-head-nose-shift)). A plugin that brings its own source head keeps its own fit. Helmets keep the skull
fit: they sit on the skull, not on the nose.

### The source head is shifted to meet the target's nose first
<a id="source-head-nose-shift"></a>

**Code:** `register_source_pack`, `_nose_tip` in `head_fit.py`

The field starts from nearest points, which recovers a vertical offset on the
crown (a near-horizontal surface) but not on the face (a near-vertical one):
there the nearest point only moves sideways. Over its head bone the whole FO3
head sits 3.57 units higher than Skyrim's (crown 15.08 vs 11.51, neck -7.44 vs
-11.01; nose tip z 4.99 vs 1.46), so the unshifted field mapped FO3's nose tip
to (y 9.88, z 5.0), Skyrim's brow. Dad's surgical mask then covered the Skyrim
eyes and nose and left the mouth bare; FO3 hair sat ~3.5 units high, with
sideburns and napes bare.

`register_source_pack` therefore raises or lowers the source by the z
difference of the two nose tips (the front-most vertex within half a unit of the
center line) before building the field, and adds that shift back into the
deltas. Measured: FO3 male nose -> (11.50, 1.43) against Skyrim's (11.58, 1.46);
female -> (11.02, 0.83) against (11.23, 0.43); both crowns still land on
Skyrim's (11.39 / 11.32 vs 11.51 / 11.35). A crown-top or bounding-box shift was
rejected: the female crown-to-nose distance differs by 1.35 between the games,
and Skyrim's target carries the neck column (z down to -16.84).

Effect on FO3 head gear (verts more than 0.5 inside the Skyrim male head, old
-> new): surgical mask 1 -> 0, hockey mask 64 -> 0, goggles 529 -> 0, ghoul
mask 351 -> 44, combat helmet 3 -> 1, power armor helmet 59 -> 61. Hair keeps
its skin clearance (near-skin median 0.20-0.29 before and after). A head whose
nose already meets Skyrim's gets a zero shift.

The generated field npz carries an `hf_v4` marker; the loader refuses a field
without it, so a stale npz never feeds the runtime.

## One bake per distinct input, not one per output name
<a id="hair-bake-sharing"></a>

**Code:** `_plan_jobs`, `_record_variants`, `_emit_variant`, `morph_applies` in
`asset_convert/character/hair_pipeline.py`

The head fit is ~90% of a hair variant's cost: one bake of a 1.6k-vert style
solves 2,480,807 closest points, 1,214,100 of them in the triangle pass alone
(`head_fit._fit_core`, which runs its full `TRI_PASS_ITERS` budget and does not
converge early). One HAIR record expands to bucket x gender x race group, so
Fallout NV asked for 1,164 variants from 61 source meshes — 19 bakes per mesh.

A bake depends only on `(mesh, weight, gender, race, group)`, and on `weight`
only when the sibling .tri's HairMorph can actually reach the geometry. The
bake pairs morph to geometry by VERTEX COUNT, so a .tri matching no shape — or
absent — leaves every length bucket baking byte-identical output. All 61 NV
hair meshes ship no .tri, so its nine buckets collapse to one bake; Oblivion's
morphs apply on 54 of 57 meshes, so its buckets stay distinct and hair length
is never flattened. Measured: NV 1,164 variants -> 183 bakes, Nehrim 1,559 ->
1,346, Oblivion 721 -> 659.

Names after the first are COPIES of the produced pair. `convert_nif` and
`_retype_hair_shader` read only the baked BYTES — the output path never feeds
back into their result (verified: identical digests under two different output
names) — so a copy is byte-identical to re-running them. A name REPEATED in
`out_stems` is one file on disk (several records can ask for the same variant,
90 of NV's 1,164) but still counts once each, so the reported totals are the
variants the plugin asked for, not the bakes.

Jobs are ordered LONGEST FIRST and dispatched at `chunksize=1`: bake cost spans
0.6-6.6s, and in plan order a slow mesh could start with nothing left to
overlap it, which measured 2.6x off ideal across the pool.

Measured on FalloutNV, 29 workers: **251.1s -> 46.4s (5.41x)**, output
byte-identical (2,148 files, same SHA-256).

<a id="hair-texture-bias-memory"></a>Longest-first puts the beast-race bakes last,
so every worker reaches them together. Their tint bias (`_texture_bias`) read the
diffuse into one float64 RGBA array plus a weighted copy: about 1 GB per call on
the argonian texture, 25 GB across 29 workers with 303 MB of RAM left, in the
cold Oblivion build (measured 2026-12-14). `_alpha_weighted_mean` sums 2^18
pixels at a time from the uint8 image instead: a bake's peak commit went from
1,419 MB to 550 MB, and the bias agrees to 4e-13 on all 20 Oblivion hair textures.
That still held three whole copies of the 4096x4096 argonian diffuse (PIL's decode,
`convert('RGBA')`, `np.asarray`'s bytes): a ~130 MB transient per argonian bake
against 3-19 MB for every other hair, and ~15 workers reaching them at once made the
hair bake the cold build's peak (10.4 GB, measured 2026-12-14). `_rgba_blocks` now
copies only the rows of one 2^18-pixel run at a time, the same runs in the same order
(identical sums), and the bias is cached per process, so a worker decodes each
texture once.

## <a id="hair-triangle-pass"></a>The hair triangle pass

**Code:** `_triangle_pass` in `asset_convert/character/head_fit.py`

A per-VERTEX allowance stood in for what is really a per-TRIANGLE property,
and the two requirements (honor the authored depth vs. keep triangles off the
skin) cannot both be met through one vertex offset: every tuning traded the
front-hairline gap against crown show-through. So each triangle's own deepest
interior point (45 barycentric samples, `_TRI_N` 8) is measured, and only the
triangles that fail `TRI_CLEAR_MIN` are lifted, the lift spread to their three
corners. Vertices whose triangles are all fine keep exactly the authored
depth, so the hairline stays put.

The demand is AVERAGED over a vertex's triangles, not maximized: with the
maximum, one bad triangle yanked a single vertex far out of its neighborhood
(105 spikes up to +3.15 on style04, hair shooting off the head, in game
2026-08-25). A shared dip is fixed by lifting the whole neighborhood a little.
The lift is capped per round (`TRI_LIFT_CAP`) and in total (`TRI_TOTAL_CAP`):
per-round capping alone let 10 rounds stack to 4.0, and shipped
woodelfmalespiky had vertices moved 3.29 out to |x| 8.2 on a skull ~6 wide
(in game 2026-08-25).

A triangle whose three corners kept their exact bits since the last round has
the same samples, so its measured clearance is reused rather than solved again
([performance](performance.md#head-fit-native-clearance)).

## Prn attachment: shields, torches and weapons
<a id="shield-attachment"></a>

**Code:** `_convert_prn` in `asset_convert/character/equipment_rig.py`

The authored `Prn` string names the skeleton node a mesh hangs off. It is
remapped to the Skyrim node and re-written onto the new root; gear that the
engine has to resolve an equipped model for also gains a `BSInvMarker`.

**A shield needs a real attach transform.** Oblivion straps it to
`Bip01 L ForearmTwist` with an identity root transform, while Skyrim glues the
NIF root to the `SHIELD` bone at the hand grip. `shield_attach_transform()` maps
between the two attach frames through anatomically corresponding hand frames of
both skeletons, so the shield sits on the forearm at the handle exactly as it
did in Oblivion — no per-mesh bbox heuristics. The wrapper pass then detects the
non-identity rotation and bakes it into an inner NiNode.

### <a id="shield-forearm-clearance"></a>The forearm-clearance correction

**Code:** `shield_attach_transform` in `asset_convert/character/equipment_rig.py`

The base mapping is built from the same three landmarks on each skeleton — hand
joint, middle-finger base, thumb base — giving an anatomical hand frame per
game:

```
T = W_obForearmTwist @ F_ob^-1 @ F_sk @ W_SHIELD^-1
```

(row-vector convention, matching `skeleton_bones_*.json`.)

That preserves the shield's pose relative to the **Oblivion** forearm, which is
not where the Skyrim forearm is: the two leave the hand at different angles,
measured at **~16°** out of the strap plane, with the elbow at SHIELD-local
**z = +7.2** against a shield back face at **z ≈ +2**. The arm pokes through the
shield.

The fix rotates about the grip (the origin) so the mapped Oblivion forearm axis
lands on the actual Skyrim forearm axis — the shield lies along the real arm and
the hand position is unchanged. The Rodrigues construction is transposed from
the standard column form, because everything here is row-vector.

Validated against vanilla `ironshield.nif`: the result lands on the Skyrim
convention (face in the XY plane, dome toward -Z, grip near the origin) within a
few units.

The whole thing degrades to `None` when the skeleton JSONs are unavailable, and
the shield then keeps its Oblivion orientation rather than getting a guess.

**A TORCH also hangs off the SHIELD node** — Skyrim carries it in the off-hand —
**but it is not a shield and must NOT get that transform.** A torch is authored
at the grip in BOTH games: vanilla `meshes\weapons\torch\torch.nif` is
identity rotation, zero translation, geometry at identity. Applying the shield
transform threw it ~65° off with a -20.5 forearm-strap offset, which in game
read as a torch at a completely wrong orientation. It still needs its own
`BSInvMarker`, because `SHIELD` is in `_EQUIPPED_PRN_VALUES` and the per-mesh
inventory pass skips it — vanilla's values are rot (4712, 0, 0), zoom 0.82: a
shield's orientation, pulled back slightly.

### <a id="prn-remap-table"></a>The Prn remap table is authored, not derived

**Code:** `_PRN_REMAP`, `_WEAPON_FILENAME_PRN`, `_remap_prn` in
`asset_convert/character/equipment_rig.py`

Oblivion node names do not map onto Skyrim's by any rule, so the table is data:

| Oblivion `Prn` | Skyrim node | Why |
|---|---|---|
| `BackWeapon` | `WeaponBack` | 2H weapons; bows refine to `WeaponBow` |
| `SideWeapon` | `WeaponSword` | all Oblivion 1H; refined by filename |
| `Quiver` | `QUIVER` | case differs |
| `Shield` | `SHIELD` | case differs |
| `Bip01 L ForearmTwist` | `SHIELD` | Oblivion uses the forearm bone |
| `Bip01 Head` | `NPC Head [Head]` | helmets |
| `Torch` | `SHIELD` | Skyrim carries the torch off-hand |

**The 1H refinement is by filename keyword** because Oblivion has one node for
every 1H weapon while Skyrim has one per type: `dagger`→`WeaponDagger`,
`mace`/`club`/`hammer`→`WeaponMace`, `waraxe`/`axe`→`WeaponAxe`,
`staff`→`WeaponStaff`, everything else staying on `WeaponSword`.

**Shortswords are deliberately absent from that list.** The record converter
maps TES4 `Blade1H` to Skyrim `OneHandSword`, and the draw animation only finds
the weapon at the node matching the record's `AnimationType` — so
`Prn=WeaponDagger` on a Sword-type record renders the weapon INVISIBLE while
held. The same keyword refinement therefore runs on both sides, keyed on the
same model basename so the two can never diverge.

### <a id="weapon-attachment"></a>Side-carried weapons flip 180° about Y

Skyrim's `WeaponAxe` attachment node has a different local orientation from
Oblivion's `SideWeapon`, so the blade appears on the wrong side. A 180° rotation
around Y — the handle-blade axis — corrects it without flipping the weapon
upside-down, which a 180° Z rotation would do. The wrapper pass bakes the
resulting non-identity rotation into an inner NiNode so Skyrim applies it to
static geometry.

**Bows are excluded.** Oblivion bows already match the Skyrim `WeaponBow` frame,
with the string side at -X: the Oblivion steel bow's string is at x = -15.7 and
vanilla `steelbow`'s string bones at x = -13.7. Flipping them held the bow
backwards, with the curve facing the archer.

## Weight-slider variants
<a id="weight-slider-variants"></a>

**Code:** `write_weight_variants` in `asset_convert/nif/wearable_variants.py`

Biped wearables get vanilla-style `_0` / `_1` variants: the ARMA records for
body, hands and feet gear (FO3/FNV: body, hands and the Pip-Boy; their bit 5 is the
weapon) reference `<name>_1.nif` with the weight slider enabled, and the engine lerps
the pair per-vertex. One rule decides it for the plan and the ARMA
(`uses_weight_slider`; a FO3/FNV record is told by its `DNAM.DR`).

**That lerp REQUIRES identical topology, so the `_1` file is never a second
independent conversion.** Converting twice makes the body splice clip
differently and the pair explodes at intermediate slider values. `_1` is the
finished weight-0 mesh post-morphed by the fitted `_0`→`_1` Skyrim body morph
(`body_wrap.morph_converted_to_weight1`), with rigid PRN blocks untouched. When
there is no morph to apply — a PRN-only piece — the `_1` file is an identical
copy, so the ARMA's path always resolves.

**Spliced skin lands on the real `_1` skin** (`fill_weight.py`). The fitted
morph is smooth, not exact on the body's own surface: it left the netch
leather cuirass's fill ~0.5 units off `malebody_1` (iron cuirass: up to 1.28),
which opened a 2-unit slit at the hip where the fill met the naked legs at
weight 100. Vanilla `_0`/`_1` skin meshes share topology, so every vertex
lying on a `_0` skin triangle (within 0.001) takes the same barycentric point
on the `_1` triangle: the body, hands and feet, and the hood necks
([Morrowind skin fill](#morrowind-skin-fill)). Armor that the fill now covers is
seated over it as at `_0` (`morrowind_fill.seat`), but only where it was clear
of the fill at `_0`: Oblivion's splice does not seat, and seating its 7 iron-cuirass
arm vertices tucked under the fill at `_0` would have made the pair disagree.
Measured: netch cuirass `_1` slit 0 of 360 rays (was 11 per height at z
76–77.5), sunk armor 0; iron cuirass `_1` moves only its fill.

**Which variants exist is the plugin's call, not the path's.** Gear without the
slider (helmets, shields, rings) is referenced as the plain mesh and gains
nothing from a pair, while slider gear never uses the plain mesh unless it also
serves as a ground model. `wearable_plan` derives this from the same records the
importer writes, so only referenced files are emitted, and `variants_for`
returns BASE for anything no ARMO/CLOT record names — which keeps
non-wearables on their plain conversion while gear filed outside `meshes\armor`
still gets the pair its ARMA asks for.

<a id="a-worn-mesh-on-show"></a>**A worn mesh on show needs its plain form too (2026-12-31).** A STAT or ACTI can place a mesh that is
otherwise only worn. Nehrim's `dwarven\armor\GuardianCuirass.nif` is worn by a `3UNITempelherrenHarnisch` and stands in the world
as `NQ13Armor` and `GuardianCuirass` (6 placements); only its `_0`/`_1` pair was written, so nothing was there. Every mesh a
placed-fixture record names now also gets the plain file (`fixture_plan.add_plain_forms`).

A beast-race head variant is a copy of ONE mesh, never a weight pair: head gear
has the slider off, and `_0`/`_1` would collide with the race suffix.

## <a id="first-person-meshes"></a>First-person meshes: only what hangs on the arms, shoulders and hands

**Code:** `asset_convert/character/first_person.py`, `_write_first_person` in
`asset_convert/nif/wearable_variants.py`, `_arma_models` in
`tes5_import/record_types/equipment.py`

An ARMA with no first-person model (MOD4/MOD5) falls back to its worn mesh in
first person. Every converted armature lacked one, so the camera saw parts of
the shirt it sits inside: the Morrowind common shirt (borrowed Morroblivion
`Clothes\Shirts\Common01\male_1.nif`) showed a strip along the bottom of the
screen when looking down, on the headless instance. Vanilla shields carry no
MOD4 either (24 of 28) and still show in first person, which is the same
fallback.

Vanilla census (Skyrim.esm, human-race ARMAs): 120 of 126 body addons carry a
first-person model (the 6 without are NPC-only: mannequin, Yarl torsos,
Briarheart), forearms 140/162, feet 0/73, head/hair/circlet 2/121. The
first-person model is a separate `1stPerson<name>` file beside the worn one
(`Clothes\FarmClothes01\1stPersontorsom_1.nif`, its weight pair derived as
for MOD2).

**The rule: first person shows only geometry on the arms, shoulders and hands.** The
mesh stage writes `1stPerson<name>` beside every worn variant it writes (`_0`
and `_1`, or the plain mesh). A skinned shape keeps the triangles whose three
vertices are weighted most heavily to a bone named `Clavicle`, `UpperArm`
(and its twists), `Forearm`, `Hand`, `Finger` or `Shield`; a rigid shape stays
only when the mesh's `Prn` names such a node (a shield's `SHIELD`, which hangs
on the forearm). An emptied shape is removed, so a shirt or helmet ships an empty first-person file and draws nothing. The
partition is rebuilt with the shape's original body part. Measured: the common
shirt keeps 182 of its 471 skin triangles (the bare forearms) and none of its
994 cloth ones; a gauntlet, a shield and a cuirass's `Arms` keep what they wear
on the arm.

The upper arms and clavicles were first left out, and a cuirass worn without
pauldrons showed no upper arm while drawing or sheathing a weapon (the draw
swings the upper arm into view; the cuirass hides the body skin and carries the
upper-arm skin itself). Every vanilla first-person torso keeps them:
`1stpersonmalebody_1.nif` and the bandit `1stpersonbody1m_1.nif` weight
vertices to Spine2, both clavicles, upper arms and upper-arm twists;
`clothes/farmclothes01/1stpersontorsom_1.nif` likewise. Spine2 stays out,
since the shirt strip came from the chest. Pauldrons gained their upper-arm
geometry the same way, but draw in first person only once the races list
slots 57/58 ([race slots](#body-slot-layout)).

The importer names the copies as MOD4/MOD5 on every armature it writes; beast
armatures share the human copy, since head gear has nothing to keep.

A borrowed hybrid mesh's stamp includes the converter version
(`hybrid_build._stamp`); without it a converter change never reached the
shared `Morroblivion Hybrid Assets` meshes.

Confirmed on the headless instance (Morrowind.esm, hybrid mode): with the
common shirt equipped, looking straight down, the shirt strip is gone; an
equipped Imperial shield still shows. Blast radius on that build: 630 ARMAs,
579 with MOD4 (the other 51 carry no worn model), 423 distinct first-person
paths, every one written; 715 `1stPerson` files (431 Morrowind.esm, 284
Hybrid Assets), 477 keeping geometry and 238 empty, all of them helmets,
boots, greaves, pauldrons and similar, none a gauntlet, bracer, glove or
shield. Tests: `tests/test_first_person_meshes.py`, and
`test_first_person_meshes_are_the_worn_meshes_1stperson_copies` in
`tests/test_beast_head_gear.py`.

### <a id="prn-bone-fallback"></a>A worn piece with no Prn and no skin

`BODY_PART_FALLBACK_PRN_BONE` maps a Skyrim body part onto the Oblivion bone
that piece rigidly attaches to. It is used ONLY when a worn NIF carries no `Prn`
extra data AND no skin at all: those meshes fell straight out of `add_prn_skin`
and shipped with no skin instance, so they never left Oblivion object space —
Morroblivion's `cryohelm.nif` rendered at z −5..27 instead of ~115..133, i.e. on
the floor.

The fallback is keyed off the wearing record's BMDT biped flags — the plugin's
own statement of what the item is — never off the filename.

## <a id="skyrim-bind-skeleton"></a>The Skyrim bind skeleton is the vanilla body meshes' bind

**Code:** `with_body_binds` in `asset_convert/havok/extract_skeleton_bones.py`

`skeleton_female.nif` scales both hands and all 30 finger bones to 0.852, but
vanilla female meshes (`femalehands_1.nif`) bind those bones at scale 1 with the
fingers farther out, so the engine's 0.852 shrinks every vanilla hand. Binding a
converted wearable against the skeleton itself cancels that shrink: its hands
render about 1.17x vanilla size (reported on Oblivion's female leather gauntlets,
2026-12-07). The Skyrim tables therefore take every bone the vanilla body, hands
and feet meshes skin (58 per sex) from those meshes' own binds. Measured against
the skeletons: no male bone moves more than 0.001; of the female bones, the 32
hand-chain bones move by up to 3.08 units and the right foot and toe by 0.002.

## Splicing body geometry into a worn piece
<a id="body-splice-fill-partition"></a>

**Code:** `_convert_nif` in `asset_convert/nif/nif_converter.py`

The splice runs AFTER the retarget and the bone rename, so the bone `NiNode`s in
the armor NIF already carry Skyrim names to match against.

It is always the **_0 fill**: the _1 variant is generated afterwards by
post-morphing the finished mesh, which is what keeps the pair
topology-identical (see [weight-slider variants](#weight-slider-variants)).

**The fill partition takes the piece's primary biped slot.** An ARMA only renders
partitions for the slots it claims, so a slot-49 pants ARMA culls a partition-32
fill and leaves invisible skin holes. The slot is resolved by the same rule as
the offset: a single-slot record states it, a multi-slot one is resolved from
where the skinned vertex mass sits.

## Rigid Prn skinning
<a id="rigid-prn-skinning"></a>

**Code:** `add_prn_skin` in `asset_convert/character/prn_skin.py`

Oblivion attaches some armor pieces — helmets above all — rigidly to a bone
through a `Prn` NiStringExtraData on the root, instead of skeleton skinning.
Skyrim requires all worn-armor geometry to carry a `BSDismemberSkinInstance`,
so the piece is given a one-bone skin: a NiNode placeholder for the target bone
(matched by NAME against the skeleton at load) with every vertex at weight 1.0.

**The per-bone bind transform is IDENTITY, and that is correct here.** The
caller runs `_bake_node_transforms_into_verts` first, which leaves the verts in
bone-LOCAL space — verified on the converted dog, whose Head centroid is
(2.8, 14.5, 0), a bone-local coordinate rather than the (0, 42, 57) bind-world
of `Bip01 Head`. So `vert · I · boneWorld` places the part correctly and it
tracks the bone under both animation and ragdoll.

**The per-bone bounding sphere must be real.** The engine visibility-culls
skinned geometry by these spheres, moving each one by its live bone every
frame, so a zero-radius sphere is never visible in game — even though NifSkope
ignores the field and renders the mesh fine. With an identity bind the sphere
is just the vertex bounds in mesh space.

The bone name picks the biped slot; note that vanilla Skyrim puts **helmets on
the HAIR slot (131)**, which is why a head or neck bone maps there rather than
to a head slot.

## Morrowind armor assembly
<a id="morrowind-armor-assembly"></a>

**Code:** `assemble_armor` in `asset_convert/character/morrowind_armor.py`,
fed by `tes4_export/morrowind_armor.py`.

A Morrowind wearable is several BODY meshes hung on named attach nodes of
`base_anim.nif` (OpenMW `npcanimation.cpp` `sPartList`: slot 4 Groin, 19
Right Knee, ...), where Skyrim wants one skinned mesh per ARMA. The export
lists the parts on the record (`MorrowindPart[i]`), and the mesh stage builds
the worn NIF the record names BEFORE the batch conversion, into the source
tree at 4.0.0.2, shaped like the Oblivion armor the worn path already
converts. Parts and both skeletons (`base_anim.nif`, `base_anim_female.nif`)
resolve through the plugin's tree, its masters', then the Morrowind install
([vanilla assets](tes4_export_morrowind.md#vanilla-assets)); a loose file in
that install beats the archive, as in the engine, and the loose replacers in
a modded install differ from the archive copies (root layout, skin skeleton
root) -- measure on what the assembler actually read.

The attach rules are OpenMW's `SceneUtil::attach`, reproduced per part:

- **Rigid part** (every boot, greave, helm and knee piece): the whole file
  hangs under the attach node; a `BoneOffset` node's translation offsets it,
  and an attach node whose name holds `Left` mirrors it in X (Morrowind ships
  ONE mesh for both sides), so the winding is reversed too. The vertices are
  then stored as `add_prn_skin` leaves an Oblivion helmet: upright offsets
  from the bone pivot (`v_world - pivot`), turned by the rotation that takes
  the bone's rest direction (pivot to first bone child) onto the Skyrim
  bone's, because Morrowind rests with the arms down where Skyrim's A-pose
  does not. The pelvis (the bone directly under `Bip01`) is never turned:
  it stands upright in both rests, but Skyrim's `NPC Spine` sits 5.24 behind
  and 3.79 above `NPC Pelvis` where Morrowind's is 7.61 straight above, so
  the pivot-to-child rule tilted every groin piece 54 degrees backwards and
  opened the pants' waist toward the camera. The turned offsets are then
  stretched along the bone (`RestSkeleton.stretch`): between pivot and
  child joint by Skyrim's segment length over Morrowind's, past the child
  joint keeping their offset from it. Morrowind's calf is 37.36 to the ankle
  against Skyrim's 27.95, so an unstretched ankle piece hung about 9 units
  below the Skyrim ankle -- boots sank below the ground, the foot left
  floating above them (thigh x1.10, upper arm x1.27, forearm x0.95).
  Leg parts (ankle, knee, upper leg; `_CORRECTED_SLOTS`) then take one
  twist about the Skyrim bone and one shift across it
  (`RestSkeleton.correction`): a 2D fit of the reference body's skin of that
  slot, placed the same way, onto where the wrap field fitted it (`dst0`),
  across the bone only, each right slot fitted with its mirrored left twin.
  Knee plates had sat 1.7 units forward of the shin, boot shafts ~1 off
  centre; after, 0.6 and 0.1, and greaves and boots sit right in game.
  Measured and rejected in game: the same correction on the arms (upper
  arm twist ~30 degrees, forearm/wrist shift 3-5 units) looked worse on
  pauldrons, bracers and gauntlets. Fitting rigid parts whole through the
  body wrap (skinned to their real bone at the rest pose), or one
  similarity per slot straight onto `dst0`, both follow the wrap field's
  heights, which ignore the joints: Morrowind's knee skin (z 27.6-50.1, knee
  joint 43.5) lands at z 29.6-48.4 on Skyrim, whose knee is at 33.5, so knee
  plates sat ~10 units high; in game pauldrons popped and warped. A full
  bone-frame match cannot fix the twist: Skyrim bones run along local Z,
  Morrowind's along X, with side axes that differ between arms and legs.
  The first attempt stored bone-LOCAL vertices under the same
  identity bind, and every piece floated: `_bake_shape_into_bone_frame`
  composes the stored verts with the bone's TRANSLATION only. The one-bone
  skin is a plain `NiSkinInstance` on a flat bone node under the root; a
  `BSDismemberSkinInstance` with the head's slot 131 is a FO3 gore cap to
  `hide_dismember_caps`, which runs before the worn path, and hid every helm.
- **Skinned part** (cuirasses, shirts, robes): a part FILE holding any
  skinned shape is a rig (OpenMW loads it as a `SceneUtil::Skeleton`,
  `nifloader.cpp` `getUseSkinning`), and `CopyRigVisitor` copies ONLY its
  skinned shapes whose name starts with the attach node's name,
  case-insensitively and past a `Tri ` prefix -- its UNSKINNED shapes are
  dropped (`attach.cpp`: `if (!isRig) return;`). Every vanilla `B_N_*` body
  part is the whole skinned body plus four 3-vertex unskinned stubs (`Tri
  Left Ankle/Foot/Knee/Upper Leg`), and the `Tri Right` leg and foot shapes
  hold BOTH legs; judging per shape instead wore those stubs as rigid Prn
  pieces. The part carries its own bind skeleton (T-posed, `Bip01` as the
  file root or a child of an unnamed one, and the skin's `skeleton_root` may
  be an arm bone). Bind-pose vertices come from the skinning contract itself
  (`v @ G @ S @ B_i @ W_i`, blended), are moved bone by bone onto the
  shared bind skeleton (`inv(part bone) @ bind bone`, identity for vanilla
  parts) and bound to the `Bip01` tree in that pose, pruned to the bones
  used; the retarget then runs from Morrowind's own rig
  ([pose cache](#morrowind-pose-cache)). Bone names match
  case-insensitively (`Bip01 R Upperarm` on a shirt). A skin bone the
  `Bip01` tree lacks -- the attach bones `Weapon Bone`/`Shield Bone` and a
  beast robe's `Bip01 Tail`..`Tail3` -- is grafted under its nearest shared
  ancestor (`_graft`) at the bind skeleton's rest, else its authored offset;
  these used to raise "unknown bone" and drop the robe (#120/#121).
  `MORROWIND_SKIN_BONE_MAP` sends them to Skyrim's `WEAPON`, `SHIELD` and
  `TailBone01`-`04`, and the generated Skyrim skeleton tables carry the beast
  skeleton's tail at its offset from the pelvis
  (`extract_skeleton_bones.with_beast_tail`), since only `skeletonbeast.nif`
  has it.
- **Shield**: geometry in the `Bip01 L Forearm` local frame. Measured on the
  iron shields of both games, Morrowind's forearm frame carries the shield
  exactly as Oblivion's `Bip01 L ForearmTwist` frame does (X along the arm,
  boss at -Y, width on Z), so no roll is applied. A 4.0.0.2 extra data has no
  name, so the assembler cannot write the `Prn`; `name_morrowind_shield`
  (`equipment_rig`) names `Bip01 L ForearmTwist` on a Morrowind-version
  shield before the version upgrade, and `shield_attach_transform` seats it
  like an Oblivion shield (same inner-node transform, -20.5/0.34/8.72).

Verified offline on iron boots, greaves, helmet, cuirass, left gauntlet,
shield and tower shield plus common shirt, pants, shoes, skirt and robe: every
converted rigid shape carries flags 14, its bone node at the Skyrim position
and its record slot; the gauntlet's hand shapes span 7 units at the Skyrim
hand; the cuirass torso sits at z 72-106 like Oblivion's. Not yet confirmed
in game.

## <a id="morrowind-skin-fill"></a>Morrowind skin fill: the part list is the coverage

**Code:** `asset_convert/character/morrowind_coverage.py`,
`asset_convert/character/morrowind_fill.py`, `_arma_bod2` in
`tes5_import/record_types/equipment.py`, `partition_skin_info` in
`asset_convert/character/skin_replacement.py`.

Morrowind draws the actor's own skin part in every body-part slot no equipped
item fills (OpenMW `npcanimation.cpp`: the head model is added only when
`mPartPriorities[PRT_Head] < 1`). Skyrim instead hides a whole body partition
per ARMA slot, and vanilla armor carries the skin left showing inside it. The
Oblivion splice finds that skin by the body-skin shapes an Oblivion armor
embeds; Morrowind parts embed none, so nothing was spliced and a chest-only
cuirass (41 of 280 vanilla ARMO) left the arms invisible.

The record's part list is the authored coverage:

- **ARMA BOD2** = the ARMO's slots plus the partitions its parts overlap
  (`PART_PARTITIONS`), in place of the Oblivion body-coverage extras (which
  hid forearms under every cuirass). Head extras (LongHair, Ears) still apply.
- **The fill** is Skyrim body skin only where Morrowind would draw the
  actor's own skin: inside the partitions the ARMA hides, over the Morrowind
  parts the record does NOT list whose partitions are hidden
  (`SkinFill.shown`). The parts come from the Morrowind reference body fitted
  onto the Skyrim body, whose wrap field stores each reference vertex's INDX
  slot (`mw_slot`, from the shape's attach-node name, side by +X), and the
  fill draws from every section of each skin file the ARMA hides
  (`hidden_skin`): a chest-only cuirass claims 32 alone, but that hides the
  whole torso file, forearm ring 34 included, and a fill drawn from 32 only
  left the lower arm above the wrist invisible in game. The
  fill is cut exactly along their borders ([exact cut](#exact-skin-cut),
  `morrowind_fill.skin_field`). So a chest-only cuirass fills neck, clavicles
  and arms but never its own chest nor the thighs. Skinned armor sunk behind
  the fill at a seam is then seated 0.2 outside it (`morrowind_fill.seat`,
  twins welded).

  Replaced, measured: filling each hidden partition WHOLE and trusting the
  occlusion trim left the Aryon left glove "almost completely hidden by skin"
  (in game) and gave cuirasses leg skin; the chitin cuirass fill fell 1275 ->
  402 verts. Armor sunk behind the fill (>0.1 within 2 units): chitin 12 ->
  0, bonemold 14 -> 0, robe 49 (1.94 deep) -> 4 (0.64). The nearest-vertex
  label that followed kept or dropped whole Skyrim triangles, and still
  left holes and skin poking through in game on many clothes.

  Reverted, in game: splitting the fill into one shape per hidden partition,
  each keeping its own partition, hung every save load with Morrowind armor
  in view (black loading screen, main thread rendering, every worker idle)
  although every mesh passed the NaN, partition and bone-limit checks.
  Cutting against every part the record does not list (hands, feet, knees
  included) added 262 lower-thigh triangles under chest-only robes
  (`common_robe_05`) that clipped through the skirt, and changed none of
  the 44 forearm-ring vertices it was meant to reach. A second ARMA per
  knee-covering piece (calves 38 + the ARMO's slots, priority 1, holding
  only the calf fill in its own `_calves` mesh, the main ARMA dropping 38)
  made those greaves invisible in game. What
  replaced it: [the calves stay the body's](#knee-skin).

`PART_PARTITIONS` was measured on `malebody_0.nif`: Skyrim's 34 is only the
ForearmTwist2 ring above the wrist (44 verts), the rest of the forearm, the
upper arm, torso and clavicle are 32; calf-weighted verts are 38 (knee and
ankle parts), foot 37, left hand 33, right hand 59. Groin and upper leg go
to 49, the lower-body section [the body slots](#body-slot-layout) cut from
32. A one-sided piece (gauntlet, bracer, glove, pauldron) takes its own slot
from its armor/clothing type (`MorrowindWearableType`), and a pauldron lists
no coverage, so it hides nothing and carries no fill.

**Fill-only reach (`FILL_REACH`).** A part's skin can lie inside a skin file
its `PART_PARTITIONS` entry does not name; the fill counts that file, the ARMA
claim never does:

- **Groin and upper legs reach the torso file.** The torso/legs cut is
  Oblivion's waist ([body slots](#body-slot-layout)), lower than Morrowind's
  chest border, so a chest-only cuirass hid a strip of torso-file skin that
  the Morrowind reference labels Groin (front) and Upper Leg (hip sides), and
  nothing drew it. Measured on the netch leather cuirass, rays from the body
  axis: with Morroblivion's netch greaves 15–17 of 36 directions saw through at
  z 78–79 (the screenshot's waist hole), with bare legs 9–19 at z 76–79; after,
  0 at both weights. Most hybrid-mode greaves are Morroblivion meshes that
  start at Oblivion's waist, so they never covered it; Morrowind greaves did.
  Groin stays 49-only in the ARMA claim, or greaves would hide the torso.
- **The neck reaches the head.** A closed helm (the Head bit kept) claims slot
  30, and Skyrim hides the whole head mesh, which carries the neck down to the
  collar; Morrowind hides only the head and still draws the actor's Neck part.
  So the head is a skin file (slot 30, `SKIN_FILES`), the plan counts it hidden
  from the Head bit (`head_slots`; the mesh-partition map sends Head to 131),
  and when the Neck shows, its skin is vanilla's own for a head-hiding item:
  the execution hood's `ExecutionHoodNeck`, the head mesh's vertices from z
  109 to 118, skin-tinted with the race's head texture, per gender and race
  (`body_slots.HEAD_NECKS`; the beast-variant pass passes its race). It is
  spliced whole: the Morrowind reference body ends at the Skyrim body's neck
  stub, so its field kept 5 of 106 neck vertices. The helm's occlusion trim
  removes what the helm covers. Steel helm with netch cuirass, rays from the
  neck axis: 27–35 of 72 directions open at z 113–114 before, 0 after.

Vanilla skin is told from underwear and cloth by its shader: every skin shape
of the body, hands, feet and hood files is Skin Tint (type 5), the underwear
overlays and the hood cloth are not (`body_slots.is_skin_shape`).

Helmets: an open helm fills only the Hair part (18 of 58 vanilla helmets), so
the exporter drops the Head bit and the ARMA stops hiding the face
([equipment slots](tes4_export_morrowind.md#equipment-slots)).

### <a id="knee-skin"></a>Greaves and robes leave the calves to the body

A Morrowind part list names the knee apart from the ankle; Skyrim's calf slot
38 holds both. Until 2026-12-22 a knee claimed 38, which hid the calf, so the
converter baked the ankle's skin into the greaves. Boots could not hide it
(every shape of the worn mesh is partition 49), and a strip of it showed on
the outer calf of glass greaves with glass boots. In `Morrowind.esm` 61
records list knees without ankles: 8 greaves and 53 robes.

The knee is now fill-only (`FILL_REACH`): it claims nothing, the body patch's
own Calves addon goes on drawing, and boots hide that addon. Boots without
greaves still fill the bare knee.

The calves file reaches 2.5 units higher than the baked skin did, so on its
own this pushed skin through the back of the glass kneepiece's cuff.
None of the cuff's vertices are under the skin (pushing sunk vertices out moved
0 of them); the calf bulges through the flat faces between them. So
`seat_over_body` casts from the skin inward and pushes out every face it finds
just beneath, rigid parts included, at both weights. Trimming the calves file
instead would leave a hole under every other game's gear.

## <a id="body-splice-surface"></a>The splice clip measures to the source skin's surface

**Code:** `_proximity_mask` in `skin_replacement.py`.

Skyrim body triangles are spliced in where they lie within 3.8 units of the
body skin the armor embedded. Until 2026-12-22 that distance was to the skin's
VERTICES. Fallout's body has edges up to 9.2 units long, so a Skyrim vertex in
the middle of a large triangle was over 3.8 from any corner and its triangles
were dropped: 6 to 66 per raider outfit, the see-through holes in the bare back
of `ArmorRaider01` and `ArmorRaider02`. It is now the distance to the surface.
Sampled effect: 19 of 20 Fallout 3 body pieces with skin gained triangles, 0 of
12 in Oblivion, 1 of 8 in Nehrim (8 triangles).

## <a id="neck-fill"></a>A collar cut for the source game's longer neck

**Code:** `asset_convert/character/neck_fill.py`, `_splice_nif` in `skin_replacement.py`.

The head mesh brings the neck in every game, but Fallout's reaches down to z 105.4 in front and Oblivion's to 106.8,
where Skyrim's ends at 109.3. Boone's and Gob's shirt (`WastelandClothing05`, collar at 106.8) covers the end of
Fallout's neck; fitted to Skyrim's body its collar sits at 108.4, 0.9 under the neck, and the ground showed through the
ring between them. The naked body has the skin that belongs there, but an outfit hides it with slot 32.

An outfit that hides the body therefore gets the band of Skyrim's body within 3.9 units of the neck's edge, the
difference between the two games' necks. It is left out where the armor covers all of it, and trimmed under the collar
like every spliced skin. Morrowind outfits state their neck in the part list and children have their own body.

## <a id="ringed-skin"></a>A patch of skin ringed by kept skin is kept

**Code:** `body_cutouts.py`, `_splice_nif` in `skin_replacement.py`.

Skyrim's female bust and belly stand up to 9.6 units off Fallout's posed skin, past the 3.8-unit clip, so the middle
of the chest and midriff was dropped from outfits that bare them (`ArmorRaider01/03/04`, `OutfitProstitute01/02/03`,
`Underwear`, `PrewarNegligee`): a see-through hole ringed by skin. A dropped patch that touches no border of the body
file (neck, wrists, ankles) and lies within 10 units of the source skin is now kept. Skin under closed clothing
reaches a border, so it still goes; what armor covers is trimmed afterwards.

Skyrim's female body also has openings of its own, one on each breast and round the hips, that only its underwear
shape covers (every rim point within 1.4 units of it; the neck, wrists and ankles are 6-54 away). Those rims do not
count as borders. Where an outfit leaves more than 30% of such an opening bare, the underwear over it is spliced too, as
a vanilla character wears it; without it the bust was see-through above every raider and prostitute top. Only the
bare part and 6 units round it are spliced: the whole briefs lay over 113 square units of the back of
`OutfitProstitute02`'s skirt (30 now), while a cut 1.5 units under the cloth opened 40-unit slits at the waist. Only the
item's own slots are filled (bra 32, briefs 49; `opening_fills`'s `claimed`): the body still draws the others, and
Oblivion's bare-backed shirt (`clothes/lowerclass/03/f/shirt.nif`, 32 alone) had gained a second pair of briefs.

"Covers" means armor within 1.5 units of the point's normal line, from 1.5 under the skin to 6 over it (5 under for
underwear, since a tight garment may sit sunk in Skyrim's larger hips). A kept patch that armor covers is dropped:
keeping them all made skin poke through 42 clothed pieces.

## <a id="skin-patch"></a>Skin over a mostly covered bust

**Code:** `asset_convert/character/skin_patch.py`, `body_cutouts.opening_fills`.

Skyrim's bra-shaped openings (z 95-103 on each side) reach higher than many outfits' cups, so the pre-war negligee
showed a strip of Skyrim's bra above its lace, where New Vegas shows plain skin. Skyrim's texture is painted with
plain, featureless skin inside those openings too. Where armor covers more than half of the opening, the part still bare
is filled with skin: a small grid laid in the skin's own texture map, placed by a thin-plate spline through the skin
around it, so it meets the rim exactly. Where armor covers less (`OutfitProstitute01`'s tape crosses leave 67-73% bare)
the underwear stays.

The patch joins the spliced skin shape. As shapes of their own the patches shared the skin's shader block, and the game
hung in its batch renderer as soon as the negligee was drawn.

## <a id="sunk-armor"></a>Armor sunk in the spliced skin is pushed out over it

**Code:** `seat` in `morrowind_fill.py`, called by `splice_body_geometry`.

Skyrim's back, hips and forearms are fuller than Oblivion's and Fallout's, so tight clothing ended up to 2 units under
the spliced skin, which showed through it: 400 square units of back and arms on Nehrim's four `battledress.nif` gowns,
143 on the female arena raiments. Armor vertices up to 2 units behind the nearest skin triangle are now moved 0.2 in
front of it, as Morrowind pieces already were. On the 48 worst Oblivion and Nehrim pieces 45 improved (400 -> 55,
143 -> 50, 84 -> 2.5) and none got worse.

Pushing whole faces out as well (what `seat_over_body` does) was tried and dropped: it raised a layer hidden behind
the open neckline of `middleclass/01/f/shirt.nif` through the chest and dented the hem of Sheogorath's gown.

## <a id="spliced-skin-colors"></a>Spliced skin keeps the body's vertex colors

**Code:** `_take_colors` in `skin_replacement.py`.

Every skin shape in Skyrim's body, hand and foot files has vertex colors, all white, and its shader sets
`SLSF2_Vertex_Colors`. The splice copied the shader and not the colors, so the flag named data the shape lacked. No
visible fault was traced to it: the white or blue skin on the enchanted arena raiment is the item's
[enchantment glow](../audits/worn_armor_sweep_2026-12-22.md#enchantment-glow).

## <a id="body-splice-files"></a>Which body file replaces a source skin shape

**Code:** `body_nifs` in `skin_replacement.py`.

The skin's texture names the file (`upperbody`, `leg`, `hand`, `foot`), but Oblivion textures whole legs, and Nehrim
whole torsos, with `footmale.dds`/`footfemale.dds`. Taken literally the splice brought back only Skyrim's feet:
`LowerPants07/08` floated above bare feet with no calves, and the male arena raiment had no legs. So a hand or foot
texture also draws from the body file when the piece claims slot 32 or 49 (it hides that body, so what the source
showed of it must come back), or when its bones are torso bones. Gauntlets and boots claim neither, and keep to the
named file: calf skin baked into boots would show through greaves.

The same feet texture also paints bare hands: the male Leather Bracers, wrist irons, Fur, Orcish, Blackwood and MQ15
bracers, the arena raiments, and the Shivering Isles robes, shirts and finery (22 meshes of Oblivion, 9 of Nehrim). They
were worn with no hands at all. Foot skin with vertices on the finger bones therefore draws from the hands file; every item
using these meshes claims the hand slot.

Fallout paints the feet on the body texture (`UpperBodyMale.dds`), and Skyrim's body file ends at the ankle, so an
outfit showing bare feet got none: Little Lamplight's sandals walked on their own below cut-off ankles. A body-textured
skin with vertices on the toe bones therefore draws from the feet file too. That is 21 worn meshes of Fallout 3 and 31
of New Vegas (children's outfits, raider armor 03 and 04, Doctor Li, the 1950s dresses, underwear) and none of
Oblivion's 968, whose toe skin always carries a foot texture. Skyrim's foot is larger than a child's
shoe and showed through it, so such a foot is drawn onto the source's own foot skin (`_shod`), which its shoe was
modeled around, and eases back to Skyrim's over the top 4 units, where it meets the leg.

## <a id="split-gauntlets"></a>Oblivion gauntlets split into a left and a right item

**Code:** `tes4_export/gauntlet_pairs.py`, `core/gauntlet_option.py`, `asset_convert/character/hand_pairs.py`.

Optional and off by default (Settings > Gauntlets in Oblivion and Nehrim, `--split-gauntlets`, config key `splitGauntlets`). It covers
Oblivion, Nehrim and the plugins that depend on them. Fallout is left alone, and Morroblivion's compatibility patch
already splits its own pairs.

The split is the last thing an export does: it rewrites the exported text. The import, meshes, scripts, outfits and
dependent plugins then see ordinary one-sided gloves (`MorrowindWearableType`), as they do in Morroblivion mode.

- **The item.** The authored record becomes the right hand and keeps its FormID, EditorID and enchantment, so whatever
  asks about the item still finds it. The left hand is a new record without the enchantment, which would otherwise count
  twice. Weight, value and armor rating are halved, the odd point going to the right.
- **Who holds it.** Actors, creatures and containers get both hands. A leveled list gets a "use all" list
  (`TES4HandPair<FormID>`), so one roll still gives one pair.
- **Placed pairs.** The left hand is a new reference level with the right one, along the model's x or y. A pair leaning on
  something would otherwise have one hand inside the table. The hands part evenly around the pair's middle, on the sides
  where their hulls come nearest (iron: 10 units with the left hand on the one side, 15 on the other), so neither hangs
  over a shelf's edge. They start 2 units apart and 2 above the pair's bottom: each half's collision reaches 0.7 units
  past the glove, and hands that touch at the start are thrown apart.
- **Scripts.** `additem`, `removeitem`, `equipitem` and their variants are repeated for the left hand. The added line ends
  in `;TES4 left hand`, which `scro_refs.py` skips when it matches source lines to compiled statements.
- **What stays whole.** Items with a script, quest items, items a record other than a script names (a bound weapon's
  effect, a package's target), and meshes that do not separate into two hands.

New FormIDs are hashed from the authored one and stay under the plugin's highest id, so no other generated id moves.
`_HAND_PAIRS.json` beside the records lists what split. A dependent plugin reads its masters' tables, and the Choose
screen compares the file with the option to know which plugins to convert again.

| Export | Items split | Whole | Actors, containers | Leveled lists | Scripts | Placed pairs |
|---|---|---|---|---|---|---|
| Oblivion.esm | 128 | 3 | 555 | 67 | 8 | 79 |
| Nehrim.esm | 171 | 1 | 665 | 17 | 4 | 76 |

Each half hides its own [forearm](#forearm-slots).

## <a id="split-skyrim-gauntlets"></a>Skyrim's own gauntlets split by the body patch

**Code:** `tools/creature/patch_gauntlets.py`, `asset_convert/character/gauntlet_files.py`.

Optional and off by default (Settings > Gauntlets in Skyrim and Enderal, `--split-skyrim-gauntlets`, config key
`splitSkyrimGauntlets`). It does to the user's Skyrim load order what `--split-gauntlets` does to a converted game, on
the winning version of every record:

- The original record becomes the right hand (slot 59), so quests, conditions and the enchantment stay with it. The left
  hand (slot 33) is new. An enchanted pair made from a template uses the template's plain left hand.
- Containers, actors, outfits and leveled lists give both hands. Formlists are left alone: vanilla's three pair up with
  other lists by position.
- A recipe becomes one per hand and shares the ingredients, the odd one going to the right. Improving at a workbench
  costs its full material per hand. A recipe that uses up a pair takes both hands.
- Placed pairs get their left hand beside them, inside copies of the winning CELL and WRLD records. WRLD copies leave
  out `OFST` and `RNAM`, which index into their own file.
- Each worn model is split by its bones, each weight file by its own, and the halves must match in size because the game
  blends the two files. (Vanilla's first-person glass, Forsworn and Thalmor gloves list their vertices in a different order
  in each weight file.) BodySlide's morph file (`BODYTRI`) is renumbered to the vertices each half keeps.

<a id="split-leveled-references"></a>**References that place an item from a leveled list** (`XLIB`; 106 in vanilla can
place gauntlets) take a single item, and the engine gave them nothing when the entry chosen was the list giving both
hands: three of four spots shot in game were empty. They name a copy of their list that gives right hands, and get a
reference beside them with the left-hand copy when the list gives nothing but gauntlets (102 of 106), spaced for the
largest it can give. Each hand is chosen on its own, so a list of several materials can place an unmatched pair. A quest alias makes one item from a list the same
way: the gauntlets of a list with nothing else (the Nightingale set's) stay pairs, and a mixed one (one in vanilla, the
bandit loot of `WE25`) gives right hands wherever it is used.

A ground half built from the worn model (15 of vanilla's 48) hangs from the original ground model's `BSFadeNode` root,
drops bare-skin fingers, and has its shader's skinned flag cleared: with that flag on an unskinned shape, Hide gauntlets
lay on the table and drew nothing.

An item stays a pair when it is unplayable, has a script, is named by a script property or a quest alias, or when a
model has unskinned parts, a piece reaching both hands, or cannot be read. In vanilla all 165 worn models and all 50
ground models split, and no triangle is weighted to both arms.

The patch with this option is not light (ESL): a light plugin has too few FormIDs for hashed ones, which are what keep
ids the same when the load order changes.

## <a id="exact-skin-cut"></a>Exact cut along a reference body's part border

**Code:** `asset_convert/character/mesh_cut.py`.

A reference body fitted onto the Skyrim body labels every one of its
vertices with the part it belongs to (Morrowind: the INDX slot, `mw_slot`;
Oblivion: the Skyrim slot of the body file it came from, `ob_slot`). A Skyrim
point's field is its distance to the reference triangles in a label set less
its distance to the rest, so the zero line is the reference body's own part
border. Skyrim triangles straddling it are split at the edge crossings, every
vertex attribute (position, normal, UV, skin weights) interpolated there, so
the kept side ends exactly on the border.

The nearest-vertex test it replaces kept or dropped whole Skyrim triangles:
the kept skin's edge wandered a triangle either side of the part border,
leaving holes on one side and skin poking through armor on the other.

## <a id="body-slot-layout"></a>Skyrim body slots shared by all three games

**Code:** `asset_convert/character/body_slots.py`,
`tools/creature/patch_body_slots.py`.

| Slot | Body section | Skyrim | Oblivion | Morrowind |
|---|---|---|---|---|
| 32 | torso, forearms (34 left, 60 right) | cuirass, clothes | upper body | cuirass, shirt, robe |
| 49 | pelvis, thighs, calves (38) | slot-32 items, by the patch | lower body | greaves, pants, skirt, robe |
| 33 | left hand | gauntlets | hands | left gauntlet, bracer, glove |
| 59 | right hand | gauntlets, by the patch | hands | right gauntlet, bracer, glove |
| 57 / 58 | none | -- | -- | left / right pauldron |

49, 57, 58 and 59 are the CK wiki's recommended mod nodes (pelvis primary,
shoulder, left arm, right arm); 44 is face/mouth there, so the lower body left
it. Pauldrons rest on the shoulders and hide nothing.

An equipped item that claims a skin addon's first (lowest) slot drops that
addon whole; any other slot it claims hides only that partition of the file
(`morrowind_coverage.hidden_skin`). Vanilla gloves (33 + 34) and boots
(37 + 38) leave `NakedTorso` (32/34/35/36, its file holding 38 too) drawing
bar the forearm ring or calves, while a Morrowind chest-only cuirass (32
alone) took the forearm ring with the torso in game. So each independently
hidden section is its own file and addon: torso (32 + 34) and legs (49 + 38)
from the body, left (33) and right (59) from the hands, first person
included, and the calves (38) are a third body file and addon. A partition
draws only where its own addon claims the slot (vanilla `NakedTorso` claims
38 for the calves its file holds): a Legs addon on 49 alone left naked calves
invisible, and one on 38 + 49 made 38 its first slot, so boots dropped the
whole leg skin and greaves carried calf skin over boots. The
earlier patch cloned NakedTorso into Thighs/Calves addons that still pointed
at the unsplit vanilla body, whose thighs are partition 32, so pants hid the
Thighs addon while the torso addon went on drawing the legs.

An addon draws only when its slots share a bit with its ARMO's own slots, so
the patch also gives each skin ARMO 49 / 59 (not 38: `SkinNaked` itself lists
only 30/32/33/37 while its addons carry 34/38). Measured on Skyrim.esm: of
4298 ARMO -> ARMA links, 23 share no bit, and every one is an addon for a
race the ARMO is never worn by (`NakedDogAA` on horse skins,
`NakedTailArgonian` on `SkinNaked`). Without the skin bits the split Legs and
RightHand addons -- and the old Thighs/Calves clones -- never drew: naked
actors showed no legs and no right hand.

In first person a slot also has to be in the RACE's own BOD2: the addon
loop at 1.6.1170 RVA 0x213430 (reached from `TESObjectARMA::
InitWornArmorAddon`, 0x2775d0) tests `race + 0x60` (its
`BGSBipedObjectForm`) per slot for the first-person biped only. Every
playable race lists 32/33/34/36/39/61, so slot 59 -- skin, gauntlet or
glove -- never drew in first person. The patch gives every race listing 33
slot 59 too, and the pauldron slots 57/58: Morrowind pauldrons carry a
first-person model, yet never drew there (confirmed on the headless
instance: bonemold pauldrons absent during a sheathe, present after the
patch). Vanilla Skyrim, Dawnguard and Dragonborn put no ARMO or ARMA in
57/58. Nothing else is added: an addon with no first-person model falls
back to its third-person one, so adding 49 would put greaves in the
first-person view. A race override is only as late as the patch: a mod
overriding the races later in the load order takes 59 away again, so the
patch is built over the whole load order and loads last. Every FormID a
race holds is translated into the patch's master list (xEdit's RACE
definition: FormID lists, the ATKD attack spell at offset 8, alternate-
texture lists). Records wait in their own plugin's master space until the
final master list is known: a real load order merges more than 255 masters
before the unreferenced ones are dropped, and renumbering early overflowed
the 8-bit index (`struct.error` in `pack_record`).

The waist is cut along the border between Oblivion's `upperbody` and
`lowerbody` fitted onto the Skyrim body; the hands split by the side of the
bones each triangle is weighted to.

### <a id="added-presets"></a>Race menu presets a converted plugin adds

**Code:** `patch_body_slots.py` (`_added_presets`, `list_presets`)

Converted plugins are left out of the patch, yet the patch overwrites every playable race. A plugin that adds a
preset to a race (Redguard's Cyrus) lost it that way. Its own `RPRM` entries now go after those of the race's
load-order winner, and the plugin becomes a master of the patch. A test instance without that plugin gets a patch
built over Skyrim.esm alone (`body_patch_for`), since the game loads no plugin whose master is missing.

### <a id="forearm-slots"></a>Each arm has its own forearm slot

**Code:** `body_slots.split_arms`, `ARMA_BODY_COVERAGE_EXTRA`,
`morrowind_coverage.PART_PARTITIONS`.

Skyrim has one forearm slot (34) for both arms, so a left gauntlet claiming it bared the right wrist. Now 34 is
the left forearm and 60 the right, as 33 and 59 are for the hands. Nothing in vanilla or a converted plugin used 60 but
Fallout's Body AddOn 3 (one addon each in FO3 and FNV), which moved to 54.

- The body's forearm ring is cut by the side of the bones, like the hands. The torso addon claims both slots.
- A gauntlet claims the forearm of each hand it covers; cuirasses claim both. Races gain 60 so it draws in first person.
- <a id="no-clothing-copies"></a>**Skyrim's clothing models are never copied or changed** (user, 2026-12-30: the gauntlet
  option touches gauntlets alone, and the patch changes nothing else). Their sleeves stay one partition, 34, for both arms:
  a left gauntlet worn alone hides both sleeve ends, and a right one worn alone leaves its sleeve showing.
  **REVERTED:** from 2026-12-25 to 12-30 the patch shipped a copy of every sleeved model with its forearms apart. Partitions
  were rebuilt at 18 bones, which cut the `_0` and `_1` files of `farmclothes03/farmerrobef` and both Briarheart torsos into
  different pieces; the engine blends the two files, and Gerdur's dress tore open.
- Converted clothes and cuirasses keep their sleeves in the torso partition.

## <a id="split-pair-gauntlets"></a>Two-handed wearables split into left and right halves

**Code:** `body_slots.write_hand_side`, `asset_convert/character/hand_pairs.py`.

Morroblivion replaced each Morrowind left/right pair with ONE two-handed item.
The gap patch splits that item's meshes back into halves
([why](tes4_export_morrowind.md#split-pairs)).

- **Worn models split by bone side**, the same rule the split skin hands use:
  a triangle goes to the right when two of its vertices weigh most on a
  ` R ` bone. Measured on the 21 pair items' worn models: every triangle falls
  cleanly to one side (steel: 446/446, 277/277, 1374/1374 across three
  shapes; no mixed triangle anywhere). Dark Brotherhood's worn model holds
  only a right hand (651/0) and Bound Gauntlets name no model, so neither
  splits; their left stays the vanilla piece.
- **Ground models are halved too** -- see below.

Each half converts like any worn piece: the record's `MorrowindWearableType`
gives it slot 33 or 59 in `_classify_wearable`.

### <a id="split-names"></a>Names of the halves

Each half is one glove, so its name loses the pair's plural: "Leather Gauntlets" gives "Leather Gauntlet (R)" and "(L)"
(`_PAIR_WORDS` in `tes4_export/gauntlet_pairs.py`; the user, 2026-12-26). A name without one of those words, such as
"Manacles", keeps its own and gets the letter.

### <a id="split-pair-ground-models"></a>Ground models: split by piece, else built from the worn hand

**Code:** `asset_convert/character/ground_halves.py`.

Each half is written as `armor\split\<model>_left_gnd.nif` / `_right_gnd.nif`
(the `gnd.nif` ending makes it convert as a ground model).

- **A piece names its hand through its texture.** The ground model's pieces
  (welded connected components) share UVs with the worn model, so matching
  vertices by UV gives exact correspondences, and a rigid fit onto the worn
  LEFT hand either keeps the piece's handedness (a left) or needs a mirror (a
  right). Earlier attempts that guessed correspondences failed: handedness by
  third moments was undecidable, and nearest-point ICP separated the sides by
  only 1-4%. With UV correspondences the margins are 1.6x to 4,587x (fit error
  of the wrong hand over the right one; Netch 1.6x, bear 1.8-2.1x, Daedric Lord
  22x and 4,587x, High Indoril 133x).
- **Split only when every piece names a hand and both hands are there.**
  Geometry cannot prove a model shows ONE gauntlet: a second gauntlet with its
  own UV layout, stacked or end to end, looks the same. So anything that does
  not divide cleanly is rebuilt instead. Of the 19 pair entries, 5 split
  (Daedric Lord, bear, snow bear, Netch, and High Indoril, whose ground model
  is its worn mesh), and 14 are rebuilt:
  - Helseth and Indoril: both pieces fit as LEFT hands (12x, 35x);
  - the iron-based family (iron, ice, Skaal, silver, Morrowind Imperial): both
    fit as left;
  - AUWolf: one RIGHT gauntlet in two pieces (2,326x, 4,595x);
  - bonemold: both pieces fit as right;
  - steel: two stacked copies whose small pieces share no UVs with the worn
    model;
  - AUSteel: shares no UVs with its worn model.
- **Rebuilt halves come from the worn model's hand**: the worn model baked to
  its bind pose ([bake](#skin-bind-pose-bake)), bare-skin shapes
  (`is_body_skin_geometry`, e.g. dwemer's `handmale.dds` hand) left out, the
  hand's triangles unskinned. Oblivion's worn meshes sit in a T-pose (hands at
  x = +-52.5, z = 99, long axis along X, thinnest axis vertical, palms down),
  so the half is laid flat on its principal axes with the thinnest one kept
  pointing at +Z: back of the hand up, the same way for both halves.
- **Every half rests on the ground plane, centered**, and gets ONE convex
  body over its own geometry. The source ground model's collision covered
  both gauntlets: one hull, a capsule list, a transformed box list, or two
  bodies joined by a hinge (Netch, bear). The half keeps the source's rigid
  body (mass, layer, material) and swaps in the hull, written in Oblivion
  Havok units, so the ordinary collision conversion scales it and splits it
  into tighter pieces like any Oblivion clutter hull. A source without
  collision (High Indoril's worn-as-ground mesh) stays without.

### <a id="skin-bind-pose-bake"></a>Baking a skinned mesh to its bind pose

**Code:** `skin_retarget.bake_geoms_to_bind_pose`.

<a id="bind-to-source-rest"></a>**A file whose nodes are in another pose binds to the source skeleton's rest.** The
engine skins to the actor's skeleton and ignores the bone nodes a wearable carries. New Vegas's `prosmale03` carries
nodes in Oblivion's arm pose (hand 15.8 units off) around a bind made for Fallout's, so baking onto its nodes lifted
its arms and the pose then left them there: no elbows, bracelets floating beside the wrists. Every other worn mesh of
the four games (2,345) has its nodes within 4 units of rest and keeps them: taking the rest for those too moved 427
New Vegas meshes by 0.1-3 units and made 41 pieces poke more.

A vertex's bind pose is its stored position blended over its bones'
`B_i @ W_i`: B_i the bone's skin transform, W_i the bone's world transform.
A shape whose blend equals its stored coordinates (within 1e-3) and whose node
and overall skin transforms are both identity is left byte-identical. Every
other shape stores the skeleton-space result directly, with node transform G
and overall skin transform S reset to identity and each B_i = inv(W_i) -- pushing
it back through inv(G) would have the renderer apply G twice, observed as a
rest pose shifted by exactly the node translation (102.45 / 71.58 units) on
meshes whose nodes sit off the origin.

<a id="skinned-shape-node-ignored"></a>**The engine ignores G and S on a
skinned shape.** NifSkope (`glmesh.cpp`) draws `G @ S @ B_i @ W_i`, and the bake
used that. Almost every shape authors S = inv(G), so the two cancel and both
formulas agree. Where they do not, the source game shows which one it uses.
Measured as each formula's median distance from a vertex to its dominant bone
(and, for the sleeves, against the suit's other Pip-Boy sleeves):

| Shape | G translation | `B @ W` | `G @ S @ B @ W` |
|---|---|---:|---:|
| FO3 `powerarmorcomplete` `Arms` | (2.3, 13.2, 9.5), S identity | 16.4 | 20.1 |
| FO3 combat armor F `Upperbody02` | (-42, 13.8, 0) | 13.3 | 45.6 |
| FNV `bennysuit_f` `Benny_PipBoyOff` | (16, 0, 0) | left forearm, x -47..-28 | elbow, x -31..-12 |
| FNV `encofficerbattlearmor` `pipboyoff` | (0, 8.5, 0) | y -7.5..3.3, on the arm | 8.5 in front of it |

So `B @ W` is the engine's rule: the shape's node and overall transforms are
dead data. The old bake kept G on the power armor's `Arms` (S identity, so the
blend equalled the stored coordinates and the shape counted as already baked).
In game every plate sat offset by G in its bone's frame: with the arm lowered,
the upper-arm and forearm plates stood out from the shoulders like wings and
the bare forearm showed. Census of skinned worn and character meshes where G
and S do not cancel: Fallout 3 32 shapes in 25 files, New Vegas 44 in 35,
Oblivion 6 in 4 (three ground models and an amulet, offsets 0.1-4).

## <a id="morrowind-hand-weights"></a>Morrowind hands and forearms take the Skyrim skin's weights

**Code:** `asset_convert/character/arm_weights.py`.

Morrowind's hand has three finger chains (`Finger0/01`, `Finger1/11`,
`Finger2/21`) rooted inside the palm, and its forearm has no twist bones.
Renamed onto Skyrim's bones, a converted glove disagreed with the Skyrim hand
skin under it (nearest vertex, `0commonugloveuleftu01_1` vs `malehands_1`):
46 palm vertices on `Finger20` where Skyrim has `Hand`, finger vertices on
`Finger21` over Skyrim's index and ring fingers, and the iron gauntlet's cuff
(74 vertices) on `Forearm` where Skyrim twists `ForearmTwist2`. In game the
fingers and lower arm were mangled, worst in first person, where the hand
animates most. Each vertex's share on a hand, finger or forearm bone now
takes the weights at its closest point on the Skyrim body and hand skin
(barycentric over that triangle's corners); bones the piece lacks are added
at their Skyrim rest frame. A first cut blended the 4 nearest skin vertices,
which mixed neighbouring fingers and left the gauntlet fingers still
mangled in game. It runs after the bones are placed and before the bind
data is rebuilt.

Reverted, in game: merging each Morrowind finger chain onto the mean of the
Skyrim fingers under it (the common glove's `Finger21` lies across index,
middle and ring: 14/14/12 vertices) plus one smoothing pass looked worse
than the plain closest-point weights. The glove itself sits 0.2-0.6 units
off the Skyrim hand, so the fit is not what mangles the fingers.

## <a id="forearm-skin-weights"></a>Every source's forearms and hands take the Skyrim skin's weights

**Code:** `arm_weights.reweight_arms` with `is_forearm`, from `skin_retarget._reweight_arms`.

Oblivion's `Bip01 L/R ForearmTwist` and FO3/FNV's `Bip01 L/R ForeTwist` are
renamed onto `NPC L/R ForearmTwist1`, but the Skyrim skin a sleeve end covers
rides mostly `ForearmTwist2`. Nearest Skyrim skin vertex vs the converted
sleeve's wrist ring, male, weight 1:

| Piece | Sleeve end | Skyrim skin under it |
|---|---|---|
| FNV vault suit (`Arms`, `PipBoyOff`) | Twist1 0.76, Hand 0.19 | Twist2 0.69, Twist1 0.28 |
| Oblivion upper-class shirt 01 (`Arms`) | Forearm 0.34, Twist1 0.33, Hand 0.33 | Twist2 0.69, Twist1 0.26, Forearm 0.05 |

In the source game the sleeve and the body under it follow the same bones, so
they turn together. Converted, the body is Skyrim's own skin, so the two come
apart whenever the forearm rolls or the wrist bends. (The vault suit's skin
showing through its cuffs in the idle pose was a separate defect, the sleeve
sitting inside the arm: [FNV sleeve push](asset_convert_falloutnv.md#fnv-push-clearance).
Reweighting alone left that unchanged in game.) Every non-Morrowind piece now gets the Morrowind treatment
([above](#morrowind-hand-weights)) on the forearm, its twists and the hand only:
each vertex's share on those bones becomes the weights at its closest point on
the Skyrim body and hands. Bones are matched by the Skyrim bone each source
bone is renamed onto, so FNV's `ForeTwist` counts as `ForearmTwist1`. The
upper arm and fingers keep their authored weights. Rigid Prn pieces (the
Pip-Boy device) are not touched.

After: the vault suit's wrist ring weighs Twist1 0.47 / Twist2 0.30 / Hand 0.21
against the skin's 0.48 / 0.31 / 0.18 (body and hands, nearest vertex).
Same-tree A/B on Oblivion's iron and leather sets and upper-class outfit 01
(26 meshes): no vertex moves; weights change only on the 10 cuirasses,
gauntlets and shirts. Headless instance, before/after: Oblivion shirt, iron
and leather cuirass with gauntlets show no visible change in the idle pose.

## <a id="morrowind-pauldron-fit"></a>Morrowind pauldrons are pushed out evenly and skinned like the shoulder

**Code:** `asset_convert/character/morrowind_pauldron.py`, called from
`retarget_skin_to_skyrim` after the arm reweight, only for a mesh authored
for slot 57/58 (a pauldron record's sided slot, `morrowind_coverage.SIDED_SLOTS`);
the placement half is `RestSkeleton.place` and `centring` in `morrowind_armor.py`.

A Morrowind pauldron is two or three rigid parts: clavicle (INDX 23/24),
upper arm (13/14) and, on iron, steel, glass and ebony, an elbow plate
(forearm, 11/12). The assembler hangs each on its one bone as a Prn piece.
Measured on all 34 Morrowind pauldron meshes against the Skyrim male body:
17.8% of their vertices sat inside the skin at rest, as deep as 5.1 units.
The Skyrim arm is not a scaled Morrowind arm: it is thicker overall
(thickness ratio 1.13 upper arm, 1.16 forearm) and far thicker at the biceps
and elbow, where a part needs 1.5-2.2x its radius to clear.

The fit keeps each part's shape and never follows the skin's bumps:

- **Shoulder parts hang from the shoulder joint.** The Skyrim clavicle bone
  starts at the sternum (Y = +2.5) and runs back to the shoulder (Y = -5.2),
  about 34 degrees off sideways; Morrowind's runs nearly straight out. Turning
  a clavicle part onto the Skyrim bone (as every other part is) swung it 27
  degrees toward the back and 12 up. A `_SHOULDER_SLOTS` part keeps its
  Morrowind turn and its offset from the shoulder joint instead.
- **Arm parts are centred** on the Skyrim arm (`centring`: the Skyrim arm's
  centre minus the placed Morrowind arm's, across the bone; 1.7 units on the
  upper arm, 1.8 on the forearm). A grid search over further sideways shifts
  found no better centre.
- **Push.** Each bone's parts move straight out from the arm's centre line by
  one smooth field, `a(t) + b(t) cos(angle) + c(t) sin(angle)` with `a, b, c`
  quadratic along the bone: the least such field (linear program) that leaves
  every visible face `PAULDRON_MARGIN` clear of the skin weighted to that bone.
  - Visible means not covered by armor within `COVER_REACH` further out (a
    plate's inner wall, a sleeve under the shoulder plate) and not inside the
    placed Morrowind reference arm (`reference_arm`): elbow-plate caps sit 0.9
    units from the bone, inside any arm, by design.
  - Faces the bone passes through are inside the limb and ignored.
- **Layers.** Parts keep the order they were authored in. Bones are pushed
  innermost first (most faces under another bone's part). A face under a
  bone's part already placed caps the push at its gap less `LAYER_GAP`; a
  face under a later bone's part obliges that part to move out at least as
  far. Without it, ebony's upper-arm plate (pushed 3.4 units on average)
  came out through its shoulder plate, which sat only 1.4 units above it,
  and a cap alone left no field that also cleared the skin.
- **Each part fits its own arm.** Some records list parts for both arms
  under one sided slot (Arktwend's `0tatessrightspauldron`,
  `0jarkschulterplatterechts` carry left upper-arm parts); the side, skin,
  Morrowind reference and weights come from each part's own bone.
- **Skinned parts.** A pauldron part that is a skinned rig (Arktwend's Dark
  Brotherhood upper arm, 3.4 units deep in the arm unfitted) joins the same
  push and keeps its own weights.
- **Weights.** Each rigid piece's vertex takes the weights at its closest
  point on the Skyrim skin (`arm_weights.blended_weights`), smoothed
  `WEIGHT_PASSES` (16) times over the parts' welded mesh, keeping 4 influences.

Measured on six right pauldrons (chitin, iron, bonemold Gah-Julan, steel,
Indoril, Imperial): skin vertices poking through (armor within 3 units under
them, none within 12 above), rest / arm out 50 / out 80 / forward 60:

| Fit | Poke | Note |
|---|---|---|
| none (centred only) | 407 / 360 / 356 / 411 | |
| uniform scale 1.2 | 254 / 213 / 217 / 301 | |
| uniform scale 1.35 | 182 / 138 / 166 / 246 | |
| uniform scale, least clearing all faces | 54 at rest | every bone hit the 2x cap; the plates also grew past the elbow |
| smooth radial factor field | 81 / 91 / 74 / 108 | mean factor 1.6-1.9x: faces near the bone need huge factors |
| smooth push, shortfalls allowed (<2%) | 89 / 113 / 107 / 107 | skin showed through the iron sleeve |
| smooth push, every visible face | 71 / 66 / 67 / 92 | an upper-arm plate came out through its shoulder plate |
| **the same, parts kept in their layers** | **75 / 67 / 69 / 90** | shipped |

Over all 34 Morrowind pauldrons, vertices inside the skin fell from 17.8% to
4.4% at rest and from 20.3% to 5.2% posed; what stays inside is linings and
caps hidden by design. What pokes through is mostly the armpit and the elbow crease, under the parts'
open ends. In z-buffered renders (`tools/nif/nif_render.py`) no skin shows
through the plates at rest; the upper-arm plates are visibly larger.

Earlier designs, dropped: pushing every vertex along its own skin normal
(tore pieces where neighbours' nearest skin was arm on one side and torso on
the other); a dominant-neighbour vertex push (form-fitted the parts and,
measured at vertices only, left skin poking through the faces); posed pushes
(ran away to 8-25 units); a membrane or least-squares surface (a tube cannot
inflate under vector Laplacian smoothing).

Smoothing the weights trades bending against clipping. Over the right pauldrons:

| Passes | Posed inside | Edge strain p95 |
|---|---|---|
| 0 | 0.8% | 29% |
| 4 | 1.5% | 24% |
| 16 | 2.0% | 18% |
| 64 | 3.5% | 14% |
| 256 | 4.7% | 8% |

For scale, the same poses stretch the Skyrim body's own shoulder skin
55-85% and the vanilla steel cuirass's shoulder fur 61-90%.

## <a id="morrowind-arm-segments"></a>Morrowind sleeves sit on Skyrim's arm segments

**Code:** `asset_convert/character/morrowind_arm_fit.py`, called from
`retarget_skin_to_skyrim` after Phase B; `SLOT_RESERVED_PARTS` in
`morrowind_coverage.py`.

The Morrowind pose cache turns the arm into Skyrim's rest pose but keeps
Morrowind's joints and bone lengths: posed, the right shoulder sits 6.4 units
off Skyrim's, the elbow 8.9, the wrist 5.4, and the upper arm is 18.1 long
against Skyrim's 22.8. (That was the searched pose for the whole arm. The [wear pose](#morrowind-wear-pose)
now puts the forearm and hand on Skyrim's joints, so only the upper arm is seated here and weight below the
elbow counts as arm already in place.) A robe sleeve (radius ~5.5) therefore hung beside the
Skyrim arm and swung about a joint 9 units away (mangled in game), and the
wrap's correction crumpled it further (52% of `0commonurobeu02` sleeve edges
off by >15% vs the T-pose source). Each vertex's upper-arm and forearm share
is now carried from its posed bone onto the Skyrim segment: pivot onto
Skyrim's, bone direction turned onto Skyrim's, stretched to Skyrim's length
(`stretch_along`, shared with `RestSkeleton.stretch`). Morrowind joins torso
and sleeve with a hard seam (100% `Spine2` beside 100% `UpperArm`), so the
move is scaled by the arm share smoothed over bind space (`SEAM_SIGMA` 3.0);
a torso vertex near the seam borrows its arm neighbours' move. Measured
against Morrowind's own posed robe: sleeve edges >15% fell 42.7% -> 26.7%,
worst seam edge 86% -> 76% (sigma 1/2/4 gave 170/96/67% worst, 22/24/28%
over). Magic robe 40.1% -> 25.6%; cuirass and glove unchanged within 0.6
points. Confirmed in game.

Every skinned shape joins that easing, not only the shapes with arm bones.
A Morrowind garment is several shapes, and a seam is often welded ACROSS two
of them: `common_robe_05`'s sleeve shape (`Tri chest 3`) and upper torso
(`Tri chest 2`) share 18 shoulder vertices, all 100% `Spine2` on both sides.
Easing only the arm-bearing shapes moved the sleeve shape's copies 1.6-2.6
units toward the arm and left the torso's in place, so every Morrowind robe
showed a step at the shoulder in game. A shape without arm bones adds no move
of its own but takes the eased move of its neighbours, so coincident vertices
move alike. Isolated A/B over the 334 Morrowind.esm worn meshes: 144 change,
meshes with a welded pair split by more than 0.1 fall 72 -> 3 (gauntlet
cuffs 3.0 -> 0, robes 2.6 -> 0); the 3 left are single collar vertices whose
two sides carry different authored weights. Spacing between nearby vertices
on different shapes, against the source: 8 meshes closer, none worse by
more than 0.05 (mean 1.904 -> 1.896).

Robes and skirts also cover their equip slot's fixed parts (OpenMW
`npcanimation.cpp`: a robe reserves groin, skirt, legs, knees, upper arms,
forearms and cuirass; a skirt groin and legs), so no skin fill is baked under
the sleeves; the record's part list alone left Skyrim arm skin poking through.
The weight copy in `arm_weights.py` now covers the upper arm too, so a
sleeve spreads over Skyrim's upper-arm twist bones as vanilla robes do.

## <a id="morrowind-wear-pose"></a>Morrowind wear pose: solved, not searched

**Code:** `tools/generators/morrowind_wear_pose.py` (builds `wear_pose_morrowind[_female].json`),
`asset_convert/character/morrowind_pose.py`, `skin_retarget.pose_vertices`.

The animation search scores joint positions over the poses Morrowind animates. Its best frame left the
right elbow 8.9 units off Skyrim's, the wrist 5.4 off and 27 degrees turned, the finger bases 3.0-6.2 off
and 33-64 degrees turned, the knee 10.3 and the hip 7.2 off. The body fit then projected the hand onto the
wrong sides of Skyrim's: gloves sank into the hand and cuffs stood beside the forearm.

The wear pose keeps the searched clavicle and upper arm and solves the rest:

- **Hand and fingers** by landmarks of the two bare hands. Morrowind's `Finger1` is the index finger and
  `Finger2` carries middle, ring and little, so each bone is fitted (Kabsch) to the stretch of finger curve
  its mesh covers, with a point toward the back of the hand at each sample to fix the roll. Residual
  0.27-0.93 units.
- **Forearm, thigh, calf, foot, trunk** put on Skyrim's joints and turned onto its directions. The forearm
  takes half of the hand's roll, having no twist bone.
- **Lengths** by `pose_wearable`: calf 37.4 against 28.0, thigh 32.5 against 35.6, trunk 37.9 against 44.2.

**Short cuirasses.** Morrowind's cuirass hem (z 79.6-81.5) overlaps its greaves (top 86.5) by 5-7 units.
Rigid greaves were moved onto Skyrim's pelvis, 7 units lower, while the skinned cuirass stayed at 78.8, so
every cuirass and shirt showed the midriff. The trunk segment (pelvis to neck) carries both.

The leg joints need the trunk: with the hips left in place the exact legs sheared skirts (edges stretched
over 60%: 1.1% before, 6.2%), with the trunk moved too 0.5%.

NPC clips still retarget by the searched pose (`SEARCHED_POSE_MORROWIND`), so animations do not change.

**Not for Oblivion or FO3/FNV.** The same exact pose on their caches fitted no closer and distorted more
(Oblivion gauntlets 3.3% -> 15.0% of edges over 25%, cuirasses 10.1% -> 11.8%; FNV outfits 22.4% ->
25.8%): their searched poses are already within 0.3-3.8 units.

**Reverted:** the exact upper arm. It left a square step at the shoulder of capes and robes, whose torso side
is weighted wholly to `Spine2`; the eased seat ([below](#morrowind-arm-segments)) keeps it smooth.

## <a id="fitted-rigid-parts"></a>Morrowind's rigid hand, forearm and leg parts take the body fit

**Code:** `_FITTED_SLOTS` in `asset_convert/character/morrowind_armor.py`.

Morrowind hangs bracers, greaves, pants, boots and shoes as rigid parts. Hung on the Skyrim bone they missed
the flesh, which lies elsewhere around Skyrim's bones: bracers stood beside the forearm and greaves in front
of the thigh. Those slots are now bound to their real bone at the rest pose, as the wrap field's reference
body is, so they are posed, stretched and fitted like skin. Vertices under the Skyrim skin: bracers 19% -> 0,
pants 13% -> 3%, greaves 12% -> 5%, boots 5% -> 1%. Upper-arm, shoulder, chest and head parts stay Prn
pieces: fitted, shirt sleeves came apart above the elbow. A pauldron keeps its own fit.

The engine culls a skinned shape by its bones' bounding spheres. A fitted one-bone part kept the sphere of
its Morrowind placement, so the greaves' groin piece vanished whenever the camera came close (seen in game).
`_rebind` refits the spheres of every Morrowind shape. Confirmed in game, close up and full figure.

## <a id="morrowind-pose-cache"></a>Morrowind rest skeleton and pose cache

**Code:** `tools/generators/kf_morrowind.py`,
`asset_convert/havok/extract_skeleton_bones.py`.

Morrowind's skeleton is not Oblivion's rescaled: `base_anim.nif` has 33 bones
(no twist bones) with the same `Bip01` names, but its segments differ per
bone -- Calf->Foot 37.36 vs 27.33, Spine1->Spine2 11.47 vs 8.93,
Spine2->Neck 10.43 vs 13.92, UpperArm->Forearm 18.01 vs 21.85. Carrying a
skinned part through Oblivion's rest pose rescales every weight boundary by
those ratios, so Morrowind gets its own `skeleton_bones_morrowind[_female].json`
and `best_animation_pose_morrowind[_female].json`.

`xbase_anim.kf` is one 348.4 s clip of every animation group, a 4.0.0.2
`NiSequenceStreamHelper`: a NiStringExtraData chain names, in order, the bone
of each NiKeyframeController, and each bone is keyed at its own times (linear
quaternion keys, median spacing 1/15 s). The pose search compares
whole-body frames, so every bone is resampled onto one 1/15 s grid. The female
rig is `base_anim_female.nif` playing `xbase_anim_female.kf` over
`xbase_anim.kf`, as OpenMW loads it.

**The skinned rest is the BIND skeleton, not base_anim's.** Every vanilla
skinned part -- the `B_N_*_Skins` body of each race and armor such as
`A_M_Chitin_skinned` -- is bound to one T-posed skeleton (root transform
included, the imperial body, nord body and chitin cuirass agree to 0.01:
left hand at x -46.55 z 110.28), while base_anim's animation rest hangs the
arms down (left hand x -15.12 z 75.70). `skeleton_bones_morrowind[_female].json`
is that bind skeleton, read from the reference race's chest part
(`morrowind_body.bind_skeleton`); the assembler binds skinned parts to it (a
no-op for vanilla), rigid parts still hang from base_anim's attach nodes, and
the pose generator animates base_anim's hierarchy but measures its deltas
from the bind pose (`kf_morrowind.pose_to_bind`).

Measured against the SAME bind-pose source (`armor_fit_metrics --morrowind`;
the old pipeline's own "source" was already re-posed into Oblivion's rest,
which hid that step's distortion), old Oblivion-rig pipeline -> this one, main
torso shape: new clipping chitin 43.9% -> 16.3%, bonemold 21.6% -> 7.1%,
common shirt 39.6% -> 11.0%; worst edge stretch 292% -> 165%, 290% -> 104%,
347% -> 135%; max displacement ~12.6 -> ~8. Edges stretched >15% rise
(chitin 45% -> 53%) because the armor now FOLLOWS the body onto Skyrim's
shape: the Morrowind reference body itself stretches 65.8% of its edges >15%
to become the Skyrim body (Oblivion's: 30.2%). Re-posing onto base_anim's
arms-down rest instead of the bind skeleton measured no better on edges and
is a needless ~60 degree round trip through linear blend.

The converter hands `was_morrowind` -- the 4.0.0.2 version read before the
upgrade -- to the retarget, which then takes the Morrowind skeleton, pose
cache and wrap field. The bone names are Oblivion's, so the file version is
the authored marker, not the names (unlike FO3/FNV).

## <a id="morrowind-wrap-field"></a>Morrowind wrap field

**Code:** `asset_convert/character/body_wrap_build.py`,
`asset_convert/character/morrowind_body.py`.

The wrap keeps each armor vertex's AUTHORED clearance from the body it was
modelled around; for a Morrowind piece that is the Morrowind body, not
Oblivion's. Morrowind has no body mesh: an actor wears its race's skin BODY
parts on the skeleton, chosen as OpenMW `NpcAnimation::getBodyParts` does
(skin type, playable, third person, the actor's gender first with male parts
as the female fallback, each part hung on both sides). The reference body is
those parts assembled like armor, rigid parts bound to their real bones at
the rest pose, and `body_wrap_build` fits it exactly as it fits Oblivion's
(`body_wrap_morrowind_{gender}.npz`, no head group). Two choices keep the
runtime unchanged: segment rescaling measures Morrowind's own bone lengths,
and the per-vertex bone centroids are taken in Oblivion skeleton space by bone
name, the space `deform_geoms_wrap` computes the armor's in.

## Morrowind weapons
<a id="morrowind-weapons"></a>

**Code:** `build_weapon_prns` (`wearable_plan.py`), `convert_prn`
(`equipment_rig.py`).

Measured on the iron longsword, iron dagger and long bow: Morrowind authors
weapons in Oblivion's frame (grip at the origin, blade along +Y, a bow's
string at -X), so a Morrowind weapon converts exactly like an Oblivion one
once it carries the `Prn` a 4.0.0.2 NIF cannot. The WEAP record's WPDT type is
the authored answer (`MorrowindWeaponType` in the export): short blades
hang on `WeaponDagger`, long blades on `WeaponSword`, one-hand
blunt on `WeaponMace`, one-hand axes on `WeaponAxe`, and every two-hander and
bow on Oblivion's `BackWeapon`, so the existing remap, axe flip, inventory
marker and bow bend rig apply unchanged; a staff keeps `WeaponStaff` by
name, as Oblivion's own refinement does. The wearable plan carries the Prn
per mesh and `convert_prn` uses it only when the source root names none.

A thrown weapon (type 11) takes `Weapon`, the hand node, as New Vegas's grenades and
throwing knives do, and keeps Morrowind's own frame (no axe flip): its clips
hold it on the hand's weapon bone exactly as Morrowind's `Weapon Bone` does
([Morrowind thrown](tes_runtime_guns.md#morrowind-thrown)). It is a Crossbow to the engine
([Morrowind thrown](tes_runtime_guns.md#morrowind-thrown)), and a crossbow's draw
(`weaponDraw`, sent by the equip clip) never moves a model off `WeaponDagger`.
Measured on the iron throwing knife: the equip clip sent `weaponDraw` at 0.2 s
(graph trace), and the model stayed on `WeaponDagger` with the hand's `WEAPON`
node empty (`nif_live.py tree`). Where a thrown weapon shares its model with
another weapon (Morrowind.esm's steel and chitin throwing knives use the Morroblivion
daggers' meshes, and Tamriel Data's silver throwing spear the silver spear's),
the other weapon keeps its sheath and the thrown one is not drawn in hand.

## Contents

- [NIF worn armor conversion](#nif-worn-armor-conversion)
- [Closing the last ~10% cuirass-edge gap](#cuirass-edge-gap-ideas)
- [Body-wrap armor fitting (2026-07-10/11, asset_convert/character/body_wrap.py)](#body-wrap-armor-fitting)
- [NIF weapon Prn (attach node) contract](#nif-weapon-prn-contract)
- [NIF torch Prn — Skyrim carries the torch on the SHIELD node (SOLVED 2026-08-01)](#nif-torch-prn-skyrim-carries)
- [NIF shield conversion](#nif-shield-conversion)
- [NIF armor ground model (_gnd) conversion](#nif-armor-ground-model-conversion)
- [BSInvMarker inventory orientation (learned 2026-07-18)](#bsinvmarker-inventory-orientation)
- [NIF skin retargeting (Oblivion → Skyrim skeleton)](#nif-skin-retargeting)
- [Distorted worn clothing — nested bones placed with the wrong operand order (SOLVED 2026-08-25)](#distorted-worn-clothing-nested-bones)
- [Creature skin render crash — >80 skin bones per shape (SOLVED 2026-07-10)](#creature-skin-render-crash-80)

## <a id="morrowind-armor-assembly"></a>Morrowind armor assembly

**Code:** `asset_convert/character/morrowind_armor.py`.

Morrowind has no single worn-armor mesh. A cuirass is a SET of body-part NIFs
(chest, per-side pauldron, upper arm...) named by the ARMO record's index
list, so the converter assembles one wearable from several files before any of
the Oblivion armor path applies.

Each assembled part is classified by how it is bound, not by its name: a part
carrying `Prn` is a rigid attachment and takes the Prn path
([#prn-attached-rigid-pieces](#prn-attached-rigid-pieces)); a skinned part is
re-bound to the shared skeleton ([#nif-skin-retargeting](#nif-skin-retargeting)).
Shields are never skinned -- the root carries `Prn=Shield` and the Oblivion
shield path takes it ([#shield-attachment](#shield-attachment)).

The result is written as a Morrowind-version NIF, so the batch converter sees
the same shape of input it always has.

### <a id="assembled-outside-the-export"></a>Assembled outside the export

The export is a fixed dump, so the assembled meshes go to a temporary tree at
the same relative paths (`armor\morrowind\<m|f>\...`, names only the exporter
mints) and are converted from there into the plugin's output
(`_convert_assembled`); the plugin's own textures and its masters' are searched
first (`batch_convert(extra_textures=...)`). They used to be written into the
plugin's export tree beside its authored meshes, which a second Meshes run then
rewrote: 268 files in `export/Morrowind.esm` changed on every run. An older
build's copies there are deleted.

### <a id="unresolved-skin-root"></a>Bind pose: bone skin transforms alone

**Code:** `morrowind_armor._bind_world`.

A skinned part's bind-pose vertex is the stored vertex blended over each bone's
`skin transform @ bone world` -- nothing else. The shape's own transform, the
skin's overall transform and its named skeleton root are not applied. In every
vanilla part those cancel (0 of 86 skinned armor/body parts and 0 of the
skinned clothing in Morrowind.esm change), so only custom exports showed it:

* Arktwend's city guard chain set (`Arktwend\Chain_cuir_b`, `Chain_greav_b`,
  `Chain_helm_b`, `a\Ak_Cuirass_F2`) names `Scene Root`, the file's real top
  node, as skin root; read from the root list's `Bip01` the link is empty, and
  measuring from `Bip01` (turned 90 degrees about Z) put the shirt a quarter
  turn off its arm bones -- the sleeves were dragged over the neck in game.
* Arktwend's Dark Brotherhood set (`DMDB\*`: every shirt variant, hood, mask,
  scarf, sleeves, pants; 25 parts) stores its vertices upside down under a
  shape transform flipped 180 degrees, with an overall skin transform that is
  that flip's inverse. Applying both cancelled them and left the part upside
  down; the retarget then spread the tabard and shoulders into a flat X (Melee
  harbor, 11-16 recording 3:36).

The bone transforms alone stand both sets upright, as `tools/nif/nif_render.py`
draws them. Census of the change: Arktwend 27 of 176 parts (the 25 above, chain
greaves and helm), vanilla 0.

**The hair slot picks `Hair` shapes** (`PART_SHAPE_FILTERS`). OpenMW
`npcanimation.cpp` hangs PRT_Hair on the `Head` bone but filters the rig's
shapes by `hair`; filtering by the attach node dropped every `Tri Hair` shape,
and the guard chain coif and the Dark Brotherhood hood shipped empty. Census:
Arktwend 2 worn models, vanilla 0.

## NIF worn armor conversion
<a id="nif-worn-armor-conversion"></a>
- Worn armor (has_skin AND not _gnd AND in armor/clothes dir) must use **NiNode** root, NOT BSFadeNode
- BSFadeNode is for world objects only — worn armor is attached to the character skeleton
- BSDismemberSkinInstance is required for Skyrim biped slot assignment (upgrade from NiSkinInstance)
- Ground models (_gnd) with cloth-physics bones must have skin stripped (bones don't exist in Skyrim skeleton)
- **Material CRC (unknown_int_2)**: ALL vanilla Skyrim NiTriShapeData has `unknown_int_2=0`. This field is the Material CRC in Skyrim BSStream 83. Setting it to 8 (confused with the tangent flags) causes rendering issues. Always set to 0.
- **PRN rigid armor (helmets etc.)**: Oblivion attaches via `Prn` NiStringExtraData on root. Converted to BSDismemberSkinInstance with single bone at weight 1.0. Vanilla Skyrim structure has bone NiNode as FIRST child of root (before geometry blocks). bodyPart=131 (SBP_131_HAIR) is correct for helmets (they replace hair).
- **PRN piece verts are in an upright bone-pivot frame** (same convention as vanilla Skyrim head-local helmet verts), NOT in the rotated Bip01 bone frame — no rotation correction needed; the retarget places them exactly at the SK bone. Therefore the FK-tuned `ARMOR_PIECE_OFFSETS` (helmet dz=+7, tuned on genuinely-skinned helms like TownguardCho) must NOT apply to them — that floated iron/legion helms on top of the head. PRN blocks are collected via `retarget_skin_to_skyrim(prn_out=...)` and get `ARMOR_PIECE_OFFSETS_PRN` instead (helmet dz=-2.1: OB head pivot sits deeper in the skull — OB headhuman.nif top = pivot+13.6 vs SK malehead.nif +11.5).
- **Body part assignment (BSDismemberSkinInstance)**: Oblivion cuirass NIFs have geometry named 'Arms' and 'UpperBody'. The 'arm' keyword in ARMOR_GEOMETRY_BODY_PARTS maps to SBP_32_BODY (not SBP_34_FOREARMS) because gauntlet NIFs use 'Hand' geometry names — 'Arms' only appears in cuirass/shirt meshes. This prevents cuirass arm geometry from being hidden when gauntlets are equipped.
- **Clothing vs armor ARMA body coverage**: Clothing ARMA should NOT add ForeArms(34) extra coverage — shirt sleeves (SBP_32_BODY) should remain visible when gloves are equipped. Armor cuirasses DO add ForeArms(34) because the separate ARMA system allows gauntlets to properly overlay.
- **Shoes vs boots calves slot**: Shoes (clogs, sandals) should NOT claim Calves(38) in ARMA. Only boots get calves. Detection: `'boot' in model_path`. Clothing foot items without 'boot' are shoes.
- **Oblivion alpha-BLENDS surfaces it also alpha-TESTS; Skyrim must not (fixed 2026-07-27, `_skyrim_alpha_property`)**: Oblivion ships cutout geometry as `NiAlphaProperty` flags **0x12ED** (blend bit 0 SET + test bit 9 set). Skyrim reads the blend bit as "draw in the transparent pass", so an opaque diffuse authored that way renders wrong — this is why the **Shivering Isles Dark Seducer body armor was invisible when worn while its ground model was fine** (SI armor is one all-in-one ARMO covering slots 32/33/37/44; its `armor.dds` is DXT3 but **99.5% fully opaque**, so it should be a plain cutout). Vanilla uses **0x12EC** — the identical value with blending CLEAR — on **188/193** surveyed shapes that enable alpha testing (`references/Skyrim Meshes` armor + landscape + architecture + clutter). So whenever the test bit is on, the blend bit is dropped. This is a GENERAL TES4→TES5 rule, not an SI quirk; `grass_profile.py` had already learned the same thing for grass (`0x12ED`→blend clear) and this generalises it to every converted mesh.
- **Blend-on/test-OFF is real transparency EXCEPT under `APPLY_HILIGHT2` (fixed 2026-07-27)**: see-through SI mania/dementia rocks ship `0x00ED` (blend on, test off) — but so do gems, bottles, curtains, posters and potion liquids, which must keep blending, and a flawed emerald has *byte-identical* alpha flags to a rock overlay. The discriminator is **`NiTexturingProperty.apply_mode`**: the rocks use **APPLY_HILIGHT2 (4)**, which is Oblivion's **parallax** switch — that alpha is a HEIGHT FIELD, not transparency and not a blend weight (see the parallax section; the mid-tone-dominant profile the census measured is exactly a height map's) (SI `DMRockSideRoot01.dds`: 0% opaque / 99% partial). Skyrim has no equivalent mode, so it blends the mask across the whole surface → you see through the rock. Census over ~1,000 source meshes (rocks, clutter, architecture, dungeons, plants): **all 5** blend-on HILIGHT2 shapes are the SI rock overlays; **none** of the other 142 blend-on shapes use HILIGHT2 (they are MODULATE=2 or HILIGHT=3). Everything else is left exactly as authored. Do NOT try to classify these by texture alpha percentages — potion liquids measure 100% partial alpha and would be wrongly turned opaque.
  - **The remedy is to DROP the NiAlphaProperty (`hilight2_alpha_dropped`), not to reinterpret it.** Two earlier attempts are recorded because neither is in the code and both are worth not repeating: the first version of this fix turned HILIGHT2+blend+no-test into a threshold-128 cutout, which replaced see-through rock with **completely invisible sections** — these overlay masks are soft gradients with NO fully-opaque texels at all, so a cutout deletes a quarter to a half of the surface outright (`DMRockSideRoot01` peaks at alpha **221** with 29% of texels below 128; `DMRockSideMudBase01` peaks at 238, 26% below; `mrock01worn` 47% below). The second attempt was `slsf_1_decal` + `slsf_1_dynamic_decal` with blending KEPT. 🛑 **Neither shipped** — grep for `slsf_1_decal` or `0x10ED` in `nif_converter.py` and you will find nothing; `process_geometry` drops a blend-enabled NiAlphaProperty under HILIGHT2 outright and the rock renders solid. Vanilla census (400 random meshes, all block types): blend-on/test-off is a perfectly legal Skyrim mode (370 shapes), and **142/206 blend-on shapes carrying the decal pair all ship alpha flags exactly `0x10ED`** — Oblivion's own `0x00ED` plus the no-sort bit `0x1000`. Vanilla agrees with the drop: across 600 landscape/clutter meshes, 1088/1313 shapes ship no NiAlphaProperty at all and the commonest value on the rest is `0x12EC` (test, blend OFF). Vanilla rock does not alpha-blend.
  - **The same overlay breaks OBJECT LOD even with NO alpha property at all (fixed 2026-08-20)**: the two fixes above both hang off `alpha_prop is not None`, so a HILIGHT2 shape that ships no `NiAlphaProperty` was untouched — correct up close (nothing samples the channel) but see-through at LOD range. `RockGreatForest645` is the reference case: `apply_mode=4`, no alpha property, and its diffuses `GreatForestRock03/01.dds` measure alpha mean 101.6/157.2 with only 0.5%/0.0% of texels fully opaque — a blend WEIGHT, not a mask. Cause: LODGen stamps `slsf_2_lod_objects` on every shape it bakes (`num2 = 5U` in `LODApp.cs`), and the LOD object shader reads diffuse alpha as opacity. Confirmed in the artifacts — `TES4Tamriel.4.4.-12.bto` has 13 shapes and **zero** `NiAlphaProperty` blocks, and 154 shapes across 75 sampled VANILLA `.bto` tiles carry zero between them: vanilla object LOD is opaque, always.
    - LODGen cannot be told otherwise — it writes the shader itself, and it only harvests `NiAlphaProperty` in its `fo4`/`merge5` modes (`ShapeDesc.cs:369`), never the `tes5`/`sse` mode we run, so `isAlpha` stays false and the emit path writes `SetBSProperty(1, -1)`.
    - The remedy is a SEPARATE LOD texture: `lod_far_gen.redirect_overlay_diffuses` writes `<name>_lod.dds` and repoints the generated `_far` mesh at it, so the full-size mesh keeps the alpha it still needs as a detail blend weight. Flattening in place destroys that channel; removing the fix brought the transparency bug back in game; shadowing a copy at the SAME path from the LOD mod put 192 paths in two mods and shipped 401.6 MB of mipless uncompressed DDS. See: docs/commentary/asset_convert_shader.md#detail-overlay-diffuses
    - **The discriminator is the AUTHORED `apply_mode`, never the pixels.** A genuine cutout mask ships MODULATE (2), is absent from the manifest, and is left alone. Measuring alpha instead flattens tree billboards and cobwebs into solid rectangles — DXT5 leaves a billboard with ~0% of texels at exactly 255 even though it is unambiguously a mask. (Same trap the bullet above warns about for potion liquids.) Measured: 94 overlay diffuses across the 4 Tamriel contributors; `cobweb01.nif` (MODULATE) correctly reports none.
- **Body skin splice section_bboxes coordinate space**: OB body skin sections are in OB skeleton space; SK body NIF verts are in SK skeleton space. These are DIFFERENT frames. The OB arm area (z≈98–105) is at SK z≈72–92 after retarget. **Always use POST-RETARGET section_bboxes** from `collect_skin_info()` — these are in SK world space and correctly localise both arm openings and neck. Pre-retarget bboxes (source OB verts) only work for neck/collar (small-x geometry that happens to be at the same world z in both skeletons) but MISS the arms (which are displaced ~20 Z units by skeleton frame differences). SK male body max arm reach (|x|>20) sits at z=75–97 world, exactly within the post-retarget 'Arms' bbox z=72–92. Use `bbox_pad=1.0` to stay under 25% of total body verts spliced.

## Body-wrap armor fitting (2026-07-10/11, `asset_convert/character/body_wrap.py`)
<a id="body-wrap-armor-fitting"></a>
- **Architecture: FK base + measured-error correction field.** FK (animation DQS) is locally smooth but lands armor 0.5-2.5 units off the SK body (the in-game clipping). The wrap field measures FK's error EXACTLY by running the actual OB body meshes (upperbody/lowerbody/hand/foot) through the very same FK retarget, then fitting them onto the real Skyrim body NIFs via iterative closest-point projection with topology-aware delta smoothing (never bleeds between the legs) + limb-segment length prescaling. Fits BOTH weight-slider targets (`malebody_0` AND `malebody_1` etc.); cached per gender in `generated/body_wrap_{male,female}.npz` (src/fkp/dst0/dst1/tris/vert_bc/part). Runtime: FK first, then each armor vertex gets `delta = dst[w] - fkp` interpolated from the K=40 nearest body triangles (Gaussian distance + skin-weight bone-centroid gating + wrong-side penalty), then a clearance-enforcement push. Rebuild with `python -m asset_convert.character.body_wrap_build` (uses `allow_wrap=False` internally -- the field must never bootstrap from a previous field).
- **_0/_1 weight variants (2026-07-11)**: `convert_nif` writes `<name>_0.nif`/`<name>_1.nif` for every biped wearable (any non-`_gnd` mesh the wearable plan names — see the folder-vs-plugin note below). **The _1 file is NEVER a second independent conversion** — the engine lerps the pair per-vertex, so the pair must be topology-identical; a reconversion clips the body splice differently and mid-slider values vertex-explode (observed in game). Instead `body_wrap.morph_converted_to_weight1` post-morphs the finished _0 mesh with the fitted `dst1 - dst0` body morph (built from the REFERENCE Skyrim bodies — the modified output bodies have bugs and are never used for weights); spliced fill lies on the _0 surface so it gets the exact body morph, rigid PRN blocks are untouched. tes5_import ARMA enables the weight slider + `<name>_1.nif` path ONLY for gear covering TES4 biped bits 2-5 (upper/lower body, hand, foot) — vanilla helmets (IronHelmetAA) and shields (IronShieldAA) have the slider DISABLED and a plain path, and slider-on shields misbehaved in game.
- **What counts as worn gear is the PLUGIN's call, not the folder's (2026-08-08)**: `_convert_nif` used to decide with `'armor' in src_path or 'clothes' in src_path`. That holds for vanilla Oblivion, which files every wearable under `meshes\armor` or `meshes\clothes`, but it is a guess about a naming convention. Nehrim files 88 worn meshes under its own folders (`eyren/`, `spinat/`, `nehrim/`, `skeletonk/`, `dwemertechnology/`, `ttbeards/`, `mr_siika/`, `suedland_set/`) and every one of them was converted as a **world object**: BSFadeNode root instead of NiNode, plain NiSkinInstance instead of BSDismemberSkinInstance, no retarget onto the Skyrim skeleton — and, because the same substring gated the variant writer, no `_0`/`_1` pair, so 52 of the 61 unresolvable ARMA paths were simply never written and the engine drew nothing (guards with a head and hands but no torso). The authored answer is the plugin's own biped model references: `wearable_plan` now sets a `WORN` bit on every path an ARMO/CLOT names as a biped model, and `wearable_plan.is_worn` answers the question. The folder test survives only as the fallback for meshes no record references. Verified byte-identical output for `armor/` and `clothes/` controls (mesh conversion is **not reproducible across processes** unless `PYTHONHASHSEED` is fixed — set/dict iteration order leaks into the written bytes, so any A/B of NIF output must pin it). The remaining 9 misses are dead references: those meshes exist in no Nehrim BSA and no loose file, i.e. they were broken in the original game too.
- **🔴 Body-skin identity comes from the BONES, not the texture name (2026-08-09)**: Oblivion bakes the wearer's skin into a wearable; the converter strips it and splices Skyrim body geometry back, choosing which body NIF by a keyword in the texture path (`_SKIN_TEX_TO_BODY_NIF`). That is the author's *label*, not what the geometry *is*. Nehrim ships 18 wearables whose torso skin carries a foot or hand texture — the Silverlight cuirass (`Foot:Body`, 3321 verts, weighted to Spine/Spine1/Spine2/Clavicle/Neck/Pelvis, textured `characters\imperial\female\footfemale.dds`) and the entire female Eyren set (four battledresses at 3321 verts plus four greaves). The keyword picked `femalefeet_0.nif`, which contains no torso, so the stripped chest was never spliced back: the armour renders as plates with see-through gaps and the actor looks half-invisible rather than naked. `collect_skin_info` now overrides a hands/feet classification when the skin instance is weighted to **spine, clavicle or neck**. Those three are deliberately the only test — a gauntlet legitimately reaches the forearm and a boot the calf, so including those bones produced 9 false positives on correctly-named vanilla gauntlets; spine/clavicle/neck produced zero. Survey any plugin with `python tools/body_skin_audit.py [plugin] [--all]`. **Diagnostic trap:** the symptom reads as a texture or alpha problem — the source NIF genuinely does have `NiAlphaProperty flags=0x00ed blend=True` on several shapes — so it invites an alpha investigation. Compare the source's shape list against the converted one first; a missing body shape is instantly visible and the alpha is a red herring.
- <a id="blended-clearance"></a>**The clearance query (`blended_clearance`)** blends the
  signed distance and normal of the nearest body triangles, so the result is smooth
  enough to push vertices along. It is solved in chunks of `_WRAP_CHUNK` points: one
  solve expands to ~10 (P,K,3) intermediates, ~1.15 GB for a 200k-vertex mesh times
  the mesh-stage pool, which froze the machine (2026-08-25). A member that is None in
  every chunk (reliability, when no `tri_rel` is given) stays None: concatenating it
  raised inside `deform_geoms_wrap`, which fell back to plain FK, so every mesh past
  one chunk silently lost the wrap (the mythic dawn robe's hands sat 84.6 units off).
  Reliability is a vote of the near triangles only (within `d_best + 2`): hand and foot
  triangles (reliability 0) abstain rather than veto, so a cuff half over the forearm
  keeps the forearm's reliability, but a boot shaft hugging the abstaining foot does
  not inherit it from calf triangles 8+ units away; a vertex with no voter gets 0.
- **Cross-block solve is mandatory**: `deform_geoms_wrap` concatenates ALL non-PRN blocks into ONE weld/correction/diffusion system. Per-block solving gave coincident seam verts across blocks (cuirass/pauldron boundary) different corrections — visible seam splits. `weld_groups` is true distance welding (KDTree pairs + union-find), not grid rounding (rounding-boundary twins split).
- **Head gear (hair, Prn helmets, AND skinned helmets/hoods) is fitted by `asset_convert/character/head_fit.py`'s scalp displacement field (v3, 2026-08-24, after two in-game round trips)**: rigid head gear's verts are **bone-local (face-space)** while the wrap field lives in world space, so a field query for them lands on nothing. The v1 fit oversized every mesh in game — its affine carrier was measured from a WORLD-frame ICP fit and claimed sx 1.18 / sz 1.24; the x was ICP stretching the earless OB head over the SK EARS, the z conflated bone placement with head size. **Measured in head-LOCAL frames the two human skulls are the SAME width (OB x ±5.59, SK ±5.51 male / ±5.58 female earless) with local scalp deltas of only mean 0.96 / max 2.8** (crown ~2 DOWN, occiput/nape ~2-3.4 further back). Vanilla SK head parts (hair01.nif etc.) are stored head-bone-local, same convention as our output. NEVER fit a carrier in world frames.
  - **The v3 mechanism — one smooth scalp-to-scalp displacement field, sampled per vertex.** At BUILD (`build_arrays`, run by `python -m asset_convert.character.body_wrap_build`): for every OB head vertex, where its matching SK skin point is. Init = NEAREST POINT from the identity carrier; then FIELD_CYCLES of graph smoothing + reprojection ALONG THE OB VERTEX NORMALS (`_project_ray` — nearest-point reprojection exits sideways from inside the SK nape bulge; normal rays reach it and cannot drift laterally). The final step is a projection, so **every field target lies exactly ON the SK skin**. At RUNTIME (`fit_head_gear`/`field_deltas`): each vertex samples the field at its closest scalp point (Gaussian blend that widens with standoff — exact on the skin, smooth far off), so by construction: a vertex ON the skin lands ON the new skin (hairline edges exactly at the skin line), a vertex N units off stays exactly N off (helmets keep authored standoff), and everything over one scalp region moves identically (headbands/eye-coverings never stretch; the only deformation is the real anatomy gradient). Verts >4 units off (ponytails, domes) take their deltas by graph DIFFUSION from the near verts — per-vertex re-sampling at range measured 19% edge stretch on the lengthened style01 tail; diffusion restores 0%. Sweep over all 57 hairs x genders + every PRN helmet (164 meshes): flush err mean 0.05-0.08 / p95 <=0.25, |dlen| p99 <=1.0 human.
  - **Landmark ground truth (measured on the raw local-frame meshes)**: scalps SAME width, but the SK jaw/cheek is 1-1.6 WIDER per side (OB max|x| 3.0-4.5 vs SK 4.6-5.4 band-by-band), the SK nose tip and crown sit 2.1 LOWER, the occiput/nape 2-3.5 further BACK, and the under-occiput hollow and lip profiles differ by ~3 at fixed heights. So converted gear legitimately widens at cheek guards and deepens at the nape — that is flush-to-skin, not oversizing.
  - **The FaceGen UV correspondence is an ICP SEED, never a field init.** Tried and REJECTED for v3: the two layouts' v-coordinates differ by up to 0.042 at the same landmark (back of head OB v 0.506 vs SK 0.464), which read as a systematic ~2-unit downward drag on top of the real anatomy (field dz mean -3.9 vs a measured landmark shift of -2.1) — and vanilla SK helmets sit at the same local heights as OB ones, so the drag is parameterization bias, not anatomy.
  - **The OB head's INTERIOR geometry (mouth bag, inner structures) is excluded from the field domain** (`_visible_exterior`, radial occlusion test): its correspondences form +-3-unit dipoles (bag maps forward onto the lips, inner column backward onto the skull) that tore 4.9-unit edge strain into face-covering masks (darkbrotherhood cowl). Interior verts get their dv in-filled from the exterior field.
  - **EARS ARE IGNORED BY FLATTENING, NOT BY CUTTING.** The OB heads are earless by authoring (ears ship separately) but carry a recessed ear SOCKET; SK heads bake ears in. v2 cut the SK ear triangles — the HOLE's rim attracted every nearby projection ~2 units OUTWARD (iron helm x +2.8, nose guards stretched) and sampling jumped across it. v3 instead projects the SK ear verts onto the carrier-aligned OB socket (`_flatten_ears`): the surface stays continuous, the ear region behaves exactly as the OB socket, gear follows the skull, and SK ears may poke through hair sides exactly as vanilla hair allows.
  - **No orc pack**: Skyrim orcs use the shared human head, the OB orc SCALP is within 0.36 mean of the human one, and a headorc pack measured the worst distortion of any race. Khajiit/argonian keep their packs (SK ships their heads; the SK khajiit skull genuinely is wider, scalp band ±6.74 vs OB ±5.53). All other races (wood elf, high elf...) share malehead/femalehead — censused over all 766 vanilla HDPTs; race size is the skeleton height scale, which scales hair with the head.
  - **Frames**: face space ↔ world via `hf_o_ob` = Bip01 Head world translation and `hf_o_sk` = NPC Head [Head] world translation; Prn gear renders at `verts + o_sk`. Hair is fitted in `hair_pipeline.bake_hair_variant`; helmet Prn blocks in `nif_converter._fit_prn_head_blocks`. Data = `hf_*`/`hfr_*` arrays in the wrap npz, marker `hf_v4` (the loader refuses a stale npz).
  - 🛑 **EVERY in-game head is malehead/femalehead PLUS its RACE's races-tri morph — the base mesh is worn by NO ONE** (measured scalp deltas of `maleheadraces.tri`, names = RACE EditorIDs: elves 2.6, Orc 1.5, all five human races + Dremora <= 0.15 = the base scalp; the elf occiput sits +1.67 FORWARD of base). **A races.tri on the hair HDPT (NAM0=0, the beard mechanism) was shipped and the ENGINE DOES NOT APPLY IT to type-3 (Hair) parts** — in game the hair rendered unmorphed, floating 2.2+ units behind High Elf occiputs while nearly right on Imperials. Vanilla only puts races tris on heads (type 1) and beards (type 4); vanilla hair is per-race-group MESHES gated by RNAM lists, and the conversion now does the same: generic hair bakes THREE meshes — base scalp (bare stem), elves (`__ev`, fitted to base+HighElfRace; HighElf==DarkElf exactly, WoodElf within 1.4 — vanilla shares one hair set across all three too), orc (`__or`) — with FOUR HDPTs per variant (the humans+vampires and Dremora lists share the base mesh; see `HDPT_GROUPS`); race-NAMED hair bakes only its own group under its bare stem. `npc_face_mapper` routes each NPC to its race group's variant; group FormIDs extend the variant key with 'D'/'E'/'O' (existing human ids unchanged — no drift). Gate: `test_generic_hair_is_baked_per_race_group`.
  - **The fit surfaces are NECK-EXTENDED** (round 5): the OB head mesh ends at local z -3.5 on the back of the neck, so hair below it had nothing to conform to and kept the occiput's backward delta all the way down — a visible gap off the nape/neck. `_neck_surfaces` appends the body meshes' neck columns (OB body T-pose + SK malebody/femalebody _0, z>103, |x|<7) to BOTH fit surfaces, so the field, refinement and ear-cover floor all see real skin there. Side effect: helmet widening dropped (iron helm x +2.26 -> +0.77) because lower helmet verts now correspond to the neck instead of the jaw.
  - **Round-4 fit refinements (2026-08-24):** the ear cap projects SK ear verts onto the SK's OWN surrounding skull (an OB-socket cap recessed the region: short hair sat 0.4-0.8 under the skin around the ears); an exact-clearance refinement (capped ±0.5, graph-smoothed) removes the sampler's residual bias at the front hairline/nape (signed bias now −0.01); hair (not helmets) gets an EAR-COVER floor — near-skin verts under the REAL eared skin push out to +0.15 (cap 1.3), so short styles drape over the ear like vanilla (style07 below-skin verts 32→4). Hair specular: converted normal-map alpha masks average 94 vs vanilla ~17, so `specular_strength` is scaled per texture (`_spec_strength_for_normal`) — the flat 0.9 read as plastic shine. `HAIR_ALPHA_THRESHOLD` = 16 (35 still cut visible texels of the blindfold band).
  - 🛑 **Never look converted geometry up in `data.blocks`** — it is STALE after the strips→shape conversion replaces block objects. `_fit_prn_head_blocks` did, matched nothing silently, and every helmet fell back to the legacy `ARMOR_PIECE_OFFSETS_PRN` scale table (sy 1.165 — the in-game "extremely oversized, stretched wide" helmets). Walk `root.tree()` like `apply_armor_offset` does. Guarded by `test_converted_helmet_is_fitted_not_scaled`.
  - 🛑 **BEAST RACES GET THEIR OWN HEAD-GEAR MESH (2026-08-27).** Hair carries its race in the EditorID (`head_fit.fit_race_for_hair`), but a HOOD or HELMET is ONE Oblivion record worn by every race -- there is nothing on the record to route on, so every converted hood/helmet was fitted to the SHARED HUMAN skull and then sat inside a khajiit or argonian head. **Measured head-local:** the khajiit SK head reaches z 14.85 / |x| 8.47 against the human head's 11.51 / 6.85, and over the scalp region beast verts stand mean 1.91 (khajiit) / 1.40 (argonian) proud of the human surface (max 6.87 / 4.29). Signed penetration into the real beast skull, scalp region, blades/m/helmet: **khajiit 342.9 -> 43.0, argonian 466.1 -> 16.4** against a human-on-human baseline of 43.7; robemagearch/hood (skinned): **khajiit 37.1 -> 16.6, argonian 27.2 -> 7.2** against a baseline of 20.6.
    - **The fix mirrors vanilla exactly: a MESH PER RACE FAMILY named by a PER-RACE ARMA.** ARMA has no alternate-model slot -- race targeting is `RNAM` + the `MODL[]` additional races -- so a per-race mesh *requires* a per-race ARMA. Vanilla `ArmorIronHelmet` lists three armatures: `IronHelmetAA` (RNAM=DefaultRace, `Helmet.nif`), `IronHelmetKhajiitAA` (RNAM=KhajiitRace, `HelmetKhajiit.nif`), `IronHelmetArgonianAA` (RNAM=ArgonianRace, `HelmetArgonian.nif`); the same split runs through BoneCrown, Blades, Orcish, Dragonscale, Draugr, Dragonplate, Falmer, ThalmorHood and every Circlet. We write `<name>_khajiit.nif` / `<name>_argonian.nif` (`nif_converter._write_beast_head_variants`) and emit the matching ARMAs (`equipment._build_arma(beast_race=...)`, races in `skyrim_overrides.ARMA_BEAST_RACES`).
    - **The default ARMA must DROP the beast races and their vampire races** (`ARMA_ADDITIONAL_RACES_NONBEAST`, see [race lists](#arma-race-lists)) or the engine satisfies a khajiit with the human-fitted armature and never reaches the beast one. Each beast ARMA lists that race's VAMPIRE variant as its additional race (KhajiitRaceVampire 0x88845 / ArgonianRaceVampire 0x8883A), exactly as vanilla does.
    - **Khajiit and Argonian stay SEPARATE, never one shared "beast" mesh** -- the two skulls differ from each other as much as either differs from the human one (khajiit ears sit on TOP of the crown, argonian snout runs to y 15.39 vs khajiit's 13.63).
    - **A beast variant is a full RE-CONVERSION, not a re-fit of the finished mesh.** A hood is multi-bone SKINNED geometry (Bip01 Head + Neck + Clavicles), so its head fit happens inside the retarget wrap (`deform_geoms_wrap`), not in the rigid Prn pass -- there is no later point at which the head verts can be displaced again without redoing the skin solve. `race` therefore threads `convert_nif` -> `_convert_nif` -> `retarget_skin_to_skyrim` -> `deform_geoms_wrap` -> `field_deltas`, AND into `_fit_prn_head_blocks` for the rigid case. Re-reading also keeps each variant a FIRST fit through its race's field rather than a second displacement stacked on the human result.
    - **The gate is the AUTHORED BMDT flags, never the filename**, and the record must claim ONLY head slots (bits 0/1) and NO body slots (bits 2-5). A multi-slot suit (Knight of Order, flags 0x3D) is fitted by where its vertex MASS sits -- the body -- so asset_convert writes no per-race mesh for it; emitting a beast ARMA anyway pointed at a missing file (measured: 14 of 484 beast ARMAs before the gate, all that suit) and a missing mesh renders INVISIBLE, which is worse than a slightly-wrong fit.
    - **No FormID drift**: beast ARMAs are keyed `derive_formid('ARMA', (source_fid, race))` while the human one keeps the bare `source_fid`, so no existing id moves. Measured over Oblivion.esm: 0 main records moved, 0 companions lost, 470 gained across 235 head-gear records. Guarded by `tests/test_beast_head_gear.py`.
  - **Skinned head gear (guard helmets, cloth hoods) takes the SAME field, blended by head weight.** The wrap's correction field is graph-smoothed (DELTA_SMOOTH_PASSES), which smeared the real jaw widening across the whole head: the townguardcho skinned helmet shipped +2.5 units of head-band width and a +31% nose guard ("comically large" in game) even after the wrap's head dst rows were replaced with the exact field. `deform_geoms_wrap` now maps head-weighted verts directly through `head_fit.field_deltas` on their PRE-FK authored positions (per-vertex head-weight-fraction blend; measured after: ear-band +0.07, nose guard +0.02) while clavicle/spine-weighted drape keeps the wrap; field-fitted verts skip the clearance push. The wrap npz's head dst rows are ALSO the field mapping (build_field replaces the ICP head fit), so enforcement measures against the true SK skin. `ARMOR_PIECE_OFFSETS['helmet']` constants apply only when no field with a head exists.
- **`malehead.nif`/`femalehead.nif` are `BSDynamicTriShape`: verts inline, UVs+normals+tangents in the SKIN PARTITION (2026-08-23)**. `sse_nif._geometry_arrays` returned early on `sse_verts is not None` and handed back the inline buffer's `None` for every other attribute, so both heads read with **zero UVs and zero normals** — silently, since nothing checked. It now falls back **per attribute**, not just for triangles (length-checked against the vertex count). Body/hands/feet targets are unaffected (verified: all 7 wrap targets report uvs == verts).
- **When the field exists, `ARMOR_PIECE_OFFSETS` are SKIPPED** (nif_converter checks `body_wrap.wrap_available`) -- the field's far-range constant extrapolation replaces that hand-tuned drift table. PRN offsets (`ARMOR_PIECE_OFFSETS_PRN`) still apply to NON-head Prn pieces (shields); head-attached Prn pieces take the head fit instead (see above), and both constant tables survive only as the fallback when the fit/field data is unavailable.
- **Approaches that FAILED before landing here**: (1) pure surface-relative wrap (offset from body surface, rigid transport through triangle frames) -- preserves clearance perfectly but imprints the fitted map's tangential bunching onto every body-hugging vertex (gauntlets 31% edge failures vs FK's 2%); (2) tangential isometry relaxation of the fitted body -- the scale field is a fixed point of the current state (no-op) and heavy diffusion made fingers hop between surfaces; (3) restoring the normal component after correction-field smoothing -- the normal component of the noise IS the noise (gauntlets 24%). Correction-field smoothing (12 Jacobi passes at load, `DELTA_SMOOTH_PASSES`) is the tuned tradeoff: fewer passes = crisper fit, more = smoother mesh but clipping slowly returns past ~16.
- **Clearance enforcement** (`CLEAR_MARGIN=1.0`, 2 iterations): authored clearance (T-pose vert vs OB body) + outward margin is enforced against the fitted surface. The deficit is DIFFUSED over the (global) armor mesh graph before pushing (raw per-vertex pushes crumple meshes: gauntlets went to 62%), but `PUSH_RAW_KEEP=0.6` of the raw deficit survives as a floor — diffusion alone diluted genuine isolated deficits (shirt-collar rings 0.9-1.9 deep) into surrounding slack. Gates: authored proximity (`CLEAR_PROX=4.0`; 2.5 faded enforcement exactly where collars authored 2-3 off the neck clipped), fit-reliability (local stretch, floored at `REL_FLOOR=0.4` on body triangles — otherwise enforcement dies at wrist/neck seam rings), and **body-part-only** (`part` array; hand/foot fits are noisy at fingers, and gauntlets/boots replace body hands/feet in Skyrim — EXCEPT the wrist/ankle seam region: hand/foot verts within 3 units of the body surface count as body, which is where clothing shoe tops and shirt cuffs clip). In the reliability blend, zero-rel hand/foot triangles ABSTAIN (weighted mean over voters within d_best+2) instead of vetoing — a cuff half-surrounded by hand triangles keeps the forearm's reliability, but boot-shaft verts must not inherit reliability from calf triangles 8+ units away. Verts authored INSIDE the OB body (collar necklines, c0 ~ -0.6..-1.5) get depth-preservation (target = c0, no margin — `CLEAR_INNER_FADE`); excluding them entirely let the field drag collars 2+ units deeper.
- **Metrics tool**: `python -m tools.nif.armor_fit_metrics <src.nif> <converted.nif> [--weight 0|1]` -- edge-failure %, high-frequency distortion (per-tri stretch spread = crumple signal vs smooth reshaping), clearance preservation vs the wrap surfaces, penetration. Distortion is deliberately traded for anti-clipping (user: clipping is visible, distortion is not): iron cuirass ~25% edges>15%, boots ~19%, gauntlets ~7.6%, but flagged penetrating verts are near zero everywhere visible (male shirt collar 73→5, female shirt collar 67→2, gauntlets/boots vs their replaced body parts don't count). Known remaining warts: crotch-cavity hems (cuirass front fauld, robe center panel) where signed distance itself is ill-defined -- hidden in game.

## NIF weapon Prn (attach node) contract
<a id="nif-weapon-prn-contract"></a>
- The draw animation looks for the weapon at the skeleton node matching its WEAP AnimationType; the mesh's `Prn` decides where the engine actually parents it. A mismatch = weapon stays sheathed / hands look empty when drawn (seen THREE times: axes with Prn=WeaponAxe but WEAP type Mace; bows with Prn=WeaponBack; shortswords with Prn=WeaponDagger but WEAP type Sword → "invisible while held", fixed 2026-07-15).
- **Shortswords stay on WeaponSword** (they're Sword-type records); **daggers get Prn=WeaponDagger AND the WEAP record refined to AnimationType Dagger (2)** — the filename-keyword refinement runs on BOTH sides (`_remap_prn` in nif_converter.py and `convert_WEAP` in tes5_import/record_types/equipment.py) keyed on the model basename so they can never diverge.
- **Bows must get Prn='WeaponBow'** (vanilla ironbow.nif), NOT 'WeaponBack' — Oblivion uses 'BackWeapon' for both 2H weapons and bows, so `_remap_prn` refines by filename ('bow' in basename).
- **Bows are exempt from the blanket weapon 180° Y-flip** (the war-axe orientation fix applied to every `_WEAPON_PRN_VALUES` mesh): Oblivion bows already match the Skyrim WeaponBow frame — string plane at x≈-15.7 vs vanilla string bones at x≈-13.7, limbs along ±Y. The flip held them backwards (curve toward the archer).
- **Bow bend rig (`asset_convert/character/bow_rig.py`)**: converted bows get the exact vanilla 7-bone chain (Bow_MidBone → Lo/Up chains → StringBones; locals lifted from vanilla steelbow.nif — the rig is the animation contract, BowProject.hkx clips store absolute local bone transforms) + BGED `Weapons\Bow\BowProject.hkx` + BSXFlags Animated bit (0x08). Geometry is skinned with plain NiSkinInstance (vanilla bows never use BSDismember) using the measured vanilla weight profile (Mid→B1 crossfade |y| 4-16, B1→B2 20-36, tips ~58/42 B2/StringBone; string = SB1↔SB2 lerp). String verts are identified from the Oblivion NiGeomMorpherController draw morph (string moves ~28 units vs limb ~7-10; capture BEFORE controllers are stripped) — verified on all 8 vanilla Oblivion bows.
- **SLSF1_Skinned (shader_flags_1 bit 0x02) is mandatory on the bow shape's BSLightingShaderProperty** — without it the renderer never applies bone deforms: the bow renders frozen in bind pose while the graph animates the bones (string never draws, limbs never bend). Shader conversion runs before the rig exists, so `add_bow_rig` sets the flag itself after skinning (vanilla steelbow SF1=0x82400383 has it set).

## NIF torch Prn — Skyrim carries the torch on the SHIELD node (SOLVED 2026-08-01)
<a id="nif-torch-prn-skyrim-carries"></a>
- Oblivion `Prn='Torch'` → **`'SHIELD'`**, not `'NPC L MagicNode [LMag]'`.
- Skyrim holds the torch in the off-hand: vanilla `meshes\weapons\torch\torch.nif`
  ships `Prn='SHIELD'` (and lives under `weapons\`, not `lights\`). The static
  sconce torches under `clutter\common\` carry **no Prn at all** — they are
  placed world objects, so they are not evidence for the carried case.
- `NPC L MagicNode [LMag]` is the spell-**cast** node; its axes point outward
  from the open palm, so a torch parented there renders rotated ~90° with the
  flame sticking out to the left. Weapons were unaffected because they route
  through the `Weapon*` nodes, which is why this looked torch-specific.
- **Sharing the SHIELD node does NOT make it a shield.** The `remapped ==
  'SHIELD'` branch must be split on the ORIGINAL `prn_val`: a torch takes
  **no shield attach transform**. That transform exists only because Oblivion
  straps a shield to `Bip01 L ForearmTwist` while Skyrim glues the root to the
  SHIELD bone at the grip — a torch is authored at the grip in both games, so
  remapping frames throws it ~65° off with a -20.5 forearm-strap offset. This
  was the second, separate cause of "torch orientation completely wrong": the
  Prn was right, the geometry transform was not.
- Vanilla `torch.nif` is identity rotation, zero translation, geometry at
  identity; flame at +Y (`TorchFire` y≈28.96), matching the converted
  `FlameNode1` y=27 / `AttachLight` y=35.
- Torch **does** still need its own BSInvMarker: `SHIELD` is in
  `_EQUIPPED_PRN_VALUES`, so the per-mesh inventory pass skips it and it would
  otherwise ship none. Vanilla values rot (4712, 0, 0) **zoom 0.82** (shield is
  the same rotation but zoom 1.0) → `TORCH_INV_MARKER_*` in `skyrim_overrides.py`.
- Verified against `references/Skyrim Meshes` — **not** the SSE BSAs, which are
  off-limits (see CLAUDE.md); `asset_convert/sources/skyrim_assets.py` is for the
  runtime pipeline only, never for "what does vanilla do here?" debugging.

## <a id="morrowind-held-lights"></a>Morrowind carried lights: Shield Bone, turned onto Skyrim's light axis

**Code:** `asset_convert/character/held_light_morrowind.py`, `_seat_equipment` in
`equipment_rig.py`, `_mesh_plan` in `asset_pipeline.py`, `_item_records` in
`collision/clutter_plan.py`, `register_held_lights` / `placement_angles` /
`held_light_vmad` in `tes5_import/record_types/world_morrowind.py`,
`script_convert/static_scripts/TES4_HoldOnLoad.psc`.

Three symptoms, three causes:

- **Torch at the actor's feet.** A 4.0.0.2 light carries no `Prn` (its extra
  data has no name), so the converted mesh named no attach node and Skyrim
  parked it at the actor root. Morrowind attaches a carried light to the
  shield's own `Shield Bone` (OpenMW `npcanimation.cpp`, `PRT_Shield` for
  `Slot_CarriedLeft`), translated by the model's `BoneOffset` node
  (`sceneutil/attach.cpp`). Every carriable LIGH model of a TES3 export
  (`DATA.Flags & 0x2`; 151 in Morrowind.esm, 524 in Tamriel_Data, all
  4.0.0.2) now takes `Prn = 'Shield Bone'` from the mesh plan, remapped to
  `SHIELD`. An authored `Prn` still wins.
- **Lanterns and candlesticks not pickable.** Every Morrowind light root
  carries `NCO`, and LIGH is a fixture type, so `collision_source` honoured
  the flag and shipped no body; Skyrim aims the crosshair at an item through
  its collision ([fixture_plan](asset_convert_nif.md#morrowind-collision)).
  A carriable light is now also an item (`clutter_plan`, its authored weight
  as mass), and an item-named mesh keeps its body whatever its flags. The
  result matches vanilla `torch.nif`: BSX 195, a dynamic body.
- **Placed lanterns fell off their hooks.** Don't Havok Settle alone does not
  hold a body that hangs in the air: on the headless instance all 7 Seyda Neen
  `light_com_lantern_02` refs dropped 80-210 units with no one near. Vanilla's
  answer is `defaultDisableHavokOnLoad` on the ref (852 Skyrim.esm REFRs carry
  it, most also flagged Don't Havok Settle): OnLoad/OnCellAttach keyframe the
  ref, a hit or grab releases it. Alone it still left every lantern exactly
  47.5 units low: Havok moves the body before the event runs. The static
  `TES4_HoldOnLoad` extends it and then calls `MoveToMyEditorLocation()`;
  measured, all 7 then hold their authored Z to 0.01, and picking one up still
  works. `held_light_vmad` puts it (with `havokOnZKey`) on every placement
  of a held-light model: 2,529 refs in Morrowind.esm, all LIGH (wall torches,
  candles, lanterns). A light dropped from the inventory is a new ref without
  it and falls normally.

**The frame.** Measured on `base_anim.nif` and the vanilla skeleton:

| | Morrowind (`Shield Bone` frame) | Skyrim (`SHIELD` frame) |
|---|---|---|
| Model origin | `BoneOffset` lands it on `Bip01 L Finger1`'s base (-11.47, 1.27) | at `NPC L Finger20`'s base (0.23, 0.37) |
| Light axis | +Z (torch flame at z 34) | +Y (vanilla `TorchFire` y 29; Oblivion torch02 too) |
| Hand to elbow | +X (0.999) | (-0.899, 0.019, 0.439) |

Both put the model origin at the knuckles, so no translation; the rotation
sends +Z to +Y and +X to Skyrim's elbow direction (orthogonalised), which
fixes the roll. The shield's anatomical hand-frame mapping does NOT work
here: Morrowind's bind thumb is posed differently, and through those frames
the torch came out along -Z. Converted: torch along +Y with its flame at y 34,
the lantern hanging below the fist, the candle upright.

**Placements turn back.** The one model is also the placed light, and the
wrapper bakes the turn into an inner node that a placed ref renders too. So
`placement_angles` rewrites the DATA rotation of every ref whose base model is
such a light (any base type, masters included) to `M @ R`, which renders
exactly Morrowind's pose (residual 1e-15 over 200 random angles).

Blast radius in Morrowind.esm: 53 models (all under `l/`), 175 bases (151
carriable LIGH, 23 fixed LIGH sharing a carriable model, 1 ACTI), 2,529 refs
re-angled (2,241 carriable, 288 fixed). A fixed light sharing a carriable mesh
also gets the dynamic body: it can be knocked, but not taken.

Confirmed on the headless instance (Arrille's Tradehouse): before, the
crosshair on an Iron Candlestick offered the bottle beside it; after, "Steal
Iron Candlestick", still upright. The torch is held upright in the left fist,
the Travel Lantern hangs from it.

## NIF shield conversion
<a id="nif-shield-conversion"></a>
- Shields use BSFadeNode root + Prn='SHIELD' (same as weapons, NOT NiNode like worn armor)
- **Orientation fix**: Oblivion shields are modeled with thin (face-normal) axis along Y. Skyrim's SHIELD bone expects it along Z. A +90° rotation around X is applied to the BSFadeNode root. Root rotation baking wraps this in an inner NiNode.
- **BSInvMarker**: Shields need BSInvMarker for inventory display: rot=(4712,0,0), zoom=1.0 (from vanilla ironshield.nif). Without BSInvMarker, shield is invisible in inventory. Shields keep this constant — they are exempt from the per-mesh inventory-orientation pass (see BSInvMarker section below).
- Oblivion Prn values for shields: 'Shield' or 'Bip01 L ForearmTwist' → remapped to 'SHIELD'
- Oblivion shield geometry names: 'Shield:0', 'Shield:2' (single geometry block, no skin)

## NIF armor ground model (_gnd) conversion
<a id="nif-armor-ground-model-conversion"></a>
- Armor/clothing _gnd files need **BSInvMarker** for inventory display. Without it, items are invisible in the inventory 3D viewer.
- BSInvMarker is added during NiNode→BSFadeNode conversion when `_is_gnd and _in_armor_dir` (constant rot=(1570,0,0) as an initial value), then **recomputed per-mesh by the inventory-orientation finalize pass** (see below).
- BSXFlags: vanilla gnd files use 194 (0xC2); our converted use 130 (0x82). Both load fine.
- **Ground-model detection must match the bare `gnd` suffix, NOT `_gnd` (fixed 2026-07-28, `_is_ground_model`)**: Bethesda's convention is `<item>_gnd.nif`, but assets that came through a Morrowind→Oblivion conversion lost the separator. Morroblivion rewrites `_` as `u`, so the same files arrive as `<item>ugnd.nif` (`cumurobeucommonu02ugnd.nif`, cf. `TXUCUclothwrap01`); others drop the separator after a body-part word (`...shoegnd`, `...shirtgnd`, `...pgnd`, `amuletcommon1gnd`). Census of `export/`: **1,120 files use `_gnd`, 195 do not** — every one of the 195 was misread as *worn armor*. Three failures follow from that single flag, and they are exactly the reported symptoms:
  1. `_is_worn_armor` becomes true → root stays **NiNode** instead of BSFadeNode, so the item **has no collision and floats where it was dropped / can't be picked up**;
  2. the `_is_gnd and _in_armor_dir` guard skips **BSInvMarker** → invisible/unoriented in the inventory viewer;
  3. worst, the `not _is_gnd ... and has_skin` guard lets a *static* ground model be **FK-retargeted onto the Skyrim biped** — this **mangles the mesh**. 48 of the 195 are skinned and were being deformed this way.
  The mangling looks like a mesh-orientation bug (the robe's source bbox is X ±47, Z −86→32, i.e. apparently "on its side") but the source geometry and its bind data are correct and upright — the wide/negative extents are just sleeves and the down-the-bone bind offsets. Nothing needs to be "stood up" first; the mesh only had to skip the retarget. Worn variants of the same items (`cumupantsugucommon010.nif`) always looked fine because they take the worn path legitimately.
  Matching bare `gnd.nif` covers all three spellings. A worn mesh would have to genuinely end in the letters "gnd" to false-positive, which no body slot or equipment word does (verified: the char preceding `gnd.nif` across all assets is only `_`, `u`, or a body-part/index character, plus files named exactly `gnd.nif`).

## BSInvMarker inventory orientation (learned 2026-07-18)
<a id="bsinvmarker-inventory-orientation"></a>
- **Engine convention** (derived empirically with `tools/inv_marker_survey.py` (removed 2026-08-25) across ~500 vanilla meshes, mean alignment 0.97+): stored ushort angles are milliradians; the inventory view rotates the model by `M = Rx(-rx/1000) @ Ry(-ry/1000) @ Rz(-rz/1000)` (column-vector, XYZ order, negated angles) and the camera looks along **+Y** with **+Z as screen-up** (screen-right = X). Reproduces vanilla exactly: ironshield (4712,0,0) = −Z face toward camera; cuirassgnd (1570,0,0) = +Z face toward camera with model −Y at screen-up; iron weapons (4712,6283,0) ≈ pure Rx.
- **Per-mesh computation** (`asset_convert/nif/inv_marker.py`): the finalize pass at the end of `_convert_nif` orients each mesh so the side with the greatest front-facing projected area (of the six area-weighted PCA axis directions of the triangle soup) faces the camera. Screen roll keeps model +Z at screen-up (upright items stay upright); when the view normal is ±Z (items modeled lying flat: books, pelts, plates, gnd armor) it follows the vanilla cuirassgnd rule (−Y up for face-up items, +Y for face-down). Hidden geometry (flags & 1), `Blood*` decal shapes and EditorMarkers are excluded from the analysis.
- **Scope**: applied to every non-creature, non-skinned BSFadeNode root — a marker is inert on meshes never shown in inventory, and clutter/books/ingredients/keys/soul gems have no reliable path signature. Existing markers (gnd) are recomputed; missing ones are added (zoom 1.0).
- **Weapons/shields/quivers are exempt** (`_EQUIPPED_PRN_VALUES`, matched on the post-remap Prn): conversion normalizes them into vanilla attachment frames (Prn node convention / SHIELD attach transform), so the vanilla-derived constants are already exact. The computed value would also flip shields: a shield's concave strap side genuinely has more visible area than its display face.
- Geometry math uses PyFFI's row-vector transform convention throughout — the survey validated stored-marker ↔ pyffi-space relationships end-to-end, so the generator must use the same gather code (`gather_area_normals`).

## NIF skin retargeting (Oblivion → Skyrim skeleton)
<a id="nif-skin-retargeting"></a>
- **Critical**: Oblivion skeleton uses X-up coordinates (spine along X axis). Skyrim uses Z-up (spine along Z)
- **Current approach: Corpus search + L-BFGS-B continuous optimization**:
  1. `tools/generators/kf_animation_explorer.py --build-cache` searches 453 .kf animation files with parallel parsing (ThreadPoolExecutor, 31 workers, ~36s)
  2. Per-bone transform library: 65 bones, 336K candidates from entire animation corpus
  3. Chain-level softmax blend (T=1.0, effectively argmin) over ~25K coherent frames per chain (left/right arm, left/right leg — body chain excluded)
  4. **Multi-start L-BFGS-B refinement**: 50 starting frames per chain, axis-angle rotation perturbation bounded to ±0.35 rad (~20°), parallelized with ThreadPoolExecutor. Discovers poses NOT in the .kf corpus.
  5. L/R mirroring for symmetry
  6. Pre-computes delta matrices `inv(rest_world) @ anim_world` per bone, saved to `asset_convert/generated/best_animation_pose.json`
  7. `skin_retarget.py` Phase B.1: loads pre-computed deltas, applies standard LBS using OB skin weights: `v' = Σ w_i * (v @ delta_i)`
  8. Phase A: repositions bones to Skyrim skeleton positions
  9. Phase C+D: recomputes bind matrices (`manual_update_bind_position`) and skin partitions
  10. **FK+Gaussian double-deformation MUST be avoided** — Gaussian spatial blend only runs when FK was NOT applied.
- **FK results**: Post-mirror RMSD 9.64 (was 9.73 corpus-only). Legs: 2.8/1.8→1.08/1.08 (62% improvement). Arms: 4.4→4.0 (10%). 37/37 tests pass, 396 armor NIFs 0 errors.
  - **`_mat3_to_quat` NIF convention**: This function expects a column-vector convention matrix. PyFFI Matrix33 / NIF matrices use row-vector convention so `_mat3_to_quat(NIF_Matrix)` returns the CONJUGATE. In `skin_retarget.py` the delta matrices are numpy column-convention, so pass `_mat3_to_quat(delta[:3,:3].T)` (transpose, no sign flip). For collision baking this is moot — **do not apply _mat3_to_quat to bhkRigidBodyT at all**.
- **Spatial blend residual was wrong direction**: `v_spatial` (spatial blend from OB rest ≈ 50% to SK) minus `v_fk` (FK ≈ 90% to SK) = vector pointing BACKWARD toward the LESS-transformed position. DQS inherently handles joint boundaries — no separate residual needed.
- **ProcessPoolExecutor causes issues on Windows**: Exit code 1 + slightly worse results. Reverted to sequential `for` loop for L-BFGS-B multi-start. Module-level `_lbfgsb_trial_worker` kept (clean, no harm). ThreadPoolExecutor for first kf-parsing step is fine (I/O-bound).
- **Geometric limit**: Arm RMSD ~4.0 is the minimum achievable with rotation-only optimization. UpperArmTwist (err=13.4) and ForearmTwist (err=9.4) contribute 56% of arm cost from bone LENGTH differences between OB/SK skeletons. Excluding twist bones from cost made mesh quality WORSE (larger main-bone rotations).
- **Body chain**: Including spine in optimization gives spine RMSD 5.59 but BREAKS cuirass edges (18.8% fail) — spine deltas distort LBS. Spine gets identity delta; Phase A handles repositioning.
- **Gaussian spatial blend (fallback)**: Only runs when best_animation_pose.json is absent. Uses distance-based Gaussian-weighted bone blending with σ=20.
- Vertices in OB armor NIFs are in standard world-space coordinates (Z-up), NOT in the OB convention-rotated space.
- NiSkinData B_bone = inv(W_sk_bone) when M_mesh = identity (standard for skinned armor)
- Skeleton data: `asset_convert/generated/skeleton_bones_skyrim_{male,female}.json` and `skeleton_bones_oblivion.json`
- Female armor detected via `/f/` in path → uses female skeleton data
- PRN meshes (single bone, identity B) are NOT reposed — they're rigidly attached to one bone
- **Critical**: ALWAYS use `manual_update_bind_position()` instead of PyFFI's `update_bind_position()`. PyFFI's version computes wrong B values when geometry has a non-identity local transform. The manual numpy version handles this correctly.
- **Test suite**: `tests/test_skin_retarget.py` — 37 tests covering skeleton loading, bone mapping, MBW=I, vertex deformation, bone position accuracy, edge length preservation (<10% failure for cuirass, <5% for boots), full converter integration, skin partitions, PRN handling, BSDismemberSkin. All 37 pass.
- **Previous approaches that FAILED** (16+ attempts):
  - v2 bind-matrix-only (no vertex deformation): Arms stuck in A-pose at rest.
  - Skin-weight-based DQS/LBS: Sharp weight boundaries → 24-82% edge failure
  - Gaussian spatial blend alone: 40-50% displacement dilution on arms (normalized weight averaging)
  - FK LBS + Gaussian together: Double deformation → 13.9% edge failure
  - Laplacian-smoothed mesh weights: Created discontinuities. REVERTED.
  - Global/per-mesh inverse filter, RBF interpolation, 2x global overshoot: All failed (see repo memory for full list)

## Retarget destinations: another rig than Skyrim's
<a id="retarget-destinations"></a>

**Code:** `Destination`, `SKYRIM` and `retarget_skin` in `asset_convert/character/skin_retarget.py`;
`--target` in `tools/generators/kf_animation_explorer.py`

The source side was already a parameter (Oblivion, FO3/FNV and Morrowind skeletons, each with its own
pose cache). The destination is one too: a `Destination` names its rest skeleton per sex (the same
world-4x4 JSON as `skeleton_bones_skyrim_*.json`, in the source NIF's units and axes), a source-to-
destination bone map, and the pose cache per source skeleton. `SKYRIM` wraps the existing files, and
every Skyrim caller uses it unchanged.

- `retarget_skin(data, destination, female)` runs only the rig-independent phases: bake to bind pose
  (0), the pose cache's FK pose (B), bones onto the destination's frames (A), binds from them (C). No
  body wrap (its field is fitted to Skyrim's bodies) and no skin partitions or dismember slots (a
  Skyrim NIF's format). Bones keep their source names; the caller renames them.
- `retarget_skin_to_skyrim` shares Phase C through `_bind`; partitions stay its own step.
- The pose cache for another rig: `python -m tools.generators.kf_animation_explorer --build-cache
  --target <skeleton.json> <bone_map.json> <out.json>`. Without `--target` the run is Skyrim's, as
  before.
- No regression: five worn meshes (iron cuirass male and female, iron helmet with its two beast
  variants, a lower-class shirt, a Nehrim Eyren battledress) convert byte-identically before and
  after (`PYTHONHASHSEED=0`, `nif_batch`), and `tests/test_skin_retarget.py` and
  `tests/test_armor_source_rigs.py` pass unchanged (47 passed, 9 skipped).
- First user: OBRConversion, onto Oblivion Remastered's human rig (`obr_convert/worn.py`).
- **The body wrap takes the destination too.** A `Destination` also names its wrap field npz, its
  target body surfaces per (gender, group, weight), the wrap groups it has (a `head` group is what
  turns the head-gear fit on), how to pose a reference body part without the wrap (`pose_body`), and
  whether its body is hidden under worn gear (`hides_body`). `body_wrap_build.build_field(...,
  destination=)` fits the source body onto that surface, scaling limb segments by the destination's
  bone map; `deform_geoms_wrap` reads the destination's pose cache. Skyrim's male field built through
  the destination path is array-identical to the one built before, and the five worn meshes above
  convert byte-identically.
- **A body that shows under worn gear (`hides_body` False).** Oblivion and Skyrim hide the covered
  body part, so the push keeps a vertex's authored depth inside the source body (collars, waist
  wraps). Oblivion Remastered does not hide its body (its own worn meshes sit outside it: iron cuirass
  0.6% of area more than 2 units under the skin), so there a vertex authored inside counts as
  touching, and the push measures against the destination's real body (`_exact_target`, every
  triangle reliable) instead of the fitted source body: the fitted surface's stretch reliability
  (0.44-0.53 across a female bust fitted onto a different bust) let the push move such vertices only
  half way. Tried and reverted: also clearing each armor triangle's centre and edge midpoints (the
  remaining under-skin area is large flat triangles across body curves); it cut that area by under a
  tenth and made the run 2.5 minutes slower.
- **The head fit onto another destination's head.** With a `head` group, `build_field` builds
  [head_fit](#head-gear-fit)'s arrays onto the destination's own head surface, about the bone its map
  gives `Bip01 Head`, with its body as the neck column; they are saved in the destination's field npz,
  and `head_fit.fit_head_gear` / `field_deltas` / `fit_available` read another field by `field=`
  (`head_fit.field_of(destination, female)`; None is Skyrim's, as every Skyrim caller passes). Skyrim's
  own head data (the UV-correspondence seed against `malehead.nif`, the race-group morphs, the beast
  race heads) is only taken where `Destination.skyrim_heads` (True for `SKYRIM`). Skyrim's male field
  rebuilt after the change is array-identical (37 of 37 arrays); the head, hair and source-rig tests
  pass (62). On Oblivion Remastered's head the field moves Oblivion's scalp by 1.3 units on average,
  2.2 at most; its rigid horned helm then has 17 vertices more than 1 unit under the game's head skin
  instead of 51, every one of them authored as far inside Oblivion's own head.

### Aimed limbs (`--aim`)
<a id="aimed-limbs"></a>

**Code:** `_aim` in `tools/generators/kf_animation_explorer.py`

The search scores joint POSITIONS, so where the two rigs' limb segments differ in length no rotation
puts every joint on its target, and the least-squares compromise bows the limb. Oblivion's upper
arm is 21.8 units and forearm 14.8; Oblivion Remastered's 19.4 and 19.1. Against that rig the
search left the hand 2.2 off but the elbow 4.7 FORWARD of the rig's elbow (upper arm 1.4), and
sleeves sat visibly in front of the body's arms.

`--aim` runs after the search: each limb-chain bone with a target below it, parents first, is put
on its target joint and turned by the rotation (Kabsch over unit directions) that best takes the
directions to the chain bones one and two levels below it onto the target rig's; with only one
direction (or collinear ones) the shortest arc, so no roll is invented. Each segment then lies along
the target's segment from the target's joint; a length difference shows only along the limb. It is
opt-in: Skyrim's cache is built without it.

An aimed cache is mirrored from the LEFT side (`_mirror_from_left`): every right bone takes its left
twin's delta, X-mirrored, so the two sides are exact mirror images and, both rigs being symmetric,
the right side stands on its joints too. Neither of the alternatives works: the search mirror
averages each bone's two deltas on its own, whose translation depends on its rotation, so two exact
sides with different roll (kept from the corpus frame where the directions fix none) averaged to an
upper arm 20.8 units off its joint (forearm 8.2) while the hands stayed exact; not mirroring at all
left the sides rolled differently (one pauldron twisted against the other).

### Unscored bones follow their parent
<a id="unscored-bones-follow-their-parent"></a>

**Code:** `_follow_parents` in `tools/generators/kf_animation_explorer.py`

The pose search scores bone POSITIONS only. A bone with no target below it (the arm twists, the
shoulder and wrist helpers, the last finger joints, the toes) moves no scored position by turning,
so its rotation is whatever the chosen corpus frame happened to hold, and the L/R mirror then edits
each bone's delta on its own. Measured on the cache built for Oblivion Remastered's rig: upper-arm
twist 40.1 degrees off its upper arm, forearm twist 46.2 off its forearm, shoulder helper 9.9 off the
clavicle it hangs from. Mesh weighted to them was torn into spikes: iron cuirass shoulder vertices
(0.71 twist, 0.29 clavicle) stood 14.9 units off the body, 11 above the shoulder. Every such bone now
takes its parent's delta (its rest pose against its parent), parents first; the spikes are gone.

- Skyrim's shipped `best_animation_pose.json` was **not** rebuilt. It holds the same kind of offset,
  smaller (upper-arm twist 10.8, forearm twist 16.4, shoulder helper 0.0 degrees off their parents);
  a rebuild would take them to 0 and so change Skyrim output.

## Distorted worn clothing — nested bones placed with the wrong operand order (SOLVED 2026-08-25)
<a id="distorted-worn-clothing-nested-bones"></a>

- **Symptom**: worn shirts and armour render with long tapering spikes shooting
  out of the body, while torso and trousers sit correctly. Reported in game on
  Nehrim's `LowerShirt10` ("Flickweste", `Clothes\LowerClass\10\M\shirt.NIF`).
- **Cause**: Phase A of `retarget_skin_to_skyrim` computed a nested bone's local
  transform as `inv(parent_W) @ W_sk` — the COLUMN-vector form. This module is
  row-vector throughout (`m44_to_np` puts translation in row 3, and
  `get_transform` composes `world = local @ parent`), so the correct expression
  is `W_sk @ inv(parent_W)`. Now `skin_retarget.local_for_world`, guarded by
  `tests/test_skin_retarget.py::TestLocalForWorld`.
- 🔴 **Why it hid for months although the line never changed.** `git log -L`
  shows it untouched since the initial commit. Bones parented DIRECTLY to the
  skeleton root take the `parent is skel_root` shortcut and never multiply at
  all — and the output's bone tree used to be **flat**, every bone a direct
  child of the root. `7c6e3df` ("bake geometry to skeleton space before
  retargeting", 2026-07-28) made the tree **nested**, and from then on every
  bone below the first level ran through the faulty line. Verified by building
  the same mesh in a throwaway worktree at `f43ec32`, the commit before: 0
  misplaced bones there, 14 of 22 one commit later.
- **The signature to recognise it by**: clavicle, pelvis and neck are EXACTLY
  right (depth 1) while everything below them is displaced, and the error
  compounds down each chain. Measured on the shirt: UpperArm 85.87, Forearm
  162.78, Hand 275.97, Spine2 20.76 units — and the wrong operand order
  reproduces those four numbers to four decimals.
- 🔴 **Why no structural check could see it, and what to check instead.**
  `manual_update_bind_position` derives the bind matrices FROM these node
  positions, so the file stays internally consistent: weight pairs (587/587),
  `_0`/`_1` rig equality, skin partitions, dismember slots, bone names, no
  missing bones, and `S @ B_i @ W_i = I` all pass. The game animates the
  ACTOR's skeleton instead, which is where the disagreement lives. The only
  check that sees it compares bone node positions against the skeleton —
  `tools/skin_skeleton_check.py`. This is the concrete case behind CLAUDE.md's
  "a CLEAN audit is not an alibi".
- **After the fix** (full `--meshes-only` rebuild, spot-checked in game by the
  user 2026-08-26): clothes and armour female 100% correct nodes, armour male
  99.1%, clothes male 94.1%; the reported shirt 14/22 → 0. `weight_pair_check`
  unchanged at 587/587, so nothing that worked before regressed.
- **Ancestor-only nodes are placed too.** Phase A used to move only the
  bones some skin references, so a tree node kept only as an ancestor (a
  robe's `Neck`, and the clavicles under it) stayed at its source frame while
  its children moved; the body splice then bound fill skin to it by name and
  tore it away. Every node with a Skyrim target is now placed, root first:
  skin-bone world frames, vertices and binds are unchanged (Oblivion iron
  armor and shirt byte-identical), and Morrowind worn meshes with a
  misplaced node fell 232 -> 2 of 842.
- **Not yet diagnosed**: about a dozen male meshes keep 1–2 misplaced nodes
  each (`upperclass\01|03|05\m\shirt`, `middleclass\02\m\pants`,
  `middleclass\mcshirtsneaky\m\shirt`, `nehrimsoldier\m\cuirass03`), offsets
  6.7–67.4 units. Smaller, and mechanically different from the Phase A fault.


## Creature skin render crash — >80 skin bones per shape (SOLVED 2026-07-10)
<a id="creature-skin-render-crash-80"></a>
- Symptom: render-thread `EXCEPTION_ACCESS_VIOLATION` in a VCRUNTIME140 memcpy
  (`vmovdqa [rcx+…]`) inside BSBatchRenderer pass setup (BSUtilityShader =
  shadow-depth pass); crash objects show NiSkinInstance/NiSkinPartition +
  BSTriShape named `"(<armo fid>)[0]/(<arma fid>) [50%]"`. FormIDs resolve
  (via `tools/esm/tes5_esm_reader.py <esm> --formid <fid>`) to the generated
  creature skin ARMO/ARMA.
- **Root cause (proven by crash-log registers)**: SSE memcpys one 3x4 matrix
  (48 B) per NiSkinInstance bone into a fixed **80-matrix (3840 B) buffer**.
  Imp = 85 bones → copy size RBP=4080=85×48, fault at dest offset 3840=80×48,
  R8=464 remaining. Per-partition bone counts are irrelevant; the per-shape
  TOTAL is the limit. Vanilla max: dragon, 77. The crash needs the shadow
  path, so >80-bone actors can *appear* fine where no shadow-casting light
  hits them (mehrunesdagon/spiderdaedra initially seemed unaffected).
- **Fix (in-game verified)**: `skin_bone_cap.merge_oversized_skin_bones()` —
  merge the lowest-total-weight LEAF bones into their parents until ≤78
  (SSE_MAX_SKIN_BONES; vanilla max is 77 and splitting at exactly 80 froze the
  game, so stay clearly under). Bind pose is exact (B·W=I at rest); only tip
  articulation (fingertips/ear tips/eyebrows) is lost. Weights renormalized;
  partitions regenerated afterwards.
- **Where it runs matters**: called from `merge_creature_body()` AFTER rig
  grafting — Oblivion body-part NIFs store their skin bones FLAT (no
  parent/child links), so leaf detection only works on the merged rig. The
  hierarchy lookup is BY NAME (bone pointers aren't tree members at part
  stage). Affected creatures: imp 85→78, spiderdaedra 88→78, mehrunesdagon
  98→78; all other 151 merged bodies were already ≤80.
- **Skinned meshes outside the creature pipeline need it too** (2026-11-15, headless run 53c): the MQ16 finale
  activators `creatures/endgame/battle.nif` and `entry.nif` (EndgameBattle / EndgameEntry) carry Dagon's own
  98-bone skin and are converted by `nif_converter`, which never capped. The game exited on the main thread in the
  same memcpy (AddrLib 108322 copies bone count x 48 bytes into constant-buffer slots 10 and 9: 0x1260 = 98 x 48)
  right after MQ16 stage 35. `skin_bone_cap.cap_skin_bones` is now the one cap-and-repartition step, run by
  `merge_creature_body` and by `nif_converter` for every skinned non-creature mesh; census of the 10,413 shipped
  Oblivion meshes: these two were the only shapes over 80 (both now 80). Nehrim: the same two, plus
  `ptcreatures/firedemon/firedemon.nif` (85) and `ptcreatures/spiderspriggan/sprigganspider.nif` (88, also the
  model of the placed activator PTCreaturesSpiderSprigganSprigganSpider). Those are creature body parts with their
  bones flat under the root, so the general converter takes the hierarchy from the folder's `skeleton.nif`, which
  outranks the mesh's own flat tree; both now 80. (`actors/nehrim/nehrim/imp/scaleimp.nif`, 85, is a creature-folder
  file no record names.) Old-mesh A/B in game: the finale checkpoint with the 98-bone `battle.nif` / `entry.nif`
  crashed while loading in the same memcpy (pid29888); with the capped meshes Dagon renders whole
  (temp/run52/endgame_ab/battle_after_1.png). Merged away: 16 finger joints, `Bip01 L Sholder01`, `Bip01 Eye Lids`.
- **Shape-SPLITTING does NOT work** (tested in-game: game froze) — don't
  split skinned shapes to duck the cap; merge bones instead.
- Diagnostics: `tools/nif/skin_partition_dump.py <nif>` (per-shape/partition
  bone/vert/tri counts, flags >80-bone shapes + index-range problems).

## <a id="prn-attached-rigid-pieces"></a>PRN-attached rigid pieces take no FK compensation
<a id="prn-rigid-piece-offsets"></a>

PRN-attached rigid pieces (no real skin in the Oblivion NIF; rigid-skinned
to the Skyrim bone by nif_converter._add_prn_skin).  Their verts are
authored in an upright bone-pivot frame and land EXACTLY in the Skyrim bone
frame after retarget, so the FK-deformation compensation offsets in
ARMOR_PIECE_OFFSETS (e.g. helmet dz=+7, tuned on genuinely skinned helms
like TownguardCho) must NOT be applied — they pushed rigid helms on top of
the head.  The only correction needed is the anatomical difference between
the heads in their respective head-pivot frames, measured from
OB headhuman.nif vs SK malehead.nif (see docs/commentary/asset_convert_nif.md):
  skull top   OB +13.6  SK +11.5  -> dz = -2.1
  Y span      OB [-3.75, +11.31]  SK [-5.97, +11.58] -> the SK skull


### <a id="prn-multi-shape-bone-frame"></a>Every shape of a PRN piece gets the SAME bone frame

A PRN piece's own node translation is an offset WITHIN the piece, not a second
attachment point, so the bone position belongs on every shape equally and the
shape's own offset has to survive it. Two wrong ways, each measured:

- **Overwriting the node outright** drops the piece's own offset. Armun-An
  Bonemold (node y=+2.8567) landed 3.33 units behind the skull once the PRN
  sy=1.165 scale amplified it.
- **ADDING the bone position to the node** is right only for a single-shape
  piece. With two shapes it offsets them against each other, which split the
  Imperial Legion helm (`Helmet:0` at origin, `default` at x=-1.6) into a
  centered half and a shifted half.

Correct: bake each shape's own transform into its verts (`bake_block_transform`),
then give every shape the identical bone frame. Rigid skinning ignores node
transforms at render time anyway, and the identity bind `_add_prn_skin` writes
needs the verts to carry the offset.

### <a id="prn-bone-local-frame"></a>An authored Prn piece sits in its bone's own frame

**Code:** `bake_bone_local_shape` in `asset_convert/character/skin_retarget.py`.

The bind above reads a Prn shape's verts as UPRIGHT offsets from the bone's
pivot (world axes), the form Morrowind's assembly writes on purpose
(`morrowind_armor._adopt_rigid`). An authored `Prn` attaches the model as a
child of the bone, so Oblivion and FO3/FNV store their verts, and every
node offset inside the piece, in the bone's OWN rotated frame. On the head
the two coincide (Skyrim's `NPC Head [Head]` bind rotation is identity to
0.01), which is why helmets came out right. On a rotated bone they do not:
the FO3 Pip-Boy (`pipboy3000\pipboyarm.nif`, `Prn` = `Bip01 L ForeTwist`)
landed 11 units off the forearm toward the hip, its centre at bone position +
the raw local offset ((-15.6, -1.1, 79.0) against the bone at (-26.5, -0.8,
77.6)).

Turning the verts by the Skyrim bone alone is not enough either: the bones
sit at different places along the limb. FO3's `Bip01 L ForeTwist` shares the
elbow with `Bip01 L Forearm` (the Pip-Boy authored 10.75 units down an
18-unit forearm), while Skyrim's `NPC L ForearmTwist1` sits 63% of the way
to the wrist, so the device landed over the hand. The anchor is where the
SOURCE bone sits once posed onto Skyrim's rig (`_posed_source_frames`, the
same animation deltas that place the skinned sleeve beside it): FO3's posed
ForeTwist lands at (-22.4, -4.4, 88.3), 2.6 units from Skyrim's elbow; the
twist roll differs by 3 degrees. A bone with no pose delta (the head) keeps
the Skyrim bone's own frame, so helmets moved 0.05 units.

So for a non-Morrowind source each Prn shape gets its whole chain up to the
piece root and that posed frame baked into its verts, less the Skyrim bone
position, which turns them into the same upright offsets, and its node keeps
only the bone position.

Two more things the Pip-Boy showed, both by a loose test copy on the
headless instance:

- **A skinned shape under a child node is never drawn.** Hiding
  `PipBoyArm:0` left nothing at all where the screen, glare, buttons and
  knobs should be: all of them hang under their own NiNodes
  (`pipboyscreen`, `PipBoyButton01`...), and Skyrim's biped attach walks only
  the model root's own children (Biped 15712 loops `root+0x118`, as FNV's
  `AttachBipedModel` does). Vanilla agrees: 1,733 of the 1,744 skinned shapes
  under `meshes\armor` are direct root children, and the 11 that are not are
  amulet ground models (`*amuletgo.nif`), never worn. So each baked shape moves
  up to the root.
- **The bone's bounding sphere is refit after the bind** (`_fit_bone_spheres`).
  `rigid_skin_data` measured it before the shape's own offset was baked in,
  which left the buttons' spheres at the bone pivot with the verts 5 units
  away. Prn census of worn gear: Oblivion armor 34 on `Bip01 Head` and 34
shields on `Bip01 L ForearmTwist` (`prepare_worn_armor` never rigid-skins a
shield), clothes 33 rings on `Bip01 R Finger1`; FO3 armor 37 on `Bip01 Head`,
plus the Pip-Boy on the forearm.

### <a id="rigid-piece-weight"></a>A rigid piece's `_1` grows with its limb

**Code:** `_grow_with_limb` in `asset_convert/character/body_wrap.py`.

A Prn piece is baked as offsets from its bone with the bone position on its node
([bone-local frame](#prn-bone-local-frame)). The `_1` morph skipped rigid pieces only when
their bind was identity at the origin, which these are not, so it fed their bone-relative
offsets to the body morph as world positions and moved them by whatever the body did near
the origin. Measured as vertices more than 0.2 under the matching Skyrim body: the FO3
Pip-Boy (2,783 verts) 121 at `_0`, 531 at `_1`; Morrowind's common shirt 2 sleeves 123 at
`_0`, 217 at `_1`.

Now a single-bone shape whose node sits at its bone keeps its place along the bone's axis
(its first row) and scales out from the enclosed limb's centre by the Skyrim body's `_1`
radius over its `_0` radius there, following that centre. The limb is the body vertices
inside the piece's hull (`dst` of the wrap field, which shares the two bodies' topology).
After: Pip-Boy 112 at `_1`; shirt sleeves 188 (common shirt 1: 270 to 216). Every
multi-bone shape and the identity-bound pieces come out byte-identical (power armor and
the vault suit `_1` matched the shipped files exactly).

Placement itself needs no change: measured in the device's own frame against FO3's body,
the converted Pip-Boy sits on the Skyrim `_0` forearm where it sat on FO3's (0 of 36 skin
verts outside it, seat 0.25 off). Skyrim's forearm there is 11% (`_0`) and 39% (`_1`)
thicker than FO3's (radius 2.75 and 3.45 against 2.48), which is what poked through the
heavy body. Tried and dropped: moving the piece by the wrap field's mean correction at it
(39 to 61% of the skin then poked out; the field's source arm is Oblivion's, radius 2.89).

## Closing the last ~10% cuirass-edge gap — 17 ideas, 11 measured failures
<a id="cuirass-edge-gap-ideas"></a>

Moved out of `skin_retarget.py`, where it was 260 lines of comment above the
first statement. Baseline at the time: **cuirass 10.80%, gauntlets 2.43%,
boots 0.45%** edge failure (thresholds 15% / 15% / 10%).

Root cause, measured: 418/418 UpperBody failures are Clavicle-adjacent
(238 Clavicle-Clavicle + 104 Clavicle-UpperArmTwist + 76
UpperArmTwist-UpperArmTwist). Adjacent vertices carry different bone-weight
ratios, so DQS gives them slightly different effective rotations and the edge
between them stretches. The residual arm RMSD ~4.0 is a rotation-only floor:
UpperArmTwist (err 13.4) and ForearmTwist (err 9.4) are ~56% of arm cost and
come from bone LENGTH differences, which rotation cannot fix.

**Tried and reverted — do not retry without new evidence:**

| Idea | Approach | Result |
|---|---|---|
| 1 | Pre-FK per-chain bone-length scaling | reverted |
| 5 | Post-FK per-chain Procrustes/Kabsch snap | reverted |
| 7 | Targeted twist-bone delta propagation | reverted |
| 8 | Factored global+local FK | cuirass 10.80% -> 13.8% |
| 9 | Edge spring relaxation, bone-dominance anchored | 10.80% -> 8.83%, but UV-seam twin vertices tore visible holes; DISABLED |
| 10 | Laplacian deformation, bone-position constrained | all variants reverted; uniform Laplacian unsuitable |
| 11 | Virtual intermediate shoulder-blend bone | 10.80% -> 10.04%, worse than spring |
| 13 | ARAP | cuirass -> 36.21%, boots -> 18.79% |
| 14 | Weight sharpening, gamma sweep 1.5-4.0 | reverted to gamma=1.0 |
| 15 | Cotangent Laplacian correction | cuirass -> 32.5%, catastrophic |
| 16 | Anchor co-rotation prediction (deformation transfer) | 9.05% -> 9.91% |

**Never tried** (predictions only, no measurement): Gaussian pre-warp (2),
thin-plate-spline warp (3), ARAP as originally framed (4), chain-level affine
FK with shear (6), seam-welded spring relaxation (12), anchor-constrained
spring with co-rotation targets (17).

The pattern across 11 failures: any method that lets non-rigid deformation
touch the mesh globally trades a small edge-length win for large distortion
elsewhere. Idea 9 is the only one that ever improved the number, and it
shipped disabled because the artifact it introduced was worse than the metric
it fixed.

<a id="skin-bind-scale"></a>**A bone's skin transform carries a scale, and the
bake applies it.** Some Morroblivion clothing binds each bone with scale 1.75
and offsets it with an overall skin scale of 0.571 (12 of 247 skinned
clothing meshes: the `common02` robes, the male `expensive02a` robe, and 9
amulets and rings). The bake once read only rotation and translation, so
those shapes came out at 0.571 of their size: on `expensive02a\male.nif` the
skirt sat at z -13..27 instead of 6..76 and the sleeves shrank to the elbows,
leaving the midriff and upper arms empty in game.

## `retarget_skin_to_skyrim` — the four phases, and why the order is fixed
<a id="retarget-phase-order"></a>

`skin_retarget.retarget_skin_to_skyrim` runs four phases in a fixed order.
Each ordering constraint below was paid for by a real defect.

### Phase 0 — bake geometry into skeleton space

Everything downstream (the FK deform, the body wrap, and Phase C's bind-matrix
rewrite) assumes a geometry's stored vertices ALREADY sit in skeleton space.
**That is not part of the skinning contract.** NifSkope renders a skinned mesh
as `bone_world * skin_transform * vertex`, so the authored frame is arbitrary
and it is the bind matrices that stand the mesh up.

Most Oblivion armor happens to be authored with that product ≈ identity, so the
distinction never surfaced — but **81 of 171 Morroblivion clothing meshes** store
geometry in a genuinely different frame.

Phase C (`manual_update_bind_position`) unconditionally rewrites the bind
matrices to `B_i = G @ inv(W_i)`, which FORCES `S @ B_i @ W_i = I`. The
transforms that were standing those meshes upright get destroyed, and the
authored frame cannot be recovered afterwards. So the mesh must be baked into
skeleton space up front — which also makes the raw coordinates mean what every
later stage already assumes they mean.

### Phase B — vertex deformation, BEFORE bone repositioning

The preferred path is the surface-relative wrap: an exact fit onto the Skyrim
body that preserves each vertex's authored clearance from the body surface.
`weight` picks the `_0`/`_1` Skyrim body target for the weight-morph variants.

**The FK animation deform is not dead code superseded by the wrap — it is the
wrap's foundation.** `deform_geoms_wrap` runs `deform_vertices_animation_fk`
internally as its smooth base and only adds the measured correction on top. The
field BUILD itself FK-poses the Oblivion body meshes through this exact path
(with `allow_wrap=False`, so the wrap can never bootstrap from a previous
field), and FK remains the fallback when no wrap field exists for a gender.

### Phase A — move bone NiNodes to Skyrim positions

Bones are processed root-to-leaf (sorted by depth) so a parent's transform is
already set when its children are computed. See `local_for_world` for the
row-vector operand order and why reversing it stayed invisible until the bone
tree became nested.

`manual_update_bind_position` then derives the bind matrices FROM these node
positions, so **a wrong position leaves the file internally consistent** and no
structural check can catch it. In game the engine uses the actor's skeleton
instead, and the vertices shoot off as spikes.

### Phase C+D — recompute skin data, regenerate partitions

A PRN piece hangs off ONE bone: in Oblivion the whole piece is parented to it,
and each shape's node transform positions it within that bone's frame.

## <a id="worn-jewelry"></a>Worn jewelry: rings on the finger, amulets on the neck

**Code:** `asset_convert/character/jewelry.py`, `asset_convert/character/wearable_plan.py`,
`tes4_export/morrowind_armor.py`.

**Slot.** Of vanilla's 105 dismembered amulet meshes in `armor/amuletsandrings`, 104 are partition 35, the slot
their ARMA claims; only the leftover `amulet.nif` is 40. The converter had copied that one, so
no converted amulet drew. All vanilla rings are 36.

**Meshes several records wear.** The slots a mesh is partitioned for are those EVERY wearer claims, else the commonest
claim (equally common ones OR-ed). They were once OR-ed: the Ring of Sunfire shares its mesh with a museum item (`SE38MuseumItem11`)
that claims body, legs, hands and feet, so the ring was partitioned as hands and never drew on its own record.

**Seating a ring.** Oblivion's bands are sized for Oblivion's finger and sank into Skyrim's: only the stone showed.
`measure_band` finds the direction with the widest hole through the ring, the hole's center and radius, and the side
its stone faces; `seat_matrix` lays that on the band of Skyrim's `goldring_1.nif` (stone as `goldringdiamond_1.nif`),
in the finger bone's frame. Size goes by the band's OUTER radius: vanilla's is 1.26 around a hole of 0.81, which
sits inside the finger (0.86-1.0 there on the weight-1 hands), so a thin band matched by its hole vanished under
the skin. The hole is capped at 1.0.

**Morrowind.** That game never shows a ring or amulet worn: its records name no body part, only a ground model. The
exporter names a worn mesh per ground model (`rings`, `pendants` under each gender's worn folder) and the assembler
copies the ground model there. A ring is then seated like any other. A ground amulet is a pendant with a stub of
chain, so `hang_pendant` hangs it on the chain of Skyrim's `goldamulet` (its own gender, `_1` moved onto the weight-1 necklace), textured with the
stub's own texture, and shrinks it by the common ring's ratio of hole to finger (1.56), ground jewelry being modeled
larger than life, and to 7 units at most (Usheeja's tooth and the 6th House lanterns are 15-24 on the ground). Records that name body parts keep them.
