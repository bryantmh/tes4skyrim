<p align="center">
  <img src="docs/assets/banner.svg" alt="TES Auto-Convert — Gamebryo to Skyrim Conversion" width="720">
</p>

<p align="center">
  A complete pipeline for converting <b>Redguard</b>, <b>Morrowind (Arktwend, Myar Aranath)</b>, <b>Oblivion (Nehrim, Morroblivion)</b>,
  <b>Fallout 3</b>, and <b>Fallout: New Vegas (TTW)</b> and any DLC or mod based on them into
  <b>Skyrim Special Edition</b>
</p>

<p align="center">
  <img src="docs/assets/readme_collage.jpg" alt="Oblivion, Morrowind, Nehrim, Redguard, Fallout 3 and New Vegas running in Skyrim" width="720">
</p>

---

> [!IMPORTANT]
> **No Bethesda assets are included in this repository.** This project ships only
> code. It reads the game data you already own, on your own machine,
> and performs every conversion locally. **Do not redistribute converted Bethesda
> assets.** If you want the converted mod, download this project and run it against
> your own legally-owned copies of the games.

---

## What it does

This is a full data-conversion pipeline and converts *nearly everything*, including meshes, scripts, sounds, voicelines, quests, speedtrees, guns, radio, character faces, hair, particles, spells, clothing, weapons, and more! This project aims to be nothing less than a complete, faithful conversion of each game.

### New beyond the original games

<p align="center">
  <img src="docs/assets/readme_features.jpg" alt="Oblivion Remastered items, Redguard Remastered, dual wielding, Morrowind's dialogue, the shared menus and More Perks" width="720">
</p>

**All the games together**

- **One save, every world.** A new game asks which world to begin in, and an Elder Scroll takes the same character between them.
- **Shared menus.** One character sheet, level-up screen, repair window and spellmaking window serve every game, using your choice of Morrowind, Oblivion, Skyrim, Fallout designs. 
- **Attributes, classes and birthsigns.**
- **New Skills.** Guns, Energy Weapons, Explosives, Science, Medicine and Unarmored are real skills, each with its own perk tree. Fallout's tree gets a unique pip-boy-inspired design.
- **Spellmaking** is back. Combine any effects you know, whichever game or mod they came from.
- **Mix and match armor.** Greaves, pauldrons and single gauntlets are worn as separate pieces, and can be worn without clipping Skyrim's armor, and you can optionally split Skyrim or Oblivion gauntlets into a left and right one automatically.
- **Wear and repair.** Gear will degrade and can be repaired with a unified system combining Fallout and Morrowind/Oblivion. Can be optionally enabled for Skyrim as well.
- **Optional quest markers** for Morrowind-based games and Redguard, which never had them.
- **MCM Menu.** Change many of these as well as a few more on the fly ingame.

**Remastered models**

- **Oblivion Remastered items.** If you own the remaster, select models can replace the originals in Oblivion and Nehrim.
- **Redguard Remastered.** An optional download that rebuilds the 1998 models and textures in high detail. This pack contains more than 1,500 models, including clothing, as well as added scenery objects such as rock cliffs and walls to make Stros M'Kai feel new again.
- **Hybrid and Morroblivion modes.** Play Morrowind with a reviewed selection of Morroblivion's models, or convert Morroblivion itself and run Morrowind mods on top of it.

**Fallout**

- **Dual wielding.** Halo 2 is a masterpiece you say? Well, now you can dual-wield guns in Skyrim too.
- **Fallout Dismemberment.** With a Fallout game installed, people across games can be crippled and dismembered.

**Redguard**

