# TESRuntime — the engine add-ons that make converted games play right

Skyrim can load a converted Oblivion, Morrowind or Fallout world, but some of
what made those games work has no Skyrim equivalent: Morrowind's dialogue
window, jails that pick the nearest prison, creatures with their own
animation sets, Fallout's guns. These small SKSE plugins fill those gaps. They
run quietly in the background, touch nothing in your save that removing them
would break, and only do anything when the plugin they serve is installed.

All four come in one mod, `TESRuntime`. Install it like any other
mod (it needs [SKSE](https://skse.silverlock.org/) and the
[Address Library](https://www.nexusmods.com/skyrimspecialedition/mods/32444)),
and keep it enabled for as long as you play any converted game.

| Plugin | In one line | Keep it if you play… |
|---|---|---|
| LegacyRuntime | Everything the converted games need from the engine: jails, quest journals and alchemy apparatus that behave like the original games ([shared part](tes/README.md)); Fallout 3 / New Vegas guns, terminals and Pip-Boy armor ([Fallout part](fallout/README.md)); Morrowind's own dialogue, scripts and services, and the character sheet ([Morrowind part](morrowind/README.md)) | any converted game |
| [ArchiveLoader](archive_loader/README.md) | Loads a big converted game's extra "Part" archives | any converted game that ships Part archives |
| [CreatureRuntime](creature/README.md) | Lets converted creatures move and fight with their own animations | anything with converted creatures (Oblivion, Nehrim, Morrowind, Fallout) |
| [HavokWorldSize](havok_world_size/README.md) | Keeps physics working in huge worldspaces | big worlds such as Tamriel Rebuilt — or any large mod world |

LegacyRuntime replaced three older plugins: `TESRuntime.dll`,
`FalloutRuntime.dll` and `MorrowindRuntime.dll`. Reinstalling the `TESRuntime`
mod removes them. If one is still in `Data\SKSE\Plugins` (say, from a manual
install), LegacyRuntime stays off and says so in its log until you delete it.
Saves made with the old plugins load with everything they kept.

Each plugin writes a log to `Documents\My Games\Skyrim Special Edition\SKSE\<name>.log`,
which is the first thing to attach to a bug report.

---

## <a id="for-developers"></a>For developers

Each plugin is its own DLL. LegacyRuntime is built by
[legacy/build.bat](legacy/build.bat) from [legacy/](legacy/) and the three
folders of the runtimes it replaced:

| Folder | Holds |
|---|---|
| [legacy/](legacy/) | the entry point, and **every new file**: karma and its notice so far |
| [tes/](tes/README.md) | the shared part: what more than one game uses |
| [fallout/](fallout/README.md) | the Fallout 3 / New Vegas part |
| [morrowind/plugin/](morrowind/README.md) | the Morrowind part (it still holds the character sheet and the custom skills, which serve other games too) |

The three old folders take no new files, and a file of theirs that a change
modifies moves to `legacy/` in that change, its build lines with it, so they
empty out as work goes on.

[legacy/plugin.cpp](legacy/plugin.cpp) is the one SKSE entry point: SKSE
gives a plugin one message listener and one set of co-save callbacks, so it
owns both and hands each part its share through `common/part.h`. A part never
includes another part's headers (each has its own `ids.h`); a call one part
offers another goes through the table in `common/peers.h`, null while that
part is off. Each part installs only what a loaded plugin's sidecars ask for.

[common/](common/README.md) holds the MIT source every DLL compiles in (SKSE
ABI, Address Library resolution, call patching, logging, paths, JSON, shared
engine services, menu messages, the crafting bench). It is not a DLL.
LegacyRuntime is a GPL-3.0 binary (it links OpenMW code); the other three are
MIT.

### Data folders

Each plugin reads its sidecars from `Data\SKSE\Plugins\<its name>\`, written
there by the converter for each converted plugin:

| Folder | Holds |
|---|---|
| `SKSE\Plugins\LegacyRuntime\` | `<plugin>.crime.json`, `.apparatus.json`, `.guns.json`, `.armor.json`, `.terminals.json`; each Morrowind plugin's `<plugin>\` folder of dialogue and script tables; `chargen.txt`, `skyrim_skills.txt` and the shipped `LegacyRuntime.ini` |
| `SKSE\Plugins\CreatureRuntime\animation\` | `<plugin>.json` animation cache fragments |

What an older converter wrote under `TESRuntime\`, `FalloutRuntime\` or
`MorrowindRuntime\` is still read until that plugin is rebuilt
([old sidecar paths](../docs/reference/tes_runtime_fragments.md#legacy-sidecar-paths)).

### Building

`build.bat` builds every project into [dist/](dist/) and lists any that failed;
each project's own `build.bat` builds it alone (`legacy\build.bat test` builds
LegacyRuntime's headless tests). MSVC x64 only (Build Tools 18), no SKSE
source tree, no CMake: everything from the game is resolved at runtime
through the Address Library. `dist/` holds only the finished DLLs and is
committed.

Verify a DLL's SKSE version struct with
`python tools/misc/skse_version_data.py tes_runtime/dist/<name>.dll`, and every
Address Library id against every installed build with
`python tools/validate/stable_id_check.py`.

### Packaging

`python tools/release/package_runtime_dll.py` (GUI: Build > Package SKSE Mod)
writes every DLL in `dist/`, `legacy/LegacyRuntime.ini` and
`havok_world_size/HavokWorldSize.ini` into the mod folder `output/TESRuntime/`,
rooted at the Data folder. It also composes the Morrowind dialogue menu
(`Interface/morrowind_dialogue.swf`) from the Morrowind install registered on
this machine and adds it to the archive; the menu holds Bethesda's art, so the
repo never carries a built copy, and without a registered install it is
skipped.
