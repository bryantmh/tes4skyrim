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
- Not covered: radios carried by an NPC (`SetNPCRadio`, 4 uses) and the static near the edge of a station's reach.

## <a id="songs"></a>Recordings

Every radio line's files are `sound/voice/<plugin>/TES4RadioVoice/TES4Radio_<INFO>_<response>.xwm`, whichever folder
Fallout kept them in. They carry no lip track: the runtime plays the files itself and could not open a `.fuz`. A song is a
line whose response names a sound; the importer lists each (`<esm>.radiosongs.txt` in the ledger) and the sound stage
encodes it as that line's file. The text of a song's line is a note to Fallout's writers and becomes a blank.

## <a id="commands"></a>Script commands

`SetBroadcastState` puts a station on or off the air; `PipBoyRadio tune <station>` tunes to it, `1` turns
the radio on, `0` and `PipBoyRadioOff` turn it off.
