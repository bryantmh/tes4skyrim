# Nexus file requirements

What to enter under **File-to-file requirements** for the TESRACT download, and what to put elsewhere.
Everything here is on the Skyrim Special Edition section of Nexus.

File names marked * are from guides and forum posts, not from the live Files tab. Pick the current file that matches.

## 1. File: TESRACT-&lt;version&gt;.zip

Add these two. They match the current Skyrim versions (1.6 and 1.7), which most players have.

| Mod | Mod ID | File to pick | Why |
|---|---:|---|---|
| [Skyrim Script Extender (SKSE64)](https://www.nexusmods.com/skyrimspecialedition/mods/30379) | 30379 | Current Anniversary Edition build* | Converting uses its script files, and the converted games start through it |
| [Address Library for SKSE Plugins](https://www.nexusmods.com/skyrimspecialedition/mods/32444) | 32444 | All in one (Anniversary Edition)* | TESRACT's SKSE plugins need it |

**Version range:** accept any newer version, so an update to SKSE or Address Library does not make the requirement wrong.

**Official DLC:** none.

## 2. Only for older Skyrim versions

Do not add these as requirements of the main file unless the form lets you mark them as alternatives. Players on
1.6 and 1.7 do not need them. The mod page already lists them.

| Skyrim | Mod | Mod ID | Replaces |
|---|---|---:|---|
| 1.5.97 | [Backported Extended ESL Support](https://www.nexusmods.com/skyrimspecialedition/mods/106441) | 106441 | Nothing, it is extra |
| 1.5.97 | [Address Library for SKSE Plugins](https://www.nexusmods.com/skyrimspecialedition/mods/32444), the 1.5.97 file | 32444 | The Anniversary Edition file |
| 1.5.97 | [SKSE64](https://www.nexusmods.com/skyrimspecialedition/mods/30379), the 1.5.97 build | 30379 | The Anniversary Edition build |
| VR | [Skyrim VR ESL Support](https://www.nexusmods.com/skyrimspecialedition/mods/106712) | 106712 | Nothing, it is extra |
| VR | [VR Address Library](https://www.nexusmods.com/skyrimspecialedition/mods/58101) | 58101 | Address Library for SKSE Plugins |
| VR | [SKSEVR](https://skse.silverlock.org/) | | SKSE64 |

## 3. Recommended, not required

Leave these out of the requirements. The mod page lists them under Recommended.

| Mod | Mod ID | Why |
|---|---:|---|
| [SSE Engine Fixes](https://www.nexusmods.com/skyrimspecialedition/mods/17230) | 17230 | Stops big games from freezing on a loading screen |
| [Face Discoloration Fix](https://www.nexusmods.com/skyrimspecialedition/mods/42441) | 42441 | Stops faces from turning dark |
| [SkyUI](https://www.nexusmods.com/skyrimspecialedition/mods/12604) | 12604 | Mod settings menu |

## 4. Not on Nexus

File-to-file requirements cannot point at these. The mod page lists them. If you also want them in the requirements
box, that takes **mod requirements (legacy)**.

| Requirement | Link | Note to paste |
|---|---|---|
| Creation Kit | https://store.steampowered.com/app/1946180/ | Free on Steam. Used for scripts and lip sync. |
| The game you want to convert | | You need your own copy of each game you convert. No Bethesda assets are included. |
| Morroblivion | https://morroblivion.com/ | Only for Morrowind's Hybrid and Morroblivion modes. Vanilla mode does not need it. |
