"""The More Perks trees: the runtime's files, LegacyRuntime.esp's perks, the skies, and a Fallout plugin's own perks.

See: docs/plans/more_perks.md
"""

import json
import math
import re
import struct

import pytest

from asset_convert.nif.sse_nif import read_nif
from asset_convert.sources.skyrim_assets import get_asset_bytes
from tes5_import.actors import custom_skill_items
from tes5_import.actors import perks_falloutnv as perks
from tes5_import.actors.perk_stars import ASKS, STARS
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
    """Every wire joins two stars of one skill, and no key repeats."""
    seen, skills = {}, {star.key: star.skill for star in STARS}
    for star in STARS:
        assert star.key not in seen
        assert all(skills.get(key) == star.skill for key in star.after.split(',') if key), star.key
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
    """Seven trees stand at even angles, with one more point 20 degrees from the first for the camera; the flight stays."""
    vanilla = get_asset_bytes(domes.VANILLA_DOME)
    if not vanilla:
        pytest.skip('no Skyrim to read the sky from')
    root = read_nif(domes.dome(vanilla, tuple(more_perks.SKILLS))).roots[0]
    names = [bytes(block.name) for block in root.tree() if hasattr(block, 'flags') and hasattr(block, 'name')]
    assert sorted(n for n in names if n.startswith(b'Point')) == [b'Point%02d' % i for i in range(8)]
    assert sorted(n for n in names if n.startswith(b'cImage')) == [b'cImage%02d' % i for i in range(7)]
    assert b'CameraPosition' in names
    listed = {bytes(entry.name) for entry in root.controller.object_palette.objs}
    assert b'CameraPosition' in listed and b'Point17' not in listed


def _fallout_records() -> dict:
    """A gun on the cowboy list, a robot, and the game's own Finesse."""
    return {'FLST': [{'FormID': '00000F01', 'EditorID': 'PerkCowboyWeapons', 'LNAM[0]': '00000A01'},
                     {'FormID': '00000F03', 'EditorID': 'TheProfessionalWeaponsList', 'LNAM[0]': '00000A02'}],
            'WEAP': [{'FormID': '00000A01', 'DNAM.Skill': '41', 'EditorID': 'WeapNVServiceRifle'},
                     {'FormID': '00000A02', 'DNAM.Skill': '34'}],
            'MISC': [{'FormID': '00031944', 'EditorID': 'SpareParts'}],
            'CREA': [{'FormID': '00000C01', 'DATA.CreatureType': '6'}, {'FormID': '00000C02', 'DATA.CreatureType': '0'}],
            'PERK': [{'FormID': '00000D01', 'EditorID': 'Finesse'}, {'FormID': '00000D02', 'EditorID': 'Lawbringer'},
                     {'FormID': '00000D03', 'EditorID': 'RoboticsExpert', 'Spared[0]': '00000C09'},
                     {'FormID': '00000D04', 'EditorID': 'LeadBelly'}]}


def test_fallout_plugin_holds_its_own_perks():
    """Weapons carry their groups' keywords, robots theirs, and a source perk keeps its FormID."""
    writer = _Writer()
    records = _fallout_records()
    try:
        perks.create_perks(writer, None, records, None, True)
        cowboy, laser = (perks.weapon_perk_keywords(rec) for rec in records['WEAP'])
        assert len(cowboy) == 4 and len(laser) == 3
        assert perks.creature_perk_keyword(records['CREA'][0]) and not perks.creature_perk_keyword(records['CREA'][1])
        assert perks.is_converted_perk(0x0D01) and not perks.is_converted_perk(0x0D02)
        rows = perks.perk_rows('FalloutNV.esm', [])
        assert 'perk.finesse.0=FalloutNV.esm|00000D01' in rows
        assert any(row.startswith('perk.cowboy.0=') for row in rows)
        assert not any(row.startswith(('perk.nvdlc01junkrounds', 'perk.rapidreload')) for row in rows)
    finally:
        perks.create_perks(writer, None, {}, None, False)
    assert perks.perk_rows('FalloutNV.esm', []) == []


