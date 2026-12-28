"""Oblivion gauntlets split into a left and a right item at the end of an export.

See: docs/commentary/asset_convert_armor.md#split-gauntlets
"""

import json

import pytest

from core import gauntlet_option
from core.gauntlet_option import PAIRS_NAME, STEPS, owed
from script_convert.scro_refs import ADDED_MARK
from tes4_export import gauntlet_pairs
from tes5_import.record_types import equipment

GLOVE, NPC, LIST, REF, SCRIPT, SOUGHT, PACKAGE = ('%08X' % n for n in range(0x01, 0x08))
MODELS = {'Male.BipedModel.MODL': 'Armor' + chr(92) * 2 + 'a.nif', 'Male.WorldModel.MODL': 'Armor' + chr(92) * 2 + 'a_gnd.nif'}


def _write(folder, sig, *records):
    """A record file of dicts, as the exporter writes one."""
    text = ''.join('---RECORD_BEGIN---\n' + ''.join(f'{k}={v}\n' for k, v in ({'Signature': sig} | rec).items())
                   + '---RECORD_END---\n\n' for rec in records)
    (folder / f'{sig}.txt').write_text(text, encoding='utf-8', newline='\n')


def _read(folder, sig):
    """The records of a record file, as dicts."""
    blocks = (folder / f'{sig}.txt').read_text(encoding='utf-8').split('---RECORD_BEGIN---\n')[1:]
    return [dict(line.split('=', 1) for line in block.split('---RECORD_END---')[0].splitlines()) for block in blocks]


def _glove(fid, name):
    """A hands-only armor record."""
    return {'FormID': fid, 'EditorID': name, 'RecordFlags': 0, 'FULL': 'Gloves', 'ENAM': '00000099', 'BMDT.BipedFlags': 0x10,
            'DATA.Value': 25, 'DATA.Weight': 3.0, 'DATA.ArmorRating': 501, **MODELS}


@pytest.fixture
def export(tmp_path, monkeypatch):
    """A masterless export holding a glove everywhere one can be, its meshes standing in for real halves."""
    folder = tmp_path / 'Game.esm'
    folder.mkdir()
    (folder / '_HEADER.txt').write_text('Signature=TES4\n', encoding='utf-8')
    _write(folder, 'ARMO', _glove(GLOVE, 'Glove'), _glove(SOUGHT, 'SoughtGlove'))
    _write(folder, 'NPC_', {'FormID': NPC, 'ItemCount': 1, 'Item[0].FormID': GLOVE, 'Item[0].Count': 2, 'DATA': 'after'})
    _write(folder, 'LVLI', {'FormID': LIST, 'EntryCount': 1, 'Entry[0].Level': 4, 'Entry[0].FormID': GLOVE, 'Entry[0].Count': 1})
    _write(folder, 'REFR', {'FormID': REF, 'EditorID': 'TheGlove', 'NAME': GLOVE, 'PosX': 10.0, 'PosY': 20.0, 'PosZ': 30.0,
                            'RotX': 0.0, 'RotY': 0.0, 'RotZ': 0.0})
    _write(folder, 'SCPT', {'FormID': SCRIPT, 'SCTX': 'begin gamemode' + r'\r\n' + 'player.additem Glove 1 ; gift' + r'\r\n' + 'end'})
    _write(folder, 'PACK', {'FormID': PACKAGE, 'PLDT.Target': SOUGHT})
    halves = {key: ('split' + chr(92) + 'l.nif', 'split' + chr(92) + 'r.nif') for key in MODELS}
    monkeypatch.setattr(gauntlet_pairs._Meshes, 'halves', lambda self, rec: (halves, [[0.0, 0.0, 0.0], [9.0, 8.0, 7.0, 5.0]]))
    return tmp_path, folder


def test_every_holder_of_a_split_glove_gets_both_hands(export):
    """The authored record becomes the right hand; the left is new, and joins every list, actor, script and placement."""
    root, folder = export
    assert gauntlet_pairs.split_export(str(root), 'Game.esm', True, lambda *_: None)
    pairs = json.loads((folder / PAIRS_NAME).read_text())
    left_id = pairs['items'][GLOVE]
    right, whole, left = _read(folder, 'ARMO')
    assert (right['FormID'], right['EditorID'], right['MorrowindWearableType'], right['FULL']) == (GLOVE, 'Glove', '7', 'Glove (R)')
    assert (left['FormID'], left['EditorID'], left['MorrowindWearableType'], left['FULL']) == (left_id, 'GloveLeft', '6', 'Glove (L)')
    assert int(right['DATA.Value']) + int(left['DATA.Value']) == 25
    assert int(right['DATA.ArmorRating']) + int(left['DATA.ArmorRating']) == 501
    assert 'ENAM' in right and 'ENAM' not in left
    assert whole['EditorID'] == 'SoughtGlove' and 'MorrowindWearableType' not in whole

    actor, = _read(folder, 'NPC_')
    assert (actor['ItemCount'], actor['Item[1].FormID'], actor['Item[1].Count']) == ('2', left_id, '2')
    listed, pair = _read(folder, 'LVLI')
    assert listed['Entry[0].FormID'] == pair['FormID'] and pair['LVLF.Flags'] == '4'
    assert {pair['Entry[0].FormID'], pair['Entry[1].FormID']} == {GLOVE, left_id}
    first, second = _read(folder, 'REFR')
    assert (first['FormID'], first['PosX'], first['PosY']) == (REF, '10.0', '22.5')
    assert second['NAME'] == left_id and second['PosY'] == '17.5' and 'EditorID' not in second
    script, = _read(folder, 'SCPT')
    assert f'player.additem Glove 1 ; gift{chr(92)}r{chr(92)}nplayer.additem GloveLeft 1 {ADDED_MARK}' in script['SCTX']


