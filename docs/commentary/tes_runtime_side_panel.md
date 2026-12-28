# The character sheet's page of topics

**Code:** `tes_runtime/legacy/sheet_page.cpp` (what each topic says), `legacy/sheet_view.cpp` (drawing, mouse and keys),
`legacy/limb_page.cpp` (the Vault Boy), `legacy/factions_page.cpp`, `legacy/radio.cpp`, `tools/generators/gen_sheet_swf.py`
and `sheet_doll.py` (`Interface/morrowind_stats.swf` and `legacy/sheet_layout.h`), rows from
`tes5_import/actors/custom_skill_items.py` and `tes5_import/actors/reputation_falloutnv.py`.

Left are the attributes, level, class and birthsign; right is a page with a tab a topic: Condition, Standing, Records,
Radio. The design and its reasons are [the plan's](../plans/character_sheet.md#redesign).

## <a id="page"></a>One page every feature fills

A feature adds `Line`s (name, value, tip, meter, click) to a topic in `kSources`; it draws nothing itself. The view shows
12 lines, scrolls the rest, lights a line that does or tells something, and hides a topic with nothing in it. The page
before it had 21 fixed rows and dropped the rest without a word.

- **Standing** is grouped by kind: Reputation, Factions, Bounty. A line names its game only when another game has one of
  the same name.
- **Records** is grouped by game when more than one has any. A heading opens and closes on a click.
- **Everything shown is compared as text ten times a second** and drawn again only when it differs.
- **Up, Down, Left and Right** (the arrow keys and the D-pad) move the highlight, whose box hangs from its row; Accept
  uses the highlighted line, or clicks at the pointer once the mouse has moved again.

## <a id="limbs"></a>Limbs

The Vault Boy is Fallout's own art, read from the player's install when the runtime is packaged and laid
out as `menus/main/stats_menu.xml` places it, at 0.8 scale: a whole and a broken picture per limb, a
condition bar, "CRIPPLED" across a limb at nothing. His face is the health lost, in fifths (faces 0 to
4), and face 10 while a withdrawal (SPEL type 10) runs.

**A limb answers the pointer exactly when the Pip-Boy's does** (`StatsMenu::DoEnter` 0x007dc1b0, `SetTileFlashing`
0x007dc040): only while its condition is under 100% and a medicine for it is carried. At full health nothing
happens, in New Vegas either. Pointing at it flashes the limb and its meter (opacity full to none and back, once
a second) and plays `UIPipBoyHighlight`; moving off stops it. The meters themselves are not targets.

A click on that limb uses the chosen medicine on it; a click on a medicine in the list
below chooses it, or uses it where it cannot be aimed (Hydra). What the limbs do is
[tes_runtime_limbs.md](tes_runtime_limbs.md).

## <a id="radiation"></a>Radiation

The rads on Fallout's own meter (0 to 1000), resistance, what the player takes in each second, the
sickness and the health it costs, then the medicines that only fight radiation (RadAway, Rad-X); a click
uses one. The numbers are [tes_runtime_radiation.md](tes_runtime_radiation.md)'s.

## <a id="factions"></a>Factions

Every New Vegas reputation with any fame or infamy, by name, as the Pip-Boy lists them, each with its
title and, pointed at, what it thinks of the player. The values are
[tes5_import_reputation_falloutnv.md](tes5_import_reputation_falloutnv.md)'s. Fallout 3 has none.

## <a id="radio"></a>Radio

As on the Pip-Boy (`MapMenu::RefreshRadioList`): every station the player has found, by name; the one tuned
to is lit, one out of reach is faint and cannot be chosen. A click tunes to a station, a click on the one
heard turns the radio off. Both are heard at once, with the sheet still open, and each makes the click of the
Pip-Boy's list ([which one](tes5_import_radio_falloutnv.md#click)). Once a second the runtime looks for new ones and says "<name> signal found."
with Fallout's sound, except at the first look of a game. The stations found are in the save. A station
tuned to falls silent out of reach (its global goes below 0) and is heard again within it.
How a station plays is [tes5_import_radio_falloutnv.md](tes5_import_radio_falloutnv.md)'s.

One difference from Fallout: a station that was out of reach starts from its first line rather than
wherever its talk has got to. Near the edge of its reach it fades under
[static](tes5_import_radio_falloutnv.md#static).

## <a id="waveform"></a>The waveform

Right of the stations stands the Pip-Boy's waveform (`legacy/radio_wave.cpp`, `tools/generators/sheet_wave.py`): Fallout's
`wave.dds` moving between two tick meters while the radio plays, a flat line while it is off or its station is lost. The
layout is `map_menu.xml`'s `MM_WaveformRect` (350 square) at 300. The motion is `MapMenu::UpdateWaveform`'s (FNV
0x0079c0c0): one of `radiowave.nif`'s three clips (Forward, Backward, Left), each sliding the texture an eighth of its
width in a second, changed for a random one every 750 ms, and beside it a jump of a tenth of the texture a frame
(`fTexScrollX`), which makes it flicker as it does on the Pip-Boy. It does not follow the sound; Fallout's does not either.

The movie holds the wave as a strip under a mask, and the plugin sets the strip's `_x` each frame. What the NIF's height
is on the Pip-Boy's screen is not in the menu's file: here the highest wave reaches the box's top and the wave's base is on
the menu's base line. Without a Fallout install the movie has none of it.
