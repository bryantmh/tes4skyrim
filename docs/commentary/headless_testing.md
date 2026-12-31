# Headless in-game testing

**Code:** `tools/live/test_instance.py`, `tools/live/hidden_launch.py`,
`game_bridge/sandbox/sandbox.cpp`, `game_bridge/plugin/` (console path)

An isolated Skyrim that an agent launches, drives and stops on its own: no
window on the player's screen, no sound, no input, no keystroke bootstrap, and
nothing written to the player's install, INIs, saves or logs.

```bash
python -m tools.live.test_instance build      # once, and after any rebuild (see below)
python -m tools.live.test_instance launch
python -m tools.live.test_instance smoke      # coc, no pausing menu, time runs, screenshot
python -m tools.live.test_instance launch --hd  # High preset at 2560x1440 for proof shots; `stop` restores Low
python -m tools.live.test_instance menus | shot | status | close <Menu> | stop
```

Measured on 1.6.1170 (unpacked exe), 2026-10-24: launch to bridge answering
**4-5 s**; `coc QASmoke` from the main menu **1.1 s**; game time at real speed
(0.571 h of `GameHour` per 2 s at timescale 1000); six consecutive `smoke`
passes with 0, 10 and 20 s spent at the main menu first.

## <a id="instance"></a>The instance

`C:\Other Games\Skyrim Test`, built from **hard links** to only the vanilla
files of the Steam install: the exe, the game-root DLLs, the five masters,
`_ResourcePack`, `MarketplaceTextures.bsa` and the `Skyrim - *.bsa` archives,
plus SKSE, the Address Library bin, the game bridge and any `--plugin` with its
own archives (`<name>.bsa`, `<name> - *.bsa`). Creation Club content stays out
unless named that way: `--plugin ccqdrsse001-survivalmode.esl` adds Survival Mode.
SKSE's Papyrus scripts come from its release archive, extracted once into
`C:\Other Games\Skyrim Test\_skse` (`SKSE_RELEASE`): without them every
converted script's SKSE call (`RegisterForModEvent`, `Math.LeftShift`) fails
in the instance, as it never does in a player's game.
Creation Club content, ENB, `winhttp.dll` loaders, the CK and every other mod
stay out. Hard links cost no disk and leave the install untouched.

**Re-run `build` with the same `--mod`s after every import or new sidecar
table.** The importer writes a new file rather than rewriting the old one, so
the instance's link keeps pointing at the previous build, and a file new to
the output is never linked at all. Show of Power ran on the old masters this
way, with no `cell_regions.txt`, and its weather never changed.

The exe is the unpacked `SkyrimSE.1.6.1170.unpacked.exe` from the depot
folder; `build --steam-exe` switches to Steam's. Both reach the main menu
identically. The instance writes no `steam_appid.txt` and sets no
`SteamAppId`/`SteamGameId`, so Steam does not see Skyrim running or count
playtime. The unpacked exe imports no `SteamAPI_RestartAppIfNecessary` (the
stripped DRM stub did the relaunch), and its `SteamAPI_Init` caller (1.6.1170
RVA 0x1532020) only stores the failed result at `+0x1e8` and returns.

### <a id="checking-out-an-instance"></a>Checking out an instance

**Code:** `tools/live/instance_lock.py`

Several sessions share instances 1-5, so each one must be checked out before
use. `checkout --who "<task>"` leases the first free instance and prints its
number and a token. Every other subcommand except `checkouts` and `status`
refuses to run unless it gets both `--instance N` and the matching `--token T`.
`checkin` stops that game and releases the lease. Leases are files in
`C:\Other Games\Skyrim Test checkouts\<N>.json`. Each use of the lease refreshes
it. A lease that has gone unused for 2 hours, on an instance whose game is not
running, is stale, and the next `checkout` takes it over and prints that it did.
A lease taken with `while_running` (OBRConversion's `play`, which the user starts
by hand) is stale as soon as its game is not running. The module is game-neutral:
OBRConversion's `obr_convert.instance` leases its own instances
(`C:\Other Games\OBR Test checkouts`) with its own slots and command line.

```bash
python -m tools.live.test_instance checkout --who "Hlaalu quest run"   # -> instance 2  token 1a2b3c4d
python -m tools.live.test_instance --instance 2 --token 1a2b3c4d build --mod Morrowind.esm
python -m tools.live.test_instance --instance 2 --token 1a2b3c4d checkin
python -m tools.live.test_instance checkouts
```

### <a id="five-in-total"></a>Five in total

**Code:** `instance_lock.CAPPED_POOLS`, `live_leases`

At most five test games run at once on this machine, whatever they are: Skyrim, Enderal (a build of a Skyrim
slot, not a slot of its own) and Fallout. The Skyrim pool (1-5) and the Fallout pool (1-2) keep their own
folders and lease files, but a `checkout` in either gives its lease back and refuses when it would be the sixth.
A lease unused for 2 hours counts only while a game of its pool runs. OBRConversion's pool is not in the cap.

### <a id="enderal-instance"></a>Enderal

**Code:** `exe_builds.BUILDS['enderal']`, `enderal_loose.py`

`build --exe enderal --mod Nehrim.esm` makes a leased Skyrim slot run Enderal Special Edition: AE's exe and SKSE with
the Enderal install's masters, archives, `Enderal_default.ini` and its own loose files. Its menus and many animations
are loose, so `enderal_loose.own_files` leaves out what Vortex deployed over them (`vortex.deployment.json`) and takes
the `.vortex_backup` of an original a mod replaced. SKSE's scripts are not linked: Enderal's archives hold its own.
`EnderalGameSelect` is linked in place of `TESGameSelect`, with Enderal's own body patch and Nehrim's leveling files when built.
`coc` does nothing from Enderal's main menu: load a save from `EnderalSaves` first.

The choice lasts for one build (`PER_BUILD`): the next `build` without `--exe` makes the slot plain Skyrim AE again, so
another session never gets Enderal unasked. Its saves and checkpoints go to `EnderalSaves` (`ExeBuild.saves`), apart from the slots' shared `Saves`.

### <a id="parallel-instances"></a>Parallel instances

`--instance N` (before the subcommand) selects another instance:
`C:\Other Games\Skyrim Test N`, with its own profile, bridge pipe
(`tes_test_bridgeN`) and hidden desktop (`TESConversionTestN`), so two runs
go side by side. Each is built separately (`--instance 2 build --mod ...`) and
may hold a different plugin set. The runtime DLLs and their INIs are
**copies**, not hard links, so each instance keeps the runtime it was built
with: rebuilding `tes_runtime` (or another instance) never touches a running
game, and a new runtime reaches an instance only on its next `build`. The
bridge DLL and the converted **plugins** (`.esm`/`.esp`/`.esl`) are copies for
the same reason: a linked bridge DLL could not be relinked while any instance
ran, and tools patch a built plugin in place (`navm_patch`, `make_master`), which
a link would carry into a running game. Everything else is a hard link, a packed
output's root **archives** included ([below](#linked-archives)). `build` removes
any file in Data at a path those archives hold that it did not link this time: a
link to a loose copy the pack has since deleted would override the archive
([archive-only output](asset_convert_bsa.md#archive-only-output)). It also deletes
every plugin or archive in the root of Data that it did not place this time. `--mod`
also takes an absolute output folder, for a scratch output root.
Instance N's `Saves` is a **junction** to
instance 1's, so a checkpoint saved by one loads in the other. Never run the
same folder with `--checkpoints` in both at once (same checkpoint names), and
never `rmtree` an instance profile: it follows the junction into instance 1's saves.

```bash
python -m tools.live.test_instance --instance 2 build --mod Morrowind.esm --mod TESGameSelect
python -m tools.live.test_instance --instance 2 mwtest --cases <folder> --fast --from <case>
```

### <a id="linked-archives"></a>Archives are links, plugins are copies

**Code:** `test_instance.link_mod`.

Archives were copied until 2026-12-27, on the belief that a pack fails while a game
holds a linked one: 78 GB in five instances, 73 GB of it identical to `output/`.
Measured then on Windows 11, with a file held open for reading (sharing read only,
or memory-mapped): replacing or deleting **another hard link** to it succeeds, and the
holder keeps the old bytes; only the very name the game opened is refused (error 5).
`bsa_pack` writes `<name>.tmp` and `os.replace`s it, so a pack never waits for a test
game and never changes the one it runs on. A write **in place** does reach every link,
which is why plugins stay copies.

### <a id="cleanup"></a>Cleanup when a session stops

**Code:** `tools/live/cleanup.py`, `.claude/hooks/cleanup.py`.

On 2026-12-27 test runs and sessions had left about 230 GB: 17 GB of saves (35,000
files; 9.5 GB of them autosaves), 111 GB in `temp/` (37 GB of it crash dumps), 15 GB of
Skyrim VR archives no instance linked, 12 GB in the system temp folder, and the archive
copies above. The Stop and SessionEnd hook now deletes, at most once an hour:

| What | Stays |
|---|---|
| Saves of the instances | the newest checkpoint of every current case (`.ess`, `.skse`), so any session can start from any case; anything from the last 2 hours |
| `temp/` | crash dumps for 2 hours; everything else until its kind passes its limit (`LIMITS`: `proof/` folders 30 GB, bulk 25 GB, loose pictures 5 GB, notes and scripts 5 GB), then the oldest go first, never a file from the last 2 hours; `KEPT` always |
| System temp | everything but folders named as our tools name theirs, a day old |
| `_other_drive` | files an instance links |

Junctions and links are never entered. `python -m tools.live.cleanup --dry-run` lists
what would go. Bulk is
game file copies, arrays, build products, logs (`BULK`) and any other file over 5 MB. With under 50 GB free on the
drive, bulk keeps only its last 2 hours. The limits are by size because a time limit deleted 149 small files to free
almost nothing, while a busy day could still fill the drive. Proof grew by about 0.4 GB a day in December 2026,
so 30 GB holds about ten weeks.

What a tool needs is not kept in `temp/`: Blender, ambientCG scans and Poly Haven models are in `references/`.

### <a id="repeat-a-case"></a>Repeat a case

One pass proves nothing for a case that has failed intermittently: a fix
counts only after several passes **in a row** from its checkpoint.
`tools/live/repeat_case.py` runs one case (`--case X`, i.e. `--from X --to X`)
or a range `--times N` times on `--instance`, keeps each run's runner output
and runtime log as `<out>/<label>_<n>.out/.log`, stops at the first failure,
and exits 0 only when all N passed.

```bash
python -m tools.live.repeat_case --cases <folder> --case co_report --instance 2 --out temp/rc
```

## <a id="hidden-launch"></a>Hidden launch

`hidden_launch.launch` is skse64_loader's shape (create suspended, load DLLs
from a remote thread, resume) with the process placed on its own desktop via
`STARTUPINFO.lpDesktop`. The game renders and ticks normally there and can
never take focus, input or the screen.

- The game holds a duplicate of the desktop handle, so the desktop outlives
  the launcher process.
- **SKSE needs its entry call.** A plain `LoadLibrary` of `skse64_1_6_1170.dll`
  loads it and does nothing: the loader's stub (`InjectDLLThreadData`,
  `skse64_loader_common/Inject.cpp`) also calls export ordinal 1,
  `StartSKSE`. `inject(..., entry_ordinal=1)` writes that stub byte for byte.
- **Screenshots** use `PrintWindow(PW_RENDERFULLCONTENT)`, which captures the
  D3D window on a hidden desktop. The desktop handle must stay open across
  find and capture: once this process closes it, the window handle reads as
  invalid here (`IsWindow` 0, `PrintWindow` error 1400). The window is
  measured in its own DPI mode (`GetWindowDpiAwarenessContext`), because
  `PrintWindow` draws it at that size. Forcing per-monitor-aware coordinates
  on a 125% display made an 800x450 bitmap around the 640x360 game frame
  (black bottom and right); forcing unaware coordinates cuts a DPI-aware
  window to its top-left part.

### <a id="pre-ae-exes"></a>SE 1.5.97 and VR 1.4.15 instances

**Code:** `tools/live/exe_builds.py`, `game_bridge/old_exe_stubs/`.

`build --exe se|vr` makes an instance run SE 1.5.97 or VR 1.4.15 from the
depot's unpacked exes (`--exe ae` goes back); the instance remembers its
choice. The first pre-AE build passes `--skse-archive <release .7z>` and
`--esl-archive <archive>`, each extracted once beside instance 1. Data is still
the AE install's.

