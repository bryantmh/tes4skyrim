# Redguard support
Status: PLAN

Convert *An Elder Scrolls Legend: Redguard* (1998) as one more source game, doing as
little new work as possible. Most of the format knowledge comes from TamrielMerge
(github.com/Murray2k6/TamrielMerge, C#, 2026). Its author gave permission to use any
of its code in any way. Clone it into `references/TamrielMerge/` before starting; all
of its paths below are relative to `src/TamrielMerge.Cli/`.

TamrielMerge wrote `Redguard.esm` directly with Mutagen and nifly. Its own docs say
most of it was never tested in game. Treat its figures as leads and its readers as
the part to keep.

## Contents

- [The approach in one paragraph](#approach)
- [The source files](#source-files)
- [Pipeline shape](#pipeline-shape)
- [Decisions](#decisions)
- [Record mapping](#record-mapping)
- [Meshes and textures](#meshes)
- [Terrain](#terrain)
- [Dialogue and Cyrus's log](#dialogue)
- [Object scripts (SOUP)](#scripts)
- [Sound, voices, music, movies](#sound)
- [What we do not port](#not-ported)
- [Phases](#phases)
- [Size of the port](#size)

## <a id="approach"></a>The approach in one paragraph

Redguard enters the pipeline at the export stage, the way Morrowind does: a new
exporter reads the game's files and writes the same `KEY=VALUE` export text and source
assets the other games produce. Everything after that (import, scripts, meshes,
sounds, navmesh, LOD, packing, the test harness) is our existing pipeline, unchanged
except where noted. TamrielMerge's **readers** are ported to Python close to line for
line, since they hold the hard-won format knowledge. Its **builders** (Mutagen record
writing, nifly mesh writing, its own navmesh and LOD) are not ported; our stages do
that work.

**References.** TamrielMerge (`references/TamrielMerge`) comes first: port its code
and its documented fixes before investigating a symptom. The second reference is
Redguard Preservation (https://github.com/michidk/redguard-preservation, docs at
https://michidk.github.io/redguard-preservation): reverse-engineered file formats
(RGM, WLD, COL, 3D/3DC, SFX, RTX), engine behavior (SOUP script functions, model
and terrain lighting, sound) and WORLD.INI keys, from the GOG Glide build, plus Rust
tools. TamrielMerge cites it for its format and engine findings.

## <a id="source-files"></a>The source files

The source is an installed game (Steam app 1812410 or GOG "Redguard"; TamrielMerge
looks for the data folder at `<root>\Redguard` or `<root>\Redguard\Redguard`) **or**
the original install disc's image. `open_redguard` reads the cabinet inside the image
in place, with no extraction
([media](../commentary/tes4_export_redguard.md#media)). The Steam release ships the
play disc as `REDGUARD.bin` plus a cue sheet, which DOSBox mounts.

What the converter reads, by folder (sizes from the US release, 504 MB installed):

| File | What it is | Reader to port |
|---|---|---|
| `WORLD.INI` | the maps by id: scene `.RGM`, terrain `.WLD`, palette `.COL`, sun/ambient/fog; start map and marker | `RgWorldIni` (RgModel.cs) |
| `maps\*.RGM` (26) | a scene: statics (MPSO), objects (MPOB), markers (MPMK), lights (MPSL), ropes (MPRP), flats (MPSF), actor scripts (RAHD/RASC/RAST/RASB/RAVA/RALC/RAAT) | `RgScene`, `RgScript` |
| `maps\*.WLD` (4: ISLAND, EXTPALAC, NECRISLE, HIDEOUT) | 256 x 256 heightmap with a terrain tile per square | `RgWorld` |
| `maps\*.PVO` | visibility trees for the original renderer | not needed |
| `3dart\*.ROB` | model archives per scene (embedded models, or references to `.3DC`) | `RgRob` |
| `3dart\*.3D`, `*.3DC` | models, some with vertex-animation frames | `RgModel` |
| `3dart\TEXTURE.###` | 8-bit texture banks (302 holds the 64 terrain tiles) | `RgTextureBank` (RgTextures.cs) |
| `3dart\*.COL` | 256-color palettes; one bank image is drawn through each map's palette | `RgPalette` |
| `fxart\` | the Glide (3dfx) build's art: its own ROBs, palettes and `TEXBSI.###` banks | not read by TamrielMerge; see [open questions](#open) |
| `ITEM.INI` | items by index: type, name and description (RTX tags), use script, models | `LoadItemDefs` (RgItems.cs) |
| `MENU.INI` | menus, including the movie list and its subtitle timings | `RgMovies` |
| `soup386\SOUP386.DEF` | SOUP's function table, global flags with starting values, object fields | `RgScript.FunctionNames/Flags`, `RgPapyrus.DefInfo` |
| `ENGLISH.RTX` (185 MB) | every spoken and written line by 4-character tag: text plus recording | `RgRtx` (RgRtx.cs) |
| `sound\MAIN.SFX` | the 118 sound effects | `RgSfx` (RgRtx.cs) |
| `system\*.GXA` | 2D screen pictures (telescope views, the mages' mirror) | RgEngine.cs "screen pictures" |
| play disc: `*.SMK` | story movies (Smacker); CD-audio tracks 2-7 are the music | `RgMovies`, `RgCdImage` |

The original CD release's install disc keeps all of this in an InstallShield 5
cabinet (`DATA1.CAB`, 307 MB, 1,666 files), which the readers open in place.

## <a id="pipeline-shape"></a>Pipeline shape

`Redguard.esm` is a **pseudo-plugin**: no `.esm` exists in the source, as with the
Morrowind compatibility patch (`PATCH_NAME`). `convert_pipeline._export_records`
gains one branch beside the patch's:

```
if file_name == REDGUARD_NAME:
    return run_redguard_export(export_dir)      # tes4_export/export_redguard.py
```

The exporter writes three things:

1. `export/Redguard.esm/` record text in the **TES4 vocabulary** the importers already
   read ([pipeline.md](../reference/pipeline.md#text-export-format),
   [tes4_export_morrowind.md](../commentary/tes4_export_morrowind.md#tes4-vocabulary)):
   CELL, WRLD, LAND, LTEX, STAT, ACTI, DOOR, LIGH, CONT, NPC_, WEAP, MISC, BOOK, KEYM,
   ALCH, SOUN, GLOB, FLST, MESG, QUST, DIAL, INFO, plus the new script keys below.
2. Source assets under `export/Redguard.esm/{meshes,textures,sound}`: Morrowind-version
   NIFs, palette-resolved textures and WAV files. A file a stage wrote there wins over
   the source view ([pipeline.md](../reference/pipeline.md#the-export-step-settles-the-sources-nothing-is-extracted)),
   so `--meshes-only`, `--sounds-only` and texture conversion read them like any other
   source.
3. Generated Papyrus sources for the object scripts (see [scripts](#scripts)).

The plugin is masterless. Install detection goes in `core/gui/games.py` and the data
path detection
([pipeline.md](../reference/pipeline.md#game-data-path-detection)), with Steam app
1812410 and GOG's folder names.

**FormIDs** follow the [save-game contract](../../CLAUDE.md#formid-drift). Every key is
authored data:

- placed objects: scene name + record kind (MPSO/MPOB/MPSL/MPRP) + record index;
- base models: the model name;
- actors: their SOUP script name;
- items: the ITEM.INI index;
- globals: the SOUP386.DEF flag name;
- dialogue lines: the RTX tag and the line's place in its conversation.

Minting goes through the existing hash scheme in `tes4_export/morrowind_ids.py` (or
its shared core), never a counter.

## <a id="decisions"></a>Decisions

1. **Dialogue goes through our Oblivion (TES4) dialogue path, not the Morrowind
   runtime.**
   - A Redguard conversation is a menu of choices: items under conditions on global
     flags, each playing an exchange, then back to the menu, on to a sub-menu, or
     goodbye. That is Oblivion's model (topics, INFO conditions, choices, result
     scripts, Goodbye), which `tes5_import/dialogue/` already turns into Skyrim player
     dialogue.
   - The Morrowind runtime is keyed to TES3 sources (string ids in `MWDI`/`MWIN`, the
     TES3 sidecar, MWScript results), and its menu is Morrowind's keyword UI.
   - The object scripts must run on Papyrus anyway (decision 2). Keeping dialogue on
     Skyrim records keeps both on the same GLOB records with no bridge.
   - Cyrus's log fits Oblivion's quest stages with log entries.
   - Choosing the Morrowind runtime instead would mean emitting `MWDI`/`MWIN` plus
     MWScript results and teaching the runtime to activate for a non-TES3 plugin.
2. **SOUP scripts become Papyrus through TamrielMerge's translator, ported.**
   - SOUP code blocks: Wait, walk to a marker, play a line, sync with a group. Neither
     MWScript nor ObScript can express a wait, so routing through our ObScript or
     MWScript paths would mean rebuilding SOUP's threads by hand.
   - `RgPapyrus` cuts each program into blocks driven by a Papyrus engine,
     `TMRgSoup.psc` (3,024 lines), which runs SOUP's main thread, interrupt thread,
     tasks and multitasks. The engine ships as-is (renamed, see below); only the
     translator is ported.
3. **Meshes become Morrowind-version (4.0.0.2) NIFs and go through our Morrowind mesh
   converter.**
   - We port the model reader verbatim, not TamrielMerge's nifly writer.
   - Our converter already does what its writer hand-rolls: collision from render
     geometry (Morrowind meshes have no Havok), shaders, alpha, and
     `NiGeomMorpherController` as visibility swaps
     ([morph emulation](../commentary/asset_convert_nif.md#morph-emulation)).
   - Redguard's vertex-animated models (the seagull's 18 frames, the parrot) become
     morph targets.
   - `nifcore`'s `Data()` already defaults to 4.0.0.2.
4. **Stand-ins where Redguard has no Skyrim-usable data are your call.** They break the
   "never guess" rule unless approved as stand-ins:
   - **People and creatures.** Redguard's actors are vertex-animated 3DC bodies with no
     skeleton. TamrielMerge gives named people a vanilla Skyrim face of a race and sex
     taken from UESP (`People` in RgActors.cs). That race is not in the game's data.
     Generic kinds and creatures become vanilla templates (`Kinds`): guards, thugs,
     pirates, goblins, ogres, trolls, skeletons, zombies, rats, golems.
   - **The gremlin form.** It becomes Dragonborn's Riekling race.
   - **Camera shots.** Redguard places the camera by script (`showObj`, `showCyrus`).
     TamrielMerge drives a free camera through its own SKSE plugin (`TMNative`), which
     has 1.7.104 addresses only. The fallback is to turn the player's view toward the
     subject. A runtime camera would be new LegacyRuntime code: Redguard is not one of
     the exempt games, so ask first.

## <a id="record-mapping"></a>Record mapping

| Redguard | Export record (TES4 vocabulary) | TamrielMerge reference |
|---|---|---|
| A map with a `.WLD` (4) | WRLD + exterior CELLs (grid = floor(pos / 4096)) + LAND | `CreateWorldspace`, `BuildTerrain` (RgPluginBuilder.cs) |
| A map without one (22) | interior CELL; ambient/sun from WORLD.INI; positions centered on the origin | `CreateInterior`, `CentreInteriors` |
| Several WORLD.INI ids sharing a scene | one cell; LoadWorld's id picks the arrival marker | `LoadScenes` |
| MPSO static | STAT + REFR | "placement" |
| MPOB with a model, not scripted | STAT + REFR (movable when a script moves it) | "placement" |
| MPOB scripted prop (levers, gates, pickups) | ACTI named by its ACTIVATE label (RTX text), carrying its script | RgScripts.cs header |
| MPOB actor (type 1, no model) | NPC_ (decision 4) + ACHR, carrying its script | RgActors.cs |
| MPOB sound / effect / light object (types 2, 3, 4, 6) | marker REFR carrying the script; LIGH for type 4/6 | RgScripts.cs, `ObjectLights` |
| MPSL light | LIGH + REFR; negative channels darken: drop them or mark them in the light record | `RgScene.Lights` |
| MPMK markers | XMarkerHeading REFRs in a FLST per scene (`Markers`) | `sceneMarkers` |
| MPRP rope or chain | the link model repeated (STAT), an ACTI for ropes the player swings on (later phase) | RgEngine.cs "ropes" |
| LoadWorld(map, marker, facing) in a script | DOOR + REFR with XTEL to the marker; automatic where Redguard loads on walking in, opened where the script tests ACTIVATE first | "doors" (RgPluginBuilder.cs) |
| ITEM.INI entry | WEAP (swords), KEYM, BOOK (text = description), ALCH (usable items), MISC; FLST `RGItems` by index | RgItems.cs |
| SOUP386.DEF flag | GLOB `RGFlag<name>` with its starting value; FLST `RGFlags` by index | `GlobalFor` (RgDialogue.cs) |
| Actor local variable tested by dialogue | GLOB `RGVar<actor><n>` | `GlobalFor` |
| Conversation | DIAL/INFO (see [dialogue](#dialogue)) | RgDialogue.cs |
| Cyrus's log (AddLog) | 13 QUSTs `RGQuest*` (redguard_quests.json): a stage + log entry per tag | `QuestLog` |
| MAIN.SFX effect | SOUN + WAV; FLST `RGSounds` | RgRtx.cs `RgSfx` |

Coordinates: Redguard is x east, y down, z north, at about Skyrim's scale (Cyrus
stands about 128 units, a door 186). A point maps to `(x - 32768, z - 32768, -y)`.
Rotations follow `RgSpace.Euler`, and MPOB Euler angles are in 2048ths of a turn,
applied Z, then X, then Y, each the opposite way to the right-hand rule (RgModel.cs
comments). Port `RgSpace` exactly. No scale change.

## <a id="meshes"></a>Meshes and textures

- **Reader:** port `RgModel.Load` verbatim. It handles the v2.6/2.7/4.0/5.0 headers,
  face texture encodings (bank/image before v4, the BCD-like TEXBSI number after),
  vertex frames, and the two UV repairs (`FaceUv` for faces past three corners,
  `Unwrap` for corners stored whole textures away). Each repair carries a measured
  example in its comment; keep them.
- **Writer (new, small):** one NiTriShape per texture, polygons fanned with their
  winding kept. Add NiTexturingProperty/NiSourceTexture naming the exported texture,
  NiAlphaProperty for images with palette index 0, NiMaterialProperty, and a
  double-sided property (Redguard draws single-sided planks, cloth and leaves from
  both sides). Smooth normals across edges under 45°, as `RgMeshConverter` does
  (Redguard's Gouraud shading). Frames after the first become a
  `NiGeomMorpherController` at Redguard's 12.14 ticks a second. Write the files to
  `export/Redguard.esm/meshes/redguard/<palette>/<model>.nif`: a model is drawn
  through its map's palette, so it exists once per palette.
- **Water faces** (`WaterImages`: bank/image pairs such as 302/0 and 134/6) are cut
  out of the models. Their flat outlines feed the cell's water: sea level 0 for the
  worlds, a water plane for interior pools. Phase 1 can leave them in as plain
  geometry.
- **Textures:** each bank image used, through each palette that draws it, becomes
  `export/Redguard.esm/textures/redguard/<palette>/<bank>_<image>.dds`. Index 0 is
  transparent, with TamrielMerge's `Bleed` so mipmaps don't darken edges. Flat-colored
  faces get a 4 x 4 texture. **No upscaling and no generated normal maps** (Scale2x,
  `MwTextures.WriteNormalMap`, Real-ESRGAN are TamrielMerge's look). We ship the
  authored pixels, as we do for Morrowind.

## <a id="terrain"></a>Terrain

A `.WLD` is 256 x 256 squares of 256 units, 16 x 16 Skyrim cells.

- **Heights:** `HeightTable[byte & 0x7F]`. Port the table verbatim; it is the format.
- **Resampling:** each LAND's 33 x 33 grid at 128 units is filled by linear
  interpolation along Redguard's own squares. That is the surface Redguard draws, so
  no values are invented.
- **Textures:** one TEXTURE.302 tile per square, with a quarter-turn in the top two
  bits. Port `RgTileMix`. Skyrim cannot rotate a land texture, and a transition tile
  repeated over a square shows as stripes, so it reads each tile's corners as plain
  ground and blends by corner. The result goes into our importer's VTXT/ATXT layers.
- **Water:** tiles 0, 5, 30 and 31 are water. The land under them sinks to a sea
  floor, except where something big stands on it (docks, the observatory foot); see
  `StoodOnWater`. That rule is Redguard's own data read correctly: keep it.
  `RgWarp`'s stretching is not.

## <a id="dialogue"></a>Dialogue and Cyrus's log

`RgDialogue.cs` has two halves:

- **The analysis** (`Program`, `Cursor`, `Follow`, `Route`, about 320 lines). It
  follows each talking actor's SOUP code from `PlayerLineUp` through gotos, gosubs and
  ifs. A condition on an unknown flag splits a path in two, each side keeping its
  condition. It ends with **routes**: a list of conditions (flag or variable compared
  with a number) and events (`SayPlayer`, `SayNpc`, `Log`, `Set`, `Give`, `Attack`,
  `ToMenu`, `Bye`). Port this verbatim; it is engine-independent.
- **The builder** (Mutagen, Skyrim records). Replace it with an emitter of the
  TES4-vocabulary DIAL/INFO our importer reads:

| Route part | TES4 export |
|---|---|
| a menu item | a topic named by its text; the main menu's items are top-level topics, a sub-menu's are choices (TCLT) |
| the opening exchange | the speaker's GREETING INFO when the speaker talks first, else a main-menu topic |
| `SayNpc` lines | the INFO's responses (text in sentence case, `Pretty`); voice file per [voices](#sound) |
| a later `SayPlayer` line | a choice whose topic text is Cyrus's line |
| conditions | `GetGlobalValue RGFlag…` / `RGVar…` CTDA; `GetIsID` the speaker; `HaveItem(n)` → `GetItemCount` on the player; another object's `isDead()` → `GetDead` on its reference |
| `Set`, `Give`, `Attack`, `Log` | result script text: `set RGFlagX to n`, `player.additem` / `removeitem`, `StartCombat player`, `SetStage RGQuest<name> <stage>` |
| `ToMenu` back to the main menu | nothing (top-level topics stay); `Bye` → the Goodbye flag |

Speakers that are not people (the caverns' door the goblins answer through) keep
their talk in their script, as message boxes (`Menus` in `TMRgSoup`). The analysis's
unhandled-condition counts must reach zero or be listed; TamrielMerge assumed those
conditions false.

## <a id="scripts"></a>Object scripts (SOUP)

- **Bytecode reader:** port `RgScript` verbatim, with its `OldTable` remap: HIDEOUT.RGM
  was compiled against an older SOUP386.DEF, and the shift was measured from the
  programs every scene shares.
- **Translator:** port `RgPapyrus` verbatim (884 lines). Its only coupling to the build
  is the `Context` interface:
  - `Line(tag)` and `HasRtx`;
  - `Shell`, `ItemText`, `LogStage`, `Picture`;
  - `LoadWorldIsDoor`;
  - `Place(point)`, through our coordinate map;
  - `HandItem`, `ActsOnPlayer`.

  The exporter implements it.
- **Engine scripts:** `TMRgSoup.psc`, `TMRgState.psc`, `TMRgMove.psc`, `TMRgRope.psc`,
  `TMRgUseItem.psc` ship from a **Redguard-only** folder
  (`tes4_export/redguard_engine/`, copied into the export's `papyrus/` folder), so a
  change never rebuilds the other games'
  ([static scripts rebuild all](../../CLAUDE.md#static-scripts-rebuild-all)). Edits made
  2026-12-15 ([commentary](../commentary/tes4_export_redguard.md#papyrus)):
  - the `TMStoryOrder` call removed (TamrielMerge's time travel);
  - camera shots (`TMNative.FreeCamera`) do nothing for now (user, 2026-12-15);
  - a talker's script held while it is in dialogue with the player.
- **Attachment (one small importer change).** The exporter writes the script and its
  properties on the record that carries it:

  ```
  Papyrus.Script=RG_<scene>_<actor>
  Papyrus.Prop[0].Name=Objects
  Papyrus.Prop[0].Type=objects
  Papyrus.Prop[0].Value=0001A2B3,0001A2C0
  Papyrus.Prop[1].Name=EntryPoint
  Papyrus.Prop[1].Type=int
  Papyrus.Prop[1].Value=12
  ```

  `tes5_import/base/object_scripts.py` turns these into VMAD with the existing
  `build_vmad_object_script`, which already packs objects, ints, int arrays, floats
  and bools. It needs one addition for float arrays (`Locations`, `EffectSeconds`).
  FormIDs in the values are export-space and are remapped like any other.
- **Compile:** a Redguard branch of the scripts stage compiles the generated `.psc`
  with `papyrus_compile` against the engine scripts, as for the other games.

Same program in several scenes (item and effect scripts every scene carries) = one
script, keyed by `RgScript.Hash`. START.RGM's scripts are the opening. Attach them
like any other scene's and test whether they play the opening as Redguard does, before
considering TamrielMerge's hand-built `TMRgOpening`.

## <a id="sound"></a>Sound, voices, music, movies

- **Voices:** `RgRtx` reads ENGLISH.RTX (tag, text, 8/16-bit mono PCM at 11/22 kHz).
  The exporter writes each spoken NPC line as a WAV at the Oblivion voice path
  `sound/Voice/Redguard.esm/<Race>/<Sex>/<quest>_<topic>_<INFO FormID>_<n>.wav`
  ([audio](../commentary/asset_convert_audio.md)). The sounds stage then resamples,
  encodes, and makes lip files with our `lipgen`.
- **Coverage, measured from the US ENGLISH.RTX:** 4,866 entries, of which 3,933 are
  voiced (4.58 hours). Every spoken line has a recording, Cyrus's included ("Why did
  Richton send you here to fix it?"), and so do his item descriptions. The 933 entries
  without one are labels the original never spoke:
  - 521 menu items (`?` tags: "I'll take the job", "Yokuda");
  - 395 `$` entries: Cyrus's log entries (`$003` "Kotaro says Draggin' Tale on town
    square...") and action prompts ("Talk to Favis", "Sublimate Hist sap with
    salamander");
  - 13 examine labels and 4 mode messages.

  Skyrim's player dialogue has no voice of its own. Cyrus's recorded lines can still
  play as sounds when he speaks: in a conversation, ahead of the speaker's response,
  as TamrielMerge's scripts already do outside dialogue (`RGLines`). That keeps his
  voice instead of dropping it; TamrielMerge left his dialogue lines silent.
- **Effects:** `RgSfx`. Keep loop flags; stereo effect 3 is averaged to mono, as
  TamrielMerge found.
- **Music:** CD-audio tracks 2-7 of the play disc. Decoding is trivial (raw 44.1 kHz
  stereo PCM). Which track plays where is still to be found; check SOUP functions and
  MENU.INI before inventing a music type mapping.
- **Movies:** the ten Smacker story movies (MENU.INI `movie_name[n]`) need Bink for
  Skyrim, through RAD's free encoder, which we do not ship. A later phase; until then
  `QueueMovie` does nothing and is counted.

## <a id="not-ported"></a>What we do not port

These are TamrielMerge's own design, or user requests made there; none is Redguard's
behavior:

| TamrielMerge | Why not |
|---|---|
| `RgWarp` (stretches the island's open land) | a taste change; we keep source scale |
| `RgHolds`, `RgMooring`, `ShipModel` (a downloaded ship replaces Redguard's boats, with holds and gangplanks) | Redguard's own boat models are converted like any model |
| Scale2x, generated normal maps, AI upscaling | invented detail |
| `TMStoryOrder`, travel between games, era plugin | their multi-game framework |
| their navmesh (`NavmeshBuilder`, `BridgeGaps`) and LOD writers | our navmesh generator and `create_lod.py` do this; their notes on Redguard's 16-32-unit risers and door leaves cutting corridors are useful input |
| `TMRgOpening` | try START.RGM's own scripts first |

<a id="reference-retired"></a>**TamrielMerge as a reference (decided 2026-12-15).**
The only piece of it still to port is `RgMovies` (QueueMovie's ten story movies and the
intro, from the CD's Smacker files to `.bik` with their lines drawn on). After that,
stop consulting it for this project: Redguard's own data, UESP and in-game tests are
the sources. Its design decisions have proven wrong as often as right (log stages
numbered by first use, scripts polling every frame and calling one shared quest for
every flag, line-ups that never released the player, ropes needing a precomputed
landing), so its docs are not evidence. Still open to re-check against Redguard's own
data: its script-light values and the hanging limits. Already ported: ropes (redesigned: hold, climb,
pump, leap; no landings), screen pictures, menus, use items, sounds, start.

## <a id="phases"></a>Phases

Each phase ends with in-game proof on a headless instance (the `test-instances` and
`proof` skills). Cases are `.tes4test` files under
`tes_runtime/tes/testdata/quests/redguard_main/`; the format is not game-specific.

1. **Readers and a dump tool.** *Done 2026-12-14* for media, models, archives,
   palettes, banks, land, scenes and WORLD.INI
   ([commentary](../commentary/tes4_export_redguard.md)); the script, RTX and SFX
   readers come with their phases. Port the readers into `tes4_export/redguard_*.py`.
   Add `tools/redguard/rg_dump.py` (scene, model, script and RTX dumps; listed in
   `python_tools.md`). Unit tests read the installed game; counts go in the commentary
   doc. No game yet.
2. **World.** Cells, worldspaces, terrain, statics, lights, models, textures, load
   doors. *In progress 2026-12-14:* all 21 interiors (centered on the origin) and all
   5 worlds load in game with their models, lights and terrain
   ([records](../commentary/tes4_export_redguard.md#export),
   [worlds](../commentary/tes4_export_redguard.md#worlds)), with
   [ground blending](../commentary/tes4_export_redguard.md#ground-blending) and
   [load doors](../commentary/tes4_export_redguard.md#doors) (2026-12-14),
   [cell names](../commentary/tes4_export_redguard.md#cell-names) and
   [navmesh](../commentary/tes4_export_redguard.md#navmesh) (2026-12-15); inland water is
   still to come. The world keeps Redguard's own scale (no stretch). Proof: arrive at the Stros M'Kai docks, walk into the Draggin Tale and back,
   `tfc` shots of the harbor and an interior beside Redguard screenshots.
3. **Items and actors.** Needs decision 4. Proof: people stand where Redguard places
   them; items can be picked up and read. *Records done 2026-12-15*: every ITEM.INI
   index has a record (gold, weapons, 17 ALCH, 19 BOOK, 9 KEYM, 34 MISC), 58 with
   Redguard's model. Still to come: placed items, the player's starting inventory
   (`player_total`), the torch, and usable items' use scripts (with the scripts).
4. **Dialogue and log.** Proof: a full conversation with a voiced speaker (Brennan or
   Favis), a flag set by one conversation opening a topic in another, a log entry
   added. *Done 2026-12-15* ([commentary](../commentary/tes4_export_redguard.md#dialogue)):
   32 actors, 1,745 topics, 2,712 responses, 3,232 voiced lines; cases
   `redguard_main/0100_tobias` (Tobias's greeting, reunion, Iszara and the temple,
   log stages 47510 and 48240) and `0200_nidal` (Iszara, Kithral, a sub-menu's Back,
   stages 47950 and 47940) pass in one run from `--cell RGTAVERN`. The 6 talkers with no person record (CV_PASS
   the caverns' door, PARROT, VILEKID, VR_GARD1/2, YAELIISL) wait for the scripts; 26 `AtNodeMarker` tests
   are assumed false until markers are exported.
5. **Scripts.** Translate, compile, attach. Proof: a lever puzzle and a scripted door;
   coverage counts (native / approximate / no effect) recorded in the commentary doc.
   *In progress 2026-12-15* ([translation](../commentary/tes4_export_redguard.md#papyrus),
   [attachment](../commentary/tes4_export_redguard.md#script-attachment)): 1,632 programs as
   904 scripts, all compiled with the engine; 2,938 carriers (people, props as activators,
   markers) and the RGScripts quest attached; camera shots do nothing for now (user,
   2026-12-15). In game the tavern's and temple's scripts run (program counters advancing),
   the docks' arrival locks Cyrus out and lets go, and the dialogue cases pass 3/3 in one
   run with a talker's script held while it talks
   ([why](../commentary/tes4_export_redguard.md#talker-hold)). Attached since
   ([commentary](../commentary/tes4_export_redguard.md#script-menus) and the sections
   after it): 745 sound effects, 48 menu pages, 17 use items, 20 screen pictures,
   62 script lights, 78 named objects' carriers, the movement quest (29 ropes, 27 to hold; ledge
   climbing removed 2026-12-18: [no ledges](../commentary/tes4_export_redguard.md#no-ledges)), and the new-game start (the law quest was removed 2026-12-16: the guards' own scripts hold the law).
   In game: the DRINT lever `DR_LVRD1` lines Cyrus up and rotates and returns, Cyrus
   takes hold of a catacomb rope, pumps it and leaps to the next
   ([ropes](../commentary/tes4_export_redguard.md#movement)), the
   line-up lets go of him (line-ups were removed 2026-12-16:
   [no acting](../commentary/tes4_export_redguard.md#no-acting)), and scripts poll at
   most once a second ([tick rate](../commentary/tes4_export_redguard.md#tick-rate)):
   the lever pulls in about 4.6 s (was 11-14 s).
6. **Opening, ropes, sounds, music, movies,** then the main quest's cases.

Navmesh for every phase from 2 on uses our generator; follow the `navmesh` skill's
rules.

## <a id="size"></a>Size of the port

| Piece | TamrielMerge lines (C#) | Port |
|---|---|---|
| Format readers (RgModel.cs, RgTextures.cs, RgRtx.cs, RgScript.cs) | ~1,080 | verbatim into Python |
| Item and actor tables (RgItems.cs, RgActors.cs) | ~590 | the tables and rules; record output rewritten as export text |
| Dialogue analysis (RgDialogue.cs, first half) | ~320 | verbatim |
| Dialogue emitter | (~320 in Mutagen) | rewritten as TES4 export |
| SOUP translator (RgPapyrus.cs) | 884 | verbatim |
| Script context and properties (RgScripts.cs, part) | ~700 of 1,077 | rewritten against the exporter |
| Terrain tile mix (RgTileMix.cs) | 160 | verbatim |
| Papyrus engine (TMRg*.psc) | 4,381 | shipped with six edits (camera shots, TMStoryOrder, talker hold, line-up release, tick rate, flag reads) |
| Model writer (4.0.0.2 NIF) | (235 in nifly) | new, small: our converter does the rest |
| Importer: script keys to VMAD, float arrays | none | new, ~60 |
| Later: ropes (RgEngine.cs), movies | ~510 | port when reached |

Not needed from us: navmesh, LOD, collision, shader and morph conversion, voice
encoding, lip sync, BSA packing, the test harness. Those are the stages we already
have.

## <a id="open"></a>Open questions

- **`fxart\`:** does the Glide build's art (`TEXBSI.###`, its own ROBs) carry better
  textures than `3dart\`'s software banks? TamrielMerge reads only `3dart\`. Compare a
  few images before Phase 2 picks one.
- **Music:** where Redguard chooses its CD tracks.
- **Negative lights:** 760 of 1,441 active MPSL lights subtract light (TamrielMerge's
  count). Skyrim has no negative light. Measure whether dropping them changes interiors
  visibly before choosing.
- **Decision 4** (stand-ins) needs your answer before Phase 3.
