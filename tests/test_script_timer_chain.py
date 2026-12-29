"""One slow poll pass never pays for two steps of a timer chain (Nehrim's CalistoScn, MQ19 stages 5 to 10)."""
from script_convert.converter import ScriptConverter
from script_convert.cross_ref import CrossRefGraph

CHAIN = """Scriptname ChainScript
float timer
float other
short state
begin gamemode
if state == 1
    set timer to timer + getsecondspassed
    if timer > 4
        set timer to 0
        set state to 2
    endif
endif
if state == 2
    set timer to timer + getsecondspassed
    set other to other + getsecondspassed
endif
end
"""


def _pass(source: str) -> str:
    """The poll pass of `source` as a converted object script."""
    psc = ScriptConverter(CrossRefGraph()).convert_standalone('ChainScript', source, 'ObjectReference', 'ChainScript')
    return psc.split('Event OnUpdate()')[1].split('EndEvent')[0]


def test_a_reset_timer_gets_none_of_the_time_before_its_reset():
    """The second step advances by the timer's own share, which the reset has emptied; the other timer keeps the pass.

    See: docs/commentary/script_convert.md#a-pass-counts-once-per-timer
    """
    lines = [line.strip() for line in _pass(CHAIN).split('\n')]
    assert lines.count('timer = timer + TES4_Elapsed_timer') == 2
    assert lines[lines.index('timer = 0') + 1] == 'TES4_Elapsed_timer = 0.0'
    assert 'other = other + TES4_SecondsPassed' in lines
    assert lines.index('Float TES4_Elapsed_timer = TES4_SecondsPassed') < lines.index('timer = timer + TES4_Elapsed_timer')


def test_a_timer_advanced_only_above_its_reset_is_left_alone():
    """Without a second step below the reset nothing changes."""
    single = CHAIN.replace('    set timer to timer + getsecondspassed\n    set other', '    set other')
    assert 'TES4_Elapsed' not in _pass(single)
