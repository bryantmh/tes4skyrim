<p align="center">
  <img src="docs/assets/banner.svg" alt="TES Auto-Convert — Gamebryo to Skyrim Conversion" width="720">
</p>

<p align="center">
  A complete pipeline for converting <b>Morrowind</b>, <b>Oblivion</b>,
  <b>Fallout 3</b>, <b>Fallout: New Vegas</b> and, experimentally, <b>Redguard</b> into
  <b>Skyrim Special Edition</b>: records, meshes, textures, collision,
  animations, sounds, dialogue, and scripts.
</p>

<p align="center">
  <img src="docs/assets/readme_img.png" alt="An Oblivion Vista" width="720">
</p>


---

**This project is pre-alpha. Expect issues.** Conversions are incomplete, and some features are only half implemented. Bugs are common across every stage, and output can change or break between releases. Updates will likely break your saves from converted games, so expect to start a new game after updating. Back up your saves before installing converted content.

---

> [!IMPORTANT]
> **No Bethesda assets are included in this repository.** This project ships only
> code. It reads the game data you already own, on your own machine,
> and performs every conversion locally. **Do not redistribute converted Bethesda
> assets.** If you want the converted mod, download this project and run it against
> your own legally-owned copies of the games.

---

## What it does

This is a full data-conversion pipeline. It takes an `.esm`/`.esp` (plus its BSA or loose file assets) and produces a working Skyrim mod. Plugin, meshes, animations, everything, ready to install with your mod manager. It's in early alpha with a long bug list, but every part of the conversion is handled in one package.

### Which games

Four source games are supported: **Morrowind**, **Oblivion**, **Fallout 3** and **Fallout: New Vegas**. Total conversions such as **Nehrim** and **Arktwend** are also supported. **Redguard** (1998) is **experimental**: it converts from its installed folder or its install disc as `Redguard.esm`, and its main quest is tested from the opening to the ending. The two side quests are untested.