- Every plugin there, Bethesda's masters and ours, has header version 1.71,
  which SE and VR refuse ([why](core_setup_check.md#older-skyrim)). Without a
  loader for it SE reaches the main menu with none of them loaded and `coc`
  hangs. The ESL-support mod players install is that loader: Backported
  Extended ESL Support on SE (it logs "Emulated old header version" per file),
  Skyrim VR ESL Support on VR, whose `Game.pex` is linked over SKSEVR's.

- The pre-AE exes import the original `binkw64.dll`, which the AE install no
  longer ships. A test-only stub exports its nine functions and answers 0; a
  null `BinkOpen` is "no video", which the game skips.
- They also import the old unversioned `SteamUser`/`SteamFriends`/`SteamUserStats`
  accessors, which AE's `steam_api64.dll` no longer exports (the loader fails with
  `0xC0000139`). A stub `steam_api64.dll` answers `SteamAPI_Init` false and every
  accessor null: both exes keep the init result as a flag (`this+0x140`, SE
  `0x13429a0`) and null-test the accessors' results before using them, so the
  game runs without Steam.
- LegacyRuntime and the bridge answer from their built-in pre-AE tables
  ([pre-AE tables](../reference/address_library_formats.md#pre-ae-tables));
  `VersionDb::Load` refuses every pre-AE runtime. SE still links the install's
  `version-1-5-97-0.bin`, which BEES needs: without it BEES shows a message
  box on the hidden desktop and SKSE's start call never returns. VR's ESL mod
  needs `version-1-4-15-0.csv` the same way. SSE Engine Fixes is left out (its AE build only). Pre-AE SKSE (2.0.20,
  SKSEVR) finds a plugin by its `SKSEPlugin_Query` export, not the AE version
  struct; without one it logs "does not appear to be an SKSE plugin" and skips
  it, so every DLL the instance loads, the bridge included, exports both.
- VR also needs `openvr_api.dll` (SteamVR's) and a headset. With none, launch
  points OpenVR at an instance-local `steamvr.vrsettings` (`VR_CONFIG_PATH`)
  that forces SteamVR's null driver; the player's own SteamVR settings are not
  touched. VR's profile is `My Games\Skyrim VR` with `SkyrimVR.ini`, its window
  class `Skyrim VR`. SKSEVR 2.0.12 reports the runtime as `010400F1`, so the
  tables and `IsVr()` ignore the low nibble.
- SKSEVR exports nothing: its `DllMain` starts it, so VR's SKSE is injected with
  a plain LoadLibrary (`skse_entry=None`). Calling ordinal 1 there, as on SE and
  AE, called a null `GetProcAddress` result and killed the game at once.
- VR links its vanilla masters and archives from the Skyrim VR install, not
  SSE's: `SkyrimVR.exe` forces `SkyrimVR.esm` (`sTestFile3`), and its player
  setup demands `Data\Meshes\questMarker.nif` (`sTargetLockModelName:VR`), found
  only in `Skyrim_VR - Main.bsa`; without it a null model crashes the
  loading thread. A source on another drive than the instances is copied to
  `<instance 1>\_other_drive` (hard links cannot cross drives) and linked from there;
  the [cleanup](#cleanup) deletes the copy once no instance links it.
- Checked 2026-12-12 on SE: smoke passes (QASmoke, no pausing menu, game time
  advancing), an Oblivion interior renders, every hook installs and no address
  is unresolved. VR, with the null headset: smoke passes the same way, an
  Oblivion interior renders, nothing is unresolved. VR's start varies by launch
  (a headset-calibration prompt whatever `bOneTimeCalibrationCompleted` says, its
  3D main menu, or neither), and coc does nothing while either is up, so `enter_cell`
  hides whichever is open (registered names `CalibrationOptionMenu`, `Main Menu`;
  message 3) and retries until `GetInCell` holds. Its first-run tutorial text
  still draws over the view.

### <a id="screenshots-and-auto-hdr"></a>Screenshots and Auto HDR: the game's own frame

With Windows' Auto HDR on (`AutoHDREnable=1` in `HKCU\Software\Microsoft\DirectX\UserGpuPreferences`),
the game's SDR output is converted to HDR, and `PrintWindow` reads that converted surface without tone
mapping it back. Measured on the instance: a gray 100 drew as 179, the whole range about 1.75x, clipped
above about 140; Skyrim's own `messagebox.swf` with the same patch read the same 179. Dark menus hide it;
a parchment one (Oblivion's look) comes out flat white. On the player's screen Windows shows the surface
correctly, so nothing in game is wrong.

`shot` therefore asks the bridge for `frame`: `game_bridge/plugin/frame_capture.cpp` swaps dxgi's
`IDXGISwapChain::Present` vtable slot (found from a throwaway swap chain, so no code is relocated) and,
on a request, copies back buffer 0 to a staging texture before the frame is shown. That is the game's
own SDR frame. With no bridge (during a load) `shot` falls back to `PrintWindow` and says so.

## <a id="sandbox"></a>Profile sandbox

The exe finds My Games (INIs, saves) and `Plugins.txt` through one import,
`SHGetFolderPathA` (CSIDL 5 and 0x1C); SKSE and our plugins use
`SHGetFolderPath`/`SHGetKnownFolderPath`. SKSE opens its log at
`_initterm_e`, before any plugin loads, so an SKSE plugin is too late.

`TESSandbox.dll` is injected **before** SKSE. It repoints shell32's export
table (everything bound later: SKSE, every plugin) and the exe's import slot
(bound already) at hooks that answer Documents and LocalAppData from
`TES_SANDBOX_DOCUMENTS` / `TES_SANDBOX_LOCALAPPDATA`. No code bytes change.
Verified: the player's `skse64.log`, `Skyrim.ini`, `SkyrimPrefs.ini` and
`Plugins.txt` kept their timestamps across every run.

<a id="sandbox-mute"></a>**Every run is muted, a recorded one too**, unless it asks for `--record DIR --sound`: at -40 dB a
full-level movie is still heard on the user's speakers (user, 2026-12-26). `--sound` sets `TES_SANDBOX_MUTE=2`: the session is held
unmuted at about -40 dB (level 0.01), and OBS's game capture records the game's
own audio (`capture_audio`). At level 0.001 (-60 dB) the track sat near -110 dBFS,
below what its AAC encoding keeps, and a sound could not be matched in it. OBS's capture follows the session's mute and volume:
a muted run recorded an audio track that was silent end to end (2026-11-29), NPC
lines included. Mode 0 and mode 1 put the level back to full.

At -40 dB a quiet sound still sat at the encoder's floor: a vault room tone and the terminal's
fan hum both measured -90 to -97 dBFS and could not be told apart. So the scene's game capture
carries an OBS Gain filter of +30 dB (`obs_record.GAME_AUDIO_GAIN_DB`), applied in OBS's float mix
before the AAC encoder; the speakers still get -40 dB. Routing the game to an output that plays
nowhere instead (Windows' per-app output device) was tried and dropped: the only such device on
the development machine, Steam Streaming Speakers, is disabled, and enabling one changes the
user's own sound setup.

With `TES_SANDBOX_MUTE=1` a thread re-mutes the process's Windows audio
session every 2 s (`hr=0` logged). Windows remembers that mute per exe path, so a later launch of the
same exe meant to be heard sets `TES_SANDBOX_MUTE=0`: the session is unmuted for its first minute. That mute is the ONLY silencing: the game
itself runs at `fAudioMasterVolume=1`, and never at 0. At game volume 0 the
engine does not wait out a line's voice file; it moves to the next response by
the text alone. Measured 2026-11-20 at real speed on the Emperor's greeting
(`chargen_emperor_in_cell`, `pace 1`): at volume 0 each response ended 0.85 to
2.98 s before its voice file did; at volume 1, with the session still muted,
0.07 to 0.93 s (the measure takes the longest voice type's file). The instance
ran at volume 0 from 2026-10-26 until then, so every line-timing reading in
between (`quiet`, `hear` waits, gaps) came from text-timed lines.

## <a id="sound-level"></a>Hearing a muted game: its peak meter

Windows' session meter (`IAudioMeterInformation`) reads what a program sends before its mute. Four running
instances, all muted, read 0.51, 0.04, 0.56 and 0.00 (2026-12-27). So whether a sound plays, starts at once or
fades with distance is measured: `python -m tools.live.sound_level <pid of SkyrimSE.exe> --seconds 5`, or
`meters(pid)` and `level(meters, seconds)` from a probe. Quiet what else sounds first, or compare on with off.
`proof sample --read "sound level"` charts it (the loudest of each 0.4 s) as proof.

## <a id="startup-popups"></a>Startup popups that pause the game

The box is a `MessageBoxMenu` (menu flag bit 0, pauses the game) that opens
7 to 9 s after launch, so world time stops for every later test. `launch`
re-applies the INIs that settle it every time:

| Popup | Cause | Setting |
|---|---|---|
| "Thanks for buying Skyrim Anniversary Edition!" with one button, DOWNLOAD | the main menu shows it (`0x947630` -> `0x946250` on 1.6.1170) while `bFreebiesSeen` (`0x2017cb0`) is 0, and sets it to 1 as it does; `launch` rewrites SkyrimPrefs.ini, so it was 0 again every time | `bFreebiesSeen:General=1` |
| `Login Menu` | OUR answer to that box: `press_message_button` pressed DOWNLOAD, which opens the Creations login | none needed once the box is gone |
| "Couldn't connect to the Bethesda.net servers." | the main-menu login, still attempted with the platform off | `bAutoSkipMainMenuLogin:Bethesda.net=1` |

Measured 2026-12-22, 16 s at the main menu: the box on 5 of 6 launches
without `bFreebiesSeen`, 0 of 4 with it. `bUpsellOwned:General=1` and
`bEnablePlatform:Bethesda.net=0` do not suppress it.

`enter_cell` still dismisses popups before and after the `coc`; a script that
enters a cell without it must check `open_menus` for a pausing menu first. The
registered name of `LoginMenu::loginMenu` is `Login Menu`. A menu is
force-hidden with UI message 4 (kForceHide); 3 (kHide) leaves a
`MessageBoxMenu` open. `tcl` also stops all Havok simulation, not only the
player's collision.

A `MessageBoxMenu` is answered with its first button (`press_message_button`),
not force-hidden: a box opened by a script's `Message.Show` waits for that
answer, and a force-hidden box never sends one. The script's stack stays
suspended forever, and a converted per-frame script whose guard expires after
60 s runs again and reopens the box. New Vegas's `VPreorderClassicSCRIPT`
("Classic Pack items added") did exactly this, pausing the game every minute
and never setting `VDLCPackQuest.bClassicItemsGiven`; pressing OK set it to 1
and the box stopped. The same holds for `test_instance close MessageBoxMenu`.

## <a id="console-without-a-keystroke"></a>Console without a keystroke

The bridge used to need one real, typed console command per session to
capture the console's "execution context". On 1.6.1170 that context is the
ScriptCompiler, and nothing on the compile path reads it: ConsoleExecute
(id 21954, `0x3412d0`) only forwards it to CompileAndRun (`0x343c20`), which
only passes it as `this` to `0x344af0`, `0x343e80`, `0x345390` and
`0x345270`, none of which dereferences it. `ExecOne` therefore passes a zeroed
stand-in until the game's own pointer is captured.

Two faults hid behind the bootstrap:

- **MemAlloc's heap.** `AllocScriptObject` called MemoryManager::Allocate
  (id 68115) with a null `this`; it reads `[this+0x28]` first and faulted at
  `SkyrimSE.exe+0xcc40f6`. The engine passes the global at id 400188 in all
  7,034 of its calls; the bridge now does too.
- **Off-thread probe.** `IsGameLoaded()` ran a console command from the pipe
  thread; the Script constructor faults off the main thread, so every `ping`
  at the main menu returned `E_INTERNAL unknown`. The probe now runs on the
  main thread, and `MenuManager::IsMenuOpen("Main Menu")` decides first,
  because the player object already exists at the main menu.
- **Never zero a block from the game's allocator.** MemAlloc (id 68115) returns
  memory carrying allocator bookkeeping (the first qwords of a fresh 0x80 block
  are heap pointers). A `memset(mem, 0, 0x80)` before `Script::ctor` in
  `game_bridge/plugin/script_object.cpp` made the console executor compile the
  script and do nothing, with every piece verified correct in isolation (vtable,
  `[+0x1A]=0x13`, text at `+0x38`, compiler index 1, Script as arg2). A
  constructor initializes every field it owns; zero only fields you own, after
  construction. Found by running `resolve`/`readmem`/`call`/`hookstats`
  primitives against the live process: console hook 0 hits vs Papyrus hook
  23,916 proved the detour was fine and the commands never executed.

Task faults are logged with code and module offset
(`main thread: task faulted, code C0000005 at SkyrimSE.exe+0x...`) instead of
surfacing as a bare "handler did not produce a result".

A `coc` keeps the console's print mode on through the cell load, and every
condition evaluated then echoes: 10.5 MB for one `coc QASmoke`. Capture is
capped at 64 KB (`[output truncated]`).

### <a id="adjusting-a-kept-game"></a>Adjusting a kept game: the bridge, never a relaunch

A run with `--keep` leaves the game up. Anything still to set up for a look (camera, pose, an item) goes
through the instance's own bridge pipe, `test_instance.PIPE` (`\\.\pipe\tes_test_bridge`, plus ` N` for
instance N): `Bridge(pipe=PIPE).console(...)` or `.call(...)`, then `shot`. Each command takes seconds,
whereas editing the case and rerunning means a relaunch and the whole file over again. The bridge CLI's
`--pipe` flag loses a backslash through the shell wrapper, so import `PIPE` from Python instead.

Seeing the player in third person (measured on the hybrid split-gauntlet check):

- The console has no third-person command, and `cgf` is not a console command here ("unknown console
  command"). MWScript `PCForce3rdPerson` compiles but the runtime does nothing with it.
- <a id="black-grass"></a>**All shader grass renders one flat color on an instance (black, sometimes blue or magenta),
  vanilla's included; it is never a mesh, texture or record bug.** The same Redguard plants were blue, then black, in
  one launch and magenta in another; a missing texture would show whole square cards, not cut-out blades. Seen on Whiterun's own grass (2026-12-22, RTX 4080, driver 610.88). Cause not found. The live game
  runs Community Shaders, which replaces the grass shader, and its grass is fine. Ruled out, each by a shot: the High
  preset; no DLL but TESGameBridge; the 1.5.97 exe; white LAND vertex colors; every on/off setting in Display, Grass,
  Lighting, LOD and the like flipped live (`bDisableZPrepassOutput` only removes the grass), and 83 numeric ones.
  Judge placement and silhouette on the instance; for color, stand the same models up as STATs from a scratch plugin.
- <a id="face-fix"></a>**Dark NPC faces are the missing Face Discoloration Fix, never a record bug.**
  Converted NPCs ship no FaceGen, and without `FaceGenFixes.dll` the engine draws their faces dark.
  `build` links it into every instance from the user's mod staging (`FACE_FIX` in `test_instance.py`)
  and warns when it is missing; a dark face on an instance built before 2026-12-15 means rebuild.
- <a id="startup-race"></a>**A launch that dies at SkyrimSE+0x14ddb9d before the bridge answers is that DLL's race.**
  `FaceGenFixes.dll` writes its hook while the render thread runs the code under it (2 launches of about 60 on
  2026-12-24). It is on test instances only. `startup_race.py` reads the Windows event log and starts the game again
  for that exact fault, once; any other early exit still fails the run.
- `bridge.call(id=55565, args_=[0, 0, 0])` calls `Game.ForceThirdPerson` by its Address Library id
  (result 1); the camera switches.
- Then `tfc` frees the camera where it stands, and `player.setpos x ...` / `player.setangle z ...` put the
  player in front of it, facing it. A first-person player stays invisible in front of a `tfc` camera.
- <a id="invisible-items-are-setup"></a>🛑 **AN INVISIBLE WEAPON OR ARMOR PIECE ON THE INSTANCE:
  CHECK THE INSTANCE FOR STALE FILES BEFORE ANY DIAGNOSIS.** It has cost several sessions hours
  (Morrowind armor skin, the thrown-knife cuirass, the Fat Man, an undrawn 10mm SMG). The known cause is
  sidecars and graph fragments of a mod the build did not load, left under `Data/SKSE` by an earlier
  build ([below](#stale-mod-files)): list `Data/SKSE/Plugins` (`LegacyRuntime/`, `CreatureRuntime/animation/`
  and the old `MorrowindRuntime/`, `TESRuntime/`, `FalloutRuntime/` paths the runtime still reads) and
  rebuild if anything there belongs to another game. Each game must work alone and together.
- <a id="stale-mod-files"></a>🛑 **A "Fallout 3 only" instance once still ran New Vegas's gun graph, and
  the first person had NO ARMS AND NO GUN AT ALL.** `build` linked each mod's loose files but never
  removed what an earlier build had linked from a mod it now left out: after a New Vegas build, `build
  --mod Fallout3.esm` kept `CreatureRuntime/animation/FalloutNV.json`, `LegacyRuntime/FalloutNV.guns.json`
  and 311 other New Vegas files. CreatureRuntime then applied New Vegas's higher
  [claim](tes_runtime_guns.md#two-games) ("claim: ... from Fallout3 dropped") and ran New Vegas's graph
  against clips that are only in New Vegas's archives, so even the 10mm pistol showed no hands. The user's
  game (Fallout 3 alone) logs every graph "patched by Fallout3", so every earlier "Fallout 3 only" proof had
  tested a different game. A record of the previous build's links (`linked_files.txt`) did not fix it:
  files from before the record, or from builds it never saw (on 12-09, `LegacyRuntime/Fallout3`, `Oblivion`,
  `Nehrim`, `TR_Mainland`, `Tamriel_Data` and `MorrowindRuntime/Fallout3`, `FalloutNV`, `Morrowind` on a
  New Vegas build, whose SMG then never drew), stayed forever. `build` now removes every file under
  `Data/SKSE` this build did not link (`drop_unlinked_mod_files`), before the runtime DLLs, bridge and
  address library are placed again. **Check after every build:** `CreatureRuntime.log` must
  show `patched by <the game under test>` and no `claim: ... dropped` for a game you did not load.
- `proof` and the case `look` step place the camera through `tools/live/look.py`, which reads the camera state's id
  (free = 3) from memory: `tfc`'s printed answer can be lost in a busy console, and a pose written over another state's
  memory crashed the game (2026-12-21).
- **Equip every item before `tfc`.** An item equipped while `tfc` is on never draws: the body it covers
  is hidden and the item itself is missing, so the actor shows a see-through hole where the clothing
  should be. Measured on hybrid Morrowind: `expensive_shirt_01_a` equipped under `tfc` was invisible
  (so was `common_shirt_02` re-equipped there, and so was the common shirt's own mesh copied to the
  expensive shirt's path), while the same shirts swapped in plain third person drew correctly.
  For a second outfit, relaunch (or leave `tfc`, swap, and frame the shot again).

### <a id="attack-button"></a>The attack button: a real click, not `player.sae`

`player.sae TES4GunFire` sends a graph event and skips the input path: no action dispatcher, no
`ActionRightRelease`, none of the hooks on them. A click bug (a release arriving early, a held button,
a double click) cannot show that way. `python tools/live/attack_button.py --instance N [--hold s]
[--taps n] [--gap s]` builds a `ButtonEvent` for the "Right Attack/Block" user event in game memory and
hands it to PlayerControls' own `AttackBlockHandler::ProcessButton`: one press, a held frame every
1/30 s while `--hold` lasts, one release. The chain and offsets are in the tool's docstring. Measured on
Fallout 3's `MQ04Mine` (automatic): a 0.15 s tap and a 3.5 s hold each played exactly what a mouse does
in the user's log (`ActionRightAttack`, then `ActionRightRelease`).

`--dispatch` hands the event to every sink of the engine's input event source (id 402776: console
hotkeys, MenuControls, PlayerControls, SKSE's, the movie player) instead of one handler, as a real key
press reaches them, so Papyrus `OnKeyDown` fires too. `proof shot`/`sample --press <control>` taps one as the capture starts. `--event Jump --dispatch` makes the player jump
(JumpHandler) and Redguard's rope leap (`TMRgMove`'s `OnKeyDown`). Measured on RGCATACOMB's walkway: a
76-unit rise.

### <a id="runtime-input"></a>Menus and the runtime's hotkeys: `open`, `close`, `press`, `point`, `click`, `control`, `type`

**Code:** `tools/live/runtime_input.py`; subcommands of `test_instance`.

- `open <Menu>` / `close <Menu>` post the engine's show (1) / force-hide (4) UI
  message to a menu by name, the calls `tes_runtime/common/ui_message.cpp`
  makes. `open StatsMenu` shows Skyrim's perks.
- A case's `press <ticks> <control>` step (Morrowind cases too) sends the engine's own input event;
  `Right Attack/Block` is the mouse button, an attack with the weapon in hand.
- `point X,Y` and `click X,Y` move and press the mouse at a place on the 1280 x 720 stage in the runtime's topmost menu,
  and `control <name>` gives it a menu control (Up, Down, Left, Right, Accept, Cancel), each through its ProcessMessage.
- `type <text>` types letters, digits and spaces into that menu: for each its key-down event, then its character
  event, the pair the engine sends while text input is raised.
- `press <key>` presses a key the runtime polls. The character sheet's hotkey
  reads `GetAsyncKeyState` and checks that `GetForegroundWindow` belongs to
  the game; on a hidden desktop both say no (they answer for the user's input
  desktop). So, for 0.5 s, LegacyRuntime.dll's own import slots for those two
  point at stubs in the game: "the game's window is in front" (found by
  `FindWindowA` called inside the game, which searches its own desktop) and
  "this key is down"; then the slots are restored. System DLLs share one base
  per session, so the tool reads `GetProcAddress` in its own process and calls
  the same address through the bridge (`VirtualProtect`, `GetModuleHandleA`,
  `FindWindowA`). Nothing shipped changes, and nothing is patched while no key
  is held.

The character sheet opens only over the perks (the hotkey and the perks
button both toggle it there; in the world only on a build that cannot see the
perks menu), so: `open StatsMenu`, then `press C`, then `shot` (with
`launch --hd` for a 2560x1440 frame).

## <a id="mwscript-cases"></a>MWScript opcode cases

```bash
python -m tools.live.test_instance build --mod Morrowind.esm   # links output/Morrowind.esm + runtime DLLs
python -m tools.live.test_instance mwtest [--cases X.mwtest] [--keep]
```

`build --mod <name>` hard-links the converted `output/<name>` tree (the
plugins at its root are enabled) and the runtime DLLs from `MODS[MOD_NAME]`
in `package_runtime_dll.py`. It also writes the menus the package composes
(`morrowind_menus`, `chargen_table`). Without them the dialogue window has no
movie: `LoadMovie('morrowind_dialogue') FAILED`, and the conversation closes the
moment it opens. A file is removed before it is written, so a write can never
go through a hard link into `output/`.

<a id="hybrid-shared-assets"></a>A plugin exported in hybrid mode names its
borrowed Morroblivion meshes under `meshes\morroblivion\`, which only the loose
`output/Morroblivion Hybrid Assets` ships, so `build` links that mod too
(`hybrid_mods`). Without it, `Morrowind.esm` crashed the game in Seyda Neen:
a placed `ex_de_railing_02` had no 3D, and the engine's queued reference task
(ID 13023 calling ID 19116, `SkyrimSE+0x2bff03`) read through the null. That
happened both loading a save there and on `chargen_hatch`'s move onto the ship.
<a id="game-selector-always"></a>Every build that links converted mods also links
`output/TESGameSelect` (`game_select_mods`), as every player has it. Without its
prompt, New Game runs Skyrim's own cart opening with the converted world loaded:
Skyrim's chargen opens the RaceSex menu, and actor positions read then are
Skyrim's opening, not the chosen game's start.

<a id="body-slots-patch"></a>Every build that links converted mods also links
`output/Body Slots Patch` when it has been built (`body_patch_mods`), last in
the load order, as a player installs it. Converted armor is made for the split
skin it writes (torso, legs, calves and right hand as their own addons and
slots: [body slots](asset_convert_armor.md#body-slot-layout)), so without it
the instance shows how armor covers vanilla's unsplit body, not the player's.
Its only master is Skyrim.esm. It is not rebuilt here: run
`--modify-body-meshes` after a plugin's records change.

`mwtest` launches with `TES_MW_TEST_CASES`/`TES_MW_TEST_RESULTS` set, `coc`s,
and waits for the `done` line. MorrowindRuntime's test runner
(`test_runner.cpp`) is driven by the object tick once the player is in a cell.
A case is a list of steps, run in file order:

| Step | Does |
|---|---|
| `run` + MWScript lines | runs the body as `actor` through the OpenMW interpreter |
| `wait <ticks>` | lets that many ticks pass |
| `expect <condition>` | wraps it as `if ( cond ) set TestResult to 1 else ... 0`; -1 means the probe did not compile or run |
| `talk <npc>` | activates the NPC as the player does, then waits up to 90 ticks for the conversation to open; a conversation already open with `npc` is taken as is, one left open with someone else gets its Goodbye first (MW backend; `approach` likewise, except that a conversation the approach walk itself started -- a trigger's force greet -- ends the step, and a Goodbye a line's choices refuse fails it after kHeldTicks: FO3 r73 pressed Goodbye against Li's Taft greeting for 30 minutes) |
| `ask <topic>` | clicks a topic the list shows; fails naming the listed topics when it is not there |
| `unlisted <topic>` | a check, at once: the open conversation does not list the topic (whole text, any case); fails naming the listed topics. Baurus's `unlisted "Rumors"` (`0040_chargen_baurus`) guards the No Rumors flag |
| `choose <n>` | answers pending choice `n`; fails naming the pending choices |
| `bye` | clicks Goodbye; fails while a choice locks it |
| `bye if open` / `bye if not <npc>` | closes a greeting met on the way, if any; the second leaves a conversation with `<npc>` open |
| `button <n>` | clicks button `n` of the open MessageBox once it has been up 2 ticks, then waits (up to 30 ticks) for that box to close, so the next `button` never clicks a box that is still closing. MorrowindRuntime's class quiz raises its next box at once; before the wait, one `button` answered two questions (2026-11-17) |
| `activate <ref>` | activates the reference as the player does, without waiting for a conversation |
| `until <ticks> <condition>` | waits for the condition to hold; fails the case after `ticks` with the condition's `left`. On a machine short of time the wait also lasts 0.5 s of game a tick, up to six times the ticks (`catacomb_exit` got 216 s of game for its 1500). A TES4 condition takes ` \|\| ` alternatives of ` && ` parts, judged in the same tick (three blades hidden at once: separate `until`s let the first show again by the third) |
| `rest <max>[x<hours>] <bed\|-> <condition>` | sleeps `hours` (default 1) in the bed, or waits on the spot for `-`, up to `max` times until the condition holds; each sleep counts once, when its Sleep/Wait menu closes. A script that counts `Day` changes (stronghold builders, Boethiah's shrine) takes `x24`: one day per sleep, seconds instead of ~30 min of 1-hour sleeps |

An action with no `wait` after it settles for 2 ticks. An action that fails
ends its case; a failed `expect` does not. The clicks are the window's own calls (`ConversationAsk` and the
rest, handed to the runner through `SetTestConversation`). While a menu other
than the conversation holds the game, a `run`, `activate`, `until`, `walk`, `steer`, `press` or `talk` (also one
already waiting for its conversation) waits for it to close, and every other step goes on: a `button` has to
click the MessageBox that holds the game. A one-button notice held 30 ticks is clicked (`DismissNotice`); a
`talk` waiting for its conversation used to ignore one, and Fallout 3's radiation notice ended mq05_fuses (r63). After 300 held ticks the case fails
with "a menu holds the game" rather than the run hanging; the sleep/wait menu
gets 20 times that (`kSleepHeldFactor`), because a 24-hour sleep runs in real
time at 1x and outlasts 300 ticks (Raven Rock's `co_brawl`). A `follow` step
that already stands at its spot issues no new move: each move set `MoveLanding`,
which holds every `until` (`co_thief` hung on it). A `follow` stops at a load
door: the test distance between references in different places (an interior
cell, a worldspace) is unreachable (`TestDistance`, legacy/game_calls.cpp), and
the case takes the door after the leader. Papyrus GetDistance measures across
worldspaces; before this, Oblivion mq05_sewer_plan (12-19) put the player at
Baurus's Palace-district trail inside Elven Gardens, in the wall's void.

One JSON line per case records `ok`, the step `error` if one failed, each
verdict, `said` (the newest history line after each conversation step), and
the stubbed (unported) commands the case reached for the first time. `mwtest
--stop-on-fail` (`TES_MW_TEST_STOP_ON_FAIL`) ends the run at the first failing
case, for cases that build on each other; the `done` line counts the `skipped`
ones.

```
case skill
actor player
run
player->SetBluntWeapon 42
wait 2
expect player->GetBluntWeapon == 42
end

case talk_ask_bye
talk arrille
ask little advice
bye
end
```

`actor` (default `player`) is optional; `#` starts a comment only at the
beginning of a line, and `actor` is a directive only outside a `run` body.

The verdict global exists only at run time, so the compile context falls back
to `State().HasGlobal` (as `DialogueContext` already did at run time).

Cases live in `tes_runtime/morrowind/testdata/ingame/`. `mwtest` joins every
`*.mwtest` there in name order, so a later file can rely on an earlier one:
`40_npc.mwtest` starts with `PositionCell` into Arrille's Tradehouse.
`20_stats.mwtest` is generated (Set, Mod, Get of every attribute, skill and
effect).

- **A failing check carries `left`**, the value its left side read
  (`set TestResult to <left side>`), so a failure says what the game held.
- **Coverage:** the closing line lists `uncovered`, the commands with a real
  opcode (`RealCommands()`: keywords whose code `InstallReal` answers) that
  no case's script or expect names. `script_test` prints the same list
  offline, with no game.
- `==` on a regenerating value (health, fatigue) is a bad case: health read
  150.14 two ticks after `ModCurrentHealth`. Use a range.

2026-10-24: 174 cases, all passing. They cover 345 of the 365 real commands.
The 20 left either open a menu or a conversation (`EnableRaceMenu`,
`ShowRestMenu`, `PlayBink`, `ForceGreeting`, `Choice`, `Goodbye`,
`GetButtonPressed`, `Activate`), end the session (`GoToJail`, `SetDelete`), or
need an ID not yet chosen (soul gems, a lockable reference, a corpse for
`Resurrect`). A menu case needs the runner to close the menu it opened.
Cases with no `expect` only prove a command compiles and runs. Building them
found seven runtime bugs, all fixed and documented in
[morrowind_runtime.md](morrowind_runtime.md): `set GameHour` reverted
([the clock](morrowind_runtime.md#the-clock)), `ModPCCrimeLevel` after a set
([crime](morrowind_runtime.md#crime-is-the-engines)), `ModHealth` never
raising the maximum, magic-effect `Set`/`Mod`
([stat commands](morrowind_runtime.md#stat-commands)), and `GetScale` read
with the race height and stale after `SetScale`
([scale](morrowind_runtime.md#scale)), and `Position` not moving anything
([one engine move](morrowind_runtime.md#place-at)).

## <a id="speed"></a>Speed and resources

```bash
python -m tools.live.test_instance speed [--ini General:iFPSClamp=30] [--console "sgtm 4"] [--seconds 10]
```

The profile's SkyrimPrefs.ini starts from the launcher's `Low.ini` preset at
640×360. Both INIs live in the sandbox profile (`_profile\Documents\My
Games`), never the player's. `speed` reports game seconds per real second and
the engine's two per-frame deltas (ids 410199 and 410200).

The speed-up is Skyrim's own `iFPSClamp=N` ([General] in Skyrim.ini): every
frame advances the game a fixed 1/N s however long it took to draw. The
instance draws about 60 frames a second, so the speed is about 60/N, measured
2026-10-24 in QASmoke: N=15 4.19×, N=6 11.18×, N=3 24.5×. The cost did not
change with it: about 1.3 cores of 32 and 2 GB at 1× and at 10×. `--fast`
sets N=60 with vsync and the frame lock off (`FAST_INI`, which also lifts the path queue cap 25x): uncapped frames of
1/60 s each, 27× in QASmoke. The runtime's pace governor
(`game_calls_query.cpp` `PaceFrames`) then steers that fixed step toward 25×
real time.

**Long steps change movement (OPEN).** An actor's character controller
integrates once per frame with the whole frame delta (Havok substeps, `fMaxTime`
and `uMaxNumPhysicsStepsPerUpdate` changed nothing,
mwscript_full_runs_archive_1.md), so the governor's steps (up to 90 ms, [why](#the-longest-step)) walk
and climb differently from play. The governor ran FO3's Project Purity at 85 ms
frames, and Sarah Lyons stood frozen on `PPLabStairs01` at its top (fo3 p5, s1,
s2, p11) or beside its foot off her route (fo3 p8, p10), path still
"following". Capping the step at 33.3 ms got her up the flight but not over its
top, and cost the speed (8.5-10x at Purity): rejected (USER 12-11). Raising the
controller's own sub-steps (bhkCharacterController::Update, 78275: N = 1 +
trunc(20 x delta) capped at 2, patched to rate 50 / cap 6, about 16 ms pieces)
changed nothing at 80 ms steps (fo3 p12), so the per-frame difference is not in
that integrate. Not yet known what it is.

<a id="physics-covers-the-frame"></a>**Physics covers the whole frame.** Skyrim makes at most
`uMaxNumPhysicsStepsPerUpdate` (3) physics steps of `fMaxTime` (1/60 s) a frame, 50 ms of the governor's 88 ms. A
keyframed body still reaches its place each frame, so its velocity came out 88/50 too high, and whoever stood on it was
carried at 1.76 times its speed, thrown up and left in the air (Redguard's cavern fish, 2026-12-23: 88 units a point
where the fish made 50). `--fast` allows 6 steps (100 ms), and 3 of the 1/30 s steps of a complex scene; each step
stays as long as in play. A player at 20 frames a second or more never reaches the cap.

The runtime's own tick follows game time, not the wall clock. It still wakes
30 times a real second, but each wake runs ONE tick covering the game time
the frame timer advanced since the last wake (id 410196, `+0x20`, a ms clock
that adds each clamped frame delta), capped at 1 s. Several fixed ticks per
wake broke cases at 1×: an `AddItem` and the `GetItemCount` after it landed
in the same frame, and the count does not see an item added that frame.

### <a id="papyrus-rounds-follow-the-step"></a>Papyrus rounds follow the step

A Papyrus stack makes one ObjectReference ("delayed") native call per VM round,
and the engine runs one round a frame: job-list job 39074 calls the SkyrimVM
update (53926), and the tasklets (53927) and the two delay-functor queues
(53928, 53929) drain once. At 60 fps that is about 60 rounds a game second; at
the governor's ~61 ms step it is about 16, so a poll pass of N native calls
spans about 3.7 times the game time it spans in play. Measured 2026-12-19 on the
authored (unswept) Nehrim gondola script: 13 passes in its 45 s ride, 3.45 s
each, and the gondola skipped its 182-unit marker window in 7 of 10 runs.

`VmFunctorsBHook` (`legacy/game_calls_query.cpp`) wraps the second functor queue at the end of the
engine job "Post process" (39092): after the frame's own round it runs one more full round (update, tasklets,
functors A, functors B) per further 1/60 s of the step, within a quarter
of the frame's real time at the target speed (`kVmRoundShare`), so a VM with
more work than that gets what fits and the game keeps its speed. After: 49
passes, 0.92 s each, the gondola stops at x 9057 (Oblivion's), 6/6, 20-35×.
The pace log line counts the extra rounds; an unclamped game has no step and
runs none.

<a id="extra-rounds-run-after-the-frame"></a>**The rounds run after the frame, never in the VM update job**
(2026-12-26). Until then they ran inside "VM update" (39074), which the engine runs beside "Combat and magic" and the
actor jobs. The engine drains the functor queues only in "VM render-safe" (39073) and "Post process", behind its sync
points: a delayed call (SetPos, Cast, Enable) changes the world. Nehrim MQ31 hung in 2 of 6 passes as Esara cast twelve
shockwaves at once: a job worker looped forever in the allocator on a free list holding one block twice, a small array
of consecutive 32-bit numbers of 16 bytes in one dump and 32 in the other (an array growing on two threads frees its old
buffer twice). Only test runs had this: an unclamped game runs no extra round. Rare faults of test runs only (effect
lists 0x5acc43 / 0x5c3b9c, silent exits) may be the same; not shown.

Tried and wrong: raising `fUpdateBudgetMS`/`fExtraTaskletBudgetMS` (no change);
rounds from Main::Update's direct call (36564 +0x533, gated off in game); rounds
without the tasklet update (passes stayed ~3.1 s). Uncapped rounds spiralled
Oblivion chargen to 4× (100 ms steps, 5 rounds each) and cost
ambush_a_baurus_warns; the real-time share fixed it. The swept distance
(script_convert.md) and `StepTo` stay: TES4 tests every frame, and a 0.9 s pass
still overshoots a fast mover.

### <a id="glides-tick-on-game-time"></a>Glides tick on game time

A script's per-frame SetPos is a glide the runtime re-aims 30 times a real second (`legacy/spin.cpp`), which at 25x is
0.8 s of game time: Nehrim's signal beam (`MQ14Strahl01Script`) trailed its script by 1-2 s or more, and the script,
which must see it above 5300 within 2.3 s, froze and left MQ14 at 15 (runs mc120, mc121, 2026-12-23). The case
runner's 1 ms call (`HeldTick`, `legacy/test_game.cpp`) ticks the glides once per 1/30 s of game time as well, the rate
play gives them. The glides' own clock is the frame clock in every game
([script_convert](script_convert.md#gamemode-steps-are-rates)).

### <a id="wanderers-in-the-path-queue"></a>Wanderers keep to Skyrim's path limit
**Code:** `tes_runtime/legacy/test_path_queue.cpp`. `--fast` raises [the path queue's cap](tes5_import_package.md#the-pathing-queue-cap)
from 50 to 1250, and a place with many wanderers fills that as well. A sandboxing creature asks for a path without a goal (its x is FLT_MAX)
again on every frame until one is solved, and the solver works in real time. The eleven zombies of N'Gasta's isle took the queue from 0 to
1250 in 1.5 s and held it there: "Could not build path" for N'Gasta, who skipped the last 200 units to his gate in one run of three and once greeted
Cyrus 14 s (340 s of game time) late (2026-12-25). Test runs now refuse a wanderer's request past Skyrim's own 50, as the game does in
play, and take everyone else's: 47 to 51 waiting at the gate.

### <a id="the-dialogue-menu-fades-on-game-time"></a>The dialogue menu fades on game time

The engine advances the Dialogue Menu's movie by real time. At test speed a frame is about 2 ms real
and 50 ms game, so the menu's closing fade lasted about 7 game seconds: a conversation started in that
time (a forced greeting right after a Goodbye) opened into the old menu and was swallowed by its close.
`RunMovieOnGameClock` (`legacy/test_menu_clock.cpp`) hooks that menu's `AdvanceMovie` (vtable slot 5) and
passes the frame's fixed step when it is longer than the real time given, which is what a player's frame
gives it. Only the case runner installs it.

It was not the cause of the `se05_kithlan` stall, which is a script lock
([a call reads its callee twice](script_convert.md#a-call-reads-its-callee-twice)).

### <a id="a-move-lands-at-its-spot"></a>A move lands at its spot; requests are read every 0.02 s

A step the player does at once must not let game time pass at test speed. Two waits did: `approach`'s move
waited a fixed 30 runtime ticks to land (a tick is 1/30 s of real time, so 1 s real, 25 game seconds at 25×),
and the TES4 harness read the runner's console and judge requests every 0.1 s (2.5 game seconds a request).
Run n58: Reman walks his 17:00 route through Erothin; the player landed in front of him, and when the memory
spell was cast he had gone round a city-wall corner (the runtime log: the spell struck
`ANCastleWallEx01Corner` 190 away, MQ05 stayed 6). From the checkpoint it passed.

`legacy/test_game.cpp` `MoveLanding` now ends a landing once the player stands within 64 of the spot the move
aimed at (at least 2 ticks after it, no loading screen up); 30 ticks remain the cap. `test_instance.py` reads
the results file every `TES4_POLL_SECONDS` (0.02 s) and parses it only when it changed.

The beat after `bye` was the same kind of wait: 30 ticks (`kByeSettleTicks`), "the moment a player takes before
moving off", 25 game seconds at test speed. Nehrim's thief Narel runs at stage 25 and MQ05NarelScript counts him
escaped once the player is outside and over 3,500 away: between his greeting and the player outside, `bye` and
its 30-tick beat took 60 ticks (about 50 game seconds), and "Der Dieb ist Euch entkommen." came every run.
`common/test_runner.cpp` now inserts a `beat` wait after every `bye`: one GAME second (`kByeBeatGameMs`, read from
the game's frame clock) and at least 3 ticks (`kByeFloorTicks`, past the two frames in which a speaker left
behind follows the player). The player now leaves the house 3 ticks after `bye`; Narel no longer escapes.
`test: tick N step K done` lines in the runtime log time every step.

### <a id="a-debugger-changes-the-pace"></a>A debugger changes the pace

With `--crash-capture` attached, Nehrim's Narel chase ran at about 2x with 100 ms steps, and he was seen jumping
between his route and the plank stair; without it, three runs held 24-28x and showed none of that. `proof run`
therefore attaches the debugger only with `--crash`: use it to catch a crash, never to judge movement.

### <a id="planned-steer-legs"></a>Planned steer legs

**Only when the player has a follower.** With nobody following, a case places the player (`approach`, `moveto`,
`setpos`, `coc`) at each trigger, plate or talk. MQ16 got 103 steered legs through empty halls (2026-12-24), which
cost hours and tested nothing of the conversion.

`steer` runs the player in a straight line and needs no navmesh, so it serves the places where the source has no path points on the player's side (Nehrim's soul temple, MQ16). Legs picked by eye off a map clip pits and walls: at x = 1110 one leg ran along the rim of a pit whose floor is 350 units lower. `tools/navmesh/steer_route.py` searches the route on the cell's own collision (a floor within 44 units of the last step, nothing solid within 32 units of the body) and prints the legs. A gate that a script has opened by then is left out with `--open <FormID>`.

### <a id="the-longest-step"></a>The longest step is 90 ms

**Code:** `tes_runtime/legacy/game_calls_query.cpp` (`kPaceMaxStep`).

The governor raises the frame step when frames come slowly, as when other sessions' builds fill the CPU. At its old cap
of 100 ms (a real 105 to 108) an actor sinks through a moving floor: `mq15_cage` dropped the player through the torture
cage into the lava. Every ride was logged frame by frame on 2026-12-22: all 5 falls came at a step of 98 to 100, none in
about 75 rides at 29 to 74 ms, and none in 40 rides held at 90 ms (a real 96). The cap costs at most a tenth of the
speed, and only on a machine that is already overloaded.

The cage's collision is not at fault: its five bodies are closed convex boxes (the floor is 12 units thick, the cage
moves at 60 units a second at most), so two-sided triangles cannot matter, and a two-sided build of it is identical byte
for byte. A game needs under 10 frames a second to show the fall.

<a id="the-shortest-held-step"></a>**Nor may a held step be shorter than 16.7 ms (2026-12-28).** The hold for a spoken line
([below](#a-line-starts-in-real-time)) set the step to 1 ms. The engine sets a keyframed body's velocity from the frame's length
and moves it by a physics step of 1/60 s, so each correction overshot about 16 times. `mq15_cage` again dropped the player into
the lava: read in the running game while Eldamil's line was held, the cage floor's body stood at 45, 238, -2,787 and 44,602
with the floor itself at 57. The hold now steps 1/60 s at most: the body stays within 9 units of its floor, 4 of 4 rides pass,
and every line that began did so before its script's wait was over (8 of 8).

### <a id="a-leader-off-the-navmesh"></a>A leader off the navmesh is put back on it

**Code:** `tes_runtime/common/test_runner.cpp` (`AsksForLeader`), `tools/navmesh/navmesh_rescue.py`.

Nehrim MQ05 (full17, 2026-12-23, 90 ms steps): Narel and a guard he fought ran off the walled street into the pool 475
below it, which holds no navmesh, and swam there "fighting" for the rest of the case. Put back on the street by hand he
killed the guard, left combat and ran to his next marker. When three step-backs did not get a followed NPC going, the
runner asks the harness the question a stalled `walk` asks, and an NPC off the mesh is put on the nearest mesh that has a
route to where its trail began. That route matters: the bank beside the pool is an island of 3,269 triangles.
An NPC on the mesh is left where it is.

Only MorrowindRuntime's runner sent the player's interior. A TES4 run sent none, so inside a building the tool answered from
the outdoor mesh at the same coordinates: Dratis, pressed against a floor candlestick in CahbaetBurgPart02 (2026-12-24),
was put 100 under the floor and fell for good, although he stood on the mesh (3 of 17 runs reached that rescue). The
harness now asks the game for the player's cell (`player_interior`). A name alone is not enough either: 68 names in Nehrim
cover 162 interiors, so `cell_of` takes the one whose mesh holds the start of the trail.

### <a id="an-actor-in-the-cameras-way"></a>An actor in the camera's way cannot use a door

**Code:** `tes_runtime/legacy/test_camera.cpp` (`KeepActorsUnfaded`).

Skyrim's third-person camera fades out an actor who stands between it and the player (1.6.1170 0x8e4eb4: fade state 2).
An actor going through a load door fades out too (state 4, with the door), and a door does that only for an actor whose
fade state is 0 (0x27df2d): one the camera has faded gets nothing. The path asks the door once
(`MovementMessageActivateDoor`), so the actor then stands there for good. In play the camera is rarely still at that
moment; the runner's player stands dead still behind whoever leads. Melvin outside the sanctum (Nehrim MQ06, full26,
2026-12-24): on his package, path "following", at the door's own path point, invisible (state 2, alpha 0). The state
is saved, so the checkpoint reproduced it every time. With the state set back to 0 by hand he still stood (nothing
asks the door again); with a fresh path he went in. In a test run the camera now fades out no actor. A first fix, the
player looking aside after 90 ticks, cannot work: the door is not asked again.

### <a id="rest-closes-its-menu"></a>`rest` closes the menu it opened

**Code:** `tes_runtime/common/test_runner.cpp` (`Rested`).

Nehrim MQ07 (full16, 2026-12-23): stage 75 was set in the ticks between `rest` using the bed again and the new
Sleep/Wait menu being up. The step ended on its condition and left the menu open, which pauses the game for good. While
the condition holds and the bed was just used, `rest` now waits for that menu and closes it.

### <a id="a-walk-off-without-a-trail"></a>A walk-off without a trail

**Code:** `tes_runtime/common/test_runner.cpp` (`StepBack`, `kOffLine`).

Nehrim MQ01 (full14, 2026-12-23): Porim stood at the mine door's landing, walking on the spot on a path 17 units long,
with the player 45 from him in his way. "The player walks off and comes back" was logged 22 times and moved nobody: the
trail starts anew in each cell and held only the spot beside him. The player set 300 aside by hand for half a second
was enough: Porim walked his whole way. Without a trail point 150 or more from the NPC the player now backs off 300 in a
straight line for 15 ticks.

### <a id="a-leader-held-by-a-long-step"></a>A leader held by a long step

**Code:** `tes_runtime/legacy/test_game.cpp` (`FreeLeader`), `tes_runtime/common/test_runner.cpp` (`KeepFollowing`).

When the followed NPC has stood still, `follow` first undoes what a long step may have done to it, then moves the player.

**A swing whose end was lost.** Nehrim MQ05 (full13, 2026-12-23, 90 ms): Narel killed the last guard and stood for 79
game minutes in his fighting stance, combat state 1 without a target. His attack state stayed 4 (next attack) although
the graph had left the swing (it refused `attackStop`), and the engine does not end a fight during a swing. Clearing the
state in the kept game ended the fight at once and he ran on to his next marker. Graph and code are Skyrim's own. `follow`
undoes both of these only for an NPC with nobody to fight: full17 put a fighting Narel onto the goal of a combat path.
`talk` does the same before it clicks again (2026-12-26): Arantheal in `mq31_tower` and `mq17_akarus` stood so, and an NPC in
combat does not talk. A `talk` followed by `bye if open` passes without a menu (2026-12-27): a greeting flagged Goodbye
can begin before the click and end the talk itself (`mq29_rising`, stage already set); the next `until` judges it.

**A step aside that never ends.** Nehrim MQ01 (full19, 2026-12-23): Porim ran the engine's own step-aside package (type
32, id `FF`) for 5 minutes: its path was 36 units long, he stood 4 past its last point, and it stayed "following" with the
player 1,300 away and with him set on that point. A package re-check freed him at once, as it did Narel (n78). `follow`
re-checks the package of a still leader only while it runs this one: an NPC that needs a re-check on a converted package
is a conversion bug to find.

**A run past the goal.** At 90 ms a running NPC cannot stop where its path ends. Nehrim MQ05 (full12, 2026-12-23): Narel's flight took him over
MQ05NarelMarker06 and on to a wall 247 units behind it, and 208 in a second run; his script wants him within 150 when it
looks, twice a second. The path is then complete, and Skyrim never starts a finished Travel again (neither `evp` nor
moving him made him walk), so the chase stood still for good. In play he stops on the marker. When the followed NPC has
stood still and its finished path led to its goal, but it stands 64 to 400 units away, `follow` now puts it on the goal.
A path that ended short of its goal is left alone: that is a stall to look at.

**A path the body has lost.** Nehrim MQ21 (2026-12-25, steps of 50 to 80 ms): Callisto, just out of a fight, stood 1.5
minutes on an open slope at (20279, -54366) with his own package running, a whole path to the marker and the arbiter on
"following", turning a few degrees back and forth. No collision was near, and neither moving the player, `evp`, nor putting
him on the same spot changed it; `resetai` sent him on at once. FO3's Sarah Lyons stood the same way on long steps and
[got up the flight at 33 ms](#speed). When the followed NPC has stood still on such a path, `follow` resets its AI, once a
spot (`onPath`). An NPC that something really blocks is not moved by this, so it still shows as a stall.

### <a id="cyrus-is-silent"></a>Cyrus is silent

**Code:** `tools/live/test_instance.py` (`silence_player`).

`build` turns [Cyrus's voice](tes_runtime_player_voice.md) off in the instance's own copy of `LegacyRuntime.ini`: a line lasts its real
seconds, 40 or more of game in a fast run, and the other person answers only after it. To test the voice, set `Enabled=1` under
`[PlayerVoice]` there after `build`.

### <a id="a-jump-is-as-high-as-in-play"></a>A jump is as high as in play

**Code:** `tes_runtime/legacy/test_jump.cpp` (`JumpHighAsInPlay`, called by a `press` of Jump).

The engine takes each step's gravity off the speed before it moves the player, so a jump loses half a step of its
take-off speed: at 90 ms a jump of 78 rose about 65 (read each millisecond on the Jail's ledge), and a potion's 380
about 350. Before each Jump press the harness sets `fJumpHeightMin` to the height that rises as high as play's at the
running step. That height counts the body's scale, by which the engine multiplies the setting: Redguard's gremlin (.171)
rose 67 of his 76 without it and missed the Jail's window.

### <a id="steering-aims-every-frame"></a>Steering aims every frame

`steer x y z` runs the player straight at a point. Its aim is set each frame (`SteerFrame`), not each
test tick: a tick at test speed is up to several hundred units of running, so the player circled a point
he had already passed. Arrival is kept once it happens, for the same reason. He stops 30 to 48 short of the point, so
where a leap needs a line, aim the `steer` that much past it. A `steer` that makes no headway jumps once, as a player at
a step does; still stuck, he goes round, first to one side, then the other (`WayRound`). A door he runs into ends the step (`TakenByDoor`: he is
a cell farther from the point than where he set out). Until 12-29 it ran on at the old place's coordinates: `ruins_door` failed with
Cyrus already in the ruins.

### <a id="a-walk-dropped-on-a-slope"></a>A walk the engine drops is asked for again

**Code:** `tes_runtime/legacy/test_game.cpp` (`RetryPath`, `PathDropped`).

`walk` has the engine's NPC pathing steer the player. On a slope at a long step the engine gives that path up (arbiter
state 0, "failed"), and the player stands or slides back. A person at the controls holds the stick and never has a path.
Measured 2026-12-22 on `RuinsRoomStaircaseB01` in XPXedilian01 (a smooth 35.7-degree ramp, navmesh on the ramp within a
few units), from the flat floor at its foot, the path asked for once:

| Walker | 45 ms | 90 ms |
|---|---|---|
| the player | 4 of 4 | 0 of 8 |
| an NPC (Kiliban), sent | 4 of 4 | 9 of 9 |
| the same NPC in combat, under its own AI | 6 of 7 | 7 of 7 |

So at 90 ms the drop is the steered player's. `walk` asks again after 10 ticks without movement, only when the engine has
given the path up; the wait doubles, up to 300 ticks, while an ask moves the player nowhere. A player held by an obstacle
or bad navmesh still has a path, is not asked for sooner than every 300 ticks, and so still shows as a stall.

Asking again is not enough on a long steep slope (2026-12-27, `mq07_to_stormwend`, about 42 degrees at (-33200, 187500), steps
of 70 to 90 ms on a busy PC): the player slid back as far as each ask took him, for four minutes, with a whole path every
time; the same with that morning's DLL. After six drops without 1,000 units of headway the walk now puts the player 150 further
along the engine's own path (`StepOnAlongPath`) and asks from there. A route the engine refuses gives no path, so it still stalls.

NPCs on their schedule meet it too (2026-12-28, `se05_mazaddha_confront`): at the foot of a 45-degree stair in Crucible the path
smoother refuses the way for an obstacle of the walker's own radius, 6 to 18 ahead of him on the stair (`tools/live/path_tap.py`).
Alone he asks again and gets up; two side by side hold each other there for hours. A case that needs an NPC at the end of such a
stair takes him wherever a player could.

What does not change the drop: the controller's sub-steps (20/s capped at 2, raised to 60/s capped at 8), and the ini
settings fMaxDistFromPathRadiusMult, fMovementBlockedTimer, fTotalDisplacementThresholdRadiusMult,
fDistFromPathForFollowingRadiusMult, fMinDist, fMinStairSpeed, fMinFailureDistance. The engine-side cause is not known.

OPEN: with the step rewritten to 16 ms from outside while the governor kept raising it (so a step that jumps between 16
and 32 or more), the same NPC stopped on the ramp in 8 of 12 climbs in one load and 0 of 7 in the next, and stood up to 85
game seconds there in combat. Uneven steps are not normal play, so this is not yet evidence of a bug a player meets.

### <a id="a-follower-in-the-way"></a>A walk stalled behind a follower steps past it

Morrowind b2_escort walks the player through shallow water with Sinnammu following. The walk stalled at
(94161, 163383): the player's Travel stood still with Sinnammu 65 units ahead on the walk line, out of combat, on her
follow package. A player walks round a companion who stops in front of them; the AI-driven player waits for good,
and the slide rescue answers "on the mesh". `legacy/game_calls_ai.cpp` `StepPastFollower`: once an AI walk has
stood still `kSteerStallTicks`, a follower of the player's within 160 that stands ahead within 64 of the walk
line has the player placed 110 past it on that line, and the walk's Travel is issued again; three times a walk.

The TES4 walk (`legacy/test_game.cpp`) had no such rule until 2026-12-22. Nehrim's walk to Stormwend stalled twice with
Kim 44 units ahead on the line: at (-32152, 186492) both stood still for 4.5 minutes, and at (-33200, 187450) the
player shuffled round her for five, never still long enough to count. So it measures headway: under 1,000 units in 150
ticks. The follower comes from the engine's own list on the player (`ExtraFollower`), as a TES4 companion fills none of
the runtime's follow slots. It passed with three steps past her in 28,000 units, so a TES4 walk may take ten.
The step goes to the follower's far side. In the Stormwend vault the walk's end lies southwest of the ladder while the
route leaves north past Kim: a step toward the end put the player in a dead-end pocket, and the held player's own
heading pointed south too.

OPEN: a companion in body contact on a narrow stair stops the steered player for good. In Nehrim's ErothinKerker02
(2026-12-22) every ask failed with Melvin 45 to 59 away; with him parked elsewhere, nothing else changed, the player set off
in 1 to 4 seconds, 3 of 3. The step past him landed behind a wall twice and the player fell out of the world. Four remedies
failed in game and were removed: stepping only while the engine has a path, going back along the walk's trail, taking the
follower's spot (the engine shoves the player back out), and asking after 2 ticks. The settings bUseActorAvoidBox,
bUseActorAvoidance, bUseVelocityObstacles, fMaxTimeBlockedByActors and the command SetNoAvoidance changed nothing.

At 10× and 24×, 4 of 186 cases fail because the case assumes time: `==` on
magicka and fatigue that regenerate, an angle read across ticks, and a fight
expected to end within 30 ticks. Not engine faults; they want ranges or
`until`.

### <a id="a-refused-save-leaves-none"></a>A refused checkpoint save leaves none

**Code:** `tools/live/test_instance.py` (`saved`).

The game refuses a save while a scene or a message box holds the player. The checkpoint of that case then stayed the
one of an older run, and `--from` the next case silently resumed a different playthrough: on 2026-12-22 the Nehrim
legs after `karick_soap_given` ran on a save of the day before, whose scripts still held a property a fix had bound
since (Arantheal stayed silent). The older save is now deleted before the new one is asked for, so a missing
checkpoint fails the run at its start.

### <a id="a-follower-steps-aside-on-the-trail"></a>`follow`: a step aside stays on the NPC's trail

An NPC that turns round and walks onto the player has the player step behind it. The spot was a point 60 behind its
new heading at its own height. In SE02 (12-21) Jayred turned on the ledge above the chasm by the Gardens gate
(-48113, 262): right after the step aside the trail dropped from z 1156 to 976, and he ended on the far lip
(-47804, 147), where he stood until the case failed. The spot is now the point of the NPC's own trail behind it, up
to the follow distance; with none farther off than the player already is, the player stays.

### <a id="a-follower-on-a-short-leash"></a>`follow <npc> <distance> close`: a short leash

**Code:** `test_runner.cpp` `KeepFollowing` (`kCloseLead`)

A player who stepped aside stays put until the NPC is 3 distances and 150 ahead (330 at the TES4 default of 60), so
that one starting to walk is not blocked again. Nehrim MQ09 forbids that: a soldier who sees the prisoner more than
270 from Reman ends the escape (`MQ09SoldatenScript`). Reman turns at Wolff's desk, walks onto the player, and the
case was lost whenever that happened in a soldier's sight (mc202, 2026-12-24). With `close` the player is after him
again at 1.5 distances. It is opt-in: Jayred (SE02) and Fawkes (Fallout 3) need the long hold.

### <a id="a-follower-under-the-floor"></a>A follower under the floor

**Code:** `tes_runtime/common/test_runner.cpp` (`RaiseTrail`, `KeepFollowing`)

`follow` puts the player on the leader's own trail. At test speed a leader who turns round on a stair can sink into it
for one long step: in full36 (Nehrim MQ12, ZwergenHalle) Haimon was at z 5832 where the tread lies at 5891. The player,
put on that point, began under the stair and fell 865 units, and Haimon waited for good, as a Follow leader does. Two
faults, both the harness's: a trail point kept the sunken height after the leader stood on the tread again, and the
"player is already there" test looked at x and y alone, so the fallen player was never fetched back. Now the trail's
points where the leader stands are raised to it, and a player 150 or more under the point is moved again.

### <a id="an-npc-under-the-terrain"></a>An NPC under the terrain

**Code:** `tes_runtime/legacy/test_sunk.cpp`, `RaiseSunk` in `test_game.cpp`, `Until` in `test_runner.cpp`, `until_line` in `tools/live/tes4_cases.py`

Nehrim MQ16: after the mages' fight, beside a low wall, Arantheal stood at z 3034.6 where the terrain lies at 3078, and never asked for a
path to Barateon's marker: under the terrain he is on no navmesh. The player put on that spot stands on the
ground, and Arantheal lifted out walked to the marker at once. An `until`
whose condition begins with a placed actor now carries it (`@<FormID>`, written by the harness), and that actor, standing
still for a real second 25 to 150 under the loaded terrain, is put back on it; deeper is a cave. The runtime log says so
(`stands under the terrain`), and names each NPC near the player the moment it goes under (`goes ... under the terrain`).

### <a id="a-bump-cuts-a-line"></a>A bump cuts a line

A `hear` can miss a line although its result script ran (Nehrim 2026-12-27: Dratis outside the sewer, Porim at the abbey;
1 pass in 4 to 14). The engine answers the player's body pushing an NPC with a "step aside" package (type 32, 1.6.1170 RVA
`0x66e080`, called from the bump handler `0x695aa0`), and starting it stops the line the NPC is on
(`0x68eb00`). Recorded for Porim: line begun, the bump 66 ms later, silence, stage set. `follow` had put the player 19 units
from him, and Dratis comes out of a door onto the spot the player stands on. Skyrim does the same in play, so nothing is
converted differently: a case keeps the player 150 or more from an NPC about to speak.

### <a id="a-follow-move-is-a-setpos-outdoors"></a>`follow <npc> <distance> setpos`: no teleport outdoors

A teleport of the player (`placeHere`) waits for every path search in flight: 0.36-0.43 s of real time each, measured
in SE02, where the way to Jayred's goal runs through a locked gate and most searches run to exhaustion. Every trail
step paid it, and the game ran at 0.1-0.8x through his lead. With `setpos` a step of up to 1,500 outdoors is the
console's SetPos (0.02 s, one queued task per axis); the lead runs at about 25x. It is opt-in and needs a distance: put
on the NPC's own spot, the player shoved Jayred off his route and off the navmesh, where he stood for good.

### <a id="a-stopped-escort-is-left-and-met-again"></a>A stopped escort is left and met again

**Code:** `tes_runtime/common/test_runner.cpp` (`StepBack`, `kStepBacks`).

MQ16, 2026-12-22: Martin leads the player out of the Elder Council Chambers with Ocato, Baurus, the Captain and a guard
around him, and in 1 full run and about 1 of 30 replays he froze on the way. Read on the kept game each time: his path
is a short partial one, its end is taken by a companion or lies against a door leaf, and the engine never plans again
while he cannot reach it. Two harness causes came first: the checkpoint at stage 21 left the player 800 to 1,500 units
behind (an escort waits past 500, and his companions closed round him), and `follow` stood the player on the door spot
he had overrun (4 freezes in 25 walks with the player there, 1 in 55 without). With the player along from the start and
200 behind him, about 4 walks in 156 still froze. A navmesh pin of both doorways did not help (4 in 60) and was removed.

After three step-backs in one place `follow` now walks the player back along the trail (up to 960 units), waits 120
ticks and returns: the escort's range gate goes false and true and its walk starts over, as for a person who walks off
and comes back. OPEN: whether the crowd also stops him at 60 frames a second is not known.

### <a id="a-cut-conversation-is-opened-again"></a>A conversation cut off is opened again

**Code:** `tes_runtime/common/test_runner.cpp` (`TalkAgain`).

Skyrim closes the dialogue menu when an enemy attacks the player; Oblivion stops the world while people talk. In MQ16 a
daedra cut off Martin's "We're too late" (2026-12-22), and the case failed at its first `ask` with "no conversation is
open". `ask` now goes back to the `talk` that opened the conversation, up to three times, when only `ask` and `wait`
steps stand between.

### <a id="defend-strikes-within-reach"></a>`defend` and `follow` strike only within reach

Both have the player kill whatever targets the player, a follower or the named ally. There was no distance limit, so in
MQ06 (12-21) `follow` killed golems 2 and 3, parked 2,500 above the sanctum until their script sets them down, and
golem 1 from 3,400 away: the quest ran from stage 16 to 31 before Melvin's scene could open. An attacker more than
2,048 from the player is now left alone until it comes closer, which one that can reach the player does.

`defend <ally>` also counts the reach from the ally, since the player fights at that actor's side. Measured from the
player alone (12-22, `mq16_to_temple_district`), a spawned daedra about 2,300 from the player, who was still on the
door's landing, killed the mortal Martin 28 game seconds after he came out, and MQ16 stayed at 27.

### <a id="default-heap-exhaustion"></a>Default-heap exhaustion: the cell-load deadlock

The Fallout 3 "GAME HUNG at a Wasteland load" (4 of 8 loads in fo3 r60-r85,
[fallout_quest_runs.md](../audits/fallout_quest_runs.md)) is the engine's default heap running out, measured in
`temp/crash/hang_1205_153353.dmp`: the main thread, holding Havok's lock-all while it clones a character
controller, asked `MemoryManager::Allocate` (1.6.1170 0xcc414f) for 0x1800 bytes; every heap refused, so it ran
the out-of-memory handler (0xcc3cb0 -> 0x6289b0), which waits for a job on a loader thread, and that thread
waits for the Havok lock the main thread holds. The default heap (MemoryManager+0x28) had reserved 2 GB, grown to
all of it, and handed out 0x7fffff90 bytes. The process itself had 6.8 GB committed: Windows memory was not short.

The instances run without SSE Engine Fixes, whose memory patch replaces this allocator (the user's game has it:
the tbbmalloc owner in [asset_convert_nif.md](asset_convert_nif.md#bhkpackednitristripsshape-reaching-output-2-gb)).
`python -m tools.live.heap_watch --instance N` prints the heap's use during a run.

Measured 12-11 on an INI-free instance at a Wasteland load (`temp/esm_copies/scan.py`): `Fallout3.esm` (306 MiB)
sits in memory as 7 whole-file copies, the five Bethesda masters of `sEsmToLoadInMemoryList`'s default as 1 each, a
1.4 MiB cell-less mod as one partial buffer. It is engine behavior, not ours: Beyond Skyrim Bruma's
`BSHeartland.esm` (46 MiB), alone with the vanilla masters, sat as 4 whole-file copies (Engine Fixes active); a
mod that small never fills the heap. Six 306 MiB copies fit in the 2 GB heap and leave 212 MiB for everything
else. An INI that put the plugin on the in-memory list hid the hang and was removed (USER 12-11: not a fix). Never put
INI settings on an instance to get a run through.

### <a id="process-list-deadlock"></a>Process-list deadlock: the cell loader against an AI job

**Code:** `tes_runtime/legacy/test_list_locks.cpp` (test runs only).

Measured in the dump of a hang after 52 cases (2026-12-21, `se06_flame`, a walk that streamed cells in). SkyrimSE
1.6.1170 has two locks on its process lists, and two threads took them in opposite orders:

- The cell loader (0x2bf6f0) holds the pending-list lock (0x319c2a8) while it reads a cell's references. Each actor
  it creates is set up at 0x69cac0, which adds it to a list (0x767ba0) and so wants the array lock (0x319c2b0).
- An AI job in the list pass (0x768780) holds the array lock as a reader. An actor it moves between cells is queued
  at 0x2ebef4 through 0x76e5c0, which wants the pending-list lock.

Neither gives up. It is the engine's own lock order, so a player's game can meet it too; none of our DLLs is on
either stack. The guard waits up to 200 ms for the array lock at that one call, and then queues the actor
(0x76e5c0), the branch the engine takes itself when an AI job creates an actor. The main thread puts it on its list.
A fired guard logs `test: list locks crossed`.

### <a id="a-path-job-deletes-itself"></a>A path job that deletes itself hangs the game

**Code:** `tes_runtime/legacy/test_path_queue.cpp` (`RunJob`, test runs only).

Dump of 2026-12-27 (Nehrim `mq19_roof`, `hang_1227_092506`), SkyrimSE 1.6.1170: the main thread waits for its job list,
every pool thread is idle but one, and that one waits for itself. The pool worker (0xd00e10) runs a path job
(vtable 0x1a418a8, run 0x11d7cd0) with the job's lock word (+0x1c) set, and clears it only after the run (0xd00f01).
At the end of the run the job drops its reference to itself (0x11d7fbf). When the collector has already dropped its
own, that was the last one: the job deletes itself, and its base destructor (0xcff440) spins on the lock word that its
own thread is to clear. Read in the process: count 0, lock 1, no other thread in the pool's code.

It is Skyrim's own race, so a player's game can meet it too; test speed makes it likely, with hundreds of path jobs a
second. Same stack as the "tasklet lock nobody releases" hangs of 2026-11-17 and 11-29, which were read as two threads
in each other's way. The guard gives the job one more reference for the length of its run, and deletes it at a later
job's start, once the lock word is 0.

### <a id="never-land-inside-an-actor"></a>Never land inside an actor

**Code:** `tes4_cases.clear_landing`, `test_game.cpp` `Approach` (`kInsideIt`)

`player.moveto <actor>` puts the player at the actor's own spot. The two bodies then push each other
apart, and at long steps the push goes down through the floor: the player falls out of the cell, and the
engine puts it back at a heading marker thousands of units away. This was the "drift after `moveto` in
Xedilian" ([repeated failures, 7](../audits/repeated_failures_2026-11-29.md)). Measured on instance 2,
the se03_crystal1 room, falls per landing:

| Landing | Falls |
|---|---:|
| on the spot, no creature there | 0/12 |
| on a live creature, two-sided floor (three benches) | 6/12, 5/10, 5/10 |
| on a live creature, one-sided floor | 10/20 |
| 64 units beside the creature | 0/10 |
| 140 units above the creature | 0/10 |

It is the engine's, not the converted floor's: on vanilla floors (RiverwoodSleepingGiantInn,
BleakFallsBarrow01) the same landing sinks the player 27-48 units on 5 of 10 tries. The harness therefore
lands the player 80 units in front of the actor, as `approach` does. A `moveto` with an offset of its own,
or onto anything but a placed actor, goes to the game as written.

### <a id="results-of-any-length"></a>A run's results of any length

**Code:** `tools/live/result_lines.py` (`ResultReader`), `tools/live/test_instance.py` (`wait_results`).

`wait_results` used to read the last 10,000 lines of `mwtest.jsonl` on every poll and handled the lines past the number
it had seen. From line 10,001 on that number never grew: no request was answered, so the runner waited for good
and the failure under way was never reported ("RUN STALLED after 10000 result line(s)", a full Nehrim chain at
its 115th case, 2026-12-24). It now reads on from the last byte it read.

### <a id="a-scripted-game-over"></a>`expect GameOver == 0`: a scripted game over

**Code:** `tes4_cases.PapyrusLog.game_overs`

A quest's failure state (`EssentialDeathReload`) kills the player. Under the test's god mode the player lives on, the
box is clicked away and the case can pass: Nehrim's `mq09_past_wolff` passed for days while the soldiers discovered
the player in nearly every run (2026-12-24, a pinched stair). The condition counts the Papyrus line the refused kill
leaves, since the case before ended; give the log a moment (`wait 60`) first.

### <a id="a-cast-is-aimed"></a>A cast is aimed

**Code:** `tes4_cases.aim_cast`

`player.cast <spell> <actor>` flies where the player faces, whatever actor the line names. The runner's
`approach` turns the player by Papyrus `SetAngle`, which drops an actor's pitch: the player always looked
level. With Reman 76 lower and 110 away (reman_memory_spell, full24) a level cast flew over him into the
house behind; with the console's pitch from the player's feet to his, it hit him at the same spot. The harness
turns the player both ways on the bridge call before the cast. Only an actor is aimed at: a shooting target's
origin says nothing about its height, and those casts (`fallout3_main`, cg02) stay as the case faces them.

### <a id="a-gun-is-aimed-at-a-thing"></a>A gun is aimed at a thing

**Code:** `look.sight`, `tes4_cases.SIGHT_AT`

`player.sight <ref> [<up>]` in a `run` switches to first person and turns the player until the crosshair lies `up`
units above the reference's origin, wherever it is by then; `press 5 Right Attack/Block` then shoots it. In third person
the crosshair's ray starts at the camera behind the shoulder, and a shot set by angles passed beside a bottle 300 away.

### <a id="approach-a-chair"></a>Approaching a chair

**Code:** `CanTalkFrom` in `tes_runtime/legacy/test_game.cpp`, `save_to_load` in `tools/live/test_instance.py`

The engine seats a player moved to a chair in it, 0 units away. `approach` waits until the player is in talking reach
and at least 40 from the target, so as not to stand inside an NPC, and so never ended at a chair
(`tg04_hlidara_alessia`). The distance rule applies to actors only.

`--from` a folder's first case starts a new game, so `proof run` and `repeat_case` work on it.

### <a id="stepping-out-of-the-line-of-fire"></a>Stepping out of the line of fire

**Code:** `tes4_cases.step_aside`

`player.moveto <target> aside <caster>` puts the player 120 beside the target, square to the line the caster
fires along, on the side the player is already on. Herdir's torture (`SE05HerdirTortureSpell1`, range Target)
is a bolt in Oblivion too, and his script fires again every 10 seconds until it lands. A player who talks to
the prisoner and then stands still can be exactly between the two: Herdir 571, player 650, prisoner 702. Of
150 replays two ended that way, with every bolt (80 and 152) on the player and none on the prisoner. Anyone
playing walks out of the way, so the case does. A held `press` strafe moved the player under 50 units there.

### <a id="engine-fixes"></a>The instances run SSE Engine Fixes

**Code:** `tools/live/engine_fixes.py` (`fetch`, `install`), called by `test_instance.build`.

Every `build` links SSE Engine Fixes 7.0.20 and its preloader (`d3dx9_42.dll` in the game root, an
`EngineFixes_preload.txt` marker beside the DLL) from `C:\Other Games\Skyrim Test\_enginefixes`. Its memory patch
replaces the 2 GB default heap, so the load no longer deadlocks: same load, still 7 copies of `Fallout3.esm`, 4,954 MB
process memory, no hang. It does not stop the copying. A machine without the folder gets the one-time command from
`build`: `python -m tools.live.engine_fixes fetch "<folder>"` (downloads the release from the author's GitHub and
builds his open-source preloader; needs gh, git, 7-Zip, MSBuild). Without the preloader the DLL logs "plugin did not
preload" and patches nothing.

## <a id="quest-runs"></a>Quest runs

```bash
python -m tools.live.test_instance mwtest --cases <quest folder> --new-game --sweep --fast --checkpoints --stop-on-fail --timeout 3600
python -m tools.live.test_instance mwtest --cases <quest folder> --sweep --fast --checkpoints --stop-on-fail --from <case>
```

A quest run plays from a new game with only what a player does: talking,
asking, choosing, activating, walking, and console commands that stand in
for play (`coc`, `kill`, god mode). It never sets a quest global or a stage a
player could not.

- **`--new-game`** `coc`s from the main menu and sets `CharGenState` to 1,
  the write the TES3 engine made on New Game and the one TESGameSelect's
  `BeginMorrowind` makes ([the opening](morrowind_runtime.md#vanilla-morrowind-chargen));
  the real `CharGen` script then moves the player to the prison ship.
- **`--fast`** adds `iFPSClamp=6` for the run and `tgm` once in the game.
- **`--checkpoints`** (`TES_MW_TEST_CHECKPOINTS`): after each passing case the
  runner waits; the harness saves `mwtest_<case>` in the sandbox profile (never
  the player's saves) and writes the count of finished cases to
  `<results>.ack`, and the runner goes on.
- **`--from <case>`** loads the save of the case before it and runs from there,
  so a fix is retested without replaying the quest.

Cases live in `tes_runtime/morrowind/testdata/quests/<quest>/`.

### <a id="checkpoint-saves-are-engine-queued"></a>Checkpoint saves are engine-queued

**Code:** `tools/live/test_instance.py` `saved`.

The checkpoint is NOT a console `save`. The bridge runs every request through SKSE's
AddTask, and in play SKSE drains that queue from the engine's job threads: in one
new-game run, 147 of 160 bridge requests ran on six job threads and only the 13
during start-up on the main thread (game thread 0). A console `save` there wrote
the game while the AI jobs were updating actors, and the actors the save caught
mid-package were left on their package with no movement, in the live game and in
the save (Renault at the secret wall, Baurus at the cellar door, the walk_marker_g
party, Herdir, Ocato, Jayred; oblivion_quest_runs.md rows 799-865). Running the
console `save` as a UI task (main thread) instead deadlocked the frame (main loop
waiting on job sync 2).

So the harness queues the save the way `Game.RequestSave` does
(`QueueSaveLoadTask(BGSSaveLoadManager, 0xF0000080)`, Address Library ids 35769 /
403340), and the engine writes it at its own save point in the main loop, where F5
writes a quicksave. The autosave-named file (and its `.skse` co-save) is then
renamed to `mwtest_<case>`. The file is the one this game's own `skse64.log` names ("save name is ..."), never the
newest in the folder: `Saves` is shared by every instance, and on 2026-12-21 the checkpoint of `se06_kaneh_plans`
was the autosave a Nehrim game on instance 1 wrote 0.5 s later ("Die Bessy - Unterdeck", none of the quest's state).
A refused save (chargen with controls off, a
conversation open) writes nothing and reads as NOT SAVED, as before.

**Corrected 2026-11-29.** Two readings above were wrong:
- The frozen actors were not caused by the save. They are the engine refusing a path request at its
  queue cap, which only `--fast` reaches ([the pathing queue cap](tes5_import_package.md#the-pathing-queue-cap));
  a save only records an actor that is already frozen. To rule the cap in or out for one run:
  `--ini "Skyrim.ini:Pathfinding:iMaxQueuedPathingRequests=1000"`.
- A UI task is not "the main thread" either. With requests sent through AddUITask, 60 of 60 ran on
  six worker threads and none on the process's first thread. In 1.6.1170 the frame's work, UI
  included, runs on the job workers while the first thread waits on the job list (`0x5fc241`), so
  "main thread waiting on the job list" is the normal state, not a symptom, and no SKSE queue puts
  a request on a privileged thread. The bridge stays on AddTask.

## <a id="tes4-quest-cases"></a>TES4 quest cases (Oblivion, Nehrim)

**Code:** `tes_runtime/common/test_runner.{h,cpp}`, `tes_runtime/legacy/test_game.cpp`,
`tools/live/tes4_cases.py`, `tools/live/test_instance.py` (`questtest`)

```bash
python -m tools.live.test_instance build --mod Oblivion.esm
python -m tools.live.test_instance questtest --cases tes_runtime/tes/testdata/quests/oblivion_main --new-game <button> --sweep --fast --checkpoints --stop-on-fail --timeout 3600
```

<a id="case-load-order"></a>`tes4_cases.load_order` numbers plugins as the engine loads them: masters (`.esm` or the
master flag) before plain plugins, whatever order `Plugins.txt` lists them in. `build --mod TESGameSelect --mod
Redguard.esm` writes the .esp first; read as listed, every Redguard name resolved one index too high (Tobias
`062B00D5` for `052B00D5`, "never loaded", 2026-12-16).

A converted TES4 plugin has no interpreter of ours to hook: its quests,
dialogue and scripts are Skyrim's own records and Papyrus. So the runner is
split. `common/test_runner.cpp` holds the grammar and step loop above
(the same steps, `.tes4test` files, `TES_TEST_*` variables), and each runtime
hands it a `TestBackend`. TESRuntime's (`test_game.cpp`) drives Skyrim's own
menus as a player does:

| Step | Engine call (1.6.1170) |
|---|---|
| `talk`, `activate` | `ObjectReference.Activate(player)` once `Is3DLoaded` |
| `ask`, `choose` | the Dialogue Menu's `TopicClicked` movie callback (id 51509), with the index of the topic whose text matches |
| `bye` | its `CloseMenu` callback (id 51511), what leaving the conversation runs |
| `button` | MessageBoxMenu's `buttonPress` (id 52279), so `Message.Show` gets its answer |
| `take` | `AddItem(ref)` on the player; with an item BASE, `Activate` on the nearest one lying within 500 units (`Game.FindClosestReferenceOfType`), as with the weapon a slain actor dropped |
| `equip <item \| Skyrim:hex>` | (`Skyrim:01D4EC` is a Skyrim.esm form, here its torch) the Inventory Menu's equip: `ActorEquipManager::EquipObject` (id 38894) with the player's stack's own ExtraDataList ([why](#equip-is-the-inventory-menus)); an item the player does not own is refused, and logged |
| `pick` | MorrowindRuntime's `TESTestPick` export, the same row pick its own cases use: a converted chargen's birthsign and class asks (`TES4_Chargen.Ask`) open that runtime's menus, and `Message.Show` is only the fallback |
| `walk <ref \| x y z>` | the player is AI-driven (`Game.SetPlayerAIDriven`, third person) and given the path request `Actor.PathToReference` makes (id 37893), to the ref or a placed XMarker; asked again every 300 ticks, done within 128 units |
| `strike <n> <npc>` | `punch` with the weapon in hand: stands in front of the NPC, draws, and swings n times, one swing per 1.5 seconds of the game's clock, so a blow lands inside a short window of a fight at any test speed (MQ06's golems freeze for 8 s and only the Golemdolch opens them) |
| `dies` | the quest itself kills the player and revives them (Nehrim's Eliath, MQ34): from here on a death does not fail the case |
| `sneak` | Skyrim's `Actor.StartSneaking` (id 54778) on the player, which acts only for the player (the console's `SetForceSneak` flag sneaks an NPC, never the player): a case that eavesdrops crouches as a player does (se05_eavesdrop) |
| `hear <ticks> <speaker \| any> [text]` | `SubtitleManager::AddSubtitle` (id 52626, 6 call sites patched) queues each begun line with its speaker |
| `press <ticks> <control>[+<control>[@<tick>]]` | a ButtonEvent for each control, held together (Forward, Back, Strafe Left, Strafe Right, Jump; its keyboard key; `Forward+Jump` is a jump steered forward; `Forward+Jump@2` a running jump: Jump goes down on the step's second tick while Forward stays held, as a step of its own lets go of Forward between, rg-135; `Forward+Jump@x<-9690` sends Jump the first frame the player's x passes -9690, checked each millisecond, as a tick is about 0.8 s of a --fast game, rg-146; a control may carry both: `Control@z>200!x<840` goes down once z passes 200 and up once x passes 840, and `@<ref>.x>N` watches a reference instead; a plain position mark already passed when the press starts sends its control at once; Sprint is a control, though Skyrim ignores Jump in a sprint; a tick of a hold lasts at least 0.5 s of game time; the step after a `press` begins about 2 s of game later, so one leap is one `press`; each control's held time counts from its own press; a held strafe is also written to the movement axis (PlayerControls +0x24) each millisecond, as Forward is held as Auto-Move: one event a tick left most pumps of a rope unseen, rg-149) handed each tick to every sink of the input event source (id 402776), held seconds counting up, then one release: the [attack button](#attack-button)'s `--dispatch` from inside the runner. Forward is held as Auto-Move instead (PlayerControls +0x48): the input sink zeroes the movement axes each frame and a real held key resends its event every frame, so one event per 33 ms tick moved Cyrus up a rope 6 units in 8 s. The event's vtable is found by its RTTI name, `.?AVButtonEvent@@`. Redguard's rope climb and jumps (`TMRgMove` hears `JumpUp`, the rope reads the forward axis) |
| `place <x> <y> <z> [<heading>]` | the player stands there at once (the engine's own move), for every spot reached without a follower. Three `setpos` commands land a frame apart: half moved he falls through the floor (caverns_spine_back), and the runtime takes the change in height for a fall and holds him in the air for a rope (caverns_lake, 2026-12-25) |
| `board <ref> <x> <y> <reach> [<near>]` | the player goes to a spot of a moving object, given in the object's own frame, coming after it as it moves, until within `reach`, at most 40 ticks; with `near` first waiting until it comes that near (one near at the start goes by first) (a hole in Redguard's turning rings) |
| `shot <name>`, `clip <name> <seconds>` | a picture for `--proof` or `--shots`; without either they pass at once. With one the case waits seconds for it, so never put one where the player rides, falls or stands on a moving floor |
| `ride <ticks> <ref> <x> <y> <condition>` | the player keeps to that spot of a moving object until the condition holds: a `board` and a wait let a floor that turns the other way carry them off between two steps (rg-150). In a try that an `again` judges, one left 250 behind has missed it: at 26x a ring's turn came 240 late in one step and its wall went over Cyrus (r300) |
| `cover <pillar> <foe> <distance>` | the player runs round the pillar at that distance from its middle until it stands between them and the foe, at most 40 ticks: a fixed spot behind it ends in a `steer` that never arrives once the foe stands on it (Redguard's ogre, rg-131) |
| `again <times> <condition>` | unless the condition holds, goes back to the case's last `attempt` (a step that only marks where a try starts), else its last `steer`, at most `times` times: a player who misses a jump walks back and jumps again. A 6 fps frame moves him 57 units, so a leap onto a 64-unit block misses now and then (catacomb_rope_climb). A `press` between the two whose position never comes (a block that did not rise: at 90 ms a pad run over is missed 1 time in 4, gem_bridge) is a missed try too, after 150 ticks |

Spoken lines go to the results the tick they begin
(`{"speaker","text","tick","during"}`) and onto the case line's `said`.
AddSubtitle records nothing while both subtitle settings are off, so
`questtest` turns on `bGeneralSubtitles` and `bDialogueSubtitles`; it skips
the player. Under `--fast` a line's subtitle stays on screen ~0.5 s of real time, so a `shot` after the case
misses it: for a picture, capture the hidden window every 0.5 s while the run plays (a holotape line,
fo3-64). A `hear` takes the first line not yet taken, run-wide, so a
force-greet that the last stage of the previous case started is still heard.
Engine text is cp1252: the harness writes the prepared cases and reads
results in it.

<a id="press-conditions"></a>**A control's condition in `press`.** `Control@x>v` presses it once the player passes x = v,
`@<ref>.x>v` once that object does (its absolute place, not its distance), `/s` only while it moves at least s a second
(averaged over four positions, or a long frame misreads a swing), and `!cond` lets go. Two controls on one condition go
down together (`Pump+Jump@y>-610/150+Forward@y>-610/150`). A runner tick is 0.5 to 0.9 s of a `--fast` game and the step
stays open for its ticks after the press, so a second `press` for a control needed in the same leap comes too late.
The death of the player fails a case at once; `ask` waits for the topic list to be filled.

The topic list is MenuTopicManager's (id 401099): a node list at `+0x20`
whose first node is skipped when byte `+0xb7` is set, each item's text a
`char*` at `+0` with its length at `+8`. That is the walk `SelectTopic`
(`0x5dfa50`) makes from a clicked index, and the text `PopulateDialogueList`
(`0x914de0`) hands the movie. `TopicClicked` reads only the handler's
presence and one number, then calls `SelectTopic` under the manager's lock.
Read off 1.6.1170 and 1.6.659. **None of it has run in game yet.**

`run` and `expect`/`until` have no game-side runner, so they go to the
harness: the runner writes `{"run": ...}` or `{"judge": ...}`, the harness
runs it through the bridge console and writes `<verdict> <left>` to
`<results>.answer` before the ack. A judge's left side is a quest variable
(`Quest.var`, read from `sqv`) or any console condition function, read from
the `>> value` it prints.

Cases name the **TES4** records. Skyrim keeps no EditorID for a placed
reference or most base objects at runtime, so the harness reads each loaded
converted plugin once (2.6 s for Oblivion.esm) and turns names into runtime
FormIDs:

- a reference's EditorID or a base placed exactly once (`talk Baurus`);
- a TES4 FormID in hex, for a reference with no EditorID. Converted records
  keep the low 24 bits: all 8,003 named ACHR/REFR in Oblivion.esm do;
- quests and globals stay names, which the console resolves. A TES4 name
  that Skyrim.esm already uses carries a `TES4` prefix (`MQ00` becomes
  `TES4MQ00`), and the harness tries both;
- a token written `#<token>` goes to the console as written, for a Skyrim
  FormID the source plugin also uses (`player.cast #0001C789 0007674B`:
  Skyrim's Firebolt at an FO3 target; Fallout3.esm has a REFR 0001C789).
  The `console` step sends its line untranslated, so a case that names
  converted records uses `run`.

Measured against the export: every ACHR, NPC_, QUST and REFR EditorID in
Oblivion.esm (10,875) and Nehrim.esm (6,645) resolves. Each case's line also
lists the Papyrus error lines logged during it. Every instance launch writes
`bEnableLogging=1` (`SKYRIM_INI`), so the Papyrus log exists for any run, not
just `questtest`.

Both runtimes run this one step loop, so a `.tes4test` uses exactly the
`.mwtest` grammar: the Morrowind part's `legacy/test_backend.cpp` hands it the
in-game MWScript judge and its game hooks. TESRuntime has `approach` (MoveTo
in front of the NPC, as MorrowindRuntime's) and `pace` (MorrowindRuntime's
frame governor, which runs in every converted game, through its `TESTestPace`
export); a step whose hook TESRuntime lacks (`defend`, `follow`, `punch`)
fails naming it. `persuade` needs the in-game judge.

TESRuntime's `talk` / `activate` on an ACTOR walks the player up to it again
when it has left talking reach since `approach`. At test pace a wandering NPC
crosses a room, or goes out a door, between two steps: run 47a met Jauffre on
his once-a-day patrols at 17:30, and the talk opened nothing from 523 away. A
SetAngle that lands as the conversation opens closes it (47d, 47e: every
conversation closed after 10 ticks with no line), so the player is never turned
on the click's tick.

<a id="talk-faces-the-actor"></a>The player is turned to an actor it has its back
to, and clicks on a later tick. The engine fades an actor right behind the
camera, and a click on it opens nothing. A walk-up move leaves the player facing
the way the NPC faces, so the NPC ends up behind it. In SE06 (12-05) Kaneh stood
81 behind the player on the Cylarne fountain rim. `talk` failed after every
`se06_mirel` checkpoint (in session or loaded, 0 of 4), and three clicks opened
nothing. On the same spot a console click with the player's back turned opened
nothing; turned toward her, it opened. Runs without that save passed, because
Kaneh happened to stand elsewhere. With the turn, 3 of 3 from that save and
SE05..SE06 10 of 10 with checkpoints. Any heading within 90 degrees of the actor
counts as facing it.

<a id="a-game-needs-free-commit"></a>A game started while the machine is short of commit memory (RAM plus page
file) can exit with no dump and no Windows event. On 2026-12-21 `narel_chase` ended "GAME EXITED" at a load door;
minutes later 2.2 GB of commit was free with that game gone, and run 45a died the same way. The next such exit (`melvin_traces`, 18:30) printed the lowest free commit of its
run: 192 MB, with three other games and a 4.8 GB build beside it. `launch` waits for 8 GB, or for `TES_TEST_COMMIT_MB` (a short run holds about 3; a long run was measured
holding 7.4), and `GAME EXITED` prints that number: a low one means memory, not the case. It also prints the game's
exit code: 0 is a kill by `stop`, 1 one by `taskkill`, 0xC0000005 and the like a crash. Two games of 2026-12-24 (00:01,
01:01) ended within 8 s of their launch, with 26 GB free and no dump or event, while SKSE's DataLoaded message was in
EngineFixes. The third (04:16) left its code, 0xC0000005, and its last log line, `installed bslightingshader parallax bug
fix`; a good launch logs `time to main menu` next, and all that runs between them is the reference handle count
(`bRefHandleLimit`), which walks the handle table while the game loads. The instances run with it off
(`engine_fixes.QUIET`).
A fourth (05:24) had it off and stopped later in the same message, in LegacyRuntime's `ResolveCrimeForms`: the count
was where one run died, not the cause.

<a id="crash-dumps"></a>**Crash dumps** (2026-12-24). None of those left a dump because Git Bash sets the error mode 0x3
(`SEM_NOGPFAULTERRORBOX`) and every child inherits it, so Windows Error Reporting never ran. `hidden_launch` starts the
game with `CREATE_DEFAULT_ERROR_MODE`: a crash now leaves an Application event with the faulting address and a minidump
in `%LOCALAPPDATA%\CrashDumps`. Read it with cdb, then delete it.

<a id="builds-starve-the-game"></a>**Builds starve the game** (2026-12-24). While a build's worker pool filled every core,
the game fell from 25x to 0.1-0.3x (2 to 3 frames a second), its main thread using 0.1 s of CPU in 10 s: each frame is
handed through a dozen threads and each waited behind the workers. Scripts count real seconds there, so they ran ahead of
the machines they time (the Dwarven scarab's round door never opened). `hidden_launch` starts the game above normal
priority; `test_instance` allows a save's load 420 s.

<a id="hear-looks-round"></a>`hear <ticks> <npc> <words>` turns the player to
an awaited NPC who has come within 350 and is not drawn. The ForceGreet
procedure (1.6.1170 0x45ac00) opens the conversation only once the speaker's own
3D has faded in (`BSFadeNode.currentFade`, +0x130, at 1.0), and the fade grows
only while the NPC is on screen. An NPC who arrives behind the camera therefore
stands beside the player and never speaks. A person looks round; the runner's
player never moved. In SE02 (12-21) Jayred stood 59 behind the player with fade
0.0 for 3,154 ticks, every other gate passing; turning the player opened the
menu in 0.25 s. About 1 run in 5 of `se02_gatekeeper` failed this way. The log
says "the player looks round at". The player turns once, only to an NPC more than
30 degrees off their heading or 15 above or below their line of sight, and not
while a `follow` runs. The turn has a pitch: in `se04shell_summon` Haskill's
spell puts him 150 in front of a player on the throne dais, on the floor 100
lower, below the edge of a level view. Turned level (52 times in one run, once
in another) the player never saw him, and his script sends him off after 5 s.

It also waits while the engine's topic manager still names
a speaker (+0x68). A scene spoken at the player without a menu holds one until
its last line, and the engine opens no new conversation until then. Run 48a's
talk with Martin opened nothing during Savlian's chapel speech.

<a id="talk-waits-for-a-seat"></a>It also waits while the actor is sitting down
or getting up. TESNPC::Activate (1.6.1170 0x3b9846) treats a player's
activation as handled and does nothing while the actor's sit state is anything
but standing (0), sitting (3) or sleeping (7). The sit state is bits 14..17 of
the u32 at actor +0xC8, measured equal to GetSitting. A player clicks again; the
runner's single click was lost. At test pace a sandboxing NPC changes seats
every few seconds. In run 57f Martin at the Kvatch refugee camp opened nothing,
and a scratch case of 12 talks failed at the second or third talk (twice). With
the wait, 12 of 12 opened.

Every movie call the runner makes (`ask`, `choose`, `bye`, `button`, `pick`) runs
at UI time
([morrowind_runtime.md](morrowind_runtime.md#movies-are-touched-at-ui-time)).

### <a id="quiet"></a>Silences between lines: `expect quiet <= N`

**Code:** `tools/live/silences.py`; the runner's `Listen` / `NoteMenusOpened` in
`tes_runtime/common/test_runner.cpp`.

A `hear`'s ticks start again with each line the case has not heard yet: speech plays in real time, so on a busy PC (9x, 2026-12-24)
the palace audience's 18 lines outlasted 3600 ticks while the scene went on.

`hear` proves a line was said, never how long the silence before the next one
lasted. The Morroblivion census office's 11 s of silence after Socucius's quiz
offer, and the Emperor's late "Let me see your face...", passed every case.
Wall-clock silences also mean nothing under `--fast`: script timers count game
time, which runs about 10x ahead, while voice audio plays in real time. At test
speed, Socucius's 21.16 s timer ran out after 2 real seconds, and the box
came up over his 9.82 s line.

- Each spoken line in the results carries `ms` (`GetTickCount64` when
  `AddSubtitle` ran) and `game` (the engine's game clock in ms,
  MorrowindRuntime's `TESTestGameMs`). The runner also writes
  `{"menu","ms","game","tick","during"}` when a `MessageBoxMenu`,
  `MorrowindClassMenu` or `MorrowindBirthMenu` opens, because a script's
  silence often ends at a box, not a line.
- The silence is the one a player at normal speed hears, worked out at any
  speed (`silences.silence`). An event that came while the line's audio still
  played was released by game time alone, so its silence is the game time
  since the line began, less the line's length (Socucius: 21.16 - 9.82 =
  11.3 s). An event that came after the audio ended may have waited on it, so
  only the time after the end counts, the smaller of its real and game
  readings: a 0.3 s real pause is 3 game seconds at 10x. That branch can only
  under-report a timer that happens to outlast the audio. The first branch can
  over-report: see the noise below.
- A line ends at its start plus its own voice file's length. The harness finds
  the response by its text in the loaded plugins' exports (`INFO.txt`), then
  its `<quest>_<topic>_<fid>_<n>.mp3`, taking the longest voice type. The index
  takes about 3 s, on the first `quiet` of a run.
- `expect quiet <= N` passes when the longest silence in the case so far, from
  a line's end to the next line or menu, is at most N seconds. A line with no
  voice file counts as length 0, and the report names it.
- At test speed the measure carries up to ~5 s of noise. Any real-time delay
  between a script's timer and its next line or box (a poll, the Papyrus VM)
  reads as game time multiplied by the speed: at 17-23x, 0.25 real seconds is
  4-6 game seconds. Socucius's fixed gap measured 0.6, 1.9, 2.7 and 5.5 s on
  four runs (2026-11-17), against 11.3 s before the fix. Cases use
  `quiet <= 6`, which still catches the 8-11 s gaps that were bugs.
- `pace 1` does NOT give real timing under `--fast`, and lasts only for the case
  that sets it. The governor keeps steering the frame step, and Papyrus's
  `GetCurrentRealTime` (what converted timers count) drifts against the wall
  clock the audio plays to: within one `pace 1` run the two clocks moved up to
  5 s apart (2026-11-20). The Emperor's greeting then started 2.67-3.59 s after
  a 3.07 s line, fixed or not. To judge a cut line or a gap of a few tenths, run
  WITHOUT `--fast`, setting `--ini Skyrim.ini:General:iFPSClamp=0 --ini
  Skyrim.ini:Display:iVSyncPresentInterval=1 --ini
  Skyrim.ini:Display:bLockFramerate=1` (the profile keeps `--fast`'s values):
  the same case read 3.59-3.94 s, five runs in a row
  ([script_convert.md](script_convert.md#a-stage-fragment-runs-before-its-poll)).
- A pair where the second line is the next response of the same INFO is not
  measured: the engine plays an INFO's responses back to back on its own. In
  run `ob_before` (2026-11-17) the Emperor's four greeting responses came
  3.6-6.9 game seconds apart but 0.17 real seconds apart, read as false gaps.
  That run was at game volume 0, which times responses by text, not by voice
  file ([sandbox mute](#sandbox-mute)); the instance no longer runs that way.
- `expect quiet <= N since <text>` measures from the first line of the case
  containing `<text>` (any case and spacing) and judges -1 when no line does.
  Scope it to NPC-driven stretches: NPCs walking to their marks are silence
  too, and a step the player takes (`ask`, `button`) puts the harness's own
  delay into it.

### <a id="a-target-a-script-holds"></a>A target a script holds: `<ref>.<variable>.<command>`

An actor a script creates has no EditorID, so a case could not name it. In a `run` step, `0020A7E3.kopie.kill` reads the script
variable `kopie` of that reference (its `sv` listing) and runs the command on the reference it holds; an empty variable
fails the step. Nehrim MQ33 needed it (2026-12-27): its `defend` step was to strike down the player's own copy, lasted to
the end of the case and also killed the last Sarantha in the tick she appeared. The whole last fight was skipped, which
no player can do, and in one chain (b231) the player ended 1,100 units below the arena.

### <a id="guarded-run-lines"></a>Guarded `run` lines: `when <condition>: <line>`

A `run` line written `when <condition>: <console line>` runs only while the condition
holds (same grammar as `until`, ` || ` included); otherwise it is logged as skipped and
the step goes on. It is for a player choice the case cannot know in advance. Fallout 3's
G.O.A.T. (CG03): five classmates take five of six desks through "any furniture" packages,
and the player sits at the one left free. Activating a desk while already seated makes the
player get up, so each try is its own `run` with a wait between:

```
run
when player.GetSitting == 0: 0002B5C8.activate player
wait 60
```

### <a id="failure-snapshot"></a>Failure snapshot

**Code:** `tools/live/fail_snapshot.py`, called from `test_instance.tes4_game`.

A failed TES4 case is snapshotted the moment its result line arrives, through
the bridge the harness already holds, before the runner goes on or the game
stops: open menus, the player's position and combat state, every script
variable (`sqv`) and the stage of each quest the case's expectations read, and
position / distance / combat / AI procedure of each reference the case names
or that spoke in it, plus the package the engine actually RUNS for it
(`RunningPackage=<FormID> type <n>`: AddrLib 39155 on the actor's process at
+0xF8; TESPackage +0x24 is the procedure type, SKSE's order, Spectator = 24).
`GetIsCurrentPackage` reads the package's own slot and missed the case that
needed this: an unloaded Countess and Martin frozen under an engine-made
(`FF`) package of type 32 while their real one still read current (run 60a);
a runtime-made package also shows the first 16 bytes of its target (+0x38).
The lines print under the `FAIL` and go to
`_profile/fail_<case>.txt`, with a screenshot beside it
(`fail_<case>.png`), the game's own frame taken through the run's bridge. (Until
2026-12-20 it opened a second bridge client, which the pipe refuses while the run
holds it, so every failure shot was the Auto-HDR-brightened window capture.) An intermittent failure is therefore captured on its
first occurrence; no `--keep` rerun is needed to see the state. The harness
owns the bridge pipe for the whole run, so an outside probe cannot read the
game while cases run -- anything worth reading at a failure belongs in the
snapshot.

### <a id="new-game-click"></a>The New Game click is sent once

`start_new_game` calls the main menu's New Game handler through the bridge.
The handler runs on the main thread and starts the load, which reads the whole
converted plugin; on a busy machine that outlasts the bridge's wait and the
call comes back `E_LOADING` while it is still running (dump
`temp/crash/nostart_1112_213858`: main thread inside the call, in `fread`).
`Bridge.request` retries `E_LOADING`, which for this call would queue a second
New Game, so the click goes out with one attempt and the harness then waits
for the game to be ready (300 s). It also waits for the game to answer BEFORE
the click. When the load outlasts the bridge's wait, the New Game still
happens (`bridge: new game` in TESGameBridge.log), but the bridge's task
faults as the call returns to a request the harness side already gave up
(`main thread: task faulted, code C0000005 at TESGameBridge.dll+0x8d0a`, runs
17b, 17c) and the next request answers with an error; `ready_after_load`
keeps asking until the game answers. The fault itself is a bridge defect that
is still open.

The prompt's button is the game id (5 Mojave, 6 Capital Wasteland), and
`answer_selector` clicks it on each box that opens until `sqv TESGSGameSelect`
reads that `ChosenGame`, then OK on the rest until 5 s pass with none open. A
converted game's Start Game Enabled quests can open their own boxes beside the
prompt: FalloutNV.esm's four pre-order pack quests do (`VPreorder*`, "<Pack>
items added to inventory."). With one click on whichever box was on top, New
Vegas runs 4, 8 and 9 put the game id on a pack box and the case's later
`button 0` on the prompt, and Skyrim's Helgen opening started (`ChosenGame` 0,
`HasRun` true). A wait before the click did not help (run 9, 4 s). The OK
clicks after the choice take only one-button boxes (`box_buttons` reads the
engine's box queue): Fallout 3's own "Boy / Girl" box comes up about 4 s into
CG00, inside the quiet window, and was answered Boy by the harness, so the
case's `button 0` found no box. A box with a choice ends the start-up answers. A bridge
that never connects, or any other
bridge error before the cases start, leaves a `nostart_*` dump in
`temp/crash/`.

### <a id="movies-are-skipped"></a>Movies are skipped in test runs

**Code:** `tools/live/movie_skip.py`.

`questtest` and `mwtest` end each skippable movie as it starts (user, 2026-12-25): four Redguard cases alone held
20 minutes of film. The flag of the movie player that Skyrim's own (dead) skip would set is written from outside,
because a movie freezes the bridge; a player holds Activate instead ([hold to skip](tesgameselect.md#skipping)). A
movie the script made unskippable still plays whole, as it does for a player. Pass `--movies` when the movie itself
is what is tested.

### <a id="ignored-load"></a>A load the main menu ignores

`load <save>` at the main menu can do nothing: the menu shows its empty save list and stays there. Seen on
2026-12-25: instances share one `Saves` folder, and another session's run rewrote `mwtest_basil_key` (23:12:11) in
the seconds this one loaded it. The run then waited at the menu for eight minutes. `start_load` now sends the command
again while the main menu stays open, and ends the run after `LOAD_TRIES`. The loading screen is no sign of a load:
a fast one opens and closes within the wait for the Creations prompt.

`--timeout` has no default any more: it was 60 s and ended runs that were fine (a 165 s movie; also rows of the
Fallout and Oblivion worklogs). A run ends when its cases end, the game exits, or it hangs; `watch_lane` and the
`RUN STALLED` line report silence and stop nothing.

### <a id="a-movie-is-not-a-hang"></a>A movie is not a hang

Skyrim's `Game.PlayBink` freezes the main thread, Papyrus and the bridge until
the movie ends (measured in the Oblivion finale run: 58 s wall clock, 0.06 s of
`GetCurrentRealTime`). New Vegas plays `FNVIntro.bik` and two logo movies from
`VCG00` at New Game, so the runtime log went quiet for over 60 s, no console
line was answered, and `wait_results` called the game hung and killed it
(`temp/crash/hang_1126_101411.txt`: main thread in Address Library id 55488 +
0x63 = `Game.PlayBink`). Before calling a quiet game hung, `playing_movie`
now walks the stacks (`crash_capture.stack_rvas`, cdb `-pv`, no dump) and keeps
waiting while a frame lies in `Game.PlayBink`. It reads every thread: the game
selector's intros play on a script thread while the main thread only waits in
Main's update (id 36564), and a main-thread walk missed them (2026-12-25). The
run's own `--timeout` still bounds a movie that never ends.

A new game of Oblivion, Morrowind, Nehrim, Fallout 3, Redguard, Arktwend or Myar Aranath
opens with its intro (57 s to 7:40; [intro movies](tesgameselect.md#intro-movies)).
The bridge cannot frame a movie and a window capture blocks until it ends, so
picture one with OBS (`obs_record.start`), then `proof import --file <clip> --at
<seconds>`.

A console line sent while the movie plays (or during a long loading screen) is refused by
the bridge after its 5 s main-thread wait with `E_LOADING`. In the Oblivion finale the case's
`run 000C5B42.kill` came right after MQ16 65, whose fragment ends with the outro movie, and
the case failed on that refusal (mq_final12; also row 538's finale run). `tes4_cases.console`
now offers an `E_LOADING` line again every second for up to `LOADING_RETRY_SECONDS` (600: Redguard's opening is 460 s);
every other error still fails the line at once. `god_mode_on` uses the same retry (`past_loading`): its `tgm` at the
start of a New Vegas game met `FNVIntro.bik` (290 s) and ended the run before the first case (12-22).

### <a id="drafting-a-case"></a>Drafting a case

**Code:** `tools/live/quest_brief.py`.

`python -m tools.live.quest_brief --export export/<plugin> --quest <EDID>
[--skeleton]` prints one block per stage of a TES4 quest, as comment lines
ready to paste above a case: the journal text, the stage's own result script,
and every place that sets the stage -- a script with the `begin` block it sits
in, another quest stage, or a dialogue line with its topic, first spoken line,
stage / speaker conditions and the choices it offers. `--skeleton` adds a
draft `case` per stage. What a case still needs from its author is what the
player does between stages (where they stand, whom they fight), which the
export cannot say.

### <a id="equip-is-the-inventory-menus"></a>`equip` is the Inventory Menu's, not the console's or Papyrus's

**Code:** `tes_runtime/legacy/test_game.cpp` (`Equip`, `StackList`).

An inventory item's own script hears `OnEquipped` only when the equip event carries the stack's unique ID. A click in
the Inventory Menu passes the stack's ExtraDataList to `ActorEquipManager::EquipObject` (38894, `0x6c9820` on
1.6.1170). Papyrus `Actor.EquipItem` calls the same function with no list (`xor r9d, r9d` at `0x9e7f4e`), and the
console's `equipitem` does not equip a torch at all. Measured on Nehrim's start torch (`Torch01Startcelle`, whose
`MQ01PlayerTorchScript` `OnEquip` sets MQ00 5): console and Papyrus equips left MQ00 at 2 (the torch lit in hand after
Papyrus's); `equip` with the stack's list set 5 and Celebro came (mq00_torch, 2026-12-18). So the step walks the
player's InventoryChanges (`ExtraDataList::GetInventoryChanges`, 11717, on ref+0x70) for the item's entry and hands its
first ExtraDataList over. A Skyrim item put in by `console player.additem` stands in for nothing a case needs: equip the
item the player already carries.

### <a id="god-mode-after-a-load"></a>God mode after a checkpoint load

**Code:** `tools/live/test_instance.py` (`enter_game`, `god_mode_on`, `LOADING_MENU`).

`--fast` turns god mode on with the console's `tgm`, which TOGGLES. Two replays from checkpoints (run 59: Menien,
Mankar) ran without it: the player took damage in the load gap (Skyrim's "Health Low" help popup) and was later
killed by a Paradise daedra, and Skyrim's own death reload stopped on the "Creations are loaded" prompt. The load
wait looked for the loading screen by its menu name, "Loading Menu", but `open_menus` reports RTTI class names
(`LoadingMenu`), so the wait for it to close passed at once and `tgm` went out while the save was still loading.
Now every load waits on the class name, and `god_mode_on` reads tgm's answer ("God Mode enabled." / "God Mode
disabled.") and sends it again when it turned god mode off. That was not enough on its own: a later Menien replay
printed "God Mode enabled." and the Sigil Keeper still killed the player, because without the "Creations" prompt the
wait for the loading screen to CLOSE ran before it had even OPENED, and the save then loaded over god mode. Every
load now waits for the loading screen to appear, then to close, before `tgm`. That reading was WRONG too, measured
on the kept game: a checkpoint load takes under a second, and god mode SURVIVES a load (after a death reload the
first `tgm` answered "disabled"). The real gap: the save drops the player into a fight (Menien's tower: the Sigil
Keeper's first hit 3 s after the load) while the harness was still in its menu waits (up to ~10 s, over a game
minute at test pace) before `tgm`. So `god_mode_on` now runs BEFORE the `load` as well, and once more after it
(either answer leaves it on). A new game gets it before the selector's answer, too: Redguard opens in a fight, and its two pirates
killed Cyrus within a second, before `tgm` (r307, 2026-12-25). Note: a console `DamageAV` lowers health even in god mode; combat damage does not.

<a id="a-line-starts-in-real-time"></a>**A line starts in real time (2026-11-29).** ðŸ›‘ **INCORRECT FIX, TO BE REPLACED (user, 2026-11-30).** It breaks two recorded rules: it SLOWS the test game (the frame step is forced to its minimum on every scripted line), and it puts harness-only code in shipped scripts (the two SendModEvent calls in TES4Polyfill.SayLine do nothing for a player). Left in place only so no more time is spent; the replacement must fix the line start on the conversion side, without touching speed and without harness signalling. Its cost was never measured properly (speed log 23.4x / 22.8x mean over two full runs against a 25x target, no same-night baseline). `TES4Polyfill.SayLine`
waits 0.4 s for the engine to begin a line before calling it refused. The engine begins a line in real
time (measured 0.15-0.31 s at 1x: the voice file is read first), while the wait counts game time: at
`--fast` 0.4 s is eight frames, about 16 ms. A line that was about to play then read as refused, its
timer came back 0 and the next stage cut it: the Emperor's "You ... I've seen you" was never spoken
("Let me see your face" logged twice), 2 of 6 section runs on 11-29 and about 5 of 17 new games. No
Papyrus clock is unpaced (Wait and WaitMenuMode both advance by the paced frame clock, exe 0x9bfc49 /
0x9bfc61), so the script tells the runtime instead: `TES4LineAsked` before the Say and
`TES4LineSettled` after the wait. MorrowindRuntime (`HoldPaceForLine`, game_calls_query.cpp) sets the
frame step to 1/60 s between the two ([not less](#the-shortest-held-step)), at most 0.5 s of real time, and puts the old step back; the
pace stays at 22-25x overall. In normal play the events do nothing. After: 9 of 9 section runs spoke
the line.
A plain `Say` (no SayLine, no hold) meets the same latency. Nehrim n52 (12-19): AUMerzulScript's
`SayTo Player MQ03Merzul01` began ~1 s real after it was issued (tick 8 -> 26 at 5.3x), when its 5 + 3
game-second timers had already set MQ03 15 and opened Merzul's next conversation; the line played just
before it (1 run) or was lost (2 runs). At 1x the line starts within ~0.3 s of 8 s. The conversion-side
replacement above must cover plain Says too; the case does not hear-check that line meanwhile.

<a id="a-cut-line-ends-on-game-time"></a>**A cut line ends on game time (2026-12-23).** `tes_runtime/legacy/test_voices.cpp`,
test runs only. A `Say` over a line the actor is speaking stops the old line and is itself dropped: the engine starts
no line until the flags "sound done" and "voice file done" (actor `+0xE8`, bits 7 and 8) are both set (1.6.1170 RVA
`0x662a90`), and after a cut they come back only when the old sound's audio has ended, in REAL time. Measured on
Nehrim's Dratis (a 3.7 s line, cut at 25x): mute for 3.8 s real, about 95 s of game, so all nine asks of
`SayUntilBegun` fell into it and MQ13 100 never came. A line cut while its file was still being read never starts and
never ends: its speaker was mute for good. The harness now stops a cut line's sound once its own length of GAME time
has passed, and sets the two flags a game second later when the sound is still there. After: 0.1 s real. In normal
play the audio and the scripts share one clock, so a cut line costs at most its own length. (`IsTalking` reads the
same test and answers 1 for an actor that never spoke, so it does not tell a stuck voice.) A line spoken in the
dialogue menu, or still being read from disk, looks the same but holds a dialogue item (high process `+0x360`): the
first version stopped Melvin's greeting in `mq09_cell`, so a line with an item, and any talk in the menu, is left alone.

<a id="a-response-starts-on-game-time"></a>**A response starts on game time (2026-12-24).** `StartVoicesOnGameTime`, test runs
only. The engine counts a response's length down in game time (actor `+0x110`), but only from when its voice file has been
read, in real time: 0.05 to 0.1 s real, 1 to 2 s of game per response at 20x, against 0.15 to 0.31 s for a player. Arantheal's
three-part greeting at Zelara's grave (68.0 s) so ran past 71 s, where its INFO takes the End event for lost and runs the
result itself; the next `Say` then cut his last sentence and was dropped. The harness now takes what a start cost beyond
0.31 s off the response's countdown. The game's speed is not touched.

<a id="the-audio-thread-on-the-test-clock"></a>**The audio thread on the test clock (2026-12-27).** `QuickenAudio`, test runs
only. The engine's audio thread (1.6.1170 RVA `0xcb6eb0`) does one round of messages and then sleeps the milliseconds in its
object at `+0x64`: 33, read in the running game, REAL time. A line needs two or three rounds to start, so 0.05 to 0.1 s,
which is 1.2 to 2.5 s of game at 25x against 0.1 s for a player. Nehrim's last arena (b239, `mq33_edge`) lost Sarantha's
greeting to it: the scene's next `Say` comes 1 s after `StartConversation` and cut the greeting while it was still
starting. The harness sets the sleep to 1 ms, the engine's own first value for it.

<a id="a-voice-ends-with-its-countdown"></a>**A voice ends with its countdown (2026-12-28).** `EndPlayedVoice`, test runs only. A
response's countdown starts at its voice's length and 0.5 s (8.034 s: 8.53; 10.170 s: 10.67; 11.331 s: 11.83, read in the
running game), and the actor speaks on, or takes the next `Say`, only once the sound has ended too. On the instance no
voice ends by itself ([XAudio plays nothing](#a-sound-ends-on-game-time)); the sweep for overdue sounds ended it 2 s late
or more, for it looks twice a REAL second. In `mq33_edge` each of Sarantha's responses so held on 2 to 2.7 s too long,
and "Aaaah..." (10.2 s) for 20.7 s, which had the scene's next `Say` refused. The harness now stops the voice when
0.5 s of the countdown are left.

<a id="a-lost-audio-device"></a>**A lost audio device (2026-12-27).** `session_volume::DropSessionCallbacks`, the sandbox DLL.
When an output device of the PC comes or goes, Windows disconnects the game's audio session. XAudio 2.7 then deadlocks:
its session callback (`OnSessionDisconnected`, `StopGraph`) waits for the mixing thread, which waits for the lock that
callback holds, and the game's audio thread waits for the same lock. Seen on the stacks of b250 (`mq15_out`): no sound
after id 17450 was made while the ids had come to 19061, and Arantheal waited for good for a voice whose length stayed 0.
In the sandbox nobody gets session events any more; the mixing thread learns of a lost device by itself, stops, and
[sounds end on game time](#a-sound-ends-on-game-time).

<a id="a-sound-ends-on-game-time"></a>**A sound ends on game time (2026-12-27).** `EndOverdueSounds`, test runs only. The
engine lets a one-shot sound go when XAudio has played its buffer out (1.6.1170 RVA `0xcafe10`). On the instance XAudio played
nothing: 0 samples for all 55 sounds asked, 0 in a game just launched, and `Start` and `StartEngine` changed nothing (why is
open; Windows' default output itself plays). Footsteps, hits, doors and voice lines so pile up: 1 to 517 in three minutes of
Nehrim, with the engine's own 33 ms rounds as well. In b249 (`mq12_star_map`) 559 were held when the dwarf king's voice did not
start for 17 s real and his answer never came. A one-shot is now stopped 2 s after its own length has passed on the game
clock; loops are left alone.

<a id="a-line-over-before-its-voice-is-read"></a>**A line over before its voice is read (2026-12-27).** `AddLostLines`, test
runs only. The engine adds a line's subtitle in the frame its voice sound is found playing (1.6.1170 RVA `0x67bcde` to
`0x67c095`), and the file is read in real time. A 10 s line is over in 0.4 s real at 25x, so a slow read right after a cell
load leaves no subtitle although the line began and its scene went on. `Spoken` now also reports a line that was set up on a
speaker and replaced or ended with no subtitle, once, as it ends; the log names it.
A line can also begin and end between two looks: `StartVoicesOnGameTime` takes a late start off its countdown, down to 0.1 s
(2026-12-28, `mq33_edge` in b254: sentences 1 and 4 of the 7 of one greeting unheard, the rest heard). So the harness notes
each line in the frame its text is set up on the speaker (`TakeBegunLines`) and reports the ones the next look finds
neither shown nor on lips. (Noted as the countdown began, the first version still missed sentences 1, 5 and 6 of that
greeting in full45.)

<a id="the-listener-stays-with-the-player"></a>**The listener stays with the player (2026-12-26).** `KeepListenerAt`, test runs
only. The engine refuses a line whose speaker is farther from the audio listener than the voice carries (1.6.1170 RVA
`0x67a9d0`), and tries each `Say` once, at the call. It moves the listener by a message to the audio thread (`0xcb3020`),
which works in real time: 0.05 to 0.2 s after a teleport in a short run, but at 25x its queue grows over a long one. In
Nehrim's last arena (`mq33_edge`, after 14 cases) the listener was still 1,700 to 5,400 units off 10 s after the player had
come, about 250 s of game, and every line of Sarantha's 110 s speech was refused; in play it is there within the frame. The
harness puts the listener at the player when it is over 1,000 away. Ruled out: the lip files (`bBackgroundLoadLipFiles=0`
changed nothing), her body loading late (it is there in 0.1 to 0.2 s).

## The gun range and the gun sweep
<a id="gun-sweep"></a>

**Code:** `tools/live/gun_range.py`, `tools/live/gun_sweep.py`.

`gun_range.Range` puts the player on the open arena of the creature sweep with a gun in hand and an unkillable
bandit in front. LegacyRuntime logs every graph event of a player holding a gun, so a step waits for its event in
the log and `still` freezes the world (`tfc 1`) the moment it is there: at `--fast` a two second reload is over in a
tenth of a real second, and a fixed delay always misses it.

`python -m tools.live.gun_sweep` puts every gun of a plugin through draw, shots, reload, sights and bash, with a still
of each. `python -m tools.live.gun_npc --instance N --gun FORM --round FORM [--npc FORM]` gives a gun to an NPC at war
with the player and lists its shots, reloads, sights and distance. It reads the humanoid graph only: for a creature use
the creature sweep.

<a id="reused-reference-ids"></a>**A deleted reference's id comes back as something else.** New Vegas's raven flies
off and deletes itself; its `FF` id then went to the next form made, the Script of a console command. The sweep's
`markfordelete` on that id queued the Script for the engine's reference collector, which crashed on it
(`SkyrimSE+0x33fb4c`, 1.6.1170). A player cannot do this. The bridge now refuses a `ref` whose form is not a
reference and says which type holds the id.

## <a id="sever-range"></a>The sever range: any limb off any actor

`python -m tools.live.sever_range --instance N --weapon 05004326 --out temp/<task>/x --cut 0502F6D3:7 000C3CA0:3`
kills an actor and hits the named Fallout part (sidecar `type`) through the runtime's own hook on `Actor::ApplyHit`
until the part comes off, then photographs the wound. A weapon whose On Hit is 1 (`004326`) severs, 2 (`004328`)
explodes. Dismemberment is on by default with a Fallout plugin loaded. The original for the same limb: `KillActor <killer> <part type>` on a
[headless New Vegas](headless_fallout.md) always explodes an explodable part and severs any other;
`python -m tools.live.sever_original -i N --out temp/<task>/fnv --cut 0002F6D3:7` photographs it from the same views.

- `--cell TestJoshWeapons` is a room both games have, so the two sheets show the same floor and light.
- An instance runs with decals off. `python -m tools.live.sever_range --instance N --decals` turns them on in its
  `SkyrimPrefs.ini`; the game reads that only at startup, so do it before `creature_sweep start`.
- The game runs about 21 times too fast, so a blood spray (0.7 s) is over in 35 ms. `--burst` freezes the world at the
  cut and photographs one step after another. In a frozen world the cut body itself fades for a step or two (its bounds
  are not refreshed); a running world never shows that.

## <a id="lineup"></a>People side by side

`python -m tools.live.lineup --instance N --plugin X.esm --out temp/<task>/faces --view face body back <EditorID>...`
spawns the named people (all of the plugin's NPC_ records when none is named) in the land arena of the running game,
restrained and facing south, into the light, freezes the world for each photograph and lays one labeled sheet per view. `--equip`
dresses all of them in the same items first, which is how a garment is checked on several bodies.
The `face` view stands the camera before the head bone, wherever the head is turned; `--bare` takes helmets off.

## <a id="creature-sweep"></a>Creature sweep: every rig, weapon class and spell delivery

**Code:** `tools/live/creature_plan.py`, `tools/live/creature_sweep.py`, `tools/live/creature_verdict.py`,
`tools/live/creature_sheet.py`

```bash
python -m tools.live.creature_plan Oblivion.esm --out temp/<task>/plan.json     # one row per permutation
python -m tools.live.creature_sweep start --instance N                          # launch at the fixed 1/60 s step
python -m tools.live.creature_sweep run --instance N --plan temp/<task>/plan.json --out temp/<task>/sweep
python -m tools.live.creature_sheet temp/<task>/sweep [--flagged]               # stills as contact sheets
```

- A permutation is the rig, the merged body, the weapon classes it can carry, a shield, and the deliveries of
  the spells it casts, all read from the export. Only the first body of a rig and loadout fights.
- Each creature spawns with detection off (idle stills), fights the player for 30 game seconds, chases a player
  moved 2200 units away for 20, and is killed. Wildlife is killed before each spawn. The bridge's background tracer samples position, state words,
  casters, equipped forms and graph variables every 4 ms (about 0.1 game seconds).
- A game counts as stopped only when its clock has not moved for 20 real seconds; a busy PC merely slows it.
- Results append to `results.jsonl` as they finish and a rerun skips them. `<creature>.samples.json` keeps the trace.
- The player always faces the creature. An actor off screen is not posed, so a still of one shows its bind pose,
  which looks like a broken rig and is not.
- One fight is one sample. A creature that attacks 20 times in one run can stand idle in the next, so a cause is
  proven on repeated runs with the loadout forced (`additem` / `equipitem`), never on a single A/B.
- Several copies at once do not help: a combat group takes turns attacking.

## <a id="spell-sweep"></a>Spell sweep: every magic effect, cast by hand

**Code:** `tools/live/spell_plan.py`, `tools/live/spell_sweep.py`

```bash
python -m tools.live.spell_plan Oblivion.esm Nehrim.esm --out temp/<task>/plan.json    # reads the built plugins
python -m tools.live.creature_sweep start --instance N
python -m tools.live.spell_sweep run --instance N --plan temp/<task>/plan.json --out temp/<task>/sweep
python -m tools.live.spell_sweep sheet temp/<task>/sweep [--flagged]
```

- A row is one source effect, delivery and set of visuals. Attribute and skill copies that look alike are cast once.
  Constant effects (worn or innate) are never cast; the plan counts them.
- The last blank spell of LegacyRuntime.esp holds each effect in turn, written as
  [spellmaking](tes_runtime_spellmaking.md) writes one, with the numbers of the effect's strongest authored use.
- A weapon's Contact effect is cast as a touch: it shows what the effect does to a target, not the blow.
- The run takes the rows of the plugins the instance has loaded, so one plan covers every game.

## <a id="filming"></a>Filming: a camera move at an even 60 fps

**Code:** `tools/live/film.py`, the bridge's `film` command (`game_bridge/plugin/frame_capture.cpp`)

The game runs as a player's does: its ordinary clock, capped at 60 by SSE Display Tweaks, the picture settings of the user's own
INI files. The Present hook copies each frame on the graphics card, reads it two frames later and leaves the encoder to a thread, so
the game never waits; after each frame it writes the camera's pose for the next. Two runs of one view file (the 1998 models and
the remodels) match frame for frame, for wipes. `take` prints the longest time between two frames: over 25 ms, film it again.
There is no sound.

- **No fixed timestep.** The first version held the game at 1/60 s a frame (`iFPSClamp=60`), like a `--fast` test, and the flags
  waved far too fast (user, 2026-12-28).
- **Community Shaders needs `CrashLogger.dll`** beside it (1.4.11), or it logs the missing file and does nothing.
- Its frame generation must be off: it presents frames the game never drew.
- A view's `setup` console lines run after the settle wait: a ship turned before its model had loaded kept its old heading.
- Filming turns the game's screen blood off, since a nearby fight leaves spots on the lens.
- Filming answers every message box first. New Vegas opens a row of them (its pre-order packs); hidden by `tm`, one held the sky at
  dusk whatever hour was set, and laid a gray haze over the picture (2026-12-29).

## <a id="video-review"></a>Reviewing a cut

**Code:** `tools/misc/video_review.py`, `tools/misc/video_review.html`

A local page for the user to scrub a video and comment at exact frames; read the comments from `<video>.comments.json`. A published
page cannot hold a file of this size. The page plays a light SDR copy (a key frame every 15 frames), since the HDR HEVC file seeks
slowly. The edit script writes the timeline JSON (its lanes: each source, voice, game sound, music, text).

## Known limits

- One instance at a time (one pipe, `\\.\pipe\tes_test_bridge`, and one
  desktop name).
- <a id="an-orphaned-game"></a>Two runs started on one instance while both waited for memory each launched a game;
  the second overwrote `pid.txt`, so `stop` answered "not running" and the first game stayed up. Every later launch
  then ended "GAME EXITED" within seconds, with 8-9 GB of commit free (4 of 4 runs, 2026-12-21). `launch` now asks
  after the memory wait, and `running_pid` also finds a game by the instance's own exe path.
- <a id="outer-timeout-kills-the-game"></a>A shell `timeout` around `questtest`/`mwtest` must outlast the run's own
  `--timeout` plus the launch (~20 s). Git Bash's `timeout` ends the whole Windows process tree, the game included,
  and the runner then reports `GAME EXITED` as if the game had crashed. On 2026-12-16 two "exits after the wait
  autosave" were exactly that; with `--timeout 85` inside `timeout 119` the game ran through every wait.
