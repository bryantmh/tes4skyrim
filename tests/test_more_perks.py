"""The More Perks trees: the framework's files, LegacyRuntime.esp's perks, the skies, and a Fallout plugin's own perks.

See: docs/plans/more_perks.md
"""

import json
import re
import struct

import pytest

from asset_convert.nif.sse_nif import read_nif
from asset_convert.sources.skyrim_assets import get_asset_bytes
from tes5_import.actors import custom_skill_items
from tes5_import.actors import perks_falloutnv as perks
from tes5_import.actors.perk_stars import STARS
from tes5_import.record_types import magic
from tools.generators import gen_perk_domes as domes
from tools.generators import gen_perk_tiles as tiles
from tools.release import more_perks


class _Writer:
    """Keeps the records written, by signature."""

    masters = ()

    def __init__(self):
        """Start with no records."""
        self.records = {}

    def derive_formid(self, sig, key):
        """A stable id per key."""
        return 0x01800000 + sum(ord(c) * (i + 1) for i, c in enumerate(sig + key))

    def add_record(self, sig, record):
        """Keep `record`."""
        self.records.setdefault(sig, []).append(record)


def _menus() -> dict:
    """{menu: its file}."""
    return {name: more_perks.menu_file(i) for i, name in enumerate(more_perks.MENUS)}


def test_every_star_is_reachable_and_on_the_tree_once():
    """Every star's prerequisites are earlier stars of its own skill, and no key repeats."""
    seen = {}
    for star in STARS:
        assert star.key not in seen
        assert all(seen.get(key) == star.skill for key in star.after.split(',') if key), star.key
        assert list(star.skills) == sorted(star.skills)
        seen[star.key] = star.skill
    assert set(seen.values()) == set(more_perks.SKILLS)


def test_menu_files_link_only_stars_they_hold():
    """Each menu lists its skills in order, and a link never names a star the menu leaves out."""
    for name, menu in _menus().items():
        assert [skill['id'] for skill in menu['skills']] == [f'Legacy{skill}' for skill in more_perks.MENUS[name][0]]
        for skill in menu['skills']:
            ids = {node['id'] for node in skill['nodes']}
            assert all(link in ids for node in skill['nodes'] for link in node['links'])
            assert all(0 <= node['y'] < 5 for node in skill['nodes'])


def test_only_new_vegas_shows_new_vegas_stars():
    """Cowboy needs a weapon list Fallout 3 lacks; Pyromaniac's list is in both games."""
    menus = _menus()
    held = {name: {node['id'] for skill in menu['skills'] for node in skill['nodes']} for name, menu in menus.items()}
    assert 'Cowboy' in held['LegacyNewVegas'] and 'Cowboy' not in held['LegacyFallout3']
    assert 'Pyromaniac' in held['LegacyFallout3']
    assert held['LegacyMorrowind'] == {star.key for star in STARS if star.skill == 'Unarmored'}


def test_forms_named_are_written():
    """Every form a menu or the runtime's table names is a record of LegacyRuntime.esp."""
    records = b''.join(more_perks.perk_records().values())
    text = json.dumps(_menus()) + '\n'.join(more_perks.runtime_rows())
    for fid in re.findall(r'LegacyRuntime\.esp\|([0-9A-F]{6})', text):
        assert struct.pack('<I', 0x01000000 | int(fid, 16)) in records, fid


def test_a_dome_has_a_point_and_picture_per_tree():
    """Six trees stand at even angles, with one more point 20 degrees from the first for the camera; the flight stays."""
    vanilla = get_asset_bytes(domes.VANILLA_DOME)
    if not vanilla:
        pytest.skip('no Skyrim to read the sky from')
    root = read_nif(domes.dome(vanilla, tuple(more_perks.SKILLS))).roots[0]
    names = [bytes(block.name) for block in root.tree() if hasattr(block, 'flags') and hasattr(block, 'name')]
    assert sorted(n for n in names if n.startswith(b'Point')) == [b'Point%02d' % i for i in range(7)]
    assert sorted(n for n in names if n.startswith(b'cImage')) == [b'cImage%02d' % i for i in range(6)]
    assert b'CameraPosition' in names
    listed = {bytes(entry.name) for entry in root.controller.object_palette.objs}
    assert b'CameraPosition' in listed and b'Point17' not in listed


def _fallout_records() -> dict:
    """A gun on the cowboy list, a robot, and the game's own Finesse."""
    return {'FLST': [{'FormID': '00000F01', 'EditorID': 'PerkCowboyWeapons', 'LNAM[0]': '00000A01'}],
            'WEAP': [{'FormID': '00000A01', 'DNAM.Skill': '41'}, {'FormID': '00000A02', 'DNAM.Skill': '34'}],
            'CREA': [{'FormID': '00000C01', 'DATA.CreatureType': '6'}, {'FormID': '00000C02', 'DATA.CreatureType': '0'}],
            'PERK': [{'FormID': '00000D01', 'EditorID': 'Finesse'}, {'FormID': '00000D02', 'EditorID': 'Lawbringer'}]}