def test_a_dependent_plugin_follows_its_masters_split(export):
    """A plugin that only hands out the master's glove hands out the master's left one too, under the master's index."""
    root, folder = export
    gauntlet_pairs.split_export(str(root), 'Game.esm', True, lambda *_: None)
    child = root / 'Child.esp'
    child.mkdir()
    (child / '_HEADER.txt').write_text('Signature=TES4\nMaster[0]=Game.esm\n', encoding='utf-8')
    _write(child, 'CONT', {'FormID': '01000005', 'ItemCount': 1, 'Item[0].FormID': GLOVE, 'Item[0].Count': 1})
    gauntlet_pairs.split_export(str(root), 'Child.esp', True, lambda *_: None)
    chest, = _read(child, 'CONT')
    assert chest['Item[1].FormID'] == json.loads((folder / PAIRS_NAME).read_text())['items'][GLOVE]
    assert not any(json.loads((child / PAIRS_NAME).read_text()).values())


def test_split_ids_repeat_between_exports(export):
    """The same export split twice mints the same ids: they are a save's contract."""
    root, folder = export
    texts = {path: path.read_text(encoding='utf-8') for path in folder.glob('*.txt')}
    gauntlet_pairs.split_export(str(root), 'Game.esm', True, lambda *_: None)
    first = (folder / PAIRS_NAME).read_text()
    for path, text in texts.items():
        path.write_text(text, encoding='utf-8', newline='\n')
    gauntlet_pairs.split_export(str(root), 'Game.esm', True, lambda *_: None)
    assert (folder / PAIRS_NAME).read_text() == first


def test_steps_are_owed_only_while_export_and_choice_disagree(export):
    """Turning the option on or off asks for a new export; Fallout's never does."""
    root, folder = export
    assert owed(folder, True) == list(STEPS) and owed(folder, False) == []
    gauntlet_pairs.split_export(str(root), 'Game.esm', True, lambda *_: None)
    assert owed(folder, True) == [] and owed(folder, False) == list(STEPS)
    assert not gauntlet_pairs.split_export(str(root), 'Game.esm', False)
    assert not (folder / PAIRS_NAME).exists()
    (folder / gauntlet_option._FALLOUT_FILE).write_text('')
    assert owed(folder, True) == []


def test_a_glove_hides_the_forearms_of_its_own_hands():
    """Slot 34 is the left forearm and 60 the right: a pair takes both, a one-sided glove its own."""
    left, right, forearms = 1 << 3, 1 << 29, (1 << 4, 1 << 30)
    glove = {'Signature': 'ARMO', **MODELS}
    for slots, kind, hidden in ((left | right, {}, (True, True)), (left, {'MorrowindWearableType': '6'}, (True, False)),
                                (right, {'MorrowindWearableType': '7'}, (False, True))):
        claimed = equipment._arma_bod2(glove | kind, slots, 1)
        assert tuple(bool(claimed & arm) for arm in forearms) == hidden


def test_headgear_that_names_its_slots_hides_the_ears_only_when_it_names_them():
    """Slot 43 is guessed only for a hat whose record does not say what it hides."""
    for named, hidden in (('31,41,42', False), ('31,41,42,43', True), ('', True)):
        hat = {'Signature': 'CLOT', 'Skyrim.BipedSlots': named, 'BMDT.BipedFlags': 2, **MODELS}
        assert bool(equipment._arma_bod2(hat, equipment._own_slots(hat), 2) >> 13 & 1) == hidden


def test_morroblivion_follows_the_split_but_keeps_its_own_gloves(export):
    """Its own gloves are its patch's to split; what it holds of Oblivion's still needs both hands."""
    root, folder = export
    gauntlet_pairs.split_export(str(root), 'Game.esm', True, lambda *_: None)
    child = root / 'Morrowind_ob.esm'
    child.mkdir()
    (child / '_HEADER.txt').write_text('Signature=TES4\nMaster[0]=Game.esm\n', encoding='utf-8')
    _write(child, 'ARMO', _glove('01000001', 'OwnGlove'))
    _write(child, 'NPC_', {'FormID': '01000002', 'ItemCount': 1, 'Item[0].FormID': GLOVE, 'Item[0].Count': 1})
    gauntlet_pairs.split_export(str(root), 'Morrowind_ob.esm', True, lambda *_: None)
    assert [glove['EditorID'] for glove in _read(child, 'ARMO')] == ['OwnGlove']
    assert _read(child, 'NPC_')[0]['ItemCount'] == '2'
