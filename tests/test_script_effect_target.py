"""An effect event's body reaches its target through the event's own parameter.

See: docs/commentary/script_convert.md#an-effect-end-names-its-target
"""
from script_convert.effect_target import act_on_event_target


def test_the_start_and_end_blocks_name_the_events_target():
    """The start and end blocks use akTarget; a block without that parameter keeps GetTargetActor()."""
    lines = ['Event OnEffectStart(Actor akTarget, Actor akCaster)',
             '  TES4Polyfill.SetRestrained(GetTargetActor(), true, TES4Restrained)', 'EndEvent',
             'Event OnEffectFinish(Actor akTarget, Actor akCaster)',
             '  TES4Polyfill.SetRestrained(GetTargetActor(), false, TES4Restrained)', 'EndEvent',
             'Event OnUpdate()', '  GetTargetActor().Kill()', 'EndEvent']
    out = act_on_event_target(lines)
    assert out[1] == '  TES4Polyfill.SetRestrained(akTarget, true, TES4Restrained)'
    assert out[4] == '  TES4Polyfill.SetRestrained(akTarget, false, TES4Restrained)'
    assert out[5:] == lines[5:]
