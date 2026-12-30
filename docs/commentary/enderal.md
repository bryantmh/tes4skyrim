# Converted games inside Enderal Special Edition

**Code:** `core/gui/destinations.py`, `core/gui/enderal_nehrim.py`, `tools/release/enderal_files.py`, `tools/release/make_enderal_select_esp.py`,
`tools/release/make_enderal_nehrim_esp.py`, `tools/release/painted_map.py`, `tes_runtime/legacy/world_map.cpp`,
`EnderalGameSelect/`, `EnderalNehrim/`

Enderal replaces `Skyrim.esm` with its own file of the same name and adds `Enderal - Forgotten Stories.esm`. A converted
plugin whose only master is `Skyrim.esm` therefore loads in both games, and one output serves both: only the folder the
mods are installed into, the start mod and the body patch differ.

- [Installing for Skyrim and Enderal side by side](#install)
- [Records Enderal's Skyrim.esm lacks](#records)
- [The start mod: intercepting a new game](#new-game)
- [Enderal's character setup](#character-setup)
- [The stats window opens from the Hero Menu](#hero-menu)
- [Enderal's prologue keeps the player's items](#prologue)
- [Nehrim by Enderal's progression](#progression)
- [Trainers or training books](#training)
- [The world map](#world-map)

**Tested 2026-12-26** on the headless instance (Enderal's data on the 1.6.1170 exe, new games):

- The prompt offers Enderal and Nehrim; Nehrim's opening quest (MQ00, 20 cases) passed three runs. A fourth stopped at the
  lift: it rose while the case was still walking the player onto it, a gap in the case and not in Enderal.
- 610 EP at level 1 gave 402 Enderal EP and one Enderal level: +7 learning points, 0 crafting points, both games' counters equal.
- Training books: the teachers' quest stops and starts with the switch, 18 apprentice books are on sale three each, a restock
  brings them back, and reading one raised One-Handed from 15 to 16 for one learning point.
- The Elder Scroll led from Nehrim to Enderal's Quick Start prompt, race menu and meditation world, and back. Clothes, torch,
  diary and points came back at the end of the prologue (its last stage was set by console).
- Enderal picked at the prompt begins its own intro.
- With the attribute sheet on: level 2 opens Enderal's box, then the three attribute picks (Strength 50 to 51); gauntlets of
  Fortify Strength 6 give 57 while worn; Erodan's shrine raises Personality from 50 to 51. Enderal holds its box back during a fight.

Not tested: Enderal's own exe (1.7.104), a teacher's lesson, the MCM page opened by hand, levels past 2, and any quest after MQ00.

## <a id="install"></a>Installing for Skyrim and Enderal side by side

`destinations.py` lists the two games. Each has its own Vortex game id (`skyrimse`, `enderalspecialedition`), its own MO2
instance, and its own saved folders (`vortex.staging`/`mo2Path`, `vortex.stagingEnderal`/`mo2PathEnderal`). Install & play
shows the Skyrim/Enderal switch only when Enderal is found; the choice is saved as `installGame`. The installed marker
(`tesract.json`) sits in each manager folder, so a mod's state is tracked per game and it can be in either or both.

Which game each conversion is for is asked on Choose, which turns on the mods it needs there:
[core_gui.md](core_gui.md#play-in).

`ONLY_IN` names the mods made for one game. `TESGameSelect` overrides vanilla's MQ101, and the journal patch is built from
the user's Skyrim menus, so they are Skyrim's. `EnderalGameSelect` is Enderal's. Each game has its own body patch.
Everything else, `TESRuntime` included, is offered for both.

Shared mods has one Start mod and one Body patch, and builds a version of each for every game the answers on Choose name
(`loadorder_view.ACTION_GAME`); Install & play lists only the chosen game's.

<a id="body-patch"></a>**Enderal's body patch** (`output/Body Slots Patch (Enderal)`, `convert.py --modify-body-meshes
--patch-game enderal`) is Skyrim's tool run on Enderal's Data folder, `plugins.txt` and language. Without it a Nehrim
cuirass worn without greaves left the player with no legs. Over Enderal and its active plugins (2026-12-28) it splits 22
skin addons and gives 730 items the split slots. The plugin has the same name in both games, so only the folders differ.
The "Gauntlets in Skyrim and Enderal" setting covers Enderal's gauntlets too: 58 split, and 2 a script or quest names stay pairs.

MO2 names SKSE's program per game, so the title for "Play through MO2" is read from the instance's own list of programs
(`Mo2.skse_title`).

<a id="own-settings"></a>**Settings are copied, never hardlinked.** The runtime saves a setting by writing
`LegacyRuntime.ini` in place, so with that file hardlinked from one output, a setting changed in Enderal also changed
Skyrim's copy and the output's. An install now gives each game its own copy of every `SKSE/Plugins/**.ini`, breaks the
link an older install made, and leaves a copy that is already its own alone, since the player may have changed it. A
setting added later is read as its default until it is changed.

The Enderal scripts compile against the sources Enderal ships in `Data/ScriptsEnderal.zip`, unpacked once per version of
the zip into `temp/enderal_headers`. The compiler rejects a few of Enderal's own scripts, so the ones ours only call are
declared again as stubs in `EnderalGameSelect/headers` and `EnderalNehrim/headers`, which are searched first and never
shipped.

## <a id="records"></a>Records Enderal's Skyrim.esm lacks

The converted Nehrim uses about 495 records of `Skyrim.esm`. In Enderal's, 162 are the same, 309 have other contents, 2
are renamed and 22 are missing or another type. Of those 22, 13 are named only by the default object manager (DOBJ) and
four are real uses: `MapMarkerRefType`, `IsGuardFaction`, `HighPolyBookTest01`, `MagicAllegianceFaction`. The start mod
adds those four under Skyrim's own FormIDs.

**Assets** (2026-12-26): of the 143,928 meshes, textures, sounds and animations in Skyrim's archives, 75,408 are not in
Enderal's archives or loose files, nor in the converted Nehrim's. None is named by any of the 33,147 records of Nehrim's
that name files, nor by any of its 20,957 meshes and animations. The same search over the assets both games have finds
32 in the records and 42 in a twelfth of the meshes, so the zero is real. Enderal may still show another picture under
the same name; that was not compared.

DOBJ merges per entry, and Nehrim's is vanilla's except for the battle music. 26 of its entries differ from Enderal's,
which would replace Enderal's default objects, so the start mod loads after it and restores Enderal's entries, all but
the battle music.

## <a id="new-game"></a>The start mod: intercepting a new game

`EnderalGameSelect` is TESGameSelect's counterpart, and only one of the two belongs in a game. Its scripts extend
TESGameSelect's. Enderal starts a new game from its MQ101 (stage 10, `QF_MQ101.Fragment_332`); the mod's copy of that
quest points the fragment at `RunTakeover`, which asks which game to begin and runs Enderal's own fragment when the answer
is Enderal. TESGameSelect's holding cell does not exist in Enderal, so the mod has its own.

## <a id="character-setup"></a>Enderal's character setup

Enderal's prologue normally gives the player its leveling system. For another game's start, `GiveEnderalSystem` gives the
same: the Meditate shout, the first talent point and learning point, and the racial abilities, which are updated again
whenever the race menu closes.

<a id="attribute-sheet"></a>**The runtime's attribute sheet stays on, as in every other game.** Enderal raises the player's level
(`Game.SetPlayerLevel`), so `LegacyRuntime`'s three attribute picks follow Enderal's own level-up screen. The start mod
switched the sheet off for a few hours on 2026-12-26, which was wrong: every player attribute then reads 100. In Nehrim
that always gives NQ04's ring (`NQ04ArmaSCN` compares Intelligence with Strength), voids the +1 of the Erodan and Irlanda
shrines, and silences the attribute effects of 514 enchantments, 101 spells, 32 potions and 64 ingredients.

The attributes, Nehrim's symbols, bank balance and interest, and Nehrim's bounty are read in the pause menu's statistics
page ([journal statistics](morrowind_runtime.md#journal-statistics)) and in our stats window, which opens from the Hero Menu.

## <a id="hero-menu"></a>The stats window opens from the Hero Menu

**Code:** `tes_runtime/legacy/hero_menu.cpp`, `perks_button.cpp`, `stats_sheet.cpp`, `stat_tip.cpp` (`SkyrimSkillName`).

Enderal's DLL replaces the perks menu's opening call, so the Quick Stats key (H in Enderal, `/` in Skyrim) and the Tab
menu's skills entry open its Hero Menu (`HeroMenuPatch.cpp` in the `fs_src.zip` it ships). The perks menu never opens, so
our button and hotkey never showed. Now the CHARACTER button and C work over the Hero Menu as they do over the perks.

- **Known by its movie.** It opens under SkyUI's shared name `CustomMenu`, so the runtime looks for the movie's own clip,
  `_root.heromenu_mc`. Another mod's custom menu gets no button.
- **Esc and H close one window at a time.** Enderal's hook on MenuControls' input closes the Hero Menu on either, whatever
  lies over it. Ours is put over it the first time the Hero Menu opens, and takes the press while our window is open.
- **In the Skyrim design it fills the Hero Menu's frame** (`morrowind_stats-enderal-<icons>.swf`, `gen_sheet_swf.HERO_WINDOW`).
  It has no frame of its own: black panes cover what is inside that menu's frame and leave its divider showing. The movie
  holds an empty clip, `HeroFrame`, by which the runtime picks the second layout in `sheet_layout.h`. The other designs
  keep their own window over the Hero Menu.
- **No level there**, in any design: the Hero Menu shows it. Class and birthsign appear only once chosen, and with
  Nehrim's Enderal progression there is no class to choose.
- **Skill names are the running game's.** The window reads each skill's AVIF name (Skyrim.esm 0x44C to 0x45D), so Illusion
  is Psionics in Enderal. A renamed skill shows no description: Skyrim's would describe another skill, and some of
  Enderal's own are German in its English files. Its records and its Hero Menu differ on a few names (Smithing, Handicraft).

## <a id="prologue"></a>Enderal's prologue keeps the player's items

Enderal's prologue takes and resets what the player holds. A player who travels to Enderal from another game first would
lose it, so the travel script puts the items and points aside until `MQ01` reaches stage 5, and travel is refused while
the prologue runs.

## <a id="progression"></a>Nehrim by Enderal's progression

**Part of Nehrim's mod, with nothing to choose** (`core/gui/enderal_nehrim.py`). The files are built into
`output/Nehrim Enderal Progression`, which Install & play does not list. They need Enderal's records, so only Enderal's
share of `Nehrim.esm` holds them (its manual zip is `Nehrim.esm (Enderal).zip`). Installing Nehrim into Enderal builds them
first when their scripts or the converted Nehrim changed (5 seconds), and removes the separate mod builds of 2026-12-26 to
12-28 installed.

The plugin overrides no Nehrim record: converted script variables are public properties, so one quest
script redirects them while the game runs, which also keeps it working beside `Translation.esp`.

| | Nehrim | Enderal |
|---|---|---|
| EP for the next level | level x 600 (x 740 from 20, x 840 from 25, x 1080 from 30) | the rise of `level^1.655 x 395` over the level before, x 1.2 / 1.5 / 2.0 past 20 / 30 / 40 |
| Given per level | 7 learning points (10 the first time) | 1 talent, 5 learning and 4 crafting points |

Nehrim's own leveling is turned off. EP Nehrim awards becomes the same share of a level in Enderal, not the same number:
100 EP that fill a tenth of a Nehrim level fill a tenth of the Enderal level.

The mod also takes Nehrim's journal item (`1Tagebuch`) from the player. Its level-up button is dead there, Enderal's hero
menu shows EP and points, and no other script reads its pages. Its settings keep their defaults: night lights and distance
blur on, the underwater effect off.

## <a id="training"></a>Trainers or training books

A switch on the mod's MCM page ("Nehrim") picks one:

- **Trainers** (the default): Nehrim's teachers train skills for its learning points. Two crafting points gained in Nehrim
  become one learning point, so a level gives Nehrim's 7.
- **Training books**: Nehrim's teachers stop, and its merchants who deal in books sell Enderal's learning and crafting
  books; each tier appears from a set player level (1, 10, 20, 30), a value of ours, not Enderal's. Each tier is a form
  list: `AddItem` with a leveled list set to "use all" put a single random book in the chest.

## <a id="world-map"></a>The world map: Enderal's settings, Skyrim's, or a painting

**Code:** `tes_runtime/legacy/world_map.cpp`, `tools/release/painted_map.py`. Tested 2026-12-30 on the headless instance
(Enderal's data on the 1.6.1170 exe): Nehrim's painting and its 3D land, switched in one game, each opened and closed twice;
Vyn's map unchanged.

Enderal's map is a painting high over the land, seen straight from above. It is set up for every world:

- **Ini** (`[MapMenu]`): only level-32 object LOD, no map overlay, no depth blur, pitch fixed at 90, and other pan speeds.
- **`EnderalSE.dll`** (Flat Map Markers) replaces the call that places each marker on the screen and gives it the height
  100000.15625. A converted world's map camera is at 50000 to 80000, so its markers were behind it (none seen, even after
  `tmm 1`), and with no level-32 object tiles the land was bare.

The runtime decides each time the engine asks which world the map shows, which comes before it uses any setting:

| World | Map |
|---|---|
| Enderal's | Enderal's settings, untouched |
| A converted game's | Skyrim's settings (read from its exe) and markers at their real heights |
| One that a `<plugin>.worldmap.json` names | Its painting with Enderal's settings, or the land while the named global is not 0 |

<a id="map-prepared-ahead"></a>**A switch has the map prepared again.** The engine loads the locked levels' trees and
buildings ahead of time (`0x9883c0` on 1.6.1170), as a world loads, not as the map opens. Switched in the MCM, the map
opened once with bare land, still bare 16 seconds later, and was whole from the second opening on. It
prepares once per world, until `0x988380`, which it calls on leaving one. So a 250 ms tick calls both once the global no
longer matches the map prepared.

**Nehrim's painting** is its own map picture (WRLD `ICON`), laid over the cells its `MNAM` gives: 259 markers line up. The
MCM page switches it (`NehrimEnderalLandMap`, 0 = painting). It ships with the Enderal files only, so `Nehrim.esm` and its
LOD are the same in both games. The picture's labels are the ones in the converted texture.

<a id="painted-tile"></a>**The tile.** One level-32 `.bto` holds the picture and Enderal's table top; every other square of
the grid gets an empty tile. Nothing but Enderal's map shows that level. What a shape in it needs:

- **Segments** (`BSSegmentedTriShape`). The map's exit walks every object LOD shape's segments; a plain `NiTriShape`
  crashes it (`0x4fe9ba` on 1.6.1170, a null read).
- **Tangents.** The lighting shader's setup (`0x14ad010`) hides for good (flag bit 0) any shape that has neither tangents nor the
  model-space normals flag. Normals alone do not count. Nothing is logged for it, unlike for missing texture coordinates.
- **Normals facing down**, so the sun does not wash the picture out, with a glow of 0.6: mean color 181 against 183 in the
  source, the same at noon and at midnight.

On SE 1.5.97 and VR the addresses are proven from the exes; the map was not played there. VR's map places its markers
another way and Enderal's DLL has no VR address, so that one hook is left out on VR.
