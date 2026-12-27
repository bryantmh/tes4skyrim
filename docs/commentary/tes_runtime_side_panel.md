# The Fallout panel beside the character sheet

**Code:** `tes_runtime/legacy/side_panel.cpp` (tabs, rows, radiation), `legacy/limb_page.cpp` (the Vault
Boy), `legacy/factions_page.cpp`, `legacy/radio.cpp`, `tools/generators/stats_side_panel.py` (its part of `Interface/morrowind_stats.swf`), rows from
`tes5_import/actors/custom_skill_items.py` and `tes5_import/actors/reputation_falloutnv.py`.

There is no Pip-Boy in the converted games. What its Status pages told stands right of the character
sheet instead, a tab each. A tab shows only where its data is loaded, so a game without Fallout has no
panel at all. The pages carry no "click here" labels: Fallout's own do not (user, 2026-12-26).

## <a id="limbs"></a>Limbs

The Vault Boy is Fallout's own art, read from the player's install when the runtime is packaged and laid
out as `menus/main/stats_menu.xml` places it, at 0.8 scale: a whole and a broken picture per limb, a
condition bar, "CRIPPLED" across a limb at nothing. His face is the health lost, in fifths (faces 0 to
4), and face 10 while a withdrawal (SPEL type 10) runs.

A click on a limb uses the chosen medicine on it, as on the Pip-Boy; a click on a medicine in the list
below chooses it, or uses it where it cannot be aimed (Hydra). What the limbs do is
[tes_runtime_limbs.md](tes_runtime_limbs.md).

## <a id="radiation"></a>Radiation

The rads on Fallout's own meter (0 to 1000), resistance, what the player takes in each second, the
sickness and the health it costs, then the medicines that only fight radiation (RadAway, Rad-X); a click
uses one. The numbers are [tes_runtime_radiation.md](tes_runtime_radiation.md)'s.

## <a id="factions"></a>Factions

Every New Vegas reputation with any fame or infamy, by name, as the Pip-Boy lists them, each with its
title; a click opens one, with what it thinks of the player. The values are
[tes5_import_reputation_falloutnv.md](tes5_import_reputation_falloutnv.md)'s. Fallout 3 has none.

## <a id="radio"></a>Radio

As on the Pip-Boy (`MapMenu::RefreshRadioList`): every station the player has found, by name; the one tuned
to is lit, one out of reach is faint and cannot be chosen. A click tunes to a station, a click on the one
heard turns the radio off. Both are heard at once, with the sheet still open. Once a second the runtime looks for new ones and says "<name> signal found."
with Fallout's sound, except at the first look of a game. The stations found are in the save. A station
tuned to falls silent out of reach (its global goes below 0) and is heard again within it.
How a station plays is [tes5_import_radio_falloutnv.md](tes5_import_radio_falloutnv.md)'s.

Two differences from Fallout: a station that was out of reach starts from its first line rather than
wherever its talk has got to, and nearing the edge of its reach adds no static.
