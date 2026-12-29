"""Lines of a master that a Fallout plugin gives to another quest.

See: docs/commentary/tes5_import_override.md#lines-moved-to-another-quest
"""

import struct
from types import SimpleNamespace

import pytest

from tes5_import.base.conditions import FUNC_GET_IS_ID, FUNC_GET_QUEST_RUNNING, build_ctda
from tes5_import.base.writer import pack_formid_subrecord, pack_record, pack_string_subrecord, pack_subrecord
from tes5_import.overrides.builder import split_subrecords
from tes5_import.overrides.moved_lines import MovedLines, split_moved_lines

_OLD, _NEW, _GENERIC = '00000A01', '01000A02', 0x00000A09


class _Writer:
    """One id per site and key."""

    def __init__(self):
        """None yet."""
        self.ids = {}

    def derive_formid(self, site, key):
        """The id of `key`."""
        return self.ids.setdefault((site, key), 0x01F00001 + len(self.ids))


class _Index:
    """A master's output: line 0xD0x sits in topic 0xC0x, whose quest is given."""

    def __init__(self, owners: dict):
        """`owners`: {topic: quest}."""
        self.owners = owners

    def group_path(self, line):
        """The topic's children group."""
        return (10, b'DIAL'), (7, struct.pack('<I', line - 0x100))

    def record(self, topic):
        """The topic and its quest."""
        return pack_record('DIAL', topic, 0, pack_formid_subrecord('QNAM', self.owners[topic]))


def _line(fid: str, topic: str, quest: str, *choices) -> dict:
    """An exported line."""
    return {'Signature': 'INFO', 'FormID': fid, 'ParentDIAL': topic, 'QSTI.Quest': quest, 'ChoiceCount': str(len(choices)),
            **{f'Choice[{i}]': fid for i, fid in enumerate(choices)}}


@pytest.fixture
def moved():
    """(the plugin's records, the ids copied, the unlock plan) after three lines moved: a greeting, a topic, a generic one."""
    places = [('00000D01', '00000C01'), ('00000D02', '00000C02'), ('00000D03', '00000C03')]
    masters = {fid: _line(fid, topic, _OLD, '00000C02') for fid, topic in places}
    records = {'INFO': [_line(fid, topic, _NEW, '00000C02') for fid, topic in places]
               + [_line('01000D09', '00000C01', '01000A07', '00000C02')],
               'TERM': [{'FormID': '01000D77'}],
               'DIAL': [{'FormID': '00000C01', 'EditorID': 'GREETING', 'DATA.Type': '0'},
                        {'FormID': '00000C02', 'EditorID': 'Town', 'DATA.Type': '0', 'QuestCount': '1', 'Quest[0]': _OLD},
                        {'FormID': '00000C03', 'EditorID': 'Shared', 'DATA.Type': '0'}]}
    index = _Index({0xC01: 0xA01, 0xC02: 0xA01, 0xC03: _GENERIC})
    ctx = SimpleNamespace(master_index=index, master_manifest=None, master_record=lambda rec: masters.get(rec['FormID']),
                          master_export=SimpleNamespace(of=lambda _sigs: []))
    plan = {'gated': {}, 'listed': {0xC02}, 'unreachable': set()}
    return records, split_moved_lines(records, ctx, _Writer(), plan).copied, plan


def test_a_moved_line_is_said_from_a_topic_of_its_new_quest(moved):
    """A bark keeps the shared topic, which every quest gets one of; another topic is copied; a generic one stays."""
    records, copied, plan = moved
    assert copied == {'00000D01', '00000D02'}
    copies = {rec['SharedFrom']: rec for rec in records['INFO'] if 'SharedFrom' in rec}
    topic = records['DIAL'][-1]
    assert copies['00000D01']['ParentDIAL'] == '00000C01' and copies['00000D02']['ParentDIAL'] == topic['FormID']
    assert (topic['Quest[0]'], topic['EditorID']) == (_NEW, f'Town_{_NEW}')
    assert int(topic['FormID'], 16) & 0xFFFFFF in plan['listed']


def test_choices_lead_to_the_copy(moved):
    """A line of the new quest leads there alone, one of a third quest to both topics."""
    records = moved[0]
    copy = records['DIAL'][-1]['FormID']
    found = {rec['FormID']: [rec[f'Choice[{i}]'] for i in range(int(rec['ChoiceCount']))] for rec in records['INFO']}
    assert found['00000D01'] == [copy] and found['01000D09'] == ['00000C02', copy]


def _asked(copied: set) -> list:
    """[(function, form)] of a moved line's conditions, with the lines `copied` said elsewhere."""
    gate = build_ctda(FUNC_GET_QUEST_RUNNING, param1=0x00000A01)
    line = pack_record('INFO', 0xD01, 0, pack_string_subrecord('NAM1', 'Hello.') + pack_subrecord('CTDA', gate))
    new, old = _line('00000D01', '00000C01', _NEW), _line('00000D01', '00000C01', _OLD)
    subs = split_subrecords(MovedLines(copied).applied(line, new, old, []))
    return [(struct.unpack_from('<H', p, 8)[0], struct.unpack_from('<I', p, 12)[0]) for s, p in subs if s == b'CTDA']


def test_the_masters_line_falls_silent_or_asks_the_new_quest():
    """A copied line never passes; one in an always-running quest's topic trades the quest it asks about."""
    assert _asked({'00000D01'}) == [(FUNC_GET_IS_ID, 7), (FUNC_GET_QUEST_RUNNING, 0xA01)]
    assert _asked(set()) == [(FUNC_GET_QUEST_RUNNING, 0x01000A02)]
