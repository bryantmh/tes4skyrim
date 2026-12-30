# TESGameSelect: the new-game menu and the travel scroll

**Code:** `tools/release/make_game_select_esp.py`,
`TESGameSelect/scripts/source/*.psc`, `tests/test_game_select_esp.py`.
User-facing description: [TESGameSelect/README.md](../../TESGameSelect/README.md).

## <a id="records"></a>Records and FormIDs

The plugin masters only Skyrim.esm. Every converted game's form is resolved at
runtime through `Game.GetFormFromFile`, which takes the id within that game's
own file (the low 24 bits), so any subset of games loads in any order.

Own FormIDs are hand-assigned constants, never derived, so adding records
never moves an existing one:

| Range | Records |
|---|---|
| `0x800`–`0x807` | GLOB: one "installed" flag per converted game, Skyrim's, and `TESGS_CurrentGame` |
| `0x808` | GLOB: `TESGS_HasFallout3`, the eighth game's flag (after `TESGS_CurrentGame`, so no id moved) |
| `0x809`, `0x80A` | GLOB: `TESGS_HasRedguard`, `TESGS_HasMyarAranath` |
| `0x80F` | FLST of the new-game prompt variants |
| `0x810`… | MESG: 2^(gated games) prompt variants — the block GROWS with each game |
| `0xA00`–`0xA02` | QUST selector, QUST travel, BOOK scroll |
| `0xAFF` | FLST of the travel-menu variants |
| `0xB00`… | MESG: 2^(games) travel variants — also grows |

`test_no_two_records_share_a_formid` guards the growing blocks: going from four
gated games to five once ran the prompt block straight through the selector
quest.

## <a id="mq101-takeover"></a>The MQ101 takeover

The override is vanilla MQ101 read out of the installed Skyrim.esm, with our
script appended and two fragments retargeted. Nothing else changes: 54 aliases,
every other fragment and every log entry survive byte-identical.

**Its 11 texts are written in as text** (`MQ101_TEXTS`: the name, 3 journal entries, 7 objectives). Skyrim.esm
is localized and stores a 4-byte string id in each; our plugin is not, so until 2026-12-30 the game printed the ids'
bytes and Unbound showed unreadable glyphs. The mod is built on the player's PC, so the text is in the
language their Skyrim runs in (`core/skyrim_language.py`). Enderal's MQ101 has no text.

- **Stage 0, entry 0** (`Fragment_2`, gated `GetGlobalValue(MQQuickstart) == 0`,
  the real new-game path) runs `RunTakeover`. An earlier build APPENDED an
  unconditional entry instead; it ran alongside `Fragment_2`, so stage 10 still
  fired — title credits, cart audio, and a tug-of-war over the player.
- **Stage 10, entry 0** (`Fragment_4`, the opening itself) runs `RunOpening`,
  which parks the player's items in a vanilla empty chest
  (`TreasChestSmallEMPTYNoRespawn`, `000F8478`) placed in the holding cell,
  calls vanilla `Fragment_4` itself, then gives everything back. Vanilla's
  `RemoveAllItems` there strips the player base record's items (16 entries in
  Skyrim.esm `NPC_ 00000007`: iron armor, potions, 140 gold — kept only by a
  main-menu `coc`), and a player who begins Skyrim from another game must not
  lose their gear to it. Worn items come back unequipped.
- **The new-game takeover strips those base-record items itself**
  (`RemoveAllItems`, which keeps quest items such as the Elder Scroll), whichever
  game is chosen: they are all the player has, and neither a converted game's
  start nor the stage-10 wrapper would otherwise remove them. The strip runs
  AFTER the load and the menu. Run before the load, it missed what the player
  put on while loading: the iron helmet and gauntlets survived into Nehrim.
