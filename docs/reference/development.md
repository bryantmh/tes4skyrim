# Developing TESRACT

Running the converter from source and from the command line, what each step does, and where the code lives.

## Command line

To run from a source checkout instead of a release, double-click `TES Auto-Convert.cmd`: the first time, it
installs Python if needed and sets up a private `.venv`, then opens the same window (`python gui.py`). For the
command line, open a terminal in this folder and run `.venv\Scripts\activate` first, so `python` is the
converter's own.

### Run the full pipeline

```bash
python convert.py -f Oblivion.esm
```

With no `--*-only` flag, the default pipeline runs:

> **Export → Meshes → SpeedTrees → Creatures → Import → Sounds → Scripts**, then packs the BSAs

### Run a single step

Each `--*-only` flag runs exactly that step, then packs the BSAs when the step writes files they hold:

```bash
python convert.py -f Oblivion.esm --export-only        # Parse the source binary → text cache
python convert.py -f Oblivion.esm --meshes-only        # Convert NIFs + copy textures
python convert.py -f Oblivion.esm --speedtrees-only    # Convert SpeedTree (.spt) files
python convert.py -f Oblivion.esm --creatures-only     # Convert creature models & animations
python convert.py -f Oblivion.esm --import-only        # Build TES5 ESM/ESP from text cache
python convert.py -f Oblivion.esm --sounds-only        # Convert sound and voice files
python convert.py -f Oblivion.esm --scripts-only       # Transpile scripts → Papyrus
python convert.py -f Oblivion.esm --pack-only          # Pack output assets into Skyrim BSAs
python convert.py -f Oblivion.esm --pack-zip-only      # Zip plugin + BSAs → output/Finished Mods/
python convert.py --modify-body-meshes                 # Build the body slot patch (takes no -f)
python convert.py --modify-body-meshes --patch-game enderal  # ... for Enderal
python convert.py --modify-body-meshes --split-skyrim-gauntlets  # ... and make Skyrim's gauntlets a left and a right item
python tools/release/create_lod.py --worldspaces TES4Tamriel   # Bake distant LOD (no --worldspaces: all)
python tools/release/package_runtime_dll.py            # Build the TESRuntime mod folder
python tools/release/package_start_mod.py              # Build the TESGameSelect starter mod folder
python tools/release/make_enderal_select_esp.py        # Build Enderal's start mod (needs Enderal SE)
python tools/release/make_enderal_nehrim_esp.py        # Build Nehrim's leveling for Enderal (an install does this)
```

### Common options

| Flag | Description |
|------|-------------|
| `-f, --files FILE…` | Plugin(s) to process (default: all listed in the config) |
| `--data-dir PATH` | Data folder to read plugins from, when two installs have a plugin of the same name |
| `--output-dir PATH` | Output directory (default: `output/`) |
| `--config PATH` | Path to `conversion_config.json` |
| `--keep-loose` | Keep the loose copies of packed files after packing |
| `--only NAME…` | With `--creatures-only`: only these creature folders (e.g. `rat mudcrab`) |
| `--mesh-subdirs SUB…` | Limit mesh conversion to folders or single meshes under `meshes/` (e.g. `architecture dungeons/caves/triggers`) |
| `--skip-hair` | Skip the hair baking pass after mesh conversion |
| `--import-mod ARCHIVE…` | Add a mod archive or folder as a source, then exit (`--list-mods`, `--remove-mod` manage them) |

`python convert.py --help` lists the rest.

### Tests

```bash
python -m pytest tests/<file>.py
```

Only the test suite needs [pytest](https://pytest.org/) (`pip install pytest`); a conversion never uses it.
A few `tools/` analysis scripts need extras nothing else does: `pefile` and `capstone` (exe disassembly),
and `pywin32` for `game_bridge/test_protocol.py`. Install those only if you run those scripts.

---

## Pipeline phases

These are the steps a conversion runs, in order:

| # | Phase | What happens |
|---|-------|--------------|
| 1 | **Export** | Parse the source binary into a per-record-type KEY=VALUE text cache (`export/<name>/`). A pure dump — no transformation. |
| 2 | **Meshes** | Convert source NIFs → Skyrim NIFs and copy textures, reading them straight from the source game's BSA archives. |
| 3 | **SpeedTrees** | Procedurally rebuild `.spt` trees as Skyrim flora NIFs. |
| 4 | **Creatures** | Convert creature models and animations (skeletons, ragdolls, behavior graphs). |
| 5 | **Import** | Read the text cache and write the Skyrim binary ESM/ESP — all record transformations happen here. |
| 6 | **Sounds** | Convert voice files to XWM and copy sound files. |
| 7 | **Scripts** | Transpile source scripts to Papyrus and compile. |

Morrowind-format plugins have no SpeedTrees or Scripts step. A run that converts anything ends by packing
the result into Skyrim BSA archives; that is not a step to choose.

LOD is **not** in that list. LOD tiles sit on a fixed grid shared by every plugin
that edits a worldspace, so baking them per plugin would generate each contested
tile once per plugin and then throw all but one away. It is a shared mod
instead (**Distant LOD**), baked once for the whole load order; its plugin order decides which plugin wins a
contested tile (defaults to your `plugins.txt` order).

> **Design principle:** the export is a *pure* dump of TES4 data — no type mapping, no path
> prefixing, no derived fields. **All** transformations live in the import and asset steps.

---

## Project structure

```
TESConversion/
├── gui.py                # TESRACT, the window (core/gui/)
├── convert.py            # Pipeline orchestrator (all phases, CLI)
├── tes4_export/          # Source binary → KEY=VALUE text export
├── tes5_import/          # KEY=VALUE text → TES5 binary import (all record transforms, navmesh)
├── asset_convert/        # Asset conversion
│   ├── nif/              #   NIF mesh conversion (strips, shaders, bones, particles)
│   ├── collision/        #   Havok collision and MOPP generation
│   ├── havok/            #   Creature skeletons, animations and behavior graphs
│   ├── character/        #   Armor and clothing retargeting, hair, faces
│   ├── speedtree/        #   SpeedTree (.spt) → Skyrim flora NIF
│   ├── audio/            #   Sounds, voice and lip sync
│   ├── lod/              #   Distant LOD
│   └── sources/          #   Reading BSAs, loose files and mod archives; BSA packing
├── script_convert/       # Script → Papyrus transpiler
├── native/               # C++ extensions (navmesh, mesh geometry, SpeedTree, head fitting) and the TESRACT launcher
├── tes_runtime/          # The SKSE plugins (TESRuntime)
├── TESGameSelect/        # The start mod
├── EnderalGameSelect/    # Enderal's start mod
├── EnderalNehrim/        # Nehrim by Enderal's progression
├── external/             # Third-party binaries & vendored code (see Credits & License in the README)
├── tools/                # Release, analysis and test utilities
├── tests/                # Pytest suite
├── docs/                 # Format notes and reference docs
└── conversion_config.json
```
