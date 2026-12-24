"""A greeting whose own result moves its quest on still offers its choices.

See: docs/commentary/tes5_import_quest.md#a-greeting-that-moves-its-own-quest-on
"""

import struct

from tes5_import.dialogue.own_stage import quest_ids, revealer_gates
from tes5_import.dialogue.quest import bark_choice_gate_bytes

QUESTS = quest_ids([{'EditorID': 'MQ11', 'FormID': '001D62B0'}])


def _stage(op: int, value: float) -> str:
    """A TES4 GetStage MQ11 condition as the export writes it."""
    return struct.pack('<B3xfHHII4x', op, value, 58, 0, 0x1D62B0, 0).hex()


def _greeting(result: str, *conditions) -> dict:
    """A greeting INFO with these conditions and this result script."""
    return {'ResultScript': result, **{f'Condition[{i}].Raw': raw for i, raw in enumerate(conditions)}}


def _tests(gate: list) -> list:
    """[(operator, value)] of a gate's conditions."""
    return [(ctda[0] & 0xE0, struct.unpack_from('<f', ctda, 4)[0]) for ctda, _cis2 in gate]


def test_the_stage_it_sets_opens_a_second_window():
    """Callisto's report greeting: MQ11 40 to 49, and 50, which its own result sets."""
    rec = _greeting('Player.RemoveItem "Bericht" 1\r\nSetStage MQ11 50', _stage(0x80, 50), _stage(0x60, 40))
    gates = revealer_gates(rec, 0, {}, QUESTS)
    assert [_tests(g) for g in gates] == [[(0x80, 50), (0x60, 40)], [(0x00, 50), (0x60, 40)]]
    packed = bark_choice_gate_bytes(gates)
    assert packed.count(b'CTDA') == 3


def test_a_stage_inside_the_window_changes_nothing():
    """A result that keeps the greeting live, sets another quest or no stage leaves the one gate."""
    window = (_stage(0x80, 50), _stage(0x60, 40))
    for result in ('SetStage MQ11 45', 'SetStage MQ12 5', 'Player.AddItem Gold001 1'):
        assert len(revealer_gates(_greeting(result, *window), 0, {}, QUESTS)) == 1


def test_a_greeting_without_a_window_stays_ungated():
    """No timing condition: an empty gate, as before."""
    assert revealer_gates(_greeting('SetStage MQ11 50'), 0, {}, QUESTS) == [[]]
