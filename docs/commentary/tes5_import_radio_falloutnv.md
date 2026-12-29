# Fallout's radio stations

**Code:** `tes4_export/record_types/radiation_falloutnv.py` (`emit_radio`, `emit_activator_deltas`), `dialog_misc.py`
(songs), `tes5_import/dialogue/radio_falloutnv.py` (stations), `radio_lines_falloutnv.py` (lines),
`radio_range_falloutnv.py` (who hears it, the world's radios, the runtime's rows), `TES4_Radio.psc` (script commands),
`asset_convert/audio/radio_songs_falloutnv.py`, `tes_runtime/legacy/radio.cpp` (what reaches the player),
`radio_talk.cpp` (what is said, and by which radios), `player_sound.cpp`.

## <a id="rules"></a>How Fallout's radio works

From the New Vegas decomp (`falloutradio.cpp`, `testopic.cpp`, `bgstalkingactivator.cpp`).

- **A station** is a talking activator (TACT) with record flag 17 (0x20000, Radio Station), placed in the
  world. Flag 28 (0x10000000) keeps it off the Pip-Boy; flag 30 (0x40000000) is Continuous Broadcast. It is
  heard while its reference is enabled and broadcasting (`SetBroadcastState`).
- **What it plays** is a conversation the station has with itself (`TESTopic::CreateConversation`,
  0x0061b440): the first line of the topic `RadioHello` that passes for the station; then one of that
  line's linked topics (`TCLT`), picked at random among those with a line that passes; and so on, at most
  100 lines. When a chain ends, a station on continuous broadcast starts a new one.
- **A line** plays its response's sound (TRDT's sound: a song, its `_mono` twin through a world radio) or
  else its voice file. Its result scripts run as the next line starts.
- **A world radio** is an activator whose `RNAM` names a station's TACT (220 placed in New Vegas, 136 in Fallout 3). It is
  on while its reference is open: using it opens and closes it (`FalloutRadio_ActivateRadio`), `XACT` flag 0x08 (Open by
  Default) places it on, and scripts such as `VintageRadioStartOnSCRIPT` switch it on as it loads.
- **Everything on a station says the same line at once** (`FalloutRadio::Update`, 0x00834260): each radio, the player's
  own too, starts the line's file at the time already passed. Lines are 50 ms apart. A station nobody listens to stands
  still. A world radio farther than 1.1 times its sound's reach is not played, nor is one on a station that does not
  reach the player.

## <a id="range"></a>Who hears it

`XRDO` on the placed station: a radius, a range type, a static percentage and a position reference
(`GetRadioStationsInRangeOfRef`, 0x004ff1a0).

| Type | Heard |
|---|---|
| 0 Radius | in the worldspace of the position reference (or the station), nearer than the radius; from an interior, by the length of the way through the doors, whatever worldspaces it crosses (Galaxy News Radio in Underworld) |
| 1 Everywhere | everywhere |
| 2 Worldspace and Linked Interiors | in the station's worldspace, and in interiors whose way to it crosses no other |
| 3 Linked Interiors | in the station's cell and interiors joined to it by doors alone |
| 4 Current Cell Only | in the station's cell |

Doors never move, so the converter walks them once and gives LegacyRuntime each station's worldspace,
place, radius and interiors (`radio.<station>.*` rows of `attributes_formid.txt`).

**Everywhere is everywhere in the station's own game.** Fallout knows no other worlds. LegacyRuntime takes the plugin that
made the player's cell or worldspace (`LayerOfFile`) and lets the station reach the player when the two are one game
(`LayersRelated`: one a master of the other, or a common master). Until 2026-12-28 it reached every world, so a new
character in Redguard's RGISLAND had already found Mojave Music Radio. The finds of such stations moved to
`radio|found everywhere` in the save; those an older save holds under `radio|found` count again once the player is in
their game, without a second notice.

### <a id="moved-stations"></a>Stations a script moves

**Code:** `tes5_import/dialogue/radio_moved_falloutnv.py`, `tes_runtime/legacy/radio.cpp`