- 🛑 **MQ101 is never stopped.** It is Run Once (DNAM flags `0x0100`, bit 8 in
  xEdit's `wbDefinitionsTES5.pas`), so a stopped MQ101 can never be started
  again. An earlier build stopped it once another game was chosen, and the
  scroll's "Begin Skyrim" then did nothing. It stays running at stage 0, before
  the cart, until `BeginSkyrim` replays `Fragment_2`. A save from that build
  cannot begin Skyrim, and the scroll says so.
- **`Selecting`** is true from the prompt until the takeover has started the
  chosen game. `ChosenGame` reads Skyrim (0) meanwhile, and the travel quest's
  `Sync` adopted that as the current game once, so the menu offered "Return to
  Skyrim" in a game that began in Nehrim.

The menu is shown once, after the load: a `Message.Show()` issued during the
initial load is drawn over the main menu, bashed by the load screen and drawn
again — the "popup appears twice" bug. The selector is not Start Game Enabled
for the same reason: `OnInit` fires again on quest restart or when the plugin
is added to a save.

## <a id="opening-hold"></a>Openings that start themselves

Skyrim starts every Start-Game-Enabled quest of every loaded plugin on every
new game. Nehrim marks its opening that way (`Charactergen` 0002466E and `MQ00`
00000811, DATA.Flags 1): `CharGenQuest` sets its own stage 5 after five update
ticks, which moves the player into Nehrim's start cave, and Nehrim's
`GlobalplayerScript` sets `MQ00` stage 1 the first time it runs. Oblivion,
Morroblivion and both Fallouts leave their openings off the `.seq`; the TES3 games
wait for `CharGenState`.

The hold comes in two parts, because stopping a quest already in the journal
shows it failing:

- **`HoldOpeningMovers`**, every 0.1 s until the prompt shows: what would move
  the player. `Reset()` then `Stop()` on `Charactergen` (`Reset` does nothing
  on a stopped quest), and `Stop()` on the player-script quest below.
  `ParkPlayer` runs it on each tick, moves the player back if they left the
  holding cell, and lets the prompt show only after 10 ticks in a row loaded
  there. A single hold at the top of the takeover lost in game: Start Game
  Enabled quests start AFTER MQ101's stage 0, so Nehrim's `Charactergen` was
  not running yet, then moved the player 0.5 s later while the takeover waited
  for the load, and the prompt appeared in Nehrim.
- **`HoldOpeningsFor(game)`**, once the prompt closes: the movers again, plus
  `MQ00` only when the choice is not Nehrim. Holding `MQ00` before the choice
  made "Schatten und Licht" start, fail and start again when Nehrim was picked.

Background quests keep running. `BeginNehrim` restarts all three and sets
`MQ00` stage 1 itself, because the player script sets it only once and may
have spent that before the hold. None of the three is Run Once (all DNAM
`0x11`), so a restart always works.

Resetting `MQ00` alone lost a race in game: Nehrim's `GlobalplayerScript` polls
every 0.1 s with no running check, and its one-shot `TES4SetStage(MQ00, 1)`
STARTS the quest, so a first tick after the hold brought "Schatten und Licht"
straight back. The hold therefore also stops Nehrim's `TES4PlayerScripts` quest
(`0083563B`, derived from its EditorID), and stopping a quest cancels its
aliases' update registrations (CK wiki, `RegisterForSingleUpdate`). The travel
quest repeats the hold on every load until Nehrim is begun, which also repairs
a save whose opening slipped through.

## <a id="intro-movies"></a>Intro movies

**Code:** `asset_convert/video.py` (`intro_video`), `PlayIntro` in
`TESGameSelectQuest.psc`.

Morrowind, Oblivion and Fallout 3 play their intro from the engine on New Game,
not from a script, so scanning scripts for `PlayBink` never found them. The
game's own ini, beside its Data folder, names the movie:

| Game | Setting | Movie |
|---|---|---|
| Morrowind | `Morrowind.ini` `[Movies] New Game` (exe default `mw_intro.bik`) | `mw_intro.bik` |
| Arktwend, Myar Aranath | the same key in their own `Morrowind.ini` | `arktintro.bik`, `maintro.bik` |
| Oblivion, Nehrim | `sOblivionIntro` (exe default `OblivionIntro.bik`) | `OblivionIntro.bik` |
| Fallout 3 | `Fallout_default.ini` `sIntroMovie` | `Fallout INTRO Vsk.bik` |
| Morroblivion | its script's `SetStringIniSetting "SOblivionIntro:General\|mw_intro.bik"` | `mw_intro.bik` |
| New Vegas | none: its exe never reads the `sIntroMovie` it ships; `VCG00` plays `FNVIntro.bik` | `FNVIntro.bik` |
| Redguard | `MENU.INI` `movie_name[0]` ([its movies](asset_convert_redguard_movies.md)) | `INTRO.SMK`, made into Bink |

The movie ships as `Video/<plugin> Intro.bik` (`Oblivion.esm Intro.bik`),
because Oblivion and Nehrim both call theirs `OblivionIntro.bik`. Each
`Begin...` function plays it, skippable, before anything else of that game
happens, so the travel scroll's "Begin" shows it too.

### <a id="skipping"></a>Hold to skip

**Code:** `tes_runtime/legacy/movie_skip.cpp`, `skip_prompt.cpp`.

**Skyrim cannot skip a movie a script plays, with any key.** `PlayBink`'s `abInterruptible` only lets the loop
(slot 13 of `BGSMoviePlayer`, `0x631e50` on 1.6.1170) look at a flag that the player's input sink (`0x631ec0`) sets
on a fresh press of Activate. That sink is fed by the main thread's input poll, and the main thread waits for as
long as the movie plays. Measured on 2026-12-28 by marking the keyboard device's state from outside: 0 of 32 marks
were polled during Redguard's opening, 16 of 16 after it. (New Vegas polled the controls inside the loop,
`BGSMoviePlayer::UpdateMoviePlayback`.) This page used to say "Activate skips"; that rested on setting the flag from
outside, which no key press does.

