"""A Fallout speaker whose greeting leads on by itself opens a scripted talk by activation.

See: docs/commentary/tes5_import_dialogue.md#a-scripted-greeting-that-leads-on
"""

import struct

from tes5_import.dialogue import force_greets
from tes5_import.dialogue.follow_ups_falloutnv import leading_speakers

SUNNY, EASY_PETE = 0x01104E84, 0x01104C7F


class _Writer:
    """Collects records and hands out ids in order."""

    def __init__(self):
        """No records yet."""
        self.records, self.next = [], 0x01000800

    def derive_formid(self, _site, _key):
        """The next id."""
        self.next += 1
        return self.next

    def add_record(self, sig, data):
        """Keep one record."""
        self.records.append((sig, data))


def _written(leading: set) -> list:
    """The records of a two-slot greeting pool."""
    writer = _Writer()
    force_greets.write_force_greet_quest(writer, {'': (0, 2)}, {}, leading)
    return writer.records


def test_a_pool_without_leading_speakers_keeps_one_package_per_slot():
    """Oblivion's pools do not change."""
    records = _written(set())
    assert [sig for sig, _ in records] == ['PACK', 'PACK', 'QUST']
    assert records[-1][1].count(b'ALPC') == 2


def test_leading_speakers_get_their_own_package_first():
    """Each slot lists the activating package, gated on the speakers, before the ForceGreet."""
    records = _written({SUNNY, EASY_PETE})
    leads = [data for sig, data in records if sig == 'PACK' and b'TES4ForceGreetLead_' in data]
    assert len(leads) == 2 and records[-1][1].count(b'ALPC') == 4
    for data in leads:
        assert b'Fragment_Activate' in data
        for npc in (SUNNY, EASY_PETE):
            assert struct.pack('<HHI', 72, 0, npc) in data
    first = records[-1][1].index(b'ALPC')
    assert struct.unpack_from('<I', records[-1][1], first + 6)[0] == struct.unpack_from('<I', leads[0], 12)[0]


def test_leading_speakers_come_from_greetings_with_follow_ups():
    """A follow-up outside GREETING, or a greeting without one, names nobody."""
    is_sunny = '000000000000803f48000000844e1000000000000000000000000000'
    line = {'ParentDIAL': '000000C8', 'Condition[0].Raw': is_sunny, 'FollowUpCount': '1'}
    topics = [{'FormID': '000000C8', 'EditorID': 'GREETING'}, {'FormID': '000000C9', 'EditorID': 'OTHER'}]
    found = leading_speakers({'DIAL': topics, 'INFO': [line]})
    assert {fid & 0xFFFFFF for fid in found} == {0x104E84}
    assert not leading_speakers({'DIAL': topics, 'INFO': [{**line, 'FollowUpCount': '0'}]})
    assert not leading_speakers({'DIAL': topics, 'INFO': [{**line, 'ParentDIAL': '000000C9'}]})