def test_a_robot_may_be_shut_down_and_a_spared_one_not():
    """Robotics Expert offers its choice at any robot but the ones its own record leaves out, and names its script."""
    writer = _Writer()
    try:
        perks.create_perks(writer, None, _fallout_records(), None, True)
        robotics = next(rec for rec in writer.records['PERK'] if struct.unpack_from('<I', rec, 12)[0] == 0x0D03)
    finally:
        perks.create_perks(writer, None, {}, None, False)
    assert b'DATA\x03\x00\x0e\x09\x02' in robotics and b'EPF2\x0b\x00Deactivate\x00' in robotics
    assert robotics.count(b'LegacyRobotShutdown') == 3 and b'Fragment_0' in robotics
    conditions = {struct.unpack_from('<H2xI', at, 14) for at in _ctdas(robotics)}
    assert {(72, 0x0C09), (45, 0x14), (286, 0)} <= conditions


def test_certified_tech_finds_parts_on_robots():
    """Its critical hits ask for a robot as the target, and its list has the parts New Vegas has."""
    writer, records = _Writer(), _fallout_records()
    try:
        perks.create_perks(writer, None, records, None, True)
        tech = next(rec for rec in writer.records['PERK'] if b'TES4PerkNVDLC04CertifiedTechPerk' in rec)
        robot = perks.creature_perk_keyword(records['CREA'][0])
    finally:
        perks.create_perks(writer, None, {}, None, False)
    parts = next(rec for rec in records['LVLI'] if rec['EditorID'] == 'TES4CertifiedTech')
    assert parts['EntryCount'] == '2' and parts['LVLF.Flags'] == '4' and parts['LVLD.ChanceNone'] == '15'
    asked = [struct.unpack_from('<H2xI', at, 14) for at in _ctdas(tech)]
    assert asked.count((560, robot)) == 2 and struct.pack('<f', 25.0) in tech


def test_stars_of_recipes_alone_are_marked():
    """The runtime leaves out a star that only unlocks recipes while no loaded game has it; nothing hangs from it alone."""
    marked = {node['id'] for menu in _menus().values() for skill in menu['skills'] for node in skill['nodes']
              if node.get('recipes')}
    assert marked == {'NVDLC01JunkRounds', 'NVDLC05MadBomber'}
    assert all(set(star.after.split(',')) - marked for star in STARS)


def test_eye_for_eye_counts_five_limbs():
    """Each of the five limbs the runtime counts adds a tenth."""
    star = next(star for star in STARS if star.key == 'NVDLC02EyeForEye')
    counts = [struct.unpack_from('<f', at, 10)[0] for at in _ctdas(more_perks._perk(star, 0))
              if struct.unpack_from('<I', at, 18)[0] == more_perks.FID_CRIPPLED]
    assert counts == [1.0, 2.0, 3.0, 4.0, 5.0]


def test_lead_belly_halves_what_food_and_drink_add(monkeypatch):
    """A food's rads are one of two entries by the perk; a chem's, or any other effect of a food, stays one."""
    monkeypatch.setattr(perks, 'moves_rad_level', lambda code: code == 'Rads')
    food, chem = {'ENIT.Flags': '2'}, {'ENIT.Flags': '4'}
    try:
        perks.create_perks(_Writer(), None, _fallout_records(), None, True)
        doses = perks.food_doses(food, 'Rads')
        assert [share for share, _ in doses] == [1.0, 0.5]
        assert [struct.unpack_from('<f4xI', ctda[0], 4) for _, ctda in doses] == [(0.0, 0x0D04), (1.0, 0x0D04)]
        assert perks.food_doses(chem, 'Rads') == perks.food_doses(food, 'Health') == ((1.0, []),)
    finally:
        perks.create_perks(_Writer(), None, {}, None, False)


def test_a_retired_perk_moves_no_other():
    """The FormIDs of perks and ranks that are gone stay empty, so a save's bought perks keep theirs."""
    ids = more_perks.PERK_IDS
    assert ids['RapidReload'][0] - ids['GunNut'][-1] == 3
    assert ids['Cowboy'][0] - ids['RapidReload'][-1] == 5
    assert ids['RunNGun'][0] - ids['SetLasersForFunPerk'][-1] == 4 and ids['ChemResistant'][-1] == 0x01000B72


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