So LegacyRuntime reads the key on the movie's thread, inside slot 13, and draws "Hold [E] to skip" on the movie's
frame after its picture (the one call to `0x1197050` in the loop's turn, `0x1195ca0`): menus stand still during a
movie. One second of holding ends it.

- The key is the player's own Activate binding, on the keyboard, the mouse or the controller, whichever was used
  last. In VR it is either hand's trigger: Activate is a different button on each kind of controller, and on the
  Vive's shared with teleporting.
- Nothing shows until a key or button is pressed (user, 2026-12-28); 2 seconds after every key is let go the prompt
  fades again. A key still down from the menu before the movie counts for nothing until it is let go: held on from
  the New Game choice, it skipped the opening unseen.
- It applies to every movie played with `abInterruptible`: the intros here, Redguard's movies, Morrowind's
  `PlayBink` with its skip flag, and a converted `playbink` whose script allows it
  ([flags](script_convert.md#playbink-flags)). Without LegacyRuntime a movie plays to its end.
- VR draws the movie on a 1024x1024 texture for the headset; the desktop mirror stands still meanwhile.

### <a id="letterbox"></a>Letterbox is off for every movie

`PlayBink`'s letterbox flag picks the scale: on, screen width / movie width;
off, screen height / movie height, centered (`MoviePlayer::ComputeRatio`,
`references/fnv_decomp/src/staging/blk_00ec0000_od.cpp`; the same in Skyrim in
game). On, a movie narrower than the screen loses its top and bottom: a 4:3
movie on 16:9, a 16:9 movie on 21:9. Off, a movie wider than the screen loses
its sides instead: a 16:9 movie on 16:10 loses 5% a side. 16:9 on 16:9 is the
same either way. Every caller passes off (user, 2026-12-25): the intros here,
converted `PlayBink` calls (`command_rows.py`), Redguard's `PlayMovie` and
LegacyRuntime's Morrowind `PlayBink`. The screen's shape is no input:
`GetINIInt` needs SKSE, which this plugin must not.

## <a id="starting-equipment"></a>Starting equipment

Starting a game adds and equips what that game's own player record carried,
and never clears the inventory; only the new-game takeover strips Skyrim's
base-record items (see [#mq101-takeover](#mq101-takeover)).

| Game | Items |
|---|---|
| Oblivion, Morroblivion | Oblivion.esm `NPC_ 00000007`: sack-cloth shirt/pants/sandals, wrist irons |
| Nehrim | Nehrim.esm `NPC_ 00000007`: vest, trousers, moccasins, torch, diary, MQ00 note |
| Morrowind | Morrowind.esm `Player`: `common_shirt_01`, `common_pants_01`, `common_shoes_01` |
| Arktwend | Arktwend's own `Player`: `common_robe_02_rr` plus the same three |
| Myar Aranath | its own `Player`: the same three (`MA_RoK_Eng v0001.esm`'s ids match Morrowind.esm's) |
| FalloutNV | nothing: `VCG00` stage 0 removes the Pip-Boy, the only thing its record carries |
| Fallout 3 | nothing: the player is born in `CG00`, and the CG quests hand out the vault suit and Pip-Boy as the years pass |
| Redguard | ITEM.INI's `player_total`: 52 gold and 5 of item 4, given by Redguard.esm's own `RGStart` (`TMRgStart`) |

The TES3 exporter drops the `Player` NPC record, so these came from the source
files. Arktwend's ids were read from an authored-mode export (the only mode it
may be built in — see
[tes4_export_morrowind.md](tes4_export_morrowind.md#masters)); its clothing
records hash to the same ids as Morrowind.esm's. The robe is equipped last so it
is the one worn.

## <a id="redguard"></a>Redguard

Redguard has no chargen quest. Its export writes `RGStart` (`QUST 009AEC6B`,
also the probe) and `RGStartMarker` (`REFR 00436EFC`, WORLD.INI's start: the
START map's marker 0, on Brennan's boat). `BeginRedguard` moves the player to
the marker and starts `RGStart`, which gives the starting inventory; START's
own translated scripts then play the opening when its cell loads. The race menu
follows at the docks, for a new character only
([the new character](tes4_export_redguard.md#new-character)). Both FormIDs are hashes of fixed export keys
(`qust:RGStart`, `place:0:0`), so they stay put across builds
([tes4_export_redguard.md](tes4_export_redguard.md#new-game)).

## <a id="default-race"></a>Default race

A new game's race menu opens on the race of that game's own player record
(NPC_ `player`), not on Skyrim's Nord. As the menu opens, `PickRace` moves its
list onto that race through the menu's own movie (`moveListUp` from the entry
before it), exactly what the player's pick does. `Actor.SetRace` before the menu
shows the right name but counts as a passing change: the menu then keeps the
race's stock head and never loads its first preset.

| Game | Authored race | Skyrim race |
|---|---|---|
| Oblivion | Imperial | ImperialRace |
| Morrowind, Morroblivion | Dark Elf | DarkElfRace |
| Myar Aranath | Imperial, named Halbelf (half-elf) | ImperialRace |
| Redguard | (Cyrus) | RedguardRace |
| Nehrim | Alemanne | NordRace |
| Arktwend | Nord | NordRace |
| New Vegas, Fallout 3 | Caucasian | NordRace |

Morroblivion's player is in `Morrowind-Morroblivion-Compatibility.esp` (`player`, race `000191C1`, Dark Elf);
`Morrowind_ob.esm` holds none. Myar Aranath's is `MA_RoK_1.00.ESM`'s: Darwin, race `Imperial`, which it renames
Halbelf. Its playable races are Dunkelelf, Halbelf and Mensch (`Nord`). The English `MA_RoK_Eng v0001.esm` still
holds Morrowind's own `player` (a Dark Elf Acrobat) and race names, so its record is not that game's choice.

`PickAddedPreset` then moves the preset slider to its last entry for Redguard, whose plugin adds Cyrus after
Skyrim's ten ([the new character](tes4_export_redguard.md#new-character)). Four things it depends on:

- The menu fills in the new race's sliders after `GetRace` already answers it: `sliderMax` stays 9 for a poll or
  more, then turns 10. The script waits for the added entry as long as the menu is open. A limit of 50 tries ran
  out at the test game's 20x, since the menu's own 600 ms delay before `ChangeRace` is real time.
- The slider list drops a selected row its tab does not show (`EntryMatchesFunc`), so `itemFilter` is the preset
  row's own `filterFlag` (4) while its callback runs.
- SKSE queues `UI.Invoke` but not `UI.Set*`. Each call is waited for by what it writes: `UpdateList` copies the
  row's `position` to `SelectedEntry.SliderInstance`, and `changedCallback` copies it back.
- With only Skyrim's ten presets it does nothing, and the menu stays on the race's first.

## <a id="two-wastelands"></a>Tale of Two Wastelands

TTW's scripts ask two globals which wasteland the player is in: `bInDCWasteland` and `bInNVWasteland`. Its own start menu
(`TTWStartScript`, on the main menu's new game) sets them, and a converted game never runs that. With both 0, no DLC of
either wasteland can begin (`DelayDLCRedux.esp` tests them too). `EnterWasteland` sets the pair when a Fallout game begins and
on every trip of the travel scroll; the train between the wastelands sets them itself.

`SkipVault101` does what that menu does for a Mojave start: Vault 101 is behind the player, who holds Dad's note and looks
for him, and Mojave Music Radio's country station is on. Beginning Fallout 3 takes it back, since the player is then born and
walks out of the vault. Without `TaleOfTwoWastelands.esm` neither does anything.

## <a id="travel-scroll"></a>The travel scroll

A BOOK carrying vanilla `DA04ElderScroll`'s bounds, model and inventory art
(read from Skyrim.esm at build time, so nothing ships but the ESP and scripts).
Its script opens the travel menu from `OnEquipped` for the player, the hook
vanilla `ElderScrollScript` uses (reading a book equips it). `Utility.Wait`
does not elapse while a menu is open, so the reading plays once the book and
inventory close.

`ReadScroll` is vanilla `ElderScrollScript.OnEquipped`'s reading away from the
Time-Wound, step for step, disassembled from the LE `Skyrim - Misc.bsa` copy:
menu controls off; if standing, `ForceFirstPerson`, `ElderScrollHandAttachArmor`
(`000F71DF`) worn, `IdleReadElderScroll` (`000EC9D0`), wait 1.05 s;
`OBJElderScrollBlindIn2D` (`0010A95A`), wait 0.5 s; `ShakeCamera(None, 0.5,
1.5)`; `FXReadElderScrollEffect` (`00044F20`) for 8.1 s;
`FXReadScrollsBlindImod` (`00044F3F`); wait 1 s and 2 s. The travel menu goes
here, where vanilla's reading ends, then `IdleStop` (`000E4242`), the hand
scroll removed, menu controls back, wait 1.9 s, `OBJElderScrollBlindOut2D`
(`0010A95B`). A first build forced third person and hooked `OnRead`, and the
idle never played. Controls return before any travel, so an opening that
disables them itself is not undone.

🛑 **Never compare a Papyrus array to `None`.** The bundled compiler emits
`cast ::temp, none` into an array-typed temp; the VM rejects it ("Cannot cast
from None to Bool[]") and the `array_create` into the same temp then fails
("Cannot create an array into a non-array variable"). That killed the first
build's travel menu before it opened. A Bool flag records whether the arrays
exist.

The travel quest is Start Game Enabled and listed in the `.seq`, so it also
starts on a save made before the scroll existed. Its alias `Scroll` creates the
book in alias `Player`'s inventory with the Quest Object flag (`FNAM 0x04`,
`ALCA 0x80000000 | alias`, as vanilla quest items are), so it cannot be dropped
or sold and survives `RemoveAllItems`.

A game begun with the console `coc` never runs the MQ101 takeover, so
`CurrentGame` stays -1 and no game counts as started. The scroll still opens:
every installed game reads "Begin", the spot the player leaves is not kept
(there is no current game to return to), and the pick becomes the current game.

Travel is Morrowind's Mark and Recall
([morrowind_runtime.md](morrowind_runtime.md#teleport-effects)) in plain
Papyrus, since the plugin must not need SKSE or the DLL: a heading marker
(`XMarkerHeading`, `00000034`) placed at the player holds the cell or
worldspace, position and facing, and `MoveTo` returns the player to it. One
marker is kept per started game and deleted once used. Beginning a game runs
that game's normal start without the race menu (the character already exists);
the game's own opening still runs, so a TES3 chargen or Doc Mitchell's
reflectron can still offer theirs. Travel is refused in combat and while
movement controls are off, which also covers every opening sequence.

## <a id="menu-variants"></a>Menu variants

A MESG button's text is fixed and `Message.Show()` returns only 0–9 (CK wiki),
so a menu holds at most 10 buttons. Two buttons per game ("Begin" and "Return
to") would need 17. Instead each game has one button and the whole menu comes
in one variant per started-game set (2^9 = 512), the script showing entry
`[startedMask]` of the FLST — the same device the new-game prompt uses for its
DESC, which carries no condition. Conditions still hide absent games and the
current one; a hidden button does not renumber the rest, so the returned index
is the game id and index 9 is "Stay". Nine games plus Stay fill the ten
buttons: a tenth game needs another way to fit (Show() returns 0–9).

The travel quest keeps one `started` flag and one return point per game, in
arrays whose size is a literal (`GAME_SLOTS`). A save made before a game was
added holds shorter arrays, so `EnsureArrays` copies them into full-size ones
on the next load; `test_scripts_size_their_arrays_to_the_game_count` keeps the
literals equal to the game count.

## <a id="id-migration"></a>Game numbering

The button index IS the game id, in the order Skyrim 0, Cyrodiil 1,
Vvardenfell 2, Nehrim 3, Arktwend 4, Mojave 5, Capital Wasteland 6, Stros M'Kai
7, Myar Aranath 8.

**One Vvardenfell.** Vanilla Morrowind and Morroblivion share button and id 2:
the two cannot be installed together, and the tenth game (Myar Aranath) needed
the button. Both keep their own `Has` global; the button is gated on either
(an OR-chained CTDA pair), and `BeginGame(2)` begins vanilla Morrowind, else
Morroblivion. The race menu still shows only for Morroblivion (a TES4 start).
ID version 2 is this numbering; version 1 had Morrowind 2, Morroblivion 3,
Nehrim 4, Arktwend 5, Mojave 6, Capital Wasteland 7, Stros M'Kai 8.
`RenumberedId` maps both older numberings, and the travel quest's
`MigrateArrays` moves its started flags and return points with it (two slots
landing on Vvardenfell merge; the extra return marker is deleted).

Fallout 3 (6) begins like New Vegas: `CG00` (`0001F388`)
stage 0 is its whole opening, which moves the parents and Doctor Li into
place, sets stage 5 (the birth) and moves the player to `CG00PlayerStartMarker`
(`00039562`); Doctor Li's gene projection later shows its own race menu.
Tale of Two Wastelands' `Fallout3.esm` (6 masters, `FalloutNV.esm` first) owns
the start marker (`06039562`) but not `CG00`: that is FalloutNV.esm's
`0001F388`, which FalloutNV.esm also carries in plain New Vegas. So the
selector looks `CG00` up in `Fallout3.esm`, then `FalloutNV.esm`, and detects
Fallout 3 by `CG01` (`00014E83`), which `Fallout3.esm` owns in both copies; the
`CG00` probe would hide the button under TTW. Saves
from the first numbering (Oblivion 1,
Morroblivion 2, Nehrim 3, FalloutNV 4, Morrowind 5, Arktwend 6) store
`ChosenGame` under it; `IdVersion` defaults to 0 on those saves and
`MigrateIds` renumbers once.

**Myar Aranath** (8) is SureAI's TES3 total conversion, converted from its
English translation `MA_RoK_Eng v0001.esm` (a master-less merge of the German
`ma_script_base.esm` + `MA_RoK_1.00.ESM`). It starts as vanilla Morrowind and
Arktwend do: its `Main` polls `CharGenState` (`006472DD`, also the probe).