def test_fallout_plugin_holds_its_own_perks():
    """Weapons carry their groups' keywords, robots theirs, and a source perk keeps its FormID."""
    writer = _Writer()
    records = _fallout_records()
    try:
        perks.create_perks(writer, None, records, None, True)
        cowboy, laser = (perks.weapon_perk_keywords(rec) for rec in records['WEAP'])
        assert len(cowboy) == 3 and len(laser) == 2
        assert perks.robot_keyword(records['CREA'][0]) and not perks.robot_keyword(records['CREA'][1])
        assert perks.is_converted_perk(0x0D01) and not perks.is_converted_perk(0x0D02)
        rows = perks.perk_rows('FalloutNV.esm', [])
        assert 'perk.finesse.0=FalloutNV.esm|00000D01' in rows
        assert any(row.startswith('perk.cowboy.0=') for row in rows)
        assert not any(row.startswith(('perk.plasmaspaz', 'perk.rapidreload')) for row in rows)
    finally:
        perks.create_perks(writer, None, {}, None, False)
    assert perks.perk_rows('FalloutNV.esm', []) == []


def test_only_a_stimpak_trains_medicine(monkeypatch):
    """The least a Stimpak's conditioned variants heal is its experience; food that heals pays nothing."""
    sources = {1: {'DATA.Archetype': '34', 'DATA.ActorValue': '16'}, 2: {'DATA.Archetype': '0', 'DATA.ActorValue': '16'}}
    monkeypatch.setattr(magic, 'code_to_fid', {'RestoreHealthStimpak': 1, 'RestoreHealth': 2})
    monkeypatch.setattr(custom_skill_items, 'code_to_fid', magic.code_to_fid)
    monkeypatch.setattr(custom_skill_items, 'source_record', sources.get)
    stimpak = {'FormID': '00015169', 'EffectCount': '3', 'Effect[0].EFID': 'RestoreHealth', 'Effect[0].Magnitude': '5',
               'Effect[1].EFID': 'RestoreHealthStimpak', 'Effect[1].Magnitude': '30',
               'Effect[2].EFID': 'RestoreHealthStimpak', 'Effect[2].Magnitude': '36'}
    apple = {'FormID': '00015196', 'EffectCount': '1', 'Effect[0].EFID': 'RestoreHealth', 'Effect[0].Magnitude': '5'}
    assert custom_skill_items.heal_rows([stimpak, apple], 'FalloutNV.esm', []) == [
        'heal.medicine=FalloutNV.esm|00015169|30']
    sources[1]['DATA.Archetype'] = '35'
    assert custom_skill_items.limb_rows([stimpak, apple], 'FalloutNV.esm', []) == [
        'limb.medicine=FalloutNV.esm|00015169']


def test_a_perk_of_an_absent_dlc_leaves_no_gap():
    """Without Dead Money, New Vegas loses its one perk, and every other star keeps its place and its links."""
    index = list(more_perks.MENUS).index('LegacyNewVegas')
    whole, less = (more_perks.menu_file(index, missing) for missing in (frozenset(), frozenset({'DeadMoney.esm'})))
    stars, left = ({node['id']: (node['x'], node['y']) for skill in menu['skills'] for node in skill['nodes']}
                   for menu in (whole, less))
    assert set(stars) - set(left) == {'NVDLC01AndStayBack'}
    assert all(stars[key] == place for key, place in left.items())
    assert all(link in left for skill in less['skills'] for node in skill['nodes'] for link in node['links'])


def test_every_fallout_perk_has_a_picture_and_a_cell():
    """The atlas holds each Fallout star's picture once, and a menu's cells follow its own order."""
    fallout = [star.key for star in STARS if star.skill != 'Unarmored']
    assert set(tiles.PICTURES) == set(fallout) and len(set(tiles.CELLS.values())) == len(fallout)
    assert max(tiles.CELLS.values()) < tiles.ATLAS_SIDE ** 2
    unarmored = next(star.key for star in STARS if star.skill == 'Unarmored')
    rows = tiles.cell_rows({'M': [[unarmored], ['GunNut', 'Commando']]})
    assert rows == [f"cells.m.1={tiles.CELLS['GunNut']},{tiles.CELLS['Commando']}"]


@pytest.mark.parametrize('path, make', [(tiles.VANILLA_STAR, tiles.star_model), (tiles.VANILLA_LINE, tiles.line_model)])
def test_a_tile_model_plays_in_every_sequence(path, make):
    """Our shapes are hidden until the runtime shows them, and each track names the variable its controller drives."""
    vanilla = get_asset_bytes(path)
    if not vanilla:
        pytest.skip('no Skyrim to read the model from')
    root = read_nif(make(vanilla)).roots[0]
    ours = [block for block in root.tree() if bytes(getattr(block, 'name', b'')) in (b'TileSize', b'Wire:0')]
    assert len(ours) == 1 and ours[0].flags & 1
    for sequence in root.controller.controller_sequences:
        tracks = [t for t in sequence.controlled_blocks if bytes(t.node_name).startswith((b'Tile', b'Wire'))]
        assert tracks, sequence.name
        for track in tracks:
            if hasattr(track.controller, 'type_of_controlled_variable') and b'Float' in bytes(track.controller_type):
                assert int(track.variable_1) == track.controller.type_of_controlled_variable


def test_only_a_mixed_sky_starts_without_its_glass():
    """Morrowind alone has no glass; beside Unarmored it starts clear for the runtime to light; else it is lit."""
    vanilla = get_asset_bytes(domes.VANILLA_DOME)
    if not vanilla:
        pytest.skip('no Skyrim to read the sky from')
    lit = {}
    for skills in (('Unarmored',), ('Unarmored', 'Guns'), ('Guns', 'Science')):
        blocks = {bytes(getattr(b, 'name', b'')): b for b in read_nif(domes.dome(vanilla, skills)).roots[0].tree()}
        lit[skills] = blocks[b'Glass'].bs_properties[0].emissive_color.a if b'Glass' in blocks else None
        assert (b'Sign01' in blocks) == (len(skills) == 2)
    assert list(lit.values()) == [None, 0.0, 1.0]
