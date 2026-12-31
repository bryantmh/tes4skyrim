# FaceGen: faces, skin tone and tints

**Code:** `asset_convert/character/facegen_egt.py`, `facegen_shape.py`, `face_bake.py`, `face_stage.py`, `faces.py`, `tes5_import/actors/npc_face_mapper.py`

## Contents

- [Baked faces](#baked-faces), [age and dirt](#age-and-dirt)
- [Fallout head parts](#fallout-head-parts), [race beards](#race-beards), [the Ghoul's skin](#own-skin), [flat hair](#hair-normal-maps), [the neck and weight](#neck-weight), [the shipped faces](#shipped-faces), [the skin](#face-skin), [Skyrim's skin](#skyrim-skin), [painted light](#painted-light), [the range of shapes](#shape-range), [hair and beard shapes](#worn-parts), [solid hair and its ends](#hair-layers), [the neck's edge](#neck-seam)
- [The .egt texture basis](#egt-facegen-texture-basis), [the skin tint blend](#skin-tint-blend)
- [History: dark skin](#symptom), [the old census mechanism](#old-mechanism-why-failed)
- [Where the color lives](#where-color-actually-lives), [ruled out](#ruled-out-measurement)

## The symptom
<a id="symptom"></a>

White NPCs — Imperials especially — converted to very dark skin.

## The old mechanism, and why it failed
<a id="old-mechanism-why-failed"></a>

`_RACE_SKIN_TONES` was a census of Skyrim.esm: per race+gender, the top three
`TINC` colors vanilla NPCs use on their skin-tone layer, weighted by count and
picked per NPC by hashing its FormID.

The census itself was accurate. `python -m tools.generators.gen_npc_skin_table --race
ImperialRace` genuinely reports 42 of 185 vanilla Imperial males at
(87, 61, 51). The error was treating that distribution as a target.

Simulated over 2,000 FormIDs, the picker produced:

| race/gender | outcome |
|---|---|
| Imperial Male | **72.3%** at luma 66–71 (very dark), 27.6% at luma 180 |
| Imperial Female | 38.5% at (221,221,221), near-white |
| Nord Male | 95.7% at luma 161–180 |

Vanilla Skyrim's Imperial males are a *bimodal* population (pale Imperials plus
a large body of deliberately dark-skinned Imperial-race NPCs); their mean QNAM
is (0.515, 0.42, 0.374) → luma **112**, between the two modes. Sampling the top
three modes proportionally reproduces the tail, not the center.

And a second defect:

- **The finished skin color was written as the tint**, which the engine blends over
  an already skin-colored texture ([the skin tint blend](#skin-tint-blend)).

## Where the color actually lives
<a id="where-color-actually-lives"></a>

Oblivion authors skin color in the **RACE record**, in two parts:

1. **The body/face part `ICON` texture paths.** Emitted per gender under
   `NAM1`/`MNAM`/`FNAM`, positionally (`INDX` then `MODL`/`ICON`).
2. **The RACE record's own `FGTS` vector** — 50 float32 FaceGen
   Texture-Symmetric coefficients.

The split is exact and is the whole design:

| races | own texture? | race FGTS |
|---|---|---|
| GoldenSaint, Argonian, Khajiit, DarkElf, Orc, Dremora, DarkSeducer | yes | **all zeros** |
| HighElf, Redguard, Nord, Breton, Imperial, WoodElf | no — all share `Characters\Imperial\HeadHuman.dds` | **non-zero** |

A race either ships its own skin textures, or shares another race's and
**recolors them with FGTS**. That is why High Elves are gold and Redguards
brown despite pointing at the same tan human texture. There is no race without
authored color; earlier analysis that found "missing" colors was reading only
the textures.

## The `.egt` FaceGen texture basis
<a id="egt-facegen-texture-basis"></a>

`FGTS` coefficients index the `.egt` file beside the head mesh (e.g.
`meshes/characters/imperial/headhuman.egt`). Layout confirmed byte-exact and
matching `references/pyffi_src/pyffi/formats/egt/egt.xml`:

```
char[8]   "FREGT003"
int32     width         256 for faces, 32 for bodies/ears
int32     height
int32     num symmetric  = 50, matching FGTS's 50 floats
int32     num asymmetric
...       zero padding to 64 bytes
then num_symmetric records of:
    float32   scale      multiplies the planes of this mode
    int8[w*h] R plane    signed per-texel delta
    int8[w*h] G plane
    int8[w*h] B plane
```

Verification: `(9,830,664 − 64) / (4 + 3×65536) = 50.0` exactly, zero
remainder, on `headhuman.egt`; the 32×32 ears file fits the same way.

The engines apply only the first 30 modes: `texel += (race_i + npc_i) * scale_i * plane_i`.
An earlier version of this page read the scale as flag bits and made up a coefficient scale of 0.25.

**Every one of the 50 modes is chromatic; none is achromatic.** Measured mean
per-channel offsets:

| mode | mean ΔRGB | character |
|---|---|---|
| 1 | (−52.1, −4.8, +35.2) | red↓ / blue↑ (warm↔cool) |
| 0 | (+63.1, +80.7, +101.4) | cool cast |
| 11 | (−0.0, +19.6, −10.0) | green↑ / blue↓ |
| 14 | (−1.7, −26.1, −6.5) | green↓ |

This is why searching FGTS for a *brightness* axis fails: the basis is
mean-centered and whitened, per-component variance is flat across all 50
(sd 1.06–2.02), and no single component correlates with luminance. Brightness
is an emergent sum, not a basis vector.

## Ruled out by measurement
<a id="ruled-out-measurement"></a>

- **`textures/faces/<plugin>/<formid>_N.dds`** (2,473 files, one per NPC) are
  **normal maps**, not baked diffuse skin: they sample to ~(128,130,132) at
  saturation 0.01–0.12 across every race. Not a color source.
- **`head<race>f10..m60.dds`** age files are detail/normal maps — flat grey
  (66,65,66). `sample_texture_rgb()` rejects any near-greyscale sample
  (max−min < 4) specifically so these can never be mistaken for skin.

## <a id="baked-faces"></a>Baked faces: the source game's offsets on Skyrim's head

**Code:** `asset_convert/character/facegen_shape.py`, `asset_convert/character/face_bake.py`

Oblivion, Fallout 3 and New Vegas store a face as 80 coefficients (50 symmetric, 30 asymmetric) over the modes in
the `.egm` beside the head. Both engines draw `head + sum((race_i + npc_i) * scale_i * offsets_i)`
(`BSFaceGenModel::ApplyCoordinateToExistingMesh`, `TESNPC::GetFaceCoord`, matched in the New Vegas and Oblivion
decompilations). Skyrim's 19 NAM9 sliders cannot hold that, so each NPC gets a prebuilt head.

- **Skyrim's head stays.** Its triangles, neck seam and expression `.tri` (same vertex order) stay valid; what it takes from
  the source is under [the source's skin](#face-skin). Offsets fade to zero over the 6 units above the neck seam.
- **Lining the heads up.** The `.tri` files of all four games name the same expressions. The regions `BlinkLeft`,
  `BlinkRight`, `BrowUpLeft`, `BrowUpRight` and `BMP` move give eyelids, brows and lips on each head; nose, chin,
  crown, nape and jaw sides come from the mesh. Median gap after the warp: 0.15 to 0.20 units.
- **Variants.** Fallout's `HeadOld` and `HeadGhoul` share `HeadHuman`'s triangles, so a variant is one more offset.
- **Vanilla's layout.** `BSFadeNode` > bone nodes + `BSFaceGenNiNodeSkinned` > one shape per head part, named by the
  HDPT EditorID. The head's texture slot 3 is the age detail and slot 6 the FaceTint, a flat skin tone (`QNAM`) with
  the tint masks painted over it (measured on Hulda, Lydia and Balgruuf).

- **Plugins with masters.** Skyrim looks for a face in the folder of the plugin that defines the NPC, so an ESP's
  override of an Oblivion.esm NPC is baked into `Oblivion.esm`'s folder. Oblivion's race average is taken over the
  plugin and its masters; over a small ESP's own NPCs alone, a race with one NPC would have no face of its own.

## <a id="skin-tint-blend"></a>The skin tint is blended over Skyrim's own skin color

**Code:** `facegen_egt.skyrim_tint`, `npc_face_mapper._skyrim_skin`

Converted Imperials, Uriel Septim included, came out dark brown. Skyrim's head texture is already skin colored (mean
77, 69, 65), and the tint is blended over it: vanilla Nord men carry (183, 156, 145), Imperial men (112, 97, 86). We
wrote the finished skin color (175, 108, 67) as the tint, so the color was applied twice. The tint is now solved from
the blend `b*b + 2*t*b*(1-b)`, so the game's usual skin gives Skyrim's usual Nord tint and every other tone moves it by
the same ratio, its hue calmed by as much as Skyrim's skin is less colorful than the source's (Jauffre's turned mauve).
"Usual" is the average man of the game's commonest race (Hispanic, Imperial). Women are measured against him too: against their own
average and Skyrim's usual Nord woman, who is near white, Amata came out pale pink. A child's tint is scaled by its race's own
default tone (112, 97, 86 to the grown Nord man's 167, 134, 122), because Skyrim's child skin is the brighter texture. The
bare race texture does not serve: Fallout's NPCs carry offsets darker than it nearly to a person, so against it every
Caucasian came out brown (Butch 150, 88, 40). A raider's tone is taken without the dirt in its texture, which the dirt
mask already shows.

A mod can blank the shared head texture: OCO's `headhuman.dds` is a gray card reading "INSTALL BLOCKHEAD", and with
the human races unread, a Golden Saint became the usual skin and Martin turned purple. A gray `HeadHuman` counts as
the shipped one's mean (198, 140, 108).

The colors themselves are exact: Fallout ships each NPC's finished map (`characters/facemods/<plugin>/<id>_0.dds`), and
over 114 NPCs its mean is 0.49 (own + race) - 1, which the skin shader doubles. The blend is what turns garish near its
ends: at tint 0 the body texture shows orange, at 255 a clipped channel loses its hue. So a tint keeps to the brightness
and the hues of the skin tones Skyrim's RACE offers (`TINC` of the skin tone layer), a human's with the Redguard's.

Fallout's African American average (38, 23, 13) still fell below every tone Skyrim has, so nearly all of them wore the
one darkest tint. Where a game's darkest human race lands under the Redguard's default tone, brightness is stretched
between two anchors: the commonest race wears the usual Nord's tint, the darkest the Redguard's. Oblivion's Redguards
already land there and are untouched.

Elves, orcs and beasts have a head texture of their own in both games, so an NPC of theirs moves Skyrim's default tone
for the race (`TIND`) by how it differs from its own race's average. Against human skin, brown Argonians came out purple.

The NPC's own FGTS is applied too: within one race it spreads a channel by 20 to 44 in
Oblivion and 11 to 19 in New Vegas (whole-texture mean), not the ~1 an earlier measurement here claimed.

## <a id="drawing-faces"></a>Drawing a face without the game

**Code:** `tools/nif/face_render.py`

`python -m tools.nif.face_render <plugin> <EditorID>... --out x.png --original` draws a converted head from its FaceGeom NIF and
textures with Skyrim's tint blend, beside the same person drawn by the source engine's recipe
([the shipped face](#shipped-faces)). It is for comparing skins and shapes. The lights are fixed and plain, and Skyrim's dark
skin is shown 1.9 times brighter so that both games compare: how bright a face looks in game is judged in game.

## <a id="shipped-faces"></a>The source face, exactly as its engine draws it

**Code:** `face_heads.py`, `face_skin.py`

Everything below was checked by drawing NPCs with the source engine's own recipe (New Vegas decompilation, the pixel
shaders of `shaderpackage013.sdp`): `(texture + 2 * (map - 0.5)) * 4 * age map`, lit through the age map's normal map.

- **The files the game shipped.** A loose replacer is passed over (`source_files.shipped`): the coefficients were made for
  the shipped heads. The install these faces were first built from had Oblivion Character Overhaul's heads, whose
  `headhuman.dds` is a card reading "INSTALL BLOCKHEAD", so every Oblivion face was measured on another author's head.
- **The .egt planes run from the bottom row up.** Turned over, own plus race modes match Fallout's own finished maps
  (`characters/facemods/<plugin>/<id>_0.dds`) at a correlation of 0.93 to 0.99; unturned, lip colors land on the forehead.
- **The mesh, not the .tri.** The engine bends the vertices of the `.nif`. Fallout's `HeadFemale.tri` stands up to 0.84
  units away from it, which is enough for hair and beards to cut into the skin.
- **Age maps.** `<head>M10..M60` are looked up by the face's age, down to the nearest decade there is; no map is
  (62, 65, 62). Fallout ships only a flat `M10`; Oblivion's carry its wrinkles, in the normal map.

### <a id="gendered-heads"></a>Nehrim's heads come one for each gender

**Code:** `face_heads.gendered`

Nehrim's archives hold Oblivion Character Overhaul's faces, which need the Blockhead plugin it installs: that swaps
`headhuman_m`/`headhuman_f` (mesh, FaceGen files and texture) in for every race's shared `headhuman`, whose own texture is the
card "INSTALL BLOCKHEAD". The converter does the same when the game's archives hold the variant, never for a loose one: loose, it is
a mod of the player's. Age maps have no variants and keep the shared name.

## <a id="face-skin"></a>The source's skin on Skyrim's head

**Code:** `face_skin.py`, `face_paint.py`

The first faces kept Skyrim's head texture and normal map and moved the head only by what set an NPC apart. They did not
look like the people. Fallout's base head was missing from the shape, and `MaleHead_msn` shades every face as a rugged
Nord whatever its vertices do, with the `Age50` detail map's lines on top.

- **Shape.** The head takes the source's whole face: the posed source head, sized by the landmarks, is what the Skyrim
  vertices are laid onto (`HeadTransfer.whole`). A vertex over 1.4 units from the source skin or turned away from it (inside
  of a lip, lid or nostril) keeps its own place beside it. Oblivion keeps ears in a mesh of their own, so Skyrim's
  ears stay and move to where that mesh is, and only they take the race morph (elf ears). Khajiit, Argonians and Orcs keep
  the old way: offsets from their race's average on Skyrim's head and skin.
- **Normals follow the surface.** The normal map is the source's, turned into Skyrim's layout in tangent space, and the
  model-space flag is cleared. Vanilla's own `ChildHead` is a face-tint shape with a tangent-space map, so the game draws it.
- **Color.** Skyrim shows `b*b + 2*t*b*(1-b)`. `b` is the source texture in Skyrim's layout, `t` the FaceTint, solved texel by
  texel so the face shows the source's shades around the body's tone (`QNAM`): lips, blush, stubble and painted brows
  included. Skyrim's lip, dirt and brow layers are therefore gone from a baked face. At the neck both become Skyrim's own.
- **Sharing.** Color and normal map are one file per head texture and age decade; only the 256-texel tint is per NPC.
- **Matching.** The source head is first bent onto Skyrim's step by step (`bent_onto`; mean gap 0.09 to 0.11 units on Fallout's
  heads, 0.23 on Oblivion's). A vertex or texel then takes the nearest source spot that is also alike in normal and in how it
  moves when the mouth opens and the eyes blink. Without that, cheeks read the red lining of the mouth behind them.
- **Room for the tint.** The shared color is as bright as the average body of the NPCs who wear it, so the usual tint is mid gray
  and leaves the texture as is. At one fixed brightness a Dremora's highlights could not be drawn dark enough.
- **Lips.** Skyrim's lips rest 0.1 to 0.15 units apart; vertices that touch at rest are brought back together after the bend.
- **Children.** Fallout's child head has the adult's triangles at another size, so it is lined up by itself, not as a variant of
  the adult's. A child wears its race's own eyes: the grown eyeballs it was given first did not fit its lids.
- **Eyes.** The iris of the NPC's own eye texture replaces the one in Skyrim's; the eyeball is shifted and sized with its lids.
  Oblivion's irises are drawn at 0.6: its default averages 95 of 255, Skyrim's lightest 57, and at full strength they glowed.

## <a id="shared-by-siblings"></a>Purple faces: one plugin's bake deleted another's skins

**Code:** `face_stage.prune_shared`

The plugins of an imported mod share one output folder, and with it `characters/faces`, the skins and eyes their faces
share. Each bake ended by deleting every shared texture it had not made itself, so converting a mod's second plugin took
the skins of the first one's faces, and the game draws a missing skin purple. Measured on Better Cities (Resources.esm, then
Full.esp): 580 of 1,802 faces. A plugin alone in its folder was hit only where an NPC it no longer writes kept its
old face over the master's good one (3 in Tale of Two Wastelands: Jonas twice, the Pit's arena announcer).

The cleanup now runs after the bake and keeps what any face in the folder names; faces of the plugin just baked are known,
the others are read. An older face whose shared texture is already gone is dropped, so the master's face shows or the game
builds one. A mod converted before this fix needs the import of each of its plugins again to get its own faces back: the
deleted textures are in no other file.

## <a id="face-memory"></a>The faces stay under the import's own memory peak

**Code:** `convert_pipeline.phase_faces`, `face_stage._run`, `face_skin.lay_out`.

Measured on Nehrim (`--import-only`, whole process tree, commit): the import alone peaks at 4.6 GB. The first version of the
face bake ran inside the import process (2.1 GB still held) with a worker per core, and each worker kept every head's
1024x1024 texel map, eight skins' stacks of 50 color shifts and 64-bit images: 1.8 GB a worker painting skins, 1.2 GB baking
NPCs, over 20 GB together. Now:

- The bake runs in the pipeline process after the import's child has exited.
- The skins of one head share jobs, so its texel map is made once a job and dropped with it.
- Images and maps are 32-bit, `.egt` planes stay the file's signed bytes, texels are matched 6,000 at a time, and each cache
  holds the head or skin at hand (jobs are sorted by skin).
- The pools are sized by memory, not by the cores: about 0.45 GB a worker, `_POOL_MB` (8 workers) in all, or a quarter of
  the free memory where that is more. A PC with 16 GB keeps the low peak; one with 50 GB free runs a worker per core.

## <a id="face-speed"></a>Where the faces' time went

**Code:** `face_stage._results`, `face_paint._skyrim_surface`, `face_skin.Layout.own`, `asset_convert/texture/dds_rgb.py`.

Measured 2026-12-26 on Nehrim (1,726 faces, 93 skins on 10 heads), the step took 159 s, over 100 s of it before the first
face was baked:

- Pillow decodes an uncompressed DDS one pixel at a time in Python. Skyrim's head specular map is one, and each skin opened
  it again: 3.6 s of a skin's 6 s. `dds_rgb` decodes it with numpy, to the same bytes.
- All skins of a head were one job, and one head wears 33 of the 93, so one process worked while seven waited. A job now
  holds at most each worker's even share of the skins: more would leave workers idle, fewer would lay the head's texels
  out (6 s) more often.
- With fewer than four heads (Knights: 75 faces, 81 s) the skins were painted in the pipeline process, one after another.
- The pores of Skyrim's own normal map were found again for each skin, and `Layout.own` interpolated at exact texel centers.

Now 90 s with the PC a quarter busy. All 3,653 files of Nehrim's faces are byte-identical to the build before.

## <a id="bald"></a>The bald name an empty hair part

**Code:** `npc_face_mapper._NO_HAIR`, `face_stage.head_parts`.

The game compares a baked head with the head parts its NPC_ record gives, the race's default standing in for each type the
record leaves out. When one is missing from the baked head it draws the face black. A bald NPC therefore got either Skyrim's
default hair, or a black face once the bake left that hair out (four Oblivion test NPCs, with FaceGenFixes.dll removed from
the test instance). The record now names `HairKhajiit00` (000EE85C), a hair part without a model that ten vanilla NPCs wear.
With it the same NPCs are bald with their own faces. Every other face was right without that DLL.

## <a id="skyrim-skin"></a>Skyrim's skin under the source's colors

**Code:** `face_paint_kept.py`, `face_skin.mixed`, `solve_tint`, `folds`, `bump_map`

Until 2026-12-31 the source's texture was the face, with Skyrim's [pores](#pores) on it. Oblivion's human head is 128x128, so
everything between a pore and a cheek was blurred. Now Skyrim's color texture is the face, and the source gives it only its
soft colors: the FaceTint is solved between spread copies of both, since against the sharp ones it would cancel Skyrim's detail.

- **The source's paint stays** at the eyes, lips and brows (`painted_features`, found on the head by its expressions).
  Skyrim paints a red stripe in the groove under the nose, a line beside the nose and dark eye corners; on another face's
  shape they fall in the wrong place, worst on pale women, so there the source's paint stays too.
- **Brows.** Skyrim's brow parts were tried, in their own color and in the source's: they sit elsewhere than the painted ones,
  so gray and faint brows turned dark, or white from the skin beneath.
- **Relief.** Half the source's own on a young face, 0.9 from 55 years on, or Vilena Donton lost her wrinkles. From Skyrim's
  map come the pores and half of what is finer than 9 of 1,024 texels; the whole map shows another face's nose and folds.
- **The one-stern-face test** ([pores](#pores)) was about Skyrim's head shape, which is not used here.

### <a id="patterned-skins"></a>A patterned skin stays as painted

A Dremora's markings, a Ghoul's flesh and a raider's dirt are the texture itself, and Skyrim's skin wiped them out. A skin counts
as patterned when its detail between 8 and 40 of 1,024 texels has a contrast over 0.06, features left out. Measured over every
head texture of Oblivion, Nehrim and New Vegas: people and elves 0.021 to 0.053, raiders 0.069 to 0.074, Ghouls 0.148 to
0.162, Dremora 0.184. Both sizes a skin is laid out at give the same answer within 0.004.

### <a id="two-tone"></a>Two-tone Redguards

Redguards share the pale human texture and are colored by their race's FaceGen shift, which darkens the forehead far more than
the cheeks: a median of 29% over 133 Redguards, over 15% for 95% of them (High Elves 6%, all other peoples within 4%).
That is Oblivion's own look, and it is **changed on purpose**: `evened` lets a broad area stray at most about 10% further from
the face's average than it does in the bare texture. Only the shift is evened, for every race, so markings are untouched.

## <a id="painted-light"></a>The painted light is taken out of a face

**Code:** `face_light.py`, `face_paint.face_tint`, `face_paint_kept.pigment`

Oblivion's textures and FaceGen shifts carry shadows (black sockets on Hieronymus Lex, a white muzzle and gray cheeks on
others) that Skyrim's own light then falls on a second time. This is **changed on purpose**. `unlit` holds the broad
brightness of a face (spread 12 of 1,024) to 8% around its average and the broad hue to 7%; lips are left alone, brows and
eyelids nearly so. A texel's hue is held to 10%, since a lifted shadow is orange.

- **Sick eyes.** A corpse's red rings are redder than a shadow of their depth, so the hue that no shadow explains stays. Two
  Felldew addicts measure the same as Hieronymus, so they cannot be told apart: everybody keeps 18% of the darkness beyond
  the limit. Their eyes, and the corpses', are milder than in Oblivion.
- **Patterned faces** ([above](#patterned-skins)) are skipped, judged on the person's drawn face with its age map.

### <a id="bump-size"></a>Scratches round the mouth: a bump map stretched four times

Oblivion's face normal maps are 256 texels wide. On a 1,024 texture the edges of their texels are ridges, which read as
scratches beside the mouth and as odd highlights. `eased` spreads a map by one of its own texels and holds its slope to 0.22
on a young face, 0.37 from 55 years on. Easing the spread by age instead brought the scratches back on Vilena Donton and
the Breton heretic. The larger maps of Nehrim (512) and Fallout (1,024) are spread less, so their real wrinkles stay.

## <a id="shape-range"></a>A face keeps within the range of Skyrim's people

**Code:** `face_range.py`, `tools/generators/gen_head_shapes.py`, `asset_convert/generated/head_shapes_*.npz`

FaceGen lets a face go where no modeled Skyrim face goes: pinched mouths, chins and brows far out. The prebuilt heads of
Skyrim's human NPCs (997 different male ones, 485 female) are the measure: 40 and 44 principal components hold 98% of how
they differ. Along each, a converted face is bent to stay within 2.5 standard deviations, and what no Skyrim head does is
bent to 0.5 units. A usual face hardly changes; the most a vertex moves is 0.6 to 1.4 units on the people looked at.

- **Elves** keep their race morph, which is taken off before the measure and put back.
- **Ears** keep their shape and go along with the skin around them. Held like the rest, elf ears were pushed outward and
  the hair over them into horns.
- **The neck's edge** does not move: a feature reaches the whole head, and without `strength` on the change it left the
  [body's edge](#neck-seam) by a hair. Dotted slits showed round the neck in the game, and in no render.
- **Children** wear a head with other vertices, and beasts and Orcs keep Skyrim's shape already: neither is changed.
- **Hair, beards and brows** stand where the source's face wears them, then move with the skin beneath.

Tried on 96 people of Oblivion, Nehrim, New Vegas and Fallout 3. Tighter limits (1.5 deviations, 0.25 units) made people
alike. Cost on 828 Oblivion faces: 98 s before, 106 s after, 4.7 and 4.8 GB at the peak.

**Skyrim's brow meshes for the painted brows** were tried three more ways and dropped: laid along the painted line (broke
Baurus, erased fair brows), the race's default (thick on women), and the part closest in thickness, slant and length (some
right, some far too heavy).

## <a id="pores"></a>Skyrim's pores on the source's face

**Code:** `face_skin.surface_tilt`, `pores`, `pored`, `bump_map`.

The source textures are soft (Oblivion's human head is 128x128), so a face that is only copied looks flat beside Skyrim's
own. Each shared texture gets the pores of the skin its race and sex wears in Skyrim, from the same head layout: the part of
its normal map finer than 2.5 of 1,024 texels, and the matching light and dark of its color. The rest of that map is
Skyrim's sculpture of another face. Laid on whole it pinched women's mouths; with a wider cut the creases it has at the eye
corners and nostrils doubled the face's own (Antoinetta Marie). So pores fade out where the map's relief is above 1.25 times
the median. The neck and ears, which are Skyrim's own skin, take its whole map.

Starting from Skyrim's head and adding only what sets the NPC apart was compared on the same characters and dropped: people
drift toward one stern face. Oblivion's dark Redguard forehead is the source's (the shipped `faces/` map agrees within 3/255).

## <a id="worn-parts"></a>Hair, beards and brows have FaceGen shapes of their own

**Code:** `face_heads.worn_shapes`, `face_stage._stands`

Every hair, beard, brow and eye mesh ships an `.egm` (`HairWavyNoHat.egm` and `HairWavyHat.egm` for a hair's two shapes) that
the engine applies with the same coefficients, and a hair's `HairMorph` by the NPC's `LNAM`. On a head that is the
source's own, the converted part is put exactly there, matched to its source shape by UVs. Fallout's beards and brows
are drawn blended (0x10ED), as vanilla Skyrim's are; cut at a threshold they were slabs. Hair is drawn
[solid, with its ends blended](#hair-layers). Hair records can share a mesh and differ in `ICON` alone (three on
`HairBaseOld.nif`), so the baked head names the record's own texture.

Nehrim's `Ren` hairs ship no `.egm`; such a part takes the modes of the source skin under it, or it sinks into the scalp of a
face that is bent much. The iris is found by the UVs of the race's own eyeball mesh: `Ren_Eye01L.nif` shows a quarter of its texture, `EyeLeftHuman.nif`
all of it. An elf's race morph lengthens Skyrim's ear after the bake places it, so the ear is sized with that morph in place.
An NPC without a hair record is [bald](#bald). A head that keeps Skyrim's
skin (beasts, Orcs) wears its hair by `HeadTransfer.seated`, each vertex at the source's own stand-off from the skin.

## <a id="hair-layers"></a>See-through hair and beards: the solid part and its ends are two head parts

**Code:** `npc._hair_hdpt`, `race_parts._write_part`, `face_stage._layers`, `face_bake._paint`, `face_bake._ends_on_skin`

Until 2026-12-30 the sky and the edge of a tree showed through Helene's hair (Nehrim, `002092ff`). Hair was one shape that
blended and wrote depth (0x12ED at 16). Its triangles are drawn in file order, so a faint fringe drawn first kept the solid
hair behind it from being drawn, and blended hair is not in the G-buffer that Community Shaders lights from. Drawing three
heads that way, 9.8% (Helene), 18.2% (Andrusch) and 1.5% (Antoinette) of the pixels with solid hair in them let the
background through. Vanilla hair does not blend at all (0x12EC), but a crew cut then ends in a hard line.

So hair is drawn solid where it is at least half opaque (0x12EC at 128), and once more, 0.03 units beneath, blended as before
for the soft ends: 0% let the background through.

**Only hair within 1 unit of the skin gets soft ends.** Under Community Shaders a blended strand with the sky behind it comes
out paler than the sky (the tips of Helene's top tuft); turning its depth writing off changed nothing, hiding it cured it.
Hair that hangs free is therefore cut, as all of vanilla's is. A crew cut lies wholly within 1 unit (`HairCropped`, at most
0.9), a ponytail or loose hair 27 to 60%.

**The second shape needs a head part of its own.** A helmet hides the hair by the name of its head part, and only the first
shape with that name: with both shapes named alike, Andrusch's hair stood out through an iron helmet. The importer
gives every hair and race beard an extra part (`HNAM`, `<EditorID>Ends`: type Misc, flag 8, the same mesh), as vanilla's
hairlines are written. The bake knows the ends by that: an extra part that repeats its hair's mesh. A hair without one (an older
converted master, Skyrim's own) is drawn as before. An iron helmet and a converted mage hood hide both layers, on NPCs and
on a player given a converted hair.

**Beards of the Oblivion engine** are drawn the same way. Blended alone (0x10ED), the wall showed through the long beard of
`00005533` (`beard02`, which hangs up to 12 units off the skin). Their meshes are authored like hair (0x12ED) and 82 to 94%
of their surface is at least half opaque. Fallout's beards are authored blended (0x10ED), lie on the skin and are 13 to 72%
solid at that cut, so they stay blended.

## <a id="fallout-head-parts"></a>Fallout beards, brows and the eyepatch (HDPT)

Fallout authors beards, brows and an eyepatch as `HDPT` records an NPC lists in `PNAM`; Oblivion has none.
The record holds no part type, so the model says it: `Eyebrow*` is a brow, `Beard*` facial hair, anything
else a misc part. `HNAM` lists the parts a mixed beard (`BeardMix01a`) is made of, and `MODS` swaps one
texture set in (`BeardFull` and `BeardThin` density on one mesh), which becomes the Skyrim part's `TNAM`.

A part's mesh was modeled on one of the game's own heads. It is seated on Skyrim's head by the same mapping
the faces use (`HeadTransfer.seated`): each vertex keeps its distance and direction from the nearest skin.
The head it was modeled on is the one its vertices lie closest to, so the `Old` beards sit on the elder head.
Skyrim's head has its triangles elsewhere, so skin poked through Dad's thin beard; the bake raises a beard or brow
until its whole surface, not only its corners, stands off the skin.

## <a id="mouth-lining"></a>The mouth's lining follows the lips

**Code:** `face_bake._follow`

Until 2026-12-30 the dark lining of the mouth showed outside the lips of everyone who spoke, in all four games: a block of
it over the skin on men, a smaller patch on women. With the mouth shut nothing showed. The bake sized and moved Skyrim's
mouth mesh as one block, then pushed each vertex 0.15 units beneath the nearest skin (`held_under`). That push was the
fault: inside a mouth the nearest skin is the inner lip, whose normal points into the mouth, so it moved vertices the wrong
way, and the speech morphs of head and mouth, made for each other, no longer fitted.

Now each vertex of the mouth takes the mean offset of its 40 nearest head vertices, weighted by distance, and is not
pushed. The mouth then stands to the lips as Skyrim's own does, so the morphs fit again.

Measured by drawing head and mouth from the front in each speech pose and counting mouth pixels in front of near skin:

| Head | Before | After | Skyrim's own |
|---|---|---|---|
| Narathzul (`00003e7e`) | 31,605 | 123 | 55 |
| the Conductor (`001d85e8`) | 22,932 | 9 | 55 |
| Helene (`002092ff`) | 7,431 | 28 | 38 |
| 55 people of Nehrim, Oblivion, New Vegas and Fallout 3 (11 poses) | 4,552 to 26,041 | 5 to 550 | |

The highest are children (407 and 550). The nearest skin alone (110 to 1,400), 6 neighbors (50 to 280) and 16 (18 to 153)
fitted less well than 40; holding the lining under the skin in every pose was as bad as before.

**An Orc's mouth shows on purpose:** those are his tusks (782 pixels at rest on Skyrim's own Orc, 680 now). The push had
hidden them. Khajiit and Argonians are as Skyrim's own to within 8%, or a few pixels.

## <a id="neck-seam"></a>The neck's edge stays on the body

**Code:** `facegen_shape.neck_edge`, `HeadTransfer.strength`

Until 2026-12-30 dark slits stood open at the sides of the neck where head and body meet (Andrusch, Nehrim, `001fd944`).
Skyrim's head and body meet exactly there, on an edge that is 5.5 units higher at the back than in front. A face's own shape
was held off the neck by height alone, over the lowest 1 to 7 units, so at the sides and the back it moved the edge.

Now the shape also fades out over the 3 units before that edge, found as the head's open edge that its lowest open vertex
is on. Largest gap to the body, in units:

| Head | Before | After |
|---|---|---|
| Andrusch | 1.49 | 0.02 |
| Narathzul | 1.14 | 0.02 |
| Antoinette, Kim, Helene | 0.45 | 0.01 |

## <a id="race-beards"></a>A beard in the tongue's slot

**Code:** `asset_convert/character/race_parts.py`, `tes5_import/record_types/race_parts.py`, `head_parts.py`

Oblivion has no facial hair part, so a bearded race hangs the beard in a slot of its mouth: Sheogorath's is his race's
tongue (`FacePart[6]`, `Characters\Sheogorath\Beard.NIF`), and five Nehrim races, worn by 56 NPCs, have one for upper
teeth (`FacePart[5]`, `beard01Grey` to `beard04` and `mustache01`). The mouth comes from Skyrim's head, so all were
beardless.

A mouth slot's model is worn if most of it shows with the mouth shut: a ray forward from each vertex meets no triangle of
the race's head. The five beards score 0.86 to 0.96; every mouth, tooth and tongue of the two games scores 0.35
or less (the Orc's tusks). Alpha says nothing, as teeth are blended and Sheogorath's beard is not, and nor does lying outside
the skin, as teeth do too. Each such model and texture becomes a facial hair HDPT (`TES4race_beard`), named by the
NPCs of the race, not playable, and seated and bent like a Fallout beard. The source does not tint a mouth part, so it
keeps the color of its texture.

Nehrim ships no `mustache01.nif`: Taranor and Elward have none there either.

<a id="beard-texture"></a>**A beard is drawn with the texture its mesh names, not the race's.** Code: `head_parts._dress`.
This departs from the source on purpose. Oblivion's engine puts the race's texture on every face part
(`BSFaceGenManager::CreateFaceGenHead`), and Nehrim's race `Alemanne1Gabor` (`00206C09`, 8 NPCs, Gabor among them) names
`beard03.dds` on `beard04.nif`. That is a mistake in Nehrim's data: the mesh was unwrapped for `beard04.dds`, which ships.
With the other texture its clear edges fall across the jaw, and neck and shoulder showed through a hole there. The race's
texture is still used where the mesh's is not shipped. The other beards name the same file in both places. The part keeps
its name (`race_beard04_beard03`), so no id moves.

## <a id="age-and-dirt"></a>Age, dirt and the head texture set

**Age.** FaceGen's control file (`misc/facegen/si.ctl`, the same bytes in all three games) gives age as a
direction in shape space: `age = offset + weights . (race + NPC FGGS)`. Uriel reads 70, Jauffre 61, Martin 50,
Antoinetta 25; Lyons 71, Dad 36, Amata 24. Oblivion's median man is 42, Fallout's 26 to 34. The engine picks
its own per-decade wrinkle map by that number, but Skyrim's `Age50` set is far more lined
than Oblivion's map, and 34% of Oblivion's men read 50 or more, Martin among them. So the converted NPC wears its Skyrim
race's most lined head texture set from 60 (`LINED_AGE`, 15% of them), else the race's default. A Fallout race whose head texture is
`HeadHumanOld` (`CaucasianOld`: Dad, Autumn, Doc Mitchell) is 60 at least. That is not the elder: the
`OldAged` races have their own sagging head mesh (`HeadOld`: Lyons, Tenpenny) and copy Skyrim's ElderRace.

**The texture set was never set.** The old table wrote `FTST` 0x000FDFE6..0x000FDFF5. Those are 16 REFRs in
Skyrim.esm, not TXSTs, so every converted NPC fell back to its race's default. The sets now come from the race
record itself (`FTSM`/`FTSF`), told apart by the detail map each names (`base/vanilla_races.py`), as does the
skin tone's TINI.

**Dirt.** Fallout's raiders are races whose head texture is a dirty one (`Characters/Raider/HeadHuman`). They
wear one of the race's three dirt masks (TINP 14) in its own dark brown preset at full strength, which is
what vanilla's grimiest bandits wear (137 of 751 have dirt; black, then 47,32,19). Which mask follows the
NPC's FormID.

## <a id="neck-weight"></a>The neck follows the NPC's weight

`malehead.tri` and `femalehead.tri` carry a `SkinnyMorph` that thins the neck and
jaw (118 vertices, up to 1.74 units on the male). The game applies it to a head it
builds itself; a prebuilt head must already hold it. Fitted on 24 of vanilla's own
FaceGeoms, the amount is exactly `1 - NAM7 / 100` (weight 100: 0, 75: 0.25,
35: 0.65, 0: 1.0; no residual on heads nothing else moved).

A first bake left it out. Converted NPCs weigh 1, so their clothes are the thin
ones, and the full-width neck stuck out through Martin's and Uriel's collars.

## <a id="own-skin"></a>A race with a skin of its own (the Ghoul)

Fallout's Ghoul is a head mesh (`HeadGhoul`, sharing the human head's triangles) and its own head, body and
hand textures. The head shape comes with the FaceGen offsets like any variant's. The textures follow
Fallout's UV layout, so `race_skin_falloutnv` paints new ones in Skyrim's: the source head is lined up as for
the faces, the body and hands are fitted onto Skyrim's by the armor retarget, and each texel takes the
nearest source point. The source's tangent-space bumps are added to Skyrim's model-space map (red X, green Z,
blue Y; measured against `malehead.nif`'s own normals).

Fallout's bare body wears a tank top and shorts (`UnderwearM`/`UnderwearF`), so no skin mesh covers the
torso, though the ghoul texture paints one. The torso reads the texture through a flat chart fitted to the
bare midriff of the women's mesh, `u = 0.5 - 0.0136 x`, front `v = 1.429 - 0.0097 z` from the hips (z 65) to the
ribs (z 84), then flatter up to the painted neck hole (z 108, v 0.505), as the chest leans back, and narrower per unit so the
wider chest stays on painted skin. The back mirrors it
about that hole (`v = 0.94 - front`), which puts the painted waistband at the hips on both sides.

A race qualifies when it is grown, its head mesh is not a human or elder one, and its head and body textures
sit in one folder. Raiders share the human head, so they are not repainted; they wear dirt.

In the plugin the race wears a copy of `SkinNaked` whose armatures list it, with those texture sets, the way
vanilla's `DA13AfflictedRace` does.

## <a id="eye-glare"></a>One eye flashed white

**Code:** `face_bake._reflect_by_surface`

Skyrim's eye shader (type 16) reflects the cube map from an eye center chosen by a number each vertex carries (`Eye
Data`), which only SSE's own mesh format stores. Our meshes are in the LE format, so both eyes used the left center and
the right eye flashed white at some angles (Dad from the front; Balgruuf from the same spots never did). The baked
eyes use the environment map shader (type 1) with the same cube map, mask and scale: it reflects by the surface normal,
which on an eyeball is the same direction.

## <a id="hair-normal-maps"></a>Flat hair: the staged copy had no normal maps beside it

**Code:** `hair_pipeline.emit_variant`

Oblivion's hair lost its strands and shine in Skyrim. Each hairstyle is baked to a temporary folder and
converted there, and the converter looks for `<diffuse>_n.dds` beside the mesh it converts, so it found none
and wrote the flat 32x32 `default_n.dds`: 38 of 42 Oblivion hair shapes whose source ships a normal map. The
source's texture folder is now passed as the fallback.

### <a id="hair-strand-layer"></a>The strands are a second texture

**Code:** `asset_convert/character/hair_layers.py`

Even with its normal map the hair stayed flat, because Oblivion's `grey.dds` is nearly one color. The strands are in
`grey_hl.dds` beside it. Oblivion's hair pixel shader (`HAIR2000.pso`, shader package 019) and Fallout 3's
(`SM3002.pso`, package 013) disassemble to the same sum:

```
color = lerp(diffuse, layer, layer.a) * 2 * lerp(0.5, hair color, vertex color green)     alpha = diffuse.a
```

Skyrim's hair shader has the doubled tint and the vertex weight but no layer slot, so the texture stage blends the
layer into the diffuse. Fallout's shader has no specular term at all, so
Fallout hair gets a specular strength of 0. Its meshes name the layer in slot 2, which Skyrim reads as a glow map: the
hair glowed at full strength, and Butch's and Dad's looked silver. The hair pass empties the slot and the emission. Oblivion's `_hh.dds` (a parallax height) is not used.

## <a id="hair-vertex-colors"></a>Green hair under Community Shaders

**Code:** `hair_pipeline._gray_vertex_colors`

Oblivion's and Fallout's hair shaders read only the green channel of a hair's vertex color, as the tint weight
([above](#hair-strand-layer)). The other channels hold anything: `BretonTonsure` averages (0.03, 1, 1), and 1,284 of
Nehrim's 2,937 baked hair shapes are not white. Skyrim's shader reads only green too, so they looked right there.

Community Shaders 2.x with its Hair Specular feature multiplies the hair by the whole vertex color (`Lighting.hlsl`,
`hairVertexColor`; black still means untinted), so Duras, authored orange (140, 70, 0), had bright green hair. Skyrim's
meshes allow that: all 225 hair-tinted shapes with vertex colors in a sample of 261 files are gray. Ours are now the gray of the green
channel, which Skyrim's shader draws exactly as before.
