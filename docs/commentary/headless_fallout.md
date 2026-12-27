# Headless Fallout 3 and New Vegas

**Code:** `tools/live/fallout_instance.py`, `game_bridge/fallout_driver/`,
`game_bridge/sandbox/session_volume.h`

The original games, run like the Skyrim test instances
([headless_testing.md](headless_testing.md)): hidden desktop, sandbox profile,
muted, no window or input on the user's screen. They exist to compare a converted
feature with the game it came from, guns first. Measured on Fallout3.exe 1.7.0.4
(Steam) and FalloutNV.exe 1.4.0.525 (Steam).

## <a id="use"></a>Use

```bash
python -m tools.live.fallout_instance checkout --who "<task>"          # -> -i N -t T
python -m tools.live.fallout_instance -i N -t T -g fnv build           # -g fo3 for Fallout 3
python -m tools.live.fallout_instance -i N -t T -g fnv launch --cell TestJoshWeapons
python -m tools.live.fallout_instance -i N -t T -g fnv console "player.additem 0000434F 1"
python -m tools.live.fallout_instance -i N -t T -g fnv run "button 0 1" "@4 shot temp/x/f04.png" "@6 button 0 0"
python -m tools.live.fallout_instance -i N -t T checkin
```

- One lease covers both games of instance N (1 or 2), one at a time: `launch` stops the other. A lease counts
  toward the [five in total](headless_testing.md#five-in-total).
- Cells without NPCs: `TestJoshWeapons` (New Vegas, bright), `TestQANavMesh`
  (Fallout 3, a dark corridor). An NPC in the line of fire turns hostile.
- A New Vegas gun's `NAM0` is usually an ammo LIST (FLST): `additem` wants the
  round (10mm is `00004241` in both games).
- The first trigger pull draws the weapon; fire on the next.
- `temp/` paths in a `shot` are relative to the repo.

## <a id="instance"></a>What the instance holds

Hard links to the game's own files only: the exe, its DLLs, the base archives,
`Shaders`, `Music`, the plugin. Videos, ENB, script extenders and every file a mod
manager deployed stay out (`own_file` reads Vortex's manifests). The exe is
unmodified. `build` copies DXVK and the driver in and writes the INIs.

- **New Vegas data.** The install is Tale of Two Wastelands, and
  `export/FalloutNV.esm` comes from TTW's plugin (535,477 records against the
  shipped 542,016), so TTW's copies are the default; `--vanilla` takes the shipped
  files Vortex set aside as `.vortex_backup`.
- <a id="ttw-archive"></a>**TTW's main archive is required.** With TTW's base
  archives but without `TaleOfTwoWastelands - Main.bsa`, guns draw, aim and reload
  but never fire: `1hpattackright.kf` and 25 other animations are only in it.
  Split by running the plugin and the archives separately: TTW plugin + shipped
  archives fires, TTW archives alone do not. It goes first in `SArchiveList`.
- **Frame rate.** Uncapped, a hidden desktop runs the games above 100 frames/s;
  `dxvk.conf` holds them at 60 (the `DXVK_FRAME_RATE` variable had no effect).

## <a id="driver"></a>The driver

`game_bridge/fallout_driver` builds a 32-bit `dinput8.dll`. Both exes import that
name statically, so Windows loads it before their first instruction: nothing is
injected and it works with New Vegas's encrypted `.text`. Without
`TES_FALLOUT_PIPE` in the environment it forwards to the system DLL.

| Part | How |
|---|---|
| Profile | `SHGetFolderPathA` import: Documents and LocalAppData go to the sandbox |
| Never stuck or visible | `MessageBoxA` is logged and answered, `ShellExecuteA` refused, the single-instance mutex renamed, `ClipCursor` ignored |
| Input | `DirectInput8Create` returns a synthetic keyboard and mouse; both games poll `GetDeviceState` (256 and 20 bytes). No real device is opened |
| Frames | `IDirect3DDevice9::Present` copies the back buffer to a .bmp first: a shot is one exact presented frame |
| Timing | `PeekMessageA` running dry on the main thread is one turn of the game loop, and one frame |
| Console | the engine's own script compile-and-run, with its two print routines replaced so the output comes back |

Two INI facts cost a launch each: the game opens its launcher and quits unless
`sD3DDevice` is the adapter's own name, and it stops rendering in the background
unless `[General] bAlwaysActive=1`.

A start's message boxes (New Vegas's pre-order packs) open seconds after the load
and stop the world. Keys do not answer them; `launch --cell` clicks OK until 6 s
pass without a menu.

**Open:** one New Vegas launch ended by itself during that wait, with no fault, no
`ExitProcess` and no message box logged. Enter was being pressed then instead of a
click; pressing Enter again on a live box did nothing. Not reproduced since.

## <a id="requests"></a>Requests

A request is a script of driver lines, each optionally `@N ` to run N frames after
the request starts; the reply comes once the last has run and every shot is on
disk. The verbs (`console`, `key`, `button`, `look`, `shot`, `read`, `watch`,
`status`) are listed at the top of `session.cpp`. `watch` samples a pointer chain
every frame with a millisecond stamp, which is how a fire rate or an animation
time is measured. A client that gives up frees the pipe and releases every key.

## <a id="engine-addresses"></a>Engine addresses

New Vegas's come from `references/fnv_decomp/build/units.json`; Fallout 3's were
found in its plain exe from the console's strings ("Recorded.", "> %s") and are
keyed on the exe's link timestamp. Fallout 3 loads at a random base, so addresses
are rebased from 0x400000.

| | New Vegas | Fallout 3 |
|---|---|---|
| ConsoleManager::Instance | 0x71B160 | 0x90E260 |
| Script ctor / SetText / Run / dtor | 0x5AA0F0 / 0x5ABE50 / 0x5AC400 / 0x5AA1A0 | 0x784D30 / 0x7888F0 / 0x785820 / 0x784DF0 |
| Interface print, console print | 0x703C00, 0x71D0A0 | 0x8FCC20, 0x90E4A0 |
| player, InterfaceManager | 0x11DEA3C, 0x11D8A80 | 0x123C674, 0x1239CA4 |
| reference: rotation, position, cell | 0x24, 0x30, 0x40 | 0x20, 0x2C, 0x3C |
