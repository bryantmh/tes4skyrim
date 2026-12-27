"""Hand-written quest targets: where they resolve, the gate every marker carries, and the shipped tables."""
import json
import re
import struct
from pathlib import Path

import pytest

from tes5_import.base.tes5_reader import subrecords
from tes5_import.dialogue import quest_markers
from tes5_import.dialogue.quest_falloutnv import authored_objectives
from tes5_import.dialogue.quest_morrowind import as_record
from tools.release.make_runtime_mcm import GLOBALS

ROOT = Path(__file__).resolve().parents[1]
GATE = 0x01000900


@pytest.fixture
def gated(monkeypatch):
    """A run of a game that had no markers: its global is GATE."""
    monkeypatch.setitem(quest_markers._state, 'global', GATE)


def _export(*cells) -> dict:
    """An export with one quest of one objective and an NPC standing in each of `cells`."""
    return {'NPC_': [{'FormID': '01000010', 'EditorID': 'Bob'}],
            'CELL': [{'FormID': f'0100002{i}', 'EditorID': cell} for i, cell in enumerate(cells)],
            'ACHR': [{'FormID': f'0100003{i}', 'NAME': '01000010', 'ParentCELL': f'0100002{i}'}
                     for i in range(len(cells))],
            'QUST': [{'EditorID': 'Q', 'ObjectiveCount': '1', 'Objective[0].Index': '1', 'Objective[0].Text': 'Go',
                      'Objective[0].TargetCount': '0'}]}


def _add(monkeypatch, by_type: dict, target: str) -> int:
    """`add_objective_targets` with `target` written for the quest's objective."""
    monkeypatch.setattr(quest_markers, 'quest_targets_table', lambda _plugin: {'Q': {'1': [target]}})
    return quest_markers.add_objective_targets(by_type, 'X.esm')


def test_a_target_becomes_a_gated_marker_on_a_persistent_reference(monkeypatch, gated):
    """The objective gets the reference in the named cell, made persistent, behind the global."""
    by_type = _export('HERE', 'THERE')
    assert _add(monkeypatch, by_type, 'Bob@THERE') == 1
    assert by_type['ACHR'][1]['RecordFlags'] == '1024' and 'RecordFlags' not in by_type['ACHR'][0]
    subs = list(subrecords(authored_objectives(by_type['QUST'][0], {}, {}, 0)))
    assert [tag for tag, _d in subs][-2:] == [b'QSTA', b'CTDA']
    assert struct.unpack_from('<HHI', subs[-1][1], 8) == (74, 0, GATE)


def test_a_target_in_several_places_stops_the_import(monkeypatch):
    """An ambiguous target is an authoring fault, never a guess."""
    with pytest.raises(ValueError):
        _add(monkeypatch, _export('HERE', 'THERE'), 'Bob')


def test_a_game_with_its_own_markers_gets_no_gate(monkeypatch):
    """Fallout's authored targets are written without the switch."""
    monkeypatch.setitem(quest_markers._state, 'global', 0)
    assert quest_markers.marker_gate() == b''


def test_a_journal_page_points_at_its_targets(gated):
    """The page's objective gets the marker and the quest its alias; an id with no reference is left out."""
    quest = {'id': 'q', 'name': 'Q', 'stages': {5: ('Go.', False), 9: ('Done.', True)}}
    subs = list(subrecords(as_record(quest, 0x01000001, {5: ['bob', 'nobody']}, {'bob': 0x01000030})[24:]))
    assert [struct.unpack('<I', d)[0] for tag, d in subs if tag == b'ALFR'] == [0x01000030]
    assert sum(tag == b'QSTA' for tag, _d in subs) == 1
    assert next(d for tag, d in subs if tag == b'ANAM') == struct.pack('<I', 1)


def test_a_journal_target_is_found_among_the_plugins_own_references(monkeypatch):
    """One in a named cell, and the outdoor door into a place; one standing twice is left out."""
    by_type = _export('Here', 'Inn')
    by_type['CELL'].append({'FormID': '01000029', 'EditorID': 'wild', 'ParentWRLD': '0100003C'})
    by_type['REFR'] = [{'FormID': '01000040', 'ParentCELL': '01000020', 'XTEL.Door': '01000042'},
                       {'FormID': '01000041', 'ParentCELL': '01000029', 'XTEL.Door': '01000042'},
                       {'FormID': '01000042', 'ParentCELL': '01000021', 'XTEL.Door': '01000041'}]
    monkeypatch.setitem(quest_markers._state, 'journal', {})
    table = {'quests': {'Q': {'1': ['bob@Inn', 'cell:Inn'], '2': ['Bob']}}}
    assert quest_markers.index_journal_targets(by_type, 'X.esm', table) == 2
    assert quest_markers.own_journal_refs() == {'bob@inn': ('X.esm', 0x31), 'cell:inn': ('X.esm', 0x41)}
    assert by_type['REFR'][1]['RecordFlags'] == '1024'


