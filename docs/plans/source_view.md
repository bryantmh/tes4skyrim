# Plan — Convert loose files, read assets from the source instead of `export/`

**Status: PLAN.** Nothing built. Measurements and the code census below are from
2026-12-12.

Two goals, one mechanism:

1. **Loose files convert.** A plugin whose meshes and textures sit loose in a
   shared Data folder gets them converted, with no zip.
2. **`export/<plugin>/{meshes,textures,sound,music,trees,misc}` goes away.**
   Every stage reads a plugin's assets straight from where the game reads them:
   a loose file, or an entry inside an archive. `export/` keeps only what we
   produce ourselves.

The mechanism is a per-plugin **source view**: one ordered stack of layers that
answers "what are the bytes of `meshes\x.nif` for this plugin" the way the engine
would, plus an ownership rule that says which files the plugin ships.

---

## What stays as it is

- **The archive-claim table** (`_EXTRA_BSA_BASES`, `_MERGED_DLC_BSA_BASES`,
  `_SUPPRESSED_BSA_BASES` in `asset_convert/sources/bsa_extract.py`). It answers
  *which plugin owns an archive*, which the game's ini archive list cannot:
  that list is game-wide, so every plugin in a folder would claim every archive.
  That over-claim already happened once
  ([who-owns-a-mesh](../commentary/tes4_export_morrowind.md#who-owns-a-mesh)).
  Archives also belong to plugins they are not named after (Shivering Isles in
  `Oblivion.esm`, TTW and `Update.bsa` in `FalloutNV.esm`, a total conversion
  using vanilla archives with no master)
  ([merged-archives](../commentary/asset_convert_mod_ingest.md#merged-archives)).
- **A claimed archive is owned whole.** It carries files no record names, which
  the engine finds by naming convention or by scanning a folder (`x*.nif`/`.kf`,
  first-person animations, `_far.nif`, menus). Ownership by what records name
  applies to **loose** files only.
- **Record dumps and caches** stay in the record folder: `*.txt`,
  `_HEADER.txt`, `textures_used.txt`, `overlay_diffuses.txt`, `cell_index.sqlite`,
  `collision_cache.bin`, `mesh_bounds_cache.json`, `navmesh_geom_cache`, and the
  rest. They are parsed or computed data, not copies of the source.

## Case and Linux

Linux filesystems are case-sensitive. The games are not: a record naming
`R\Mount.NIF` loads `r/mount.nif`. So no lookup may depend on the filesystem
folding case (building `Path(root) / rel` and calling `is_file()` works on
Windows only).

- **Every file lookup goes through the view's index.** The index is built from
  real directory listings and archive name tables. It maps a normalized key
  (lowercase, backslashes, unrooted) to the real on-disk name or archive entry.
  The lookup is then an exact match on that key, and the file is opened by its
  real name. This is how `output_files.rel_key` already works.
- **Two real names that differ only in case** (possible on Linux) are reported
  as a conflict and resolved by layer order, never by whichever the OS lists
  first.
- **Tables keyed by name** (the archive-claim tables, plugin stems) hold one
  normalized form, and the lookup normalizes the same way, so there is exactly
  one comparison rule.
- **Tests run the index on a case-sensitive temporary tree** (mixed-case names,
  queries in other cases), so a Windows-only lookup fails on Windows too.

## Bug to fix first (phase 0)

`_EXTRA_BSA_BASES` is looked up with `stem.lower()`, but its two Arktwend keys
are mixed case (`"Arktwend_English"`, `"Arktwend 2.0.0 (DE)"`). Measured:
`'arktwend_english' in {'Arktwend_English': ...}` is `False`, so neither row has
ever matched. Normalize the keys with the same function the lookup uses, and add
a test asserting every key in all three tables is already in normalized form.

---

## Design

### 1. The source view

`asset_convert/sources/source_view.py`, one object per plugin per run.

Layers, highest priority first:

| Layer | Contents | Owned by this plugin |
|---|---|---|
| derived | files our own stages generate from source (see §5) | yes |
| loose | the plugin's Data folder, loose files | only files the ownership rule (§2) gives it |
| claimed archives | `get_bsa_files(...)`, in the table's probe order, later overriding earlier | every entry |
| imported mod | a folder or `.zip` read in place; a `.7z`/`.rar` extracted once (§6) | every file |
| masters | each master's view, recursively, in header order | no (lookup only) |

API (the sites in the census need exactly these):

- `exists(rel)`, `read_bytes(rel)`: a named lookup (census pattern B).
- `iter_owned(prefix, exts)`: the plugin's own files under a prefix, for stages
  that enumerate a tree to decide what to convert (pattern A).
- `materialize(rel) -> Path`: a real file for a subprocess or native exe
  (pattern C). A loose file returns its own path. An archive entry is written
  once per run into a temporary folder and removed at the end of the run.
- `owner(rel)`: which plugin in the chain owns a path. This replaces
  `master_texture_roots`, `borrowed_roots`, `extra_textures` and
  `record_chain_for_assets` walking folders.
- `digest(prefix)`: a stamp input built from the index (path, size, mtime of
  each loose file; archive path, size and mtime), replacing
  `stage_stamp.tree_digest`'s walk.

Archive reading reuses what exists, folded into one module (no duplicated
reader): the TES4/5 archive member reader in `output_files.py` and
`bsa_extract_morrowind.read_index`/`read_entry` for TES3.
`morrowind_assets.py` (on-demand vanilla Morrowind meshes, cached in
`export/morrowind_assets/`) becomes a master layer of the same view and is
deleted.

Indexes (archive name tables, loose file walk) are built once per run and
shared with worker processes ([import once per run](../commentary/performance.md#import-once-per-run)).
Workers read an archive entry by offset; pyffi reads a NIF from a stream, so a
NIF never needs to be on disk for the Python stages.

### 2. Loose-file ownership

Generalizes `owned_sounds` (`bsa_extract_morrowind_sounds.py`) and
`morrowind_sound_scope.py`, which already do this for Morrowind sounds. Those
two become callers of the general rule.

**A plugin owns a loose file when it names the file and no master names it.**
Unconverted masters contribute nothing, so a masterless plugin owns everything
it names.

"Names" is collected from the **source plugin binary**, not from `export/*.txt`.
The dump is incomplete for this: Morrowind BODY records are not exported. In one
measured plugin (a Morrowind total conversion, 1,509 loose meshes), records in
the dump named 616 and engine conventions explained 358. Most of the other 536
were BODY part meshes.

The reference set per plugin:

1. **Record path fields.** Every subrecord xEdit types as a file path, per
   game, taken from `references/xEdit/Core/` definitions rather than a
   hand-written list: models (`MODL`, `MOD2`–`MOD4`, `MODB`), icons (`ICON`,
   `MICO`, `ITEX`), textures (`LTEX`, `BSGN.TNAM`, `TXST`, `CLMT`/`WTHR`,
   `EFSH`, `REGN`), sounds (`SOUN`), and the rest xEdit lists.
2. **Script literals.** Paths named in script text: `StreamMusic`, `PlayBink`,
   `Say`, and their TES4/FO equivalents. `script_convert` already parses these;
   reuse its tokenizer.
3. **Engine conventions**, one documented function per game, each with its
   source cited (OpenMW for Morrowind, the FNV decomp for FO3/FNV,
   `Oblivion.exe` or xOBSE for Oblivion):
   - Morrowind: the `x` animated model and `.kf` beside an animated model, and
     an icon/texture named `.tga`/`.bmp` resolving to `.dds`. In the measured
     plugin, 19 loose icons matched by exact name and 137 by stem.
   - Oblivion/FO3/FNV: `_far.nif`; FaceGen `.egm`/`.egt`/`.tri` beside head
     meshes; texture siblings `_n`, `_g`, `_m`, `_e`; `IDLE` animation files;
     SpeedTree `.spt` leaf textures.
4. **Mesh closure.** Textures a mesh names. The mesh stage already harvests
   them (`textures_used.txt`). The texture stage consumes that harvest plus the
   record-named and convention-named textures, so no separate NIF scan is
   needed.
5. **Folder-scanned assets.** Music, fonts, splash screens and menus have no
   per-file reference. They keep today's rule: the masterless plugin of the
   folder owns them (`_is_masterless`, `extract_loose_music`).

Precedence follows the engine: **an owned loose file overrides the same path in
an archive.** In the measured plugin, 205 loose textures, 4 meshes and 1 icon
override vanilla archive entries. See decision D1 for files a plugin does not
own.

### 3. What each stage enumerates

Today a stage converts "every file in the extracted tree". After this, it
converts "every file the plugin owns", from `iter_owned`:

| Function | File | Becomes |
|---|---|---|
| `_collect_nifs` / `batch_convert` | `nif/nif_batch.py:171`, `:368` | `iter_owned('meshes', .nif)` |
| `_copy_tree` (textures) | `asset_pipeline.py:516` | owned textures, closure of §2 |
| `convert_spt_directory`, `tex_index` | `speedtree/spt_converter.py:579`, `:116` | `iter_owned('trees', .spt)` |
| `convert_sounds`, `_voice_folders`, `_voice_decoder` | `audio/audio_converter.py:465`, `:861`, `:632` | `iter_owned('sound')` |
| `_music_sources` | `audio/music_convert.py:222` | `iter_owned('music')` |
| `_creature_folders` | `havok/creature_pipeline.py:531` | `iter_owned('meshes/creatures')` |
| `remove_stale_splits` | `havok/creature_split_morrowind.py:529` | derived layer (§5) |
| `scan_marker_nifs` | `nif/furniture_markers.py:350` | `iter_owned` + masters |
| `tree_digest` | `sources/stage_stamp.py:55` | `digest` |
| `_count_tree`, `capabilities_for` | `sources/mod_ingest.py:902` | view counts |

For a claimed archive the owned set equals today's extracted set, so output must
not change. For loose files the owned set is new: that is goal 1.

### 4. Census of what reads the extracted trees

Read-only survey of pipeline code, 2026-12-12. Pattern A means it enumerates a
tree. Pattern B means it looks up named paths. Pattern C means it hands a path
to a subprocess or native exe.

| Pattern | Sites | Examples |
|---|---|---|
| A, enumerate | 23 | `nif_batch`, `_copy_tree`, `spt_converter`, `audio_converter`, `music_convert`, `creature_pipeline`, `furniture_markers`, `say_durations`, GUI `eta.py`/`config.py` |
| B, named lookup | 32 | `shaders.resolve_source_texture`, `morroblivion_hybrid`, `hair_plan`, `book_inam`, `npc_face_morrowind`, `weather_effect`, `collision_extract.scan_door_axes`, `note_falloutnv` |
| C, real file needed | 5 | `spt_engine_dump.exe` (`.spt`), ffmpeg/xWMAEncode/lip generator on sound, voice and music |

The only native code that opens a source asset is `spt_engine_dump.cpp`.
`nifgeom`, `navgrow` and the launcher open no mesh or texture path.

**Writes into the extracted trees outside the extract stage** (each needs a new
home before the trees can go):

- `creature_split_morrowind.split_creatures`: writes split skeletons, bodies
  and `.kf` into the source mesh tree, and runs `rmtree` there.
- `spt_engine_geom`: dump cache in `trees/spt_engine_dumps/`.
- `morrowind_patch._extract_one`, `_stage_bark_voices`, `_copy_gap_sounds`:
  stage the compatibility patch's assets.
- `hand_pairs.split_models`: writes split halves into the patch's meshes.
- `morroblivion_hybrid.remove_copies`, `morrowind_armor.assemble_armor`:
  delete files from the tree.
- `skyb_retarget/build.py:97`: `rmtree` of `meshes`.
- `convert.py --fresh` and `_source/.base_plugins`.

About 15 `tools/` scripts also read the trees (`parallax_check`,
`vanilla_swap_review`, `spt_leaf_tex_audit`, `kf_animation_explorer`,
`nif_analyzer`, and others). `tools/esm/migrate_group_layout.py` moves them.

### 5. The derived layer

Files our stages generate from source go into `export/<plugin>/_derived/`.
This layer sits on top of the view, so later stages see them as ordinary files.
This covers the Morrowind creature splits, assembled armor, hand pairs and the
SpeedTree dump cache. A deletion today (`remove_copies`, the stale copies
`assemble_armor` unlinks) becomes an exclusion recorded in the derived layer,
never a write to the source.

The compatibility patch has no source plugin to read from. Its staged assets
*are* its source, so they stay where they are and register as the patch's
imported-mod layer.

### 6. Imported mods

| Source | Read |
|---|---|
| Folder | in place, as a loose layer it owns whole |
| `.zip` | in place: each member is compressed on its own, and stdlib `zipfile` reads one directly |
| `.7z`, `.rar` | extracted once into `export/<mod>/`; solid archives make reading one member cost decompressing everything before it |

`_source/` keeps a full copy of every imported archive today (1.0 GB in one
measured mod). For a folder or zip it is replaced by the recorded original path.
For `.7z`/`.rar` the extracted tree is kept and the archive copy is dropped (D3).

---

## Phases

Each phase ends with targeted tests, a build of the stages it touches, and an
A/B of `output/` against the previous build, made on scratchpad copies (never
overwriting the artifact under test). A claimed-archive plugin must come out
byte-identical. Any difference is listed and explained. A/B plugins: per game,
the smallest plugin that exercises the stage, plus one plugin with loose files
per game.

0. **Table key fix** (above).
1. **Loose ownership, still extracting.** Build the reference collector (§2) and
   have the extract stage copy owned loose meshes and textures into the
   existing tree, as `copy_loose_sounds` does for sounds. Goal 1 ships here with
   no consumer changed. `owned_sounds` and loose music move onto the same rule.
   Measure per game: owned loose count, and loose files owned by nobody
   (listed, to catch a missing convention).
2. **Source view, read-only.** Build `source_view.py` with the archive readers
   folded in. Move the 32 named-lookup sites to it, along with
   `morrowind_assets.py` and the master-root helpers. The trees still exist, so
   each move is checked against them.
3. **Enumerating stages.** Move the 23 enumerating sites to `iter_owned`, and
   `tree_digest` to `digest`. Bump each stage stamp's version (its input
   changes).
4. **Real-file sites.** Move the 5 subprocess sites to `materialize`.
5. **Writers.** Move every writer listed in §4 to the derived layer.
6. **Stop extracting.** The extract stage builds only the indexes and the
   derived layer. Rebuilding a plugin deletes its old extracted trees, which
   frees the disk.
7. **Imported mods** (§6) and `tools/` (D4).

Docs: `docs/reference/pipeline.md` (export layout, extract stage),
`asset_convert_mod_ingest.md`, the sound-ownership section of
`tes4_export_morrowind.md`, and `python_tools.md` for every tool changed.

## Performance

Cold build gains: no write of the extracted trees. One measured mod: meshes
850 MB, sound 355 MB, misc 386 MB, music 85 MB, plus textures and a 1.0 GB
`_source` copy. Costs: Oblivion/FO archives compress per file, so a file several
stages read is decompressed several times. Measure total stage times before and
after phase 3. If a stage gets slower, give it a per-run decompressed cache
rather than restoring the extracted tree.

## Decisions for the user

| # | Question | Recommendation |
|---|---|---|
| D1 | A loose file in a shared folder overrides a path a claimed archive ships, and no plugin names it as its own (for example a texture replacer from another mod). Convert the loose copy (what the user's game renders), or the archive copy (reproducible across installs)? | Archive copy for files the plugin owns through an archive; loose only for files it owns by §2. Geometry that coordinates are measured against already reads the archived copy (`find_archived_mesh`). |
| D2 | Oblivion lets a newer archive override a loose file unless archive invalidation is set. Follow that, or always loose-first? | Verify the rule in `Oblivion.exe`/xOBSE before phase 1; ship whatever the engine does. |
| D3 | Drop the `_source/` archive copy for imported mods? | Yes: folder and zip are read in place; `.7z`/`.rar` keep their extracted tree. |
| D4 | `tools/` scripts that read extracted trees: move each to the view, or delete the unused ones? | Move what is used; list the rest for deletion. |