JohnnyGuitar's `SetRadioBroadcastType`, `SetRadioPosRef`, `SetRadioRadius` and `SetRadioStatic` change `XRDO` in play.
`DelayDLCRedux.esp` uses them so a DLC's broadcast is heard only near where the DLC begins, not everywhere from the first
minute. The export turns them into a global per station
([why](tes4_export_falloutnv.md#station-settings)); the import walks the doors from the new place and writes a second reach,
`radio.moved.<n>.*`, in the plugin's own rows, naming the master's station. LegacyRuntime takes that reach while the global
is 0, everywhere while it is 1, and the authored one while it is below 0. `GetPipboyRadio == <station>` reads
`TES4RadioListened<station>`, which the runtime keeps once a second.

The walk needs the masters' doors and cells. Only the matching records are read from their exports, and only for a plugin
with such a global.

### <a id="masters-stations"></a>Stations whose records a master holds

Tale of Two Wastelands keeps Fallout 3's stations, topics, radios and songs (TACT, DIAL, ACTI, SOUN) in its `FalloutNV.esm`,
while `Fallout3.esm` places them and holds their lines. Until 2026-12-28 a station had to be the plugin's own record, so 20 of
the Capital Wasteland's 23 were missing, Galaxy News Radio and the Enclave's among them. A station belongs to the plugin
that gives it its first lines now, wherever it is placed (the Chinese Radio Beacon stands in TTW's `FalloutNV.esm`), and a
topic of a master's is split like a shared one. Lines a plugin adds to a station its masters speak for are not heard yet.

## <a id="playing"></a>How a converted station plays

LegacyRuntime holds the conversation, as Fallout's engine does; no scene, speaker or Papyrus update is involved. (Until
2026-12-27 a line was a Skyrim scene spoken by a bodiless activator beside the player. Papyrus stands still in a menu, so
a station clicked on the sheet was silent until the sheet closed, and one speaker could not serve the world's radios.)

- **One quest**, `TES4Radio`, owns every station's topics. The global `TES4RadioTuned` holds the station heard, counted
  from 1, or 0; `TES4RadioLast` the one heard last; `TES4RadioOn<station>` whether a station broadcasts.
- **A topic per station.** Fallout tells the stations' lines apart by a `GetIsID` condition on the line or its quest, over
  shared topics (`RadioHello`). The importer gives each station topics of its own holding only its lines and drops those
  conditions. Every other condition stays: it is what makes the news follow the quests.
- **The rows** `radio.line.<INFO>=<files>|<responses>|<topics>` of `attributes_formid.txt` say what a line plays and what
  may follow; `radio.<station>.hello` where the talk starts.
- **A line is picked by the engine** (`TESTopic`'s picker, id 25544), so conditions, Random and Say Once work as for any
  dialogue; the line's begin and end events (id 25616) mark it said and run its scripts. Of the topics that may follow,
  one with a line that passes is taken at random. With none, a station on continuous broadcast says its first line again
  and any other goes off the air.
- **A tenth of a second** is the longest a click waits: the runtime looks that often, in menus too.
- **A line said once** keeps the engine's Say Once. The said-once globals of a choice chain
  ([why](tes5_import_dialogue.md#said-once-retires-at-the-chain-end)) pass over radio lines, whose links are no choices.

- **A radio topic is never a choice.** Some topics of type Radio (7) belong to no station the importer finds (New Vegas 5,
  Fallout 3 18). They were written as top-level topics, so Sunny Smiles offered "RadioGoodbye" (2026-12-28). Their branch is
  now a normal one (`groups._branch_is_linked`).

## <a id="world-radios"></a>The radios in the world

`radio.<station>.speaker.<n>` and `.playing.<n>` list a station's placed radios, off and on at the start. What the player
switched is kept in the save (dialogue state `radio|switched`).

- **Its sound** is the station's `INAM`, else `AMLRadio`: reach, curve and static attenuation become an output model and a
  volume. Measured beside Chet's store radio (2026-12-27): peak 0.034 at the radio, 0.014 at 600 units, 0.0045 at 1200,
  0.0002 at 1750, reach 1800.
- **Loudness.** Fallout plays world radios on the effects volume and the player's at `fDefaultRadioVolume`, half of it. So
  both use a category under Skyrim's Effects slider that no menu pauses (`AudioCategoryUI`), the player's at 0.5. Under
  the Music slider they were about four times too quiet.
- **A song's `_mono` twin** is about 14 dB louder than the song, which is what the 13 dB of `AMLRadio` are for. Through the
  plain song a world radio peaked at 0.005. The sound stage writes the twin beside the line as `<line>_mono.xwm`, the song
  itself where Fallout has no twin.
- **One use, one switch.** `VintageRadioStartOnSCRIPT` passes the player's use on with `Activate`, and Skyrim runs its own
  activation as well, so the radio was switched off and on again. A radio's script leaves the `Activate` out
  ([the same rule for items](script_convert.md#an-item-is-picked-up-once)).
- Not covered: radios carried by an NPC (`SetNPCRadio`, 4 uses).

## <a id="static"></a>A weak signal

Only a station with a radius grows weak (`FalloutRadio::UpdateStations`, 0x00833d00): the signal is whole up to the outer
`XRDO` static percent of the radius (10 where it says 0, `fRadioStaticAtOuterRadiusPct`) and falls from there to nothing at
the edge. Black Mountain Radio (50000 units, 5 percent) is whole to 47500. New Vegas has 4 such stations, Fallout 3 fifteen,
Galaxy News Radio's own (80000, 40 percent) and the nine signals that are weak from their first step (100 percent) with them.

- **The station** plays at its volume times the signal; `UIRadioStaticLP` loops over it at `((100 - signal) / 100) ^ 0.75`
  (`PipboyUpdate`, 0x008331c0; `UpdateStation`, 0x00834260), on the player's radio and on each world radio.
- **Indoors** the distance is the way through the doors plus the walk from the nearest door it comes in by. The rows
  `radio.<station>.way.<cell>` give each door's place and length; the runtime adds the last leg ten times a second.
- **Lost and back.** Out of reach the radio says "<name> signal lost." with `UIRadioSignalLost`; back in reach it says the
  station was found and plays it again.
- **A station that ended** (not on continuous broadcast, nothing left to say) is static alone while tuned to.
- **The loop** is the file played again 250 ms before it ends, both plays at half their power: the engine call that plays a
  file takes no loop, and the file is noise from its first sample to its last.
- A world radio's static fades with distance as its station does. `UIRadioStaticLP` names no distances of its own.

## <a id="click"></a>The click of the list

Tuning in, and out, clicks: `UIMenuPrevNext`, the `clicksound` of `MM_ListMarkerTemplate`, which `map_menu.xml` gives the
station list in both Fallouts. Open: the user hears a tuning sound over the station's audio as one is selected in New
Vegas, and no source of it is found. `MapMenu`'s click handler and `FalloutRadio` name none, and `UIPipBoyTuner` is named by
no exe string, menu, script or line; `UIPipBoyStatic` is the burst of a page
turning (every second time), `UIRadioStaticLP` the static of a weak signal. The row `radio.click` names the click's SNDR,
a UI sound so that it is heard with the sheet open: about -20 dB over a song at -33 dB. A DLC's sidecar names neither this
nor `radio.found`, so its stations use those of its game.

## <a id="songs"></a>Recordings

Every radio line's files are `sound/voice/<plugin>/TES4RadioVoice/TES4Radio_<INFO>_<response>.xwm`, whichever folder
Fallout kept them in. They carry no lip track: the runtime plays the files itself and could not open a `.fuz`. A song is a
line whose response names a sound; the importer lists each (`<esm>.radiosongs.txt` in the ledger) and the sound stage
encodes it as that line's file. A sound that names a folder (Dead Money's radio click and the Auto-Doc's whirr) is one of the
folder's files at random in Fallout; a line has one recording here, so it is the first of them, always. The text of a song's line is a note to Fallout's writers and becomes a blank.

## <a id="commands"></a>Script commands

`SetBroadcastState` puts a station on or off the air; `PipBoyRadio tune <station>` tunes to it, `1` turns
the radio on, `0` and `PipBoyRadioOff` turn it off. `StartRadioConversation`, bare or naming `RadioHello`, puts a station on
the air: one without continuous broadcast begins its talk again, which is how the DLCs repeat their distress calls. Naming
another topic is told to LegacyRuntime ([below](#started-topics)). A station taken off the air stops at once and starts
over when it comes back; a radio tuned to it stays tuned (`SetBroadcastState`, FNV 0x008359e0).

Every plugin with stations has a quest `TES4Radio` of its own, and a script reaches the nearest one, so a plugin that
overrides a master's script (Tale of Two Wastelands, 10 such calls) sets a master's station by its global
`TES4RadioOn<station>` instead. `build_radio` binds that global for every script of the plugin; until 2026-12-28 nothing did, so
those calls failed on an empty property.

### <a id="started-topics"></a>A topic a script starts

`<station>.StartRadioConversation <topic>` ends what the station says and has it say that topic, on the air or not (FNV
0x00835be0). Four scripts of New Vegas and its DLCs use it, and the Overseer's broadcast in Fallout 3's `CG04`: when Raul
joins the player, Tabitha shouts "I won't let you have my Raul!" on Black Mountain Radio.

The importer reads the calls from the plugin's scripts and gives the station those topics too, with the lines that name no
other speaker, and writes a row `radio.<n>.start.<topic EditorID>` for each. The converted call sends the mod event
`LegacyRuntimeRadioStart` with the topic's EditorID. The runtime puts the station on the air and keeps the topic in the
save's dialogue state until somebody listens, since a station nobody hears stands still.
