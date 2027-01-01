# The window: TESRACT's five steps

**Code:** `gui.py`, `core/gui/` (`ui/*.slint` and the Python controllers beside them)

## Contents

- [Why Slint, and how it is split](#slint)
- [Threads: nothing blocks the window](#threads)
- [What Windows supplies itself](#native-pieces)
- [Settings and the current choices](#session)
- [Damaged files: settings, records, added mods](#damaged-files)
- [Odd setups: the window on made-up PCs](#odd-setups)
- [Wording: one short line each](#wording)
- [The mockup: where the window is designed](#mockup)
- [Report a problem](#report)
- [Step 1, Settings](#menus)
- [Dependencies](#dependencies)
- [Step 2, Choose: games and plugins](#choose)
- [Games: data folders and added mods](#games)
- [Step 3, Convert](#convert)
- [Step 4, Shared mods](#load-order)
- [Step 5, Install & play: mod managers](#mod-managers)
- [Reading Vortex's own folders](#vortex-staging)
- [Uninstalling a mod Vortex has deployed](#vortex-deployed-uninstall)
- [Starting: the splash, then a finished window](#splash)
- [TESRACT: a compiled folder](#folder-build)
- [Updating TESRACT](#updates)

## <a id="slint"></a>Why Slint, and how it is split

The window is drawn by Slint (`slint` 1.19.0b1 on PyPI, a pre-release; `requirements.txt` pins it, and
pip installs an exactly pinned pre-release without `--pre`). The look lives in `core/gui/ui/*.slint`:
`theme.slint` (colors for light and dark, fonts), `widgets.slint` (buttons, pills, ticks, segmented
switches), `state.slint` (one global, `Ui`, holding every value a screen shows and every callback it
raises), one file per step and `dialogs.slint`. The `.slint` files hold no logic. The Python controllers
(`menus_view`, `dependencies_view`, `choose_view`, `run_view`, `loadorder_view`, `install_view`) set `Ui`'s properties and
answer its callbacks; the modules without `_view` (`checks`, `games`, `mods`, `loadorder`, `install`,
`runner`, ...) read and write the disk and know nothing of Slint, so tests call them directly.

Slint's Python API maps a property `skyrim-checks` to `app.Ui.skyrim_checks`; a struct is a dict whose
keys use underscores; a list is a `slint.ListModel`.

Every callback in `state.slint` returns nothing, and Slint raises "Object is not a dict or NamedTuple"
when a Python handler returns anything else. `lambda f: (setattr(ui, "filter", f), self.paint_list())`
returns a tuple: the work ran, then every filter chip and the search printed a traceback (found by the
walk, below). Handlers are methods or single calls that return None;
`tests/test_gui_window.py::test_no_interface_callback_returns_a_value` checks every `ui.<name> = ...`.

`Tick` and `Seg` show the value they are given and never change it themselves: a click only asks
(`toggled`, `selected`) and the owner sets the property. When they assigned their own `checked` or
`current`, the assignment cut the binding to `Ui`, and the screen and the program drifted apart: the
plugin list's header box always started empty, so its first click ticked what was already ticked, and
turning parallax on never enabled "Textures only" until the dialog reopened (`Ui.parallax` stayed 0).
Each `Tick` also carries a `label` and the checkbox role, so screen readers, and the walk, find it by
name and read its state from the ✓ it draws.

Layout rules learned the hard way (each one blanked or clipped a screen):

- An element placed in a plain `Rectangle` (not a layout) gets its own preferred size, which for a
  component is often zero. Every view and every dialog is given `width`/`height` of its parent.
- A `ScrollView` makes its content as wide as the content wants; every page sets
  `content-width: self.visible-width` so long text wraps or elides instead of running off the right.
- A `VerticalLayout` inside a `ScrollView` stretches its rows to fill the height unless it has
  `alignment: start`.
- Columns that must line up across rows get a fixed share (`width: 45%`): stretch factors are applied
  to what is left after each cell's minimum, so a row with a tag lays out differently from one without.

## <a id="threads"></a>Threads: nothing blocks the window

Slint is not thread-safe and has no way to post to its event loop from another thread. `Ctx.post(fn)`
puts `fn` on a queue; a 50 ms `slint.Timer` on the UI thread (`window._tick`) runs whatever is queued,
expires the notice, takes dropped files and advances the run. `Ctx.work(fn, done)` runs `fn` on a daemon
thread and posts `done(result)` back; an exception is posted to `Ctx.fail`, which shows it. Everything
that reads plugins, scans exports, checks a version over the network or installs runs this way.

Garbage collection runs only on the UI thread. Slint's Python objects may be freed only by the thread that
made them (pyo3 panics "PyStruct is unsendable, but is being dropped on another thread" and the process
dies), and Python's automatic collector runs on whichever thread happens to allocate, so a worker
reading Vortex's state once collected a cycle holding a Slint struct and killed the window at start.
`run_window` disables automatic collection and freezes what startup built (`gc.freeze`); `_tick`
collects new objects every tick and does a full pass every `FULL_GC_TICKS` (a full pass measured 9 ms
unfrozen, 0.2 ms frozen).

The first checks (Dependencies' and Settings' `refresh`, and the old-version clean-up) start from a one-shot timer once the
event loop runs, not inside `build()`: a worker started earlier competes for the GIL with the first
frame, and Nuitka-compiled code hands the GIL over far less often than the interpreter does. Measured
2026-11-23: the window took 10.7 s to appear from TESRACT.exe while the Vortex read below decompressed
every block on a worker; from source it took 1.5-2.2 s.

A run (`runner.Run` for `convert.py` and tools, `run_view.Task` for in-process work such as the journal
patch and installs) reports `("cmd", i)`, `("line", text)` and `("end", code)` events on its own queue;
the tick drains it.

## <a id="native-pieces"></a>What Windows supplies itself

Slint draws the window but has no file dialogs, no file-drop event and no window icon API that reads an
`.ico`. `native.py` calls Win32 through ctypes:

- Pickers: `GetOpenFileNameW` and `SHBrowseForFolderW`, owned by the window so they stay on top.
- Dropped files: the window's drop target is revoked (`RevokeDragDrop`, Slint registers an OLE one that
  accepts nothing), `DragAcceptFiles` turns on `WM_DROPFILES`, and `SetWindowSubclass` catches it.
- Icon: `docs/assets/favicon.ico` is loaded at the small and big sizes Windows asks for and sent with
  `WM_SETICON`; the handles are kept for the life of the process (freeing one blanks the taskbar
  button). `SetCurrentProcessExplicitAppUserModelID` gives the taskbar button our icon instead of
  Python's.
- Slint creates the native window when its event loop starts, not in `show()`: `find_window` returns
  nothing until then, so the icon and drop target are attached from a timer once the window exists.
- Dark mode: `HKCU\...\Themes\Personalize\AppsUseLightTheme`, for the "system" theme.
- Standard handles: `gui.main` first calls `ensure_std_handles`, which points any standard handle that
  is not a handle in this process at `NUL`. The compiled app is built `--windows-console-mode=attach`;
  started without a console (by the launcher, Explorer or a shortcut) its handles were copied values
  that mean nothing in it (measured 2026-11-23: input -1, output 4, error 5, `GetFileType` 0 with
  error 6), and `subprocess.Popen` duplicates the inherited standard input, so every conversion failed
  at once with "[WinError 6] The handle is invalid". Started from a terminal the handles are real, which
  is why runs started from a shell never showed it. Reproduced with a probe compiled the same way and
  started by the real launcher, detached and through `start`; after the fix the same probe starts its
  child.

  That first fix ran only in the GUI's own process, and a run still failed: every creature in a
  Morrowind Creatures run (2026-11-23) reported "OSError: [WinError 6]". A run's pool workers are new
  processes the frozen app starts without passing handles, they never go through `gui.main`, and the
  creature tools capture output but leave input alone (`hkx_xml`, `humanoid_graph`), so Python
  duplicated the worker's invalid standard input. The repair now lives in `core/subprocess_flags.py`
  and runs when that module loads: every module that starts a program imports it for `POPEN_FLAGS`,
  so every process repairs its handles before it starts anything. Reproduced with the built exe through
  the launcher with no console (`--cli -f Morrowind.esm --creatures-only --only guar` failed the same
  way); `tests/test_subprocess_flags.py` sets a worker's invalid input and checks a capture fails
  without the module and runs with it.

## <a id="splash"></a>Starting: the splash, then a finished window

Something is on screen within a fraction of a second of starting, and the window never appears half
filled. In the release folder the launcher (`native/src/launcher`, the top-level TESRACT.exe) shows the
splash before Windows has read any of the app: it draws from `app/splash.bin`, which the build renders
with `splash.write_splash_file` at 100-300% display scale, so both splashes are the same pixels. It
starts `app/TESRACT.exe` with the splash window's handle in `TESRACT_SPLASH`; `splash.Splash` adopts
that window and closes it when the app's window is ready, and the launcher exits. Started any other way
(from source, or `app/TESRACT.exe` directly), `gui.gui_main` shows the splash itself before it imports
the window: a layered Win32 popup on its own thread and message loop, so the main thread can import,
compile the interface and read every screen's data without freezing it. Each frame is the still
picture plus the load bar's sliding segment (`splash.segment_span`, the launcher does the same
arithmetic), handed to Windows with `UpdateLayeredWindow`; the window procedure is `DefWindowProcW`, so
Windows never calls back into Python.

Both are per-monitor DPI aware before their first window (the launcher by its manifest, the app by
`splash.make_dpi_aware`) and draw at the display's scale. The first splash was not: Windows placed it
in scaled coordinates, then Slint made the process DPI aware and the splash jumped aside.

`window.run_window` builds the window hidden, starts the first checks, and runs posted work itself until
every job `Ctx.work` started has finished and nothing is left to run (`Ctx.busy`), so Settings, Choose,
Shared mods and Install are painted before the window is shown. Dependencies, Settings and Shared mods read side by side;
Choose and Install follow Dependencies. The update check is not counted (`Ctx.work(..., counted=False)`): its
footer notice may arrive after the window, but a slow network never holds it back. Uncounted jobs start
once the first counted ones are done (`Ctx.held`): Choose's time estimate beside them stretched the 2 s
Shared mods read to 14 s. The release table is
read from its saved copy ([saved table](version_upgrade_planning.md#saved-table)). `STARTUP_WAIT` caps
the wait for anything else that stalls. The splash closes once Windows has created the window (`_hook`).

Measured from source, warm (2026-11-23): 5.5 s before these changes, 1.7 s after. The cuts: the
release table fetch (0.9 s, now saved), Choose re-parsing `.conversion_state.json` 482 times (now one
parse per file stamp, `version._read_state`), Shared mods read twice at startup (its `plugins_changed`
now rereads only when statuses really changed), `worldspace_owners` running the whole LOD dialog scan
(it now asks only for worldspaces by plugin), the CELL dump scan (one byte regex, not a line loop) and
FO3/FNV LOD tile counting (`os.scandir` instead of a stat per file: 0.29 s to 0.02 s).
Measured again 2026-12-26 with 40 converted plugins, Shared mods was still blank 100 s after launch and the
window waited out `STARTUP_WAIT`; it is now filled in when the window shows, about 6 s after launch. The LOD
scan built every plugin's whole source view (now [four folders](../plans/source_view.md#listing-a-few-folders):
64 s to 2 s).
Cut again the same day, 4.8 s to 2.35 s in a fresh process: [no exporter is imported](#light-imports); an
unreleased commit is told from one `git rev-list` (19 `git tag --contains`, 1.4 s, since "no release yet" is
never saved); an archive's table skips the folders not asked for, and is listed once however many plugins share
it; loose LOD folders are walked only for a plugin owning a file there; the LOD stamp nobody read is gone. A
shorter thread switch interval was tried and gained nothing repeatable.
The estimate now runs just after the window shows and slows what is clicked meanwhile, so it was cut too: a
tighter record walk (Oblivion.esm 0.92 s to 0.66 s) and an added mod's files listed without its masters' views
(nine mods 7.6 s to 2.2 s). The menu preview opened at once draws in 4.4 s, against 7.3 s before those two.
`script_convert/__init__.py` re-exports nothing, so importing one light submodule no longer loads the
converter.

#### <a id="light-imports"></a>The window imports no exporter

Choose and Install imported `export_redguard`, `redguard_overhaul` and `export_morrowind` for a plugin name, a
config key or the overhaul's pack size, and those import the whole mesh and audio converter: scipy's signal,
stats, sparse and spatial, 1.2 s of a 1.8 s window build (2026-12-26). The names live in
`core/redguard_options.py` and `core/morrowind_options.py`, the packs in `tes4_export/redguard_pack.py`.
`tests/test_gui_window.py` fails when any GUI module brings scipy back.

## <a id="session"></a>Settings and the current choices

`session.Session` holds what every screen reads: the saved settings (`conversion_config.json`, saved
key by key through `Session.save`) and the choices that last until the window closes (`Selection`: the
LOD worldspaces, the masters to flag, the body-patch plugins, the Oblivion UI menus, the mesh
folders, and the steps when the user overrides the automatic plan). A load-order mod is included when
its `include.<key>` setting says so; body patch and start mod are included unless turned off.

## <a id="a-mod-folder-held-open"></a>A mod folder held open

A mod folder is built as `<name>.part` and swapped in by renaming. Windows refuses to rename a folder while a File
Explorer window shows one of its subfolders, and packaging TESRuntime then ended with "Access is denied"
(2026-12-27). After the 10 seconds a virus scan is given, `write_mod_folder` now puts the finished files in place one
by one and deletes the ones the new build does not have.

## <a id="downloads"></a>Downloads: stalls, drops and resuming

Every download (the navmesh cache, the packs, xWMAEncode, TESRACT's own update) goes through `release_assets.fetch`.
A user's navmesh cache download sat at 40% for 40 minutes: a socket timeout only fires when NOTHING arrives, and a
connection that brings a few bytes now and then never trips it. `fetch` drops a connection that brings under 64 KB in
30 seconds, connects again, and asks for the rest of the file with a Range header, so nothing is fetched twice. Six
connections in a row that bring nothing new end it with the reason; an answer such as 404 ends it at once. The file
takes its name only when it is complete.

## <a id="damaged-files"></a>Damaged files: settings, records, added mods

**Code:** `core/json_files.py`, `core/settings_file.py`

`conversion_config.json`, `.conversion_state.json` and `export/sources.json` are read and written through
`json_files`. Before it, the settings were opened for writing in place, and read by five separate functions.
Measured on made-up PCs (`gui_setups`, 2026-12-26): a settings file that was cut off, empty, all zero bytes,
a list, saved by Notepad with a byte order mark, read-only, or replaced by a folder ended the program before
its window opened, and under `pythonw` or TESRACT.exe nothing said so (8 of 8).

- **Reading** never fails: a file nothing can be read from counts as empty, and `settings_file.TYPES` drops a
  value of the wrong type, so its default applies.
- **Writing** goes to a temporary file, is flushed to the disk (`fsync`; without it NTFS can leave a file of zero
  bytes after a power cut), then replaces the old one. A virus scanner or a sync tool holding the file is waited
  for; a read-only mark is cleared. A damaged file is kept as `<name>.damaged` first.
- **Changing** holds a named mutex over the read, the change and the write, so a second window or a running
  conversion never loses the other's change.

- **Damaged while the window is open:** the next saved setting writes back every setting the window knows.
- **A folder that cannot be written** (Program Files) used to show an empty game list and no reason. The window now
  says so at the start and tells the user to move TESRACT. A startup failure shows a Windows message box
  (`gui._message`), and a failing posted callback is shown and printed (`Ctx.run_posted`).

Files other programs write are read by `core/user_files.py`, which never fails: UTF-8, UTF-16 or the Windows code
page, and ini lines that make no sense are skipped. `documents_dir` asks Windows where Documents is, since OneDrive
moves it: Skyrim.ini was looked for in `~/Documents`, so a German player there got English text encoding.

`mesh_decimate` had its own reader, of the program's folder: right from source, wrong in TESRACT.exe, whose
settings are one folder above `app/`, so the LOD detail setting did nothing there.

## <a id="odd-setups"></a>Odd setups: the window on made-up PCs

`python -m tools.validate.gui_setups [--only NAME ...] [--exe PATH]` opens the real window, on a hidden desktop,
once for each made-up user PC in `tools/validate/setup_boxes.py`: damaged settings and records, a game or drive
that is gone, 600 plugins, broken Mod Organizer 2 and Vortex files. `TESRACT_DATA_ROOT`, `TESRACT_DOCUMENTS`,
`APPDATA` and `LOCALAPPDATA` point into a sandbox whose name holds a space, an apostrophe, an ampersand and an accent, so
nothing of this checkout is touched. A setup fails when no window appears, an error shows, an expected label is
missing, or it opens slower than `--limit`. `--code DIR` runs an older checkout, for a before picture. A new report of a setup that breaks TESRACT becomes a new entry there.

## <a id="wording"></a>Wording: one short line each

The user approved every text of the window one by one on 2026-12-28 (a clickable mockup with approve, deny and a
text box per line). The rules that came out of it:

- A name says what the thing is or does, so most have no second line. What a user needs to know to choose goes in the
  name itself ("Parallax (needs Community Shaders or ENB)").
- A note that stays sits beside its name on the same line, smaller and gray (`Named` in `widgets.slint`).
- No hover text anywhere: nothing the user needs may be hidden.
- A status is plain colored text. Only what needs the user (out of date, missing, running) gets a pill (`Pill`).
- A step in the rail that has nothing to say has no line under it.

## <a id="mockup"></a>The mockup: where the window is designed

Changes to the window are worked out in a clickable copy of it first, and coded only once the user has approved them there:
<https://claude.ai/artifact/4Xfa2er5PyYe1Qg5nP14bB> ("TESRACT window mockup", slug
`1c937f94-02ea-4b59-916d-d6c97478d12a`; private to the user). It is the only copy: read its files from the artifact
(`list_files`, `read_file`), change them in `temp/`, and publish them back with `publish_files`.

- `app.js` holds the screens (`V`), the dialogs (`D`) and what each click does (`A`); `text.js` every text and the list of
  changes to review (`CHANGES`); `data.js` sample games and plugins; `art.js` the card drawings; `shots-*.js` the menu
  previews.
- **Window: Old / Now** flips between the window before 2026-12-28 and the one now. **First start** plays what a new user
  sees (startup, Games found, Settings, and the question Oblivion, Nehrim, Morrowind and Redguard each ask once), or jumps to one
  of them. **PC: Something missing** shows Dependencies with things to fix, and no Enderal.
- Beside the window each change has Approve, Deny and a box to reword its text. The answers are in the artifact's database,
  collection `review`: `<change id>` holds the verdict (`v`: ok or no), `t_<change id>_<n>` a reworded line (`t`), smaller
  text beside it (`sub`), or `old: true` to keep the earlier text. Line numbers are positions in `wordList`, so add new
  lines at the end of a list and never reorder one.
- To propose something: add an entry to `CHANGES`, and draw both versions with `pf('<id>', before, after)`. After it is
  built, add its id to `FINAL`, which hides it, and make sure the mockup still matches the window.

## <a id="report"></a>Report a problem

The button at the bottom left opens a window that puts a zip together (`report_view.py` drives it, `report.py` decides what
goes in and writes it, `ui/report.slint` draws it). Nothing is sent: the zip stays in `reports/`, and the last page opens the
GitHub issue form and the Discord server to drop it into.

The user first says what kind of problem it is, then picks the run, the crash or the time it happened in. The list on the
right follows the picks: every log that goes in, why it is there, and a tick to leave it out. "Read it" shows the summary
word for word. The Convert page's "Report this", where "Next" is after a good run, opens the window with the failed run
ticked; the window opened from the rail ticks the newest failed run.

### <a id="which-log-belongs-to-a-problem"></a>Which log belongs to a problem

The newest log is rarely the right one: a user converts, installs, plays for a week, converts something else, and reports
what they saw last Tuesday. So the picks decide:

| Kind | What goes in |
|---|---|
| A conversion failed | The log of each ticked run, and the last run of every master its plugins build on |
| The game crashed | Each ticked crash's log, and the Papyrus and SKSE logs of the session it ended |
| Something is wrong in the game | The Papyrus and SKSE logs of the session picked ("Not sure": every one left), and the log of the last run of each step of that game's main plugin |
| TESRACT or installing | The newest install and update logs, the window's logs, the mod manager's mod list and order |

`game_logs.py` works out the sessions. Skyrim keeps four Papyrus logs (`Papyrus.0.log` to `.3`), each opened with the time
in its first line and last written when the game ended. SKSE plugins overwrite theirs at every start, so those belong to the
last start only, which `skse64.log` dates: SKSE writes it only while the game starts. A plugin's log older than that start is
left from a plugin no longer loaded and is not taken. A crash belongs to the session going on at the time in its name. Crash
Logger and Trainwreck write below the `SKSE` logs folder, .NET Script Framework below `Data` or Mod Organizer 2's Overwrite.

A log that no longer exists stays in the list as "No longer on this PC", so whoever reads the report knows it was asked for.
Skyrim writes no Papyrus logs until they are switched on in its ini: without a single one on the PC the line says "Not
recorded".

Old conversion logs matter for the same reason, so `run_log.prune` keeps the newest log of every step of every plugin
([what a log records](core_run_log.md#what-a-log-records)).

### <a id="report-privacy"></a>What is taken out

Every text file, and every file name, goes through `report.without_name`: the account name and the name of its folder under
`Users`, in any case and in Windows' short form (`BRYANT~1`), become "[user name]". It is taken out everywhere, not only in
paths, so a user called "Player" gets a Papyrus log without that word; the window promises the name is gone, and that comes
first. A file that is not text (a screenshot, a save) goes in as it is. A text file over 16 MB keeps its first 4 and its last
12 MB: GitHub takes attachments up to 25 MB, and a Papyrus log can grow to hundreds.

### <a id="window-log"></a>The window's log

`TESRACT.exe` and `pythonw` have no console, so what the window printed, a traceback included, was lost. `window_log.py`
copies it to `logs/window.log`, with every message the window showed and every failed background job, and Python's fault
handler writes there when the process dies. A start keeps the log before it as `window.previous.log`, since after a crash the
user opens TESRACT again to report it. A second window open at the same time writes none.

## <a id="menus"></a>Step 1, Settings

`menus_view.MenusView`, `ui/menus.slint`. One page round a live [preview](#menu-preview): the look, the icons, the
screen shown, whether every game asks for a class and a birthsign, and whose birthsigns (Oblivion's or Morrowind's,
with a table comparing all 13), and what else of the in-game settings a new game should start with: equipment
degradation (off, converted games, Skyrim's too), the skill cap, and quest markers in the games that never had them
(`runtime_files.PLAY_CHOICES`; [how the runtime reads them](tes_runtime_settings.md#converter-choices)). The user asked
for these on 2026-12-28, and the step, until then "Menus", became "Settings". The page also holds the two gauntlet
choices ([Oblivion and Nehrim](asset_convert_armor.md#split-gauntlets), [Skyrim](asset_convert_armor.md#split-skyrim-gauntlets)),
until then in Advanced and in the body patch's plugin list; each rereads the screen that shows what must run again
(`menus_view.REREAD`). The page has two sections: "Can be changed in game (MCM)" (the look and icons over their preview,
then `menus_view.IN_GAME`) and "Cannot be changed in game" (`menus_view.FIXED`: the birthsigns and the gauntlets). A
choice belongs in the first only while `LegacyRuntimeMCM.psc` offers it. At a small window the page scrolls. A pick saves at once and serves every converted game. Unset, the look and icons are
**Automatic** (`menu_art.resolve`): in game each land has its own game's. A PC whose installs allow one look only
gets that one.

<a id="first-start"></a>**The first start** goes Games found, Settings, Choose (`ChooseView.games_asked`, on Keep these,
Cancel, or when no game is found). With Skyrim, SKSE or the Address Library missing it stays on
[Dependencies](#dependencies), whose Continue goes on to Settings. Later starts open on Choose. Before 2026-12-27 the
menu choices sat under the PC checks in a step named Setup, which a PC with everything installed never showed.

The choices are read beside the first checks, and again when a game folder is added or removed
(`games_changed`): what the installs hold decides the looks, and `menu_art` keeps what it read of them until
`forget_installs`.

## <a id="dependencies"></a>Dependencies

Checked on every start on a worker (`checks.py`): Skyrim's folder and version, SKSE64, the Address
Library for that exact version (also inside MO2's mods), the Creation Kit, xWMAEncode and the bundled
tools, the output folder, MO2 and Vortex. It is no step: a button under the steps opens it and says "All found" or
how many things there are to fix. The window opens on it by itself only while Skyrim, SKSE or the Address
Library is missing. Every build has full support: 1.6 and 1.7, and SE 1.5.97
and VR 1.4.15, where it adds a line for the ESL-support mod they need to load converted plugins
([older builds](core_setup_check.md#older-skyrim)); a missing one is a problem, not a blocker.

<a id="missing-tools"></a>**A missing tool stops Convert** (`DependenciesView.lacks`): the go bar names the step and the
tool, for the steps that would run. Before 2026-12-30 the run started and `_preflight` ended it at that step's
convert.py. **xWMAEncode**, the one tool that can't be bundled, is also offered once (`offer_xwma`): on the first start
after the games question, on an older install at the next start. Download runs beside the pages; after Not now, Dependencies still offers it.

When the output folder is on a different drive than Mod Organizer 2's mods folder or Vortex's staging
folder (`install.drive_notice`, from the paths found above), a notice at the top of "Output and mod
manager" says installing will copy instead of hardlink and which drive the output folder should be on.

### <a id="recommended-plugins"></a>Recommended SKSE plugins, never required

`checks._recommended_items` adds one line per entry of `checks.RECOMMENDED` after the Address Library:
"Found" when its DLL is in `SKSE/Plugins` of Data or of an MO2 mod, else "Recommended", not counted among
the things to fix and the row not highlighted, with what it is for under its name and a "Download page" button. None keeps the window on Dependencies.

- **SSE Engine Fixes** (`EngineFixes*.dll`): the engine's 2 GB default heap fills at a cell load in a large
  converted plugin ([measured](headless_testing.md#default-heap-exhaustion)); its memory patch replaces it.
- **Face Discoloration Fix** (`FaceGenFixes.dll`): converted NPCs ship no FaceGen, and without it the engine
  draws their faces dark ([seen on the test instances](headless_testing.md#face-fix)).

### <a id="menu-preview"></a>The menu preview

The [Settings](#menus) page draws the picked screen in the picked look and icons, so any pair can be compared before a
conversion builds it. Each screen of a pair is built once per window, when it is first shown,
in the GUI's own process, on a worker thread: `tools/generators/menu_preview_screens.screen` makes the
menu movie with the real generators and parses it once (`menu_preview.Renderer`). The five screens of a cold pair took
0.5-0.9 s together; they never touch the disk. Automatic is drawn as Skyrim's, with a line saying so. (The old design ran `menu_preview.py` as a subprocess per
pair, 3.3-5.5 s, and could not run inside TESRACT.exe at all: that module was not in its run list.)

The preview opens on the character sheet, the one menu every game uses. The Skyrim icon sets are offered when the
player's Skyrim archives are found (`skyrim_assets.find_skyrim_data`), so picking the Skyrim folder in Dependencies reads
the choices again. Until 2026-12-28 that function marked its answer as cached before it had searched: of two start-up
checks asking at once, one got "no Skyrim", and both Skyrim sets were missing for the session.

The preview is interactive. The image reports the pointer as fractions of itself (`preview-hover`,
also when the pointer enters without moving), which map back to stage pixels through the screen's crop.
Each `Screen` hit-tests the movie's own text fields, where the sample state puts them, and redraws
(4-21 ms) only when what is under the pointer changes, or as a tooltip follows it:

- the rows, topics, tabs, picks, OK and Goodbye that the runtime lights turn `normalOver`; a pressed
  one keeps its color, as `PushTabs` and the chargen lists do;
- the character sheet's tabs open their pages: Condition with Fallout's Vault Boy, Standing, Records and Radio.
  Without a Fallout install there is no Condition or Radio, as in game;
- attributes, the lines a click does something on, and limbs show the sheet's highlight or tooltip;
- attributes (character sheet, level up) show `StatTip`, placed as
  `StatTip::Place` places it (32 px under the pointer, shifted by its share of the stage, kept on the
  stage, flipped above it at the bottom edge);
- the birthsign menu shows The Lady of the set picked (`menu_preview.lady`).

Each screen is cropped to its menu plus every tooltip it can show, so the picture never jumps. Text
is drawn in the look's own face (`menu_preview.face`): Monofonto's glyphs for the Fallout looks,
MysticCards otherwise.

What made a cold pair fast: `menu_preview.py`, Morrowind look and icons, cold process, in order.

| Change | Run after it |
|---|---|
| Before | ~5.5 s |
| Pillow's own DDS decoder in `ui_menus.to_image`; BSA entries read directly | 3.3-4 s |
| BSAs indexed lazily by name hash (`bsa_extract.BsaHashIndex`, 0.24 s to 0.01 s an install); the DefineFont2 built once per face, not per movie (it was 0.15 s a movie) | 2.41 s |
| `chargen_plan` and `tes3_chain` split out of `context_setup` and the sidecar reader, whose imports pulled in pyffi and scipy (0.83 s) | 1.81 s |
| Each menu texture decoded once per run (`morrowind_menu_art.load`; 517 decodes before) | 1.45 s |
| zlib's default level for SWF bitmaps instead of 9: 0.37 s to 0.13 s for 1.3% more bytes | |

The GUI skips the process start and the PNGs on top of this.

`gui_walk`'s `point` step proves the hover in the real window. A synthetic move alone is undone at
once: Windows sends `WM_MOUSELEAVE` because the real cursor is not over the walk's window. So `point`
holds the left button down (the window keeps the mouse), and the next click releases it first.

## <a id="choose"></a>Step 2, Choose: games and plugins

<a id="game-cards"></a>**A game card** per data folder and per standalone added mod, with a drawing of its game
(`game_art.py`, `ui/games/*.svg`, our own work; a game without one gets the plain drawing), its name, how many plugins it
has and how many are out of date. The plugin list takes the height that is left, and the bar with what is ticked, how
long it takes and the Convert button stays at the bottom of the window.

The cards are a grid of as many columns as fit, so every game shows at once: no arrows and no sideways scrolling. When
they need more than two rows they turn short (58 px for 98), so 14 games take the height of 8, and past that the page
scrolls. The width decides, not a count: at the smallest window (960 x 640) eight games are already short cards. A short
card has its status in place of its plugin count. A game never converted has no status.

<a id="game-names"></a>**Names and drawings** come from the game's main file in the folder (`games.KNOWN`), never from the
folder's name: "Fallout 3 goty" is "Fallout 3", and a GOG, disc or renamed folder has the right name and drawing. The
first main file present wins, because a total conversion's folder also holds the game it converts (Arktwend and Myar
Aranath have `Morrowind.esm`), and a Tale of Two Wastelands New Vegas has `Fallout3.esm`. A folder with none of them keeps its install
folder's name and has no drawing. Two installs of one game show the end of their paths in place of the plugin count.

<a id="game-order"></a>**Their order** (`games.by_use`): the game used last, then those with a plugin out of date, then the
rest, each by most recent use (`recentGames` in the config; `lastGame` from an older build counts as the first). It is
worked out once, when the window opens, so no card moves while the user works; a game added later goes last.

<a id="choice-menus"></a>**The choices of a game** (`choice_menus.ChoiceMenus`) are buttons under its name, each showing
the present answer: "Play in", "Conversion" and "Thrown weapons" (Morrowind), "Models" and "Creatures" (Redguard), "Item
models" (Oblivion, Nehrim). A button opens a menu below it with every answer and one line on what the change costs. A pick
saves at once and closes the menu; so do Escape and a click beside it, without a change. Nothing is behind a "Change"
button or a dialog with Save any more.

<a id="questions"></a>**What a game asks the first time** is on one page of cards in place of its plugins
(`ChoiceMenus._asked`): Morrowind its mode and thrown weapons, Redguard its models and creatures, Oblivion its item
models, Nehrim where it is played and its item models. Clicking a card only outlines it; one button saves them all. It
reads "Select", or names what has to be done first (`first_step`): "Export Morrowind_ob.esm and select", "Download and
select" for Redguard Remastered. That work is a run on the Convert page, and the answers are saved when it succeeds. A
card is locked only when its files are not on this PC, and then has a button to find them. The page starts on the saved
answers, else on the recommended card where it can be used.

Picking a Morrowind game asks for its mode (vanilla, Morroblivion, hybrid) before anything else; every Morrowind mod
follows the root's mode. Its Conversion menu has "Rebuild the compatibility patch", which runs at once.
<a id="one-click-hybrid"></a>Hybrid needs `Morrowind_ob.esm` only exported and extracted, never
converted: everything it borrows is read from Morroblivion's export tree. Morroblivion mode's compatibility patch reads
the same export. Until it exists, the first-time question's button and, later, a button on both lines of the Conversion
menu export it (`ChoiceMenus._export_for`): Export and Extract on it and on any of its masters with no export
(`morrowind.export_item`), then for Morroblivion the patch in the same run. The mode is saved when that run succeeds.
With the file in no registered Data folder both offer "Locate Morrowind_ob.esm" instead, which registers its folder. A full convert of Morroblivion is not only unneeded, it adds
a `Morrowind_ob.esm` output whose `WrldMorrowind` shares Morrowind.esm's worldspace name
([below](#lod-follows-the-morrowind-mode)). The same question asks whose animations the
thrown weapons play (`morrowindThrowAnims`: New Vegas's, offered only when a registered install has them,
or Morrowind's; [tes_runtime_guns.md](tes_runtime_guns.md#new-vegas-throw)); an install answered before
the question existed is asked again, preselected. Changing it later drops the Creatures step's record
(`version.forget_step`) for every plugin with thrown weapons, so they show as out of date. The plugin list shows each plugin's status
from `version.upgrade_plan` (new, out of date, up to date). Every out-of-date plugin starts ticked; of the
plugins never converted, only the folder's root plugin does (`games.roots`, below), so base-game DLCs and
mods are the user's choice. A plugin no longer wanted is cleared (below) and stops being out of date.
A game with anything out of date opens on the "Out of date" filter, so what will run is what shows. Once the user picks a filter themselves, switching games keeps it.
The steps are automatic: each ticked plugin owes the steps its plan names, and plugins owing the same
steps share one `convert.py` (`runner.group_plugins`). Masters run first: `games.masters_first` orders
the ticked plugins by their masters (read from each plugin's header), and a plugin joins a group only at
or after its masters' groups, so Morrowind.esm converts before Tribunal and Bloodmoon. Advanced
overrides the steps.

Mod archives (`.7z`, `.zip`, `.rar`) and folders are added by dropping them on the window or with the
buttons beside the drop line; an installer with options asks which parts to use (`mods.ImportPick`).
"From archives" filters the list to plugins that came from one.

### <a id="play-in"></a>Where will you play it?

**Code:** `core/gui/play_in.py`. Every game can be played in Skyrim, in Enderal or in both, from one conversion. Nothing
used to say so before Install & play, so a Nehrim player
could finish without learning Enderal was possible. Now a game that plays by Enderal's progression there
(`play_in.suits_enderal`: Nehrim) asks before showing its plugins; the others play in Skyrim until their
["Play in" menu](#choice-menus) says otherwise. Enderal's line ends with how well the game plays there
(`enderal_advice`): "Most like original Nehrim", "Not recommended, will have issues" (Redguard: Enderal's Skyrim.esm
lacks 36 records it names, 2026-12-28) or "Only recommended for Nehrim". The answers are saved per game as `playIn`,
and nothing converts again when one changes.

**Without Enderal** ([where it is looked for](../reference/pipeline.md#game-data-path-detection)) no game has the menu,
and every game counts as played in Skyrim whatever its saved answer (`play_in.places`). Nehrim's first-time question
still shows Enderal, locked, with "Locate Enderal". Once it is found, there or on Dependencies, the menus appear and
the saved answers count again.

An answer does three things (`ChooseView.use_play`):
- turns on the start mod. Shared mods builds the start mod and the body patch for each game the answers name
  ([enderal.md](enderal.md#install)).
- points Install & play at that game (again when a conversion starts), so its list opens on the right one.
- decides which mods start ticked there: a mod belongs to the games whose plugins are at its root, or to the one it was
  made for (`install_mods.COMPANION_OF`); a shared mod follows any converted game. A mod already installed there still
  ticks when it changed.

Install & play then counts what is left on each side of its switch ("Enderal · 3 to do"), and names any mod the ticked
games cannot be played without that is not built (the runtime, that game's start mod) with a Build button.
A mod the user turned off on Shared mods is not named.

### <a id="loose-files"></a>Loose files in the Data folder

A Data-folder plugin converts the loose files it owns: those overriding its archives, those its records
name and no master ships, its voice folder, and the textures its meshes name
([asset_convert_loose_files.md](asset_convert_loose_files.md)). The Choose screen used to warn that loose
files were never read (a row label, a question before Convert, and a `looseOk` list in
`conversion_config.json`); all three went with that rule on 2026-12-13. An older `looseOk` entry is
ignored.

An added mod's folder or zip is read where it is, and the add-a-mod dialog says to keep it in place
(`ImportPick.note_text`); a `.7z` or `.rar` is unpacked and needs no such note
([read-in-place](asset_convert_mod_ingest.md#read-in-place)).

A plugin reads "Out of date" only when it owes a step it can and would run (`games._row`): owing only
Scripts or SpeedTrees on a Morrowind-format plugin (that stage does not exist for it) is up to date. Before this, Morrowind.esm and Tamriel_Data.esm were ticked as
out of date and then skipped by the run, so "Ticked" said 8 and the button "Update 6". A plugin that an
added mod provides is that mod's row only, even when a copy also sits in the Data folder: the registry
holds one entry per plugin, and the second row gave TR_Mainland, Tamriel_Data and the grass plugin two
ticks and two statuses. Clicking anywhere on a row toggles its tick, in the plugin list and in every
pick dialog; ticking repaints the filter counts too.

## <a id="games"></a>Games: data folders and added mods

`games.list_games` lists the directory games the exports and config know, plus added mods that need no
base game (their masters are all their own) as games of their own, keyed `mod:<id>`. Morrowind and its
kin are found by their TES3 plugins; their `scripts` and `speedtrees` steps are skipped.

The cards are in a fixed order: registered Data folders in the order they were added, then the
configured `tes4DataPath` when it is not registered, then standalone added mods, newest first. The
configured folder used to come first, and picking a game saves its folder there, so the cards
reordered on every start.

<a id="redguard-models"></a>**Redguard's models** (`core/gui/redguard.py`) are asked for the same way as Morrowind's mode:
Vanilla or Redguard Remastered (Recommended), before its plugin list, and later in its [menus](#choice-menus). `morrowind` and `redguard`
share names and the same cards. The overhaul card says what it will download, or
that it already has. A changed answer drops Redguard's Meshes record, so it shows as out of date; so does
a converter update that pins a newer pack (`redguard.owe_new_pack`, on every reload). `release_notes.RULES` gives the pin no
step, since its steps apply to every game and would convert all of Oblivion's meshes again
([what the step does](assets_redguard_visual_overhaul.md#choosing)).

<a id="redguard-creatures"></a>**Redguard's creatures.** The same question has a second half, "Creatures", with a menu of its own:
Oblivion's (Recommended) or Skyrim's ([what it does](tes4_export_redguard.md#oblivion-creatures)). Oblivion's needs
`Oblivion.esm` converted first, since it becomes a master; until then the card says so, Skyrim's is picked and that
answer is not saved, so the question comes back once Oblivion is converted. `redguard.owe_creatures`, on every reload,
compares the masters in the last export's header with the ones the next would have, and drops the Export, Import, Sounds
and Scripts records when they differ. That covers a changed choice, an Oblivion converted or removed since, and a
Redguard converted by an older version.

<a id="item-models"></a>**Oblivion's and Nehrim's item models** (`core/gui/remaster.py`) have the same kind of [menu](#choice-menus), but are
asked for on the [first page](#questions) of each: the original items, or Oblivion Remastered's
([what it does](asset_convert_remaster.md)). The menu says where that game was found (a Steam library, else the folder its
button picks, which may be the install folder or any folder in it; picking one turns the choice on) and what it still
downloads. Each game has its own answer and its own groups (`itemModels` and `remasterGroups` as {plugin: answer}; a
plain value, from an older build or one run's option, counts for both, `install.answer`). It owes one small step of its own, Remastered Items, which only a plugin with that choice lists
(`games._available`): while the remaster is chosen, or while its mod is still in the output and has to go. The menu has a box
for each group of items and stays open while they are ticked; the last ticked one cannot be cleared, and changed boxes owe
the step again.

<a id="redguard"></a>**Redguard** has no plugin file: its one plugin, `Redguard.esm`, is made from the install
that `redguardSource` names (the installed folder or the install disc;
[export](tes4_export_redguard.md#export)). `list_games` adds a `redguard` card, with that single row,
whenever the key is set. Add a game takes a folder holding no plugins as Redguard when
`games.redguard_source` opens it, or a disc image (`.cue`, `.bin`, `.cab`) inside it, and saves that to
`redguardSource`; Remove from list clears the key. The card is never a Data folder (`games.data_folders`
leaves it out), so picking it changes neither `tes4DataPath` nor the selected source directory, and added
mods never attach to it.

"Remove from list" beside the selected game unlists a Data folder (`source_registry.remove_directory`
records it under `removed_directories`, so neither `migrate_known_directories` nor the `tes4DataPath`
fallback lists it again; Add a game brings it back) and removes a standalone added mod the way Manage
added mods does. Nothing on disk is deleted for a folder; converted output stays either way.

The filters are All, Converted (up to date or out of date), Out of date, Not converted, From archives
and Ticked; the chips read their keys from `choose_view.FILTERS`.

"Base game" is the official plugin list of each game (`games.OFFICIAL`, root master first), not "has
no masters": a masterless mod (BetterMenuControls.esp, Cobl Main.esm) is not base game. Fallout New
Vegas and Fallout 3 are separate games in separate folders; New Vegas's list also holds Fallout 3's
plugins because a Tale of Two Wastelands New Vegas install includes them. A folder's root
(`games.roots`) is each present game's root master that no other present game lists, so the TTW New
Vegas folder's root is FalloutNV.esm alone. For a standalone added mod, its masterless plugins are both.

"Clear" on a converted Data-folder plugin deletes what conversion made for it (its `export/<plugin>/`,
`output/<plugin>/` or its mod's group folder, an `output/<plugin stem>/` folder no registered plugin owns, and
`Finished Mods/<plugin>.zip`, `games.converted_files`) and its records in
`.conversion_state.json` (`version.forget_plugin`), so it reads as not converted and stops being
reported out of date. The plugin itself, and any copy a mod manager installed, stay. It is refused
while a converted plugin of the same game lists it as a master, since that plugin's conversion reads
the master's export. Added mods are removed with Manage added mods instead, which now deletes their converted output too (`games.remove_mod`, which keeps a group folder a remaining plugin of the mod still uses); before, the output stayed, which left `output/thelostspiresv14` behind.

## <a id="convert"></a>Step 3, Convert

With nothing running the page says so and offers "Choose a game", above the log of the last run.

One lane per step per `convert.py`; a lane starts when `convert.py` prints that step's banner
(`core/phase_info.PHASE_INFO`, shared with `convert.py`, so a renamed banner cannot desynchronize them)
and ends at the next. Inside a lane, each sub-step starts at its own log line (`eta.SUBSTEPS`, [below](#run-estimates)),
and a plugin's `[<plugin>] ` line moves a multi-plugin lane to that plugin's first sub-step, closing any it skipped.
The running lane reads "Running · <sub-step>" under its name and in its bar (with the plugin when the lane has
several, and the sub-step's `done/total` count when it prints one); the selected lane's card lists every
sub-step with its time, the running one as "time so far of ~estimate"; the rows scroll when they outgrow
the card, and skipped (up-to-date) lanes are 32 px tall instead of 46 so the card and the log keep room.
The timeline is as tall as its lanes while they fit; past that the lanes scroll under the fixed axis header, and
the card and log keep at least 240 px. Before, 20 lanes ran off the window and took the log with them.

**Bars.** The running bar has diagonal stripes that move two pixels each redraw (`STRIPE_STEP`, four times a
second with `PAINT_EVERY`), drawn as one `Path` per stripe: no animation timer, so the window repaints no more
often than before. A queued bar is an outline with faint, still stripes; a finished one is solid. Bar text is
shown whole, else its short form ("Running", "Queued"), else not at all: each is measured by a hidden `Text`,
never elided to "Qu…". The red now label sits right of the now line (left near the axis's end), and a tick label
it would cover is hidden. The now line is drawn per lane, through the header and the lanes with bars only, so it
never crosses a skipped lane's text. That text is "Up to date, skipped", or "Not selected, still owed" when the
ticked plugins still owe a step the user unticked in Advanced (`SKIP_TEXT`); it used to read "Up to date" for
both, so an owed step looked done on this page while Advanced listed it as owed.

**The log** keeps the last 500 lines on screen (`LOG_SHOWN`), each colored by its `runner.classify` tag (error,
warning, success, heading, command) and each a read-only `TextInput`, so a line can be selected and copied;
**Copy** puts every line on screen on the clipboard (a hidden text field selects all and copies, the only
clipboard route Slint's Python API has). Slint 1.19's `StyledText` can color text (`<font color>`) but cannot be
selected, and a `TextEdit` selects but has one color, so neither does both. The rows sit in a `ListView`, which
lays out only the visible rows; new lines are appended to one `ListModel` and the oldest deleted, so an update
costs only the rows that changed. It follows the end while the reader is at the end; scrolled up, new lines wait
(`Ui.log-follow`) and arrive when the view is back at its end (`Ui.log-caught-up`). Measured with a 5 ms
heartbeat timer on the hidden desktop (`temp/profile/log_redraw.py`; 500 lines, 25 more every 250 ms, the bars
redrawn): the rows keep the UI thread busy 3.1% (12 ms a redraw), the earlier single `TextEdit`, which lays the
whole text out again on each update, 9.3% (20 ms; 75 ms at 2,000 lines and 150 ms at 4,000, which is why the
log is capped). "Full log" opens every line. The full run log is written as before (`core_run_log.md`). Cancel
stops the running command (`process_job.run_process`'s cancel event); the commands after it are skipped.

### <a id="run-estimates"></a>How long a run will take

**Code:** `core/gui/eta.py` (content, drivers, sub-steps, this computer), `core/gui/eta_fit.py` (the fitted
model, written by `temp/profile/substep_fit.py`), `core/gui/run_view.py` (lanes, live adjustment).

Lanes used to show the time the same step last took for the same plugin set, or 60 seconds when it had
never run. The next model fitted each whole step (`a + b*x` single-core plus `c + d*x` multi-core per format)
and missed wherever one sub-step dominated: Morrowind.esm's Export (267 s) was mostly the Morroblivion
hybrid's ground repaint (146 s) and asset copy (91 s), so TR_Mainland's and Grass_Aes's exports were predicted
at 13 minutes each (they took 160 s and 236 s) and Sky_Main + Sky_Main_Grass at 3:08 (80 s). Each step is now
a list of sub-steps, each timed from its own driver.

**What a plugin holds** is read before anything runs: its records' bytes by type (TES3 record headers;
TES4/FNV top-level group sizes), counts of LAND, HAIR and WEAP, Morrowind's voiced lines (INFO with SNAM),
worn models (ARMO/CLOT with body parts, INDX), its exterior references by base object (a regex over the
exterior CELL bodies), its grass statics (STAT whose model is under `grass\`, as
`morrowind_grass.is_grass_model` decides), and its assets by kind from its archives' file tables (plus an added
mod's loose tree). A reference to its own or any master's grass static is a groundcover placement. Grass_Aes's
2.7 million references take 0.47 s; the masters are read once and cached by file time.

**The sub-steps** (`eta.SUBSTEPS`) and their drivers. A sub-step starts at the first line matching its marker
(the first at the step's own start); the fit cuts every profiled log at the same markers, so the model and the
lanes cannot disagree about where one ends.

| Step | Sub-step | Starts at | Driver |
|---|---|---|---|
| Export | Exporting records | step start | records MB, masters' MB, groundcover placements and exterior cells under grass |
| | Matching Morroblivion models | `Creatures: N of` / `Hybrid: matching Morroblivion` | hybrid; a vanilla master's LANDs (it alone is repainted); non-grass exterior references |
| | Copying Morroblivion assets | `Morroblivion ground:` | hybrid; a vanilla master's MB; a non-vanilla plugin shipping textures |
| | Writing records | `Morroblivion (hybrid):` / `Text code page:` | records MB |
| Extract | Unpacking archives | step start | archive MB and files (warm: cached) |
| Meshes | Assembling Morrowind armor | step start | worn models |
| | Planning | `Wearable variant plan:` | NIFs, records MB |
| | Converting NIFs | `Found N NIF files` | NIFs, NIF MB (its `n/N` lines give progress) |
| | Hair and grass | `Results: N converted` | HAIR records |
| | Copying textures | `Copy Textures to Output` | DDS files, a vanilla master's MB |
| | Checking textures | `Textures: N files` | DDS files, a vanilla master's MB |
| | Book icons | `Generating book inventory-art meshes` | constant |
| SpeedTrees | Converting SpeedTrees | step start | SPT files |
| Creatures | Splitting creatures | step start | animations; Morrowind: own creature models (warm: cached) |
| | Converting creatures | `Converting N creatures` | animations, animation MB; at least 6.5 s per MB of the largest folder; Morrowind: own creature models, plus a constant when there are any |
| | Gun animations | `Retargeting N … gun clips` | WEAP records (New Vegas) |
| Import | Loading masters | step start | masters' MB |
| | Reading the export | `Reading exports from:` | records MB, masters' MB |
| | Converting records | `Converting records...` | records MB |
| | Generating navmeshes | `Generating N navmeshes` | indoor pathgrids, exterior cells (warm: navmesh cache) |
| | Writing the plugin | `Phase: navmesh generation` / `Converting N LAND` | records MB |
| | Morroblivion companion | `… Morroblivion Hybrid.esp] Importing` | hybrid; the plugin's and masters' MB |
| | Painting face skins | `Painting N face skins` | the skins that many NPCs wear (Oblivion and Fallout) |
| | Baking faces | `Baking N faces` | NPC records (their `n/N` lines give progress) |
| Sounds | Voices | step start | voice files (Morrowind: voiced lines) (warm: cached) |
| | Sounds | `[Non-voice sounds]` | sound files |
| | Music | `Converting music to xWMA` | music files |
| Scripts | Translating scripts | step start | SCPT MB |
| | Compiling | `Compiling N Papyrus scripts` | SCPT MB |

The Morroblivion sub-steps apply only when `morrowindSource` is `hybrid`, to every Morrowind-format plugin.
Only a vanilla master (Morrowind, Tribunal, Bloodmoon) is repainted (`match_ground` takes
Morroblivion's lands only for one), which is why Morrowind's matching took 146 s and TR_Mainland's, with no
lands repainted, 57 s (its 425,000 references). The one marker added for this is the export's `Hybrid:
matching Morroblivion models and ground...` line, printed before `apply_hybrid`, so a plugin without creatures
(no `Creatures:` line) still shows the sub-step. What the logs showed against the brief's guesses: the texture
copy follows files, not bytes (Tamriel_Data's 4 GB of HD textures copied in 15 s, 1.0-1.6 ms per file across
all four plugins), and the "silent pre-pass" before Tamriel_Data's NIF batch is the Morrowind armor assembly,
200 s single-core for 1,732 worn meshes.

<a id="faces-and-redguard"></a>**Faces and Redguard** (2026-12-26). Import bakes every NPC's face after the plugin is
written, 80-205 s that printed nothing and that no sub-step timed, so "Writing the plugin" stood at 3 to 10 times its
estimate. It is two sub-steps now, each printing its count. Redguard has no plugin file to measure, so it had no
estimate at all: seven steps of 1:00, "about 6:54 left" for any selection. There is one Redguard, so its entries
(format `redguard`) are plain medians of logged runs.

<a id="no-made-up-time"></a>**Every lane has a time of its own** (2026-12-26). A lane nobody could time counted as 60
seconds: every shared mod but Create LOD, every download, all of Redguard, and every lane of a run in which one plugin
could not be read. Hiding the time instead was no better: Masters takes 0.2 s, had no time, and so blanked the time left
of a whole shared-mods run. There is no default any more; `test_everything_the_convert_page_can_run_has_a_time` walks
what the page can run:

- The other load-order actions and the journal are timed by their last run on this PC, before that by `ACTION_SECONDS`.
- Morroblivion's patch and its export for hybrid mode run convert.py, so they show its steps, timed like any plugin's.
- A step with nothing of its kind in the plugin, or whose plugin cannot be opened, takes `IDLE_SECONDS`.
- Create LOD takes its worldspaces and plugins from the page, which has them; working them out again cost 2-5 s in
  which the lane had no time.
- <a id="download-times"></a>A download takes its size over this connection's learned speed (`download_seconds`, 10 MB a
  second until one has run), then its own `done/total MB` lines. The import's navmesh cache is one:
  `navmesh_cache.upcoming_download` says beforehand whether it comes and whether it is this code's. Before, a first
  Oblivion import was timed as building every navmesh and the 572 MB were not mentioned.
- <a id="release-list"></a>That answer needs GitHub's release list, which allows 60 anonymous requests an hour, and every
  import without a cache of its own asked for it: 60 mods in an hour, and Oblivion's cache was refused.
  `release_assets.recent_json` keeps the list for an hour, and uses the old one when GitHub refuses.
- The bar at the top is the elapsed share of the whole run, not the share of finished steps (0 of 7 for the first
  quarter hour of a conversion). It never moves back.
- <a id="queue-wait"></a>While another conversion holds the build queue, the page says so, and how long the run takes once
  it starts. The wait delays the running
  lane instead of counting as its work: 72 logged runs had waited, and each taught its step that wait as its speed.

<a id="ended-lanes"></a>**How a lane ends.** `Lane.halt`: after a failure or Cancel the running step reads "Stopped" with
its time and the later ones "Not started"; all of them used to go back to "Queued".

<a id="learned-times"></a>**What a PC learns** (`logs/step_speed.json`). Each finished sub-step of 3 s or more moves the
shared correction `step/sub-step` halfway to what it took, and sets the plugin's own, `plugin|step/sub-step`: the first
run whole, later ones halfway. A plugin's own wins. Before, only the shared one existed, so a plugin the model misjudges
skewed all others: Planning stood at 8.5 times and armor assembly at 9.4 for everyone. The shared one is held within 2.5
times either way, which covers a PC's speed beyond the benchmark; a plugin's own within 10. A sub-step that ran from its
cache is learned apart (`(cached)`), as the plan had it: asked after the run, a cold run had just filled its cache and
taught the cached time. Sounds count as cached only while the voice lines' version holds (`voices_current`): Redguard's
8,239 lines made again took 53-58 s against 5 s estimated. Older files hold only shared corrections and still count.

<a id="morrowind-creature-driver"></a>**Morrowind creatures follow models, not `.kf` files.** A Morrowind plugin
splits one project per CREA model its own assets ship (the export's `MorrowindModel`), however many `.kf` files
carry it: Morrowind.esm ships 97, one per creature with every group inside; Tamriel_Data ships 7,702 (697 MB),
one per clip. Fitted on files, Tamriel_Data's 317 creatures were predicted at 1,413 s split + 2,025 s convert
(times the learned factor, 1:11:43 on screen) and took 61 + 123 s. `content` counts the plugin's CREA models
found in its own archive or loose tree (Morrowind 51, Tamriel_Data 317, both what the export splits; Bloodmoon 24
of 26 and Tribunal 14 of 25, whose extracted tree holds more). The convert constant applies only when there is
one, since a plugin without creatures runs the step in 0.1 s. Reference-machine fit against actual: convert
Morrowind 29.0 s (26.3 cold, 27.9 warm; files gave 32.8), Tribunal 16.3 (18.0), Bloodmoon 19.7 (17.2),
Tamriel_Data 120 (123); cold split Morrowind 23.3 (19.9; files gave 23.4). The fit takes only the convert
sub-step from the user's Tamriel_Data run (`ONLY`): its split re-split 32 creatures and kept 286, neither cold
nor warm. Only these three model entries were refitted; the fit script no longer reproduces the others exactly.

**Fitting.** Each sub-step is fitted by non-negative least squares over its drivers (`"one"` is a constant),
weighted by `1/sqrt(seconds)`, per format from that format's plugins when two or more ran it, else pooled with
Oblivion and New Vegas. Data: the profiled runs (Morrowind, Tribunal, Knights, Nehrim, FalloutNV, cold and
warm; Tribunal at 29 workers; the Bloodmoon, ElsweyrAnequina and Anchorage validation runs, whose imports count
as cold) and the user's run log of Tamriel_Data's meshes, Sky_Main, Sky_Main_Grass, TR_Mainland and Grass_Aes
(its cancelled import and Anchorage's failed one left out). Sky_Main_Grass and Grass_Aes were logged before
the matching marker existed and place no creatures, so the matching fit's share of their export is moved out of
'Exporting records' (17.5 s each). Each sub-step's busy-core histogram comes from the
longest profiled run of it.

**Checked**, at the reference (29 workers): mean |error| over the 58 steps of 10 s or more is 12% in sample and
59% leave-one-plugin-out (each plugin predicted by a fit that never saw it); per step held out: export 13%,
meshes 43%, sounds 45%, scripts 52%, creatures 59%, import 119% (Nehrim's warm navmeshes predicted from
Knights alone). With two to four plugins per format, a held-out plugin is usually an extrapolation, so the
held-out numbers are the honest floor of what an unseen mod gets before the live adjustment. The user's run, in
sample (held out): Tamriel_Data meshes 896 s actual, 831 (963); Sky_Main export 45, 45 (46); Sky_Main_Grass
export 35, 37 (38); TR_Mainland export 160, 144 (102); Grass_Aes export 236, 240 (184: the only other grass
plugin is 19 times smaller); Sky_Main import 185, 104 (87). Known misses: Sky_Main's import re-read Tamriel_Data's
meshes just rebuilt in the same run (88 s against 31) and its companion loads 141 MB of masters (30 s against
14); Tamriel_Data's armor assembly runs 0.12 s per worn mesh against Morrowind's 0.05 (fitted 122 s, actual 201).

**This computer.** Single-core time scales by `bench_seconds` (a fixed text/dict/float loop, best of
three) over the profiling machine's. Multi-core time is rescaled from each sub-step's busy-core histogram:
a quarter second that kept `c` cores busy takes `max(1, τ(c) / T)` as long on a machine whose `workers`
deliver throughput `T = min(w, physical) + 0.5 * extra threads`. Fitted on Tribunal's meshes and creatures at
4, 8, 12, 16, 22 and 29 workers, predicted from the 29-worker trace alone: mean error 4.4% (hyperthread gain
0.3: 5.1%, 0.75: 4.5%, 1.0: 7.3%).

**Live.** A running lane ends at what it has run, plus what its sub-step still needs, plus its later
sub-steps' estimates. What the sub-step needs comes from its `done/total` lines once 2% is done, else its
estimate; past either it is still running, so the bar ends at least 5 s or a tenth of the time it has run
after now (`OVERRUN_MIN`, `OVERRUN_SHARE`), never at now. Queued lanes start at the running one's projected
end. Every estimate is scaled by this run's actual / estimated over its finished sub-steps of 3 s or more,
starting from 30 s of on-time evidence (`SPEED_PRIOR`) and kept within 4×: without both, the walk's Tribunal
run had a 0.3 s split that took 1 s stretch a 12 s Creatures bar to 40 s. Each finished sub-step of 3 s or more moves this computer's learned factor for that sub-step
(`logs/step_speed.json`, keyed `step/sub-step`) halfway toward its own ratio. The Choose screen's total is
`eta.plugin_estimate`, the same sub-steps summed.

<a id="pack-estimate"></a>**The pack** is no step of its own: it ends a command, so its time is a "Packing BSAs"
sub-step per plugin on the command's last lane (`run_view.pack_plan`), learned under `pack/Packing BSAs`. Its
model is 2.0 s plus 0.09 ms per source asset file, set by eye on 19 logged runs at 29 workers, pack plus deleting
the loose copies: Oblivion 10.5-24.7 s (model 14.9), FalloutNV 9.8-17.5 (15.2), Fallout3 8.9-9.3 (12.7),
Nehrim 5.2-6.2 (6.2), Morrowind 6.0 (3.0), Bloodmoon 2.7 (2.1), Tribunal 1.9 (2.1). A cold pack of a large game, with
nothing to reuse, takes longer than the model says.

**Profiles.** `tools/validate/profile_convert.py` ran every step cold (export/ and output/ moved aside, no cache
download) and warm (immediately again) with TESRACT.exe on a Ryzen 9 7950X3D (16 cores, 32 threads, 31 GB) at
29 workers, while another session kept 5-10 cores busy. Totals, cold / warm: Morrowind 818 / 565 s, Tribunal
161 / 122 s, Knights 131 / 82 s, Nehrim 1317 / 1054 s, FalloutNV 1709 / 988 s. Warm only helps extraction, the
creature split, the navmesh cache (Morrowind 175 -> 38 s, Nehrim 209 -> 55 s) and voices (FalloutNV 840 ->
156 s). Import loads the masters' export first: Knights' import holds 11 GB in one process for Oblivion.esm.

#### <a id="lod-estimate"></a>Create LOD's estimate

A load-order action had no model and was drawn as a flat minute, which Create LOD overran by tens of minutes.
Every run asks for its estimates where it begins (`RunView._begin`): when only `start_conversion` asked, the
shared-mods run never did, so the flat minute stayed (Fallout 3's Wasteland read 1 minute and took 5m15s).
Every estimated lane teaches its correction, so Create LOD's runs train `create_lod/Creating LOD`.

Its time follows the references it bakes. `eta.lod_plan` counts the exterior references of the chosen worldspaces
(the `refs:<EditorID>` records entries; a Morrowind plugin has one worldspace, its `refs` less its grass) in
every plugin it reads land from (`runner.lod_sources`: each chosen worldspace's owner and every selected plugin
adding to one), at `LOD_SECONDS` plus `LOD_SECONDS_PER_REF` each, scaled by this machine's benchmark. Fitted to
seven runs at 29 workers (non-negative least squares on relative error, which put nothing on cells):

| Run | References | Cells | Actual | Model | By cells alone |
|---|---|---|---|---|---|
| Morrowind + Tribunal | 143,148 | 5,688 | 150 s | 181 s | 82 s |
| WrldArktwend | 116,950 | 5,332 | 231 s | 156 s | 77 s |
| Morrowind to TR_Mainland | 581,992 | 16,668 | 622 s | 602 s | 241 s |
| the same, hybrid | 581,992 | 16,668 | 679 s | 602 s | 241 s |
| the same with Sky_Main | 657,214 | 17,844 | 740 s | 674 s | 258 s |
| Fallout 3 Wasteland | 307,239 | 38,464 | 315 s | 338 s | 557 s |
| Oblivion.esm, 18 worldspaces | 706,146 | 33,639 | 658 s | 721 s | 487 s |

Cells were the driver before, at 658 s / 33,639 cells, which made Wasteland 752 s: most of its cells are empty
wilderness. Counting only the owners' land was tried too: it misses TR_Mainland, most of WrldMorrowind.

### <a id="disk-space"></a>Disk space

Convert asks first when the drive may be too small (`core/gui/disk.py`): 20 GB for a whole game not converted
yet, 3 GB for anything else. Measured 2026-12-26, output + export: Oblivion 12.5 + 3.6 GB, Nehrim 10.2 + 1.1,
New Vegas 8.9 + 1.0, Fallout 3 6.6 + 1.0. A run that fails with under 0.5 GB free ends its error summary with
"The disk is full", because the errors themselves name whichever file happened to be written then.

### <a id="path-room"></a>A folder too deep for Windows

Windows allows 259 characters for a full path unless a registry switch (`LongPathsEnabled`) is on; it ships off, and
it is on where this was developed, so nobody saw what happens. In a 170-character folder with the limit on, a mesh
extracted from an archive could not be opened again: one `[RD]` line, "Meshes complete", and the mesh missing from the
game. Longest path below TESRACT's folder, 2026-12-26: Better Cities 222, the Morroblivion patch 215, Unique
Landscapes 203, Oblivion and Nehrim 165, New Vegas 152, Redguard 129.

`core/gui/path_room.py` asks Windows whether this process is limited (`RtlAreLongPathsEnabled`) and, if it is, whether
the ticked plugins' paths fit: exact for the export (the names in the archives), an upper bound for the output (as if
every mesh had an animation and every plugin a creature). It covers the longest path each of the 21
plugins converted here really wrote, by 0 to 83 characters. Convert then says how many characters too many there are and what to do. The setup
`deep_folder` runs on a copy of Python without the `longPathAware` line in its manifest, which Windows holds to the
limit whatever the switch says.

### <a id="walk-settings"></a>The window walk borrows the settings

`gui_walk` runs the window on this checkout with fake mod manager folders in `conversion_config.json`. It put the real
settings back in a `finally`, which a killed process never reaches: on 2026-12-26 a time limit ended a walk at step 137,
the next walk took the fakes for the user's settings, and for 1 h 40 min mods installed into the fake folder, while the
walk's "Use Vanilla" answer made a Redguard build delete the visual overhaul. The real file now waits in
`conversion_config.walk_saved.json`; a guard process of its own puts it back when the walk ends in any way, and every
walk starts by doing the same.

The conversion records are a copy too: the app under walk is started with `version.STATE_FILE` pointing at one
(`gui_walk.app_command`), so real conversions running meanwhile keep writing theirs. On 2026-12-28 a walk on the real
records answered "Redguard Remastered", which dropped Redguard's Meshes record. `--exe` and `--runs` use the real ones.
`--unanswered` starts with no first-time question answered.

The guard starts with `CREATE_NO_WINDOW`, never `DETACHED_PROCESS`: the venv's `python.exe` is a stub that starts the
real one, and from a parent with no console Windows gives that child a visible terminal. Every walk opened one until
2026-12-28.

### <a id="close-while-running"></a>Closing the window during a run

The close button, Alt+F4 and the taskbar all send `WM_CLOSE`. While a run is going, `native.DropTarget` (which
already sees the window's messages) holds it back and the window asks "Stop the conversion?". "Stop and close"
ends the event loop; the job object then kills convert.py and its workers. Setup: `close_while_running`.

## <a id="quiet-tasks"></a>Jobs that are not a conversion

Clearing a plugin's output, installing, uninstalling and adding a mod run beside the pages (`core/gui/tasks.py`):
they never take over the Convert page. Progress shows in the status bar and a toast, and a failure shows in a
dialog. Each job writes its own run log (`logs/run-<time>-global.log`), like a conversion: before 0.694 an
install left no log, so a failed install was known only by its last line. A job asked for while a conversion or another job runs waits its turn, says so, and starts when that one
ends.

A job is `RunView.start_task(title, fn, done)`; only a download the user watches (updating TESRACT, getting
xWMAEncode.exe) and the quest journal patch, which belongs to a load-order run, pass `foreground=True` and take
the Convert page as a run. A conversion asked for while a job runs says "Wait for ..." and does not start. A run
that ends, finished or cancelled, also sets the Steps choice back to automatic: the next plan comes from the
plugins' on-disk state, so steps that finished are no longer ticked. Pack Mod Zip is not a Convert step any more:
zips are made by Install & play's Manual install (`convert.py --pack-zip-only` stays for the command line). Pack
BSAs is not one either: every run that writes archived output packs ([archive-only
output](asset_convert_bsa.md#archive-only-output)), so as a step it only made plugins read out of date for a pack
that the next run does anyway. `convert.py --pack-only` stays.

## <a id="idle-steps"></a>Steps with nothing to do

`games.idle_steps` removes a step from a plugin's steps when the plugin holds nothing it works on. It reads
headers only: each top group's label (Oblivion, New Vegas; an empty group counts as absent) or each record's
type (Morrowind), and the folder names of the plugin's archives (`bsa_extract.read_bsa_folders`, which skips
every file record) or an added mod's top asset folders. SpeedTrees needs a TREE group or a `trees\` folder;
Creatures needs CREA, a `meshes\creatures\` folder, or FNV WEAP (whose gun clips it retargets); Sounds needs
SOUN, DIAL, INFO or MUSC, or a `sound\` or `music\` folder. A plugin whose file cannot be read keeps every step.
Measured: 1 ms (Tamriel.esp, none of the three) to 64 ms (Morrowind.esm, the record walk).

Such a step never runs, so it never gets a record. `games._row` therefore reads the idle steps of an out-of-date
plugin that owes nothing but idle-able ones (`IDLE_ABLE`); before, it stayed "Out of date" for good while the page
said "Nothing to do". A plugin whose output folder is gone reads "Not converted", whatever its records say.

Otherwise it runs only for ticked plugins, on the worker that also computes the time estimate (`games.read_idle`, called
from `ChooseView._estimate`), and the go bar repaints when it returns. Nothing reads it at startup, because
nothing on screen shows a plugin's steps until it is ticked: reading `eta.content` for all 233 plugins of six
games in the startup rows took 19.4 of the 19.5 s the rows took, past the splash's wait, so the window opened
empty.

## <a id="load-order"></a>Step 4, Shared mods

The mods built once for every converted game: SKSE runtime, body slot patch, start mod,
distant LOD, and, as an extra, Oblivion's message boxes and cursor. One the user unticked shows no status, whether it is
built or not. Each is up to date while its stamp
(`runner.global_is_current`) matches what it was built from. "Build ready" builds every included mod
that is out of date, one after another.

Stamps live only in memory, and a mod whose folder exists adopts the stamp it finds on launch. So a mod
whose inputs can change between launches has to be read back off disk instead (`runner._READ_BACK`).
The SKSE runtime compares every built DLL and ini in
`tes_runtime/dist` against its packaged copy by size and mtime (packaging uses `copy2`;
`runtime_files.packaged_state`). It also checks that the Morrowind menus are present when a Morrowind
install is registered. The runtime used to stamp only `TESRuntime.dll`, and its folder adopted that stamp,
so a rebuilt `MorrowindRuntime.dll` read as up to date and left no way to repackage it.

<a id="advanced"></a>**Advanced** has four tabs: Steps, Meshes, Masters, and TESRACT for the program's own settings
(the update check at startup, downloading finished navmeshes, CPU processes, run logs, its folders), until 2026-12-28 split between "Navmesh" and
"Performance".

<a id="masters"></a>**Masters** are not a shared mod: Import flags the plugins that need it
([rule](tes5_import_override.md#automatic-flag)). Advanced > Masters lists the converted plugins that are no master in
their own game (`loadorder.MasterPick`). A tick writes the flag at once, with the masters the plugin rests on; an untick
clears it, with everything resting on it; both are kept in `masterPlugins` and `neverMasterPlugins`, which every later
import follows. "Back to automatic" on that tab forgets both and flags what needs it.

#### <a id="distant-lod-worldspaces"></a>Distant LOD: which worldspaces build

The Distant LOD item lists every worldspace the chosen plugins offer, each with a tick box, and builds only
the ticked ones (`create_lod.py --worldspaces`). The ticks start on the worldspaces whose LOD is out of date;
a tick the user changes holds until the next run ends. Out of date comes from the LOD mod's own bake record
(`asset_convert/lod/bake_record.py`, `.lod_bake_record.json`, never installed): `create_lod.py` forgets a
worldspace before baking it and, after a clean bake, records the start time, the run's plugin order and the
plugins the bake read (the owner and its overlays). A worldspace reads out of date when it was never baked,
its bake failed, a plugin the bake read is no longer chosen, or the plugins that ship LOD for it
(`loadorder.world_rows`) changed set or order or have a converted ESM newer than the bake. A LOD mod an
older build baked has no record; `bake_record.bake_of` dates each of its worldspaces by its
`meshes/terrain/<worldspace>` folder (every bake deletes and rewrites the tiles there), so updating the
converter doesn't tick every worldspace at once. The
plugin order the dialog confirms is put masters-first, as `create_lod.py` applies it, so a dependent the
user dragged above its master can't leave its worldspace reading out of date forever.

LOD built from a plugin that is itself out of date bakes the old version. That used to be a warning strip
under the list with "Update them" and "Build anyway" buttons, which read as two notices. Now Build asks only
when a ticked worldspace has such a plugin, in a dialog: Cancel, "Update them first" (ticks those plugins on
Choose) or "Build anyway". The row's pill names the count of out-of-date plugins.

"Order & detail" keeps what is rarely touched: the detail preset, the plugins (untick, reorder) and Force
(offer worldspaces with no shipped LOD). Done saves the whole plugin order, the plugins the user unticked and
Force (`lodChoice` in the config, `Session.save_lod_choice`), so they hold across launches. Saving only the
ticked plugins lost an untick at once: a plugin missing from that list read as newly converted and came
back ticked, at the bottom. A plugin converted later is still added ticked; one greyed out because its
master is off comes back with the master. Each read of the Shared mods screen rebuilds the plugin list
Create LOD gets (`Selection.lod_plugins`) from the saved choice.

The LOD dialog's Reset rescans on a worker (seconds in the compiled app) and then only repaints the
dialog if it is still open (`_reset_read`). It used to reopen it: Reset followed by Done brought the
dialog back over the screen a few seconds later, where it swallowed the next clicks (the walk caught
it in the compiled build only, where the rescan is slow enough to lose the race).

<a id="lod-follows-the-morrowind-mode"></a>**The Morrowind mode ticks its own plugins.** Morrowind.esm's
converted worldspace and Morroblivion's are both named `WrldMorrowind`, and Create LOD merges worldspaces
by name with the later plugin winning, so with both converted a default bake took `Morrowind_ob.esm`'s
references (plugin 22 of 34 against Morrowind.esm's 1). Morrowind.esm's large statics, flagged Has
Distant LOD, then got none and vanished past the loaded cells while their small windows and doors (no LOD
flag) stayed; a user's report. `morrowind.mode_loads` therefore loads Morroblivion's plugins and the patch
only in Morroblivion mode, and Morrowind, Tribunal and Bloodmoon only outside it. The LOD dialog ticks those
plugins from the saved mode whatever was saved (`loadorder.mode_lod_off`, `mode_decides`; other plugins keep
the user's ticks), and with no confirmed choice Create LOD gets `default_lod_plugins`, every converted plugin
the mode loads, instead of no `--plugins` (which read every converted plugin). No mode chosen yet decides
nothing.

Reopening the dialog seeds it from the last confirmed choice, as the old Tk panel did. Arktwend's
`WrldArktwend` needs no Force ([always LOD](asset_convert_terrain.md#morrowind-format-worldspaces)).

## <a id="mod-managers"></a>Step 5, Install & play: mod managers

The page lists every converted mod, each with a tick box (`install_mods.list_mods`): every folder in `output/`
that holds a plugin at its root (a game, an added mod, a mod group such as Tamriel Rebuilt, the start mod),
plus the folders the Load order actions write, which have no plugin at their root and are known by name
(`install_mods.ROLES`: `TESRuntime`, `CreatureRuntime`, `HavokWorldSize`, `AutoConvertLOD`, `Oblivion UI`,
`Body Slots Patch`). The folders `Finished Mods` and the merged-sibling-LOD
folder are not mods. Order: the runtime first, the rest by name, LOD last. Rows that need work (new,
changed, no zip, old zip) start ticked.

Every mod is a folder. The runtime DLLs (`package_runtime_dll.py`), the Oblivion UI (`convert_ui.py`), the
body patch (`convert.py --modify-body-meshes`) and the journal patch (`journal.build_journal_mod`) used to be
built only as zips in `Finished Mods`, which MO2 and Vortex installs then had to extract. They now write the
same file tree as a folder through `output_layout.write_mod_folder` (built under `<name>.part` and swapped in;
the zip an older build left in `Finished Mods` is deleted, so it never sits there out of date). The start mod
was already a folder and no longer zips itself, and the Distant LOD item runs only Create LOD (Pack LOD stays
a Build-menu action). An end user upgrading from a zip-only build sees those mods as not built on Load order
until they are built again; the old installs still uninstall, since that reads only the marker.

**Skyrim or Enderal** (`core/gui/destinations.py`): with Enderal Special Edition installed, a switch above picks the game to
install into; each has its own manager folders. Choose's [Where will you play it?](#play-in) picks the side and the
ticks. See [enderal.md](enderal.md#install).

**Which MO2 instance** (`core/mo2.py`): the folder the user picked when it holds a ModOrganizer.ini; otherwise the
portable instance beside the registered program and those in `%LOCALAPPDATA%/ModOrganizer`, Skyrim Special Edition's
first, then the one MO2 last opened. The ini holds Qt escapes (`@ByteArray(...)`, `\\`, `\xNN`), undone by
`user_files.qt_value`.

**The load order with MO2** (`core/load_order.py`): the game's own Data folder and plugins.txt hold none of an MO2
user's mods, so the body patch listed Skyrim's plugins only, the journal patch patched vanilla's journal instead of
SkyUI's, and LOD ignored the user's order. `plugins_txt` reads the profile's list, and `data_folders` gives Overwrite
and the switched-on mods over Data when MO2 runs that same game (its `gamePath`). A user who installs with Vortex or
by hand keeps the game's own. Plugin lists too long for a Windows command line go through a file
(`python_cmd.names_args`).

Three ways, saved as `modManager` (a saved `vortex_downloads` falls back to Mod Organizer 2):

| Way | What it does |
|---|---|
| Mod Organizer 2 | Hardlinks each ticked mod's files from `output/` into the instance's mods folder, lists every mod of ours (not only the ticked ones, so a later partial install keeps LOD on top) at the top of the profile's `modlist.txt` in install order (the last wins), and their plugins, masters first, in `plugins.txt` and `loadorder.txt`. Only the mods just installed and their plugins are switched on; the rest keep whatever the user set in MO2 (before 0.694 every mod of ours was re-enabled on each install). MO2 must be closed: it rewrites those files when it exits. "Play through MO2" starts `moshortcut://<instance>:SKSE`. |
| Vortex | Hardlinks into Vortex's staging folder for Skyrim SE, then registers each mod Vortex does not list yet in Vortex's state with its own command line (see [vortex-staging](#vortex-staging)). Only that registration needs Vortex closed: an update to a mod it already lists installs with it open, and Vortex deploys it. |
| Manual install | Makes zips in `Finished Mods` for the ticked mods whose zip is missing, older than their newest file, or lists different files than the folder (the converter's pack-zip leaves loose meshes out, so its zips read as old). Every mod, the load-order ones included, is zipped from its folder the same way. |

No zip is made for MO2 or Vortex. Each file is hardlinked (`os.link`); when the target is on another
drive (`install.same_volume`, the volume id of the nearest existing folder) or a link fails, the files are
copied one by one and the log says so. What leaves the output folder are the mod's files without the
converter's own files an older build left there (`.manifest.json`, `.liptext.txt`, `.voicemap.txt`,
`.voicecopies.txt`, `music_tracks.json`, the packer's records; current builds keep them in the
[ledger](../plans/source_view.md#ledger)) and the developer's `TESGameSelect_NoNehrimStart.esp`.

The page does not move when the way changes: the switch row holds only the label, the switch and the
manager's own button (Play through MO2 / Open Vortex), and the switch's segments keep one width whichever
is chosen. The second row of the same box is always there, one line high: the folder this way installs
into (MO2's mods folder, Vortex's staging folder, `Finished Mods`), elided, a muted detail (MO2's profile,
"hardlinked, same drive" or "copied: the output folder is on another drive"; for Manual install which
mods get zipped), and one button opening that folder (Open mods folder, Open staging folder, Open Finished
Mods). Select all and Select none sit left of the main button, which is right-aligned, so a longer label
moves nothing else. The walk checks this (`install switch stays put`).

`tesract-<mod>.json` in each installed mod (named per mod, because Vortex deploys it into Data and one shared name made every mod conflict) lists exactly the files placed, the source's stamp (file count, total
size, newest time) and the mode. Reinstalling after a reconversion links new files, relinks rewritten
ones, deletes the files the output no longer has and the folders they emptied; a mod reads "Update" while
the stamp differs. A marker from an older TESRACT has no file list: that mod was an extracted copy and its
folder is removed whole.

Uninstalling is per mod, like Choose's Clear: each installed row (Installed or Update) has a trash button
labelled Uninstall, which asks first. It deletes only the files the marker lists (a hardlink removed
leaves the output file alone; a file the user added to the mod folder stays, and so does its folder). A
listed path that would leave the mod folder is refused.

- MO2 (`install.mo2_uninstall(mo2, names)`): the mod folder's listed files, then that mod's line in
  `modlist.txt` and its plugins' lines in `plugins.txt` and `loadorder.txt`, nothing else. MO2's virtual
  file system deploys nothing into the game's Data folder (it overlays the mods folder only while a program
  runs through it), so with MO2 closed this is the whole uninstall, deployed or not.
- Vortex: when the staging folder is Vortex's own, `install.vortex_uninstall` first takes the mod's deployed
  files out of the game's Data folder ([vortex-deployed-uninstall](#vortex-deployed-uninstall)), then removes
  the staging files and unregisters the mod. A folder picked in Dependencies that Vortex does not use only loses the
  files.

MO2 is found from the folder saved in Dependencies, else beside the `nxm:` handler MO2 registers, with the
instance in its own folder (portable) or `%LOCALAPPDATA%\ModOrganizer\<instance>` whose `gameName` is
Skyrim Special Edition.

## <a id="install-summaries"></a>The Install list's saved file summaries

Each Install & play row needs its mod's file count, size and fingerprint (`install_mods.summarize`) to say
"installed" or "update". Walking every file of every mod took 5 s at startup on the developer's machine
(Oblivion, Tamriel Data and Morrowind_ob hold over 100,000 loose files each; LOD stays loose by design), so
`install_mods.summary` saves the result in the mod folder (`output_layout.SUMMARY_NAME`, never installed)
and reads that back: 0.08 s for 29 mods. Whatever changes a folder drops its summary
(`output_layout.forget_summary`): `convert.py` for every plugin it runs, at the start and again at the end
(so a list read mid-run is not kept), and the shared Morroblivion Hybrid Assets folder too when a hybrid
plugin is in the run (a hybrid plugin converts what it borrows into that folder; without this, converting
Arktwend left the shared mod's summary a day old and it read "Update" against a newer install);
`create_lod.py` for the LOD folder; Masters (`make_master.set_flag`, Import and Advanced)
for the folder of each plugin whose ESM flag it changes. That last one was missing: Masters writes the flag
into the plugin in place, so its mod kept its old summary and read "Installed" after the flag changed. As a
backstop for any tool that edits a plugin in place (and for summaries already stale on users' machines), a
saved summary older than a plugin at its mod's root is ignored and the folder walked again
(`install_mods._plugin_newer`: one directory listing per mod). A shared mod's folder is rebuilt whole by `write_mod_folder`, so it never carries an old one. A folder without
a summary is walked once.

An install reads each ticked mod's files fresh, and the marker it writes records their summary. The same read
is saved as the mod's summary (`install_mods.save_summary`) and the list is reread afterwards, so a summary
that went stale for any reason can't make a just-installed mod read "Update".

#### <a id="lod-per-game"></a>Distant LOD: only the worldspaces of the mods in that game

**Code:** `core/gui/lod_share.py`. Create LOD bakes one mod for every converted game, so with Nehrim alone played in
Enderal, Install & play still put all of it there: 128,040 files, 30.0 GB, Cyrodiil, Vvardenfell and the Mojave
included. Each game now gets the LOD of the mods that go into it: those played there by Choose's answer, those already
installed there, and those ticked for the same install.

A worldspace belongs to every plugin whose converted ESM defines it (0.4 s for all 53 mods), so a DLC or landscape mod
of a game that is there keeps it. The one baked worldspace no root worldspace scan lists (`RGEXTPALAC`) goes by the
owner in the bake record. The generated far models and their textures go by the asset namespace (`meshes/nehrim`);
object tiles name only textures of their own game. Folders nobody claims (`textures/landscape`) are always installed.

The Morroblivion compatibility patch is not listed on Choose, so it counted as shared by every game: Enderal had it ticked
and got Vvardenfell's LOD with it. It now follows `Morrowind_ob.esm` (`install_mods.COMPANION_OF`).

What is left out travels on the mod itself (`Mod.skip`), so files, summary, status and zip agree. Each share's summary is
saved beside the whole mod's (`shares`). When a game is added, the LOD row turns to Update and is ticked; an install made
before this one drops the files it no longer needs. Enderal's zip is `AutoConvertLOD (Enderal).zip`, so it never replaces
Skyrim's.

#### <a id="install-ticks"></a>Which rows start ticked

A row is ticked when it newly has work to do: the first time it is listed, or whenever its status or its
files' summary differs from the last time the list was read, while the status is New, Update, No zip or
Old zip. Ticking only on first sight left an updated mod unticked: it had been listed before as Installed,
so turning into Update never ticked it. A row the user unticks stays unticked until it changes again.
A finished install unticks the mods it placed. The rail's "N to install" counts the same rows as the
Install N button (`InstallView._todo`): it used to count rows whose status needed work while the button
counted ticked rows, and with nothing unticked after an install the two drifted apart (the button still
said "Install 4" after installing them).

## <a id="vortex-staging"></a>Reading Vortex's own folders

Vortex keeps its settings in a LevelDB database, `%APPDATA%\Vortex\state.v2`, not in a readable file.
`vortex_state.py` reads it without a LevelDB library: each `.ldb` table's blocks (snappy-compressed;
the decompressor is in the module) and the `.log` journal's batches, newest value winning. A lookup
decompresses only the blocks whose index range can hold the key (an index key is at or past every key
in its block and before every key in the next; versions of one key can span blocks, so a block whose
predecessor's index key equals the key is read too). Decompressing every block in pure Python took
about 2 s per setting on a real 2,612-block state, twice per start; the indexed lookup takes 0.02 s for
both. The staging
folder is the value of `settings###mods###installPath###skyrimse`, with `{game}`, `{GAME}` and
`{USERDATA}` expanded. Vortex holds the `.log` open while it runs, so a running Vortex's newest
change may not be readable yet; the `.ldb` tables always are. A folder chosen in Dependencies overrides it. A game whose
folder was never changed has no such value (Enderal's, on the PC this was found on): Vortex then uses
`%APPDATA%\Vortex\<game>\mods`, taken when it exists.

Vortex lists a mod only when `persistent.mods.skyrimse.<id>` exists in that database; a folder dropped into
staging is ignored. Writing LevelDB ourselves is not an option, so `install.vortex_register` uses Vortex's
own command line (`Vortex.exe -s <path>=<json>`, read from its `main.cjs`: it opens the state, sets the
keys and quits), one leaf per field (`id`, `installationPath`, `state` = installed, `type`,
`attributes.name`, `attributes.logicalFileName`, `attributes.installTime`), mod-name dots escaped as `\.`
because its path parser splits on dots, `ELECTRON_RUN_AS_NODE` removed from the environment, one start per
mod. Uninstall uses `--del`.

Registering once ran 24 fields per start, so a mod's 7 fields could straddle two starts. Vortex's own log
(`%APPDATA%\Vortex\vortex*.log`, `[elevation-trace] main entry` lines carry each start's argv) shows that from
2026-11-25 on, no 24-pair start ever reached Vortex's entry point, while every tail start did. The loss stayed
hidden for mods already registered, until Quest Markers (new, its `id`, `installationPath` and `state` in the
lost start) was left with only `type` and `attributes`. Vortex's start-up check (`persistent.mods` verifier in
`mod_management/reducers/mods.ts`: `installationPath` required) then showed "Application state is invalid"
on every start. Why the long start never ran is unknown (Vortex was open when this was found, so it was not
retried). The 7-field start has run dozens of times in that log. Each mod now gets its own start, and
`vortex_register` reads `persistent###mods###skyrimse###<name>###installationPath` back afterwards. A mod
Vortex did not save raises instead of being left half-written. Vortex's "Repair" button fills a missing
`installationPath` from the mod's id. Reinstalling the mod with Vortex closed writes all seven fields.
One-per-start alone did not heal the record an older build had already broken: Vortex kept showing the error
until Quest Markers itself was installed again. So every Vortex install also re-registers any of our mods
that `install.vortex_half_saved` finds with an `attributes.name` but no `installationPath`. Vortex must be closed (it holds the database). Registration
happens only when the staging folder is the one Vortex itself uses; a folder picked in Dependencies just receives
the files. Unverified against a live Vortex: the argument shapes are unit-tested, but no run was made
against a real state (a test run against a temporary user-data folder opened Vortex on the real profile, so
it was stopped); the first real install is the check. The user enables and deploys the mods in Vortex.

### <a id="vortex-breaks-its-own-record"></a>Vortex can break a record itself

Not every "Application state is invalid" is ours. On 2026-12-27 the bad record was
`falloutnv` / `FNVLODGen Resources-58562-1-1`, a Nexus mod, holding an `archiveId` and Nexus ids but no
`installationPath`. `vortex.log` shows the order: switching to New Vegas, Vortex found five listed mods whose
staging folders were gone (`manual mod changed`, `removedMods`) and dropped their records. Six seconds later its
archive check (`archive referenced in mod doesn't exist`, `reassigning to archive`) wrote a new `archiveId` onto
one of the five, which re-created it as a shell. What had removed the folders is unknown; no session
transcript names them. The start-up check's Repair (`sanitizing application state`) did not reach the disk: the
record still had no `installationPath` after Vortex closed. Vortex's `--del persistent.mods.<game>.<id>` (Vortex
closed) removed it, checked by reading the database back.

## <a id="vortex-deployed-uninstall"></a>Uninstalling a mod Vortex has deployed

Vortex deploys by placing each enabled mod's files in the game's Data folder (hardlinks by default) and
recording them. Removing only our staging folder and the state entry would leave those files in Data, and
on its next start Vortex would report each one's source as deleted. So `vortex_deploy.undeploy` does what
Vortex's own purge does for that one mod, with Vortex closed. Everything below was read from Vortex's
source (github.com/Nexus-Mods/Vortex, master, read 2026-11-24), not guessed:

- **The record.** `src/renderer/src/extensions/mod_management/util/activationStore.ts`, `manifestPaths`:
  the default mod type's manifest is `vortex.deployment.json` in the deployment target, with copies in the
  staging folder: `vortex.deployment.msgpack` (written by `saveActivation` whenever files are listed, removed
  when none are) and a transient JSON copy that `saveActivation` deletes after writing the main file.
  `IDeploymentManifest.ts`: `{version, instance, deploymentMethod, deploymentTime, stagingPath, gameId,
  targetPath, files}`; `IDeploymentMethod.ts`, `IDeployedFile`: `relPath`, `source` (the mod's staging folder
  name), `merged` (the mods a merged file came from), `target` (empty when mods share one folder, as Skyrim's
  do), `time` (the deployed file's mtime in ms). `saveActivation` writes `JSON.stringify(data, undefined, 2)`
  and, when `files` is empty, deletes both the manifest and the msgpack copy. The JSON is written the same
  way here, and the msgpack copy with a small encoder (`vortex_deploy.msgpack`), so a later "Restore from
  backup" (`getManifestImpl`) never brings our entries back.
- **Which Data folder.** Vortex's state key `settings###gameMode###discovered###skyrimse###path` (the
  `discovered` selector in `gamemode_management/selectors.ts`) plus `Data`, falling back to Dependencies' Skyrim
  Data folder. The manifest is used only when its `gameId` is `skyrimse` and its `stagingPath` is the
  staging folder we installed into.
- **Is the file still ours.** A file is removed only when it is still the one Vortex placed from our
  staging copy, per `deploymentMethod`: `hardlink_activator`, the same file as the staging file (its
  `isLink` compares file ids); `symlink_activator` / `symlink_activator_elevated`, a link resolving to the
  staging file; `move_activator`, the staging `<file>.vortex_lnk` names this Data path and the mtime is the
  entry's within 1 s (`isDeployedFile`). Any other method raises before anything changes, asking the user
  to purge in Vortex. A file the user replaced in Data is left there and its entry dropped, which is what
  Vortex's purge does (`purgeDeployedFiles` skips a changed file, `filesStillDeployed` drops its entry); the
  done notice names it.
- **Game files Vortex moved aside.** `LinkingDeployment.ts`: deploying over a file it does not own renames
  it to `<file>.vortex_backup` (`backUpGameFile`), and removing a deployed file renames it back
  (`removeDeployedFile(..., restoreBackup=true)`). Done here too.
- **Conflicts.** The manifest holds one entry per path: the winner's. When our mod won a file another mod
  also has, Vortex puts the other copy in place only at its next deploy (the file is not in the manifest,
  so `LinkingDeployment` treats it as added). We do not copy it ourselves (we cannot know that mod is
  enabled or that it would win over a third). Instead `vortex_deploy.shadowed` looks for the removed paths
  in the other mod folders in staging (entering only the folders our files are in); when any is found, or
  an entry's `merged` list names our mod, the uninstall sets `persistent.deployment.needToDeploy.skyrimse`
  (the `setDeploymentNecessary` reducer in `reducers/deployment.ts`, registered at
  `persistent.deployment`) through Vortex's command line, and the done notice says to open Vortex and
  deploy, naming the count and one file. Without such a path the notice says nothing.

Not done: the folders our files emptied in Data stay (Vortex removes empty folders it tagged on its own
next deploy), and the plugin's line in Vortex's `plugins.txt` stays until Vortex rewrites it (the game
skips a missing plugin). Unverified against a live Vortex: the tests use a fake Data folder, staging and
manifest; Vortex is never started by them.

## <a id="ui-walk"></a>Testing the whole window: `tools/validate/gui_walk.py`

The walk starts the GUI (from source, or the built exe with `--exe`) and uses it the way a person does:
it finds each label through Windows UI Automation (Slint publishes every text it draws, with its
place) and clicks it with posted window messages, so the user's mouse and focus are never taken. Every
step names the labels it expects afterwards; a step fails when they do not appear within
`STEP_WAIT`, when an error label shows (`ERROR_LABELS`), or when the app has gone. A picture of the
window is saved after every step. `--runs` adds steps that start real conversions from the window,
which is the only way to exercise what a frozen build does differently: pool workers, tools and
handles (the WinError 6 in creature workers was invisible to every source test). Destructive buttons
(Remove from list, Clear) are opened and then cancelled.

The Install & play steps never reach a real mod manager: `make_fakes` points the settings at
`temp/gui_walk_fakes/` (a staging folder for Vortex, a portable MO2 instance whose `ModOrganizer.exe` is an
empty file nobody starts) and the app's `%APPDATA%` at an empty folder there, so Vortex's real state is never
read, our staging is never Vortex's own, and no Vortex command line or Data folder is touched. The settings
file is restored and the fakes deleted when the walk ends. The walk turns Distant LOD on in its own settings, since its
worldspace steps need the row ticked, whatever the user has. `install switch stays put` clicks each way in
turn and requires the switch's segments, "Install with", Select all and Select none at the same pixels each
time; the per-row Uninstall is walked for both Vortex and MO2 (one mod removed, the other still installed,
the MO2 profile listing only the rest).

## <a id="folder-build"></a>TESRACT: a compiled folder

`tools/release/build_exe.py` compiles `gui.py` and everything it reaches with Nuitka (`--standalone`)
into `build/exe/TESRACT/`:

```
TESRACT/
  TESRACT.exe          the launcher (native/src/launcher; static runtime, no DLLs beside it)
  tesract_files.txt    every program file, for the updater
  app/                 the compiled app: TESRACT.exe, Python's and the packages' DLLs, data files,
                       splash.bin and data_root.txt
  export/ output/ logs/ conversion_config.json    the player's data, made on first use
```

The new folder is assembled as `TESRACT.new` and swapped in by renaming (`build_exe.swap_in`). A TESRACT
running from the folder stops the build first (`exe_update.is_running`: Windows refuses to open a running
image for writing). Neither deleting nor renaming detects it: Windows lets both go ahead under a running
program, and a build that deleted the folder first removed 59 of the running copy's 334 files.

Python's DLL must sit beside the exe that loads it, so the compiled app cannot move its own 59 top-level
entries into a subfolder; the launcher does instead. A release is that folder zipped (`--zip` writes
`build/exe/TESRACT.zip`, entries under `TESRACT/`). Nuitka turns the Python into C, so pure-Python work
(record export, NIF parsing) runs faster than under CPython; numpy and scipy work is unchanged.

- **Why a folder, not one file**: Windows loads a DLL or `.pyd` only from a file on disk and starts a
  bundled tool (ffmpeg, hkxcmd, LODGen, BSArch, the Papyrus compiler) only from a file, so a one-file
  build (`--onefile`, used first) must unpack everything (350 MB) before Python even starts. Measured
  2026-11-23: 14.2 s of nothing on screen at a version's first start, 6.6 s in a fresh folder; later
  starts reused the unpacked copy. A folder has nothing to unpack: the user's unzip is the only copy.
- **What is inside**: the compiled code, Python itself, and the files the app reads, listed in
  `build_exe.SHIPPED` (bundled tools, generated tables, runtime DLLs and inis, navmesh pins, the start
  mod's script sources, the window's .slint files, banner and icon), staged into `build/exe/data`. It
  is a list of what ships, not of what to skip: shipping every tracked non-source file put the test
  harness's `game_bridge/` DLLs and 271 `tes_runtime/*/testdata` files in the release.
- **Where it writes**: `output_layout.DATA_ROOT` is the folder `app/data_root.txt` names, relative to
  the app's TESRACT.exe (`..` in a release: the TESRACT folder itself), so `export/`, `output/`,
  `logs/`, `conversion_config.json` and a located `xWMAEncode.exe` (`external/xwmaencode/`) sit beside
  the launcher and survive a new version. The exe's folder is `sys.executable`'s, not Nuitka's
  `__compiled__.containing_dir`, which in a standalone build is the folder ABOVE the program folder (a
  build once wrote its data there). The first process puts the folder in `TESRACT_DATA_ROOT`, which the
  processes it starts inherit. From source, `DATA_ROOT` is the checkout.
  Every data path comes from `DATA_ROOT` (`DEFAULT_EXPORT`, `DEFAULT_OUTPUT`, `asset_convert.paths.EXPORT`),
  never `REPO_ROOT`/`paths.REPO`, `__file__` or a cwd-relative `'export'`: in the exe those name the program
  folder. The navmesh editor's cellview once listed no plugins and no pins that way (it searched
  `app/export/`), and the Skyrim asset cache and MOPP temp files landed in `app/`. Child processes start
  with `cwd=DATA_ROOT`.
- **Testing the build on the checkout's folders**: a development build's `data_root.txt` names the
  checkout (`--data-root`, default the checkout), so `build/exe/TESRACT/TESRACT.exe` shares `export/`,
  `output/`, `logs/`, `conversion_config.json` and `.conversion_state.json` with `python gui.py`. The
  release zip always writes `..` instead. (Links were tried first: the state file is saved by
  `os.replace`, which swaps a linked file for a plain copy, and a junction inside `build/` would let a
  cleanup of that folder delete the real `export/` or `output/`.)
- **Its version**: the build stamps `app/VERSION` with `version.current_version()`: a bare tag for a
  release, `<tag>+g<sha>` (`version.BUILD_STAMP`) for a development build. The compiled app has no
  `.git` to ask, so `_read_version_file` accepts both. It once accepted only a bare tag, so a
  development build read as `0.0-dev`: every upgrade plan compared against 0.0, About showed `0.0-dev`,
  and Choose said "Nothing to do" with FalloutNV.esm ticked and out of date (only the packing steps,
  off by default, survived the comparison).
- **Starting another program**: there is no `python.exe` and no `.py` file to run, so every place that
  starts a script calls `core.python_cmd.python_cmd(script, *args)`: from source `python -u <script>`,
  compiled `app/TESRACT.exe --tesract-run <module>` (`sys.executable`, never the launcher). `gui.main` hands that flag to `run_from_argv`, which
  imports the module and exits with its `main()` (Nuitka's compiled modules cannot be re-run as
  `__main__`), with line-buffered output (the Convert screen reads it line by line). A module started
  this way must be in `build_exe.RUN_MODULES`.
- **Measured** (2026-11-23, one-file build, Nehrim.esm, 32-thread machine, each run writing to its own
  scratch folder): record export 9.6 s from source, 3.8 s compiled (2.5x; the formatting/write part
  8.4 s to 2.3 s); extract + meshes 779 s from source, 749 s compiled (4%: that stage's time is numpy,
  the native extension and disk). Both outputs are byte-identical (65 export files, 12,649 NIFs). A
  build takes about 33 minutes cold and 8-12 minutes with Nuitka's compile cache warm.
- **nif.xml ships as data** (`build_exe.SHIPPED`): `nif_schema` reads
  `asset_convert/nif/nif.xml` from beside its module, so the file is staged at that path, with
  PyFFI's BSD notice (`PYFFI_LICENSE.rst`) for the code ported from it. Until 2026-12-14 the whole
  PyFFI package folder shipped beside the compiled code instead (its XML, and a patch that read a
  PyFFI method's source).
- **Data files**: `--include-data-dir` silently drops `.exe`, `.dll`, `.pyd` and `.bin` files, which
  is most of `external/` and `native/dist/`; the staged folder goes in with `--include-raw-dir`.
- **Console**: `--windows-console-mode=attach`: no console window when double-clicked, but output
  appears when the exe runs from a terminal (`TESRACT.exe --tesract-run convert -f Nehrim.esm`).

## <a id="updates"></a>Updating TESRACT

Dependencies' Update (when a newer release tag exists, `version.check_for_update`) downloads the release's
`TESRACT.zip` asset into `.update/` in the TESRACT folder and unpacks it to `.update/new`
(`core/gui/exe_update.py`). Windows will not replace a running program's files, so the new copy
finishes the job: "Restart now" starts `.update/new/app/TESRACT.exe --tesract-run core.gui.exe_update
finish <folder> <pid>` and closes the window; that process waits for the old one to exit, renames
exactly the files the old `tesract_files.txt` lists into `.update/old`, copies the new folder in and starts the updated TESRACT.exe, whose start deletes `.update/`. "Later" does the same
when the window closes, without starting TESRACT again.

<a id="update-question"></a>**The question at startup.** Every start looks for a newer release on a worker, and when there is
one shows "TESRACT <version> is available" with the patch notes, Update and Not now (from source: Open download page).
`patch_notes.py` reads the notes of every release newer than the installed one, newest first, from the releases' own text on
GitHub: its `## ` headings and bullets, without the title, the line counts and the folded commit list. "Before you update"
stands out in the warning color. A release whose notes nobody wrote shows its features and fixes from the commit list. Without
notes the question still comes. Dependencies' Update and About's "Check for updates" open the same window. The answer comes
after the window opens, so `DependenciesView.ask_update` waits, checked every tick, until no other dialog is open and
nothing is running; it asks once per check. After Not now, the rail's "Update available" still leads to Dependencies.
Advanced > TESRACT > "Check for updates at startup" (`autoCheckUpdates`, on unless saved as false) turns the check off
from the next start, with the question and the rail's button; About's "Check for updates" works either way. `gui_walk` turns
it off in its settings, or a new release would cover the window it walks.

<a id="update-all-or-nothing"></a>It used to delete the old files one by one. With a second TESRACT window open from
the same folder (or an antivirus holding one file) that stopped at the first file in use: part of the program was gone,
nothing new had arrived, and TESRACT no longer started. Windows does rename a running exe and a loaded DLL, so a second
window no longer matters; a file that cannot even be renamed is waited for 10 s, then every file goes back to its place
and a message names the file. The same happens when the disk fills while the new files are copied.

Nothing the player made is touched: export, output, logs, settings, `.conversion_state.json` and a
located xWMAEncode.exe are never in the manifest, so after the update the plugin list marks exactly the
steps the new version changed (`version.upgrade_plan`), as it does for a source update. Run from
source, Update opens the release page.

Every release must carry a `TESRACT-<tag>.zip` asset (`exe_update.asset_name`), built by
`tools/release/build_exe.py --zip --version <tag>`; a release without one makes Update fail with
"Release <tag> has no TESRACT-<tag>.zip".

## <a id="releases"></a>Publishing a release

A release is built on the developer's machine, not by GitHub Actions, the way the navmesh cache is
published: the machine has Python 3.14 (the `cp314` native modules in `native/dist` need it), the pinned
Slint pre-release, MSVC for the launcher and a warm Nuitka cache (8-12 minutes against about 33 cold, which
a fresh runner would pay every time). Install the step once with
`python tools/release/publish_release.py --install`; it sits in `.git/hooks/pre-push` below the navmesh
gate, whose prelude captures git's ref list.

A push that moves master runs it before anything is sent:

0. The [asset packs](#pack-releases) the commit pins are uploaded.
1. The next tag comes from `navmesh_cache_hook.next_tag()` (the same numbering as `tag-on-push.yml`), or
   the release tag the commit already has when an earlier attempt failed after tagging.
2. The pushed commit is checked out in the worktree `.release/src` and built there, so uncommitted edits in
   the working tree (the user's or another session's) never ship. `--version <tag>` stamps `app/VERSION`;
   reading the version from git would give `<tag>+g<sha>` before the tag exists, a development build that
   offers its own release as an update forever. The build runs without git's hook variables (`GIT_DIR`
   and kin would aim the worktree's forced checkout and clean at the real tree) and without
   `TESRACT_DATA_ROOT` (it would name this checkout). The build's folder gets `--data-root <this
   checkout>` and is installed into the checkout's own `build/exe/TESRACT` (`exe_update.replace_program`,
   the updater's manifest swap), so that folder stays the current build and keeps reading the checkout's
   `export/`, `output/` and settings. Only the zip says `..`: copying a release over `build/exe/TESRACT`
   makes it read and write inside that folder instead.
3. The commit is tagged with `release_notes.py`'s notes, the tag alone is pushed (its own pre-push run
   skips: no master ref), and the GitHub release is created from the tag with its one asset,
   `TESRACT-<tag>.zip`, marked latest. Publishing it starts `announce-release.yml`, which posts the notes
   to Discord with the `DISCORD_WEBHOOK_URL` secret (the webhook stays in GitHub, never on the machine).
4. The hook pushes master itself (`git push --no-verify <remote> <sha>:refs/heads/master`) and exits 1,
   cancelling git's own push. git opens its connection before running pre-push, and GitHub drops it while
   the 8-12 minute build runs, so master's push timed out after the 0.697 release went out. The fresh
   push skips hooks: git-lfs and the navmesh gate already ran earlier in the same hook. `tag-on-push.yml` finds master tagged and does nothing.
   Other refs in the same push are cancelled with it; push them again.

Any failure blocks the push. `git push --no-verify` pushes without a release, and `tag-on-push.yml` then
tags the commit and creates a release with no asset, as it does for a PR merged in GitHub's UI (it
announces that one itself: a release made with `GITHUB_TOKEN` starts no other workflow);
`publish_release.py --sha <commit>` attaches the build to such a release afterwards (it reuses the tag the
commit has and re-uploads to the existing release). A push of a commit whose release already carries its
`TESRACT-<tag>.zip` (a push whose master update failed after the release went out) skips the build and
lets master through. `--sha HEAD --dry-run` builds and writes the notes without tagging or publishing.
`gh workflow run announce-release.yml -f tag=<tag>` posts a release to Discord by hand.

### <a id="pack-releases"></a>Asset packs

**Code:** `tools/release/release_packs.py`; the downloads are `core/release_assets.py` (`pinned_pack`).

Redguard's visual overhaul ([in four parts](assets_redguard_visual_overhaul.md#parts) and [a patch](assets_redguard_visual_overhaul.md#patch)), guard voices and voice treble are built on the developer's machine and downloaded by users. Each has a pin in
`tes4_export/` (release name, SHA-256, size, and `source`, one hash of the git blobs of the files it is built from), and
a zip in a folder git ignores. The build scripts (`assets/redguard/visual_overhaul/pack.py`, `assets/redguard/guard_voices/build.py`,
`assets/redguard/voice_treble/build.py`) write
the pin through `record_pack`. It moves to the next release name when the pinned one already carries another pack, because
older converters keep downloading that one.

The push reads the pins and sources from the pushed commit, never the working tree. A pack whose release already carries
the pinned hash is left alone. A missing one is uploaded to a pre-release with `--latest=false`: never the Latest
release, never on Discord, and its tag is not a version number, so no version check reads it. All packs are checked
before any is uploaded. The push is blocked when:

- the committed sources no longer match the pin's `source` (changed without packing; Markdown and the review tools
  do not count; the overhaul's four released parts are `frozen`, so only its patch is held to this);
- the release already carries a different zip of that name;
- the zip on this machine is missing or is not the pinned one.

It cannot tell a pack made from an output folder that was not rebuilt first. A PR merged in GitHub's UI runs no
hook: `release_packs.py --sha <commit>` uploads by hand, and `--dry-run` only checks.
