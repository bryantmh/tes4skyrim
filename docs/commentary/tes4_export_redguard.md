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
  256-wide band have rows 256 bytes apart. Index 0 is transparent. The seven
  banks that do not parse, the same ones TamrielMerge rejects, are not image
  banks of this layout:
  - 000 and 001, "Solid Colors A/B" (faces under bank 2 are flat palette
    colors, never images);
  - 071, 077, 079, 387 and 388, effect sprites (fireball, blood, spark, dragon
    hit, mushroom spores).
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

Animated v2.x models keep their first frame's vertices after the face data, and
later frames as i16 deltas from it, shifted by the frame header's last byte.
Only the measured layout (compressed flag, reference frame 0, directory
agreeing) is read. SEAGA001, the seagull, has 17 frames after the first.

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
  always; a point 80 or more over the sea stays land only beside water up on the
  land (a water square whose four corners all stand 80 or higher).
- Under a big model standing on the water (StoodOnWater: docks, posts, the
  observatory's foot) the land keeps Redguard's height, held at -24 or lower,
  as a shoal just under the water.
- Heights are rounded to whole VHGT steps (8 units) before the deltas are
  taken (`encode_vhgt`). Rounded against the previous unrounded height, the
  error piled up along each row, and every cell starts again from its own
  corner, so neighbors disagreed on their shared edge: 11,716 of 79,200 edge
  vertices, up to 11 steps (88 units), seen in game as jagged cracks and holes
  along cell borders (2026-12-14).
- Each ground tile is an LTEX whose texture is bank 302's picture through the
  scene's palette.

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

Not ported yet: the world stretch (RgWarp), inland water surfaces and their
cut beds.

## <a id="scripts"></a>Scripts

**Code:** `tes4_export/redguard_script.py` (TamrielMerge's RgScript.cs, the
bytecode walk only)

Each actor's compiled SOUP program (RAHD record, RASC bytes, RAST/RASB strings)
is walked to the list of calls it makes: function id in SOUP386.DEF's
`[functions]` order and the arguments that are constant numbers. HIDEOUT.RGM
was compiled against an older function table; a DEBUG call of id 239 with one
argument gives it away, and its ids are shifted (`old_table`).

## <a id="doors"></a>Doors

**Code:** `tes4_export/redguard_doors.py` (TamrielMerge's BuildDoors)

Redguard has no door records. A way between maps is a script object, with no
model, whose script calls `LoadWorld(map, marker, facing)`; the door the player
sees is a separate static of the scene. Each such call becomes Skyrim's
AutoLoadDoorMinUse01 (`000180D8`, loads when walked into, as Redguard's trigger
did) where the object stands, persistent, with an XTEL to the destination
scene's marker (8 over it). The player arrives facing away from the door they
come out of (from that door's object to the marker). Redguard's `facing`
argument agrees with that only for 0 and 1024: measured over the 2026-12-14
export's linked doors, 512 (the Draggin Tale, which faced the player into a
wall), 1712 and 1724 point elsewhere, so it is used only where the marker sits
within 32 units of that door or there is no way back. A call whose map
is a script variable (interiors leading back out) goes to the scene with most
triggers into this one; a named character's own scripted-map change is not a
door. The XTEL names the trigger in the destination leading back whose arrival
lies nearest; a way in with none gets a hidden, key-locked partner 64 under its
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
EXTBREN still leads to the island. A trigger without a label (cave mouths, the
Dwarven ruin passages, START) stays an automatic load door, as Redguard walked
the player through. 2026-12-14 export: 74 doors (60 fitted, 2 own model, 12
automatic); 69 linked both ways, 5 one-way.

In game (Draggin Tale exit, 2026-12-14): the prompt shows on the door and its
frame edge, never on the wall beside or above it.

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

The user's crash in RGJFFERS (`SkyrimSE+0x7D4C4B`, with and without navmesh) is
the crosshair resting on J'ffer's counter book: a zero-normal triangle in its
collision, see
[float32-collinear triangles](asset_convert_collision.md#float32-collinear-triangles).

## <a id="people"></a>People

**Code:** `tes4_export/redguard_actors.py`, `tes4_export/redguard_people.json`,
`tes4_export/redguard_weapons.py`; faces in `tes5_import/actors/npc_face_morrowind.py`

Redguard's people are actors (MPOB kind 1, no model of their own) whose
script's RAHD record names their body: offset 41 is the byte offset into RAAN,
the actor's animation model list, whose first entry is its body (COYLE →
`coyla001.3d`). RAAT holds 256 attribute bytes per actor, in SOUP386.DEF's
`attr_*` order: `attr_health` (3), `attr_weapon` (23, an ITEM.INI index),
`attr_woman`, `attr_attack_skill`, `attr_defense_skill`.

## <a id="weapons"></a>Weapons

**Code:** `tes4_export/redguard_weapons.py`, `redguard_actors.json` `weapons`

ITEM.INI's 8 type-1 items are weapons, each with a hand model
(`hand_object_file`) and a hilt-only sheathed model; no scabbard exists, so the
bare blade hangs at the hip (approved). The hand models are rigid `.3D` in
ISLAND.ROB, 56-75 units with the origin at the guard and the blade along
Redguard's up axis; `weapon_frame` turns them (a proper rotation) so the blade
runs along +Y and the guard across X, Morrowind/Oblivion's weapon frame, and
`MorrowindWeaponType` (1 long blade, 8 two-handed axe) gives the meshes stage
the sheath node ([Morrowind weapons](asset_convert_armor.md#morrowind-weapons)).

Redguard authors no per-weapon damage, weight or value: COMBAT.INI damage is
per attack move of each fighter, and each actor's `attr_attack_*` picks its
moves. Its wielders' standard swings order the weapons (skeletons 5 < Cyrus,
Richton, guards and goblins 10 < Dram 20 < the ogre 25); each takes the
vanilla Skyrim.esm tier at 8/10 of that, capped at the vanilla range (user:
"well balanced for Skyrim"):

| Item | Wielders | Skyrim tier (damage / weight / value) | Playable |
|---|---|---|---|
| 1 Sabre (CYSWD1) | Cyrus's start item, Richton | SteelSword 8 / 10 / 45 | yes |
| 7 guards' sabre (GSWORD1A) | guards, thugs, pirates, Brennan, Vandar, Yaeli, Urik, Kotaro, Rollo | SteelSword | no |
| 13 Soul Sword (ATORSWRD) | Saban gives it late | EbonySword 13 / 15 / 720 (a unique's tier; Redguard gives Cyrus's moves) | yes |
| 70 skeletons' sword (GSWORD1A) | skeletons | 4, IronSword weight and value | no |
| 75 fire sabre (FIRESWOR) | no script uses it | SteelSword | no |
| 76 goblins' sword (GSWORD) | goblins | SteelSword | no |
| 77 ogre's axe (OGAX0000) | the ogre | DwarvenBattleaxe 20 / 23 / 300, two-handed | no |
| 78 Dram's sword (DRMSWRD1) | Dram | DaedricSword 14 / 16 / 1250 (16 capped) | no |

The player never holds an NPC's weapon in Redguard, and ITEM.INI copies the
sabre's name onto them all, so NPC-only weapons are Non-Playable (DNAM 0x80).
