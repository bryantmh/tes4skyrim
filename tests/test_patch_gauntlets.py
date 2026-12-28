"""The body-slot patch's gauntlet split: morph files, leveled lists, FormID fields and the files the game loads.

See: docs/commentary/asset_convert_armor.md#split-skyrim-gauntlets
"""

import struct
from types import SimpleNamespace

import numpy as np

import tools.esm.tes5_esm_reader as t5r
from asset_convert.character.ground_halves import pair_spots, widest_layout
from asset_convert.character.gauntlet_files import half_morphs
from asset_convert.sources.load_order_files import loaded_sources
from core import gauntlet_option
from core.gui import runner
from tools.creature import patch_gauntlets
from tools.creature.formid_layout import remap
from tools.creature.patch_leveled import HandLists, leaves
from tools.creature.patch_records import PATCH_LOCAL, Source
from tes5_import.base.writer import pack_record, pack_subrecord

GLOVE, SWORD, INNER, OUTER, LEFT = 0x10, 0x20, 0x30, 0x40, PATCH_LOCAL << 24 | 0x800


def _list(fid: int, *entries) -> Source:
    """A leveled list of `entries` as the patch reads it."""
    subs = [t5r.Sub('EDID', b'List\0'), *(t5r.Sub('LVLO', struct.pack('<HHIHH', 1, 0, entry, 1, 0)) for entry in entries)]
    return Source(SimpleNamespace(type='LVLI', form_id=fid, flags=0, form_version=44, subrecords=subs), 'A.esm', {0: 0}, {}, False)


def test_a_half_keeps_its_own_morphs_renumbered():
    """Only the kept shape stays, and its moved vertices follow the rows the half keeps."""
    def shape(name, *rows):
        """A shape with one morph moving the vertices `rows`."""
        moved = b''.join(struct.pack('<Hhhh', row, 1, 2, 3) for row in rows)
        return bytes([len(name)]) + name + struct.pack('<H', 1) + b'\x03Fat' + struct.pack('<fH', 1.0, len(rows)) + moved
    raw = b'PIRT' + struct.pack('<H', 2) + shape(b'Glove', 0, 5, 7) + shape(b'Other', 1)
    assert half_morphs(raw, {'Glove': np.array([5, 6, 7])}) == b'PIRT' + struct.pack('<H', 1) + shape(b'Glove', 0, 2)


def test_a_placed_list_gives_one_hand_through_the_lists_inside_it():
    """Each copy names its own hand, a list inside it included, and leaves other items alone."""
    lists, made = {OUTER: _list(OUTER, INNER, SWORD), INNER: _list(INNER, GLOVE)}, {}
    patch = SimpleNamespace(emit=lambda src, form_id, subs: made.__setitem__(form_id, subs))
    ids = iter(range(0xFE000900, 0xFE000910))
    hands = HandLists(patch, lists, {GLOVE: LEFT}, lambda kind, fid: next(ids))
    assert leaves(lists, OUTER) == {GLOVE, SWORD}
    outer = made[hands.of(OUTER, False)]
    inner = next(form for form in made if made[form] != outer)
    assert struct.pack('<I', inner) in outer and struct.pack('<I', SWORD) in outer
    assert struct.pack('<I', LEFT) in made[inner]
    hands.in_place(INNER)
    assert struct.pack('<I', GLOVE) in made[INNER] and b'List\0' in made[INNER]


def test_every_list_and_link_a_reference_names_is_renumbered():
    """A leveled reference's list (XLIB) follows the patch's final masters; it once named nothing."""
    def ref(top):
        """A reference naming records of master index `top`."""
        subs = pack_subrecord('XLIB', struct.pack('<I', top << 24 | 5)) + pack_subrecord('XLKR', struct.pack('<II', top << 24 | 6, top << 24 | 7))
        return pack_record('REFR', 0x100, 0, subs, 44)
    assert remap(ref(PATCH_LOCAL), {PATCH_LOCAL: 3, 0: 0}) == ref(3)


def test_hands_part_evenly_around_the_pair():
    """The hands go where they are nearest, each half the way from the middle, a list's spot fits its widest pair."""
    right, left = pair_spots((10.0, 20.0, 30.0), np.eye(3), 1.0, [[0.0, 0.0, 0.0], [15.0, 28.0, 10.0, 27.0]])
    assert (right[0], left[0]) == (15.0, 5.0) and right[1] == left[1] == 20.0 and right[2] == left[2] > 30.0
    assert widest_layout([[[0, 0, -8], [1, 5, 1, 5]], [[2, 0, -1], [3, 4, 3, 4]]]) == [[1.0, 0.0, -1.0], [3, 5, 3, 5]]


def test_each_hand_claims_its_own_forearm():
    """A pair hiding the forearms splits into halves hiding one each; the ring stays with the right hand."""
    pair = 1 << 3 | 1 << 4 | 1 << 6
    assert patch_gauntlets.hand_slots(pair, 0) == 1 << 3 | 1 << 4
    assert patch_gauntlets.hand_slots(pair, 1) == 1 << 29 | 1 << 30 | 1 << 6
    assert patch_gauntlets.hand_slots(1 << 3, 1) == 1 << 29


def test_a_loose_file_wins_and_a_missing_one_has_no_row(tmp_path):
    """The game loads a loose file before any archive."""
    (tmp_path / 'meshes').mkdir()
    (tmp_path / 'meshes' / 'a.nif').write_bytes(b'x')
    rel = 'meshes' + chr(92) + 'a.nif'
    assert loaded_sources(tmp_path, ['Skyrim.esm'], [rel, 'meshes' + chr(92) + 'b.nif']) == {rel: str(tmp_path / rel)}


def test_the_body_patch_is_always_told_its_plugins():
    """With every plugin ticked the list is still passed: without one the patch covers Skyrim.esm alone."""
    pairs = [('Skyrim.esm', True), ('Mod.esp', True)]
    session = SimpleNamespace(output='', selection=SimpleNamespace(patch_plugins={'skyrim': pairs, 'enderal': pairs[1:]}), cfg={gauntlet_option.SKYRIM_KEY: True})
    assert runner.global_cmd(session, 'modify_body_meshes')[-5:] == ['--patch-game', 'skyrim', '--patch-plugins', 'Skyrim.esm', 'Mod.esp']
    assert runner.global_cmd(session, 'modify_enderal_body')[-4:] == ['--patch-game', 'enderal', '--patch-plugins', 'Mod.esp']