Morrowind is the odd one out and has [its own section](#morrowind) below.

- **Record conversion** — Every record type is remapped to its Skyrim equivalent, with all the structural fixups Skyrim
  requires and the companion records it expects alongside them.
- **Creatures** — Creature records become real Skyrim actors: skeletons and skinned meshes are ported, animations are recompiled to Havok `.hkx`, and, since the source games have no equivalent, a full Havok **behavior graph is generated from scratch** per creature (locomotion state machine, ragdoll, attack events, foot IK) based on the original data instead of reusing a donor from Skyrim. There are still a lot of bugs here.
- **Mesh conversion** — Source NIFs → Skyrim NIFs (v20.2.0.7): NiTriStrips→NiTriShape, shader system upgrade, texture path rewriting, bone remapping, and root-node conversion. Only a handful of meshes are currently unsupported or buggy.
- **Havok collision** — Full rigid-body, constraint, and mesh-collision conversion with real MOPP generation via a bundled Havok bridge. No crash-prone collision like the original Skyblivion generator.
- **Skeleton retargeting** — Armor and clothing meshes are re-posed from the source
  skeleton onto the Skyrim skeleton using an animation-corpus + optimization solver. Weapons, armor, and clothing (including pants/greaves) are fully functional and wearable alongside your existing Skyrim outfits without major clipping, though a few meshes still clip slightly. The Body Slot Patch splits Skyrim's body so separate pants, pauldrons and single gauntlets hide only the part they cover.
- **Navmesh generation** — Skyrim has no equivalent to the older games' pathgrids, so navmeshes are built from scratch:  Collision is voxelized and triangulated per-cell into Skyrim `NAVM`/`NAVI` data using the original pathgrid as a guide so NPCs can actually path around the world. Could use a bit more refinement, but it mostly works well.
- **Particles, fire & animated objects** — Particle systems, flame nodes, flip-book fire, and keyframed collision are all converted to their Skyrim equivalents.
- **SpeedTree conversion** — `.spt` trees are procedurally rebuilt as Skyrim flora NIFs. The converter hooks directly into your Oblivion.exe so they are faithful replicas, but with leaves in an X shape instead of billboards.
- **Dialogue & quests** — Converted into Skyrim's branch/voice-type architecture, including voice-file renaming, topic/quest restructuring so NPCs greet and respond correctly, and barter/training menu hookup.
- **Scripts** — Source scripts are transpiled to Papyrus (`.psc`) source and compiled,
  which combined with the dialogue work means many quests are already playable.
- **Guns (Fallout)** — Guns get a purpose-built animation graph using faithfully converted animations, with reloading, iron sights, energy weapons, explosives, and more.
- **Sounds** — Voice and sound files are converted (via ffmpeg + xWMAEncode), and lip-sync
  tracks are generated for every transcribed line using the Creation Kit's LipGenerator
  (voice ships as `.fuz`). Expect the occasional silent line.

In short, this project aims to be nothing less than a complete, faithful conversion of these
games into Skyrim, and it's getting closer all the time. Contributions are very welcome, see
`TODO.txt` for the current bug list and roadmap.

---

## Morrowind

Morrowind converts from its own files like any other game here, with two differences.

**Dialogue runs natively.** Morrowind's conversation system is a searchable topic list with
its own filtering, journal and scripting language, none of which Skyrim can represent.
Rather than flatten it and lose most of it, this project runs the real thing: a port of the
[OpenMW](https://openmw.org/) dialogue engine and script interpreter, shipped in the
converter's SKSE plugin (`LegacyRuntime.dll`) with a Morrowind-style menu. It is set up automatically.
Morrowind's character sheet, level-ups and attributes come along too; they can be turned off in
`LegacyRuntime.ini` or the in-game settings page.

**Three modes.** Picking a Morrowind game in TESRACT asks which one to build:

| Mode | Objects come from |
|---|---|
| **Hybrid** (default) | Your own `Morrowind.esm`, `Tribunal.esm` and `Bloodmoon.esm`, wearing [Morroblivion](https://morroblivion.com/)'s improved models where each one was reviewed as better, and its furniture and grass. Needs `Morrowind_ob.esm` exported only, not converted; TESRACT offers to do that. |
| **Vanilla** | Your own converted `Morrowind.esm`, `Tribunal.esm` and `Bloodmoon.esm`, nothing else. |
| **Morroblivion** | Morroblivion, the fan remake of Morrowind in Oblivion, converted through the normal Oblivion path. |

Morroblivion mode needs a compatibility patch, which TESRACT builds for you from your Morrowind
`Data Files` (convert `Morrowind_ob.esm` first). Changing the mode later offers to rebuild it.

Morrowind's quests have no compass markers, as in the original. To add them (Morrowind, Tribunal, Bloodmoon,
Tamriel Rebuilt, Arktwend, Myar Aranath and Redguard), turn on **Generated Quest Markers** on the LegacyRuntime MCM page,
or set `Enabled = 1` under `[QuestMarkers]` in `SKSE\Plugins\LegacyRuntime\LegacyRuntime.ini`.

In Redguard, Cyrus says the lines you pick in his own recorded voice when your character is male, and people speak to a woman as
a woman. The first press of skip ends Cyrus's line, the next one the answer. **Cyrus Speaks** on the same MCM page switches his voice.

---

## Tested questlines

How many of each game's journal quests automated playthroughs have advanced. Each questline listed has at least one tested quest (tested / total); ✅ = the questline passes start to finish multiple times in a row. A questline's total includes branches one playthrough can't take (killing instead of sparing, alternate routes), so a complete run doesn't reach 100%.

An untested quest is not an unconverted one. Every quest in a game runs on the same converted dialogue, scripts, AI and navigation, so each passing questline also proves out the machinery the untested ones use. **Confidence** is how likely an untested quest in that game is to work: a game can be high confidence with a low percentage.

<!-- quest-coverage:start -->
| Game | Quests tested | Confidence | Questlines tested |
|---|---:|---|---|
| Oblivion | 20 / 218 (9%) | medium | ✅ Main quest 17/17, Thieves Guild 1/25, Daedric shrines 1/15, Misc 1/82 |
| Shivering Isles | 17 / 34 (50%) | medium | Main quest 17/19 |
| Nehrim | 8 / 84 (10%) | low | Main quest 5/44, Misc 3/40 |
| Morrowind | 154 / 632 (24%) | high | ✅ Main quest 48/104, ✅ Great House Hlaalu 31/31, ✅ Thieves Guild 30/31, ✅ Tribunal Temple 30/31, ✅ Daedric shrines 7/7, ✅ Vampire clans 6/13, Great House Redoran 1/39, Misc 1/111 |
| Tribunal | 31 / 59 (53%) | high | ✅ Main quest 21/31, Misc 10/28 |
| Bloodmoon | 36 / 68 (53%) | high | ✅ Main quest 18/44, ✅ Raven Rock 17/23, Misc 1/1 |
| Arktwend | 47 / 123 (38%) | high | ✅ Main quest 46/100, Misc 1/23 |
| Morroblivion | 1 / 599 (0%) | medium | Main quest 1/61 |
| Tamriel Rebuilt | 37 / 1,322 (3%) | high | ✅ Great House Telvanni 31/41, Misc 6/723 |
| Fallout 3 | 15 / 33 (45%) | medium | ✅ Main quest 14/14, Misc 1/19 |
| Fallout: New Vegas | 2 / 123 (2%) | low | Main quest 2/10 |
| Redguard (experimental) | 11 / 13 (85%) | medium | ✅ Main quest 11/11 |
| **All games** | **379 / 3,308 (11%)** | | |
<!-- quest-coverage:end -->

**Known blockers:**
- **Redguard:** Skyrim has no ledge climbing, so the catacombs need a Potion of Leaping, which Falicia sells for about 372 gold. Buy one before going in: a player who enters without one can get stuck there.
- **Shivering Isles:** two quests still fail in every full playthrough. *The Lady of Paranoia* stops after the torture scene, because Herdir doesn't follow the player into Anya's cell for her line. *Ritual of Dementia* stops at the ambush in the chambers, because the quest has already moved past the stage the ambush needs by the time the player gets there.

Details: [docs/audits/quest_test_coverage.md](docs/audits/quest_test_coverage.md).

---

## Quick start

### Setting up

1. **Install the Skyrim Special Edition Creation Kit**, free on Steam.
2. **Install [SKSE](https://skse.silverlock.org/)** by copying its files straight into your Skyrim folder.
3. **Install the [Address Library for SKSE Plugins](https://www.nexusmods.com/skyrimspecialedition/mods/32444)** with your mod manager.
   - **Older Skyrim versions** (SE 1.5.97, VR 1.4.15) also need the mod that lets them load plugins saved by
     Skyrim 1.6.1130 or later (header version 1.71), which every converted plugin is:
     - **SE 1.5.97: [Backported Extended ESL Support](https://www.nexusmods.com/skyrimspecialedition/mods/106441)**.
     - **VR 1.4.15: [Skyrim VR ESL Support](https://www.nexusmods.com/skyrimspecialedition/mods/106712)**, with
       [SKSEVR](https://skse.silverlock.org/) and the [VR Address Library for SKSEVR](https://www.nexusmods.com/skyrimspecialedition/mods/58101) it needs
       in place of the Address Library above.
   - **Recommended: [SSE Engine Fixes](https://www.nexusmods.com/skyrimspecialedition/mods/17230)**, both parts. A large converted game (Fallout 3, New Vegas) can fill Skyrim's built-in 2 GB memory heap and freeze on a loading screen; its memory patch removes that limit.
   - **Recommended: [Custom Skills Framework](https://www.nexusmods.com/skyrimspecialedition/mods/41780)**, which
     opens the perk trees of the skills Skyrim lacks (Unarmored, Guns, Energy Weapons, Explosives, Science,
     Medicine) from **More Perks** in the perks menu. Without it those skills still level, but have no perks.
     SE 1.5.97 needs [this build](https://github.com/Fuzzlesz/CustomSkills-1.5) and VR
     [this one](https://github.com/Domek97/CustomSkillsVR).
   - **Recommended: [SkyUI](https://www.nexusmods.com/skyrimspecialedition/mods/12604)**, for the in-game settings page (Mod Configuration, "Legacy Runtime"). Without it, everything still works and the settings are edited in `SKSE\Plugins\LegacyRuntime\LegacyRuntime.ini`.
4. **Download TESRACT:** on the latest [release](https://github.com/bryantmh/tes4skyrim/releases), under **Assets**
   click **TESRACT-&lt;version&gt;.zip**, then unzip it somewhere like your Documents folder (not `Program Files`).
5. **Double-click `TESRACT.exe`** in the unzipped folder.

TESRACT opens on **Dependencies** while Skyrim, SKSE or the Address Library is missing, and says what. It asks to download a free
Microsoft tool used for voice lines (xWMAEncode, which can't be bundled); say yes. Your conversions and
settings live in the same folder (`export/`, `output/`, `conversion_config.json`), so keep it when you update.

You'll want a strong PC: it was tested with 32 GB of RAM, and converting Oblivion uses about 16 GB.

### Converting

TESRACT walks through five steps, down its left side. **Dependencies**, below them, lists what it found on your PC
(Skyrim, SKSE, the Creation Kit, your mod manager) and the folders it uses.

1. **Settings** shows the in-game menus every converted game shares and lets you pick their look and icons, whether a new
   character picks a class and a birthsign, whose birthsigns, whether equipment wears out (Skyrim's too, if you like),
   and more. All but the birthsigns can be changed while playing, under Mod Configuration > Legacy Runtime (needs SkyUI).
2. **Choose** the game and plugins to convert. Your Oblivion install is found automatically; add Morrowind and
   Fallout installs with **Add a game**. For Redguard, pick its install folder (or the folder holding its
   install disc image, `.cue`/`.bin`; keep the play disc image beside it for the movies) with **Add a game**; it shows as its own game with one plugin,
   `Redguard.esm`. Out-of-date plugins start ticked, and the steps each one needs are picked
   for you (**Advanced** overrides them).
3. **Convert** runs it, with a timeline of every step and the log.
4. **Shared mods** builds the mods every converted game uses; **Build ready** builds whatever is out of date:
   - **SKSE runtime**: the converter's SKSE plugins. Converted games don't work without it.
   - **Body patch**: splits Skyrim's body into torso, legs and each hand, so converted armor pieces like
     greaves or a single gauntlet hide only the part they cover. Keep it last in your load order.
   - **Start mod**: the new-game menu where you pick which world to start in.
   - **Quest journal stage text**: click a quest objective in Skyrim's journal to read the journal text it
     had when it appeared, again to go back to the current text. Works with the vanilla journal, SkyUI and
     Quest Journal Overhaul; install it after your UI mod.
   - **Masters**: flags big converted plugins as masters. A plugin that is not a master has every reference
     always loaded, and past about a million of them the game hangs on the main menu.
   - **Distant LOD**: the distant view of the converted worlds, one mod for every worldspace.
   - Optional: **Oblivion UI** (message boxes and cursor in Oblivion's art, read from your Oblivion install), and
     two mods for [Enderal](#playing-inside-enderal).
5. **Install & play** installs every mod into Mod Organizer 2 or Vortex (hardlinked, so it costs no disk
   space on the same drive), or zips them into `output/Finished Mods/` for a manual install. Then start the
   game through SKSE (`skse64_loader.exe`, or your mod manager's SKSE button) and pick your world from the
   new-game menu.

Each converted game or mod is a folder in `output/`; the shared mods are `TESRuntime`, `Body Slots Patch`,
`TESGameSelect`, `Quest Journal Stage Text`, `AutoConvertLOD` (install it after the mods it covers)
and `Oblivion UI`. The rest of `output/` is working space.

If you'd like to use modded source-game models or textures, copy your modded files (`meshes/`, `textures/`)
into `export/<plugin name>/`: a file there wins over the game's own copy.

The Import step downloads a [prebuilt navmesh cache](https://github.com/bryantmh/tes4skyrim/releases)
automatically, which turns minutes of work into seconds. It only saves time and never changes the result.
To skip the download, untick **Advanced ▸ Navmesh ▸ Shared cache**. Offline, drop the release's `.zip` into
`navmesh_cache/`.

### Converting a downloaded mod

Drop a `.zip` / `.7z` / `.rar` or a mod folder on the **Choose** page, or use **Add mod archive** / **Add mod
folder**, and it becomes a source like any game in the list. Loose files, BSAs and nested archives are all
handled, and an installer with options asks which parts to use; nothing is written to your game install. A
mod with no plugin (a texture pack) imports too; the steps that need one are skipped.

A copy of the archive is kept under `export/<plugin>/_source/` so steps can be re-run after you delete the
download. **Manage added mods** removes them, with their converted output. If a master has not been converted
yet, the import says so.

### Updating

When a newer release is out, the footer shows **Update available**: Dependencies downloads it and replaces the
program files, keeping everything you made. The plugin list then marks exactly the steps the new version
changed, so only those run again.

### Starting a converted game

The intended way in is the **TESGameSelect** plugin (*Threads of Prophecy*), the **Start mod** above: a small
standalone Skyrim SE plugin built separately from the conversion itself. It takes over Skyrim's opening quest
so that starting a **new game** shows a menu asking which world to begin in: Skyrim, Cyrodiil, Vvardenfell,
Nehrim, Arktwend, the Mojave or the Capital Wasteland. Choosing Skyrim runs the vanilla Helgen opening
untouched; choosing a converted game hands off to that game's own character generation, with its real
starting equipment and start location. Games whose plugin is not in your load order are detected at runtime
and simply never appear in the menu, so any subset works. It also gives your character an Elder Scroll for
traveling between the games within one save.

Because it overrides `MQ101`, it conflicts with other alternate-start mods (Live Another Life, Skyrim Unbound,
Alternate Perspective) — use one at a time. See [TESGameSelect/README.md](TESGameSelect/README.md) for how it
works, configuring it, and rebuilding.

#### Playing inside Enderal

Converted games can also be played inside Enderal Special Edition, from the same output. **Choose** asks where you
will play Nehrim (Enderal is recommended); for any other game, press **Change** beside "Plays in Skyrim". Your answer
turns on the mods it needs, and **Install & play** has a Skyrim / Enderal switch showing what is left to install in
each. Enderal has its own start mod, `EnderalGameSelect`, used in place of `TESGameSelect`. **Nehrim in Enderal** makes Nehrim use Enderal's
leveling; its MCM page chooses between Nehrim's trainers and Enderal's training books. Both are new: starting,
leveling and traveling are tested, a whole playthrough is not.

Without the plugin, you can start a converted Oblivion game from the console instead:

```bash
setstage Charactergen 5
```
or simply teleport to the worldspace with a command like

```bash
cow tes4tamriel 20 20
```

### TESRuntime (SKSE plugins)

`TESRuntime` holds the converter's own SKSE plugins, one DLL each. They need
[SKSE](https://skse.silverlock.org/) and the
[Address Library for SKSE Plugins](https://www.nexusmods.com/skyrimspecialedition/mods/32444), and the game
launched through SKSE. They run on AE (1.6, 1.7), SE 1.5.97 and VR 1.4.15 (SKSEVR); on SE and VR the
converted plugins also need the ESL-support mod from [Setting up](#setting-up).

- **LegacyRuntime.dll**, needed by every converted game: jails, quest journals and alchemy apparatus that
  behave like the source games; Fallout 3 / New Vegas guns and terminals; Morrowind's
  dialogue, scripts and services, and the character sheet.
- **ArchiveLoader.dll**: loads a big converted game's extra `Part` archives.
- **CreatureRuntime.dll**: registers converted creatures' animations, so several mods can each add creatures
  without fighting over Skyrim's animation cache.
- **HavokWorldSize.dll** (below).

Settings are in `Data\SKSE\Plugins\LegacyRuntime\LegacyRuntime.ini`, or in game under **Mod Configuration ▸
Legacy Runtime** with SkyUI. Each plugin logs to `Documents\My Games\Skyrim Special Edition\SKSE\<name>.log`
(`Skyrim VR\SKSE` on VR). See [tes_runtime/README.md](tes_runtime/README.md) for the details and for building
them yourself.

#### HavokWorldSize

`HavokWorldSize.dll` stands on its own and is useful with any large worldspace. Skyrim's
physics only works within 64 cells of the world center — past that, NPCs bounce
in and out of the ground and you can't open doors or hit anything. Big
worldspaces like Tamriel Rebuilt go well beyond that, so this widens the limit.
Edit `Data\SKSE\Plugins\HavokWorldSize.ini` to change it (128 by default; use the
smallest that fits your worldspace).

#### Changing the gun keys

The reload key defaults to **mouse button 4** (the first side button) and the iron-sight (zoom) key to
**right mouse**. To change either use the in-game
settings page or edit LegacyRuntime.ini directly

---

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
python convert.py --modify-body-meshes --split-skyrim-gauntlets  # ... and make Skyrim's gauntlets a left and a right item
python tools/release/create_lod.py --worldspaces TES4Tamriel   # Bake distant LOD (no --worldspaces: all)
python tools/release/package_runtime_dll.py            # Build the TESRuntime mod folder
python tools/release/package_start_mod.py              # Build the TESGameSelect starter mod folder
python tools/release/make_enderal_select_esp.py        # Build Enderal's start mod (needs Enderal SE)
python tools/release/make_enderal_nehrim_esp.py        # Build Nehrim in Enderal (needs Nehrim converted)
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
├── external/             # Third-party binaries & vendored code (see License below)
├── tools/                # Release, analysis and test utilities
├── tests/                # Pytest suite
├── docs/                 # Format notes and reference docs
└── conversion_config.json
```

---

## Credits & License

First things first, I want to give credit to all the wonderful people I used to know on the Morroblivion forum, and those still working hard on Skyblivion and Skywind all these years later. You are an inspiration.

This project's own code is released under the **MIT License**. Everything under
`external/` is third-party and carries its own licensing — nothing in that folder is
covered by this project's MIT license.

| Contributor / Component | Used for | License / Terms |
|--------------------------|----------|-----------------|
| [xEdit and all contributors](https://github.com/TES5Edit/TES5Edit) | ESM and BSA format definitions; `LODGenx64.exe` (object LOD) in `external/lodgen/` | MPL-2.0 / GPL-2.0 (xEdit dual license) — redistributed |
| Zilav's Oblivion → Skyrim xEdit conversion scripts | The original inspiration and the information needed to get started | — (reference only, not redistributed) |
| [NifSkope](https://github.com/niftools/nifskope) contributors | NIF format documentation | — (reference only, not redistributed) |
| [Ormin — NIFConverter](https://github.com/Ormin/skyblivion-NIFConverter) | Mesh conversion reference | — (reference only, not redistributed) |
| [Ormin — ScriptConverter](https://github.com/Ormin/skyblivion-ScriptConverter) | OBScript → Papyrus transpilation reference | — (reference only, not redistributed) |
| [russo-2025 — papyrus-compiler](https://github.com/russo-2025/papyrus-compiler) | Papyrus compiler, `external/papyrus-compiler/papyrus.exe` | **MIT** (© 2025 russo-2025) — redistributed; license text in `external/papyrus-compiler/LICENSE` |
| [LvxMagick — DovahNifWorkbench](https://www.nexusmods.com/skyrimspecialedition/mods/183399) | Mopp Bridge, `external/mopp_bridge/dovah_hkp_mesh_mopp_bridge.exe` | No stated license (Nexus-only, no public source). **Statically links Havok** — see the Havok note below |
| [Bad Dog — PyNifly](https://github.com/BadDogSkyrim/PyNifly) | Pure-Python Havok hk_2010 packfile reader + hkaSplineCompressedAnimation codec (vendored in `external/pynifly_hkx/`) — the heart of creature animation conversion | **GPL-3.0** (vendored from PyNifly 27.4.0; local changes marked `# TESConversion:`) — see the GPL note below |
| [OpenMW](https://openmw.org/) | The Morrowind dialogue engine and MWScript interpreter, vendored into `external/openmw/` and linked into `LegacyRuntime.dll` | **GPL-3.0** — see the GPL note below. Vendored by `tools/generators/vendor_openmw.py`; license text in `external/openmw/LICENSE` |
| [figment — hkxcmd](https://github.com/figment/hkxcmd) | Havok packfile XML↔binary compiler, `external/hkxcmd/hkxcmd.exe`, used to build skeleton/behavior/animation `.hkx` | **BSD-3-Clause** for hkxcmd's own sources (© 2011; text in `external/hkxcmd/LICENSE.TXT`). **Statically links Havok** — see the Havok note below |
| [Monitor221hz — HKX2-Enhanced-Library](https://github.com/Monitor221hz/HKX2-Enhanced-Library) | Skyrim SE 64-bit Havok packfile ↔ XML, `external/hkxconv/hkxconv.exe`, used to patch the vanilla humanoid behavior graphs (`hkxcmd` cannot read 64-bit files). Forked from [ret2end](https://github.com/ret2end/HKX2Library), in turn from [katalash](https://github.com/katalash/DSMapStudio) / [krenyy](https://gitlab.com/HKX2/HKX2Library); bundles `BinaryReaderEx` from [JKAnderson — SoulsFormats](https://github.com/JKAnderson/SoulsFormats) | **No stated license** anywhere in that chain (no LICENSE file upstream) — community project, publicly distributed and freely forked; redistributed here on that basis. Full chain and rebuild steps in `external/hkxconv/README.md` |
| [Microsoft DirectX SDK (June 2010)](https://www.microsoft.com/en-us/download/details.aspx?id=6812) | `external/xwmaencode/xWMAEncode.exe`, xWMA voice compression | Microsoft — **not redistributed**; TESRACT downloads it from Microsoft on Setup (see [Quick start](#quick-start)) |
| [Microsoft — mimalloc](https://github.com/microsoft/mimalloc) | Memory allocator compiled into the navmesh extension (`native/dist/_navgrow_native*.pyd`), so cells build on many threads without queueing on the process heap; vendored v2.1.7 sources in `external/mimalloc/` | **MIT** (© 2018-2021 Microsoft Corporation, Daan Leijen) — redistributed; license text in `external/mimalloc/LICENSE` |
| [7-Zip](https://www.7-zip.org/) (Igor Pavlov) | `external/7zip/7z.exe` and `7z.dll` (26.02), reading mod archives (`.zip`, `.7z`, `.rar`) | **GNU LGPL**, with BSD-3/BSD-2 parts and the unRAR extraction-only restriction — redistributed; license text in `external/7zip/License.txt` |
| [FFmpeg](https://ffmpeg.org/) | `external/ffmpeg/ffmpeg.exe`, decoding MP3/WAV voice and sound files and Redguard's movies; the Bink format tables in `native/src/bink/tables.h` | **LGPL v2.1 or later** — redistributed; license text in `external/ffmpeg/COPYING.LGPLv2.1`. See the LGPL note below |
| [Parapets — Custom Skills Framework](https://github.com/Exit-9B/CustomSkills) | Shows the added skills' perk trees in Skyrim's own perks menu | **MIT** — installed separately, not redistributed |
| [NASA, ESA, CSA, STScI](https://webbtelescope.org/) | "Cosmic Cliffs in the Carina Nebula" (James Webb Space Telescope), the sky behind the Unarmored perk tree | Free to use with this credit |
| Oblivion banner font ([dafont](https://www.dafont.com/oblivion.font)) | Project banner | *Free for personal use only*, based on Bethesda's trademarked logo. **Not** bundled in this repo; the banner ships as pre-rendered vector outlines. |

> **Note on GPL-3.0:** `external/pynifly_hkx/` (creature animation conversion,
> `asset_convert/havok/hkx_anim.py`) and `external/openmw/` (linked into
> `LegacyRuntime.dll`) are both GPL-3.0. If you redistribute a build that includes
> either, the GPL's terms apply to that distribution. `LegacyRuntime.dll` is therefore a
> GPL-3.0 binary (it also carries a line-for-line port of OpenMW's alchemy apparatus
> formula, `tes_runtime/tes/alchemy.cpp`); the other runtime DLLs are MIT.

> **Note on LGPL (FFmpeg):** `external/ffmpeg/ffmpeg.exe` is built from **unmodified**
> FFmpeg 7.1.2 sources under LGPL v2.1, with no GPL components (`--enable-gpl` and
> `--enable-version3` are both off). Because it is statically linked, LGPL §6 requires
> that recipients be able to relink it against a modified FFmpeg — satisfied by
> `tools/generators/build_ffmpeg.py`, which pins the exact upstream tarball and records every
> configure flag used to produce the shipped binary.

> ### ⚠️ Note on Havok
>
> Two bundled binaries — `hkxcmd.exe` and `dovah_hkp_mesh_mopp_bridge.exe` — statically
> link the **proprietary Havok SDK**. Both embed the notice:
>
> > *Copyright 1999-2011 Havok.com Inc. (and its Licensors). All Rights Reserved.
> > See www.havok.com for details.*
>
> **Neither author's license grants any rights to the Havok code inside.** These two
> binaries are redistributed here as-is.

