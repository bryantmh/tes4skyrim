"""The engine comparison finds planted dialogue faults, asking both engines' own condition functions."""
import struct
from types import SimpleNamespace

import pytest

from tools.engine_compare.build import HOSTS
from tools.engine_compare.compare import Comparison
from tools.engine_compare.conditions import Test as Condition, groups, solve
from tools.engine_compare.games import oblivion
from tools.engine_compare.kept import kept_in
from tools.engine_compare.people import Line, Person
from tools.engine_compare.translation import OWN

_IS_ID, _STAGE, _VOICE, _PC_FAME, _GLOBAL_VALUE_OF = 72, 58, 426, 249, 74
_NPC, _OTHER, _QUEST, _TOPIC, _FACTION, _VOICE_TYPE = 0x15599, 0x1559A, 0x452EA, 0x452EB, 0x452EC, 0x1000ABC
_FAME_GLOBAL, _GENERIC, _QUEST_RUNNING = 0x1243A94, 0x452ED, 56

needs_hosts = pytest.mark.skipif(
    not all(path.exists() for host in HOSTS.values() for path in host[3]),
    reason='the decomps are not in references/')


def _test(func: int, value: float, p0: int = 0, flags: int = 0, run_on: int = 0) -> Condition:
    """One condition."""
    return Condition(flags, func, struct.unpack('<I', struct.pack('<f', value))[0], p0, 0, run_on, 0, 0)


def _person(fid: int, voice: int = 0) -> Person:
    """Someone with nothing but an id, a faction and a voice."""
    return Person(fid, 0, 0, 0, {(_FACTION + OWN if fid >= OWN else _FACTION): 0}, voice, ())


def _kinds(source: list, ours: list, topic: str = 'SomeTopic', owner: int = _QUEST, always: set = frozenset()) -> set:
    """What the comparison says about one line of a made-up plugin, its topic owned by `owner`: (kind, detail)."""
    theirs = SimpleNamespace(
        game=oblivion(), names={}, topics={_TOPIC: {'EditorID': topic, 'DATA.Type': '0'}}, cells={}, playable=set(),
        quests={_QUEST: {}}, always_running=always,
        lines={1: Line(1, _TOPIC, _QUEST, source, 0, 0)}, people={fid: _person(fid) for fid in (_NPC, _OTHER)},
        creatures=frozenset(), objects=frozenset(), recorded={}, sounding={}, spoken_by={}, variables={}, led_from={}, lists={})
    converted = SimpleNamespace(
        edids={_FAME_GLOBAL: 'TES4Fame', _GENERIC + OWN: 'TES4DialogueGeneric'}, people={fid + OWN: _person(fid + OWN, _VOICE_TYPE) for fid in (_NPC, _OTHER)},
        lines={1: ours}, owners={1: _TOPIC + OWN}, topic_quest={_TOPIC + OWN: owner + OWN}, voices={}, cells={})
    comparison = Comparison(theirs, converted)
    return {(found.kind, found.detail) for found in comparison.findings(comparison.cases())}


#: A line for one NPC while a quest is below stage 10, in the source.
_SOURCE = [_test(_IS_ID, 1, _NPC), _test(_STAGE, 10, _QUEST, flags=0x80)]

#: The same line, converted.
_OURS = [_test(_IS_ID, 1, OWN | _NPC), _test(_STAGE, 10, OWN | _QUEST, flags=0x80)]


def test_or_groups_end_at_the_first_test_without_the_flag():
    """A | B, C reads as (A or B) and C."""
    a, b, c = _test(1, 1, flags=1), _test(2, 1), _test(3, 1)
    assert groups([a, b, c]) == [[a, b], [c]]


def test_bounds_on_one_fact_are_met_together():
    """A range has a value; a contradiction has none."""
    assert solve([(_test(_STAGE, 10, flags=0x80), True), (_test(_STAGE, 5, flags=0x60), True)])
    assert solve([(_test(_STAGE, 10), True), (_test(_STAGE, 20), True)]) is None


@pytest.mark.parametrize('name, p0, run_on, form, expected', [
    ('GetObjectiveCompleted', 5, 0, 'VMS15', ('tes4objdone_vms15_25', 1, 0)),
    ('GetReputationThreshold', 5, 0, 'RepNVNCR', ('', 1, 0)),
    ('GetActorValue', 9, 1, '', ('tes4playerintelligence', 10, 0)),
    ('GetActorValue', 9, 0, '', ('tes4attributeintelligence', 10, 0)),
    ('GetActorValue', 40, 0, '', ('tes4skillscience', 1, 0))])
def test_a_fallout_fact_is_kept_under_an_exact_name(name, p0, run_on, form, expected):
    """The converter's record for a Fallout read is found by the name the read gives it, with its scale."""
    test = _test(1, 1, p0, run_on=run_on)._replace(p1=25)
    assert kept_in(name, test, form) == expected


@needs_hosts
def test_a_faithful_line_has_no_finding():
    """The same tests under another load index decide the same, and a voice the speaker has is no new demand."""
    assert _kinds(_SOURCE, _OURS) == set()
    assert _kinds(_SOURCE, [*_OURS, _test(_VOICE, 1, _VOICE_TYPE)]) == set()


@needs_hosts
def test_a_dropped_condition_is_found():
    """Without the stage test ours plays at any stage."""
    assert _kinds(_SOURCE, _OURS[:1]) == {('plays anyway', 'GetStage')}


@needs_hosts
def test_an_added_condition_is_found():
    """A state the source never asked for is named."""
    assert _kinds(_SOURCE[:1], _OURS) == {('needs more', 'GetStage')}


@needs_hosts
def test_a_line_given_to_the_wrong_person_never_plays():
    """The one NPC the source lets speak is refused."""
    assert ('never plays', 'GetIsID') in _kinds(_SOURCE, [_test(_IS_ID, 1, OWN | _OTHER), _OURS[1]])


@needs_hosts
def test_a_reused_function_number_is_not_the_same_function():
    """249 is GetPCFame in Oblivion and IsInDialogueWithPlayer in Skyrim, so fame is reported as gone."""
    assert ('plays anyway', 'GetPCFame') in _kinds([_test(_PC_FAME, 5, flags=0x60)], [_test(_PC_FAME, 1)])


@needs_hosts
def test_a_known_rewrite_is_the_same_test():
    """Fame read from the global the scripts keep it in decides the same."""
    assert _kinds([_test(_PC_FAME, 5, flags=0x60)], [_test(_GLOBAL_VALUE_OF, 5, _FAME_GLOBAL, flags=0x60)]) == set()


@needs_hosts
def test_a_greeting_that_is_barked_is_found():
    """A GREETING opens a conversation; without the test for one it plays as the player walks by."""
    assert _kinds(_SOURCE, _OURS, 'GREETING') == {('wrong moment', 'barked')}
    assert _kinds(_SOURCE, [*_OURS, _test(_PC_FAME, 1)], 'GREETING') == set()


@needs_hosts
def test_a_line_that_outlives_its_quest_is_found():
    """In the generic quest's topic a line needs its own quest running, unless that one always runs."""
    assert _kinds(_SOURCE, _OURS, owner=_GENERIC) == {('plays anyway', 'its quest running')}
    assert _kinds(_SOURCE, _OURS, owner=_GENERIC, always={_QUEST}) == set()
    assert _kinds(_SOURCE, [*_OURS, _test(_QUEST_RUNNING, 1, OWN | _QUEST)], owner=_GENERIC) == set()
