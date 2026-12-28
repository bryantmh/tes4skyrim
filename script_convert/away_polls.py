"""An actor's GameMode poll that acts on the player being elsewhere keeps passing while the actor is unloaded.

See: docs/commentary/script_convert.md#a-poll-that-waits-for-the-player-to-leave
"""
import re

#: The emitted form of `GetInSameCell Player == 0` on the script's own reference.
_AWAY_TEST = re.compile(r'!\(Self\.GetParentCell\(\) == Player\.GetParentCell\(\)\)', re.I)
#: A gated re-arm of the poll: indent, the gate line, the registration.
_ARM = re.compile(r'^([ \t]*)(If \(TES4Polyfill\.SafeGameModeGate\(Self\)\))\n([ \t]*RegisterForSingleUpdate\([^)]*\))\n'
                  r'\1EndIf$', re.M)
#: The poll event with its body.
_POLL = re.compile(r'^Event OnUpdate\(\)\n.*?^EndEvent$', re.M | re.S)

#: Game hours between the source engine's passes over an actor just left, and over one in low processing.
JUST_LEFT_HOURS, LOW_HOURS = '0.15', '1.0'


def _keep_passing(arm: re.Match) -> str:
    """The re-arm `arm`, with a game-time pass where the gate is shut."""
    pad, gate, register = arm.groups()
    return '\n'.join([pad + gate, f'{pad}  TES4_AwayHours = {JUST_LEFT_HOURS}', register,
                      f'{pad}ElseIf !IsDisabled()', f'{pad}  RegisterForSingleUpdateGameTime(TES4_AwayHours)',
                      f'{pad}EndIf'])


def pass_while_away(body: list, extends: str) -> list:
    """`body`, whose poll also passes on game time while its actor is unloaded, if it tests for an absent player."""
    text = '\n'.join(body)
    poll = _POLL.search(text)
    if extends != 'Actor' or not poll or not _AWAY_TEST.search(poll.group()):
        return body
    clock = ['  TES4_LastTick = 0.0'] if 'Float TES4_LastTick' in text else []
    text = text[:poll.start()] + _ARM.sub(_keep_passing, poll.group()) + text[poll.end():]
    return text.split('\n') + ['', f'Float TES4_AwayHours = {JUST_LEFT_HOURS}', '', 'Event OnUpdateGameTime()',
                               f'  TES4_AwayHours = {LOW_HOURS}', *clock, '  OnUpdate()', 'EndEvent']