@pytest.mark.parametrize('menu', [name for name in more_perks.MENUS if name != 'LegacyMorrowind'])
def test_a_perk_of_an_absent_dlc_leaves_no_gap(menu):
    """Without a DLC its perks are gone, every other star keeps its place, and each can still be reached."""
    index, after = list(more_perks.MENUS).index(menu), {star.key: star.after for star in STARS}
    plugins = {plugin for _game, plugin in more_perks.DLC_STARS.values()}
    stars = _places(more_perks.menu_file(index))
    for missing in [frozenset({plugin}) for plugin in plugins] + [frozenset(plugins)]:
        left = _places(more_perks.menu_file(index, missing))
        assert all(more_perks.DLC_STARS[key][1] in missing for key in set(stars) - set(left))
        assert all(stars[key] == place for key, place in left.items())
        assert all(not after[key] or set(after[key].split(',')) & set(left) for key in left), missing
    assert 'NVDLC04AintLikeThatNowPerk' not in left and 'DLC03NuclearAnomaly' not in left


def _places(menu: dict) -> dict:
    """{star: its place} of every tree of a menu's file."""
    return {node['id']: (node['x'], node['y']) for skill in menu['skills'] for node in skill['nodes']}


def test_each_fallout_shows_its_own_general_perks():
    """Lawbringer is Fallout 3's, Terrifying Presence New Vegas's, and a menu for both games has both."""
    held = {name: set(_places(menu)) for name, menu in _menus().items()}
    assert 'Lawbringer' in held['LegacyFallout3'] and 'NVTerrifyingPresence' not in held['LegacyFallout3']
    assert 'Lawbringer' not in held['LegacyNewVegas'] and 'NVTerrifyingPresence' in held['LegacyNewVegas']
    assert held['LegacyFallouts'] == held['LegacyFallout3'] | held['LegacyNewVegas']


def test_a_general_perk_is_the_games_own(general):
    """Each sex gets its own game's perk, Animal Friend runs the game's quest, and the dead are told by karma."""
    writer, records, rows = general
    made = {fid: record for record in writer.records['PERK'] for fid in struct.unpack_from('<I', record, 12)}
    assert {'perk.ladykiller.0=Fallout3.esm|00000D11|male', 'perk.ladykiller.0=Fallout3.esm|00000D12|female'} <= rows
    assert struct.pack('<IHH', 0x38B2, 20, 0) in made[0x0D13]
    assert struct.pack('<I', 0x6CABF) in made[0x0D14] and struct.pack('<I', 0x0D01) not in made[0x0D14]
    assert perks.creature_perk_keyword(records['CREA'][0])
    assert any(row.startswith('perkform.nuclearanomaly=') for row in rows)
    assert not any(row.startswith(('perkform.campfire', 'perk.nvdlc03')) for row in rows)
    assert [rec['EditorID'] for rec in records['EXPL']] == ['MinePlasmaExplosion', 'DLC03NuclearAnomalyExplosion']


@pytest.fixture
def general():
    """A small Fallout 3 with some of the general perks: the writer, its records and the runtime's rows."""
    writer = _Writer()
    records = {'FLST': [{'FormID': '00000F02', 'EditorID': 'FFDCHitSquadList'}],
               'CREA': [{'FormID': '00000C01', 'DATA.CreatureType': '2'}],
               'QUST': [{'FormID': '000038B2', 'EditorID': 'Generic'}],
               'LVLI': [{'FormID': '0006CABF', 'EditorID': 'LawbringerList'}],
               'EXPL': [{'FormID': '0007078C', 'EditorID': 'MinePlasmaExplosion'}],
               'PERK': [{'FormID': '00000D11', 'EditorID': 'LadyKiller'}, {'FormID': '00000D12', 'EditorID': 'BlackWidow'},
                        {'FormID': '00000D13', 'EditorID': 'AnimalFriend'},
                        {'FormID': '00000D14', 'EditorID': 'Lawbringer'}]}
    perks.create_perks(writer, None, records, None, True)
    yield writer, records, set(perks.perk_rows('Fallout3.esm', []))
    perks.create_perks(writer, None, {}, None, False)


