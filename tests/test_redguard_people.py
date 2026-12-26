"""Redguard people and weapons: the readers and rules that need no game files."""

import struct

from tes4_export.redguard_rig import RIGGED
from tes4_export.redguard_actors import Actor, attribute_names, person_doubles, scene_actors, skill_rank
from tes4_export.redguard_model import Model
from tes4_export.redguard_scene import to_skyrim_dir
from tes4_export.redguard_soup import ACTOR_PREFIX, ACTOR_SIZE
from tes4_export.redguard_wardrobe import load_wardrobe
from tes4_export.redguard_weapons import (item_ini_list, load_item_ini, load_table, model_stem, weapon_frame,
                                          weapon_lines)
from tes5_import.actors import npc_face_morrowind as faces


def test_a_double_shares_the_persons_name_and_body():
    """SBRENNAN in Brennan's body is Brennan; ROLLOTB, a bottle, is not Rollo; a listed person is never a double."""
    table = {'people': {'BRENNAN': {}, 'ROLLO': {}, 'VANDAR': {}}}
    start = {'SBRENNAN': Actor('THUGA001', b''), 'SVANDAR': Actor('VANDA001', b''), 'ROLLOTB': Actor('TV_BOTTL', b'')}
    island = {'BRENNAN': Actor('THUGA001', b''), 'ROLLO': Actor('THUGA001', b'')}
    hideint = {'VANDAR': Actor('VANDA001', b'')}
    assert person_doubles(table, [start, island, hideint]) == {'SBRENNAN': 'BRENNAN', 'SVANDAR': 'VANDAR'}


def test_attribute_names_skip_aliases():
    """attr_user_flag = attr_ymove takes no index, so attr_weapon stays at 23."""
    text = ('[equates]\n\tattr_active\n\tattr_collide\n\tattr_strength\n\tattr_health\n'
        '\tattr_ymove\n\tattr_user_flag = attr_ymove\n\tattr_weapon\n\nother\n')
    assert attribute_names(text) == ['attr_active', 'attr_collide', 'attr_strength', 'attr_health',
                                     'attr_ymove', 'attr_weapon']


def test_item_ini_fields_and_stem():
    """`field[n] = value` lines by index, comments cut; a 3DART path's model name."""
    items = load_item_ini('; note\ntype[1] = 1 ; sword\nhand_object_file[1] = 3DART\\CYSWD1.3D\n')
    assert items == {1: {'type': '1', 'hand_object_file': '3DART\\CYSWD1.3D'}}
    assert model_stem(items[1]['hand_object_file']) == 'CYSWD1'


def test_item_ini_list_reads_the_live_line():
    """ITEM.INI's start list: the uncommented `start_item_list` line's numbers; a missing key is []."""
    text = ';start_item_list = 0, 1, 2\nstart_item_list =   1, 2, 4, 18\ndefault_weapon_item = 1\n'
    assert item_ini_list(text, 'start_item_list') == [1, 2, 4, 18]
    assert item_ini_list(text, 'default_weapon_item') == [1]
    assert item_ini_list(text, 'torch_time') == []


def test_every_weapon_is_playable():
    """NPC weapons are lootable: no weapon carries the Non-Playable flag."""
    for index, stats in load_table()['weapons'].items():
        assert 'DNAM.Flags1=0' in weapon_lines(f'RGWeapon{index}', 'Sabre', 'weapons/x.nif', stats)


def test_everyone_is_dressed():
    """Every person and kind has clothes of the wardrobe or a mesh of ours, and all the wardrobe is worn by somebody."""
    table, wardrobe = load_table(), load_wardrobe()
    worn_by = wardrobe['worn_by']
    for script, entry in [*table['people'].items(), *((kind['prefix'], kind) for kind in table['kinds'])]:
        assert script in worn_by or 'wear' in entry or script in RIGGED, entry['name']
    assert {key for worn in worn_by.values() for key in worn} == set(wardrobe['items'])