def test_a_journal_target_may_place_a_masters_base(monkeypatch):
    """The plugin's own placement of a master's thing resolves by the master's EditorID."""
    by_type = _export('Here')
    by_type['REFR'] = [{'FormID': '01000040', 'NAME': '00000BA5', 'ParentCELL': '01000020'}]
    monkeypatch.setitem(quest_markers._state, 'journal', {})
    master = {'00000BA5': {'Signature': 'ACTI', 'FormID': '00000BA5', 'EditorID': 'Banner'}}
    assert quest_markers.index_journal_targets(by_type, 'X.esm', {'quests': {'Q': {'1': ['Banner']}}}, master) == 1


def test_a_translated_cell_is_found_by_what_stands_in_it(monkeypatch):
    """The table says `Inn`, the plugin says `Gasthaus`; the innkeeper and the barrel stand only there."""
    by_type = _export('Strasse', 'Gasthaus')
    by_type['NPC_'] += [{'FormID': '01000011', 'EditorID': 'Keeper'}, {'FormID': '01000012', 'EditorID': 'Barrel'}]
    by_type['ACHR'] += [{'FormID': f'0100005{i}', 'NAME': f'0100001{i}', 'ParentCELL': '01000021'} for i in (1, 2)]
    monkeypatch.setitem(quest_markers._state, 'journal', {})
    table = {'quests': {'Q': {'1': ['bob@Inn']}}, 'cells': {'Inn': ['keeper', 'barrel', 'gone']}}
    assert quest_markers.index_journal_targets(by_type, 'X.esm', table) == 1
    assert quest_markers.own_journal_refs() == {'bob@inn': ('X.esm', 0x31)}


def test_a_translation_uses_the_table_whose_quests_it_has(tmp_path):
    """A plugin of another name gets Arktwend's table by its journals, and a stranger gets none."""
    quests = quest_markers.quest_targets_table('Arktwend_English.esm')
    topics = tmp_path / 'MWDI.txt'
    record = '---RECORD_BEGIN---\nEditorID={}\nDialType=Journal\n---RECORD_END---\n'
    topics.write_text(''.join(record.format(quest) for quest in quests), encoding='utf-8')
    assert quest_markers.journal_table('Arktwend.esm', str(topics))['quests'] == quests
    topics.write_text(record.format('Other'), encoding='utf-8')
    assert quest_markers.journal_table('Other.esm', str(topics)) == {}


def test_the_redguard_table_names_real_objectives():
    """Every quest and objective of the shipped table exists in Redguard's log."""
    log = json.loads((ROOT / 'tes4_export/redguard_quests.json').read_text(encoding='utf-8'))
    objectives = {q['id']: set(q['objectives']) for q in log['quests']}
    for quest, targets in quest_markers.quest_targets_table('Redguard.esm').items():
        assert set(targets) <= objectives[quest]


def test_every_setting_has_an_mcm_global_and_an_ini_entry():
    """settings.h, the MCM's globals and the ini agree, so each switch works in game and offline; the
    `...Shipped` rows are answers the page only reads, with no global or ini line."""
    header = (ROOT / 'tes_runtime/legacy/settings.h').read_text(encoding='utf-8')
    settings = re.findall(r'IniSetting k\w+\{"(\w+)", "(\w+)"', header)
    script = (ROOT / 'tes_runtime/mcm/LegacyRuntimeMCM.psc').read_text(encoding='utf-8')
    ini = (ROOT / 'tes_runtime/legacy/LegacyRuntime.ini').read_text(encoding='utf-8')
    assert all(f'"{section}.{key}"' in script for section, key in settings)
    settings = [(section, key) for section, key in settings if not key.endswith('Shipped')]
    assert len(settings) == len(GLOBALS)
    for section, key in settings:
        assert re.search(rf'^\[{section}\][^\[]*^;?{key}=', ini, re.MULTILINE)
