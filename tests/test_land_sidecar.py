"""The land sidecar behind the menus' Automatic design (tes5_import/record_types/land.py)."""

import json

import pytest

from tes5_import.record_types.land import write_land_sidecar


@pytest.mark.parametrize('header, masters, rules, game', [
    ('', [], 'falloutnv', 'falloutnv'), ('Source=Redguard', [], 'oblivion', 'redguard'),
    ('', ['FalloutNV.esm', 'Fallout3.esm'], 'falloutnv', 'fallout3'),
    ('', ['Oblivion.esm', 'Morrowind_ob.esm'], 'oblivion', 'morrowind')])
def test_a_plugin_with_cells_names_its_game(tmp_path, header, masters, rules, game):
    """The game is its rules' name, but for Redguard, Fallout 3 played by New Vegas's rules and Morroblivion by Oblivion's."""
    (tmp_path / '_HEADER.txt').write_text(header, encoding='utf-8')
    assert write_land_sidecar({'CELL': [{}]}, str(tmp_path / 'Game.esm'), str(tmp_path), masters, rules) == 1
    row = json.loads(next(tmp_path.rglob('Game.land.json')).read_text(encoding='utf-8'))
    assert (row['source'], row['game']) == ('Game.esm', game)


def test_a_plugin_without_cells_has_no_land(tmp_path):
    """An item mod owns no place the player can be in."""
    assert write_land_sidecar({'WEAP': [{}]}, str(tmp_path / 'Mod.esp'), str(tmp_path), [], 'oblivion') == 0
