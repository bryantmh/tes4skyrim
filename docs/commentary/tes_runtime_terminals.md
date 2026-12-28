# Fallout terminals: FalloutRuntime's terminal screen

**Code:** `tes_runtime/legacy/terminal.cpp` (the screen), `tes_runtime/common/custom_menu.cpp` (the
menu plumbing it shares with MorrowindRuntime), `tools/generators/gen_fallout_terminal_swf.py` (the
movie), `tes5_import/record_types/terminal_falloutnv.py` (the sidecar),
`script_convert/static_scripts/TES4_Terminal.psc` and `script_convert/terminal_scripts.py` (the
item scripts).

A converted FO3/FNV terminal opens Fallout's terminal screen: green text on black, the header,
the welcome text typed out, and the menu items as `> ` lines the player picks. Behavior follows
the decompiled New Vegas `ComputersMenu` (`references/fnv_decomp/src/fallout/interface/menus/
computersmenu.cpp`), Fallout 3's ancestor of the same menu.

## <a id="why-not-message-boxes"></a>Why not message boxes

The first conversion showed each menu page as a Skyrim message box. Three faults followed from it:

- `Message.Show()` returns the index of the button among the VISIBLE ones, while the item scripts
  were keyed by the item's position among all of them, so on a page where a condition hid an item,
  every later item ran the wrong script (measured in CG04: "Open Overseer's Tunnel" ran another
  item's script).
- A message box shows at most ten buttons, so menus over nine items were split into pages with
  More / Back buttons the source game never had.
- Notes and result text opened as separate boxes or the Book Menu, not on the terminal's screen.

## <a id="what-the-screen-does"></a>What the screen does (ComputersMenu)

- `DisplayTerminal`: clears the screen, pushes the terminal on its history, types the welcome
  text (`DESC`), then one `> text` line per item whose conditions pass **on the terminal
  reference** (`kCondition.Evaluate(reference, 0)`). With a previous terminal on the history, a
  last `> [Back]` line returns to it.
- `DoClick` on an item: runs its result script on the reference; then
  - a sub-menu (`TNAM`) becomes the terminal shown (`DisplayTerminal(1)`);
  - otherwise its result text (`RNAM`) is typed in the result line and cleared after a few
    seconds;
  - its note (`INAM`) is displayed; a Force Redraw item (0x02) redraws the menu afterwards. The
    game also adds the note to the Pip-Boy when the item's Add Note flag (0x01) is set; here a
    NOTE still converts as an activator, so there is nothing to carry yet (open: notes as
    readable items).
- Tab (`HandleButtonInput` 0xa): closes a displayed note; else returns to the previous terminal;
  with none, leaves.

## <a id="notes-on-the-screen"></a>Notes on the screen

A text note's text replaces the menu on the screen until Tab or a click returns to it, as
`SetTextSource` does in the game. Its text comes from the exported NOTE (`TNAM`,
[tes4_export_falloutnv.md](tes4_export_falloutnv.md#notes)), carried in the sidecar because a
converted record's description is not kept in memory.

## <a id="how-papyrus-and-the-dll-talk"></a>How Papyrus and the DLL talk

No Papyrus native is registered and no record is added:

1. The terminal's script (`TES4_Terminal.OnActivate`) unlocks as before, then sends the mod event
   `FalloutTerminal` from the reference. FalloutRuntime's listener finds the reference's base in
   the sidecar and opens the screen.
2. A pick of an item that has a result script writes `ticket * 1024 + number + 1` to the movie's
   `_root.Pick`, the ticket new for every pick. The script, waiting in `Utility.WaitMenuMode`
   while the menu is open, reads it with SKSE's `UI.GetInt`, runs that item's converted script
   (`TES4Item<k>`) once per ticket, and writes the same value to `_root.Ran`. SKSE's `UI.SetInt`
   lands on a later UI frame, so a "clear it after reading" handshake could run a pick twice;
   the ticket cannot.
3. The screen does the rest (sub-menu, result text, note, redraw) once `_root.Ran` answers, so a
   redraw sees what the script changed.

## <a id="conditions"></a>Which items show

Skyrim's `Message.Show` native (1.6.1170 0xa01620) walks the message's buttons (a list at
+0x50, each button's `TESCondition` at +8) and calls `TESCondition::IsTrue` (0x49f8f0, Address
Library id 29888) with the PLAYER as subject. The game's terminal evaluates an item on the
TERMINAL reference instead (`ComputersMenu::DisplayTerminal`: `Evaluate(reference, 0)`), so the
screen calls the same function on the same converted conditions with the terminal reference as
subject and the player as target. Read off the 1.6.1170 disassembly; the button layout is
confirmed in game by the screen listing the right items.

## <a id="colors"></a>Colors: Fallout 3's terminal green, measured on screen

The target is Fallout 3's own terminal color, `iSystemColorTerminal` = (33, 231, 121) in
`Fallout_default.ini` (the HUD and Pip-Boy use (26, 255, 128); New Vegas's amber is not used for
either game, per the user). The screen behind it is near-black.

In play the game does not draw a menu's authored colors as authored. Measured on the 1440p test
instance by rendering swatch grids through this same movie (one-off `temp/fallout_intro/
palette_swf.py`; ~1,800 swatches, the Vault 101 cell and QASmoke reading the same): grey 128
draws as 228, 64 as about 118; saturated channels are pushed apart (authored (26, 255, 128) drew
(0, 255, 213), cyan; red never rose above 0 under full green). Skyrim's own login box at the main
menu read exact (grey 64 as 64). Where the lift comes from (the engine's in-game UI pass or an
image-space) is not found; vanilla `MessageBoxMenu` uses the same IMenu flags (0x415) and render
call as this menu. So the movie authors the colors measured to land on the targets:
(14, 132, 64) draws (37, 234, 118), within 4 of the terminal green, and (1, 3, 2) draws
(3, 10, 7). Measured indoors only (Vault 101, QASmoke); an outdoor image-space was not checked.

## <a id="wide-screens"></a>Wide screens

The movie is a 1280x720 stage shown in Show All, which on a screen wider than 16:9 leaves bars at
the sides that draw whatever the movie has outside its stage. The stage-sized dark screen is placed
twice more, one stage width to each side (`SCREEN_OFFSETS`), so the game behind stays covered to
48:9 while 16:9 is unchanged; nothing else moves. Each copy overlaps the stage by 2 pixels: butted
edge to edge, the shapes' antialiased edges let a 1-pixel line of the game show through at each
join (measured at 2560x720). One 3840-wide shape instead crashed the game the
moment the screen opened (an access violation inside the renderer's heap, 1.6.1170 0x103dd0e, two
runs of 2; the old 1280-wide movie passed the same cases). Hidden hacking bars park at x -2000,
past the copies.

## <a id="settings"></a>The game settings

The header lines, server names, the Back line and the typing and result timings are Fallout's own
game settings. A plugin overrides few (Fallout3.esm only `sTerminalServerText10`), so their
defaults were read out of Fallout3.exe's static `Setting` objects (`{vtable, value, name}` in
`.data`; one-off `temp/fallout_intro/exe_settings.py`) and copied into
`terminal_falloutnv.TERMINAL_SETTINGS`: `sComputersHeader1` "ROBCO INDUSTRIES UNIFIED OPERATING
SYSTEM", `sComputersHeader2` "COPYRIGHT 2075-2077 ROBCO INDUSTRIES", `sTerminalServerText1..10`
"-Server N-" (10 has a stray period), `sComputersBack` "Back", `iComputersDisplayRateMenus` and
`iComputersDisplayRateNotes` 150 characters a second, `iComputersResultDisplayTimeout` 5 seconds.
The same reader found no such objects in FalloutNV.exe (not looked into further), so New Vegas
uses these defaults unless its plugin overrides one; FalloutNV.exe carries every one of the same
setting names.

## <a id="sidecar"></a>The sidecar

`Data\SKSE\Plugins\FalloutRuntime\<plugin>.terminals.json`, written by the importer beside the
guns sidecar. Per terminal base (plugin-local FormID + file): its server header, its menus (the
root first, then every sub-menu it reaches), each with its welcome text and items; each item its
text, result text, flags, sub-menu index, note text, whether it has a script, and the message page
and button whose conditions decide whether it shows. The conditions stay on the message pages
the importer already writes (no FormID moves); the DLL evaluates them with the engine's own
`TESCondition::IsTrue`.

An item condition that reads the terminal's own script variable (`GetScriptVariable <terminal ref>
<var>`, Vault 112's "Initiate 'Chinese Invasion' Failsafe": `ProgramInfo == 1` and its `== 0`
twin) needs the reference's base listed among the scriptable types, or the variable name is lost
and the condition reads the `::TES4NoSuchVariable_var` sentinel (0) whatever the script set:
the failsafe then offered only the "Review Documentation Before Proceeding" row (fo3 r49). TERM
and TACT are in `SCRIPTABLE_BASE_SIGS` (`tes5_import/packages/aliases.py`) for that.

## <a id="hacking"></a>Hacking (HackingMenu, from the FNV decomp)

**Code:** `tes_runtime/legacy/terminal_hack.cpp`; `TES4_Terminal.psc` (`TES4Open`);
`tes5_import/record_types/terminal_hacking_falloutnv.py`; the hacking layer of
`tools/generators/gen_fallout_terminal_swf.py`. Source: `references/fnv_decomp`
`src/fallout/interface/menus/hackingmenu.cpp` (H), `src/fallout_shared/bgsterminal.cpp` (T),
`src/fallout/ai/playercharacter.cpp` (P).

**Who may hack** (`PlayerCharacter::GetTerminalAccessResult`, P:44961), first test that passes:
the password note opens the terminal; a hacked or unlocked terminal opens; a locked-out terminal
or difficulty 5 opens the hacking screen in its locked display; Science at least the terminal's
minimum (`fHackingMinSkill{VeryEasy..VeryHard}:Hacking` 0, 25, 50, 75, 100, T:526) opens the
puzzle; otherwise "A Science skill of N is required to hack this terminal." (`sHackIneligible`).
Science is the player's [custom skill](tes_runtime_custom_skills.md), read as its stat faction rank.

**The puzzle.**
- Words: `Data\Menus\FalloutDict.txt` (4,709 unique words), read from the source game's archives, never from
  an unpacked copy: while the import read a folder, every Fallout plugin shipped no words and a locked
  terminal opened on its menu (12-28). Length min(12, 4 + 2 * level + (TERM FormID & 1)) (T:409); count from `iHackingMinWords`
  5 to `iHackingMaxWords` 20, fewer the further Science sits above the minimum (H:2986). Chosen
  so every word shares a letter position with the earlier ones, loosening as the search runs
  (H:1395); the password is a random pick of them.
- Attempts: max(4, the decomp's recursion over the likeness matrix) (H:648).
- Screen: 408 junk characters (`!@#$%^*()_+=-'[]{}|;':,./<>?"`, 30) in 34 rows of 12, two columns
  of 17, each row `0xHHHH` and 12 cells; words placed at random with at least two junk characters
  between them, wrapping row ends (H:1558). The address base is a stack address in the game; here
  a random 16-bit base, advancing 12 a row.
- Likeness: equal letters at equal positions. A wrong word logs `>WORD`, `>Entry denied`,
  `>N/L correct.` and costs an attempt; at one left the warning line shows; at none the log reads
  `>Lockout in` / `progress.`, the terminal's failure count rises and the screen shows
  `TERMINAL LOCKED` / `PLEASE CONTACT AN ADMINISTRATOR`. Without the Computer Whiz perk one
  failure locks it for good (T:552).
- Brackets: hovering an opener `([{<` with its closer later on the same row and no letter
  between makes a pair. Clicking one removes a dud (75%) or, once per puzzle, replenishes the
  attempts (25%); with only the password left it is `>Entry denied`. Each pair works once (H:3418).
- Success: `>Exact match!`, `>Please wait` / `>while system` / `>is accessed.`, then after 3 s the
  terminal opens on the same screen. The terminal stays hacked (TES4_Terminal's `TES4Opened`) and
  its reference's lock opens.
- **The outcome is recorded on the pick**, as the game's `SuccessRef` (H:3478) and `FailRef`
  (H:3523) do, not when its message has finished: reported only after the 3 s (success) or
  1.5 s (lockout) wait, a player who left during it lost the result. And the movie outlives an
  opening, so `_root.Hacked` is `opening * 4 + code` (1 hacked, 2 locked out) and the script
  counts only a value that changed during its own opening.
- <a id="locked-mode-case"></a>**The mode string is matched without case.** A mod event's string
  is a `BSFixedString`, which the engine interns case-insensitively: the script sends `locked`
  and the runtime receives `Locked` (logged as `terminal: opening with 'Locked'`), an existing
  string of that spelling. Compared case-sensitively it matched nothing, so a locked-out terminal
  opened on its own unlocked menu, every time, from a fresh load as well. The script's state was
  right all along (`TES4Failures = 1`, `TES4Opened = False`, the reference still locked).
  Science gains Skyrim's lockpicking experience for the same difficulty
  (`fSkillUsageLockPick{VeryEasy..VeryHard}` 2, 3, 5, 8, 13), through MorrowindRuntime's
  `TESCustomSkillUse` export.
- Leaving before the last attempt keeps nothing: the next open is a new puzzle (H:1060).

**Why a field per character.** The movie's face is Skyrim's `$ConsoleFont`, whose widths are
not fixed, so a pointer could not be resolved to a character inside one row field. Each of the
408 cells is its own 17 px field (the game's own pitch, H:717), so a cell is `(x - left) / 17`.

**Not ported:** the Leveled flag's `fHackLevelMult` (its default is not in the decomp), the intro
text crawl, and the Computer Whiz and Hacking Science Bonus perks.

## <a id="lock-on-the-hud"></a>The lock on the HUD

**Code:** `tes_runtime/legacy/terminal_lock.cpp`; `world_falloutnv.register_terminal_locks` and
`world._refr_xloc` (the placements' XLOC); `TES4_Terminal.psc` (`TES4IsLocked`, `TES4Level`).

Fallout's HUD shows a terminal's lock as `[Lock - Average]` (`HUDMainMenu`, hudmainmenu.cpp:2176-2216,
from the terminal's difficulty). Skyrim's lock line is not HUD code: the door's own
`GetActivateText` (slot 76; 1.6.1170 0x27e0d0, SE 0x22d1d0, VR 0x23e530) writes
`sUnlock \n name \n sLockLevelName*` when the placement's lock (`GetLock`, flags +0x10 bit 1) is
locked. The activator's (0x274b60) never reads a lock, so a terminal showed none.

- **The lock is the placement's own**, so the HUD and Papyrus read the same thing and a save keeps
  it. No source terminal placement has XLOC (0 of 372 in Fallout3.esm, 0 of 219 in FalloutNV.esm);
  the lock is TERM data (`DNAM` difficulty, flag 0x02 Unlocked). The import writes XLOC on every
  placement of a locked TERM that has a menu: difficulty 0-4 as Skyrim's 1, 25, 50, 75, 100, 5
  (password only) as 255 Requires Key. Vanilla places no locked activator, but the engine's extra
  data loader (1.6.1170 0x155c78) makes the lock (extra type 0x2A) for any reference.
- **The script reads it back:** locked is `IsLocked()`; a reference with no lock (`GetLockLevel()`
  0, i.e. placed in play) uses the base's `TES4Locked`. The difficulty is the lock level's band.
  A hack calls `Lock(false)`; a save hacked before this keeps `TES4Opened` and is unlocked on its
  next activation. A converted script's `Lock`, `Unlock` and `SetLockLevel` on a terminal now
  change what the terminal asks for, as `BGSTerminal_SetUnlocked`/`SetRawDifficulty` do in the
  game (bgsterminal.cpp:385, 468).
- **The HUD:** the runtime swaps the activator's slot 76. A converted terminal's placement that is
  locked gets the door's routine, which never reads its `this` (its first instruction overwrites
  rcx), so the line is Skyrim's door's, word for word; every other activator keeps its own.

## <a id="sounds"></a>Sounds

**Code:** `tes_runtime/fallout/terminal_sound.cpp`; `terminal_hacking_falloutnv.terminal_sounds`;
`common/engine.cpp` (`PlaySoundForm`, the `Sound.Play` / `Sound.StopInstance` natives). Source:
`references/fnv_decomp` computersmenu.cpp (C), hackingmenu.cpp (H), forenderedterminal.cpp (R).

The sidecar's `sounds` block names the SNDR the import made from each game SOUN (or a master's,
through its SDSC). Every one has the same FormID in FalloutNV.esm and Fallout3.esm. Each role keeps
every sidecar's form in load order and plays the first one whose plugin is loaded: with Fallout 3's
sidecars installed but only FalloutNV.esm active, taking the first sidecar's forms resolved 0 of 7
(measured on the headless instance) and New Vegas terminals played nothing.

| Role | SOUN | When |
|---|---|---|
| hum | UIHackingFanHumLP (loops) | the screen opens (C:2023, H:3032); stopped when it closes |
| scroll | UIHackingCharScroll | each tick that types body or header text (C:1220, the game's per-update chunk) |
| single | UIHackingCharSingle | each letter of a `> ` line (the menu rows), spread over the tick (C:1203-1217); each letter of a newly hovered word, 1.5 letters' time apart (UpdateHighlight) |
| enter | UIHackingCharEnter | a pick or Back (C:2285, 2295); a `> ` line finished typing (C:1183); the pointer onto a new word or bracket (H:3424) |
| good | UIHackingPassGood | the password guessed (H:3473) |
| bad | UIHackingPassBad | a wrong guess, the last one included (H:3525) |
| off | OBJComputerTerminalPowerDown | the screen closes (R:741) |

ComputersMenu's typed-out style is a line whose first character is the string at FalloutNV.exe
0x01072118, read from the exe: `"> "`. Those lines tick once per letter; other text plays the
scroll sound once per update. The hover ticks use the terminal's typing time per letter
(1000 / `iComputersDisplayRateMenus`), since the decomp's interval call (`m_kGuessed` +0xe0) is not
resolved. The game delays good and bad by 250 ms; they play at once here.

**Every terminal sound is a flat UI sound.** Nothing in either game's records names these SOUNs
(the engine's menus play them by EditorID), and FO3 authors the hum and the power-down as 3D: hum
SNDX MinAttDist 20, MaxAttDist 6, StaticAttenuation 1366 (13.66 dB); power-down 30, 7, 396. Played
from the player as 3D sounds, the hum and power-down did not show in a recording while the clicks
and chimes did. The import gives every SOUN in `MENU_SOUNDS` (`sound_falloutnv.py`) the 2D output
model SOMDialogue2D (0x000B5183) and AudioCategoryUI (0x00064451), whatever its flags.

**New Vegas in a Tale of Two Wastelands install:** its own `Fallout - Sound.bsa` holds none of
these files (only `Fallout3 - Sound.bsa` does, 25 of them). The sound stage now takes them from
there ([referenced sounds](asset_convert_bsa.md#referenced-sounds)), the folder-valued ones
(enter: 3 files, single: 8) expanded to one ANAM per file.
