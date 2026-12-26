"""An effect's start and end blocks act on the actor their event names.

See: docs/commentary/script_convert.md#an-effect-end-names-its-target
"""

_NAMES_TARGET = ('Event OnEffectStart(', 'Event OnEffectFinish(')
_LOST = 'GetTargetActor()'


def act_on_event_target(lines: list) -> list:
    """`lines` with `GetTargetActor()` written `akTarget` inside OnEffectStart and OnEffectFinish; other blocks stay."""
    out, inside = [], False
    for line in lines:
        inside = line.startswith(_NAMES_TARGET) or (inside and line != 'EndEvent')
        out.append(line.replace(_LOST, 'akTarget') if inside else line)
    return out
