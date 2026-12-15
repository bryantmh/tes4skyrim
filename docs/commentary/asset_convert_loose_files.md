# Loose files: which ones a plugin owns

**Code:** `asset_convert/sources/asset_refs.py` (what a plugin names, collected
by the export), `asset_convert/sources/loose_assets.py` (ownership),
`asset_convert/sources/source_view.py` (`settle`, which computes it once per
export and keeps it), called from the Export step (`export_sources.settle_sources`).

Plan this implements: [source_view.md](../plans/source_view.md) phases 1 and 6.

## Why ownership is needed

A game's Data folder is shared. Every installed mod writes its loose files
into the same `Meshes\`, `Textures\` and `Sound\` trees, so a file being on disk
says nothing about which plugin it belongs to. Measured 2026-12-12 in the
registered Data folders:

| Folder | Loose meshes | Loose textures |
|---|---|---|
| Oblivion | 4,669 | 14,258 |
| Nehrim | 2,850 | 5,759 |
| Morrowind | 35,480 | 16,071 |
| Fallout New Vegas | 21,133 | 61,203 |

Before this, a plugin from a Data folder converted only what its claimed
archives hold (and, for Morrowind, the loose sounds its SOUN records name).
Loose files it depends on were dropped, and loose files the game loads in
place of an archived copy were ignored:

| Plugin | Named files that exist only loose | Loose files overriding its own archives |
|---|---|---|
| Nehrim.esm | 0 | 10,294 (1,996 of them named by its records) |
| Morrowind.esm | 4,648 (mostly creature sounds) | 7,099 (2,974 named) |

Archives stay owned by name through the archive-claim table in
`bsa_extract.py`; that is a separate question
([merged-archives](asset_convert_mod_ingest.md#merged-archives)).

## The rule

A loose file belongs to the plugin when any of these holds:

1. **It overrides a path in an archive the plugin claims.** The engine always
   loads the loose copy (user decision 2026-12-13: loose wins, always).
2. **The plugin names it and no master names it or ships it in a claimed
   archive.** "No master" keeps an expansion from re-shipping its master's
   files. A master that was never exported contributes nothing, so a
   standalone plugin owns everything it names.
3. **It is in the plugin's own voice folder**, `sound\voice\<plugin>\`. The
   engine finds voice files by that folder name, not by a record path.
4. **It is a texture an owned mesh names** and nothing above claimed it (the
   texture closure, below).

Morrowind's `sound\vo\` is never copied as sound effects: Morrowind finds voice
by race and sex folder, and `stage_voices` stages it per speaker
([morrowind-barks](asset_convert_audio.md#morrowind-barks)).

## <a id="what-a-plugin-names"></a>What a plugin names

The export reads every record of a plugin anyway, so it collects the paths as it
formats them and writes `_ASSET_REFS.txt` beside the record dumps. For TES4,
Fallout 3 and New Vegas this happens in the export's worker pool (one pass over
the source, no second parse); for Morrowind, over the records `read_file`
already parsed.

A path is any string in any subrecord, script text included, that ends in an
asset extension (`asset_refs.EXTENSIONS`). This is read from the **source
binary**, not from the record dumps, because the dumps do not carry every path:
Morrowind BODY records are not exported at all. In one Morrowind total
conversion with 1,509 loose meshes, records in the dumps named 616 and naming
rules explained 358; most of the other 536 were body-part meshes.

Taking every subrecord rather than a list of fields keeps the rule the same for
every game and every record type, without a per-game field table to maintain.
A raw byte check (`_RAW_EXT`) skips subrecords with no asset extension, so
binary data is never decoded.

Three shapes need care:

- **Script text.** A path can follow a command without quotes
  (`StreamMusic Special\a.mp3`), so each suffix after a space is also kept.
  Only names that exist in the index ever resolve.
- **Names relative to the record's model folder.** A creature's body parts
  (`NIFZ`) and animations (`KFFZ`) are bare file names, so every bare name in a
  record is also joined to each folder the record's other paths sit in
  (`record_refs`).
- **Folder references.** A TES4-family SOUN whose `FNAM` has no extension names
  a folder of variants (`fx\npc\jiggylag\injured\` in Oblivion.esm; Nehrim and
  New Vegas have them too). The folder is stored with a trailing backslash and
  owns the files directly in it, as the importer expands it
  ([anam-paths](tes5_import_sound.md#anam-paths)).

**An export from before the collection** has no `_ASSET_REFS.txt`. The first
extract that needs it (the plugin's own, or a dependent's for its master)
reads the binary once (`asset_refs.ensure`), decoding in the code page the
export recorded, and writes the file, so later runs read it. Without this a
master read as naming nothing, and its dependent claimed the master's files:
Tribunal.esm took 109 named files against an old Morrowind.esm export and 63
once Morrowind.esm's 282 KB list was collected; the 46 it had wrongly copied
were removed as stale.

Each path is stored as written, normalized, and never resolved: where it lives
(`meshes\`, `textures\`, `icons\`, ...) is decided when it is looked up
(`loose_assets.rooted`), from its extension unless it already starts with a top
folder.

## <a id="naming-rules"></a>Naming rules

Files the engine loads for a named file without any record naming them
(`asset_refs.variants`):

| Game | Named | Also loaded |
|---|---|---|
| all | `x.tga`, `x.bmp` texture | `x.dds` |
| Morrowind | animated model `d\m.nif` | `d\xm.nif`, `d\xm.kf` |
| TES4, FO3, FNV | model `m.nif` | `m_far.nif` (distant copy), `m.egm`, `m.tri` (FaceGen) |
| TES4, FO3, FNV | texture `t.dds` | `t_n.dds`, `t_g.dds`, `t.egt` |

An extra candidate that does not exist costs nothing: ownership only ever takes
files present in the index.

## Texture closure

Textures are mostly named inside meshes, not records. Loose textures that no
rule above claimed and no master claims are looked for in the bytes of every
mesh the plugin owns: its owned loose meshes, plus its claimed archives' meshes,
read in place.
A NIF stores a path with a 4-byte length in front, and the low byte of that
length can be a printable character, so each match is tried whole and without
its first character. The scan is skipped when no such textures exist.

## What the index takes

The loose index takes exactly what archive extraction takes
(`bsa_extract.should_extract_file`) and only files with an extension. The
first Nehrim build copied 2,778 files that are neither assets nor extracted
from archives: a mod manager's `__folder_managed_by_vortex` folder markers and
`.lip` files in the voice folder (Nehrim's voice archive holds `.lip` files
too, so they had counted as archive overrides). The rerun removed them as
stale, and the packed output was unchanged by it.

## Measured (2026-12-13)

| Plugin | Archive overrides | Named | Mesh textures |
|---|---|---|---|
| Nehrim.esm | 7,904 | 282 | 28 |
| Tribunal.esm | 636 | 63 | 24 |

Of Nehrim's overrides, 7,834 differ from the archived bytes: an installed
texture and mesh set, 2,492 voice files and more. The converted
`castlewall02.dds` is now byte-identical to the loose file (2,796,344 bytes,
2048×2048) instead of the archived one (699,176 bytes, 1024×1024).

## Case

Every lookup goes through `loose_index`, built from real directory listings and
keyed by `asset_refs.normalize` (lowercase, single backslashes). A file is
always opened by its real name from the index, so ownership does not depend on
the filesystem folding case and works the same on a case-sensitive filesystem.

## Kept, not copied

Owned files are not copied anywhere. `prepare` writes the owned loose keys to
`_LOOSE_OWNED.txt` beside `_ASSET_REFS.txt`, and every stage reads the file
where it lies, through the plugin's source view. The music folder belongs to
the masterless plugin alone (no record names a music file; a shared Data folder
holds several plugins beside one `Music` folder).

**A view can be built during the plugin's first export**, before
`export/<plugin>/` exists: the TES3 exporter's hybrid check of a creature model
(`morroblivion.owns`) reads through the source view. `asset_refs.ensure` then
reads the binary and `write_owned` makes the folder, as `archive_defects`
already does. Before, `ensure` skipped a missing folder, so the set came out
empty and the write crashed; plugins that claim an archive never saw it,
because `archive_defects` made their folder first. `ma_script_base.ESM` (Myar
Aranath's German master, no archive of its own) failed its first export this
way, 2026-12-15.

An older build's extracted or copied files under the asset folder are deleted
by `prepare` when their bytes equal their source in the view; a file a stage
wrote differs from its source, or has none, and stays. Its bookkeeping
(`.bsa_extract_manifest.json`, `.loose_copies.json`) goes too. The Morrowind
patch still copies the gap sounds it ships (`loose_assets.copy_keys`).