- **Rope climbing.** Brand new animations allow the player to climb and swing all over Stros M'Kai.
- **Restored voices.** Nearly 3,900 muffled 1998 recordings, restored, so the original performances sound far clearer.
- **A living economy.** The original had a few shops with fixed wares. Now four merchants buy and sell through Skyrim's barter menu, a fence takes stolen goods, and guards arrest anyone who breaks the law.
- **Full crafting.** Forge, improve, smelt, tan and enchant at stations placed all around the island.
- **Loot everywhere.** Weapons, armor, clothing and ingredients to wear, wield and collect, with hundreds of crates and barrels to search.
- **Play as anyone.** Choose any race, male or female (with voice lines referencing the player's sex automatically modified). Enable or disable the original protagonist voice.

**Under the hood**

- **Morrowind's real dialogue and scripts inside Skyrim.** Topics, disposition, persuasion and Morrowind's scripting language run natively, on a port of [OpenMW](https://openmw.org/)'s engine.
- **Generated navmesh.** Redguard, Morrowind and Oblivion have none, so TESRACT builds it from the shape of the world and people can find their way around in Skyrim. A built-in editor lets you fix a bad spot yourself.
- **Enderal support.** Play converted games inside Enderal Special Edition. Nehrim uses Enderal's leveling system. See [Playing inside Enderal](#playing-inside-enderal).
- **Large Worlds.** Skyrim's physics stops working far from the center of a map; an included plugin raises that limit for lands the size of Tamriel Rebuilt.
- **VR and older Skyrim.** Skyrim 1.6, 1.7, 1.5.97 and VR are all supported.

---

## Tested questlines

TESRACT is in beta, so expect bugs. Quests played by automated tests in the running game (tested / total). ✅ marks a questline that passes from start to finish. An untested quest isn't necessarily broken; it just hasn't been checked yet.

<!-- quest-coverage:start -->
| Game | Quests tested | Questlines tested |
|---|---:|---|
| Redguard | 11 / 13 (85%) | ✅ Main quest 11/11 |
| Morrowind | 154 / 632 (24%) | ✅ Main quest 48/104, ✅ Great House Hlaalu 31/31, ✅ Thieves Guild 30/31, ✅ Tribunal Temple 30/31, ✅ Daedric shrines 7/7, ✅ Vampire clans 6/13, Great House Redoran 1/39, Misc 1/111 |
| Tribunal | 31 / 59 (53%) | ✅ Main quest 21/31, Misc 10/28 |
| Bloodmoon | 36 / 68 (53%) | ✅ Main quest 18/44, ✅ Raven Rock 17/23, Misc 1/1 |
| Tamriel Rebuilt | 37 / 1,322 (3%) | ✅ Great House Telvanni 31/41, Misc 6/723 |
| Arktwend | 47 / 123 (38%) | ✅ Main quest 46/100, Misc 1/23 |
| Oblivion | 20 / 218 (9%) | ✅ Main quest 17/17, Thieves Guild 1/25, Daedric shrines 1/15, Misc 1/82 |
| Shivering Isles | 17 / 34 (50%) | ✅ Main quest 17/19 |
| Nehrim | 40 / 84 (48%) | ✅ Main quest 37/44, Misc 3/40 |
| Morroblivion | 1 / 599 (0%) | Main quest 1/61 |
| Fallout 3 | 15 / 33 (45%) | ✅ Main quest 14/14, Misc 1/19 |
| Fallout: New Vegas | 4 / 123 (3%) | Main quest 4/10 |
| **All games** | **413 / 3,308 (12%)** | |
<!-- quest-coverage:end -->

Details: [docs/audits/quest_test_coverage.md](docs/audits/quest_test_coverage.md).

---

## Quick start

### What you need

- **[Creation Kit](https://store.steampowered.com/app/1946180/)**, free on Steam. TESRACT uses it for scripts and lip sync.
- **[SKSE](https://skse.silverlock.org/)**
- **[Address Library for SKSE Plugins](https://www.nexusmods.com/skyrimspecialedition/mods/32444)**

Converting is heavy work. Expect 15 to 30 minutes and around 10-12 GB of RAM use for a big game like Oblivion on a fast 16-core processor. The time it takes to run will be proportionally longer on a slower processor and RAM usage will be somewhat lower.

Recommended:

- **[SSE Engine Fixes](https://www.nexusmods.com/skyrimspecialedition/mods/17230)** stops big games like Fallout 3 from freezing on a loading screen.
- **[SkyUI](https://www.nexusmods.com/skyrimspecialedition/mods/12604)**

<details>
<summary><b>Minimum Skyrim SE version of 1.5.97 or VR</b></summary>

<br>

These versions also need a mod that lets them load newer plugins:

- **SE 1.5.97:** [Backported Extended ESL Support](https://www.nexusmods.com/skyrimspecialedition/mods/106441)
- **VR 1.4.15:** [Skyrim VR ESL Support](https://www.nexusmods.com/skyrimspecialedition/mods/106712), plus
  [SKSEVR](https://skse.silverlock.org/) and the
  [VR Address Library](https://www.nexusmods.com/skyrimspecialedition/mods/58101) in place of the two above

</details>

### Converting a game

1. Download **TESRACT-&lt;version&gt;.zip** from the latest [release](https://github.com/bryantmh/tes4skyrim/releases/latest)
   and unzip it.
2. Run **`TESRACT.exe`**. It tells you if anything is missing, and asks to download a free Microsoft tool for voice lines; say yes.
3. Follow the five steps down the left side.

<p align="center">
  <img src="docs/assets/readme_choose.jpg" alt="The Choose step, with a card for each game" width="720">
</p>

| Step | What to do |
|---|---|
| **1. Settings** | Pick the menu design and which optional features you want. |
| **2. Choose** | Pick a game and its plugins; use **Add a game** for any TESRACT didn't find automatically. |
| **3. Convert** | Let it run. |
| **4. Shared mods** | Press **Build ready** to make the mods that every converted game needs. |
| **5. Install & play** | Install everything into Mod Organizer 2 or Vortex, or make zip files to install by hand. |

<p align="center">
  <img src="docs/assets/readme_window.jpg" alt="The Settings step and the Install & play step" width="720">
</p>

The first time you open some games, TESRACT asks how you want them converted. You can change any answer later from the menus on the same page.

| Game | What it asks |
|---|---|
| **Morrowind** | **Conversion mode.** *Hybrid* (recommended) is Morrowind with a selection of Morroblivion's assets, *Vanilla* is Morrowind exactly as authored, and *Morroblivion* lets Morrowind mods work with Morroblivion. Hybrid and Morroblivion need `Morrowind_ob.esm` from [Morroblivion](https://morroblivion.com/).<br>**Thrown weapons.** New Vegas's throwing animations (recommended, needs New Vegas installed) or Morrowind's. |
| **Oblivion** | **Item models.** Keep the original items or use the ones from your Oblivion Remastered install. |
| **Nehrim** | **Where you will play it.** Skyrim, Enderal (recommended) or both.<br>**Item models.** Same choice as Oblivion. |
| **Redguard** | **Models.** Redguard Remastered (recommended) or the 1998 originals.<br>**Creatures.** Oblivion's goblins, zombies and ogres (recommended, needs Oblivion converted first) or Skyrim's stand-ins. |

To add Redguard, pick its install folder or its install disc image (`.cue`/`.bin`). Keep the play disc image beside it to get the movies.

When everything is installed, start Skyrim through SKSE, begin a **new game** and pick your world. Keep **Body Slots Patch** last in your load order.

### Playing inside Enderal

Enderal is recommended for Nehrim only. To play another game there, set its **Play in** menu on the **Choose** page, then use the
Skyrim / Enderal switch on **Install & play**. Starting, leveling and traveling are tested, but a whole playthrough is not.

### Good to know

- **Converting mods:** drop a `.zip`, `.7z`, `.rar` or a mod folder on the **Choose** page. Nothing is written to your game install.
- **Replacement textures and models:** copy their `meshes/` and `textures/` folders into `export/<plugin name>/` before converting.
- **Updating:** when TESRACT shows **Update available**, it can update itself. Your conversions are kept, and only the
  steps the new version changed need to run again. TESRACT is in beta, and an update can still break saves made in
  converted games, so back them up first and be ready to start a new game.
- **Other alternate-start mods** (Live Another Life, Skyrim Unbound, Alternate Perspective) conflict with the new-game menu. Use one at a time.
- **Settings and keys** are in game under **Mod Configuration ▸ Legacy Runtime**, or in `SKSE\Plugins\LegacyRuntime\LegacyRuntime.ini`.
  Guns reload with **mouse button 4** and aim with **right mouse** unless you change them.
- **Reporting a bug:** post on [Discord](https://discord.gg/NTkCDfYUru) or open an [issue](https://github.com/bryantmh/tes4skyrim/issues).
  Attach `LegacyRuntime.log` from `Documents\My Games\Skyrim Special Edition\SKSE` for a problem in game, or the newest
  file in TESRACT's `logs` folder for a failed conversion.

More detail: [the SKSE plugins](tes_runtime/README.md) and [the new-game menu](TESGameSelect/README.md).

---

## For developers

To run from source, double-click `TES Auto-Convert.cmd`. The command line, the pipeline and the project layout are
covered in [docs/reference/development.md](docs/reference/development.md), and the rest of the technical documentation
is in [docs/](docs/README.md). Contributions are very welcome; see [TODO.txt](TODO.txt) for the bug list and roadmap.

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
| [Microsoft DirectX SDK (June 2010)](https://www.microsoft.com/en-us/download/details.aspx?id=6812) | `external/xwmaencode/xWMAEncode.exe`, xWMA voice compression | Microsoft — **not redistributed**; TESRACT downloads it from Microsoft under Dependencies (see [Quick start](#quick-start)) |
| [Microsoft — mimalloc](https://github.com/microsoft/mimalloc) | Memory allocator compiled into the navmesh extension (`native/dist/_navgrow_native*.pyd`), so cells build on many threads without queueing on the process heap; vendored v2.1.7 sources in `external/mimalloc/` | **MIT** (© 2018-2021 Microsoft Corporation, Daan Leijen) — redistributed; license text in `external/mimalloc/LICENSE` |
| [7-Zip](https://www.7-zip.org/) (Igor Pavlov) | `external/7zip/7z.exe` and `7z.dll` (26.02), reading mod archives (`.zip`, `.7z`, `.rar`) | **GNU LGPL**, with BSD-3/BSD-2 parts and the unRAR extraction-only restriction — redistributed; license text in `external/7zip/License.txt` |
| [FFmpeg](https://ffmpeg.org/) | `external/ffmpeg/ffmpeg.exe`, decoding MP3/WAV voice and sound files and Redguard's movies; the Bink format tables in `native/src/bink/tables.h` | **LGPL v2.1 or later** — redistributed; license text in `external/ffmpeg/COPYING.LGPLv2.1`. See the LGPL note below |
| [NASA, ESA, CSA, STScI](https://webbtelescope.org/) | "Cosmic Cliffs in the Carina Nebula" (James Webb Space Telescope), the sky behind the Unarmored perk tree | Free to use with this credit |
| Oblivion banner font ([dafont](https://www.dafont.com/oblivion.font)) | Project banner | *Free for personal use only*, based on Bethesda's trademarked logo. **Not** bundled in this repo; the banner ships as pre-rendered vector outlines. |

> **Note on GPL-3.0:** `external/pynifly_hkx/` (creature animation conversion,
> `asset_convert/havok/hkx_anim.py`) and `external/openmw/` (linked into
> `LegacyRuntime.dll`) are both GPL-3.0. If you redistribute a build that includes
> either, the GPL's terms apply to that distribution. `LegacyRuntime.dll` is therefore a
> GPL-3.0 binary; the other runtime DLLs are MIT.
>
> **Note on LGPL (FFmpeg):** `external/ffmpeg/ffmpeg.exe` is built from **unmodified**
> FFmpeg 7.1.2 sources under LGPL v2.1, with no GPL components (`--enable-gpl` and
> `--enable-version3` are both off). Because it is statically linked, LGPL §6 requires
> that recipients be able to relink it against a modified FFmpeg — satisfied by
> `tools/generators/build_ffmpeg.py`, which pins the exact upstream tarball and records every
> configure flag used to produce the shipped binary.
>
> **Note on Havok:**
> Two bundled binaries — `hkxcmd.exe` and `dovah_hkp_mesh_mopp_bridge.exe` — statically
> link the **proprietary Havok SDK**. Both embed the notice:
> > *Copyright 1999-2011 Havok.com Inc. (and its Licensors). All Rights Reserved.
> > See www.havok.com for details.*
>
> **Neither author's license grants any rights to the Havok code inside.** These two
> binaries are redistributed here as-is.

