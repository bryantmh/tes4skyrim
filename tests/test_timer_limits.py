"""A GetSecondsPassed timer a GameMode pass tests stops at the limit it crosses.

See: docs/commentary/script_convert.md#a-timer-stops-at-its-limit
"""
from script_convert.converter import ScriptConverter
from script_convert.cross_ref import CrossRefGraph

#: MQ01BootScript's shape: a rising timer moves the boat, a `>=` test ends the ride.
BOAT = ('scn B\nfloat Timer\nshort Zeit\nshort state\nbegin GameMode\nif state == 1\n'
        'set Timer to Timer + GetSecondsPassed\nsetpos x Timer\n'
        'if ( Timer >= Zeit )\nset state to 3\nendif\nendif\nend\n')


def _convert(src: str) -> str:
    """Papyrus for `src` as a standalone ObjectReference script."""
    return ScriptConverter(CrossRefGraph()).convert_standalone('B', src, 'ObjectReference', 'B')


def test_a_rising_timer_steps_up_to_the_limit_its_body_tests():
    """The boat's step lands on Zeit, so the ride ends where the script puts it."""
    out = _convert(BOAT)
    assert 'Timer = Timer + TES4Polyfill.StepTo(Timer as Float, TES4_SecondsPassed as Float, Zeit as Float, true)' in out


def test_a_falling_timer_steps_down_to_its_limit():
    """A countdown tested with `<= 0` stops at 0."""
    src = ('scn D\nfloat Down\nbegin GameMode\nset Down to Down - GetSecondsPassed\n'
           'if Down <= 0\nset Down to 5\nendif\nend\n')
    assert 'TES4Polyfill.StepTo(Down as Float, TES4_SecondsPassed as Float, 0 as Float, false)' in _convert(src)


def test_a_strict_test_or_an_untested_timer_steps_in_full():
    """Landing on a `>` limit would fail it; a timer no `if` tests has no limit."""
    strict = _convert(BOAT.replace('Timer >= Zeit', 'Timer > Zeit'))
    untested = _convert(BOAT.replace('if ( Timer >= Zeit )\nset state to 3\nendif\n', ''))
    assert 'StepTo' not in strict and 'StepTo' not in untested


def test_a_short_timer_keeps_its_integer_cast():
    """fbmwCO7QScript adds seconds to a `short`: the stepped sum is cast like any Float put in one."""
    out = _convert(BOAT.replace('float Timer', 'short Timer').replace('Zeit )', '15 )'))
    assert 'Timer = (Timer + TES4Polyfill.StepTo(Timer as Float, TES4_SecondsPassed as Float, 15 as Float, true)) as Int' in out