def test_every_fallout_perk_has_a_picture_and_a_cell():
    """The atlas holds each Fallout star's picture once, and a menu's cells follow its own order."""
    fallout = [key for star in STARS if star.skill != 'Unarmored' for key in (star.key, star.woman[0]) if key]
    assert set(tiles.PICTURES) == set(fallout) and len(set(tiles.CELLS.values())) == len(fallout)
    assert max(tiles.CELLS.values()) < tiles.ATLAS_SIDE ** 2
    unarmored = next(star.key for star in STARS if star.skill == 'Unarmored')
    rows = tiles.cell_rows({'M': [[unarmored], ['GunNut', 'Finesse']]})
    man, woman = tiles.CELLS['LadyKiller'], tiles.CELLS['BlackWidow']
    child = tiles.CELLS['DaddysBoy']
    assert rows[0] == f"sexed.daddysboy=Daddy's Boy|Daddy's Girl|{child}|{child}"
    assert rows[1] == f'sexed.ladykiller=Lady Killer|Black Widow|{man}|{woman}'
    assert rows[3:] == [f"cells.m.1={tiles.CELLS['GunNut']},{tiles.CELLS['Finesse']}"]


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


def test_a_fallout_perk_asks_for_its_level_and_attributes_and_no_other_perk():
    """Light Step: Explosives 40, level 14, Perception and Agility 6; Unarmored's stars still open one another."""
    stars = {star.key: star for star in STARS}
    assert set(ASKS) <= set(stars)
    asked = {(struct.unpack_from('<I', at, 18)[0], struct.unpack_from('<f', at, 10)[0])
             for at in _ctdas(more_perks._perk(stars['LightStep'], 0))}
    agility = next(fid for fid, name in more_perks._globals() if name == 'Agility')
    explosives, level = more_perks._level_global('Explosives'), more_perks.FID_OWN_LEVEL
    assert asked == {(explosives, 40.0), (level, 14.0), (agility, 60.0)}
    assert b'(Requires level 14, 60 Agility.)' in more_perks._perk(stars['LightStep'], 0)
    assert any(struct.unpack_from('<I', at, 18)[0] == more_perks.PERK_IDS['EmptyHands'][0]
               for at in _ctdas(more_perks._perk(stars['Untouchable'], 0)))
    assert max(fid for fid, _ in more_perks._globals()) < 0x01000C00 and more_perks.last_perk() < more_perks.FID_ATTRIBUTE


def _needed(star) -> int:
    """What a star's first rank asks of its skill, or of the player's level in Wastelander."""
    return star.skills[0]


@pytest.mark.parametrize('skill', [skill for skill in more_perks.SKILLS if skill != 'Unarmored'])
def test_a_fallout_tree_climbs(skill):
    """A star asks for no less than the one its wire comes from, and no row starts below the row under it."""
    stars = {star.key: star for star in STARS if star.skill == skill}
    for star in stars.values():
        assert all(_needed(stars[key]) <= _needed(star) for key in star.after.split(',') if key), star.key
        assert all(stars[key].at[1] > star.at[1] for key in star.after.split(',') if key), star.key
    rows = [min(_needed(star) for star in stars.values() if star.at[1] == height)
            for height in sorted({star.at[1] for star in stars.values()}, reverse=True)]
    assert rows == sorted(rows)


def _ctdas(record: bytes) -> list:
    """The CTDA subrecords, headers included, of a PERK's bytes."""
    return [record[at.start():at.start() + 38] for at in re.finditer(b'CTDA', record)]


def _farthest(shape) -> float:
    """How far a shape's corners stand from the sky's middle; a room may cut off what is 1000 units away."""
    return shape.scale * max(math.dist((v.x, v.y, v.z), (0, 0, 0)) for v in shape.data.vertices)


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
        assert b'Glass' not in blocks or _farthest(blocks[b'Glass']) < 1000
    assert list(lit.values()) == [None, 0.0, 1.0]
