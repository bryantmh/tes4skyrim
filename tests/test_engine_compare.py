"""The engine comparison finds planted dialogue faults, asking both engines' own condition functions."""
import struct

import pytest

from tools.engine_compare.build import HOSTS
from tools.engine_compare.compare import Test as Condition, compare, groups, situations, solve

_IS_ID, _STAGE, _VOICE, _PC_FAME, _GLOBAL_VALUE_OF = 72, 58, 426, 249, 74
_NPC, _QUEST = 0x15599, 0x452EA

needs_hosts = pytest.mark.skipif(
    not all(path.exists() for host in HOSTS.values() for path in host[3]),
    reason='the decomps are not in references/')


def _test(func: int, value: float, p0: int = 0, flags: int = 0, run_on: int = 0) -> Condition:
    """One condition."""
    return Condition(flags, func, struct.unpack('<I', struct.pack('<f', value))[0], p0, 0, run_on, 0, 0)


#: A line for one NPC while a quest is below stage 10, in the source.
_SOURCE = [_test(_IS_ID, 1, _NPC), _test(_STAGE, 10, _QUEST, flags=0x80)]

#: The same line, converted.
_OURS = [_test(_IS_ID, 1, 0x01000000 | _NPC), _test(_STAGE, 10, 0x01000000 | _QUEST, flags=0x80)]


def _kinds(source: list, ours: list) -> list:
    """What the comparison says about one line: (kind, source functions, functions only ours asks)."""
    return [row[1:] for row in compare({1: source}, {1: ours})[0]]


def test_or_groups_end_at_the_first_test_without_the_flag():
    """A | B, C reads as (A or B) and C."""
    a, b, c = _test(1, 1, flags=1), _test(2, 1), _test(3, 1)
    assert groups([a, b, c]) == [[a, b], [c]]


def test_each_group_fails_once_and_the_impossible_is_left_out():
    """Two tests of one fact are met together; a contradiction makes no situation."""
    assert [case.failed for case in situations(1, _SOURCE)] == [-1, 0, 1]
    assert solve([(_test(_STAGE, 10, flags=0x80), True), (_test(_STAGE, 5, flags=0x60), True)])
    assert solve([(_test(_STAGE, 10), True), (_test(_STAGE, 20), True)]) is None


@needs_hosts
def test_a_faithful_line_has_no_finding():
    """The same tests under another load index decide the same."""
    assert _kinds(_SOURCE, _OURS) == []


@needs_hosts
def test_a_dropped_condition_is_found():
    """Without the stage test ours plays at any stage."""
    assert _kinds(_SOURCE, _OURS[:1]) == [('plays anyway', 'GetStage', '')]


@needs_hosts
def test_an_added_condition_is_found():
    """A voice type the source never asked for is named."""
    ours = [*_OURS, _test(_VOICE, 1, 0x01000ABC)]
    assert ('needs more', '', 'GetIsVoiceType') in _kinds(_SOURCE, ours)


@needs_hosts
def test_a_reused_function_number_is_not_the_same_function():
    """249 is GetPCFame in Oblivion and IsInDialogueWithPlayer in Skyrim, so fame is reported as gone."""
    kinds = _kinds([_test(_PC_FAME, 5, flags=0x60)], [_test(_PC_FAME, 1)])
    assert ('plays anyway', 'GetPCFame', 'IsInDialogueWithPlayer') in kinds


@needs_hosts
def test_a_known_rewrite_is_the_same_test():
    """Fame read from the global the scripts keep it in decides the same."""
    fame = _test(_PC_FAME, 5, flags=0x60)
    assert _kinds([fame], [_test(_GLOBAL_VALUE_OF, 5, 0x01243A94, flags=0x60)]) == []
