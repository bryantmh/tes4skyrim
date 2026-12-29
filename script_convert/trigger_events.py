"""Papyrus events for a converted `begin OnTrigger` body.

See: docs/commentary/script_convert.md#one-trigger-at-a-time
"""

from script_convert.poll_motion import TES4_FRAME_RATE

#: What GetSecondsPassed reads inside an OnTrigger body.
TRIGGER_SECONDS = 'TES4_TriggerSeconds'

#: The next run of the body counts one frame: the actor was not in the box until now.
CLOCK_RESTART = '  TES4_LastTrigger = 0.0'


def reads_clock(body: list) -> bool:
    """Does this converted OnTrigger body read its elapsed seconds?"""
    return any(TRIGGER_SECONDS in line for line in body)


def clocked(body: list) -> list:
    """`body` after the lines that time it, when it reads the seconds since it last ran.

    See: docs/commentary/script_convert.md#a-trigger-body-has-its-own-clock
    """
    if not reads_clock(body):
        return body
    frame = f'{1 / TES4_FRAME_RATE:.4f}'
    return ['  Float TES4_TriggerNow = Utility.GetCurrentRealTime()',
            '  Float TES4_TriggerGameNow = Utility.GetCurrentGameTime()',
            f'  {TRIGGER_SECONDS} = TES4_TriggerNow - TES4_LastTrigger',
            f'  If TES4_LastTrigger <= 0.0 || {TRIGGER_SECONDS} < 0.0',
            f'    {TRIGGER_SECONDS} = {frame}',
            f'  ElseIf {TRIGGER_SECONDS} > 1.0',
            f'    {TRIGGER_SECONDS} = TES4Polyfill.WorldSeconds({TRIGGER_SECONDS}, '
            f'TES4_TriggerGameNow - TES4_LastGameTrigger, {frame})',
            '  EndIf',
            '  TES4_LastTrigger = TES4_TriggerNow',
            '  TES4_LastGameTrigger = TES4_TriggerGameNow'] + body


def restart_on_entry(on_trigger: list, on_enter: list) -> None:
    """Make a script's own OnTriggerEnter body restart the clock its OnTrigger body reads."""
    if on_enter and reads_clock(on_trigger):
        on_enter.insert(0, CLOCK_RESTART)


def _clock_state(body: list) -> list:
    """The clock's backing variables, for a body that reads it."""
    if not reads_clock(body):
        return []
    return [f'Float {TRIGGER_SECONDS} = 0.0', 'Float TES4_LastTrigger = 0.0', 'Float TES4_LastGameTrigger = 0.0', '']


def trigger_events(opener: str, closer: str, body: list, authored_entry: bool) -> list:
    """The events that run a merged OnTrigger body every frame, as TES4 did.

    See: docs/commentary/script_convert.md#one-trigger-at-a-time
    """
    entry = [] if authored_entry else _entry_delegates(reads_clock(body))
    return _clock_state(body) + _one_trigger_at_a_time(opener, closer, body) + entry


def _one_trigger_at_a_time(opener: str, closer: str, body: list) -> list:
    """OnTrigger that skips an event while the previous one still runs.

    The body is a function so a TES4 `return` inside it still clears the busy flag.
    See: docs/commentary/script_convert.md#one-trigger-at-a-time
    """
    return (['Bool TES4_TriggerBusy = False', '', opener,
             '  If TES4_TriggerBusy', '    Return', '  EndIf',
             '  TES4_TriggerBusy = True', '  TES4_OnTriggerBody(akActionRef)',
             '  TES4_TriggerBusy = False', closer, '',
             'Function TES4_OnTriggerBody(ObjectReference akActionRef)']
            + body + ['EndFunction', ''])


def _entry_delegates(timed: bool) -> list:
    """OnTriggerEnter running the OnTrigger body: Skyrim sends no OnTrigger for a fast crossing."""
    return ['Event OnTriggerEnter(ObjectReference akActionRef)'] + [CLOCK_RESTART] * timed + [
            '  OnTrigger(akActionRef)',
            'EndEvent', '']
