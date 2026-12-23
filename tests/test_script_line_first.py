"""A greeting said in the same straight run as a combat start is asked for first.

See: docs/commentary/script_convert.md#a-greeting-comes-before-the-fight
"""
from script_convert.line_first import greeting_before_fight

_SAY = '    TES4Polyfill.SayGreeting(Self, G, S)'
_FIGHT = '    TES4Polyfill.ForceCombatApproach(m, t, A, V, C)'


def test_the_fight_waits_for_the_greeting():
    """The stage stays ahead of the line, the combat start goes below it, and what follows keeps its place."""
    lines = ['  If (x)', _FIGHT, '    TES4Polyfill.SetStage(Q, 30)', _SAY, '    warnung = 5', '  EndIf']
    assert greeting_before_fight(lines) == ['  If (x)', '    TES4Polyfill.SetStage(Q, 30)', _SAY, _FIGHT,
                                            '    warnung = 5', '  EndIf']


def test_a_fight_in_another_block_stays():
    """A combat start before a control line or after the greeting is not moved."""
    lines = [_FIGHT, '    If (y)', '    EndIf', _SAY, _FIGHT]
    assert greeting_before_fight(lines) == lines