def test_nobody_wears_two_things_in_one_place():
    """No two clothes of one person claim the same TES4 slot or the same of Skyrim's."""
    wardrobe = load_wardrobe()
    for script, worn in wardrobe['worn_by'].items():
        items = [wardrobe['items'][key] for key in worn]
        flags = [bit for item in items for bit in range(16) if item.get('slots', 0) >> bit & 1]
        named = [slot for item in items for slot in item.get('biped', ())]
        assert len(flags) == len(set(flags)) and len(named) == len(set(named)), script


def test_weapon_frame_puts_blade_on_y_and_guard_on_x():
    """A blade up Redguard's -y (Skyrim +Z) ends along Skyrim +Y; the guard's Skyrim Y span ends on X."""
    model = Model(version='v2.7', vertices=[(0, -66, 0), (0, 0, 8)])
    tip, guard = (to_skyrim_dir(v) for v in weapon_frame(model).vertices)
    assert tip == (0, 66, 0) and guard == (8, 0, 0)


def test_an_axe_swings_edge_first():
    """The ogre's axe has its edge where a sword's guard is not: it comes to the side the meshes stage turns to -X."""
    model = Model(version='v2.7', vertices=[(0, -110, 0), (25, -95, 0)])
    tip, edge = (to_skyrim_dir(v) for v in weapon_frame(model, 'battleaxe').vertices)
    assert tip == (0, 110, 0) and edge == (25, 95, 0)


def test_scene_actors_reads_body_and_attributes():
    """RAHD +41 points into RAAN at the body path; RAAT gives 256 bytes per actor."""
    rahd = struct.pack('<i', 1) + bytes(ACTOR_PREFIX - 4)
    record = bytearray(ACTOR_SIZE)
    record[4:9] = b'COYLE'
    struct.pack_into('<i', record, 41, 0)
    raan = struct.pack('<i', 3) + b'c3dart\\coyla001.3d\0'
    attrs = bytes([0, 0, 0, 40]) + bytes(252)
    rgm = rahd + bytes(record) + raan + attrs
    sections = {'RAHD': (0, len(rahd) + ACTOR_SIZE), 'RAAN': (len(rahd) + ACTOR_SIZE, len(raan)),
                'RAAT': (len(rahd) + ACTOR_SIZE + len(raan), 256)}
    actor = scene_actors(rgm, sections)['COYLE']
    assert actor.body == 'COYLA001' and actor.attrs[3] == 40


def test_skill_maps_redguard_range_onto_skyrim():
    """Redguard's 50..127 attack skill lands on 15..50, clamped."""
    assert (skill_rank(0), skill_rank(50), skill_rank(127), skill_rank(200)) == (15, 15, 50, 50)


def test_weapon_table_stays_on_vanilla_one_hand_range():
    """Every one-handed Redguard weapon's damage is within Skyrim's vanilla 4..14."""
    for stats in load_table()['weapons'].values():
        assert stats['kind'] != 'sword' or 4 <= stats['damage'] <= 14


def test_named_face_keys():
    """A record with Face* keys is a named face: its colors and spreads read back."""
    rec = {'EditorID': 'RGTOBIAS', 'FaceHair': '000514D5', 'FaceSkin': '197,144,104', 'FaceHairColor': '231,170,44',
           'FaceMorph.chin_length': '0.8'}
    assert faces.is_morrowind_face(rec) and faces.is_named_face(rec)
    assert faces.skin_color(rec) == (197, 144, 104) and faces.hair_color(rec) == (231, 170, 44)
    assert faces.named_spreads(rec)[list(faces.FEATURES).index('chin_length')] == 0.8


def test_named_face_without_skin_uses_race_color():
    """A named face with no FaceSkin (veil, helmet) is still named; its skin falls to the race's color."""
    rec = {'EditorID': 'RGSABAN', 'FaceHair': '001017EE'}
    assert faces.is_named_face(rec) and faces.skin_color(rec) is None
