"""An OnEffectFinish body reaches its target through the event's own parameter.

See: docs/commentary/script_convert.md#an-effect-end-names-its-target
"""
from script_convert.effect_end import end_on_event_target


def test_only_the_end_block_names_the_events_target():
    """The start block keeps GetTargetActor(); the end block uses akTarget, and the next block is untouched."""
    lines = ['Event OnEffectStart(Actor akTarget, Actor akCaster)',
             '  TES4Polyfill.SetRestrained(GetTargetActor(), true, TES4Restrained)', 'EndEvent',
             'Event OnEffectFinish(Actor akTarget, Actor akCaster)',
             '  TES4Polyfill.SetRestrained(GetTargetActor(), false, TES4Restrained)', 'EndEvent',
             'Event OnUpdate()', '  GetTargetActor().Kill()', 'EndEvent']
    out = end_on_event_target(lines)
    assert out[4] == '  TES4Polyfill.SetRestrained(akTarget, false, TES4Restrained)'
    assert out[:4] + out[5:] == lines[:4] + lines[5:]
