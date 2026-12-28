# Whose battle music a fight plays

**Code:** `tes_runtime/legacy/battle_music.cpp`, `tes5_import/record_types/music.py` (`battle_music`,
`write_battle_sidecar`).

## <a id="problem"></a>Records cannot share it

The engine takes combat music from one default object (DOBJ `BTMS`), and each converted game points it at its own
Battle music type. The last game loaded wins: with Oblivion and Nehrim, 11 of 11 fights played Nehrim's, in Skyrim and
in Cyrodiil alike. Overriding Skyrim's `MUSCombat` with more tracks would not share it either: `BGSMusicType::Load`
(0x321a80 on 1.6.1170) writes `TNAM` over the list from index 0 and sets its count, so an override replaces the list
and the last one wins again. Two games that are not each other's masters cannot name each other's tracks.

## <a id="lists"></a>What the runtime does

Each import writes `<plugin>.battlemusic.json`: the plugin, and the Battle music type its lands' fights play (its own,
else its nearest master's). Once the data is loaded, the runtime reads the tracks of `MUSCombat` and of each type named,
and twice a second gives every one of them the list wanted, so it does not matter which one the default object names. A
combat music type added by another mod is left alone.

- The list is the type's `BSTArray` of tracks (+0x50 of the form; +0x30 of the `BSIMusicType` at +0x20), pointed at a
  list the runtime keeps for as long as the game runs.
- The engine plays a cycling type in a shuffled order of track numbers (+0x18, count +0x28). The runtime empties it and
  calls the type's own reset (virtual 6), which makes and shuffles a new one of the new length.
- A type whose music is playing, paused or fading (status 1 to 3) is not touched; the next tick tries again. Neither is
  one with flag 0x10 (+0x08): its fight is over, but the music manager still holds it, and lets go only once it sees
  status 4 (0x11984b0). Reset in between, the type read as not started, the manager started it again instead of
  removing it, and later fights were silent (2 of 8 fights that followed a crossing at that moment).
- The current track's number (+0x14) goes back to 0, since the old one can be past the end of a shorter list.

The fields and the virtual's slot are the same on 1.5.97, 1.6.1170, 1.7.104 and VR.

## <a id="setting"></a>The setting

`[Music] BattleByLand` (MCM: "Battle Music by Land"). 0: every game's tracks and Skyrim's take turns in
every fight. 1, the default: a fight plays only the music of the game whose land the player is in. The land is the plugin that made
the player's worldspace, or indoors the cell; a plugin with no sidecar is Skyrim's.
