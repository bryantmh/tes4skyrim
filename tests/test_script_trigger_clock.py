"""GetSecondsPassed inside a trigger block counts the time between runs of that block.

See: docs/commentary/script_convert.md#a-trigger-body-has-its-own-clock
"""

from script_convert.converter import ScriptConverter
from script_convert.cross_ref import CrossRefGraph

TIMED = """scn T
float timer
begin onTrigger player
  set timer to timer + GetSecondsPassed
end
"""
POLL = "begin GameMode\n  set timer to timer - GetSecondsPassed\nend\n"
ENTER = "begin onTriggerEnter player\n  set timer to 5\nend\n"


def _convert(source: str) -> str:
    return ScriptConverter(CrossRefGraph()).convert_standalone('T', source, 'ObjectReference', 'T')


def _part(out: str, opener: str, closer: str) -> str:
    return out.split(opener)[1].split(closer)[0]


def test_the_body_times_itself_for_the_filtered_actor():
    """The clock runs inside the filter's guard, so another actor in the box takes none of the time."""
    body = _part(_convert(TIMED), 'Function TES4_OnTriggerBody(', 'EndFunction')
    assert body.index('Game.GetPlayer()') < body.index('TES4_TriggerSeconds = TES4_TriggerNow - TES4_LastTrigger')
    assert 'timer = timer + TES4_TriggerSeconds' in body
    assert 'TES4_SecondsPassed' not in body


def test_the_poll_keeps_its_own_seconds():
    """A GameMode block beside the trigger still reads the length of its own pass."""
    out = _convert(TIMED + POLL)
    assert 'TES4_SecondsPassed' in _part(out, 'Event OnUpdate()', 'EndEvent')
    assert 'TES4_TriggerSeconds' not in _part(out, 'Event OnUpdate()', 'EndEvent')


def test_entering_restarts_the_clock():
    """Time outside the box is not counted, whether the enter event is generated or the script's own."""
    for source in (TIMED, TIMED + ENTER):
        entry = _part(_convert(source), 'Event OnTriggerEnter(ObjectReference akActionRef)', 'EndEvent')
        assert entry.strip().startswith('TES4_LastTrigger = 0.0')


def test_a_trigger_that_reads_no_seconds_has_no_clock():
    """Other trigger scripts are unchanged."""
    assert 'TES4_LastTrigger' not in _convert(TIMED.replace('GetSecondsPassed', '1'))


def test_a_held_pass_stops_its_clock_as_the_dialogue_does():
    """A poll held by a talk asks the shared rule, which covers a greeting spoken without a menu."""
    talks = POLL.replace("end\n", "  SayTo player GREETING\nend\n")
    out = ScriptConverter(CrossRefGraph()).convert_standalone("T", "scn T\nfloat timer\n" + talks, "Actor", "T")
    held = _part(_part(out, "Event OnUpdate()", "EndEvent"), "PlayerIsInDialogue()", "Return")
    assert held.index("TES4Polyfill.DialogueStopsClock()") < held.index("TES4_LastTick = Utility.GetCurrentRealTime()")
