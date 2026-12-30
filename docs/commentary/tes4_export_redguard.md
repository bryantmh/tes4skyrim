# Redguard export

**Code:** `tes4_export/redguard_media.py`, `tes4_export/redguard_formats.py`,
`tes4_export/redguard_model.py`, `tes4_export/redguard_scene.py`,
`tes4_export/redguard_library.py`, `tes4_export/redguard_nif.py`,
`tes4_export/export_redguard.py`, `tools/redguard/rg_dump.py`,
`tests/test_redguard_readers.py`

The first piece of [Redguard support](../plans/redguard_support.md): Redguard's
file formats, read in Python. The readers are ported from TamrielMerge
(`references/TamrielMerge/src/TamrielMerge.Cli/Redguard/`, author's permission
for any use), close to line for line, because the format knowledge is the hard
part. Nothing here writes records yet.

Measured 2026-12-14 on the US CD release, read straight from the install
disc's image:

| What | Count |
|---|---|
| WORLD.INI maps / distinct scenes | 29 / 26 |
| Models embedded in .ROB archives, loaded | 4,667 / 4,667 (+1,203 segments naming a loose .3DC) |
| Loose .3D/.3DC models, loaded | 199 / 199 |
| Texture banks, loaded | 411 / 418 (see [formats](#formats)) |
| Statics / objects / markers / lights / ropes / flats over all scenes | 4,154 / 3,132 / 213 / 1,441 / 29 / 956 |
| Placed models (statics + objects with a model) that resolve | 5,699 / 5,699 |

## <a id="media"></a>Where the files come from

`open_redguard(path)` accepts the installed game's folder (or its `Redguard`
subfolder), the install disc's `.cue` or `.bin`, or a bare `DATA1.CAB`.
Readers only call `read('maps/ISLAND.RGM')`; lookups are case-insensitive.

<a id="gog"></a>**A GOG install has no `3dart` folder** ([Redguard Preservation](https://michidk.github.io/redguard-preservation/)):
its models, palettes and textures are all in `fxart/`, the 3dfx renderer's copies, which the CD's cabinet holds too. The
library reads models and palettes from `3dart` when it has ROB files, else from `fxart` (`art_folder`), and a texture bank
from `TEXTURE.###`, else from `TEXBSI.###`. A copy with neither folder stops the export with the reason. Before 2026-12-30
only `3dart` was read: such a copy lost every model in silence, until the first [shelf](#shelves) asked for a texture and
crashed (Discord report). A single image that is missing is now drawn in the palette's first color, with a warning.
The movies and music are in the install's `game.gog`, looked for in the picked folder, its `Redguard` subfolder, the
folders beside it and the one above (`movie_images`). Checked on a real GOG install (2026-12-30): all 755 `fxart` files and
every map match the CD's, every record count is the CD export's, and 185 of 1,899 meshes differ, most by rounding. The
3dfx palms are other models, and their leaf (bank 357) has dark green where the CD's is clear.

The CD release keeps the whole install (504 MB, 1,666 files; 1,664 distinct
paths: `rg.pif` and `rg3dfx.pif` appear twice) in an InstallShield 5 cabinet,
`DATA1.CAB`, on disc 1. The disc image is MODE1/2352: 2,352-byte raw sectors
whose 2,048 data bytes start after a 16-byte header, holding ISO 9660 (primary
volume descriptor at sector 16). `RawTrack` maps logical bytes to raw sectors
and `Cabinet` reads the member table in place, so nothing is extracted. Member
data is raw deflate in chunks, each prefixed by a u16 size.

The cabinet's file table lies beyond the size the header gives for the
descriptor (0xD26 bytes, while the table starts at descriptor + 0xD26 and runs
10 KB further). The descriptor's own file-table offset and size (+0x0C, +0x14)
are what bound the read.

Checked: `ENGLISH.RTX` read from the image in place (1.3 s) has the same MD5 as
a copy inflated whole by a separate one-off extractor.

## <a id="formats"></a>Containers

- **ROB** (`load_rob`): "OARC", count at 8, then 80-byte segment headers (name
  at 4, type at 12, data size at 0x4C). Type 512 names a loose `<name>.3DC`
  instead of embedding a model.
- **Palettes** (`.COL`): 8-byte header, 256 RGB triplets. One texture bank is
  drawn through each map's own palette (WORLD.INI `world_palette`).
- **Texture banks** (`3dart\TEXTURE.###`): u16 count, then 20-byte entries
  from 0x1B (representative color index, record offset, band end). Images in a
  256-wide band have rows 256 bytes apart. Index 0 is transparent. A
  record with more than one frame (u16 at record + 20) is an **animation**, stored
  another way: its data starts with a table of u32 frame offsets counted from
  the table itself, and each frame is a u16 width and height, then rows of
  (clear count, solid count, that many pixels) runs until the width is filled.
  The converter shows the first frame (`_first_frame`). 52 images in 34 banks are
  animations, and all decode to exactly their stated size: slime (165), the
  tavern's hearth (189), the sign on N'Gasta's pool (265), water ground tiles
  (302), and effect sprites (71, 77, 79, 387, 388 and others). Read as plain rows,
  as TamrielMerge does, they come out sheared under dotted diagonal lines, and
  five of those banks do not parse at all. Banks 000 and 001, "Solid Colors
  A/B", hold no images (faces under bank 2 are flat palette colors).
- <a id="texbsi"></a>**TEXBSI banks** (`fxart\TEXBSI.###`, `load_texbsi`): image records until a zero byte. A record is a
  9-byte name (the image index is its digits 4 to 6), a little-endian u32 size, then subrecords with big-endian sizes. `BHDR`
  has the width and height at 4 and the encoding at 24: 0 is plain rows, 4 (an animation) starts with a u32 offset for
  each row of each frame. Against the CD's `3dart` banks (2026-12-30): 5,526 of 5,540 stills and 54 of 55 animations have the
  same pixels; the others are other pictures, 12 of them bank 385. An animation's own color map is not used, as
  `3dart` draws the same pixels through the scene's palette.
- **WLD** (`load_world`): a 1,184-byte header, then four 128 x 128 quarters, each
  holding a height map and a tile map. A height is `HEIGHT_TABLE[byte & 0x7F]`.
  A tile is TEXTURE.302 image `byte & 0x3F`, turned by its top two bits.
  **Row 0 is the north edge**: grid (gx, gz) is Skyrim
  (256·gx − 32768, 32768 − 256·gz) (`grid_point_to_skyrim`, as TamrielMerge's
  terrain builder places it). Drawing rows south-up put the island's town
  over open water; north-up, every street grid lands on its plateau.
- **WORLD.INI** (`load_world_ini`): `world_<key>[id]` lines grouped by map id;
  several ids may share one scene. `start_world=0` is START.RGM, the opening at
  sea.

## <a id="models"></a>Models

`load_model` handles v2.6/v2.7 (u16 texture field: bank = value >> 7, below 2
a flat color = low byte; vertex references are byte offsets / 12) and v4.0/v5.0
(u32 texture field: 0x0FFF in the top 12 bits = flat color, else a BCD-like
TEXBSI number, decoded with C#'s unsigned wrap-around kept). Vertices are
3 x i32 / 256 in Redguard's axes (x east, y down, z north).

A multi-frame v2.x model is read the way the software renderer reads it
([Redguard Preservation: 3DC](https://michidk.github.io/redguard-preservation/formats/models/3dc.html)).
The header's vertex offset (0x30) is zeroed by the engine at load and is never
used for these files. With the `.3DC` variant marker (0x2C = 1), 0x14 points at a
24-byte animation header: directory offset, flags (bit 0 = compressed),
reference frame, and the delta shift in its last byte. Each directory record
(12 bytes compressed, 16 uncompressed) gives a frame's vertex offset.
Uncompressed frames are full i32 positions. Compressed frames are the reference
frame plus i16 deltas shifted left, frame 0 included. Without the marker
(`menu.rob`'s pages), 0x14 points straight at 16-byte full-precision frame
records. The first frame is the model's geometry, and the rest go to `frames`.

The old reader took "end of faces + the animation header's field 08" as frame 0.
That field is a per-face data offset, so the guess held for most files and broke
on 28 (measured 2026-12-17). Four were millions of units across: `efcta001`,
`ogrea001`/`002` and `roboa001`, all uncompressed (flag 0x4012). The rest drew a
wrong or shredded pose, among them `bmana001`, `flaga01`, `verma001`, `vr_door`
and `dr_spike`. `efcta001` alone, 7.4 million units wide, took away N'Gasta's
tower's whole navmesh. Now all 4,866 models in `3dart` read, 151 with frames.
The `fxart/` (3dfx) v4.0 copies hold the same frames another way:

<a id="v4-frames"></a>**Frames of a v4.0 model** (`_v4_frames`): 0x14 points at a 16-byte record for each frame (vertices,
normals, 0, encoding), and the first record's encoding holds for all. With 2, the later frames are i16 deltas subtracted from
the first; with 4 or 0 they are whole poses. Measured 2026-12-30 against `3dart`: every frame after the first agrees, in
149 of 150 models (`roboa003`'s deltas overflow in some frames). In 30 models the first record is the software copy's
reference pose, not its frame 0. Nothing in the game is missing: scripts name the frames they show, and none of those
models' groups shows its frame 0 but the bat's and those of Vile's dog ([idle pose](#idle-pose), [the gremlin](#gremlin-rest)).

UVs, from TamrielMerge's measurements:

- The first three corners' stored values are a running delta. Later corners
  follow the affine plane of the first three (the renderer's rule), not their
  stored values.
- When the first three corners lie in a line, the plane is taken from corner
  0, the farther of corners 1 and 2, and corner 3, whose stored value is
  absolute (`_uv_from_fourth`).
- `unwrap` is for faces whose second or third corner is stored whole textures
  away (drawn as a smear of stripes). The mesh writer calls it once it knows
  the texture's size.
- <a id="animated-uvs"></a>**A model with frames takes its coordinates from its 3dfx copy** (`map_like`, 2026-12-24). In
  `3dart/` only the first corner of such a face holds one; the second and third hold engine data (the third is a pointer, 24
  bytes on per face), and people, flags and animals were drawn as scraps. `fxart/<name>.3dc` has the same faces in the same
  order with true values: checked on all 24 bodies the scenes draw as props, on the wagon and on 71 bodies of people and
  creatures. `tirba001`, which no scene uses, is the one that differs, and keeps what it has.

## <a id="scenes"></a>Scenes

`load_scene` reads an .RGM's tagged sections (big-endian lengths) until "END ":

| Section | Record size | Read |
|---|---|---|
| MPSO statics | 66 | model (12 chars), i24 position, 3 x 3 Q4.28 matrix stored **column-major** |
| MPOB objects | 66 | script (9), model (9), kind (1 actor/prop, 2 sound, 3 effect, 4 torch/lamp, 6 local light), static flag, i24 position, Euler angles in 2048ths of a turn, light fields |
| MPMK markers | 12 + 1 | all positions first, then a type byte each |
| MPSL lights | 42 | only those with an active channel map; signed color strengths (negative channels darken) |
| MPRP ropes | 80 | top, link count, hanging model, link model |
| MPSF flats | 24 | position and bank/image |

Rotations are 3 x 3 matrices for row vectors (p' = p·M), the convention the C#
source composes them in. MPOB is Rz(−roll)·Rx(−pitch)·Ry(−yaw) with
System.Numerics' rotation matrices. `skyrim_matrix` re-expresses one in
Skyrim's axes; a point maps as (x − 32768, z − 32768, −y).

The actor script sections (RAHD, RASC, RAST, RASB, RAVA, RALC, RAAT) are kept
in `Scene.sections` for the script reader, not parsed yet.

## <a id="library"></a>Library

`RedguardLibrary` caches parsed archives, models, palettes, banks and scenes
for a run. A scene's model name resolves as Redguard does: the scene's own
`3dart\<scene>.ROB` segment (embedded, or naming a loose `.3DC`), else a loose
`.3D`/`.3DC`. `scene_palette` gives the palette of the scene's first map id.

## <a id="dump-tool"></a>Dump tool

`tools/redguard/rg_dump.py --source <src>` with `stats` (the table above),
`scene <NAME>`, `map <WORLD> --out png`, and `model <SCENE> <MODEL> --out png`.
The `map` command draws a heightmap shaded by height in its tiles' average
colors, with statics in white and objects in red. The `model` command draws a
flat-shaded side, front and top view in Skyrim axes, each face in its image's
average color through the scene's palette. Pictures from the first run:
TAVINT (the Draggin Tale's shell: half-timbered walls, stairs, roof), TV_BAR
(upright, mugs on top), SEAGA001 (beak forward, wings up), and ISLAND with
every placement on its land.

## <a id="nif-writer"></a>Models as NIFs

`redguard_nif.model_nif` writes a model's first frame as a Morrowind-version
(4.0.0.2) NIF, so the meshes stage converts it like any Morrowind mesh
(collision from the render geometry, shaders). Ported from TamrielMerge's
RgMeshConverter.cs and RgArt.cs, without their upscaling and generated normal
maps:

- one NiTriShape per texture; polygons fanned, winding kept;
- normals smoothed across edges under 45 degrees, as Redguard's Gouraud shading;
- UVs are face texel coordinates over the image size; solid-color faces sample
  a 4 x 4 swatch (`textures\solid\rrggbb.dds`);
- every shape two-sided (NiStencilProperty draw mode 3), as Redguard drew
  single-sided planks, cloth and leaves from both sides;
- see-through images (palette index 0) alpha-tested at 128; their transparent
  pixels take the nearest visible color first, so filtering keeps edges clean;
- textures are `textures\<palette>\<bank>_<image>.dds`: the same image
  differs by the scene's palette.

<a id="waving"></a>**What moved in 1998 moves in both versions** (the user, 2026-12-28). Until then only the visual overhaul's
props moved, and the converted models kept their rest pose. The frames a model shows are the children of a Morrowind
`NiFltAnimationNode`, which the mesh converter plays as a [flipbook](asset_convert_nif.md#flipbook-nodes) at Redguard's 12.14
frames a second; a frame shown twice is one child listed twice. `tools/audit/redguard_motion.py` lists every prop whose
clips move its points and whether each version's model moves.

- **By themselves** (`waving_nif`, `waves` in `redguard_actors.json`: first frame, last frame and turns each lasts, run by
  run): the flag, gull, bat, tentacle, cobra and parrot, in the loops the overhaul gives them. Redguard's scripts time these
  (the flag droops between gusts, group 1 25 times and then group 10; the bat's idle alternates frames 0 and 1); here they
  run on, as in the overhaul.
- **By their scripts** (`performing_nif`, `redguard_groups.PERFORMERS`): the boatman, the sea serpent, the lighthouse's
  beam, the observatory's laser and the town well's rope (`TS_RP`). The turns are the rest pose,
  then each clip under its text key group (`Push10`, `Idle0`); a `.kf` beside the mesh is what tells the converter to play groups. The rest pose
  comes first because the first child is the one drawn and collided with at rest. The converter gives a behavior graph to
  Oblivion's group names alone, so `write_performers` makes these theirs at the Meshes step, as it does the overhaul's;
  without one `PlayAnimation` does nothing. Seen in game 2026-12-28: every clip in both versions, and the lighthouse's beam
  opened by its script (`lighthouse_signal` 3/3, which counts the flashes the clips now lengthen by 0.33 s).

The overhaul's builders read the converted models as their source, so `overhaul_build.at_rest` takes the frames off again.

<a id="idle-pose"></a>**An actor's body rests in the pose it idles in** (`idle_pose`, 2026-12-30). Between animations an
object shows the group its idle attribute names, seldom frame 0. Until then these props stood in frame 0: Vile's two doors
stayed 64 high in the ground, though their script shows them, plays the rise and idles in frame 5, 232 higher; the spike
trap and the caverns' rope were 24 and 28 off. In a GOG copy, whose first record is another pose, the spikes stood right out.
With the idle frame both copies give the same poses. A model that waves or performs (below) keeps its own frames.

<a id="one-copy"></a>**One copy of what draws alike.** A model is drawn
through the palette of every scene that places it, and doors, items and
statics often share a shape, so the export once wrote 1,923 NIFs and 2,711
textures (measured 2026-12-17). Only copies that would draw identically are
merged; now it writes 1,743 NIFs and 2,190 textures:

- `TextureWriter` writes an identical DDS once; a later palette's image points
  at the first file. It compares the encoded DDS, what ships: two images 1
  color step apart in a few pixels can compress to the same bytes.
- `model_nif` gives every NIF fixed node names (`RGModel`, `RGShape<n>`), so
  models that draw alike are byte-identical, and `RedguardExport.write_mesh`
  (used by statics, doors, items and weapons) writes identical bytes once,
  keeping the first path. That drops 180 NIFs: 141 palette copies (the palm
  trees in ISLAND, REDCAVE and SUNSET), 30 item meshes that repeat a static,
  4 door slabs and 5 scene models under another name. Door slabs carry only a
  collision box fitted to their door, so most differ.

The first path written wins, so a shared model's folder is not predictable
from its scene (the palms live in `redcave\`); the visual overhaul finds
paths by model name ([paths](assets_redguard_visual_overhaul.md#paths)).

A copy whose texture differs by a single pixel stays separate. The palettes
are mostly the same 16-shade ramps with a few swapped (color slots 1-15 are
the area's own ramp: sky blue on the island, sepia in the catacombs). Some
differences are an area's color grade, others restyle a material (the
Sunset, Catacomb and Palace rugs), and nothing authored says which; 12 mesh
pairs (palace fittings, Catacomb vs Palace) differ in one pixel.

## <a id="export"></a>Records

`export_redguard.run_redguard_export` reads `redguardSource` in
`conversion_config.json` (install folder or install disc) and writes the
`Redguard.esm` export with `Source=Redguard`. Generated NIFs and textures go to
`export/Redguard.esm/_generated/`, which the asset stages serve above any source
and which the export clears first.

- **Cells:** one interior cell per scene that no WORLD.INI map gives terrain
  (21 of 26 scenes), `RG<scene>`. XCLL ambient, directional and fog take the
  lowest map id's `ambientrgb`, `sunrgb` and `fogrgb`.
- <a id="interior-origin"></a>**Interior origin:** Skyrim, loading an interior,
  moves every reference with a model standing 30,000 units or more from the
  origin on x or y to where the player arrives. Redguard's small buildings keep
  the island's coordinates (the Draggin Tale at about -30,700, -30,500), so all
  27 of the tavern's statics landed on one seat's spot in game (measured
  2026-12-14, the same finding as TamrielMerge's CentreInteriors). Each indoor
  scene is moved so the middle of its placements is at the origin (a whole
  multiple of 256; placements over 20,000 from the median are parked and left
  out of the middle), and anything still past 28,000 is held there.
- **Placement:** `to_skyrim_point`; rotation via `skyrim_matrix` and
  `skyrim_angles` (TamrielMerge's SkyrimRotation.Angles: Skyrim turns a
  reference by v * RotZ(-z) * RotY(-y) * RotX(-x)).
- <a id="lights"></a>**Lights** (`adding_light`, TamrielMerge's `PlaceSigned`):
  MPSL lights and MPOB kind-6 local lights. Redguard's channels are signed: a
  negative channel subtracts light. Only the positive part becomes a LIGH:
  colors rounded to steps of 32, radius 2/3 of the authored range, clamped to
  256–1024 and rounded to 64. Redguard's lights are weak and reach far (ISLAND:
  519 lights, many `(255, 121, -255)` at 1,300–5,600 units). Skyrim's lights
  are bright to their edge, so placing them at full range, with a Negative-flag
  (0x4) LIGH for the negative part, turned every exterior near one saturated
  orange: the adding part glowed and the subtracting part removed all blue.
  None of Skyrim.esm's lights uses the Negative flag. A light that only darkens
  places nothing. Torches and lamps (kind 4) author no color; they wait for the
  script phase.
- **FormIDs:** `derive_unique` over authored keys (`cell:<scene>`,
  `stat:<palette>:<model>`, `<scene>:mpso:<index>`...).

## <a id="worlds"></a>Worlds

**Code:** `tes4_export/redguard_world.py`

A scene that WORLD.INI gives a `.WLD` (ISLAND, EXTPALAC, NECRISLE, START, HIDEINT)
becomes a worldspace `RG<scene>` with SkyrimClimate, sea level 0 and default land
height -2048. Its terrain is 16 x 16 cells: the WLD's 256 x 256 grid of 256-unit
squares at Skyrim's 128-unit vertex spacing, heights interpolated between grid
points. Placements keep Redguard's coordinates (`to_skyrim_point`, no centering)
and go into the cell they stand in.

Ported from TamrielMerge's BuildTerrain:

- Redguard's water is flat ground drawn as water. A grid point whose four squares
  are all water tiles (0, 5, 30, 31) becomes the sea floor at -420, the map's rim
  always; a point stays land beside water up on the land (a water square whose four
  corners all stand 80 or higher, or over 0 and joined to such a square).
- <a id="shoals"></a>**Shoals.** Redguard's posts and rocks end at the water's surface (bottoms at 1 to 27), so the floor comes up to
  -24 under them: the land squares their edges below 32 touch, and what those enclose (`redguard_shore.shoals`). What hangs higher
  (a bridge's planks) or floats (boats, the sea serpent's carcass) raises nothing. Until 2026-12-29 every big model low over the
  water, TamrielMerge's StoodOnWater, raised its whole bounding box and 96 round it: 24 of the 29 breaking planks on the way to the
  serpent hung over water 24 deep, where nobody swims, and `SHARK` and `TENTACLE` kill only a swimmer.
- Heights are rounded to whole VHGT steps (8 units) before the deltas are
  taken (`encode_vhgt`). Rounded against the previous unrounded height, the
  error piled up along each row, and every cell starts again from its own
  corner, so neighbors disagreed on their shared edge: 11,716 of 79,200 edge
  vertices, up to 11 steps (88 units), seen in game as jagged cracks and holes
  along cell borders (2026-12-14).
- Each ground tile is an LTEX whose texture is bank 302's picture through the
  scene's palette.

### <a id="surface-materials"></a>What surfaces are made of

**Code:** `tes4_export/redguard_materials.py`, `redguard_materials.json`, `asset_convert/nif/nif_materials_morrowind.py`

Redguard names no material: a face has a texture page's number and nothing else. The Morrowind converter reads materials from texture
names, so until 2026-12-25 all 1,846 meshes with a solid collided as stone, and all 24 grounds were stone as well.

- The table is made by eye from the pages themselves (672 pages of scenery up to bank 333, and the 24 grounds). A bank or a
  single page has a word; what is not listed is stone.
- **Each surface keeps its own material** (`own_material`), so a dock's iron and its boards differ. A flat palette color has no
  page and takes what most of its mesh is.
- **Worn stairs.** Redguard's treads slope: the harbor's (`HBDOCK08`) 11 to 14 degrees, the observatory's outer stairs up to 15. The
  [stairs material](asset_convert_collision.md#stairs-material) went only to treads under 10, so those could not be climbed. Redguard's
  limit is 15 (`WORN_TILT_DEG`); the other games keep 10.
- The visual overhaul's meshes carry the collision of the converted model they were made from: after a change here they need it copied again.

### <a id="footing"></a>Feet that reach the ground

**Code:** `tes4_export/redguard_footing.py`

Many of Redguard's buildings stand clear of its own land; 320 x 200 hid it. Gerrick's (`MKBLG3A`) has its foot 17 units over
flat ground at 680, while its door's sill is at 680. Measured 2026-12-25 over the island's placements: 77.4% have their lowest point within
0 to 8 units of our land, against 43% at best with the land shifted by one or two vertices in any direction. The land
is where Redguard has it, so neither it nor the references move.

- A static whose whole foot (150 units or wider) stands over 4 and up to 48 units clear gets its lowest points
  lowered until they end 4 units under the land. Doors, signs and everything hung on the building stay put.
- The drop goes by model, the largest any placement needs, since the placements share one mesh.
- The export leaves the table in `_generated/footings.json`. The Meshes step lowers the visual overhaul's meshes by it
  (`sink_overrides`); a mesh that already reaches down is left alone, so a second run changes nothing.
- <a id="footing-texture"></a>The texture goes on down with the foot (`_carried`, `slide_points`). Until 2026-12-26 the lowered
  corners kept their UVs, so each long thin triangle that touched the ground was stretched and its neighbor was not: inside
  Gerrick's porch a diamond was pinched and the plaster ran in a herringbone (the user's shot, reproduced in game). Of the
  area that touches a lowered foot in the overhaul's 126 meshes, 34.5% was bent by over a tenth, now 4.8% (shoals and rock,
  whose slopes really are stretched); 241 neighbor pairs in 41 plain models kinked. A mesh lowered the old way cannot be told
  from a right one: the overhaul's come right with the next packs, or by unpacking them again.
- Boats are left out: they float.

### <a id="ground-blending"></a>Ground blending

**Code:** `tes4_export/redguard_ground.py` (TamrielMerge's RgTileMix and the
ground part of BuildTerrain)

Redguard's land is one 64 x 64 picture a square, and where two grounds meet the
square's picture is the meeting itself, turned by the texture byte's top two
bits. Laid as an LTEX such a picture repeats as stripes and triangles, so:

- Each picture is read at its four corners (a quarter-wide patch each). A
  picture whose corners lie within 30 (of 255) of each other in colour is plain
  ground; every corner of every other picture becomes the plain ground nearest
  it in colour.
- How the turn bits and the picture rows map to the world is not known, so the
  laying is fitted: of the six turn/mirror modes times rows north or south, the
  one under which the four squares round a grid point most often agree.
- A vertex's grounds are its grid points' corner grounds, weighted by nearness;
  the water tiles fold into tile 0.
- A quadrant holds six textures. Dropping a crowded quadrant's least ground
  from that quadrant alone showed another ground along the shared line, so it
  is taken out of the vertices themselves: a mixed vertex shares it among its
  other grounds, a vertex of it alone takes the kept ground nearest in colour
  (on the quadrant's edge, one the neighbor quadrants hold too). Passes repeat
  until no quadrant holds more than six; after 30 passes a quadrant gives up
  the world's rarest ground instead, so the passes end.
- Layers: the quadrant's widest ground is BASE; the rest are ALPHA at each
  vertex's share, the base taking what they leave (the game adds layers).

Not ported yet: the world stretch (RgWarp).

### <a id="ground-twins"></a>Ground twins

**Code:** `tes4_export/redguard_detail.py`; their textures are the [visual overhaul's](assets_redguard_visual_overhaul.md#land)

One picture a ground repeats every 341 units, and from a hill the repeat reads as a grid. The overhaul is loose files
with no plugin, so what it needs of the land is in `Redguard.esm`: a ground's **twins** take part of its share and show
**the same picture**, from a file of their own (`302_2edge.dds`), which the overhaul replaces.

| Twin | Laid | On |
|---|---|---|
| `worn` | in patches of smooth noise, 400 to 1,800 units across; on beach sand only from 60 units over the sea | greens, sands, earths, rock over the sea floor |
| `edge` | where the greens fall under 97% of the ground round a vertex (blurred over 1.7), whole at 70%, broken by noise; in a ragged band round floors and trails | greens |
| `path` | a [trail](#ground-drift) | the ground trails are painted with |
| `steep` | from a slope of 0.62 (32 degrees), whole at 1.0 | greens, sands, earths |
| `wet` | under 30 units over the sea, whole at 10 | sands |

- A green is a picture whose mean color has more green than red, and a tenth more than blue: N'Gasta's palette sorts
  itself, and the bluish pebbles (55) and cobbles (59) are none.
- <a id="alike-grounds"></a>**Pictures that look alike are one ground** (`ALIKE`). With each picture its own ground, 222 of
  ISLAND's 309 land quadrants already held six, and 57 of 61 twins were folded away. The rocks 4, 9, 13, 40 and 41 differ
  by 5 of 255 in mean color, the dirts 3 and 42 by 5, the greens in each group by 2 to 9: steps of one transition,
  painted to be seen once and laid as repeats. By family a quadrant needs 1 to 4 grounds. The groups are the
  [grass table's](#grass) own, so the same grass grows.
- **Grass stops inside the rim.** Twins list none, and a ground keeps 4% (at least 1/255) of its share, which is all the
  planter asks for ([full density wherever a ground shows](tes4_export_morrowind.md#groundcover-density)). Under 45%
  green a vertex is all rim, or the wide border would be planted as thickly as the meadow.
- **Worn patches borrow a ground** (`WORN_AS`): the greens' are ground 37, sand's and cracked clay's are earth, rock's
  and earth's are stony earth. With a texture each they found no free place in most quadrants, and showed too little.
- **Six a quadrant.** Twins take only free places: the least is folded back into its ground, a `worn` one before any
  other (a rim is narrow, but it is what the eye sees), in the vertices, so the neighbor quadrant changes with it and no
  seam opens.
- **Under floors** the greens are laid as their rim and the other grassy grounds as a `bare` twin
  ([why](#grass-cover)). Every green once had a bare twin of its own: up to five places a quadrant, which cost half the
  rims theirs.
- **The greens share one rim and one steep**, which show picture 37: Redguard's own green going brown.
- **Scraps make way for a rim.** 76 of ISLAND's 109 quadrants with a green rim held six grounds, the least of them
  covering 2.6% (median), read from one corner of a transition picture. In a rim's quadrant a sixth ground under 14% goes
  the way of a seventh, and beside a trail a fifth too. Only in the passes before the world's rarest go: neighbors kept handing scraps back, and the
  passes ran to their cap of 2,000 (65 s in place of 6).

### <a id="ground-drift"></a>Borders that wander, trails that hold

**Code:** `tes4_export/redguard_drift.py`

Redguard paints its ground in 256-unit squares, and shares read from them put every border on that grid. Until
2026-12-23 the export kept each border where it was, so new textures alone still showed the squares, and trails broke
where a square's picture pinched them. The layout now leaves the grid, in `Redguard.esm`, so it shows with or without
the overhaul:

- **Trails** (`lift_trails`): sand or earth under 7 vertices wide among the greens, off steep land, running 14 vertices
  or more. A trail is taken out before anything moves, smoothed along its line, and laid back over the rest at one width,
  as its tile's `path` twin. Crowding never takes its ground, and the greens beside it are laid as their tufted rim.
- **Borders** (`drift`): the shares are read from a place noise moves (deviation 2.2 vertices), blurred over 1.7, and
  weighted by a noise of each ground's own and sharpened, so patches of either stand in the other. Shares under 7% are dropped.
- **What stays put:** vertices under streams, floors and cliffs (slope over 1.0), and laid stone (43, 55, 59). The drift
  grows from nothing over 3 vertices round them.

### <a id="square-split"></a>Between the grid points

**Code:** `tes4_export/redguard_shore.py`

Redguard draws a ground square as two triangles, always split from the northwest corner to the southeast one. The export
gave a square's middle vertex the mean of all four corners (until 2026-12-22), which sagged under every cut corner.
Two sources give the split:

- `CAVFAK`, the ground model over ISLAND's one hole (grid x 131-135, z 67-71), is cut diagonally at the hole's northeast
  and southwest corners and square at the other two: only this split leaves flat ground under all four. The mean left a
  black gap there.
- On uneven squares each kind of plant stands at one height over the ground under this split: PLANT003 (15 placed)
  spreads 0.4 about its median, against 8.0 under the mean and 12.3 under the other split; PLANT002 2.5 / 11.3 / 24.8.

The height byte's top bit is not the split's direction: it is set on every square with one odd corner, whichever it is
(1,647 of 1,647 on ISLAND).

<a id="shoreline"></a>**The shore.** 1,124 of ISLAND's 1,134 grid points on the shoreline stand at 0, the sea's own
level, so whole squares lay in the water's plane and the coast showed as a staircase. The share of sea squares about
each vertex, smoothed over 1.5 vertices, now gives the shoreline (a half); ground no higher than 24 slopes through the
sea's level there. Higher ground, cliffs at the water, keeps its height, and what stands on the water keeps its shoal.

### <a id="streams"></a>Streams, falls and pools

**Code:** `tes4_export/redguard_streams.py`, `tes4_export/redguard_water.py`, `asset_convert/nif/water_surface.py`

Redguard paints its inland water: streams are ground squares with a water picture, a waterfall is a model of
moving-water faces, a pool a flat face of one. In a terrain scene each becomes Skyrim's:

- **Reaches.** Joined stream squares are a reach; a square dropping 200 or more parts two (on ISLAND the one under the
  mill's fall). The surface is Redguard's ground smoothed along the reach plus 8, since the stream's rocks (`WATROCK1`)
  have their feet 2 over that ground. The bed is cut 52 under it and the banks' steps are rounded.
- **Which way it flows** (2026-12-27). A reach has one source and its outlets: the sea, a brink, or the foot of a fall
  below its highest water. The water rises at the source and each outlet takes its width's share, so it parts only at the
  source and round an island. The source is the fall that lands on the reach's highest water (N'Gasta's lower pool);
  else the blind end of a channel at that level; else the highest square farthest from the outlets.
  - ISLAND's moat (440) comes in from the blind channel under the palace, runs both ways round and leaves east to the
    sea and west, down the canal, to the mill's pool. That pool drains through the tunnel Redguard's own mill model has
    under it, behind the fall (x 2434 to 2690).
  - The hill stream (800) has no blind end and runs both to the mill's fall and to the northwest coast: it gets a spring.
  - Until then water rose evenly everywhere, so channels parted in open water (the moat's northwest corner, the crest at
    the mill) and N'Gasta's lower pool ran back to the fall that fed it.
- <a id="springs"></a>**Springs** (`redguard_springs.py`). Where a reach parts at a source that is no blind end, water runs out between six of
  Redguard's own rocks on the higher bank and falls 92 into the stream. An addition, in the base game too (the user's
  choice). Only the hill stream has one, just west of the mill.
- **How it moves.** The mesh carries `BSWaterShaderProperty` with `water_direction` 3, as Whiterun's streams do,
  and an activator with their water type (CreekWaterFlow): the waves run along the mesh's V. V follows the flow and U
  crosses it, both fitted to the flow field, and V stretches up to 2.2 times on a slope, which runs faster.
- **Never mirrored.** U always lies a quarter turn left of V, the handedness of every water mesh of Skyrim's measured
  (7). So at a spring the reach is parted into the basins its outlets drain, each with nodes and texture of its own. Round
  an island one texture is fitted all the way, and the arms' difference in length spreads over the ring (measured on
  ISLAND: 6 of 4,894 quads mirrored, the median stretched 1.03 by 0.79).
- <a id="stream-depth"></a>**Depth is in the vertices.** Bit 2 of `water_direction` is VERTEX_ALPHA_DEPTH: the shader takes the water's depth from
  the vertex alpha, 0 at the banks to 0.35 (`DEEP`; Skyrim's sloping streams use 0.05 to 0.4). Without it depth is
  measured from a level plane at the mesh's origin, and the hill stream, 620 lower at its foot, was black there.
- <a id="white-water"></a>**White water** (`redguard_foam.py`). A mesh of 16-unit cells lies on the stream, its vertex alpha the foam: a pile-up
  and a trailing wake at each stream rock, riffles from a slope of 0.04 on, a line along the banks. It scrolls with the
  stream's own texture coordinates, so it runs the way the water does. Both layers are FXWhiteWater01 through
  GradWhiteWater, as in Skyrim's creeks: that ramp breaks the texture into threads as the alpha falls. FXWhiteWater02
  through it is a gray film with dark holes. FXRapids, placed there before, showed the cut edges of its planes.
- **Pieces.** Level water is an activator an exterior cell; a run of sloping squares is one mesh. In pieces its joints
  showed as a change of brightness straight across the canal. Each mesh's origin is at its highest water
  (`BSWaterShaderProperty`'s plane, +0xA0, which a pool's depth is measured from).
- <a id="water-level"></a>**Water stands where its reference does.** The game gives a placed water volume one level, its reference's own height, however
  high its boxes reach (1.6.1170: `0x2E57B0` takes the root's collision shape and the reference's position, `0x51E210` answers with that
  height), and swims whoever stands more than about 65 under it. A sloping reach is one mesh standing at its highest water, so everyone swam in
  the knee-deep canal and the mill's pool, 200 lower (2026-12-29). The mesh's volume now holds only the squares within 4 of its origin; each lower one has a
  reference to `RGWater_square`, a volume with no surface, at the square's lowest water. Volumes on child nodes of the one mesh
  are ignored: the canal was dry to the game, which also stops the swimming, so check that water still wets.
  That volume has an empty child node: the game reads a placed water's first child unchecked (`0x2B9389`) and crashed on a root with none.
  To tell a volume that wets from one that is ignored, raise its reference by 60 with the player in it: he swims.
- **Measuring the flow.** Judge it from the player's own eyes on the bank. With the camera freed while the player swims,
  the engine's camera-under-water state (1.6.1170 RVA 0x338CA68) goes stale, and level water was seen drifting north
  whatever its channel, or as flat blue; from the bank all 12 readings over 6 loads ran downstream.
- <a id="falls"></a>**Falls** (`redguard_falls.py`, `asset_convert/nif/waterfall.py`). A fall is the stream's own water: its surface
  runs on over the lip, the same mesh, shader and texture, along the path of thrown water (out = 8.79 x the square root of
  the drop, from Redguard's own sheet: 208 out over 560) and 8% of the drop under the water below.
  Its sides are the ground's: every row is followed sideways until the land stands over it, and 20 into it, so the slope
  cuts the edge. Where low ground lies beside a fall, `raise_banks` lifts the vertex there. Measured on both islands: all
  11 rows of all five falls meet ground at both ends. The mill's falls in the open from a spout; it spreads up to 40.
  The white water is a separate mesh of FXWaterfallBodyTall's layers (FXwaterTile01, FXWhiteWater01 and FXfluidTile01, its
  sizes and speeds): from nothing 192 behind the lip to full at the foot, and to nothing again 180 out over the water
  below. The first is a tinted body: seen from under its level the game draws water clear, and the sky showed at the lip.
  The mill's fall keeps the curve of Redguard's sheet; a thrown curve cut into the cliff there.
  Two earlier ways failed: FXWaterfallBodyTall scaled to the drop (760 by 1,049: half the moat's width, a gap at the hill
  stream), and a sheet of its opaque material fitted to the edge (another texture from the lip on, straight sides).
  The surface ends in a straight line at a brink, at one level, both ways into the banks: the cells nearer the drop than
  the stream are left out. A stream two squares wide often has the drop ahead of one alone (the moat, N'Gasta's isle): the
  dry square ahead of the other is taken into the fall.
  Splashes (FXLargeSplashChurn, the one with no sheet of rapids) overlap along the landing, with mist over a drop of 150 or more. The scripted sheet's object becomes a marker,
  which keeps its sound. The sea square past a lip, and the first vertex ahead of
  every point of the edge that shows, is cut 160 under the sea: Redguard's painted sea sloped up to the lip, and the
  moat's fall landed on 240 units of gravel. Inland, the water below a fall runs in under all its steep squares up to a
  cliff at the lip: on N'Gasta's isle the painted water drops over two (680 to 40), and a fall down the first alone ended
  on a dry slope.
- **Past the banks.** The sheet reaches a square under the banks, and shows only inside the waterline (`BANK`): on N'Gasta's
  isle the ground dips again beyond a bank, and slivers of water stood there.
- **The level.** Painted water squares are the flat floor of their channel (the moat's 440), and the water stands 8 over
  it. Blue higher up the walls in older builds was Skyrim blending the picture into the next, rock, square.
- **Pools.** A model's flat water becomes a still surface, and its painted face sinks 32 to be the floor.
- **Stream rocks.** WATROCK1 (19 on the island) has a flat ring of painted foam (picture 311, 0) round its foot. The ring
  takes the rock's own picture and its outer edge goes down to the bed.
- **The bed's ground.** All painted water is laid as the commonest grassless ground at its edge. Replacing it vertex by
  vertex with the nearest ground overfilled quadrants (six grounds each) and dropped a gravel path 3 cells away.

A Skyrim NIF written here must set its header's `endian_type` to 1: it is copied through unconverted, and at the
default 0 the game misreads the header and crashes on loading the cell.

The indoor scenes with painted water (CAVERNS, DRINT, VILE, PALACE) keep it.

### <a id="grass"></a>Grass

**Code:** `tes4_export/redguard_grass.py`, `redguard_cover.py`; the plants are made in
`assets/redguard/visual_overhaul/grass/`

Redguard has no grass models: its grassland is a painted ground picture. The export plants Skyrim grass on the
pictures that show growth, so this is an addition, not converted data.

**The plants are photographs of scanned ones** (2026-12-26). `grass/render_blender.py` stands clumps of [Poly Haven's](https://polyhaven.com)
CC0 scans (`grass_medium_01`, `grass_medium_02`, `fern_02`, `anthurium_botany_01`, `weed_plant_02`) on a card's foot line and renders
each from the side, under an even sky and a high sun, with light through the leaves. Four such clumps are a plant's 2048 x 2048
atlas on three crossed cards, 6 triangles, the shape vanilla grass has. `plants.json` names each plant's scan, parts, number of
tufts and average color; the names (`elephantear`) are the plants first grown there, and stay because the records use them.
Until then ProcThreeTree drew them, at 256 pixels a clump: blurry up close, some in a loud green. Its cards are kept as they were
(`cards.json`), so cover, size and the [ground models](assets_redguard_visual_overhaul.md#ground-models) that carry the same cards are unchanged; the average
colors are nearly the old ones. Smaller mip levels are made to keep a thin blade's coverage (`bake.py`).
Every blade is rendered in a shade of its own, and every mip level's light is stretched to the same spread (.6 in logarithm): without that
it was .14 to .25, and in game a tuft was one flat olive shape a few steps away (2026-12-27). A flat creeper does
not survive cards: seen from the side it is only stalks. A flat, wide grass fails too: from above its cards read as a three-armed star.

**Which plants, where** (`tes4_export/redguard_grass.json`). Low, broad, leafy plants; no bright flowers (the user's choice, 2026-12-22).
The 1998 island is greener than ESO's: of its 844 palms and big-leaf plants about 700 stand on the green tiles, so
those grow tropical undergrowth, and only the brown grounds take ESO's straw-colored grass.

| Ground | Tiles | Plants | Tufts a block | Ground hidden from above |
|---|---|---|---|---|
| Jungle | 28, 29, 33 (dark green) | Boston fern, basketgrass, elephant ear | 49 | 73% |
| Meadow | 2, 34 (light green) | seashore paspalum, basketgrass, sword fern | 38 | 62% |
| Dry meadow | 35-38 (green going brown) | lovegrass, browntop, paspalum | 32 | 53% |
| Dirt | 3, 42 | hard spinifex, browntop, lovegrass | 12 | 23% |
| Dune | 63 | beach spinifex, dropseed, marram | 16 | 23% |
| Beach | 1 | the same, 48 units or more above the sea | 8 | 15% |
| N'Gasta's isle | NECRO 2, 21 | ricegrass, darkened bracken, beach spinifex | 26 | 48% |

<a id="grass-overlap"></a>**Cover follows Skyrim's, measured as ground hidden, not as tufts or card area.** A block is the
planter's 256 units ([how it plants](tes4_export_morrowind.md#groundcover-density)). The first packs matched vanilla's
tufts a block and card area and still showed bare ground between thin stars (the user, 2026-12-22): their cards stood
upright (0.10-0.19 of the area facing up; vanilla 0.25-0.79), so from above each was a line. Planting simulated from the
records, meshes and textures gave 24% of the ground hidden from straight above in the jungle and 21% in the meadow,
against LPineForest03 54%, LFallForestGrass01 60%, LReachGrass01 58%, LFieldGrass01 48%, LTundra01 38%, LRocks01 17%.
So `leaned` in `build.py` tips each plant's three cards outward 34-38 degrees, a third of a turn apart, and `clump`
fills the model's whole footprint (50-140 units wide) with two to six tufts. The importer lays at most 9 candidates a
block per plant, 85 units apart, so a model must be wider than that to touch its neighbor.

Rock, gravel, cobbles, cracked earth and lava (4, 9, 13, 40, 41, 43, 46, 47, 55, 59) grow nothing. A ground lists
at most three plants, the [engine's cap](tes4_export_morrowind.md#groundcover-density).

<a id="grass-cover"></a>**Under floors.** Skyrim plants grass by the ground's texture and ignores what stands there, so
grass came up through N'Gasta's pool. Land vertices around a square that has a face of a big model (the models of
`rigid_models`) 0 to 80 units over it are laid with a [twin](#ground-twins) that lists no grass: the greens' rim, or the
ground's own look (`RGLand<palette><tile>Bare`). A quadrant with no place for it keeps its grassy one.
Under a [stream](#streams) and a vertex round it, grassy ground is laid as the stream's bed instead: the quadrants along
the moat hold six grounds already, so a bare twin found no room and tufts stood in the water.

<a id="grass-hair"></a>**No ground shows by rounding.** The planter plants at full density wherever a ground's opacity is
[over zero](tes4_export_morrowind.md#groundcover-density), and the BASE's is 1 - sum(alpha bytes)/255. Blends that
added up to 254 bytes left a grassy base 1/255 visible: 7,526 of the 295,936 quadrant vertices, 1,041 of them under
stream water. `whole_shares` gives each vertex's grounds whole 255ths adding up to 255.

<a id="grass-in-the-overhaul"></a>**The plants belong to the [visual overhaul](assets_redguard_visual_overhaul.md)**
(the user, 2026-12-25), since Redguard's own models have none. The overhaul's plugin holds only its clothes, so the records stay in
`Redguard.esm`, from the ground table `tes4_export/redguard_grass.json`: the plugin is the same with and without it. At each
grass's path the base mod holds a model of one triangle in a wholly transparent picture (`write_clear_grass`), and the
overhaul's grown plant replaces it. In game without the overhaul the painted ground shows, with no error marker. Until then
the grass was a pack of its own, planted for both choices.

## <a id="scripts"></a>Scripts

**Code:** `tes4_export/redguard_soup.py` (TamrielMerge's RgScript.cs),
`redguard_script.py` (SOUP386.DEF's tables, ENGLISH.RTX, text casing)

Each actor's compiled SOUP program (RAHD record, RASC bytes, RAST/RASB strings,
RAVA variables, RALC locations, RAAT attributes) is read into a statement tree:
calls (task, multitask, function; on itself or another object), ifs with their
conditions and blocks, assignments with their formulas, and jumps (goto, end,
gosub, pause) to addresses relative to the actor's script. Every call is also
listed with its constant arguments (`Call`), which doors and people read.
<a id="script-units"></a>Script coordinates are 256ths of a world unit: moves
(`MoveByAxis`), distances (`PlayerDistance`), `SetObjectLocation` and RALC's
location offsets alike. RALC was read as whole units until 2026-12-15, which
sent every `MoveToLocation` 256 times too far: the ISLAND boatman sailed
600,000 units off the map at the start (his `RGFlagatshoals` starts at 1) and
could never be paid. Divided, all 58 placed locations lie within 3,500 units
of their objects. RALC's z is north as the position fields' is (and as
`SetObjectLocation` takes it): it was negated until 2026-12-16, which mirrored
every location north-south through its object, so ISLAND's `BOATSTAR` berthed
at (4048, 1012), open sea 5,000 units south of the docks, instead of
(4048, 6016) among them.
HIDEOUT.RGM was compiled against an older function table; a DEBUG call of id
239 with one argument gives it away, and its ids are shifted (`old_table`).

ENGLISH.RTX holds every line by a 4-character tag; 3,933 of its 4,866 entries
carry their recording (8- or 16-bit mono PCM, its rate in the entry's audio
header), written out as a WAV per voiced response (`wav_bytes`).

### <a id="papyrus"></a>As Papyrus

**Code:** `tes4_export/redguard_papyrus.py` (TamrielMerge's RgPapyrus.cs),
`redguard_scripts.py` (RgScripts.cs's translation half), the engine in
`tes4_export/redguard_engine/` (TamrielMerge's `TMRg*.psc`).

Each program becomes a script extending `TMRgSoup`, the SOUP engine in
Papyrus. SOUP jumps anywhere and waits on tasks, so the statement tree is
flattened and cut into blocks wherever code is jumped to or waits; each block
is a function naming the block after it, and `Dispatch(b)` finds a block by
binary search. Every SOUP function maps to the engine's `S_` function of the
same name; lines, Cyrus's log, map changes, named objects and menus are
resolved by the exporter (`SceneContext`). The code reached only from Cyrus
being lined up to talk is the converted dialogue's and is counted, not run.

Programs whose translation comes out the same for the same object are one
script (`TMRg<first scene>_<actor>`). Measured on the US release
(2026-12-15): 1,632 programs in 26 scenes as 904 scripts, 43,742 statements:
22,819 native, 2,761 approximated, 17,992 held by the dialogue, 170 with no
Skyrim counterpart. The sources and the engine go to the export's
`papyrus/` folder, which the scripts stage ships as written
([export Papyrus](script_convert.md#export-papyrus)); all 904 and the six
engine scripts compile.

<a id="moves-and-turns"></a>**Moves and turns** are
LegacyRuntime's (`tes_runtime/legacy/redguard_motion.cpp`, the sums in `redguard_motion_math.cpp`). Each move or turn is
a **task that adds its share while it runs**, 30 times a second, on the game's own clock; tasks started together add up.
The object's Redguard angles are kept, in the co-save too, and every tick turned into Skyrim's. `TMRgSoup` sends each
task as an `RGMotion` mod event; actors still walk and turn in Papyrus. What the scripts and placements show:

- **Order:** roll, then pitch, then heading (`_read_objects`: Rz Rx Ry), so a pitch is about the object's own side.
  Skyrim's RotX comes after RotZ, about the world's X.
- **Direction:** a script's angle turns the way the placed one does: Redguard x, y, z as Skyrim X, -Z, Y. `DOLPHIN`
  pitches -512 (nose up) and moves forward.
- **Own-axis moves follow the turn.** `DOLPHIN` turns 168 degrees in 1 s while moving 1,224 units along its axis in
  1.8 s: an arc of 231 units' radius, out of the sea and back. `SHARK`, `CV_FISH` and the bats make U-turns so.
- **One run, one moment:** Redguard starts everything a script asks between two waits together. Papyrus sends each
  request frames apart, so a run numbers its requests (`_run`) and the runtime replays them from the first one's time.
  Before that `DOLPHIN`'s move began 0.08 s after its turn, and it leaped 177 units, not 231.
- **Start angles:** two Skyrim triples give one orientation, so an object with two or more angles, or a pitch of 90
  degrees or more, carries its own (`Angles`; 37 scripted objects are pitched past 90).

Before 2026-12-22 each was a Skyrim angle glided to an absolute value (`TES4Polyfill.GlideAxis`). Measured: the angled
bridge's rope end rose 15 units off its post (326 of 706 scripted turners have several angles); X and roll turned
backwards; dolphins dipped, then flew to z 787 and hung there; a pure turn snapped in one frame, as Skyrim ends a turn
when its position is reached; a turn of 180 degrees or more took the short way, a full one none; the later of two moves
started together replaced the first. The opening ship needed its moves and turns chained by hand; they now add up.

<a id="own-events"></a>**A script may go; its events must be its own.** **Code:** `tes4_export/redguard_events.py`. A save keeps every event
that runs when it is made. Until 2026-12-28 the converted scripts only inherited theirs (`OnUpdate`, `OnActivate` ...) from `TMRgSoup`, and an
older save hung or crashed on load once a later build had dropped a script. In the dump (SkyrimSE 1.6.1170, 0x1422ec0, the wait for an object's
lock): `TMRgSoup.OnUpdate` resumed for an object of `TMRgISLAND_TORCH`, a script that was gone, with 1 for the object's address. Skyrim drops a
stack that holds a function of a missing script ("flagged as invalid ... will not be resumed"), but this one held only the engine's.

Each script now declares the engine's 11 events and hands them on. Measured in the opening's sea, `TMRgISLAND_SHARK` taken out before the load:
inherited events, dead 2 of 2; its own, alive 5 of 5, up to 28 stacks dropped. The number of ticks is the same.

- **A changed function or variable was never the cause.** Saves made while `RunThread` ran load with the function changed, and with a variable
  added before the others: Skyrim goes on with the function as the save has it. The old explanation (2026-12-22) was wrong.
- **Saves of older builds** made on the island die on load once the sound scenery's scripts are gone: 3 of 3 (its water alone ticked in 207 places).
- **What is left:** a function of the engine that one object's script calls on another object, saved in the middle of that call.

<a id="every-frame"></a>**Every object is placed every frame.** The tick ran 30 times a second. Skyrim ends a glide that only turns in the frame it
is asked for, so a turn was drawn as 30 steps a second, however fast the game ran, and what also moves in between: the guild's
door went in steps of 0.84 degrees and its KEEP OUT sign, its slave, jumped up to 1.1 units against it (measured on the drawn nodes, 2026-12-26).

<a id="chained-strokes"></a>**Strokes that follow each other are sent ahead.** **Code:** `tes4_export/redguard_strokes.py` (`Early`), `TMRgSoup.RunThread`,
`redguard_motion.cpp` (`AddAhead`, `StartOf`). Redguard moves an object in strokes: so far, in so many tenths of a second, then the next. Papyrus
reaches the next one 0.15 to 0.4 s late, and a loop going round again counted as a poll, 1 to 5 s by distance: the opening's sharks stood still
for 3.8 s of every lap, a gull stopped 13 times in 45 s. On 2026-12-26 the guild's pendulum was cured alone: its rule covered 24 of the 340
loops that move something. Since 2026-12-28 `Early(b)` says how long before its time each block may run:

- 2.5 s when it only moves, turns, waits, computes, or tests its own variables or the player's distance;
- 0.25 s when it also sounds or reads a flag;
- not at all when it does anything else, or uses a variable the script's other thread sets.

355 scripts have such blocks. A loop that moved something on its way round is no poll. Each request says how long after the chain's first it starts;
one that still comes late moves the chain's clock by as much (`StartOf`). Cut short instead, `HIDEINT_BOAT3`'s strokes, each with a sound, lost
more every time, and its rests grew from 1.0 to 2.1 s.

A lone move was handed to Skyrim as one glide to its end, and arrived up to 0.5 s early. Every move is placed every frame now.

Measured 2026-12-28 at normal speed: sharks, three kinds of gull, bats, signs, cloths, the orrery, a hanging weight, a tilting platform
and the pendulum never stood still in flight for as much as 0.12 s. The sharks, gulls, dolphin and fish were sampled with the standard
models and the overhaul's, the others with one of the two. Rests the scripts ask for are kept.

**Why not the mover of Oblivion's scripts** (`legacy/spin.cpp`): it steps Skyrim's three angles one by one, along the world's axes, 30 times a second.
326 of Redguard's 706 scripted turners lean about several axes, where that takes an object off its path (see the figures of 2026-12-22 above).
The pauses were never the mover's: they lay between a script's requests, and either mover would have shown them.

<a id="slaves"></a>**Masters and slaves** (`tes4_export/redguard_slaves.py`, `redguard_motion.cpp` `Link`, 2026-12-23).
SOUP386.DEF gives an actor `attr_master` (25) and `attr_slave` (26): an object with slave number N goes and turns with
the scene's object that leads N. 103 pairs: the boatman (251) and his boat, the scarab's 12 parts, the
observatory's orrery, telescope and dome (chains four deep), the catacomb's rings and blades, a cage and its chains, the
palace's chandeliers, pillar and lever, the flower machines, the guild's sign door. Nothing read them until then: the
boatman sailed to the Isle of N'Gasta's pier and his boat stayed at sea, Cyrus in it, 2,400 units out. The export writes
each pair with both authored places (`RGSlaves`, `RGMasters`, `SlavePlaces`; two leaders of one number: the nearer),
`TMRgState` sends them to the runtime once, and the runtime keeps a slave's own moves as if its master had never left its
place, then carries the result by where the master has gone since. The links are saved in the co-save (`RGMS`).

<a id="named-places"></a>**An object goes to its own locations.** `MoveToLocation(n)` counts in the list (RALC) of the object it moves. A script
may move another object, and that one's program can hold a list and no code: the lava room's door has one location, 260 lower, and the
ledge before it says when to go there. Such a program was not exported and the ledge's own list was used, so the door flew out over
the lava: an unseen block 134 above where the ledge lies, on which Cyrus, swinging back wide on rope 6, came to stand and hung there (r306,
2026-12-25). `RGPlaces` keeps the list on it now. The same cure gives the Dwarven Ruins' two crossbows (`DR_WALK1`, `DR_WALK2`) their
bolts' flight, 2,177 and 2,041 long: they had none. Census: 5 calls in 4 scripts move another object that has no program.

<a id="saved-moves"></a>**A save keeps every move under way.** `SaveMotion` counted what was left of a task from the present
moment, but saved the object's place as the last tick left it, and dropped the requests no tick had taken up. Each save so
lost the steps between: Vile's right door had its sigil 16 too high after a reload (143 to 175 instead of 127 to 159), and
Cyrus, stopped by the stone below it, reaches it only under 129 (r303, 2026-12-25). What is left counts from the place's own
time now, and the waiting requests are taken up first.

`PlayerOffsettask` is the same for the player: he is fastened to the boatman ([Offset](#offset)) until `KillMyTasks`.
`Actor.SetVehicle` did it until 2026-12-24 and never worked: it ties his 3D to the vehicle's once, and an object moved by
`TranslateTo` leaves him hanging where he was tied (measured: x 408 for the whole ride, boat at -1939). `tower_boat`
passed when the call came late, as the boat lay at the pier. A boatman who takes him to another map also goes back to his
own start, and his program begins anew when Cyrus returns (`S_LoadWorld`, `afresh`): Redguard loads each scene afresh, its
first blocks moor the boat by the flags, and on a second trip the isle's boat still lay at its pier.
Nothing more of it runs until he is back (`away`, 2026-12-29), neither in that run (a [chain](#chained-strokes) goes on through its pauses) nor
in a later one. Both ferries have one script: the isle's boatman, 0.6 to 1.2 s after `LoadWorld`, read "a ride is under way" (flag 234) and
fastened Cyrus to himself. When the island's boatman had done so just before (1 run in 5 traced), its boat sailed without him.

<a id="offset"></a>**Offset** (`TMRgSoup.S_Offset`, `redguard_motion.cpp` `Fasten`, 2026-12-24). `X.Offset(0, 0, 0)` fastens
the calling script's object to X from where both stand, until `UnOffset`. RGFX.EXE's handler (0xb4d33) stores the
distance to X in X's own frame; every tick (0xb4c52) the object stands at X's place plus that distance turned as X is
turned, plus its own moves. Only the place is carried: unlike a slave, the object does not turn. Fastening again to the
same X does nothing; `UnOffset` (0xb4f62) leaves it where it is. 18 scripts use it, all with 0, 0, 0: the observatory's
lift plate (on `OB_PLT08`, at the foot of the telescope's arms), the planks of the island's rope bridges, the ruins'
`DR_LOAD4`. It did nothing until then: the telescope swung round to another panel and its lift stayed behind, so its
wheel and eyepiece could not be reached.
An `Offset` in a script's first round counts from where both objects were placed (op 12, `StartFrame`): Redguard starts
a scene's scripts in one frame, ours over some seconds, and the telescope swings to its first panel (`F195` is 12, its
`v2` 0) as the room loads. Fastened 7.7 degrees into that swing, the plate stayed 151 units off for good (2026-12-24).

<a id="cyrus-lines"></a>**Lines.** A person's line is their topic, said by them through `TES4Polyfill.SayLine`,
as a converted Oblivion poll's timed `Say` is; a line a cutscene script says on another object (`On(Obj(k))`,
START's `SCENEST` for Brennan) is that object's. The export marks each line topic `ScriptSaid=1`, so
`scan_say_topic_fids` gives its INFOs the `LineBegan`/`LineEnded` fragments SayLine waits on. A bare `Say`
dropped a line asked for while another was still playing: Brennan's 1005 and 1006 never sounded (2026-12-16);
through SayLine all six opening lines play. Cyrus's lines are the
voice NPC `RGCYRUS`'s topics (a Redguard man, never placed), each said through the import's talking activator at
the carrier whose script says it, in Cyrus's head (`SpeakAs` sites, `TES4Polyfill.SpeakAsLineNoWait`), as
Oblivion's announcer is.

The engine ships with edits to TamrielMerge's. The first two: camera shots do nothing (the user's decision,
2026-12-15; TamrielMerge placed Skyrim's free camera through its own SKSE plugin; a pan keeps only its time), and the
end of the game no longer calls TamrielMerge's `TMStoryOrder`.

<a id="camera-holds"></a>**The time of a shot nobody sees is cut** (the user, 2026-12-29). With no camera, a pan and the waits that
keep a shot on the screen were empty: 15.6 s between Brennan's "Look! Over there!" and Vandar's boat sailing. The
translator writes a `Wait` that comes after a shot with nothing to see between them as `S_Hold`; a camera given back
(`showPlayer`), a line, a move or a jump ends the shot. `S_Hold` and the pans run `RGClockBase`, the clock every Redguard
script reads, ahead by about ten seconds a second (`Unshown`), so all of a scene's scripts skip the same time and keep
their order: cut from one script alone, Brennan would have called before he was shown. A script asleep past that time is
woken (`RGAhead`), and one whose step came late counts on from when it was due (`Behind`). Only while a script has the player locked
out and nothing else happens (`TMRgState.Still`): a line, a timed task other than a wait, a walk or a fight plays in full.
What moved before the scene took hold and is not named by its script does not count (`InScene`): the opening's 15 sharks
never rest, and with them counted nothing was cut.

<a id="far-lines"></a>**A cutscene's far-off half.** Redguard's camera follows its people anywhere. The palace grounds' scene
(`EXTPALAC`'s `SCENE11`) ends 8,500 units from the player, held for a minute: thirteen lines, Richton's "We'll take the
dirigible" among them, were lost. A line said by a person placed over 3,072 units from a script that locks the player out is
spoken as Cyrus's own are, in his head by a speak-as scene (`_far_lines`). `Say` with its in-head flag on an actor that far
away does nothing (r233, 2026-12-24).

<a id="no-acting"></a>**Nothing moves the player's view, and few people play an animation** (the user's decisions, 2026-12-16 and 2026-12-29:
those who [sit](#seated) and those at [something of their own](#acts)). Skyrim has no counterpart to Redguard's animation groups, so for other people the engine has no `PushAnimation`, `PlayAnimation`,
`HandItem` or idle lists: those calls translate to `S_None()`, and a frame wait (`WaitAnimFrame`) keeps only its time
(frame / 12.14 s). The player is never turned or placed for an action: `PlayerFaceObj`, `PlayerLineUp`,
`PlayerPickupLineUp` and `PlayerParallelLineUp` do nothing, a teleport (`MovePlayerAboveMe`) keeps
the player's heading, and Redguard's `SetPos` of Cyrus moves him at once, as Redguard did (TamrielMerge flew him
there in third person: the wind shrines' "flight"). NPCs still turn (`FacePlayer`). One person is excepted since 2026-12-24:
[N'Gasta](assets_redguard_visual_overhaul.md#ngasta-motion) has bones of his own, casts and gestures.

<a id="on-its-feet"></a>**How high a person is placed** (`redguard_actors._lowest`, 2026-12-29). Redguard places an actor by its body's origin, so its feet are the
lowest point of its body below that. The body measured is the first frame of the group it idles in, not the file's rest pose: Avik kneels, 48 units
shorter below the origin than he stands. Placed by the standing pose he was 51 under his rug, and Skyrim put him out at the nearest free spot, between
his two carpets, his leg in the rolled one. The rule moved one person by more than 15 units (Avik) and 9 out of 10 by less than 2.

<a id="seated"></a>**Who sits** (`redguard_seats.py`, `redguard_seats.json`, 2026-12-29). Nine people are drawn seated in Redguard and stood
before their chairs here (31 to 45 units off). Each now has a TES4 Travel package to a seat (`Seat=1`), which the import makes a
sit package. Favis, Kotaro and the three tavern thugs have a chair in the scene; Prnell and Rollo sit on Skyrim's invisible seat over the
lookout chair and the chest, Tobias leans on the bar at Skyrim's marker, and Erasmo [rides a machine of his own](#rides).

- **Skyrim's sitter needs 30 units from the chair's middle to the table.** Redguard's thinner ones sat at 10 (Thug 1), 21 (Thug 2) and 26 (Kotaro), and
  our arms and legs ran through the table. `back` moves those chairs away from it by 21, 10 and 5, against the way the chair
  faces its sitter (a tavern chair, 90 degrees from its own turn; along the placed person's facing they slid beside the table); `right` moves Rollo and
  the trunk under him (`on`) 21 from the table beside him: moved alone, he sat with his rapier in the trunk, which hangs beside it in Redguard.
  Thug 3 has 29 and Tobias 30, and are clear.
- **Skyrim's invisible seat is as high as a tavern chair** (30.2). `up` lifts it onto the lookout chair (38.9, whose planks came through
  Prnell's thighs; his feet hang in Redguard too) and the trunk's lid (34.3 to 35.6).

- **Person and seat must both be persistent.** With temporary seats all nine stood by them; with temporary people Favis and Erasmo
  never took the package, since the condition that names the placed person (`GetIsReference`) did not hold.
- `TMRgSoup.Seated`: the script neither walks nor turns one who has a seat (Erasmo's rolled him away from his chair before he reached it),
  and one who sits counts as back at their place, which the thugs wait for after a brawl (`AtNodeLocation` within 16 units; the chair is 31 off).

<a id="acts"></a>**What people are seen to do** (`redguard_acts.py`, `redguard_acts.json`, 2026-12-29). `holds` gives the pose of an idle group
(attribute 44), `plays` what a pushed group shows, both as events of Skyrim's character graph: Vandar and Basil cross their arms, Crendal wipes his
brow and kneels, Jaganvir and Vandar raise an arm. `S_Pose` sends a pose again when the 3D is new, `S_Act` waits the group's time and ends the
pose, `S_Gesture` waits for nothing; none is sent to one who sits or fights. Hands on hips (Vandar, Basil) has no idle in Skyrim.
Group 152 is none of these people's: scripts set it on the player.

- **The raised arm is `IdleWave`,** one arm held up. `IdleGetAttention` waves both arms overhead, which no one does in Redguard. Jaganvir
  raises his when Cyrus speaks to him ("Leave me, please"); the guild's door lets him in on about one visit in three.
- **A new body drops events** until its graph runs, and nothing tells, so `Idles` sends a lasting pose twice more, 3 s apart. The graph
  refuses the event of the state it is already in, so sending it again changes nothing.
- **The pose is set up in `Begin`, not `Setup`:** a save older than the poses is past `Setup`, and Saban stood on one.
- **`meets` is the pose of a talk.** The block that opens a conversation (`S_Converse`) names the speaker's group: Avik rests (0), Saban
  rises to her feet (11). Skyrim's dialogue is open before the script gets there and then holds it, so Avik played his pipe all through the
  talk and Saban stayed on the ground; `OnUpdate` now sends that pose. Saban sits again by the next visit.
- **One who sits makes no gesture.** Skyrim's seated graph refuses `IdleLookFar` and `IdleSalute`, so Favis and Prnell do not raise a hand
  to their brow as lookouts.

<a id="act-clips"></a>**Clips from Redguard's frames** (`tes4_export/redguard_act_clips.py`, `asset_convert/havok/act_clips_redguard.py`,
`person_graph_redguard.py`, 2026-12-29). Skyrim has nothing like Avik kneeling with his pipe, Saban sitting on the ground and rising on her staff, or
Lakene squatting at work. `redguard_act_clips.json` names the vertices round each joint and the frames of each clip; the export writes
every frame's joints over the floor, and the asset stage turns Skyrim's bones the same way, stands the body over Redguard's ankles and puts its
lowest part on the floor. Saban's skirt hides her knees: they are bent toward its hem, for a leg as long as her frames stretch it.

- Frames number across an actor's model files (RAAN), and each file's rest pose counts as one.
- The pipe (vertices 191-203 of `AVIKA001`) and the staff (207-218 of `SABAA001`) become meshes and ANIO records of ours, shown by `AnimObjLoad`
  and `AnimObjDraw` with the EditorID as payload, and hang from the bone `AnimObjectR`. A prop within 24 units of a palm goes with our hand, past 34 it lies where Redguard's did.
- Each person has a root state of `0_master`, entered by `RGAct<Person><Clip>` and left by `RGActStop`.

<a id="act-skin"></a>**The poses are cleared on Skyrim's own skin** (`act_skin_redguard.py`, 2026-12-29). Redguard's joints lie in a thinner body. Copied as they are,
Avik's feet were 4.9 units in the ground and his pipe ran through his thighs. Three constants for the thickness of flesh did not mend that; the pose is
now measured on the body mesh, frame by frame:

- **A knee folds no further than 38 degrees.** Redguard folds it to 12 to 24, which puts Skyrim's calf inside the thigh. The hips come up a little.
- **A leg faces where its knee points** (`redguard_poses.limb`): toes count only as far as the leg is straight. A kneeling foot points back, and turned
  Saban's left thigh half round, which tore her skirt open. Corpses share the rule; none of their poses changed.
- **Kneeling feet lie flat, the lowest skin is on the floor, and a hand that Redguard has on the floor is put there.**
- **Hands and props are moved off the legs along one way for a whole clip, eased over five frames.** Moved frame by frame they jumped up to 23 units.
  Underwear has an inner lining, which reads as "inside the body" and is left out.
- What is left was measured on every frame: floor 0.00, props at least 1.5 clear. Lakene's left hand moves 13 units a frame at his blow; Redguard's 11.

<a id="rides"></a>**Erasmo's machine** (`redguard_act_clips.json`, `TMRgSoup.Drive`, 2026-12-29). His body in Redguard is an upper body in a one-wheeled Dwemer
machine, all one model. The machine is cut from it as two props, the body (vertices 40 to 133) and the wheel (0 to 39), on the bones `AnimObjectA` and
`AnimObjectB`: those hang from the root, while `AnimObjectR` and `L` follow a hand.

- **He has no legs in Redguard.** `within` gives their joints as places in the machine's body, folded flat in its hollow nose, out of sight.
- **The cockpit is 6.5 units longer** (`widened`): Skyrim's body in his coat is 27 deep and the source's opening 25.
- **It drives.** With Cyrus farther than 296 units off his script rolls him 48 units ahead, has him throw up his hands (group 156), rolls on, and turns
  him half round in 3.6 s while he rolls again. `Rolls` makes his script's walks and turns slides (`TranslateTo`) that share one turn. The clip `roll`
  is Redguard's frames 13 to 24: the wheel goes round once a second and the body leans 7 degrees ahead.
- **A turn ends where the script asked** (`turnTo`), never at the heading read as the next slide begins: that one was up to 0.3 s behind, and
  turned him 16 degrees back after each half turn, so every lap set off another way. The path is level: his pitch is where he looks, and along it he
  sank up to 23 units into the floor. Each lap ends at the scene's markers 1 and 2 (`MoveMarker`): he turns to each and drives there (`RollTo`);
  as a walk it spun him about.
- The remodel is `assets/redguard/visual_overhaul/erasmo_machine`.

<a id="unseen-animations"></a>**A script still waits for them** (2026-12-29). `PushAnimation` as a task holds its script until the animation
has played, and until then it took no time here. Avik, the snake charmer, plays ten rounds of a 3.7 s group (37 s), stops his song
and rests: his song was over after about 11 s of every 24 (measured at test speed). The script of a person or creature now waits its own group's length
(`S_ActAnimation`, from the group's steps at 12.14 frames a second; step kind 4 plays a sound and takes no frame).
One that follows another counts from that one's end: the calls between them take a frame each and a loop polls, and with
each wait counted from its own start the song lasted 56 s.
It does not wait while it holds the player (`lockoutPlayer`), and a wait ends when the person is used or talked with: nothing is seen of
the animation, and Lakene's is 336 s long. Without that he agreed to meet Cyrus at the cliff and stood on (`lakene_bargain` failed). Cyrus's own
animations, those a script plays on another object, things' and multitasks (`@`) still take no time.

<a id="animation-groups"></a>**Five props do act** (the user's request, 2026-12-24): the skeleton boatman and the sea
serpent are no people of Skyrim's, so their models carry Redguard's frames, as do three props (2026-12-28): the
lighthouse's beam, the observatory's laser and the well's rope. An actor's groups lie in RAGR at the
offset its RAHD record holds at 49: records of u16 size, group, two flags and a step count, then 3-byte steps, whose low
four bits say what one does (0 shows a frame, 1 ends, 2 goes back to a step, 3 sets how often) and the rest its value.
Frame 1 is the first after the rest pose. `PushAnimation(group, times)` plays one: 0 to 2 as `times` are SOUP386.DEF's
stop kinds, more is how often it goes round (rowing, group 157, goes round 13 times for the crossing its script waits
31 s for and 6 times for the one it waits 12.7 s for, 28 s and 14 s of frames). Attribute 44 names the group between.
`redguard_groups.clips` lists each clip a script can ask for; the remodel holds them as sequences of those names
(`Push157x13`, `Idle12`), and `TMRgSoup.S_PushAnimation` plays them through the model's own behavior graph, as
Oblivion's `PlayGroup` does. The 1998 models hold the same clips ([waving](#waving)).

<a id="talker-hold"></a>A third edit holds a talker's script while it is in
dialogue with the player (`TMRgSoup.OnUpdate`). Redguard ran a conversation
inside the speaker's own script, so its other code stood still meanwhile; here
Skyrim's dialogue holds the conversation and the script kept running. Brother
Nidal's loop turns him to Cyrus (`FacePlayer`, `SetAngle`) every second while
Cyrus is within 196 units, and each turn closed the conversation at once:
measured 2026-12-15 on the kept game, a conversation opened from 450 units
away stayed open with his script at block 52, one opened beside him never
held as the script went 52 to 54 (the `0200_nidal` case failed "no
conversation is open" until the hold).

<a id="shared-steps"></a>**Shared steps.** Redguard ran its scripts one after another each frame, so
`flag = flag + 1` in two scripts always counted twice. Here each script runs on its own Papyrus thread, and a read
then a write loses the other script's step: on 2026-12-15 START's two pirates died together, each set
`DEADPIRATES` from 0 to 1, and `SCENEST` (waiting for 2) never played Brennan's scene or brought Cyrus to the
docks (`0000_opening` failed). A flag or shared variable stepping itself (`x = x + d`, `x = x - d`, `x++`,
`x--`) becomes one `ModFlag` / `G<i>.Mod`. `GlobalVariable.Mod` itself is a read and a write
(`Value += afHowMuch`), not locked: three guards killed together still lost a step (rg-12), so `ModFlag` goes
through `TMRgState.StepFlag` ([the lockout](#lockout)).

<a id="tick-rate"></a>**Tick rate.** Redguard ran every script each frame.
TamrielMerge ticked every carrier within 1,024 units four times a second, and
a loop waiting a frame (`EndTo`, 0.01 s) came round every 0.05 s. A fifth edit
(`TMRgSoup.OnUpdate`) separates a timed task from a poll. A task (a lever's
0.4 s wait, a 0.8 s turn) runs when it falls due. A loop going round again (a
jump back to its own block or an earlier one, or a Retry; `polled0`/`polled1`)
waits the poll interval: 0.25 s within 256 units, 1 s within 1,024, 2 s to 3,072, 4 s beyond,
5 s out of range. A sixth edit reads flags without calling `RG`
(`TMRgSoup.Flag`, `SetFlag`): every call into the one `TMRgState` quest waits
its turn behind every other script's, and the programs read flags at 2,746
places. Measured 2026-12-15 in DRINT (336 carriers) at `DR_LVRD1`: the pull came
11-14 s after activation, with suspended-stack warnings and stack dumps in the
Papyrus log (one tick spent 3 s in `RG` calls). After both edits it comes at
about 4.6 s with no warnings. The program's own times put it near 2.7 s; the
rest is the pull's own tick (a sound through `RG`, the turn's matrix math)
taking 1.2 s. The movement quest hears jumps as an event
([movement](#movement)) instead of polling ten times a second.

### <a id="script-attachment"></a>Attachment

**Code:** `tes4_export/redguard_attach.py` (RgScripts.cs's attachment half).

Every object whose program calls or assigns anything gets a carrier: a person
their own reference, a prop with a model its reference (its STAT swapped for
an activator of the same model, named by the first `ACTIVATE` label its
script tests: "Pull lever" names it "Lever"), anything else a persistent
XMarker where it stood. A carrier whose script does nothing Skyrim can (only
control flow, or only what has no counterpart) carries none. The script and
its properties are written as `Papyrus.Script` and `Papyrus.Prop[i]` keys,
which the import turns into VMAD (`object_scripts.authored_vmad`); a
`Skyrim:<hex>` value names a Skyrim.esm form. Objects a script names (`Objects`), its light and the places it sends Cyrus become persistent.
<a id="object-names"></a>A script names an object by its RANM name (`shrine2`, `rope_05`, `lift`), which RAHD gives
each actor at byte 25 as an offset into RANM; it is often not its script name (`SHRINE02`). Matching script names only
(TamrielMerge's way) left 38 of the 113 names that resolve unresolved, in 9 scenes: SHRINE01 then sent Cyrus to the
world's corner (-32768, -32768), the caverns' gears, locks and teleports and the palace lift acted on nothing
(measured 2026-12-16, `redguard_soup.Program.label`).

The scripts share the start-game-enabled quest `RGScripts` (`TMRgState`):
`RGFlags` (every flag's global, by SOUP386.DEF index), `RGItems` (by ITEM.INI
index), `RGLines` (a person's line as a topic of the dialogue quest they say,
with its voice; Cyrus's and other objects' recordings as 2D sounds), `RGShells`, the menu globals and
Skyrim's spells for fireballs, dragon breath and sparks. Measured 2026-12-15:
2,938 carriers (1,476 props, 1,264 markers, 196 people, 2 doors), 141 of them
idle; 1,275 lines; 22 sync groups.

### <a id="script-menus"></a>Script menus

**Code:** `tes4_export/redguard_menus.py` (TamrielMerge's UseMenu).

Every menu a script builds (`menuNew`, `menuAddItem`, `menuProc`) is talk, and Skyrim's dialogue holds it: a person's
(below) or a [thing's](#talkers). Until 2026-12-26 the parrot, the goblins' password door and Avik's song had message
boxes. The one box left picks an item, which Redguard's player did on his inventory bar.

A script that compares the selected item with several (`UseItems`) asks
"Use which item?" (`UseMenus`) on activation: a button per item, shown while
the player has it (GetItemCount > 0), nine items a page, then "More..." or
"Nothing"; the torch (item 45) is used by holding it. `Message.Show` answers
with the button's place among those SHOWN, not among all (measured on the
rune dial, 2026-12-23: with the first rune gone, choosing the third inserted
the second), so `AskItem` counts the shown ones. Until then a
lock could try the wrong key when an earlier one was missing.
Items of one name get the words Redguard's description has after it: the
dial asked "Rune, Rune, Rune", now "Rune (with 2 lines on it)" (`item_names`).

### <a id="music"></a>Music

**Code:** `tes4_export/redguard_music.py`, `redguard_media.py` (`play_disc_sheet`), `tes5_import/record_types/music.py`
(`build_listed_MUSC`).

Redguard's music is six CD-audio tracks (2 to 7, 16.5 minutes) on the **play disc**, the disc that holds
[the movies](asset_convert_redguard_movies.md#where-they-are). WORLD.INI gives each map one (`world_redbook[map]`), and
no function of SOUP386.DEF changes it. The export reads the tracks by the disc's cue sheet (one image a track, or one for
the whole disc) into `music/Named/`, and the sounds stage encodes them. With no play disc a warning is printed.

| Track | Length | Places | Company |
|---|---|---|---|
| 2 | 5:47 | the island, the hideout | Skyrim's exploration pieces |
| 3 | 1:06 | tavern, Mages Guild, smith, Rollo, first silversmith map, both towers | Skyrim's inn pieces |
| 4 | 2:10 | temple, observatory, Gerrick, cartographer, J'ffer, second silversmith map; Clavicus Vile's realm, alone | Skyrim's town pieces |
| 5 | 2:58 | caverns, N'Gasta's isle and tower, `DRINT` | none |
| 6 | 3:39 | palace inside and out, catacombs, jail | none |
| 7 | 0:56 | the start, Brennan's | none |

**Company** (user, 2026-12-26): six tracks are few and two are about a minute long, so in everyday places Redguard's track
takes turns with Skyrim's, which every player has. A turn is Redguard's track, 30 s of silence, one Skyrim piece, 30 s of
silence (45 at night). Skyrim's own hour conditions choose the day or night piece. A `MUSC` with "Maintain Track Order"
and "Cycle Tracks" plays its list in order; left and entered again, it goes on from its next entry. Places with a mood of
their own play Redguard's alone, and it starts again 0.4 s after its end (measured in game, Brennan's). Redguard had no
combat music, so a fight uses Skyrim's, or Oblivion's when that plugin is loaded (not tried in game).

Before this, a Redguard with Oblivion as a master took [its music](tes5_import_override.md#generated-records-reuse-the-masters):
Oblivion's exploration set played everywhere, the palace included.

### <a id="sound-effects"></a>Sound effects

**Code:** `tes4_export/redguard_sounds.py` (TamrielMerge's RgSfx, BuildSounds).

`sound/MAIN.SFX` holds every effect: `FXHD`, then `FXDT` with 27-byte headers
(type, 16-bit flag, rate, base volume at 0x0C, loop byte at 0x0D, length at
0x16) each before its PCM. Each effect a script names becomes a mono WAV under
`sound\fx\rg\sfx\` and a 2D SOUN at its own volume (the `FlatSound(n, 0, 0)`
entry, by index in `RGSounds`). Each other way a script plays one (`Sound`
and `AmbientSound` placed in the world, `FlatSound` at another volume or rate)
gets its own SOUN after them: a placed sound's volume offset becomes its
distance attenuation (Redguard's radius 2304, divisor 3640), a rate offset a
resampled WAV. `SoundKeys` (as `TMRgState.SoundKey` makes them),
`SoundRates`, `SoundSeconds`, `SoundReach` and `SoundLoops` find a variant;
`EffectSeconds` and `EffectLoops` time the base entries.

A script's `Sound` or `FlatSound` starts and is not waited for (`StartSound`, a mod event `TMRgState` plays, 2026-12-24).
Before, the program stood in `TMRgState`'s queue until its sound had been played, behind every other script's: the
lighthouse's lever moved 4 to 25 seconds after the pull at test speed (median 11), its flag set after its sound, and the
ship, which takes a flash of under 10 of its turns as short, saw no signal in 12 tries.
Played one at a time, about ten frames each, the island's seagulls sent more than were played: from a new game (r242)
1,800 waited, every script crawled, and the palace audience took 100 seconds of game time a line. A sound is now dropped
when ten wait already, as many as the channels it could take (Redguard drops one that finds none free), and the sixteen
channels are tested against one reading of the clock. A placed sound further off than Redguard's radius (2304) is not
sent at all: most gulls' cries were never heard.

### <a id="ambience"></a>Scenery that only sounds

**Code:** `tes4_export/redguard_ambience.py`

547 of Redguard's 1,894 scripted objects do nothing but sound (counted 2026-12-28): water (WATERSND 207), fires (FIRESND
145), lava (LAVABUB1 141), wind (WINDSND 29) and six smaller kinds. Each ran a Papyrus script that polled the player's distance for
as long as its cell was loaded. They are now placed sounds, as Oblivion's are, and have no script.

- **Which.** `sounding` reads the program: only `AmbientSound`, `Sound`, `Wait` and arithmetic, ending in a jump to its
  start, and named by no other script of the scene. Anything else in it, an `if` above all, keeps its script.
- **AmbientSound in a loop** is a reference to the looping SOUN the script played (same recording, attenuation and
  reach). Every effect so used loops until stopped (loop byte 0xFF).
- **A cycle of Sound and Wait** (LAVABUB1, GEARSND) is baked into one looping recording with its waits, its end wrapping
  round to its start. LAVABUB1 waits 1 to 8 seconds at random, so it has eight recordings of about 32 seconds, and each object takes
  the one whose nearest other copy is farthest away: with one, the 42 in earshot of each other would sound as one.
- **References.** An object without a model keeps the FormID its marker had. One with a model (a torch, a pillar) is a plain
  static again, with the sound beside it.
- Not converted: LAVABUB1's `FlatAnimate`, a flat picture of the bubble. It was not drawn before either.

### <a id="merchants"></a>Merchants

**Code:** `tes4_export/redguard_merchants.py`, `redguard_dialogue.Conversation._barter`,
`redguard_engine/TMRgBought.psc`

Redguard sells through its talk menus: "Buy items", a ware, "Buy", and the script takes the gold and gives the
item. The user asked for Skyrim's own trade instead (2026-12-22). A person with `merchant` in
`redguard_actors.json` (Gerrick, Falicia, J'ffer) keeps Cyrus's line and their recorded answer, as a line of
Oblivion's Barter topic (DIAL 0x10F), so the importer's [vendor path](tes5_import_actors.md#vendor-factions) makes
them a vendor and the line ends in the barter menu.

<a id="ware-talk"></a>**The talk of the wares** stands beside it (until 2026-12-26 these 53 recorded lines were left out). The menu of
the wares becomes topics of the shopkeeper's main menu, each asked once: Cyrus asks ("How much for a torch?"), the keeper praises
the ware, and he takes it at Redguard's price or thinks about it. What a ware's menu offers as "Back" has nothing to say and is no topic.

- **Stock** is what those menus can really sell (`wares`): each choice is followed with the variables the ones
  before it set, to a route that gives an item for gold. Falicia's code can also sell the ring of invisibility and
  four reagents, but no menu item leads there, so she sells three potions. A ware offered only while Cyrus has none
  is one of a kind; any other is stocked five sales deep. The chest respawns, 2000 units under the keeper (XMRC).
- **Prices.** An item's value is Redguard's price over 3.105, what Skyrim asks a new character (Speech 15) per
  point of value, so the menu shows about Redguard's price.
- **Gold and what they buy** are Skyrim's for the same kind of shop: `VendorGoldMisc` (750, Belethor),
  `VendorGoldApothecary` (500, Arcadia), `VendorGoldSpells` (500, Urag).
- **Beside Oblivion.** With Oblivion as a master the topic is Oblivion's own, whose last line is the importer's "Take a look."
  for any vendor. Lines loaded later come after it, so all three shopkeepers were asked "What have you got for sale?" and
  answered with it (seen 2026-12-25). `lead_barter` gives each of ours the one before it as PNAM, the first none, which puts them
  first. Redguard's people also have TES4's No Rumors flag, or Oblivion's Rumors topic is offered on all of them.
- **What a purchase told Redguard.** J'ffer's Elven Artifacts sets the flag `Flaskstart`, which eight people's
  Flask topics wait on, and writes the log. `TMRgBought` on the book does it when Cyrus gets it.

Urik's League insignia (100 gold), Nidal's temple tax and the boatman's fare are single deals inside a talk, not
shops, and stay as they are.

### <a id="silversmith"></a>The silversmith's trade

**Code:** `tes4_export/redguard_trade.py`, `redguard_shop_lines.json`

Krisandra keeps a silversmith's counter in RGSILVER1 and sells nothing in Redguard: she only talks of the smith she took
over from. The user made her a merchant (2026-12-25). She has no buying menu to follow, so "What do you have for sale?" and
its three answers are ours, in the quest `RGTrade` on the [Barter topic](#merchants): her first answer once
(`RGSilversmithAsked`), her usual one after it, and a cold one while Cyrus has refused to help her (her variable 21 set and
22 not). The lines are generated in her own voice, as [the guards'](#guard-voices).

Her stock is all from `redguard_actors.json`: metal, silver jewelry, the [scimitar](#armor), and Oblivion's iron and
chainmail when Oblivion is converted.

### <a id="fence"></a>The fence

**Code:** `tes4_export/redguard_trade.py`, `fence` in `redguard_actors.json`

[Taking what is owned](#owners) is stealing, and no shopkeeper buys it. Urik of the Smuggler's Den does (the user,
2026-12-25): Siona says "There's shady dealings in Maiko's basement", and he says himself that "Everyone needs smugglers".
Cyrus asks "I've come by some goods. No questions asked?"; his two answers, a first and a usual one, are ours and in
his own voice ([how](#guard-voices)). `Vendor.Fence=1` on his record makes him
[Skyrim's kind of fence](tes5_import_actors.md#fences).

His chest has the fences' gold, all five lists: Skyrim's Thieves Guild moves its fences from one list to the next through
globals, so the first alone (1000 gold) would leave him none. Beside it lie 12 lockpicks, what two of their `TGLockpicks`
hold. The shops' menus are not read for him (no `services`): the haggle over the insignia looks like one, and it put
the insignia in his chest. Four of his talk's choices end in a fight; if he dies, nobody buys stolen goods.

### <a id="armor"></a>Armor Redguard never had

**Code:** `tes4_export/redguard_armor.py`, `redguard_armor.json`, `tes5_import/record_types/recipe.py`

- **An item of another game is that game's own record**, its FormID and values untouched (the user, 2026-12-25). Until then
  the iron, chainmail and scimitar were records of ours with the other game's looks and Skyrim-like numbers.
- **Oblivion's iron and chainmail** (Krisandra) are Oblivion.esm's, looked up by EditorID in its export (`run.oblivion`).
  Without Oblivion there are none, and nothing of Skyrim's takes their place (the user).
- **Skyrim's scimitar** (Krisandra, the smugglers' crates) is `Scimitar` 07A91A: damage 11, weight 10, value 5. Skyrim's
  Redguard clothes, hood and boots are at Gerrick's.
- **Skyrim's Dwarven armor** lies in the Dwarven ruins, one piece in each of five places beside a thing already there to find.
- **Recipes** are COBJ records: the forge makes Oblivion's pieces, the workbench improves them, the Watch's armor and Dram's.
  The importer writes an armor's vendor keyword only, so each of our own pieces names Skyrim's keywords for its weight,
  material and place, which the smithing and armor perks ask for. Oblivion's pieces have none, so those perks add nothing.

### <a id="additions"></a>Items Redguard never had

**Code:** `tes4_export/redguard_additions.py`, `redguard_skyrim_items.json`, `added` in `redguard_actors.json`

The user wants Redguard as a remaster, with contents of our own (2026-12-22).

- **Potion of Leaping** (`RGJumpPotion`): 5 times Skyrim's jump for 30 s (60 until 2026-12-29; the user: insanely long for so
  strong a potion; Morrowind's Standard Potion of Jump lasts 30 too), on the drinker only
  ([the runtime's hook](morrowind_runtime.md#jump-and-acrobatics)). A plain jump rises 74; the right rune's ring in
  the catacombs stands 255 above its trench (measured: top z -502, trench -758), which [ledges](#no-ledges) no longer
  carry the player up. Measured there with the trap's blades held off: 5 times
  gets him onto it (3 of 3) when Jump comes first and Forward follows; 3.5 and 4 times never do, and Forward held
  against the wall from the start wedges him under its lip at any strength.
  A leap off a rope grows the same way: the runtime scales `RGRopeLetGo`'s height. Falicia sells five; no
  container holds one (the user, 12-22: a player who comes unprepared is unprepared).
- **Potion of Slowfalling** (`RGSlowfallPotion`): the pair to it (the user, 2026-12-29). Morrowind's SlowFall
  ([the runtime's](morrowind_runtime.md#levitate-and-slowfall)) at the strength of Morrowind's Potion of Slowfalling, 10, for the
  same 30 s and price, since Morrowind prices the two alike (35); that potion lasts 15 s there. Drawn as the Potion of
  Ironskin's bottle. Falicia sells five.
- **Ring of Leaping** (`RGJumpRing`): the same 5 times while worn. Prices are Skyrim's economy (the user, 12-22): value 1500,
  about 4,650 gold at Falicia's, where Skyrim's plain emerald ring is worth 700; the potion's value is 120, by Skyrim's
  lowest Fortify Carry Weight (113). A CLOT whose `Skyrim.GroundModel` and `Skyrim.Armature` name Skyrim's emerald ring, so nothing is copied; its
  effect is the Constant twin of the potion's (`TESJumpHeight` in `_runtime_effect`). Ring and potion do not add up:
  the runtime takes the stronger. Falicia needs the `clothing` service, or the barter menu hides jewelry.
- **Mortar and Pestle** (`RGMortarAndPestle`): an APPA, so the runtime's
  [apparatus](tes_runtime_alchemy.md#alchemy-apparatus) opens Skyrim's alchemy menu from the inventory. Quality 50 is
  Morrowind's 1.0, which leaves Skyrim's potion strength alone. Skyrim has no item mesh for it, only
  `AnimObjectMortar` and `AnimObjectPestle`, drawn in one space; the export joins them, with their color and normal maps (without the normal map the dark
  iron has no shine). Falicia and Gerrick sell it; a keeper needs the `apparatus` service, or the barter menu hides it.

### <a id="reagents"></a>Reagents and alchemy

**Code:** `tes4_export/redguard_ingredients.json`, `redguard_items._reagent_lines`, `TMRgState.Give`

Spider's Milk, Hist Sap, aloe and the canah feather are INGR records with four of Skyrim's own alchemy effects
(`Effect[i].EFID=Skyrim:<MGEF>`), so Skyrim's ingredients combine with them. Redguard gives them no effects: these are
ours (the user, 2026-12-22), with the magnitudes most of Skyrim's ingredients use. Ectoplasm is Skyrim's own item, for the
scripts too, and the two placed ones are drawn with its mesh.

- **The door to Vile's realm** (`NC_VILED`) takes three mixes in order: Orc's Blood, Hist Sap, Ectoplasm. A mix is its own item
  (20, 22, 24, 26) and stays a potion. Redguard never uses a bottle up, but an alchemy table does, and a picked-up bottle
  does not come back. Falicia sells one each of Hist Sap, Spider's Milk and Ectoplasm per restock.
- **Orc's Blood** (19 and 20) is never sold (the user), so it is no ingredient and can't be dropped or sold:
  `TMRgState.Give` puts it in the quest's alias `Kept`, a quest object (`KeptItemAlias` in the export).
- **Skyrim's ingredients** beside them: wheat, honeycomb, mudcrab chitin (Gerrick, town crates) and hawk beaks (Falicia).

- **The things N'Gasta mixes with** stand in two places under one script each. Those in his tower are what the three mixes are
  made at, so they stay activators that give nothing. The five in the Mages Guild only had Cyrus say what they are; each is
  now the ingredient itself, and Falicia sells all eight (the user, 2026-12-26). Alchemy can't replace the mixing: Skyrim
  never tells a script which ingredients went into a potion.
- `placed` holds the seven that are ours (Daedra Heart is Skyrim's), with values of like things of Skyrim's: void salts
  for the unicorn's horn, vampire dust for the lich dust, an elf's ear for the spriggan's.
- **Every effect of ours is on two or more ingredients of the island** (the user), which `test_every_effect_can_be_matched`
  counts. Before them, 12 effects had no partner here, five of them on our own four reagents.

### <a id="armory"></a>The palace's arms

**Code:** `tes4_export/redguard_armory.py`, `redguard_armory.json`

The palace armory's 6 halberds, 4 spears and 5 shields were scenery (the user, 2026-12-26). They are Richton's, so taking
one is stealing; Krisandra sells one of each. Skyrim has neither spears nor halberds: a halberd is swung as a battleaxe
(Steel Battleaxe's figures) and a spear as a greatsword (Steel Greatsword's). The shield has the Iron Shield's.

- **Frames.** Redguard stands the shafts upright, the halberd's head turned 31 degrees about its shaft. `held_frame` puts the
  grip at the origin, the shaft on +Y and the edge at -X, as Skyrim's own axes have it; the reference is turned back by as
  much, so nothing moves on the wall. The meshes stage turns a two-handed weapon half around (`SHEATHED`), which the written
  mesh allows for.
- **The shield** has two meshes: `items/ar_sheld` as it hung, for the world, and one on the arm in Oblivion's worn frame
  (`worn_frame`), measured on Oblivion's own shields: the forearm on X from 0 to 15, fingers at 24, the back leaning
  7.4 degrees away from it.

### <a id="stations"></a>Crafting stations

**Code:** `tes4_export/redguard_stations.py`, `redguard_stations.json`

Skyrim's crafting furniture, placed by an offset from a model already in the place (the user, 2026-12-22): an anvil instead
of the palace armory's, one in the street by the Silversmith's workshop door, and a spit with a fire in the lighthouse's dead
ring of stones. An anvil opens the forge's list, so the palace forge stays scenery. Since 2026-12-25 there are also:

| Place | Stations |
|---|---|
| The silversmith's street | armor workbench, grindstone, tanning rack |
| The palace armory | armor workbench, grindstone |
| The Imperials' dig camp, outside the Dwarven ruins | smelter |
| The Mage's Guild | enchanting table |
| Saban and Coyle's Yokudan camp | a second campfire with a spit |

- **The place and the player's pose must both fit** (the user), or the station goes. An anvil by the smith's bed was refused.
- A station's reference is where the player stands, so its height is the floor's; an anvil is 68 units ahead, a pot 42.
- **Dropped, a smelter in the Dwarven ruins:** Skyrim's is a clay kiln with a coal heap, too large and out of place by the furnace.
- **Dropped, tavern hearth:** a pot within reach hangs where the flame starts (z 92 to 96), so the flame burns through it.
- **Dropped, palace grill:** Skyrim's cooking pose stirs a pot 42 ahead at waist height. The grill's large pan is too tall and
  its near edge about 35 units past the ladle, so he stirred the bare grate; a stool would mend only the height.
- Pieces moved by the console on an instance lie: hanging pots drop from their chains. Judge them placed by the plugin.

### <a id="furniture"></a>Chairs and beds

**Code:** `tes4_export/redguard_furniture.py`, `redguard_furniture.json`

Redguard's chairs and beds are scenery. Each upright one (55 references, 10 kinds) stands on a FURN: its mesh is the
model with its user's floor at zero and Oblivion's entry markers, so the import and the mesh stage treat it as they
treat Oblivion's furniture. The reference moves by the same height, so nothing moves on screen.

- `at` and `facing` were read off each model and then checked in game, one user a model (the mages' two
  share a seat; one was tried). A sleeper's
  `facing` runs from head to feet. The palace bunks lie head to the south wall, their footlockers to the north.
- `lowered` brings a seat down where Redguard's is higher than a Skyrim sitter's hips (7 units on the tavern's and the
  camp's chairs, 9 on the mages'); the back stays.
- **Look at sleep with an NPC.** The player never lies down. `DefaultSleepAnytimeNoLockNoWarn` (0010F6A0) on an actor
  placed near the bed does it; `activate` on furniture from the console does nothing for an NPC.
- **Owners** are by cell and, where a cell has beds of several people, by the spot. One of Brennan's two beds is free,
  for Cyrus. The jail's bunks are nobody's.

Still scenery, on purpose: chairs lying on their sides; `HT_CHAIR`, the harbor tower's lookout seat, 208 units up a
ladder; `NCBENCH`, the necropolis's slabs, 64 units high; `T_BENCH`, the temple's altar, which a script uses; `CV_TELE`,
the Dwarven teleporter's seats, also a script's.

### <a id="clutter"></a>Silverware, bottles and mugs to pick up

**Code:** `tes4_export/redguard_clutter.py`, `redguard_clutter.json`

Redguard's small things are scenery. Eight models are MISC now (the user, 2026-12-23): six pieces of silver, the
wine bottle and the mug. The two big lidded baskets are [containers](#containers-loot) (the user, 2026-12-25). Values and weights are Skyrim's own for the same thing: bowl, goblet and plate 5,
candlestick 25, jars 10 (its silver jug), and 1 for an empty wine bottle and a tankard.

- Each has a mesh of its own under `items/`, since the mesh stage gives physics by path: the scripted baskets and mugs
  that stay scenery would fall too.
- **The four pieces the visual overhaul draws with Skyrim's silver** are larger and can't be scaled, so the plugin
  makes room for both: their origin is at the foot in the middle, as Skyrim's is, each comes to rest where Redguard's
  rested (`standing`), and the crowded shelves of the silver shop are spaced out (`moved`).
- [Owners](#owners) go by the place, as the containers' do.
- The breakable bottles keep their script (they shatter when hit) and can be taken as well.
- **Later the same day: the last loose glass.** N'Gasta's beakers and jars, the mages' two, the Red Cave's three bottles and
  the kitchen's pot are MISC at Skyrim's prices (1 for empty glass, 8 for its cast iron pot). Their bottles carry plain names:
  the reagents N'Gasta asks for are other items. The cave's five unscripted potions are the real ones (`is`).
- **Gerrick's two compasses and two shovels are the items he sells** (the user, 2026-12-26), so a stolen shovel
  opens the treasure as a bought one does, and he owns them. Until then they were scenery Cyrus commented on: the fear was a
  second "Shovel" that opens nothing. The words he said are the items' own, which the inventory's Examine view still says. His bins
  of torches, aloe and feathers, the Dwarven artifacts and the books stay as Redguard has them (the user).
- **Everything else that Skyrim lets one carry** (the user, 2026-12-26): quills, skulls, rolled maps, frying pans, two pots
  and the crystal balls, with the value and weight of Skyrim's own where it has one. The guild's ball had one comment as its
  script (`silent`), so the script goes. Two skulls in N'Gasta's tower keep theirs: they blow up (`NCEXPLA`, `NCEXPLB`).
- **The small basket (`avk_bskt`) is scenery**, as Redguard has it (the user, 2026-12-28): the only one placed holds the
  charmer's snake. It was a MISC from 2026-12-23: the snake's solid body pushed it 29 units aside as the market loaded, and once
  `hung` it could still be stolen from round the snake.
- **What hangs or leans** (`hung`, and the palace's arms) carries Don't Havok Settle, or it falls as the cell loads: nothing solid
  holds a pan on its hook, a skull on a post or a halberd in its rack. The flag alone is not enough: in game (2026-12-26) the pans
  and the halberds dropped once the player stood within about 80 units, untouched. So each also has `TES4_HoldOnLoad`, as
  Morrowind's [lanterns](asset_convert_armor.md#morrowind-held-lights) do: it stays until hit, grabbed or taken.

### <a id="taken"></a>Loose potions, gold and torches

**Code:** `_take` in `tes4_export/redguard_clutter.py`, `taken` in `redguard_clutter.json`

Six scripts did nothing but hand Cyrus the thing they stood on and hide it. Their 235 references are items of the engine's now,
with no script (the user, 2026-12-28); the scripts are not translated.

| Script | Placed | Now |
|---|---|---|
| `XHEALTH`, `XSTRENTH`, `XIRONSK` | 116, 18, 9 | the potion itself (`RGItem04`, `67`, `03`) |
| `XTORCHP` | 14 | Skyrim's `Torch01`. Redguard's upright model lay on its side; Skyrim's lies along its Y axis, so it is turned about Z alone (`laid`: how far it moves along itself and up) |
| `XGOLD05`, `XMONEY` | 45, 33 | one FLOR, `RGCoinPurse`: Skyrim's medium purse, whose list gives 2, 4 ... 16 gold as the scripts' `(QuickRnd(7) + 1) * 2` did |

Gold is no `Gold001` reference: that shows one coin whatever its count, and cannot roll. The purse's mesh must be Skyrim's:
taking it is the engine's harvest, which switches a `NiSwitchNode` in the mesh to its empty side. Nobody owns these, as Redguard
hands them to Cyrus. The potions and torches are held as what is [hung](#clutter) is, by Don't Havok Settle and `TES4_HoldOnLoad`: with the flag alone a
torch in the goblin caverns (`0189221B`) rolled 405 units down a slope as the cell loaded, all AI off (2026-12-28).
`HEADGOLD` (appears on a flag, writes the log) and `RNDGOLD5` (appears by chance) keep their scripts.

### <a id="remains"></a>What the dead carry

**Code:** `tes4_export/redguard_remains.py`

Redguard has no looting. 31 fighters' scripts wait, once their actor is dead, for Cyrus to use the body, and hand him gold or a potion by a
roll of 0 to 15. Skyrim opens the body, so until 2026-12-28 the player got both: the body, and then gold from nowhere. The search is
cut out of the script before it is translated, and what it gave is in the actor's inventory (`carried`): a leveled list with one entry
for each number of the roll, `RGRemains<script>`.

- **Found by its shape:** in a script that asks `isDead`, an `if` around nothing but an `ACTIVATE` with an `AddItem` in it. Vandar and
  Urik ask it too and give things, but alive, in talk.
- **The six island thugs** gave the map of Stros M'Kai to a Cyrus without one, and the roll only to one who had it. Each carries both.
- **The ogre and the skeletons** (`carries`) hold Redguard's loot beside their template's: a list of their own replaces the
  template's, so its items are named again, Oblivion's ogre's teeth and treasure roll, and Skyrim's skeletons' weapon lists and
  draugr loot. The skeletons had been unarmed since 2026-12-25: an outfit of their own (their bones) drops the template's items too. Goblins do
  not: their weapons are in the inventory of Oblivion's goblins, which a list of their own would replace.
- **A skeleton rises again only once searched**, so of its search the use stays, setting that variable and giving nothing.
- **Town guards** (`GUARD01`, `GUARD02`) never reached theirs since Redguard's law went: it follows a fight their script no longer starts.

### <a id="carry-limits"></a>No limit to what he carries

**Code:** `Translator._carry_limit` in `tes4_export/redguard_papyrus.py`; `_fill_piles` in `tes4_export/redguard_clutter.py`,
`redguard_engine/RGTreasurePile.psc`

Redguard's purse holds 500 gold and its belt 100 of a potion. Whatever gives one asks first, and past that Cyrus only says "I'd like to, but
I don't think I can carry anymore gold." In Skyrim's economy that made most loose gold unusable early on (the user, 2026-12-26).

- The limit is told from a price by what follows it: a side of the `if` that says one of `REFUSALS` before it branches. The count then
  always goes the other way: the ogre's (until [he carried it](#remains)) and `HEADGOLD`'s 300, refused from 201 up. The loose gold and
  potions, and what guards, goblins and skeletons hold, are the engine's since 2026-12-28 ([loose](#taken), [carried](#remains)).
- The six heaps in the catacombs (`CT_GOLD`) filled the purse up to 500, again and again, so without the limit they would take
  gold away or never run out. Each gives 1000 once and is scenery from then on.

### <a id="blows"></a>What a blow does

Every object has the 128 `attr_*` bytes of its scene's RAAT, and four of them decide what a weapon does to it:
`attr_health` (3), `attr_combat` (14), `attr_hit_sound` (86) and `attr_v_weapon` (102), the ITEM.INI number of the one
weapon that hurts it. The soup engine applies them in `OnHit`. Skyrim sends that event for an object only when its base
has destruction data: without it neither the ogre's axe nor Cyrus's sword reached a column's script (2026-12-23), and
every ore vein of Skyrim.esm, whose script counts pickaxe blows by `OnHit`, has a DEST of health 100 with one stage
flagged cap damage and ignore external damage. The props that break get the same (`TELLS_BLOWS`), on an activator of their own.
Even so Skyrim reports a creature's blows on actors alone (the ogre's 395 hits on Cyrus among the columns, none on one):
a prop with `attr_v_weapon` listens for its wielder's `HitFrame` instead (`Striker`), and breaks when it stands within
that weapon's reach (`fCombatDistance` x its reach, and half the prop's width) and `fCombatHitConeAngle`.

- **A prop with health breaks.** 18 have health 1 and combat 1 and a script that asks `isDead`: the wine bottles, the
  candles and the first piece of each of the ogre's three columns. The attachment gives them `Breaks`; one blow plays the hit
  sound and `isDead` answers 1 from then on.
- **The rule is the original's** (RGFX.EXE, the hit code before 0x7630b): a blow counts when the victim's attribute 102
  is 0 or equals the attacker's attribute 23, the item in his hand. `chargeWeapon(1)` (0x4a399) gives item 75
  (`fireswor.3D`), takes the sabre and selects 75; the same hit code calls `chargeWeapon(0)` after a blow with it, so
  one heating is one blow. `collidePlayerWeapon` (0x4b452) needs the weapon drawn and within the radius.
- **Only one weapon hurts these six:** the ogre and his columns (77, his own axe), the soul gem's dragon and the
  Dwarven giant (75, the sabre heated in the brazier; the giant's script then sets 1, the plain sabre). The actors are
  made invulnerable to Skyrim's damage (a flag of the base, so they share it with nobody: while the giants, `DRBOT02`,
  stood on the other automatons' base, the ones on the island's steam works could not be killed either, 2026-12-24),
  and a blow of the right weapon (or by the one who wields it: the ogre's `attr_weapon` is 77, though in Skyrim he strikes
  with his arms) takes 10 of their Redguard health, the sabre's
  damage there (the dragon's 40: four blows, as UESP counts). `setHealth(0)` still kills them, which is how the falling
  ceiling kills the ogre.

### <a id="inn"></a>The Draggin' Tale's rooms

**Code:** `tes4_export/redguard_inn.py`, `redguard_inn.json`, `redguard_inn_lines.json`,
`redguard_engine/RGRentedBed.psc`

Redguard has one inn and it has no bed. Its gallery is bare, so two rooms stand there: partitions in the tavern's own
stone, timber and plaster, the lighthouse's door made to fit, and Redguard's bed, table, chair and candles. They are
references of their own, not a changed tavern mesh, so they are the same with and without the visual overhaul.

- Dreekius rents the far room as Skyrim's innkeepers do: 10 gold for a day. The result script takes the gold, sets
  `RGRoomUntil` and gives the player the bed; `RGRentedBed` on the bed gives it back when the day is over.
- The other bed is Tobias's.
- The gallery's upper walls (from z 352) stand in to x 575 and y 272, over the recess the beds and tables use. A candle
  beyond that is inside the ledge.
- The rent ends at `GameDaysPassed + 1 + GameHour / 24`: converted scripts read `GameDaysPassed` as whole days, as
  Oblivion did, so without the hour the room was lost at midnight.
- The three lines are generated in Dreekius's voice and ship in the [guard voices](#guard-voices) pack.
- After a change to the partitions, the mesh and collision caches must be scanned again before the import, or the
  navmesh runs through the walls (measured 2026-12-22).

### <a id="containers-loot"></a>Crates and barrels to search

**Code:** `tes4_export/redguard_containers.py`, `redguard_loot.json`

Redguard has no containers: its crates, barrels, casks, big baskets and loose chests are scenery, and its few chests are scripts.
Each scenery one stands on a CONT of the same model, with any script it carries (until 2026-12-26 a scripted one stayed
scenery: the crate and barrels by Gerrick's counter, whose script only has him complain when Cyrus climbs on them). Not
those the player uses by name, breaks (the powder kegs a torch sets off) or a script moves. It holds one roll of
its place's goods (town, smugglers, palace, dwemer, tombs) and does not refill. **One container, one kind of goods**
(the user, 12-22): several potatoes, or bottles, or a set of odds and ends such as tankards and plates, never a mix.
A line of `goods` is one kind, for the container `kinds` that carry it, with the amounts it comes in; a line with several
items is a set, given whole by a Use All list. `none` is the percent left empty. Quest items are never in them (scripts test
`HaveItem == 1`), and gold is 3 to 5 at a time, as Redguard's pickups stop near 500. The scripted chests are below.

### <a id="owners"></a>Whose it is

**Code:** `tes4_export/redguard_owners.py`, `redguard_owners.json`

Redguard has no ownership. One table gives the beds, the containers and the small things their owners (the user, 2026-12-25:
the town's containers belong to someone), by the cell and, where a cell holds several people's things, by the spot.

- **Indoors** it is whoever lives or trades there: Krisand's two houses, Gerrick, Dreekius, Rollo, Prnell's harbor tower,
  Favis's bell tower, Erasmo's observatory, Urik's den, Brennan's ship. The palace and its grounds are Richton's, the
  hideout Basil's.
- **In the streets** what stands at a door is that house's, and the baskets beside Avik are Avik's. The rest of the
  docks and the market is `RGActors`', the faction [every person of the island is in](#one-faction): no name to it, but
  taking it is stealing. The import marks every faction as one that can own.
- **Nobody's:** the catacombs, the Necromancer's isle and tower, and the chests far from town.
- **Scripted chests** are owned only where they hold loot (`roll`). The Silver Boat's and Rollo's hold what a quest sends
  Cyrus for, and Skyrim would mark it stolen.

### <a id="scripted-chests"></a>Scripted chests

**Code:** `tes4_export/redguard_chests.py`, `chests` and `inside` in `redguard_loot.json`,
`redguard_engine/RGStoryChest.psc`

Redguard builds a chest of a body (`rr_chest`), a lid its script turns (`rr_chlid`), and what is inside lying loose.
Each is one container now: the body's reference stands on a CONT whose mesh (`lidded_nif`) carries the lid on a hinge
with Open and Close groups, authored as Morrowind authors an animated object (keyframes, text keys, and an `x<model>.kf`
beside it), which the Morrowind mesh path turns into Skyrim's sequences. The lid, the gold pile, the items inside, their
scripts and any base nothing else uses are gone.

| Script | Chests | Now |
|---|---|---|
| `CHESTTOP` | 4 | its 50 gold, two gold bars and one kind of jewel (the `jewels` roll) (Redguard refused it above 450 gold; a container just keeps it) |
| `XCHEST` ("It's locked.") | 10 | key lock, Requires Key. No key in Redguard opens one: its keys (KEYM) are for doors |
| `MG_CHEST` | 3 | empty; Cyrus still says somebody has been through the place |
| `SILVERC1` ("Nothing.") | 1 | empty |
| `SILVERC2` | 1 | the Silver Boat |
| `ROLLOCH` | 1 | `RGStoryChest`: opens only while flag 334 is 1 (Rollo is out), holding locket 82, or 48 once flag 95 is set |

The Flask's chest (`FLASKCH`) stays a script: it rises out of the ground when its flags are met, and taking the Flask
writes the log and shows the text. New Redguard scripts are named `RG...`, not `TMRg...`.

### <a id="use-items"></a>Use items

An item with its own use script (ITEM.INI `use_script` other than `INOUSE`)
is a potion. Most carry, as their one effect, `TMRgUseItem` (`Effect[0].Papyrus.*`,
written by the import as its own scripted MGEF). Drinking it gives the item
back and places a shell activator carrying the converted use script beside
the player; that script decides whether the item is used up (`DropItem`), as
Redguard's did. The program is taken from ISLAND first, else the first scene
that has it.

Redguard's use scripts IHEALTH, IIRONSK and ISTRENTH only change Cyrus's health, armor or strength, so those
three items carry Skyrim's own effect (`redguard_attach.STANDARD_USES`): the Health Potion restores 15 (IHEALTH:
+15 of 100), the Potion of Ironskin is Shield 50 (ArmorFFSelf0) and the Strength Potion Fortify Blade 100
(AlchFortifyOneHanded), each for 89 s (the script sets COMMON's countdown to 90, one step per 12 ticks, holding armor
50 or strength 100). Measured 2026-12-16: a Health Potion took health from 45.96 to 61.14 at once.

### <a id="screen-pictures"></a>Screen pictures

**Code:** `tes4_export/redguard_pictures.py` (TamrielMerge's BuildPictures,
ReadGxa).

`ViewGXA` draws a .GXA image over the game (the observatory telescope's star
maps, the mages' mirror). A .GXA is GXlib's chunks: `BPAL` a 6-bit VGA
palette, `BBMP` frames with an 18-byte header (width at 2, height at 4) then
8-bit pixels; the first frame is the picture. Each becomes a DDS under
`textures\menus\rg\pictures\` and a note (`RGPictures`, by the scripts'
picture number) whose page is the image; `TMRgState.ShowPicture` places it
and opens it. TamrielMerge's timed overlay menu (`rgpicture.swf`) is not
built, so the page always opens (`PicturePaths` stays empty).

The moving objects a script takes about carry `ScriptMoved=1` in the export, so the import and the mesh stage give their
statics and activators a body that follows ([MSTT](asset_convert_collision.md#script-moved-stat-mstt)).

### <a id="relighting"></a>Relighting: flames, lamps, interiors, sky

**Code:** `tes4_export/redguard_lighting.py`, `tes5_import/record_types/weather_template.py`

Scenes in `RELIT` (the tavern and the island, the sample the look is judged on) keep Redguard's positions and
colors but take Skyrim's effects. Every other scene keeps the plain conversion above.

- **Flames:** Redguard draws every fire as an MPSF sprite (352/0 torch and lamp, 352/1 candle, 494/0 the tavern
  hearth, 72/0 a pyre). A sprite is half a unit per pixel and centered on its position: the island torch's 89-pixel
  flame then starts at the torch's tip, and a candle's 26 pixels on its wick. The hearth's is a unit per pixel,
  which stands its foot in the logs. Each becomes Skyrim's flame alone: `effects\flame.nif` is FXfireWithEmbers01_lite
  without its bed of coals (`bare_flame`), as Redguard's fires stand on wood, coals and bowls of their own. Until
  2026-12-27 the whole effect was placed, and a black disc of coals lay over every torch and brazier.
  The lite flame is thin, so the hearth (494/0) burns with three along its logs, as wide as its 95-pixel sprite.
  The harbor's great bowl (72/0) burns with four flames over its whole coal bed: its sprite, 61 units tall in a bowl 380
  wide, was far too small (the user).
  A candle (CANDTOP1) with no sprite burns when a light stands within 64 units.
- **A candle's flame is a node of its own mesh.** `write_lit_candles` writes `candtop1_lit.nif` beside each `candtop1.nif`
  (Redguard's and the overhaul's): the same mesh with `AddOnNode49`, where Skyrim burns `MPSCandleFlame01`, on its wick.
  The plain mesh stays for candles that are out (Gerrick's wares, the catacombs). Until 2026-12-26 Skyrim's
  `TESTCandleFlame01` was placed on the wick: that model is a whole candle, 17 units tall, with the flame on top.
- **Lamps:** 197 of ISLAND's 519 MPSL lights are repeated entries; each is placed once. The adding part's hue is
  lifted toward white, because a channel at 0 turns Skyrim's textures one flat color. Radius is a third of
  Redguard's range outdoors, half indoors. `TORCH` objects (kind 4) give an intensity and a radius and get a flickering light.
- **Interiors:** the image space of Skyrim's Bannered Mare, and six ambient directions in its hues, brighter.

#### <a id="skies"></a>Skies: a tropical desert island

**Code:** `tes4_export/redguard_weather.py`

Redguard has no changing weather: WORLD.INI gives each map one fixed sky, and maps 1, 28 and 27 are the same
ISLAND scene by day, at sunset and at night. Those three set the palettes (bright blue, blue with coral clouds,
navy); the weathers are designed for a hot, dry coast and picked by the climate: fair 40, trade-wind cumulus 30,
dust haze 12, shower 10, thunderstorm 8. Each stands on one of Skyrim's coastal or rain weathers. A first try,
SkyrimClear recolored with the averages of the sky images, showed no clouds: its wisps are thin and ended up
nearly the color of the sky (170,200,242 on 98,146,200). The dry weathers keep SkyrimClear's color grading:
the coastal one's washed the sunset orange and the dust olive. Dust stands on the clear coastal sky, since
SkyrimFogCO's cloud layers read as brown storm clouds, and cumulus on SkyrimCloudy, whose clouds are whiter
and more broken than SkyrimCloudyCO's. Every night takes SkyrimClear's daytime image space: the night ones tint by
0.77 to 0.80 and turned the harbor's lamps gray.

<a id="night-map"></a>**The night and sunset maps move the clock** (`TMRgState.MapHour`, 2026-12-23). Flag 0 is the map
Cyrus is on; six scripts write it: the Jail's outer door 27 (night), Iszara's journal, Saban's ferry and the gremlin
scene 28 (sunset), Vile's kid 1. The three maps are one worldspace here, so Cyrus left the Jail at whatever hour it
was. Now the write moves GameHour on to 20:30 or 18:15, the default climate's night and mid-dusk, unless it is already
that part of the day. The clock then runs on: Redguard's night lasts until a script loads another map.

### <a id="script-lights"></a>Script lights

A script that calls `Light(radius, intensity)` with constants on an object
without a light of its own (fireflies, the observatory's consoles, the
laser) gets one, as TamrielMerge places it: off at the object
(initially disabled, persistent, its `MyLight`), color FFD090, the first
call's radius (64 to 2048), fade |intensity|/56 (0.25 to 2.5), flickering
when the script calls `LightFlicker`. `Light()` enables it, `LightOff`
disables it. A negative intensity only darkens and gets none.

### <a id="movement"></a>Movement: ropes

**Code:** `tes4_export/redguard_movement.py` (ropes: TamrielMerge's
RgEngine.cs), engine `TMRgMove` (quest `RGMovement`, also `RGScripts`'
`Mover`) and `TMRgRope`, LegacyRuntime's Redguard part
(`tes_runtime/legacy/redguard_rope.cpp`); `tools/live/attack_button.py` presses
keys for testing.

Redguard's Cyrus swung on ropes; Skyrim's player can't, so that is played by
script and the runtime, with [clips of our own](#rope-animation).

<a id="no-ledges"></a>**Ledges are not climbed** (removed 2026-12-18, the
user's decision). Redguard's Cyrus caught any ledge he jumped at and pulled
himself up; the conversion carried the player up by script onto markers at
every model edge with ground 72-240 below (9,297 of them), with no animation.
Where a ledge is the only way on, a player uses a climbing mod such as
SkyParkour; the conversion recommends one and adds no climbing of its own.
Known place: the right door's rune ring (255 above its trench), which the
[Potion of Leaping](#additions) clears. The floor past the catacombs' door B is
level (z -496 from the Great Hall to the rope room; walked 2026-12-22): the
"210 step" once listed here was not there.

Each rope (MPRP) is its link model stacked downwards from its top (at most
200 links), a static without collision (`<palette>
ope_<link>_<links>.nif`
with an empty RootCollisionNode): Cyrus passes through a rope and takes hold
of it. A rope nothing hangs from (27 of 29) is an activator (`TMRgRope`,
`RopeLength`) that adds itself to `TMRgMove`'s list while its cell is attached
(OnCellAttach/OnLoad, out on OnCellDetach/OnUnload); a loaded save sends
neither, so `TMRgMove` also gathers the ropes of the player's cell whenever it
changes (SKSE `Cell.GetNthRef`, activators; rg-74). Every listed rope is
tested, never only the nearest: a rope's origin is its top, so under the
catacombs' rope 1 (top z 726) rope 2's top (z 232) was nearer and rope 1 was
never tried (rg-73). Each rope's top and length are read once, when listed:
reading them at every check cost native calls per rope that outlasted a
jump's 1 s catch window (rg-97).
Activate within 80 of a rope's
line, between its top and end, or a jump whose path carries the hands that
near, takes hold; the jump's path is checked between two 0.1 s polls, so a
fast fall past a rope is not missed. Activate again lets go; Jump leaps off.
UESP (Redguard:First Time Players): "To start swinging, alternate pressing the
left and right arrow keys. The more you swing, the farther you can jump. ...
The up and down arrow keys move you up and down the rope".

The runtime part (mod events `RGRopeGrab` "x|y|z|length", `RGRopeLetGo` with
the leap's height) makes the rope a pendulum under Skyrim's gravity. Each
physics step (the flight hooks on bhkCharacterStateInAir and OnGround) the
player's controller gets the velocity that brings the hands to the hold point,
so collision stays Skyrim's. Forward and back climb, alternating strafe
presses pump, and the swing turns toward the player's facing. A player
collision holds 16 units short of the point stops the swing where it hit; one
moved 400 off (a script) is let go, and `TMRgMove`'s 2 s update then
drops its own hold by the same 400 (it used the rope's length, so a player
moved 468 off rope 1 stayed "held" there and his next Jump let go of nothing,
rg-165). A load drops the runtime's hold (`RevertRopes`), so `TMRgMove` lets go
when the Loading Menu closes: a save taken on a rope loaded with it held only
in Papyrus. Letting go keeps the swing's velocity. A leap adds Skyrim's
jump take-off, sqrt(2 g h) upward with h = `fJumpHeightMin` times the player's
scale, as bhkCharacterStateJumping (`0xf022b0`) adds it to the velocity and
the JumpUp handler sets h. Measured in RGCATACOMB: pumped on rope 6 at 203
below its top, a leap at 0.62 rad and 345 units/s caught rope 7, 487 below
its top. Redguard's rope constants are not in its data, so these are ours:
hands 120 above the feet, climbing 100 units/s, 0.5 rad/s per pump, widest
swing 1.4 rad, loss 0.1 per second, turning 1.5 rad/s, shortest hold 40.

<a id="rope-reach"></a>**How near is near enough.** The hands take a rope they pass within 100 of its line (`kReach`), and
up to 24 past its end (`kEndReach`). They close on it while it comes nearer and take hold at 24, or where it is
nearest. The ropes to leap between stand 483 to 638 apart, so a leap from a still rope never arrives: the reach forgives
a leap's timing, not the lack of a swing (the user, 2026-12-20: looser than Redguard's, not too loose). A fall of 100 or
more catches the ropes it passes within 50 (`kFallReach`): who only falls aims at nothing. With the leap's 100, Cyrus
stepping off the middle walk onto the scarab's pincers, 67 to 100 beside a chain, hung on the chain instead (2026-12-25). A body the swing pushes against a wall stops there and loses the swing: in the palace's
chimney he must hang between 180 and 210, or his head meets the lintel over the opening.

<a id="rope-gather"></a>**Which ropes and bouncing objects are near.** `GatherRopes` goes through a cell's activators when Cyrus comes
into it and again when a loading screen closes, as a loaded save clears the runtime's list; every door and teleporter
shows one. Until 2026-12-25 each gather began by forgetting all it knew. For the second or so it took, he fell past
the rope under the caverns' hole (r293) and through the mushroom in room Q (r294, 4 of 5 entries by the teleporter). Two gathers also ran at
once: the first one's end forgot what the second had not named yet. A gather of the same place now forgets nothing before
it ends, and only the end of the last one running counts (`g_naming`). One in another place still begins with an empty list:
interiors share their coordinates.

<a id="rope-let-go"></a>Letting go must send the controller into the air.
bhkCharacterStateInAir (1.6.1170 `0xf01f40`) lands a body that has been
airborne a while without falling (fall distance `0xe9eec0` = fall start minus
z): it wants OnGround and sets `+0x31e`, which makes OnGround skip its no-ground
ray (`0xf025a0`) until the body moves away. The rope sets the fall start each
step, so at a swing's slow points the engine landed the player in mid-air, and
let go there, the player hovered in OnGround, sinking 11 units/s with no
sideways speed. The let-go clears `+0x31e` and wants InAir (`+0x21c` = 2), as
OnGround's no-ground ray does (`0xf027e6`). In the air, Skyrim's air step pulls
the horizontal velocity to the movement input (calculateMovement, `0xf3d670`,
gain from `+0x230`); Skyrim's own jump momentum comes from the animation. So
the swing's horizontal velocity is given again each step until the landing, while it is faster than Skyrim's own air movement: from a still rope, a jump with Forward held carries the player forward as Skyrim's air step does (UESP: at the top of the cell's rope "hold the up arrow key and jump into the hallway"; given the swing's 0, Cyrus dropped back down the hole, rg-63). A jump at a rope is caught at the top of its rise (Skyrim's `fJumpHeightMin`) when it starts, as the 0.1 s checks after it missed the top at test speed (rg-50).
These fields are the same on AE 1.6.1170 and 1.7.104, SE 1.5.97 and VR 1.4.15.
The opening scene (START) gets no ropes.
A rope held through a door is waited for: `TMRgMove` names the ropes in rounds, and a hold is only judged gone once a
round begun after the door has ended (`g_begun`, `g_named`); the end of a round begun before it used to drop him. At most 6 seconds, counted no faster than the wall clock, by which
Papyrus runs: a test game at 20 times normal speed let him fall into the Goblin Caverns after 0.3 s (2026-12-25).
A search under way (a hop, a drop) ends where the player is moved (`TrackFall`): the 10,744 units from the island's door to the
Caverns counted as one step of flight, crossed a rope outside, and he fell past the one under the hole (2026-12-25).

<a id="edge-touch"></a>**A brushed edge ends no flight.** A jump looks for a rope within 100, a plain fall within 50. The first
step on the ground used to end the jump's search. The Dwarven Ruins' ledge has a curb 55 high that a plain jump just clears or just
brushes: he stood on it for 0.05 to 0.2 s, then passed the rope 52 to its side and fell 800 (r295, about one run in four, 2026-12-25).
A flight is over after half a second on the ground in all (`kTakeOff`). Slowed by the curb he also stopped 10 short of the rope, and
the catch waits until he comes no nearer: creeping on by less than a unit a step he fell 700 beside it. Hands that sink four times faster than
they move across (`kPlunge`) take hold at once.

<a id="rope-prompt"></a>**Key hints.** Swinging took guessing, and a rope has no collision, so Skyrim's own activate prompt never names it.
`redguard_rope_prompt.cpp` shows "Grab rope" to a player who stands where Activate would take hold, and on the rope how to
swing, climb, leap off and let go (the user's choice, 2026-12-26: hints, not keys of our own in the MCM, since a rope is
worked by Skyrim's movement, Jump and Activate controls, which Skyrim already lets the player rebind).

- **The keys are the bound ones**, read from the ControlMap's gameplay context for the device used last: keyboard, then
  mouse, or gamepad. A control bound to nothing we can name (VR's hand controllers) shows its own name.
- **The device** comes from `JumpHandler::CanProcess`, which PlayerControls asks about every input event.
- **The icons are Skyrim's**, imported from the player's own `startmenu.swf`, which has one for every key and button; a key
  without one gets a drawn cap. Skyrim binds only the first name of an ImportAssets tag (the others measured 0 x 0), so
  each icon has a tag of its own.
- **Activate** is read at `ActivateHandler::ProcessButton`, the slot Jump's is, and passed on to Skyrim. Told by a script's
  `OnControlDown` the grab came over 1 s late after a load. VR activates by other handlers and keeps the script's word.
- **The movie** (`tools/generators/gen_rope_prompt_swf.py`) is an overlay menu. Each physics step tells what the player can
  do; 0.5 s without one (swimming, a pause) hides it, as do a pausing menu, a loading screen and dialogue.
- **The setting** is `[Redguard] RopeHints`, "Rope Control Hints" in the MCM, on by default.
- **VR's Jump key** never leapt off a rope: its `JumpHandler::ProcessButton` is slot 6 with the value at +0x30, and slot 4,
  which was hooked, is the thumbstick. Read from VR 1.4.15's code (2026-12-26), not yet tried in VR.

<a id="rope-animation"></a>**Rope animation.** `asset_convert/havok/rope_clips_redguard.py` poses the clips on
Skyrim's skeleton (two-bone IK to a grip on the rope), `rope_graph_redguard.py` splices them into both views'
`0_master`, and `tes_runtime/legacy/redguard_rope_anim.cpp` drives them. Cyrus's own rope set (`cyrsa007.3dc`, frames
654-712 of his animation groups 79-85) plays one still frame (654) for `anim_rope_swing_forward` and `_back`; only
`anim_rope_up`, `_down` and `_grab` move, so his grip and leg positions are the reference and the swing is ours.

- **Clips.** 49 a view: hang, climb up/down, take hold and let go at 7 leans (up to 1.4 rad either way), the hang also at 3
  leg kicks. The graph blends them by `fRGRopeLean<pose>` (the swing's angle, seen from the way the player faces) and
  `fRGRopeKick` (its speed), which the runtime sets every 8 ms; a rope that was let go swings on until it is still.
- **Taking hold and letting go** (0.45 s and 0.2 s) bring one hand after the other before the body to the rope, and back;
  before, both poses were only blended, so the arms swept through the rope.
- **A pose begins on one clip.** Skyrim reads a clip from disk as a blend first wants it, and meanwhile shows the blend's
  other clips alone. At a lean of -0.012 the clip for -0.47 (weight 0.026) was shown by itself for 1 to 3 frames at every
  change of pose, a kick of up to 10 units at the shoulders. With the lean written exactly on a clip no frame jumped. So
  each pose has its own lean variable: it starts on the nearest clip, stays 0.08 s, then eases to the rope's lean in 0.2 s.
- **Where he hangs.** The rope is 17 units ahead of the feet in third person and 32 in first (`kBodyBehind`,
  `kBodyBehindFirst`, equal to each `Layout.ahead`): at 17 the first-person camera sat in the rope. The catch eases to
  that place in 0.35 s (`kSettleSeconds`), the rope to his hands with it.
- **One rope.** The world's rope was turned to the swing's angle before the player's model was moved, so it stood where he
  was a frame ago: a second rope beside the one in his hands at the fast part of a swing. It is now turned after
  `PlayerCamera::Update` (`camera_frame.cpp`), from its top through the grip as drawn that frame.
- **The grip.** The converted rope is 4 units thick. Each finger joint closes until its bone meets the rope's surface,
  and the thumb lies across the near side; the first version closed each joint by a fixed amount round a thinner rope,
  so the fist was shut in front of the rope.
- **The rope in first person.** The engine sorts the first-person model by a depth of its own, ahead of the world: with
  the hand bones measured 32 to 33 units ahead and the rope at 31.7, the rope was drawn behind the fingers until it was
  moved 11 to 16 units nearer. A copy of the rope hung under the model's parent changed nothing; one under the model
  itself (`Get3D(true)`) sorts against the fingers. So the runtime hangs a copy there while that model is shown, placed
  by the clips' own grip, and hides all but the shapes within 28 units of the hands, or the copy would show through a
  ceiling; the world's rope hides those shapes. For that `rope_model` cuts a rope into shapes of `LINKS_A_SHAPE` links, top to bottom.
- **The weapon** never stops a catch: it is put away when he takes hold, stays away while he hangs (the draw and attack
  keys do nothing) and is drawn again on landing if it was out. A sheathe only ends when the graph raises
  `weaponSheathe`, which the rope pose never does, so the weapon stayed in his fist in state 5; the runtime raises it.
  A catch in the air does not even begin one, so after 0.1 s the runtime sets the sheathing state first.

<a id="standing-on"></a>**Standing on an object** (`S_PlayerStand`, 92 scripts: plates, lifts, roofs, bridges) is over its
model's outline from above, or within 8 of it (`redguard_footprint.py` writes the convex outline as `Footprint`). Until
2026-12-23 it was its widest side plus 16, square: the Great Hall's four plates are triangles 17 apart, and the middle
of plate 02 is in plate 04's box, so stepping on 02 also pressed 04, which clears the others, and 04 never rose again.
Over the 101 objects the outline covers 29 to 83% of that square (most under half).
An object turned more than 20 degrees out of its placed pose (the scarab's legs and pincers, 90 degrees over) is tested
in that pose: the player's offset is turned back with it and lies within 8 of the outline and 32 of `Heights`
(`AtTipped`; at 32 of the outline the legs folded with him still on the walk, and back again as he fell past them). Tested as placed, Cyrus stood on the scarab's tipped legs and they never folded (2026-12-24).

Redguard looked every frame. A script that has asked looks every 0.1 s while the player is within 256 units (0.25 s
else): the Goblin Caverns' wheel turns for a Cyrus over its handle for 0.17 s, a beam 24 wide.
A plate run over also takes its flag back within that quarter second, while the scripts it tells look once a second: the
catacombs' raising bridge missed the pad before it (r220). A plate's flag stands at least 1.1 s (`HoldPress`; 30 scripts).

Whoever stands on a moving object over a floor does not stand on the floor. The palace's floor `PI_FLR` clears the
throne's flag while Cyrus stands on it, and its outline covers the round platform (`PI_PLTA`), whose top is 30 above it:
the platform rose with him, found the flag cleared and sank again (r241, 2026-12-24). An object whose script asks
`PlayerStand` has in `Above` the scripted movers placed over its outline (`_movers_over`), each with its own outline, and
answers no while one of them bears him, up to 72 off its floor (it runs a step ahead of him).

<a id="group-sync"></a>**Machines in step** (`SyncWithGroup`, 59 scripts in 22 groups; RGFX.EXE 0x9cb08, 0x9c8d0): a
member waits at a numbered point. Once every member waits, those at the group's next point go on: the search starts one
past the point let go last (the kept point's 0x80 bit throws the first look past the marks) and comes to that one last.
Started at the point itself, the parts that idle at point 1 were let go forever, and the arms, at 2, never
caught up. Ours first counted arrivals whatever their point, and let everyone go after 10 seconds, so one slow turn put the scarab's 30 parts out of step for good: its arms never pulled the last chain and the round door stayed shut.
A member that never comes (unloaded) still has to be given up on: after 300 polls, not after 30 seconds. At 26x the shell's
turn lasts 60 to 90 seconds of the scripts' clock, so the seconds ran out mid turn and one arm of the two counted.

Those let go together look at the flags in the same frame there, and each at its next poll here, up to a second apart. The
scarab's pad sets its flag 0.25 s after the release: parts that looked before it stayed, later ones went on alone, and the
middle chain's turn came before the arms had pulled it, so the round door never opened (r207, r208, 2026-12-24; the pad's
slow sound had held the flag back until then). A member's flag write now waits until every part let go with it has looked
(`AwaitGroup`, `SyncHeld`).

A lever, plate or handle outside the group writes flags its members read too (eleven scripts in DRINT, one in ISLAND), and
its write could still land between two members' looks: the scarab's chain saw the wings' lever a round before the arm did,
passed the point where it takes the arm's flag back, and that flag stood for good (r253, 2026-12-24). The export gives such
a script the flags and their group (`WatchedFlags`, `WatchedBy`); its write is handed to `TMRgState` and made as the group
is next let go (`SyncPost`, `SyncWrite`), or after three seconds by itself, where the group isn't running.

<a id="rope-held"></a>**Hanging on a rope** is the object field `rope` (61), which the scarab hall's three chains test:
the side ones fire the pad's spikes, the north one holds the round door open while he hangs on it. The runtime writes it
to the global `RGRopeHeld`, which `TMRgMove` names to it (`RGRopeTell`). On a rope he also stands on nothing: caught on
the north chain, his feet hang within the scarab's folded legs, which took him for standing there and folded out again.

<a id="arcs"></a>**Where the player stands and looks** is an angle and a half width, in 2048ths (RGFX.EXE, disassembled
2026-12-24). `PlayerArc(center, width)` (0x45378): the direction from Cyrus to the object, against the object's own
heading less `center`; 1024 is before its face (guards, levers, pipes), 0 behind, 512 its left. `PlayerFacing(angle,
width)` (0x4530a): Cyrus's heading against the object's plus `angle` (the palace chandeliers swing the way he looks).
`PlayerLooking(width)` (0x45473): he looks at the object. None tests a distance. Both were read as "left .. right" of
the object's face until then, in 64 scripts: a guard saw all of his left side and nothing far to his right, and the
scarab hall's spikes, which cross the pad, killed Cyrus 230 south of it. The object's heading is where its front points
(`Face`), not Skyrim's Z angle: that is another number once the object has rolled over, and the observatory's wheel took
one turn only.

<a id="touch"></a>**Touching an object** (`S_PlayerCollide`, `S_PlayerCollideStatic`: the traps' claws, blades and
hooks, the guild's swing door) is the player's body, 22 round, meeting the model's outline and height (`OnModel`, with the
plates' `Footprint` and `Heights`). Until 2026-12-24 it was a circle of half its widest side plus 40: the turning rings'
blades, discs of 72, killed at 112, which covers the whole floor of the third ring, and Cyrus died where he landed, 35
clear of the nearest (r222). Redguard tests the model itself: the catacombs' CTBLADE1
claws (`cc#44clw.nif`, 184 long and 2 thick) sweep at the rune platform's ring and hit a player on it, never one on
the rune's raised center 78 above, whom a distance-only test killed (rg-98).

### <a id="gremlin"></a>The gremlin

**Code:** `tes4_export/redguard_gremlin.py`, `tes5_import/record_types/race_copied.py`, `TMRgState.PushPlayer`

Archmage Jaganvir's spell makes a gremlin of Cyrus until Joto undoes it (`PushPlayer('gremlin')` in MGUILD's SCENE4,
`PopPlayer` in JAILINT's JOTO). Until 2026-12-26 it did nothing: the race it put on him was never filled in (it was meant to be
Dragonborn's Riekling, and Redguard.esm has no DLC for a master), and the case checked only the story flag.

- **The body** is Redguard's own (`GREMA001`, 34 units high) as a race copied from RedguardRace. Skyrim's player animations
  move him: a bone's scale in a race's skeleton.nif outlasts every animation (measured on the running player, 2026-12-26), so
  `SIZES` gives him his large head, short arms and long trunk on Skyrim's bones, and the race's height (.171) the rest.
- **The camera** in third person hangs on `Camera3rd [Cam3]`, unscaled: he was filmed from 111 up, 10 under that bone's 121,
  and stood below the picture. Another height for the bone in his skeleton changes nothing: every animation places it.
  `LowCamera` moves Skyrim's own `fOverShoulderPosX` and `Z` by 25 and 80 (SKSE's `UpdateThirdPerson` applies them), and back.
- **His hands in first person** are a mesh of their own on the bones of Skyrim's own bodies (`1stperson.nif`, the armature's
  `MOD4`/`MOD5`): first person has a person's skeleton whatever the race, and his body's mesh, bound to his own, tore on it. The
  race's height still shrinks that skeleton, so his fists hung 4 units from the eye and were cut open by what the game leaves out near
  it. `FullArms` gives `NPC LookNode [Look]`, which all of it hangs on and which stands at the eye, the size 1 / .171: the arms are a
  person's size and the view does not move (measured on the running game, 2026-12-26). Every load makes the skeleton anew, so
  `GremlinTick` sets it again.
- **His jump** is Cyrus's: Skyrim multiplies a jump by the jumper's height, 13 units for him, and the Jail's ledge is 64 up. His
  race carries an ability, `RGGremlinLeap`, whose jump effect (as the jump potion's) undoes it.
- **His pace** is Cyrus's too (`attr_forward_speed` 20, `attr_forward_walk` 8 for both), and Skyrim multiplies that by height as
  well: he ran 57 units a second and fell short of the Jail's ledge. The ability's second effect (`TESPace`, `SpeedMult` + 485)
  undoes it: measured in game, his speed follows `SpeedMult` exactly, and his stride looks right at 585.
- **The race is the last of the flag list** (`RGFlags`), which every save already holds: a script running in a save never
  gets a property added since, so a property for the race stayed empty in an older game (2026-12-26).
- **Hands empty.** His 29 animation groups (Cyrus has 152) hold no weapon, torch, flask or fight. What Cyrus wears and holds
  comes off and goes back on with his body; the inventory stays open.
- **Back again.** Joto's `PopPlayer` stands in the middle of his talk, of which the dialogue keeps only what it says, gives and sets: until
  2026-12-26 Cyrus left the Jail as a gremlin. `GremlinTick` gives him his body back when the talk clears flag 3 (`gremlin`).
- **Water kills him**, as UESP says of Redguard.

### <a id="scripted-casts"></a>Spells cast in scenes

**Code:** `tes4_export/redguard_casts.py`, `tes5_import/packages/scripted_casts.py`, `TMRgSoup.S_PushCast`, `S_Burst`, `TMRgState.CastBy`

Redguard shows a spell as an animation group of the caster (`PushAnimation`) and bursts of flat pictures (`FlatAnimate`). Until
2026-12-26 only N'Gasta's was carried over: Jaganvir stood with his hands on his hips while Cyrus became a gremlin.

- **Casters** (`CASTERS`): Jaganvir (group 13; his 10 is the "Silence!" on entering), Dram's two shots (10) and N'Gasta (102, on his own body). A person casts through a
  `UseMagic` package on an alias, Skyrim's own way: glowing hand, gesture, bolt and the light on whom it hits. What the script has
  the spell do waits until the package has ended, 5 seconds at most.
- **The spells** are copies of Skyrim's that are only seen (archetype Script, no magnitude, cost or hostility): Paralyze for the
  change, Courage for undoing it, Firebolt for a shot, its bolt unseen since [the script sends its own](#flask-catches).
- **Joto** casts in the middle of a conversation, where no package runs: Skyrim's `IdleMagic_01` gesture, then the spell.
- **A burst on a person who does not cast** is one coming or going by magic (N'Gasta, Dram's death, Mariah): Skyrim's burst of a
  summoning (`SummonTargetFXActivator`).
- **The list** of all this stands before the last two of `RGFlags`, which a script in a save already has.

### <a id="her-lines"></a>Lines said to a woman

**Code:** `tes4_export/redguard_her.py`, `redguard_her_lines.json`, `assets/redguard/her_voices/`

Redguard's player is a man, and 145 lines say so: "sir", "brother", "he", "my boy". Each response that holds one gets a twin with her
words (`redguard_her_lines.json` holds the pairs, his and hers, by RTX tag), and `GetPCIsSex` decides between the two, as
Skyrim's own dialogue does it: his copy asks for a man, the twin for a woman, each after the response's other conditions. A
line the player picks changes the same way. The fact that he is Iszara's brother becomes that she is her sister.

**Her recordings** keep the original wherever they can: the sentence that changes is spoken again in the character's own
cloned voice, eight times, and only the changed words of a take go into Redguard's recording (`her_voices/splice.py`). The take
gets the recording's balance of tones and loudness. A cut lies in the quiet beside the word, or where the two sound most alike in
tone and pitch; a neighboring word goes too only where that saves 2 dB of difference at the join. The best take has the least
difference at its joins and in pitch, with its words heard and the voice alike. Whole sentences were replaced until 2026-12-26. They ship as a pack (`redguard_her_voices.json` pins it). Without the pack a twin is shown and silent.

### <a id="walk-in-doors"></a>Doors that are walked into

**Code:** `tes4_export/redguard_doors.py` (`_new_ref`), `TMRgSoup.S_OpenDoor`

Six triggers have no door to use: the script loads the map once `PlayerDistance` (the three axes' distances added up) is
under 200 units, 300 in the Dwarven ruins. Their door is a hidden one the script opens on that very test. Until 2026-12-26
they stood on Skyrim's AutoLoadDoorMinUse01 (`000180D8`), which loads at its own bounds: 600 units each way and 256 up.
The way into the Goblin Caverns is a hole in the floor (its lip at z 566, its bottom at 294, the trigger at 390) with a
rope down it, and that door took the player 325 units short of it. A flag-gated trigger was already opened this way.

### <a id="arrival-height"></a>How high a door sets the player down

**Code:** `tes4_export/redguard_arrivals.py` (`arrival_point`), for load doors and for the markers scripts' `LoadWorld` uses

Redguard's arrival markers hang anywhere from 20 to 168 over the floor (43 load doors measured, median 95; the caverns' hangs
715 up, at its rope) and Cyrus drops the rest. Skyrim's player drops too, but he is 128 tall: where the ceiling is less than 140 over
the marker his head starts in it, so there he is set on the floor below, found on the scene's statics and land. That is six doors:

| Door into | Arrival was | Now | Ceiling |
|---|---|---|---|
| the hole behind Hallin Falls, up the caverns' rope | 636 | 574 | 754 |
| the catacombs (`ENTCATA1`) | 84 | 7 | 169 |
| the tavern (its `coc` marker too) | 156 | 8 | 256 |
| the palace's `ENTPAL2` | 2,312 | 2,200 | 2,448 |
| outside the palace, `EXTPAL3` | 3,722 | 3,606 | 3,848 |
| out of the silversmith's | 709 | 688 | 846 |

The hole showed it (2026-12-28): its ceiling is 20 thick and the falls' pool lies on it, its water from 774 to 806. Set down with his
head in the ceiling the player touched that water and swam (`IsSwimming` 1). Without a key held he dropped out of it at once; with
Forward still held from the climb he swam against the ceiling and stayed there, at z 646, under water for good (2 of 6 passes
through the door, 0 of 14 from the floor). `caverns_out` climbs with the view up and Forward held through the door.

### <a id="door-sounds"></a>What a door sounds like

**Code:** `tes4_export/redguard_door_faces.py` (`DOOR_SOUNDS`), `TMRgSoup.DoorSound`

Redguard plays one wooden door (effect 35) at nearly every way through. A door's picture says what it is made of, so the
ones that sound is wrong for have their own: the cloth hung in Gerrick's doorway (133/4) Skyrim's clothing (`ITMClothingUp`;
Skyrim.esm has no curtain), the temple's stone door from outside (191/0) the stone effect Redguard itself plays on its inside
(17), the Dwarven door (27/0), silent before, `DRSDwemerSmall01Open`. The smugglers' knock door (133/3) and the catacombs'
knocker door (133/7) were silent too and have the wooden one. A door whose script plays another effect keeps that.

### <a id="coc-markers"></a>Where `coc` lands

**Code:** `tes4_export/redguard_doors.py` (`coc_markers`)

`coc` goes to an interior's `COCMarkerHeading` (Skyrim.esm 0x32; 366 of Skyrim's 590 interiors hold exactly one). Without it any
marker will do, and which one changes with the load order: until 2026-12-26 `coc RGMGUILD` could land on one of the scene's own
markers that lie off the map (16 in RGCATACOMB, RGMGUILD and RGTEMPLE, held at -28000), in the void. Making those plain markers
did not help: `coc` then took a plain one. Each interior with a door into it now has a COC marker where the first such door leads.

### <a id="new-game"></a>New game

**Code:** `tes4_export/redguard_attach.py` (`write_start`), engine
`TMRgStart`; the selector is TESGameSelect
([Redguard start](tesgameselect.md#redguard)).

WORLD.INI's `start_world`/`start_marker` (map 0, START, marker 0) is where
Redguard puts Cyrus: a persistent heading marker there, `RGStartMarker`. Neither
gives a facing; the program does. RGFX.EXE's new game calls `LoadMap(0, 0, 0x400)`
(0x207bc, LoadMap 0x502f9; the first launch without an autosave passes 0x400 too, 0x20676):
1024 of 2048, 180 degrees (`START_FACING`), with the boarders at 113 and 156 ahead on his left.
At 0 Cyrus opened with his back to them (until 2026-12-28). The
quest `RGStart` (not start-game enabled) gives the starting inventory when
started: ITEM.INI's `start_item_list` (1, 2, 4, 18: the sabre, 52 gold, 5
health potions, Tobias's letter), each at its `player_total` and at least one,
and equips `default_weapon_item` (the sabre). Before 2026-12-15 only items with
a `player_total` were given, so Cyrus started without his sabre. The
opening is START's own translated scripts (the pirates boarding Brennan's
boat, his talk, Vandar's boat, `LoadWorld(1, 1, 256)` to the docks).
TamrielMerge's scripted opening (`TMRgOpening`) rests on its own ship model in
place of Redguard's boats and is not ported.

### <a id="visitors"></a>Visitors

**Code:** `of_opening` in `redguard_papyrus.py`; `Uninvited` in `TMRgSoup.psc`

The docks' arrival (ISLAND's `BOATSTAR`) has no condition: Redguard's island loads first from the opening. `cow RGISLAND`
with no game of Redguard begun played it too: controls off for 37 s, three journal entries, `boatarrived` set
(2026-12-28). The script that sets flag 338 now waits while the quest `RGStart` exists and is not running. New Game and
the travel scroll both start `RGStart` on the boat, before the docks, and nothing stops it. The quest is looked up by
name, not bound as a property, which [older saves](#new-script-properties) would lack.

### <a id="new-character"></a>The new character

**Code:** `redguard_actors.py` (`write_preset`, table `preset` in
`redguard_actors.json`), `tes5_import/record_types/race_presets.py`, `TMRgStart`,
`tes_runtime/legacy/redguard_look.cpp`

A new game begun from TESGameSelect (GLOB `RGNewCharacter` = 1) shows the race
menu once the docks' BOATSTAR has let Cyrus go (flag 338, `boatarrived`). Until
then the player cannot leave first person, as in Skyrim's own opening.
TESGameSelect puts the menu on Redguard ([default race](tesgameselect.md#default-race)),
then on its last preset: Cyrus. Any race, sex or face may be
chosen, and the character wears Cyrus's clothes.

**He is Cyrus from the start** (2026-12-29). First person hides the player on the boat, but a kill move or a mod's camera
does not: until then it showed Skyrim's default Nord. `BecomeCyrus` gives him the preset's race and face as `RGStart`
begins. What each step rests on:

- `SetRace` returns before the change is made, and the change resets the face: `ChangeRace` waits for `GetRace`.
- The player's record of his own race (`+0xb40`; VR `0x1230`) stays Nord through a `SetRace`, and under any other race the
  engine draws that race's default head parts, whatever his own are. The race menu writes it first; so does `RGOwnRace`.
- The player has no tint layers (`GetNumTintMasks` 0) until the race menu makes them, so SKSE has none to color and his
  skin stays a Nord's. `RGWearTints` calls the function the menu's preset slider does (id 40697).
- `QueueNiNodeUpdate` and `RegenerateHead` left out the beard and showed a seam at the neck. `RGRebuild` calls what the
  menu calls after a preset (id 40255).
- The menu gives a race's skills only as it changes the race. Opened on a Redguard made by `SetRace` it left him a Nord's
  (Two-handed 25, One-handed 20), so the first race is put back, and waited for, just before the menu opens.

With an older LegacyRuntime the three events do nothing: he is a Redguard with the race's default head until the menu.

**Tobias's letter waits.** BOATSTAR reads the letter aloud (`ShowText`, 19 s) right after it sets flag 338, the flag
that opens the race menu, so until 2026-12-28 the race, class and birthsign menus opened over the voice. `RGStart` now holds
`Making` true until the last menu is answered (`TES4_Chargen.AskOnce`, which returns after the pick), and `S_ShowText` in the
script that ends the opening waits for it. Redguard had no such menus, so nothing of its own is moved. A test instance
[silences Cyrus](headless_testing.md#cyrus-is-silent): to see this, set `Enabled=1` under `[PlayerVoice]` in its ini.

Cyrus is plain plugin data, an eleventh preset beside Skyrim's ten, none of
which changes. The export's `XPRE` becomes an NPC_ of Redguard.esm's own (a copy
of `RedguardMalePreset01` with his parts, sliders, hair color and skin tone) and
an override of `RedguardRace` with him last in `RPRM`. The override copies
Update.esm's race, whose mounted attacks Skyrim.esm's lacks. The body-slot patch
overwrites the race later in the load order, so it carries
[added presets](asset_convert_armor.md#added-presets) over; another mod that
edits Redguards and loads after both hides him, and the menu stays on Skyrim's
first preset. His hair color must be one of the race's
own (`AHCM`): the menu shows any other as the first of the list, platinum.

### <a id="law"></a>Law

**Code:** `tes4_export/redguard_crime.py`, then the shared `tes5_import/record_types/crime.py`

Crime is Skyrim's, as in every converted game (the user's decision, 2026-12-22): Stros M'Kai is one bounty
(`TES4CrimeFaction_Redguard`), a town guard arrests, and the sentence is served in the city jail. See
[tes_runtime_crime.md](tes_runtime_crime.md).

**What went.** Redguard keeps no bounty: its guards' own scripts attacked Cyrus when his weapon was drawn
(`IsHoldingWeapon`) or flag 1 was set (he is out of the catacombs), unless flag 3 was (he is the gremlin).
`drop_old_law` answers those tests in the parsed SOUP programs, before the dialogue and the scripts are read, so the
attack is never reached and the rest of each program (talk, patrols) stays. It covers the eight town, palace-gate and
jail guards (`TOWN_GUARDS`), and the jail's Dram, whose shot threw anyone within 512 units into the catacombs before
Cyrus's escape: a prisoner would have been. A guard no longer attacks Cyrus for having escaped the catacombs.

**What stays.** The soldiers whose programs attack on sight with no test of the law (`GUARDTS*`, `GUARDTST`,
`GUARDNS3`, `GUARDTSP`, `GUARDSV1`, the catacomb guards), thugs, pirates and creatures are enemies, not police: no
guard class, and in the faction no crime counts against ([one faction](#one-faction)).

**What was added**, in the TES4 vocabulary the crime pass reads:

- a guard class and Oblivion's guard AI (aggression 5, confidence and responsibility 100) on the town guards;
- the cell: the lower west one of RGJAILINT, empty behind a door that was always shut. Its door is a DOOR with its own
  copy of the mesh (`redguard/jailcelldoor.nif`; four more doors of that model stay scenery), lock level 30 as on
  Oblivion's player cells, and its scripted "It's locked." trigger is gone. Skyrim's `Bedroll01` lies along
  its back wall (`BedrollGround` is an invisible sleep spot);
- two prison markers leading to each other: where the jail's own exit lets out, and in the cell;
- the evidence chest (`StolenGoods`) in the hall outside the cell;
- the arrest talk: a challenge while a bounty stands, then jail, fine (only with the gold for it) or resisting; and
  what a guard calls out at a theft, assault, murder or trespass and in a fight ([guard voices](#guard-voices)).
  It is a quest of its own, `RGCrime`, at priority 100: Redguard's guards are Imperials, and Oblivion's `Crime` (90;
  47 after the import's [compression](tes5_import_quest.md#quest-priority-arbitration)) has an arrest greeting for
  Imperial guards that beat ours in `RGDialogue` (40) whenever both held ("You decided to turn yourself in?", with
  Oblivion's jail, resist and pay choices; seen 2026-12-23). Its lines ask for the town guards' class, which only they
  have, so no guard of Cyrodiil says them.

### <a id="voice-treble"></a>Voice treble

**Code:** `tes4_export/redguard_treble.py`; the pack is made in `assets/redguard/voice_treble/` from the output of
the sister project `redguard-voice` (`scripts/full.py`)

3,896 of Redguard's 3,933 recordings are 11,025 Hz, 8-bit: nothing above 5.5 kHz, so S, F and T are dull. The
performances are fine, so nothing is spoken again. The pack holds only the treble above 4.9 kHz, one stretch a
recording. The export keeps the user's own recording below that (`restored`) and adds it, so words, timing and lip
sync cannot change. The pack never carries a recording itself.

- An entry names the CRC-32 of its recording. Another edition's recording, or one of the 37 at 22,050 Hz (two are
  speech, the rest roars and effects), is written as it was.
- Without the pack (downloads off, no network) every line is written as it was.
- Restored lines are 16-bit at 44.1 kHz, eight times the size of the original in `export/`; the shipped lines are
  xWMA at one bitrate either way.

How the treble is made, and what lost (measured on Oblivion lines brought down to 11,025 Hz 8-bit, 24 of the male
Redguard, who is Cyrus's actor, and 43 others; and by the user's ear):

| Model | Result |
|---|---|
| AP-BWE as published | 12.5 dB of haze in vowels, S 12.6 dB weak |
| LavaSR v2 | S 8.4 dB weak |
| Resemble Enhance, whole signal | changes words ("Flash" heard as "Mash") |
| Resemble Enhance above 4.9 kHz | clean vowels; S 5.1 dB weak, some missing by 20 to 29 dB |
| AP-BWE trained on Oblivion's voices | S at the right level and time, but pulsing at its 551 frames a second: a buzz |
| **Shipped:** Resemble above 4.9 kHz, its S sounds replaced by random noise shaped by the trained AP-BWE | no pulse, S within 0.6 dB of the trained model's |

A distance between spectra (LSD) does not hear the buzz; `redguard-voice/scripts/sibilants.py` measures it.

### <a id="guard-voices"></a>Guard voices

**Code:** `tes4_export/redguard_guard_voices.py`, `redguard_talk.py` (`Talk`); the pack is made in
`assets/redguard/guard_voices/`

The pack's speakers are the guards, [Dreekius](#inn), [Krisandra](#silversmith), [Urik](#fence) and the hideout's [four pirates](#greetings); `voices.json` gives each one's lines, prompts and the
recordings its likeness is measured against.

A line of `redguard_crime_lines.json` is either one Redguard recorded (`recorded`, its RTX tag) or generated. Nine are
recorded: six for a fight, two for trespassing, one for an assault. A Skyrim player is any race, so no line calls the
player "Redguard" or assumes a sex; `without` leaves a stretch of a recording out (`zc19`, "You're a fool, *Redguard*.
You should just surrender."). They come from `RedguardLibrary.recording`, so they get [the treble](#voice-treble).

The other twelve are generated in the guards' own voice and downloaded as a pack (`redguard_voices.zip`, pinned by
`redguard_voices.json`, like [the grass](#grass)). Without the pack they are subtitles. The pack names the words of
each file, and a file whose words are not the line's present text is not used.

`build.py` makes the pack. `voices.json` directs each line by hand:

- `prompt`: the restored recordings Qwen3-TTS (1.7B Base, nehrim-voice's `qwen` environment) hears before it speaks.
  They are the guards' actor's. Governor Richton is the same actor (0.92 to 0.97 likeness to the guards' mean by
  Chatterbox's speaker encoder), and his `rb17` says "Stros M'Kai", so the formal arrest is prompted with it.
- `say`: what is spoken when it is not the text itself; `after`: words spoken after the line and cut off again, which
  makes a short line end as a sentence in a longer speech does; `pause`: silence added after the first word (s).
- `take`: the take picked by ear. `redguard_voices/work/review.html` plays them.

Speaking a line again gives other takes, so `redguard_voices/work/raw/` and the pack are the only copies of these.

What went wrong before:

| Tried | Result |
|---|---|
| Chatterbox, then Seed-VC | sounds after the last word; "Stros M'Kai" 0.45 to 0.48 from the 18 recordings of it (they are 0.25 from each other; Qwen with `rb17` 0.22 to 0.24) |
| Cutting where the forced aligner ends the last word | lost the S of "defense" (0.24 s) and the K of "back": the aligner ends a word early. `finish.py` cuts at true silence |
| "stay with us." as the last words spoken | rose like a question; with "Now, get moving." after it, it falls |
| "Of course. Take your time." (Krisandra) | too short: likeness 0.68 to 0.83 with a silent end; with "and look as long as you like" 0.91 |
| "Stop! Thief!" | no good take; the line is now "Hey, you! Put that back!" |

### <a id="maps-by-time-of-day"></a>Maps by time of day

`LoadWorld`'s map may be flag 0, `timeofday`: 30 calls in 21 scenes. The flag starts at 1 and scripts set it to 27 or 28,
all three maps of the scene ISLAND (day, [night and sunset](#night-map)), so the flag's starting map is the place. Load doors work it out from
their neighbors; a script that moves Cyrus itself had no place at all: the boatman's ride home from the Isle of N'Gasta
sailed to Stros M'Kai's dock on the isle's own map (F232 to 0, F231 to 1, Cyrus stranded), and the scene that ends the soul
gem's vault (CATACOMB SCENE9) led nowhere. Found 12-24 by riding back instead of leaving by console.

## <a id="doors"></a>Doors

**Code:** `tes4_export/redguard_doors.py` (TamrielMerge's BuildDoors)

Redguard has no door records. A way between maps is a script object, with no
model, whose script tests the player's approach (`ACTIVATE` or
`PlayerDistance`) and then calls `LoadWorld(map, marker, facing)`. The four
that call it with no such test (START's `SCENEST`, `CATACOMB`'s `SCENE2` and
`SCENE9`, `MGUILD`'s `SCENE4`) are cutscenes moving Cyrus: their LoadWorld moves
the player (`S_LoadWorld`). As a door, START's left Cyrus at sea as the boats
went away, and he drowned; the door the player
sees is a separate static of the scene. Each such call becomes a load door
where the object stands, persistent, with an XTEL to the destination
scene's marker (8 over it, or [on the floor](#arrival-height)). The player arrives facing away from the door they
come out of (from that door's object to the marker). Redguard's `facing`
argument agrees with that only for 0 and 1024: measured over the 2026-12-14
export's linked doors, 512 (the Draggin Tale, which faced the player into a
wall), 1712 and 1724 point elsewhere, so it is used only where the marker sits
within 32 units of that door or there is no way back. A call whose map
is a script variable (interiors leading back out) goes to the scene with most
triggers into this one; a named character's own scripted-map change is not a
door. The XTEL names the trigger in the destination leading back whose arrival
lies nearest; a way in with none gets a hidden partner 72 under its
arrival. Each world has a persistent cell for the doors to live in.

A trigger whose script waits for the use key (`ACTIVATE("$tag")`, its ENGLISH.RTX
text such as "ENTER THE DRAGGIN TALE") is a door the player opens, not walks
into. Redguard paints that door into the building model: a door picture between
two narrow jamb faces, the trigger a few units off its plane. Its DOOR
(`RGDoor<name>`, FULL the label without its verb) gets its own model,
`meshes/redguard/<scene>_<actor>.nif`: one layer-15 phantom box (the death
pile's, `creature_mesh.phantom_node`; the crosshair picks it, nothing collides)
spanning exactly that door's rectangle and 10 units thick each side, turned into
the door's plane. Written Oblivion-version, converted by the meshes stage
(`--mesh-subdirs redguard` rebuilds only these).

The door's faces (`redguard_door_faces.find_door`) are the vertical face nearest
the trigger (within 64 of its plane, the trigger inside its extent), grown over
the touching coplanar faces with the same picture. Every one of the 71 labelled
triggers was drawn and checked by eye (`temp/redguard_load_doors/door_sheet.py`);
the 11 the search gets wrong (a trigger in the open, a door on the other side of
a wall, a double door) name their model and face indices in `DOOR_FACES`.
A trigger object with a model of its own (the catacomb knocker KNOCKERS,
HIDEINT's journal lock XJOURNAL) becomes a DOOR on that model instead.

`NOT_DOORS` is never placed: Brennan, Saban, Yaeli's alias YAELIISL, GUARDTN1 and
the BOATMAN send the player on by talk (dialogue), and BRENDOOR, Brennan's ship
door on the island, exists only while a script docks the ship there. Their calls
still count when choosing a scripted map's destination, so the ship's exit
EXTBREN still leads to the island. Their own `LoadWorld` stays in their scripts
(`door_actors` is the one rule both the door export and the translator use):
until 2026-12-15 the translator turned it into `S_None` as if a door did it,
so no conversation or fare ever moved the player (the boatman took no one to
N'Gasta's isle). A conversation route that reaches a `LoadWorld` ends in
`player.MoveTo RGPlace<map>_<marker>`, the marker the script's own call uses:
Brennan's "Lead the way", the palace gate guard's "Then he's never going to
see this amulet again" (into RGPALACE) and Saban's route (9 INFOs).
`S_LoadWorld` stops any translation of the player first: a translation holds
him where it took him, and the opening's last LoadWorld, after its
`PlayerFaceObj` slide, intermittently left Cyrus on Brennan's boat (2 of 4
new games). A trigger without a label (cave mouths, the
Dwarven ruin passages, START) stays an automatic load door, as Redguard walked
the player through. 2026-12-14 export: 74 doors (60 fitted, 2 own model, 12
automatic); 66 linked both ways, 4 one-way (Iszara's journal, N'Gasta's tower,
Vile's exit, Brennan's cabin). A one-way door's partner lies hidden 64 under the arrival and has no lock: Skyrim's two
ends of a load door share one, so a locked partner kept all four shut (2026-12-23).

In game (Draggin Tale exit, 2026-12-14): the prompt shows on the door and its
frame edge, never on the wall beside or above it.

### <a id="door-scripts"></a>A door's script decides

A load door the player opens carries its trigger's script (property `Exit`, the door itself): its own activation is
blocked, the script sees the player use it, and `LoadWorld` becomes `S_OpenDoor`, which opens it. Until 2026-12-23 the
script stood on an XMarker beside a plain load door and its LoadWorld was `S_None`, so using the door ran nothing: the
catacombs' way out (EXTCATA1) let Cyrus out without setting flags 1 and 166 or the log entry, the smugglers never asked
for the password (ENTSMUG1), and doors Redguard keeps locked stood open (Krisandra's, the store, N'Gasta's tower,
the mages' back room, the palace cellar). 59 of the 74 doors have such a script. An automatic door whose script tests a
flag (ENTDR01 after the Dwarven door is read, ENTJAIL2) is a hidden door its script opens instead.
The store's and the smugglers' scripts hide the model that marked their place in the editor (a crate, a dolphin): that
model starts disabled and the door stays.
A door's own distance test (128 to 300) passes while the player uses it: Skyrim's reach is not Redguard's.

A person who sends Cyrus to a map their script chose (`PEOPLE`) is no door, for the doors and the translator alike.
The translator once asked the people table instead, which has no stand-ins: Clavicus Vile's return to the docks was
dropped as "the load door here does this", and Cyrus stayed in his realm for good.

### <a id="used-spots"></a>Spots used without a model

A script that waits for `ACTIVATE` but has no model, person or load door stood on an XMarker, which no player can
use: the 37 locked doors of the town, the Dwarven door to read, the observatory's gear slot, the hideout's and the
palace's doors, the books at J'ffer's. Each is an activator with nothing drawn, a pick box named by its label
(`meshes/redguard/spot_<scene>_<index>.nif`). The box is the face the spot stands at (`find_spot`) where that is the
size of a door, or of a small thing within 40, else 80 units each way round the spot. A small thing is at most 128 across
(J'ffer's books: 32 to 104): the edge of a Palace gate leaf (24 by 309) counted as one, and the gate's keyhole lay in the
crack between the leaves, where nobody could aim at it (2026-12-25). The reference stays where
Redguard put it, so the script's distances and turns are its own.

**Objects hidden at once and still used are such spots too** (`unseen_spot`). Redguard's `HideMe` only stops the
drawing; `ACTIVATE` still answers. Ours disabled the reference, so nobody could use it. Six scripts start with `HideMe`
on their own object, never show it and wait for `ACTIVATE`: `NCPIT` (the pit of N'Gasta's tower, where the elixir
is poured, drawn as a dolphin placeholder), `EP_LOCK1` (the Palace gate's keyhole), `MGJAGDR` (the Mages Guild's door),
`ARKAY` (the shrine), `BELLROPE` and `XDRGEAR` (the giant's Dwarven gear: the giant shows it, and its own next round
hides it again). Its own hidden model gives the box no shape: the pit's dolphin made one 50 by 6 by 20, which no player
found in the empty pit (2026-12-24). One 40 each way round the spot could not be used either (12-25): from the rim its middle is
190 away, and Skyrim's crosshair reaches 180. A spot over a pit (`_hollow`) gets a box out to the pit's walls. The spot's base has nothing
drawn, and `Unseen` keeps `S_HideMe` from disabling it.

### <a id="sealed-doors"></a>Doors that never open

**Code:** `tes4_export/redguard_sealed.py`, `_undrawn` in `redguard_attach.py`

52 of Redguard's doors have nothing behind them: all their script can do is have Cyrus say "It's locked." (or "It won't
fit." to a key in his hand). They are the 37 `LOCKDOOR`, the jail's 4 `JAILDOOR` and 11 second doors of places with a real
way in (`ENTJAIL`, `ENTWARE1`, `ENTPLF`, `ENTHARBL`, `ENTMAGE3`, `TOBYDOOR`, `EXTNCTW`, `EXTPLF`). Until 2026-12-26 each was an
activator that said "Activate Door" and then the line. Now each is a DOOR with the same pick box and Skyrim's key lock,
Requires Key, and no script (the user, 2026-12-26). `never_opens` reads it off the program: it says only those two lines,
asks only about the player, and sets nothing. A door some key, flag or other script opens (`PI_DORL1`, `ENTSTOR1`, `LH_DOOR`,
`HI_DOOR1`) keeps its script. The jail's own cell door replaces one of the 52. Their bases carry `LeadsNowhere=1`, and the navmesh build leaves them out
(`without_marker_doors`): as doors they drew the mesh toward the solid wall they are painted on.

### <a id="cell-names"></a>Cell names

An interior's name (its FULL, shown on doors leading in) is the place its door
labels name: "ENTER THE DRAGGIN TALE" on a way in, "EXIT J'FFER'S" on a way out.
The most common way-in name wins ("J'ffer's Books" over the way out's
"J'ffer's"), then the way-out name; triggers that are not doors count too
(BRENDOOR's "ENTER SHIP'S HULL"). A scene no label names keeps its file name in title case (Caverns, also a
dialogue topic; Vile, Clavicus Vile's realm).
`title_case` keeps the letter after an apostrophe lower ("J'ffer's") except in
`APOSTROPHE_CAPS` (M'Kai, N'Gasta), which the upper-case text cannot tell apart.

## <a id="navmesh"></a>Navmesh

**Code:** `tes5_import/navmesh/phase.py` (`SEED_WITHOUT_PATHGRIDS`), `tes5_import/pipeline_records.py`

Redguard has no pathgrids, and the navmesh stage skips a plugin with none, so
no Redguard cell had a navmesh and every NPC stood frozen (J'ffer in RGJFFERS
never moved). Redguard.esm is listed in `SEED_WITHOUT_PATHGRIDS`, which runs
the existing pathgrid-less seeding: each interior floods from its doors' spawn
points and landings (`door_seeds`) and grows a disc around every placed actor
(`spawn_nodes`, Morrowind's rule: J'ffer stands behind his counter, where no
flood from a door reaches); each world's land cells grow outward from the door
landings in them (#seeded-cells in tes5_import_navmesh.md).

The seeded pathgrids live in the navmesh build's copy of `by_type`
(`without_marker_doors` returns a new dict); a plugin that had none got a new
PGRD list there that the cell writer never saw, so every NAVM was built and
then dropped. The import now carries that list back.

2026-12-15 import: all 21 interiors and the worlds' seeded land cells, 162 NAVM
records, 2058 portals, 66 doors on a navmesh triangle. In game J'ffer walks
from his counter to the shop's far aisle.

Writing door-arrival pathgrids from the export instead was measured worse:
exterior cells with a pathgrid of lone points built no mesh at all, and
interior-only pathgrids bound 45 doors instead of 64 (an authored pathgrid is
never given door seeds).

### <a id="ship-decks"></a>The opening's two ships

START has no walk map and no doors, so its cells had no navmesh. The two boarders closed on Cyrus only by luck: with
him 300 to 500 units away they wandered over the deck and the rail, or stood still (2026-12-28: stalled at 316 and 480).
Three pins carry the decks ([a pin as the only mesh](tes5_import_navmesh.md#pinned-only-cells)): `RGSTARTX0Y0` and
`RGSTARTXN1Y0` hold Brennan's main deck, both side ramps and the quarterdeck up to y 22 (the stern past it lies in
the next cell); `RGSTARTXN1YN1` holds Vandar's middle deck. No triangle joins the ships, 1,800 units apart: his three pirates
have mesh under them and no way across, and they stay. On open deck both boarders reach sword range (39 to 73) and
hurt Cyrus; on a side ramp the second waits behind the first.

### <a id="projectile-programs"></a>A shot is its projectile's program

`shootPlayer(name, x, y, speed)` names a program of the scene; Redguard creates the
projectile running it, and that program decides what a hit does (`projectileAI` flies it,
the blocks after it are the hit). PALACE's Dram shoots `loadball` once Richton's audience
sets flag 224: its program locks Cyrus out, waits 12 ticks and calls `LoadWorld(2, 1, 0)`,
which is how Cyrus wakes in the catacombs (UESP: "Dram will knock you unconscious"). Its
other shot, `dramball`, kills (`adjustHealth(-1000, 1)` on the player). Census of every
scene: `shootPlayer` names a program the scene has in PALACE, JAILINT (`dramball`,
`loadball`) and NECRTOWR (`ngasball`); `shoot` aims at a position (CATACOMB's `dragball`,
`fireball`) and IFLASK's `ngasball` has no program in 25 scenes.

A `shootPlayer` whose program exists becomes `S_OpenShell` of it: the program runs on its
own at the player, landing at once (no flight). Before 2026-12-17 every shot cast a
firebolt and nothing else, so the audience never left the palace. `shoot` and a shot with
no program still cast the firebolt.

A shell acts on the player (`ActsOnPlayer`: its `Who` comes home to the player), so the
`KillMe` that ends a program would have acted on the player, who is never killed: the
loadball shell lived on and its loop called `LoadWorld` again every round, snapping Cyrus
back to where he woke (rg-39/40: mid-talk with the catacomb prisoner). `KillMe` in a shell
whose `Who` is the player ends the shell (20 shells call it: projectiles and use items).
Separately, `PlayerDistance` of an object in another place is the largest Int: `GetDistance`
there is 3.4e38, whose 256ths cast to Int came out negative, "near".

### <a id="flask-catches"></a>N'Gasta's shots and the Flask of Lillandril

UESP: "Aim the flask at incoming spells and they will be reflected back at him. After five
successful hits, he dissolves into a blue puddle." `NGASTATW` shoots `ngasball`, a program that
only flies and bursts, so its `projectileAI` is a bolt from N'Gasta to Cyrus (a program with its
own effect on Cyrus, Dram's two, keeps that effect and sends no bolt). Using the Flask raises it
(flag 361) and using it again lowers it. While it is raised and Cyrus is within 45 degrees of
facing the shooter, the bolt meets a full `AbsorbChance`, Skyrim's spell absorption, and
`IFLASK`'s `scriptrv` jump is taken: `shoot` from Cyrus sends a bolt back and takes a fifth of
the shooter's health. `scriptrv` is that jump's condition (a byte, then a `goto`), read before as
an empty statement: the Flask did nothing, and no shot of N'Gasta's was seen or hurt.

### <a id="lockout"></a>The lockout is a switch; a flag's step is one at a time

`lockoutPlayer(1)` takes Cyrus's controls, `lockoutPlayer(0)` gives them back, however
many scripts locked: N'Gasta locks him out when showing himself at the gate and again for
the talk, and lets go once (`NECRISLE`'s `NGASTA` blocks 3, 31, 1030). Counted (as
TamrielMerge did), one lock outlived the talk and the gate guard's conversation closed the
moment it opened (rg-13); Redguard's player walks back to the boat. A map change also lets
go (`MapChanged`).

Skyrim's player also leaves a place by an ordinary door, which calls no `LoadWorld`. The scene's script used to count
as "still here" for as long as it held the lock, so the lock stayed on for good: a new character beside Hallin Falls
started the docks' arrival (`BOATSTAR`, 8,800 units off), went down the hole, and Activate took no rope in the caverns
(the user's Papyrus log, 2026-12-26: lockout TRUE one second after the caverns' autosave, never False). A script now
keeps its hold only while the player is in its cell or worldspace (`SamePlace`), and lets go of its own lock alone
(`TMRgState.LeftBehind`), as the new place's scene may have taken one already. The flag says only whose scene holds him;
whether he may use a thing or a rope is asked of the game (`IsActivateControlsEnabled`), so `enableplayercontrols` or
another mod's lock counts too.

`ModFlag` steps a flag through `TMRgState.StepFlag`, one script at a time:
`GlobalVariable.Mod` is a read and a write, and the palace's three guards, killed in one
moment, each added to the old value (`RGFlagPALACEGUARDSDEAD` 2 with all three scripts past
their count, rg-12).

### <a id="global-flags"></a>A global flag turns over

`SetGlobalFlag(n)` turns flag n over (0 to 1, 1 to 0) and marks it changed; `TestGlobalFlag(n)`
asks whether it changed; `ResetGlobalFlag(n)` takes the change as seen and leaves the value. The
scripts show it: `NCSTHEAD` tests flag 228 and *inside* that branch turns the head -512 when its
value is 1 and +512 when it is 0; `NCROCK01`-`03`, `NCEYE01`, `NCDOOR1`, `NCLEVER1`, `PI_LVRA` and
`TS_WHEEL` have the same two branches, all dead code were the flag only ever set to 1.
Used by flags 210, 219, 226-229, 286, 287 and 327.

Up to five objects watch one flag and each takes the change as seen, so ours count changes
(`TMRgState.FlagChanges`, by the number mod 128, which no two of those flags share): a script that
resets the flag compares the count with the last it saw itself (`S_TestOwnFlag`, put in by
`redguard_papyrus.TOLD_APART`); one that only tests (`DOORBAT`, `TS_ROPEH`, `TS_RP`) asks whether
any script has seen the last change yet.

### <a id="hidden-sleepers"></a>A hidden object's script wakes by the player's cell

A script stops when its object is left (over 10,000 units off, or another place) and starts again
when the object loads. An object its script hid (`HideMe`, 143 scripts: triggers of scenes, gates,
music) is disabled, and Skyrim sends a disabled object neither `OnLoad` nor `OnCellAttach`, so it
never woke: a player who landed on N'Gasta's isle and walked the 15,000 units to the tower found
its gate trigger (`NECRISLE`'s `NCSCENE1`) asleep and no N'Gasta. Going to sleep, a disabled
object now listens for `RGPlace`, which `TMRgMove` sends when the player's cell changes, and
starts when it is near again (`TMRgSoup.Leave`).

The same holds for an object in the player's own world with no 3D of its own: the marker behind the
isle's locked gate (`NCGATEX`) sits in a cell that is loaded when the boat lands 12,900 units off,
sleeps because he is past 10,000, and gets no event as he walks up. Using it ran one step and
stopped. It listens for `RGPlace` too.

### <a id="left-places"></a>A left place's scripts stop, whatever Skyrim keeps in memory

Redguard ran the scripts of the map Cyrus was on. Skyrim keeps the 3D of the last places in memory (its cell buffers), so
an object asked `Is3DLoaded` first took itself for still there: in the catacombs 373 objects of the town and the palace ran on,
43% of all script work (ten `DumpPapyrusStacks`, 2026-12-25), and the rune dial asked "Use which item?" after 1 to 5.7
seconds. The player's place is asked first now (`TMRgSoup.StillHere`); an object left with its 3D kept gets no `OnLoad` when he
comes back, so it listens for `RGPlace` as a hidden one does.

### <a id="player-distance"></a>`PlayerDistance` adds the axes up

`PlayerDistance()` is |x| + |y| + |z| from the player to the object, in 256ths; `AcuratePlayerDistance()` is the
straight line. The sand map of the starstones proves it (`GC_DIRT`): its second spot asks for 284 or more from the
map's middle, to the southeast, while the map is an octagon 264 to 269 wide each way. In a straight line no spot on it
is far enough, and Hayle's soul could not be freed; added up, 200 out along the diagonal is. Converted as the straight
line until 2026-12-23, every radius reached up to 1.7 times too far on the diagonals. Past 4096 the straight distance
stands (one call; the largest a script asks for is 2848). A use (`Used()`) is always near enough: Skyrim's reach is
its own.

23 comes off the sum along an axis. Redguard's player is a ball of radius 10 and jumps 80; Skyrim's body is stopped 22 from a wall,
earlier still where the wall leans, and jumps 76. At the Jail's window (`ENTJAIL2`: 112 from its middle, sill 85 over
the ledge) he stands at x 14137 where the ball stands at 14156: 19 further off, and 4 lower. The window is in reach only
at the top of a jump against the wall, 0.3 s of it here, and the script looks every quarter second. With 16 off (the
first try) its reach began at the very top of the jump: 60 jumps, no entry.

The 19 lie along the way to the object, so on a diagonal they count up to 1.4 times in the sum. With 19 flat, Vile's
right door was out of reach by 3: a stone hangs in its arch at body height, and he stops against it at (-77, 331), 70
from the sigil added up.

His x, y and z are three calls, and a jump between two of them mixes the old place with the new: sent from beside Vile to
the first guard (r303, 2026-12-25), Cyrus's old x and new y met at the wrong door's sigil, 400 from both places, and Vile
killed him. The straight distance is one call, so the sum is never taken as less than it, minus the 23 above.

<a id="touch-twice"></a>**A touch is seen twice** (`Touches`, 2026-12-26). The outline test reads the player's and the object's x, y and
z in six calls some frames apart. The catacombs' flying blades (`CTBLADE`, 256 long, 8 thick, 1,024 a second) killed Cyrus as he
crossed their line behind them: x was read as the blade flew by, y a quarter second of game later on the line, the blade 203 past him.
5 deaths in 48 crossings, 0 in 240 since; standing in the way still kills. The next look starts with a new x, so a mixed one is never seen twice. Failed first: a limit by
`GetDistance`, which cannot tell 203 from a touch once the blade has turned over (3 deaths in 273).

<a id="swimmer-distance"></a>**A swimmer in the open counts as at the surface** (2026-12-29). Redguard's Cyrus swims on top of the water. Skyrim's
player sinks to 202 when he falls off the island's rope bridges, and that depth, added to the sum, was past the 200 at which `SHARK`
kills: 16 s in deep water, untouched. Held at the surface, the same shark turned, came and killed him in 6.6 s.

### <a id="shown-over-nothing"></a>An actor shown over nothing waits there

In Redguard an actor falls once it moves; one just shown hangs where it stands. `YAELIISL` relies on that: the pyre's
signal (`F348`) shows Yaeli at once at their place on the deck, and `YAELBOAT` needs some 20 s more to sail there
(`F349`). Skyrim drops an actor the moment it is enabled: Yaeli lay in the sea 364 under the deck and no click opened
the conversation. So `S_ShowMe` keeps the place; when the actor has sunk 32 below it while its script still only waits
(the same polling block), `Perch` puts it back and holds it with a translation, let go when the script goes on, or the
actor fights or dies.

### <a id="steps-end-at-walls"></a>Steps end at walls

(`TMRgSoup.OnWalk`, `mStep`, 2026-12-24). A walk that stops over 48 short
of a place its script names is ended by a slide, so later puzzles find people where they should be. A step along the
walker's own heading (`MoveObjectAxis`, `WalkForward`: 51 scripts) names no place, and is not: the catacombs' 30 rats wander
by random ones, slid through the walls that stopped them and fell for good (13 of 30 within 30 s of the first entry, 28 in
an hour, 11 million units down; still simulated, they took the test game from 25 times real speed to 0.5, in every save).

### <a id="stuck-steps"></a>A stuck step along one's own heading is over

`MoveObjectAxis` takes an object a way along its heading, no place to reach. An actor stuck on one was sent again after 5,
10, 20 seconds, each time with a new `PathToReference` that never returned: 134 of them for the catacombs' 30 rats, kept in
every later save (2026-12-24). A stuck step now ends where the walker stands (`Walking`).

### <a id="skipped-walks"></a>**A walk that takes no step is asked for again.** `PathToReference` can return at once, without an error, for a
way the engine takes a moment later. The walk then counted as done and the script went on from the wrong place: N'Gasta skipped the last 200
to his gate and greeted from 350 away (about one run in five with the path queue free, 2026-12-25). `OnWalk` asks up to six more
times, half a second apart, for a walker to an authored marker who has not taken a step. The far worse form, standing silent for up to 14 s,
was the test speed's [full path queue](headless_testing.md#wanderers-in-the-path-queue). RULED OUT for both: a skeleton fighting
Cyrus at the gate, the speaker's fade-in (1.0 all along), the navmesh (whole, the marker well inside).

<a id="dead-walkers"></a>A walk ends when its walker dies or is hidden

`PathToReference` never returns for an actor who is dead or disabled, and the script waited with
it. The isle's skeletons rise in a scene that locks Cyrus out, walk forward and let him go: one
killed on that walk kept him locked out, so no lever or door answered him. N'Gasta moves while
hidden between two shots and stopped after the third. `Walking` now counts such a walk as done, and
`MoveTo3` puts a hidden actor at his goal at once.

### <a id="one-walk-call"></a>One waiting call for each walker

`PathToReference` returns when its walk ends, but one given to an actor whose last is still waiting takes that one's place, and
the first never returns. The catacombs' 35 rats step at random all day: 130 calls waited after the first visit and 535 at the
soul gem (`DumpPapyrusStacks`, 2026-12-25), each kept in every save. The walk's goal is a marker of the slot's own, so a
walk asked while a call waits only moves the marker, and the call goes on to it (`StartWalk`, `OnWalk`). A call does not outlast
a loaded save: a step stuck twice with none returned sends a new one, any other walk after 5 seconds without a move. Paces within 0.1
are one pace (a step's is worked out anew each time, and differs in the last digits). In the rune dial's room the waiting
calls then stayed between 205 and 256 for six minutes, 11 of 12 watched rats walking, where they had climbed without end.

### <a id="cyrus-walks"></a>A scene that walks Cyrus

Two scenes send Cyrus to a marker (`MoveMarker` on the player): the catacomb dragon's (`SCENE8`) and the Mages Guild's `SCENE4`.
Until 2026-12-23 the call did nothing for him. `SCENE8` then waits until he is there (`AtNodeMarker`) with his controls taken, so
it held the player for good, 230 units short, and the dragon never spoke or fought. He now walks as anyone does
(`PathToReference`), driven by `Game.SetPlayerAIDriven` until the walk ends, is there when it has ended, and
looks where he looked before it. A walk that gets him nowhere for 5 seconds ends too.

### <a id="pit-explosion"></a>The tower pit's explosion

`BounceObject(160, 40, 1)` in `NC_BOUNC` throws Cyrus off the pit while he is within 256 units of it and the elixir
explodes (6.4 s after he pours it, for 2.4 s). The engine's launch
([Redguard Preservation, engine](https://michidk.github.io/redguard-preservation/print.html), "BounceObject"): the lift
starts at his attribute 32 (`attr_jump_height`, 70 for `CYRUS` in all 26 scenes) a tick and loses (256 - power) / 16 a
tick, so he rises 70 x 70 x 8 / (256 - 160) = 408 units; he moves (128 - speed) / 3 a tick along his heading, 342 units
in that time. The lowest broken stair is 356 above the floor, so the throw alone carries him over its edge from the
stairs' side of the pit. The 256 are across and along [added up](#player-distance), so the pit's edge is near enough on
the stairs' side and not at its corners: from (112, 281), 263 off, nothing threw him; from (55, 302) it does, 3 of 3. `S_BounceObject` gives the runtime both numbers (`RGThrow`, `redguard_rope.cpp` `Throw`).

Tried and wrong: Skyrim's push (it knocked him down in the pit), and power + 120 for a ledge hang, 280 units with his
running speed kept (too low by 76: `power` is not a height).

### <a id="bouncing-objects"></a>Mushrooms, awnings and a wagon bounce

An actor with `attr_bounce_power` (attribute 98) throws up whoever falls onto it, by
[the engine](https://michidk.github.io/redguard-preservation/print.html) and without a script: the fall must be 100 or
more (`fall_bounce_height` in SYSTEM.INI), and the launch is `BounceObject`'s, with the power, attribute 99 as its speed
and the falling actor's own lift (70 for Cyrus). 28 objects have it: the Goblin Caverns' 23 mushrooms (powers 130, 100
and 20: 311, 251 and 166 up), the Old Quarter's four awnings (140: 338 up) and the wagon in the town square (32: 175
up). `redguard_bounce.py` makes each an activator whose reference carries `RGBounce`: its box and its throw. The script
names it to the runtime as a rope is named, and `redguard_bounce.cpp` throws the player in the step before he would
touch it, so the fall ends there and does no damage. He goes on along his heading, which he may turn in the air.

Without it the caverns' way down from the bridge (a drop onto the third mushroom) only landed him on its cap. Left out:
the half second the mushroom takes to sink before it throws.

A throw comes in a step whose own fall already met the cap: InAir has asked for a landing, the next step runs as OnGround,
and leaving that drops the rise. Of the 311 units he got 40 to 80, sank back and was thrown again, or slid off the
mushroom (r254, 2026-12-24). `LeaveAgain` sends him off once more with the rise he has a step on, as a rope's let-go does.

### <a id="half-turns"></a>A half turn has a side

`RotateToAxis` goes the shorter way (RGFX.EXE 0x45ef3, 0x2b057, angles in 2048ths). At exactly half a turn it goes up when
the target is the larger number and down when it is the smaller; ours let the rounding of the two angles choose. The Goblin
Caverns' fish turns round that way at its west end, and swam now through the open lake, now through the shore's rock
(`WayTo`, `redguard_motion_math.cpp`; tested in `redguard_motion_test.cpp`).

### <a id="shelves"></a>Shelves where Cyrus hung

**Code:** `tes4_export/redguard_shelves.py`

[Ledges are not climbed](#no-ledges), and a Potion of Leaping stands in for most of them. It cannot where Cyrus hangs
from a slit and goes along it round a corner under a low ceiling: the Goblin Caverns' second mushroom room (UESP's
point Q), the only way to Voa's ring. The slit is 10 to 50 high, too low to stand in; round the wall is about 890, and
the ceiling (1,200, the slit at 800) cuts any leap there to about 475. The user's answer (2026-12-23) is a static of
our own: a rock shelf under the slit's lip, about 100 wide, from over the end of the lower ledge to the ledge before
the south tunnel, drawn with that wall's own texture. The leap onto its open end (215 up) still asks for the potion.

The second stands at the wall over the tunnel beyond the first bridge (UESP's G), under the last 300 of the slit Cyrus
goes along there, level with the ground by Kithral. Only a running leap from the last 15 units of the near edge touched
that ground's tip at all: it is 864 off, a leap at 375 a second covers about 848, and Skyrim does not let him jump out
of a sprint (2026-12-23: Sprint and Jump gave no leap; running leaps passed three runs and then slid off in the next
three, each aimed better than the last). With the shelf the leap is
about 620.

A shelf is a model of its own name, so the [visual overhaul](assets_redguard_visual_overhaul.md#how) remodels it.

### <a id="gremlin-rest"></a>The gremlin's rest pose in a GOG copy

**Code:** `redguard_gremlin.at_rest`, `redguard_gremlin_rest.json`

His skeleton is fitted to frame 0, arms and legs straight, which no script shows and the [3dfx copy](#v4-frames) lacks: his
legs came out bent and his first-person arms empty. There the frame he idles in (92) is carried back to it by a turn and a
shift for each of his 20 bones, measured on the CD's model. It comes back 0.1 off on average and 0.9 at most, of 33.7 high.

### <a id="any-hand"></a>Objects take any hand

Redguard's `ACTIVATE` fired only with the sword sheathed and no torch burning. Skyrim's levers,
chests and doors take the Activate key whatever is held, so ours refused a press with no sign of
why: the isle's skull lever did nothing for a player who had just fought the skeletons beside it.
`S_ACTIVATE` asks neither. A script that also asks `TorchActivate` (the lighthouse's pyre) still
tells the two apart by the torch (`S_BareActivate`, `redguard_papyrus.TOLD_APART`).

### <a id="use-at-a-round"></a>A use reaches its script at the start of a round

Scripts ask `ActiveItem` and then `ACTIVATE` in one round, one instant in Redguard. Skyrim's
activation arrives on another thread, and "Use which item?" is open for as long as the player looks
at it, with the script polling behind it: the catacombs' rune dial saw a rune selected (the last one
picked up), then the use, by then "Nothing", and took item 1, the sabre, for its first rune.
`OnActivate` now leaves the use and its item for `Tick` to take before it runs any code.
A use stands for 1.0 second, and until the main program has run 8 times since, at most 3 seconds: N'Gasta's boatman goes round
three waits before he asks again, and on 90 ms frames the second was over first (r250, r251, 2026-12-24).

### <a id="engine-clock"></a>The engine's clock runs on across a reload

Every timer of the engine (a task's due time, the activation hold-off, a line's end, the
torch) is a deadline in `TMRgState.Now()` seconds, saved with the game. Skyrim's
`GetCurrentRealTime` starts again at each launch: after a relaunch a saved deadline
(ActivateHold 2726 s) refused every activation for 45 minutes (rg-26). `Now()` is real time
plus `clockBase`; the quest's one-second tick (`ClockTick`) adds the drop when real time
goes back between two ticks, which only a relaunch does. Checking in every `Now()` call
raced (a thread reading the time just before another stored it saw it go back) and ran the
clock 45 times too fast (rg-27). `Game.GetRealHoursPassed` (saved with the character) is no
help: it did not move with the paced test game.

The offset is the global `RGClockBase`; each script reads the time itself (`Now()` in
`TMRgSoup` and `TMRgMove`: real time plus the global's value). As a call into `TMRgState`,
every script's every step waited behind every other's on the one quest script: the VM dumped
its suspended stacks every 2-3 s through a whole run (124 times, 23,294 of the stacks in
`Now()`), and the catacomb prisoner's conversation fell behind its test (rg-34).

### <a id="one-faction"></a>Redguard's actors never fight each other

Redguard's combat has one target: `beginCombat` and every attack aim at Cyrus. In Skyrim,
the creature kinds stand on vanilla actors that are Aggressive, and an Aggressive actor
attacks a neutral one: the catacomb rats (EncSkeever) fought the dying prisoner as Cyrus
woke, and one of them died, often the prisoner, so his key was never given (measured
2026-12-17: prisoner 50 -> 10 health in 2 s with the player 800 away). Skyrim's
CreatureFaction does not stop it (no relation to itself; tried in game, he still fought).

Every Redguard person is in `RGActors`; those who hunt Cyrus (soldiers, thugs, pirates, hostile creatures) are in
`RGEnemies`, flagged Evil so that a crime against them is none. Each is a Friend to itself and the other
(TES5 reaction 3, the export's `Relation[0].Reaction`): a kind's shell keeps its own faction
list instead of its template's (`template_npc`, Use Factions cleared when the export lists
factions). Cyrus is not in it, so the Aggressive kinds still attack him. Not Ally: Skyrim
actors help their allies (Assistance "helps allies", from Responsibility 50), and with an
allied faction the prisoner joined the catacomb guard's fight against Cyrus (rg-20).

Redguard has no disposition and no persuasion: the import makes neither
TES4DispositionFaction nor the "Persuasion" topic for it (as it skips Oblivion's confidence
records), and lists no actor for the runtime to persuade. With them, activating the
catacomb prisoner opened a Skyrim Dialogue Menu holding only "Persuasion", which paused the
game before his script saw the activation (rg-24).

### <a id="walk-maps"></a>Walk maps are the pathgrid

**Code:** `tes4_export/redguard_scene.py` (`_read_walk_maps`), `tes4_export/redguard_pathgrid.py`

Redguard does have authored pathgrids: an RGM's WDNM section holds the scene's
walk node maps, which SOUP386.DEF's "node map negotiation" functions
(`MoveNodeMarker`, `Wander`, `err_not_on_node_map`) walk actors along. The layout
is UESP's (Redguard Mod:RGM File Format): a u32 map count, then per map a u32
length, the node count twice, a center (3 x i32) and a radius, then per node a
u32 length, X (u16), Y (s16, down), Z (u16) in scene space, an unknown byte, a
route count and (target u16, cost u16) routes. Measured over PALACE, CATACOMB,
TAVERN, ISLAND, NECRISLE, DRINT and MGUILD, every one of 86,063 routes costs
exactly the straight distance between its nodes, so a route is an authored
straight walk link. The export writes each scene's maps as PGRD records (points,
and the routes as edges), split by cell in the worlds as Morrowind's are, so the
navmesh grows under the standard pathgrid rules.

A map links every pair of nodes in sight, so its routes cross whole rooms
(RGPALACE: 361 nodes, 1,500 routes, median 596 units, 1.15 M in all, against
Oblivion's largest pathgrid at 943 points, median 138, 0.31 M). The corridor
generator's time follows edge length: RGPALACE took 16.9 s against that
Oblivion cell's 2.8 s, and the whole import ran past 25 minutes. The export
keeps only the routes no authored detour replaces (`neighbor_routes`): a -> b
goes when some node c has routes a -> c and c -> b both shorter than a -> b.
That is the relative neighborhood graph over the authored routes; it keeps the
shortest route out of every node, so each map's connected parts are exactly the
authored ones (PALACE 18, CATACOMB 32, DRINT 17, ISLAND 5, NECRISLE 2, all
unchanged). Routes kept: PALACE 1,500 -> 374, CATACOMB 3,549 -> 784, DRINT
3,282 -> 581, ISLAND 18,823 -> 1,870, NECRISLE 15,326 -> 835.

The user's crash in RGJFFERS (`SkyrimSE+0x7D4C4B`, with and without navmesh) is
the crosshair resting on J'ffer's counter book: a zero-normal triangle in its
collision, see
[float32-collinear triangles](asset_convert_collision.md#float32-collinear-triangles).

<a id="hidden-objects"></a>**A hidden object does not collide, so a prop its script removes is a navmesh
Obstacle.**

**Code:** `redguard_attach.removed_objects`, `_activator`; `tes5_import/base/obstacles.is_obstacle` (`RemovesItself`).

Redguard builds collision candidates from each object's current presentation
record, and `HideMe` clears that record
([Redguard Preservation, engine](https://michidk.github.io/redguard-preservation/print.html),
"HideMe and ShowMe", "Live and transient collision candidates"). In Skyrim,
`S_HideMe` disables the reference, which removes its collision too. The navmesh,
though, is baked from every enabled placement. So a prop that hides itself was
carved in as a wall where Redguard leaves open floor. `NGASDEAD`, the energy
column at the top of N'Gasta's tower, hides itself on its first step and nothing
shows it again.

`attr_collide` (1) is set only on NPCs and creatures. Attribute 55 is a real
prop-collision switch: an object is a collision candidate only while it is 0. It
starts at 1 on about 100 objects (pickups, levers, locks, dials, runes, pipes,
waterfalls), but that is separate work (see the worklog's Open list), and
`NGASDEAD`'s is 0. What leaves a hidden prop out is the scripts: an object that a
`HideMe` acts on and no `ShowMe` does (scripts only
ever hide or show their own object) gets an activator of its own carrying
`RemovesItself=1`. That is the same disable-only contract as a TES4 base's
removing SCPT ([obstacles](tes5_import_navmesh.md#scripted-blockers-are-obstacles)):
the navmesh is generated without the object, and the base gets Skyrim's Obstacle
flag, so the engine cuts the navmesh under it while it stands. A prop that is
also shown again keeps its baked collision, as TES4's raised buildings do. Real
effects (`AddFlatEffect`, `AddLightEffect`, the water and lava splashes) are drawn
only and get no collision.

## <a id="people"></a>People

**Code:** `tes4_export/redguard_actors.py`, `tes4_export/redguard_people.json`,
`tes4_export/redguard_weapons.py`; faces in `tes5_import/actors/npc_face_morrowind.py`

Redguard's people are actors (MPOB kind 1, no model of their own) whose
script's RAHD record names their body: offset 41 is the byte offset into RAAN,
the actor's animation model list, whose first entry is its body (COYLE →
`coyla001.3d`). RAAT holds 256 attribute bytes per actor, in SOUP386.DEF's
`attr_*` order: `attr_health` (3), `attr_weapon` (23, an ITEM.INI index),
`attr_woman`, `attr_attack_skill`, `attr_defense_skill`.

<a id="outfits"></a>**Outfits.** `outfit` names one vanilla OTFT; a kind can list several as `outfits`, one
picked per script like its hair. Check that an OTFT holds footwear before using it: `SailorClothesRND`
(00045698) is one random farm tunic and nothing else, so until 2026-12-22 Brennan, Vandar and the nine
pirates stood barefoot, though their Redguard bodies (`THUGA001`, `VANDA001`) wear knee-high boots. They
now wear the farm outfits pairing those tunics with their boots. `FarmClothesRandom` (0009D4B5) has boots
too, but puts a hat on half its wearers. Every other outfit in the table has footwear its wearer's race can wear.

<a id="who-can-die"></a>**Who can die.** A named person is essential unless the table says otherwise or the person's
script tests its own death: Vandar, Urik, Dram and Brennan, the four who call `beginCombat`. Vandar and Urik wait for
their death, resurrect and yield; essential, they never died, and the League hideout's duel had no end (2026-12-23).
A double's script counts for its person: Richton's last fight is `RICHTONP`'s, and until 2026-12-24 that name was not
looked up, so Richton stayed essential and the game could not be won.

### <a id="fighters"></a>How strong they are

**Code:** `tes4_export/redguard_fighters.py`; `SkyrimCombatStyle` in `tes5_import/actors/combat_style.py`

Balanced for Skyrim, from what Redguard authors (the user's decision, 2026-12-28): **level = health x average blow / 100**, at
least 1. The blow is the mean damage of the COMBAT.INI attacks `attr_attack_single`, `double`, `triple`, `thrust` and
`lunge` name (a combination's parts each count, a part of 0 damage does not). The strongest version of a person counts,
whatever scene or double has it: Dram's 80 health is `DRAMPAL`'s, Richton's 250 is `RICHTONP`'s, and until then both were
exported from the scene that lists them first (Richton with no health at all). 100 keeps everyone with Redguard's usual
blow of 10 at health / 10, the rule before. Someone with health and none of these attacks (N'Gasta, who casts, and Yaeli) counts
as a blow of 10; the tavern thugs do have attacks, which do 0.

| Fighter | Health x blow | Level |
|---|---|---|
| Boarding and League pirates | 30 to 50 x 2.25 | 1 |
| Tavern thugs | 20 to 50 x 0 | 1 |
| Guards, Brennan | 30 to 50 x 10 | 3 to 5 |
| Island thugs, Urik | 50 x 10 | 5 |
| Vandar | 80 x 10 | 8 |
| Dram | 80 x 20 | 16 |
| N'Gasta | 250 x 10 | 25 |
| Richton | 250 x 11.25 | 28 |

Health, stamina, skills and combat style are those of Skyrim's sword bandits at that level (`TIERS`, `STYLES`), read through
their templates, in proportion between two tiers. `EncBandit04TemplateMelee` is left out: its record holds level 0 and stale stats.
Weapon damage is the [weapon's](#weapons). Redguard's attack and defense skills only serve people who never fight: a defense of
115 made the first pirates block at 45, over a level 10 bandit boss's 33.

### <a id="shouts"></a>Shouts

**Code:** `tes4_export/redguard_shouts.py`

`COMBAT.INI` lists 379 taunts, `[tauntNN]`, each with a type (its comments name the twelve) and an RTX label. Who says
which is in the scene file: the ninth short of an actor's 30-byte `RAEX` record is its first taunt, and its attribute
`attr_num_taunts` how many follow (the town's guards share 50 to 149, each island thug has his own twenty). None of the
281 recordings only these name was exported until 2026-12-26: every fight was silent.

Each becomes a random line of the Skyrim combat topic its type stands for, under the quest `RGShouts`, asking for any
of the people who share the range: begin combat `NOTC`, attack `ATCK`, hurt `HIT_`, defend `BLOC`, death `DETH`, after a
kill `COTN`; hitting the opponent and the talk while moving are taunts (`TAUT`), and so are cutting in on a friend's
fight and handing it over, which need a friend there (`GetCombatGroupMemberCount` over 1).

<a id="creature-voices"></a>**A creature's lines.** A creature stands on another game's actor and has that actor's voice
type, so its recordings go in the source folder `creature` and the import files each under the voice types its template
can have (`tes5_import/dialogue/template_voices.py` follows `TPLT` and leveled lists to `VTCK`). Until 2026-12-26 they
were subtitles only, Barbas's and Clavicus Vile's talk included.

### <a id="talkers"></a>Things that talk

**Code:** `tes4_export/redguard_talkers.py`, `tes5_import/record_types/talking_activator_falloutnv.py`, `TMRgSoup`

Gerrick's parrot and the goblins' password door are props whose scripts hold a conversation. Each stands on a talking
activator (TACT) of its model, the record Skyrim's dialogue accepts as a speaker, and its script is exported as a talk the
same way a person's is. The recordings go under the Redguard man's voice type (`VoiceRace`); responses are told apart by
speaker, so sharing it mixes nothing. Using the thing opens the dialogue, and its script then follows the player's picks
as a person's does ([speaker starts](#speaker-starts)): the door opens itself on the goblins' word. Two things differ. The
script's lockout is left out, since the dialogue holds the player. And a talk left in a menu without a leaving item starts
the script anew, where a person's waits for the next talk: the parrot would go quiet.

<a id="talkers-new-reference"></a>**A talker is a new reference** (`talk:<scene>:<script>`), not the prop's old one. Both props are
persistent, so every save holds their script with the properties it had then, whatever the plugin says now. On a save from
before 2026-12-26 the parrot had no `Picks` and no `Talks`: its script ran through the whole conversation by itself while
Cyrus talked, took each menu's last branch and cleared the riddle's variables, so Cyrus's half of the limerick lost its
third and fourth lines. A reference the save does not know starts afresh.

### <a id="new-script-properties"></a>A property an older save does not know

**Code:** `redguard_doors.renew_references`

Skyrim saves a persistent reference's script with its properties, and a property a later build adds stays empty on that save,
for good. Every load door and scripted marker is persistent, so each is in every save from its first minute. The walk-in
triggers got their `Exit` and six doors their `DoorSound` on 2026-12-26: on the older checkpoint Cyrus hung on the rope behind
the falls and the caverns never loaded ("Cannot call Activate() on a None object"). A reference whose script gets a property
it needs therefore gets a new FormID by `run.renewed`, and all that names it follows; the save starts it afresh.
A save made in the very place gets no `OnLoad` or `OnCellAttach` for such a reference: until `TMRgSoup.OnInit` began a script
whose place the player stands in, the rope out of the caverns led nowhere on a save made inside them (`caverns_out`).

### <a id="creatures"></a>Creatures

Redguard's own creature models are not converted, so each kind stands on Skyrim's nearest creature (`creatures` in
`redguard_actors.json`). Where Skyrim.esm has a leveled list for it, the kind stands on the list, so it comes in
Skyrim's variants and grows with the player (until 2026-12-22 each was the one lowest-level actor):

| Kind | Skyrim.esm | Variants |
|---|---|---|
| Goblin | `LCharFalmerMelee` | 5 Falmer tiers from level 1 to 38 |
| Ogre | `LCharGiant` | 3 giants |
| Zombie | `LCharDraugrMeleeAllMale` | one and two handed, 6 draugr tiers from level 1 to 40 |
| Skeleton | `LCharSkeletonMeleeMixed` | sword, sword and shield, two handed |
| Dwarven golem | `LCharDwarvenCenturion` | 3 centurions (levels 1, 26, 32) |
| Automaton | `LCharDwarvenSphere` | 3 spheres (levels 1, 26, 32) |
| Vile's guardian | `LCharDremoraMelee` | 6 Dremora tiers from level 1 to 46 |
| Vermai | `LCharFalmerMelee` | the goblin's |
| Troll, rat, Barbas | `EncTroll`, `EncSkeever`, `EncDog` | one each: Skyrim has no list for them |
| Clavicus Vile | a male Breton child | one |

A kind is hostile when its script calls `beginCombat`. Vile's guardians only talk and the catacombs' 30 rats only run
about; marked hostile, the guardians attacked Cyrus and their riddle could not be asked. The ruins' centurions
(`DRBOT02`) and the giant (`DRBOT03`) call it too, but wait for a flag first: the steam (243 at 2) and the fallen doors
(281). They are peaceful, and their own `beginCombat` starts the fight: hostile, a centurion no weapon could yet hurt
(`attr_v_weapon` 75 until it wakes) kept Cyrus from the wheel (2026-12-24).

A kind is one NPC_ (`RG<prefix>Kind`) with `Template=Skyrim:<id>`, which the
import writes as a template shell (`leveled_actors.template_npc`) inheriting
everything but its name and flags (Base Data); a peaceful kind keeps its own
unaggressive AI data and takes no AI packages. Inherited, Clavicus Vile kept
the day of the Skyrim child he stands on and walked out of his realm to a house
in the Reach. Every script of the kind is placed on it, carrying its
own script on its reference. A creature that talks (Barbas, Clavicus Vile)
has its template's voice type, and its recordings are filed under that ([voices](#creature-voices)). Its lines
name it by `GetIsID` and take no voice gate (`build_npc_to_vtyp_map`): gated on
a voice type guessed from a race it doesn't have, none of them could be said,
and Vile answered with a Skyrim child's small talk. The Xivilai's race has no
"Allow PC Dialogue" flag, so Vile's guardians had no Talk prompt: a script that
talks (`Talks`) calls `Actor.AllowPCDialogue(True)` when its actor loads, and
again in each round beside the player, for no save keeps it.

<a id="dead-creatures"></a>**The dragon, the bull and the dead.** (`tes4_export/redguard_creatures.py`) Until 2026-12-23
Nafaalilargus and the ox were props of their first frame. Combat and death calls do nothing to a prop, so the dragon could not
be fought, never died, and the vault doors his death turns stayed shut.

| Kind | Stands on | In the table |
|---|---|---|
| Dragon | `MQLCharDragonFire`, Skyrim's leveled fire dragons without the soul script | `outfit` `DragonOdahviingSkinOutfit` (the red one; Skyrim colors its dragons by a skin in their outfit), `grounded`, `corpse`, `recorded` |
| Bull | `EncCow` | `wear` a body of our own, `answers`, `recorded` |
| Clavicus Vile | a Breton child | `wear` two horns with the child's clothes |

- **`still`** gives the actor the default package list that stands an actor still (`StandsStill`, as the people have), in place of its
  template's. A dragon takes off because its default package tells it to: in the first build he was 1,800 units above his vault a
  few seconds after the cell loaded. Skyrim keeps its own Blackreach dragon down the same way (`dunBlackreachDragonStayOnGround`).
- **`grounded`** keeps him down in combat, where no package runs: the creature's own script calls `Actor.SetAllowFlying(False)`
  whenever it loads and in its rounds beside the player. His script also puts him back
  where he was placed while he isn't fighting (`Roosts`): the roof of his vault has no navmesh, and Skyrim loads an actor onto
  the nearest there is, the floor inside the vault, 536 units below (2026-12-23).
  With no navmesh there he fought from the roof too, 500 above Cyrus and out of a blade's reach (2026-12-24), where Redguard's
  walk at him off any edge: once in combat he drops to the floor before Cyrus (`ComeDown`).
  The place is the export's (`Roost`): what `GetPosition` tells the script at its start is already the floor as often as not.
- **`recorded`** keeps a creature's lines as sounds. A line an actor says itself is looked up by voice type, and a dragon's or cow's
  has no recordings of ours.
- **`answers`** lets a creature without dialogue be used, as the script's ACTIVATE asks (`Actor.AllowPCDialogue`, with its own
  activation blocked).
- **`wear`** becomes an ARMO and ARMA of the NPC's own in an outfit of its own (`tes5_import/actors/stand_in_wear.py`), so race, voice
  and stats still come from the template.
- **`corpses`** are scripted objects that show a dead creature: the goblin with the Bone Key (`CV_KEY`) is an actor that starts dead,
  with the same script on it. So are Kithral with his journal and Voa with the ring (2026-12-24).
- **`corpse_models`** name dead bodies by their model: the five Imperial guards of the dwarven ruins, props until 2026-12-24.
  The observatory's dead rat is not one: it is sealed inside the foot of the telescope and only marks where the lift is fastened
  (`OB_PLT08`, [Offset](#offset)). As a skeever's ragdoll it would fall out and take the lift along. The people [keep their poses](#corpse-poses).
  Voa's red robe is the mesh of Skyrim's one red robe in an item of his own: "Red Robes" are white with a red hem.
  `wear` names the wearer's own race: made for DefaultRace, or at draw priority 0 (Skyrim's robes have 12), the robe was worn and not drawn.
- **`bodies`** are what Redguard shows in place of something just killed (`GOLMDEAD`, `DEADNAFR`). The killed actor's own corpse lies
  there already, so they draw nothing; their scripts run on. `corpse` keeps the dragon's script from hiding him once dead.

<a id="corpse-poses"></a>**Dead people keep their poses.** (`tes4_export/redguard_poses.py`, `tes5_import/actors/corpse_pose.py`, 2026-12-24)
A placed corpse in Skyrim may carry `XRGD`, the pose of its ragdoll: 1,097 of Skyrim.esm's do. A row of 28 bytes is a bone's body
part (u8, 3 unused), its place and its three angles in radians, both **from the parent bone** of skeleton.nif. A person has 18 rows
in one order (`PARTS`); the first, the hips, lies at the reference itself. The clavicles have no row and keep their rest. The
rotation is Rx(-a) Ry(-b) Rz(-c): of the 24 conventions tried on 140 corpses it lays them flattest (median height 30 units, the next
39). 210 of the 1,097 also have reference flag 0x20000000, "Don't Havok Settle".

`redguard_poses.json` names the vertices round every joint of a body's model (the four guards share one mesh). Each bone is turned
from its rest to the way its two joints point, knees and elbows by the plane they bend in. The importer writes `Ragdoll` as XRGD.

<a id="pinned-bodies"></a>**Bodies hung on spikes are pinned.** (`pinned`, `RGPinnedBody`, 2026-12-24) Three guards of the dwarven ruins hang on
the scarab's spikes (`DR_DEAD1`), and the trap throws the eastern one 128 units forward and pulls him back. A corpse is loose
physics: with XRGD alone the standing three slumped within seconds of loading, and `TranslateTo` and `setpos` do not move a dead
actor. Skyrim's `defaultDisableHavokOnLoad`, on 11 of its corpses, did not hold them either, nor did keyframing the ragdoll by hand.
What works is how Skyrim hangs its corpses (`DefaultRagdollAttachPointSCRIPT`, `hangedManScript`): ball-and-socket constraints to an
unseen `rigidBodyDummy`. The object's own reference becomes that dummy, with its script and FormID, and the body is pinned to it
at the hips, chest, head, hands and feet, each where the pose has it. The dummy's own body is fixed, so `RGPinnedBody` makes it
keyframed first, or the trap moves the reference alone.

Solid spikes push out the body they run through (bones up to 23 units off their pins, and it trembled), so `pierces` gives their
mesh a twin on `L_ACTORZONE`, the layer that stops living actors and neither corpses nor arrows (`living_only`,
`write_living_only_twin`), and the placed activator draws the twin. The mesh itself stays solid: the navmesh reads it, and with the
layer on the mesh a path ran through the spikes. The game goes by the body's first layer, not its copy or the pieces' own.
Measured with the trap fired: every bone within 7 units of its pin but one hand (14), and body and board both go 128 units out and back.

<a id="oblivion-creatures"></a>**Oblivion's creatures.** (`tes4_export/redguard_oblivion.py`) Five kinds have a
closer match in Oblivion than in Skyrim. With Oblivion converted they are Oblivion's, and `Oblivion.esm` is a master of
`Redguard.esm`:

| Kind | Placed | Oblivion's (`oblivion` in the table) | Variants |
|---|---|---|---|
| Goblin | 16 | `LL1Goblin100` | goblin, skirmisher, berserker, warlord (melee and archer), shaman |
| Zombie | 12 | `LL1UndeadZombie100` | 4 zombies, 4 headless, 4 dread |
| Ogre | 1 | `CreatureOgre` | one |
| Vile's guardian | 2 | `LL0Xivilai100` | unarmed, armed |
| Vermai | 2 | `SELL1Hunger100` | 5 hungers from level 1 up |

The troll stays Skyrim's (the user's choice). The rat, skeleton and dog have good Skyrim matches, and Oblivion has
nothing for the Dwarven machines. It is on by default: `redguardOblivionCreatures: false` in the config (the GUI's
[Creatures question](core_gui.md#redguard-creatures)) turns it off. Oblivion counts as converted when its export and its
plugin in the output both exist; else every kind stands on Skyrim's.

The kind's `Template` is the FormID of Oblivion's own list, so its loot, spells, prices and levels are Oblivion's,
untouched. The variants show their own names ("Goblin Shaman"): a shell with no FULL inherits it. A `named` kind keeps
Redguard's ("Guardian", "Vermai"). The vermai, gaunt clawed Daedra, stood as T-posed props until 2026-12-23.

- <a id="own-greetings"></a>**Its people are not Oblivion's.** A dependent's actors join their masters'
  [origin faction](tes5_import_actors.md#origin-faction), and so get their generic lines. Redguard's must not: Gerrick
  opened a talk with "What?", J'ffer with "Make it quick.", and Krisandra ended one with "Just go away!" (2026-12-25).
  Redguard has [greetings of its own](#greetings).
- **No id moves with the master.** Redguard's records go from index 0 to 1 with the same six digits, because a key's hash
  never sees the index. Keys that contain another record's FormID (`acti:<stat>`, `pgrd:<scene>:<cell>`) are read
  without its master byte (`RedguardExport.form_id`); otherwise 317 activators and 91 pathgrids would move.
- **Files stay under `redguard\`.** The asset namespace follows the root of the master chain, but a Redguard export is
  always its own root (`game_paths._chain_root`).
- **The ogre's axe.** Redguard's ogre swings ITEM.INI's weapon 77. No Oblivion ogre has the Weapon & Shield flag or an
  armed animation (0 of 23 CREAs), so it fights with its fists; Gerrick sells the axe as "Ogre's Axe" (the user,
  2026-12-22), whichever creatures are used.

<a id="doubles"></a>**Doubles.** A person often appears in a cutscene under a script of its own: START's
`SBRENNAN` and `SVANDAR`, the palace's `DRAM11A` and `RICHTONP`, BRENNANS's `BRENNANF`. Each such script contains
the person's own and its actor wears the person's body (RAAN): `SBRENNAN` and ISLAND's `BRENNAN` are both
`THUGA001`, `SVANDAR` and HIDEINT's `VANDAR` both `VANDA001` (`person_doubles`; the bottle `ROLLOTB` is not
Rollo's body and stays a prop). A double is another reference of the person's NPC, carrying the double's script.
Until 2026-12-15 they were props of their body model, so the opening's Brennan stood as an untextured
`thuga001` activator and his lines went to notifications.

An actor the people table does not place (no person entry, no kind or
creature prefix) is a prop of its own RAAN body model (its first frame), so its
script moves, shows and hides it and the player can activate it. There are 346
such objects in 47 scripts: the boatman (BMANA001), Dram and Richton in the
palace and catacomb cutscenes, the catacomb dragon, N'Gasta's statue, cave
traps and spears, bats, tentacles, flags and seagulls (SEALOW). Before
2026-12-15 only the seagulls were drawn (TamrielMerge's AnimalModels, by
script prefix); the rest were invisible markers, so the boatman could not be
paid.

## <a id="weapons"></a>Weapons

**Code:** `tes4_export/redguard_weapons.py`, `redguard_actors.json` `weapons`

ITEM.INI's 8 type-1 items are weapons, each with a hand model
(`hand_object_file`) and a hilt-only sheathed model; no scabbard exists, so the
bare blade hangs at the hip (approved). The hand models are rigid `.3D` in
ISLAND.ROB, 56-75 units with the origin at the guard and the blade along
Redguard's up axis; `weapon_frame` turns them (a proper rotation) so the blade
runs along +Y and the guard across X, Morrowind/Oblivion's weapon frame (the ogre's
axe has its edge where a guard would not lie, so it is turned a quarter further: until 2026-12-26 its flat led the swing), and
`MorrowindWeaponType` (1 long blade, 8 two-handed axe) gives the meshes stage
the sheath node ([Morrowind weapons](asset_convert_armor.md#morrowind-weapons)).

Redguard authors no per-weapon damage, weight or value: COMBAT.INI damage is
per attack move of each fighter, and each actor's `attr_attack_*` picks its
moves. Its wielders' standard swings order the weapons (skeletons 5 < Cyrus,
Richton, guards and goblins 10 < Dram 20 < the ogre 25); each takes the
vanilla Skyrim.esm tier at 8/10 of that, capped at the vanilla range (user:
"well balanced for Skyrim"):

| Item | Wielders | Skyrim tier (damage / weight / value) |
|---|---|---|
| 1 Sabre (CYSWD1) | Cyrus's start item, Richton | SteelSword 8 / 10 / 45 |
| 7 guards' sabre (GSWORD1A) | guards, thugs, pirates, Brennan, Vandar, Yaeli, Urik, Kotaro, Rollo | SteelSword |
| 13 Soul Sword (ATORSWRD) | Saban gives it late | EbonySword 13 / 15 / 720 (a unique's tier; Redguard gives Cyrus's moves) |
| 70 skeletons' sword (GSWORD1A) | skeletons | 4, IronSword weight and value |
| 75 fire sabre (FIRESWOR) | no script uses it | SteelSword |
| 76 goblins' sword (GSWORD) | goblins | SteelSword |
| 77 ogre's axe (OGAX0000) | the ogre | DwarvenBattleaxe 20 / 23 / 300, two-handed |
| 78 Dram's sword (DRMSWRD1) | Dram | DaedricSword 14 / 16 / 1250 (16 capped) |

Every weapon is playable, so a fallen NPC's sword is loot (user, 2026-12-15).
They were Non-Playable (DNAM 0x80) before, since the player never holds an
NPC's weapon in Redguard, and the dead dropped nothing.

## <a id="items"></a>Items

**Code:** `tes4_export/redguard_items.py` (TamrielMerge's RgItems.cs)

Scripts name an item by its ITEM.INI index (`AddItem(2, 50)`, `HaveItem(66)`),
so every index gets a record (`item:<index>` FormID key): item 2 is Skyrim's
gold (the engine-fixed 0x0F every TES4 export references), swords are the
weapons above, the torch (45) Skyrim's own `Torch01` (as MISC it could not be held, so nothing lit the
lighthouse's pyre, 2026-12-23), a [reagent](#reagents) an INGR, an item with a use script other than the generic `inouse` an
ALCH (its use script is attached with the scripts), a name with KEY a key, a
book, journal, map, letter, plans, poster, spell, parchment or note (or an
`Ibook` inventory model) a BOOK whose text is the item's description, the rest
MISC. Names are the RTX name in title case (items sharing a copied name tag
take TamrielMerge's name for their inventory model); the model is [below](#item-art).

### <a id="item-art"></a>One model per item

**Code:** `tes4_export/redguard_item_art.py`, `redguard_item_art.json`

Redguard drew its items twice: `game_object_file` (12 to 60 points, for the world) and `inventory_object_file` (up to 463
points, turned toward the player and about 200 units long). The second kind is in a scene of its own, `INVENTRY.ROB`, 72
models. Until 2026-12-23 the export looked for them in the island's archive and found none, so every item with no game
object (rings, amulet, soul gem, letter, maps, most journals, signs, bandages, Starstone) had no model: nothing in the inventory, and
invisible when dropped.

An item now has one model for the world, the inventory and the ground: what the world places where the game object is only a
smaller copy of it (`world`: the potions and flasks), else its game object, else its inventory model. Ten slots (`own`) name a plain blue block (four books) or another
thing's game object (the aloe a Spriggan's ear, the island map a bone, two journals a mug and a claw, a sign a mug) and show their inventory model. An inventory model is laid
flat with its printed side up and given a natural size (`size`). A model closed all round has no
front by area, so eleven are named in `over` and turned: the amulet lay with its dragon down, two open books with their pages down, a journal with its rose
cover down, and the letter, three maps, the League's insignia, the wanted poster and the plans with their printing down (measured by the way each page's faces look).

## <a id="dialogue"></a>Dialogue

**Code:** `tes4_export/redguard_routes.py`, `redguard_dialogue.py`
(TamrielMerge's RgDialogue.cs)

A Redguard conversation is script code: after `PlayerLineUp` the actor's
opening runs, then a menu (`menuNew`, `menuAddItem(text, _, index)` each under
its own `if`, `menuProc`, `selection = menuSelection()`) and one branch per
item that plays Cyrus's lines (`RTXp`, `RTXpAnim`) and the speaker's (`RTX`,
`rtxAnim`), sets flags and variables, writes the log (`AddLog`), gives items
and jumps back to the menu, on to another, or out. `follow` walks the code from
a cursor (gotos, gosubs, ifs); an `if` on a value not known on the path splits
it, each side keeping its condition. Tests a talk always passes are decided
(the player before the speaker and facing them; `InRectangle` by where the
speaker stands); `HaveItem` becomes the player's `GetItemCount`, the player's
`health()` `GetHealthPercentage`; other game functions are assumed 0 and
counted.

Records: each menu item is a topic (`RG<actor><tag>`) named by its text, the
main menu's flagged top-level (listed whenever their conditions pass), other
menus' offered as choices. Every route is an INFO: Cyrus's first line its
prompt (RNAM), the speaker's lines its responses, a later line of Cyrus's a
one-choice child topic (`RG<actor>Line<tag>`); it ends in the next menu's
topics as choices, or a goodbye. Conditions: `GetIsID` the speaker, then one
GLOB per Redguard flag (`RGFlag<name>`, SOUP386.DEF's starting value) and actor
variable (`RGVar<actor><index>`, RAVA's starting value). The result script
sets them, gives or takes items, starts combat and sets the stage of the log
entry on [its quest](#log-quests) (`TMRgState.AddLog` for a script; [numbered](#log-stages) by the entry's place in
ENGLISH.RTX). An opening the speaker starts is their GREETING; one Cyrus starts
is a main-menu topic. Everything lives in the start-game-enabled quest
`RGDialogue`.

<a id="routes"></a>**Which routes are kept.** An `if` on a value the path has already settled is not split: a route asking for
one flag both 0 and 1 can never be said (`_Path.decided`; a value set on the way to something unknown settles nothing
more). A variable three or more constants are written to records a choice (the gremlin's words, 1 to 6); the `if`s that
only have Cyrus say his pick again are skipped, or they would multiply the routes sixfold for each word. At most 200
routes are kept a topic (`MAX_ROUTES`; 24 cut talks short unnoticed), and the export warns with the names of the people
whose talk was cut.

<a id="other-talks"></a>**A flag can put another talk in place of the usual one.** Nine people outdoors have a second talk for the gremlin:
`if gremlin = 1` jumps past the usual talk's start to a menu of its own (Cyrus's six words, and "Joto Magic Please Iszara!"
once he knows it). Only the first start that reached a menu was exported until 2026-12-26, so no one had a word for the
gremlin. A jump under one flag's `if` that leads to menus the usual talk never reaches starts such a talk; its topics ask for
the flag, and the usual talk's for its other values. The jump may come before any of the talk's starts, not only the
first: Avik's ("Would the little one like a song?") follows his and was missed until 2026-12-26.

<a id="talk-starts"></a>**Where a talk starts.** Every menu of a person's script
is a conversation: Redguard shows all script menus as the same row of
choices, and a person's are talk. Most talks start at `PlayerLineUp`. Some line
Cyrus up by hand: the catacomb prisoner (`SetPos` of the player, then
`PlayerFaceObj`), the catacomb guards (GUARDSC2, GUARDSC9), the tavern thugs
(THUGTV1-3) and Rollo. With no `PlayerLineUp`, the talk starts at the last
jump target before the first menu (the prisoner: the `EndTo` his idle loop
takes once he is activated). Every talk ends where its code jumps back before
its start (the prisoner's `EndTo(13)`): that is the person's own rounds. Followed
on into them, a talk took their tests for its topic's conditions and their barks for
its answers: Basil's "When and why would have Iszara ever joined you?" asked for
`talking` both 0 and not 0, so no one was offered it and the League quest stopped
(2026-12-23). Exporting only the `PlayerLineUp` talks left those
seven people's conversations as message boxes (2026-12-18).

<a id="greetings"></a>**Greetings are Hello lines.** (`tes4_export/redguard_greetings.py`, `redguard_greetings.json`) In Redguard a
person's own script says a greeting as Cyrus comes within 256 units (Krisandra: "Yes?", "Looking for something?", "Oh...
Hello.", in turn; its RTX tags are `kzz1` to `kzz3`), and the talk he opens starts with his own words. In Skyrim a greeting is
the Hello line of the talk, so 27 people's are responses of the GREETING topic, one picked at random (TES4's Random and Random
End flags), and no script says them (the user, 2026-12-25). What the script asked first (the gremlin, "have we met") is a
condition of the line. Scripts still say what is no greeting: remarks on a drawn blade, shouts at a fight, Crendal's song.
A greeting that asks for something (Krisandra's soldiers) comes before them, one that asks nothing after: Kotaro said "Go bother
someone else.", his words to the gremlin, to everyone.
Of those with a talk only the hideout's four pirates have none recorded; theirs are [generated](#guard-voices) in their own
voices (`redguard_hideout.py`, `redguard_greeting_lines.json`, quest `RGGreetings`).

<a id="only-greeters"></a>**Who only greets has no script.** Four men in the town (`THUGTN4` to `THUGTN7`, "Island Thug") have no talk: used, their
script locked Cyrus out, had him say "Excuse me." and them turn him away, and let him go. Translated, it took the player's controls, compass and
crosshair for as long as they spoke (the user, 2026-12-28). A person with greetings whose script calls nothing outside `SMALL_TALK` is exported without
it (`only_greeters`), and their lines are Hello lines like everyone's, those to the gremlin asking for his flag. They are the only four: of the other
people used without a menu, each script also fights, moves, gives or plays a scene. Cyrus's word before theirs ("Excuse me.") is said by
[the runtime](tes_runtime_player_voice.md#openers). The order of their lines was fixed and is now random. A save from before loads (checked 2026-12-29).

<a id="speaker-starts"></a>**A conversation the speaker starts.** A person's
own code can line Cyrus up (N'Gasta at his gate, block 31), with Cyrus locked
out. Skyrim's dialogue says that conversation, but the code after it still runs
(at N'Gasta's block 1030 he lets go of Cyrus, at blocks 22-25 he walks back).
Without the dialogue's choices it looped in its first menu forever (no item
picked), and Cyrus could activate nothing again (rg-29). Now:
- `PlayerLineUp` in a talker's code is `S_Converse`. It opens the conversation
  as a force greet (the importer's `TES4ForceGreets` quest, named by the
  property value `Generated:TES4ForceGreets`), and clears the menus' picks.
- Each conversation menu has a global, `RGPick<actor><menu address>`. A topic
  of that menu records its item there (the first response's result script).
- The code's `menuProc` is `S_TalkMenu`. It waits for its menu's pick and
  takes it. The script is held while the dialogue is open
  ([talker hold](#talker-hold)), so it reads the picks afterwards. Each menu's
  last pick leads past that menu's last visit, so the code leaves by the
  player's own way out.
- Redguard's talk ends only through a menu item ("Goodbye, N'Gasta."). Skyrim's
  also ends when the player leaves the dialogue (Tab), which picks nothing. A
  menu with no pick, once the player has been in the dialogue, takes its
  leaving item: the one whose routes end the conversation (`Leaves`). N'Gasta
  went back to his main menu after the job and waited there for ever (rg-32).
- Items given or taken, attacks and `LoadWorld` in conversation code are left
  to the responses, which already do them. Otherwise the amulet came twice.
- The code sets "has talked" right after opening, so it waits until the conversation has begun (`StillOpening`): 10
  seconds, and on while the speaker still has the greeting to give (an alias of the force greets quest holds him), 120 at
  most. With the 10 seconds alone a slow game gave N'Gasta his second greeting, without the job (2026-12-24).

<a id="log-stages"></a>**Log stages.** A log entry's stage is ten times one plus
its place in ENGLISH.RTX's index (4,866 entries, so at most 48,660, inside a
stage's 16 bits). TamrielMerge, and this port until 2026-12-15, numbered them in
order of first use. A stage is saved state, and that numbering moved whenever
the export reached the entries in another order: attaching more scripts moved
Tobias's "visit Brother Nidal" entry from 280 to 300, and Dreekius took 280
(`0100_tobias` then waited for the wrong stage). A tag the RTX lacks has no
text in Redguard's log either; its AddLog does nothing (stage 0).

<a id="log-quests"></a>**Log quests.** **Code:** `tes4_export/redguard_quests.py`,
`redguard_quests.json`. Redguard has no quests, only one log. Written as one quest,
`RGCyrusLog`, it never ended, each entry checked off the one before whatever it was
about, and the journal shows only the newest entry's text, a whole paragraph over the
objectives. The 138 entries the scripts write are now filed under the 13 sections
UESP's walkthrough (Redguard:Quests) splits the story into: 11 main, 2 side. The
text is Redguard's; the filing, the quest names and the short objectives are ours.
- The table is keyed by RTX tag. An entry with text that it does not file stops the
  export.
- `steps` open (`show`) and settle (`done`) objectives or end the quest (`ends`);
  `talk` entries only add text. An objective settled before it is shown is shown
  settled, so the order in which Cyrus learns things does not matter.
- Stages under 10 are marks, for moments the log has no entry for: `also` reaches one
  from another quest's entry (the soul gem won opens Raze the Palace), `script_marks`
  from a script's own call (HEADGOLD's gold, XHUNDING's talisman, RICHTONP's
  WonGame), `item_marks` from an item Cyrus gets (the silver boat, by `TMRgBought`).
- A mark that ends its quest has no text, and a stage with neither text nor script gets no
  fragment, so its flag alone would complete nothing: its script settles its objectives
  (`done`) and runs `CompleteQuest`.
- The Talisman has no entry at all, so its quest appears only when it is found.

<a id="silent-responses"></a>**Silent responses.** A route where the speaker says
nothing (a menu's "Back", a line of Cyrus's the speaker does not answer) is an INFO
with one empty response. Skyrim lists no topic whose response text is empty (the
same reason the persuasion topic's line is one space), so Tobias's and Nidal's
"Back" items never showed and Cyrus could not return to the main menu. The export
marks such a response `Response[i].Silent=1`, and the importer writes its text as
one space; no other source writes the key. The line parser strips each line, so a
space cannot travel as the text itself.

Voices: each recorded response line is written as
`sound/voice/Redguard.esm/<race>/<m|f>/RGDialogue_<topic>_<INFO>_<n>.wav` for
the speaker's race and sex; the sounds stage files it under the speaker's
TES4 voice type like any Oblivion recording.
