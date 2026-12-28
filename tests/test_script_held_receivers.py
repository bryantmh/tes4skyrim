"""A call on a script's own reference variable goes to a copy, so emptying the variable cannot strand a lock."""
from script_convert.converter import ScriptConverter
from script_convert.cross_ref import CrossRefGraph
from script_convert.held_receivers import call_on_copies

TORTURER = ('scn SEHerdirScript\nref TargetRef\nshort idle\nBegin GameMode\n'
            'if ( TargetRef.GetSitting == 0 )\nset idle to 1\nendif\nTargetRef.Say Hit\nEnd\n')


def test_a_call_on_a_reference_variable_is_made_on_a_copy():
    """SEHerdirScript: `TargetRef` is emptied by the prisoner's line while the poll's call on it waits."""
    out = ScriptConverter(CrossRefGraph()).convert_standalone('T', TORTURER, 'Actor', 'T')
    assert '(TargetRef as Actor).GetSitState()' in out
    assert ' TargetRef.' not in out and '(TargetRef.' not in out


def test_only_calls_on_the_named_variables_change():
    """Members of others, assignments, plain reads, text and comments stay; value types have no methods."""
    lines = ['  If (target.IsDead() && Other.target.IsDead())', '  target = None', '  Debug.Trace("target.IsDead()")',
             '  x = 1 ; target.IsDead()', '  targets.Clear()']
    out = call_on_copies(lines, [('Target', 'Actor'), ('x', 'Int')])
    assert out == ['  If ((target as Actor).IsDead() && Other.target.IsDead())'] + lines[1:]
