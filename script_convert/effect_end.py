"""An effect's end block acts on the actor its event names.

See: docs/commentary/script_convert.md#an-effect-end-names-its-target
"""

_END = 'Event OnEffectFinish('
_LOST = 'GetTargetActor()'


def end_on_event_target(lines: list) -> list:
    """`lines` with `GetTargetActor()` written `akTarget` inside OnEffectFinish; every other block stays."""
    out, ending = [], False
    for line in lines:
        ending = line.startswith(_END) or (ending and line != 'EndEvent')
        out.append(line.replace(_LOST, 'akTarget') if ending else line)
    return out
