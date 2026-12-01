"""A TES4 variable named `Self` stays that variable in a comparison; a magic effect's Self is its target."""
from script_convert.converter import ScriptConverter
from script_convert.cross_ref import CrossRefGraph

SPELL = ('scn SE05HerdirTortureSpellScript\nref Self\nBegin ScriptEffectStart\nset Self to GetSelf\n'
         'if ( Self == SEHerdirRef.TargetRef )\nset SEHerdirRef.TargetHit to 1\nendif\nEnd\n')


def test_a_declared_self_variable_is_compared_as_itself():
    """SE05HerdirTortureSpellScript: `ref Self` set from GetSelf; casting the effect left TargetHit 0 forever."""
    out = ScriptConverter(CrossRefGraph()).convert_standalone('T', SPELL, 'ActiveMagicEffect', 'T')
    assert 'If (mySelf == SEHerdirRef.TargetRef)' in out
    assert '(Self as Actor)' not in out


def test_a_declared_self_variable_receives_calls_after_the_effect_ends():
    """`Self.StartConversation` in ScriptEffectFinish goes to the stored target, not GetTargetActor() (gone by then)."""
    src = ('scn T\nref Self\nBegin ScriptEffectStart\nset Self to GetSelf\nEnd\n'
           'Begin ScriptEffectFinish\nSelf.Say Hit\nEnd\n')
    out = ScriptConverter(CrossRefGraph()).convert_standalone('T', src, 'ActiveMagicEffect', 'T')
    finish = out.split('Event OnEffectFinish', 1)[1]
    assert 'mySelf' in finish.split('EndEvent', 1)[0] and 'GetTargetActor()' not in finish.split('EndEvent', 1)[0]
