"""A greeting's choices: Fallout's are the whole list, Oblivion's only add to the menu."""

import pytest

from tes5_import.base.text_reader import set_formid_index_offset
from tes5_import.dialogue.unlocks import build_unlock_plan
from tes5_import.record_types import world_falloutnv
from tests.test_dialog import _FakeWriter, _find_subrecord, _walk_records, build_dialog_groups

QUEST = '000A0001'


def _topic(fid, edid, flags):
    """A Type-0 topic of the quest, prompt = its EditorID."""
    return {'FormID': fid, 'EditorID': edid, 'DATA.Type': '0', 'DATA.Flags': flags, 'QuestCount': '1',
            'Quest[0]': QUEST, 'FULL': edid}


def _line(fid, topic, *choices):
    """One line of `topic` offering `choices`."""
    row = {'FormID': fid, 'ParentDIAL': topic, 'QSTI.Quest': QUEST, 'ResponseCount': '1', 'DATA.Flags': '0',
           'Response[0].ResponseText': 'Cheyenne, stay.', 'Response[0].EmotionType': '0',
           'Response[0].EmotionValue': '0', 'Response[0].ResponseNumber': '1', 'ConditionCount': '0',
           'ChoiceCount': str(len(choices))}
    return row | {f'Choice[{i}]': fid for i, fid in enumerate(choices)}


@pytest.mark.parametrize('fallout, kept', [(True, 2), (False, 1)])
def test_a_fallout_greeting_keeps_its_top_level_choices(fallout, kept, monkeypatch):
    """Sunny Smiles offered only the choice that is not Top-level, "Goodbye."."""
    monkeypatch.setattr(world_falloutnv, '_IS_FALLOUT_SOURCE', [True] if fallout else [])
    by_type = {'QUST': [{'FormID': QUEST, 'EditorID': 'Town', 'DATA.Flags': '1', 'StageCount': '0'}],
               'DIAL': [_topic('000000C8', 'GREETING', '0'), _topic('000B0001', 'TeachMe', '2'),
                        _topic('000B0002', 'Bye', '0')],
               'INFO': [_line('000C0001', '000000C8', '000B0001', '000B0002'), _line('000C0002', '000B0001'),
                        _line('000C0003', '000B0002')]}
    set_formid_index_offset(1)
    try:
        writer = _FakeWriter()
        build_dialog_groups(by_type, writer, npc_to_vtyp={}, unlock_plan=build_unlock_plan(by_type), unlock_globals={})
        greeting = next(rb for sig, fid, rb in _walk_records(writer.groups['DIAL']) if fid & 0xFFFFFF == 0x0C0001)
        assert greeting.count(b'TCLT') == kept
    finally:
        set_formid_index_offset(0)
    assert _find_subrecord(greeting, b'NAM1')


@pytest.mark.parametrize('targets, listed', [(None, True), ({0x010B0001}, False)])
def test_a_choice_of_a_line_built_elsewhere_stays_off_the_menu(targets, listed, monkeypatch):
    """A plugin's edit of a master's greeting offers a new topic: it is that greeting's choice, not the menu's."""
    monkeypatch.setattr(world_falloutnv, '_IS_FALLOUT_SOURCE', [True])
    by_type = {'QUST': [{'FormID': QUEST, 'EditorID': 'Town', 'DATA.Flags': '1', 'StageCount': '0'}],
               'DIAL': [_topic('000B0001', 'TeachMe', '0')], 'INFO': [_line('000C0002', '000B0001')]}
    set_formid_index_offset(1)
    try:
        writer = _FakeWriter()
        plan = {'gated': {}, 'info_reveals': {}, 'stage_reveals': {}}
        build_dialog_groups(by_type, writer, npc_to_vtyp={}, unlock_plan=plan, unlock_globals={}, choice_targets=targets)
        branch = next(rb for _sig, _fid, rb in _walk_records(writer.groups['DLBR']))
        assert bool(int.from_bytes(_find_subrecord(branch, b'DNAM')[:4], 'little') & 1) is listed
    finally:
        set_formid_index_offset(0)
