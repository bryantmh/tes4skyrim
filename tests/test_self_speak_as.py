"""A script speaking as an NPC from its own reference gets that reference's speaker and scene.

See: docs/commentary/tes5_import_dialogue.md#a-script-speaking-as-another-from-its-own-reference
"""
import pytest

from script_convert.converter import ScriptConverter
from script_convert.cross_ref import CrossRefGraph
from tes5_import.dialogue import speak_as

#: Nehrim's MQ02TriggerSaranthaSCN shape, with the export's escaped tabs and line breaks.
TRIGGER = 'scn T\\r\\nBegin GameMode\\r\\n\\t\\tsay MQ02SaranthaOff 1 "Sarantha02" 1\\r\\n\\t;say Other 1 Sarantha02\\r\\nEnd'


def test_a_receiver_less_speak_as_say_plays_the_scene_named_for_self():
    """The trigger's own Say speaks through `TES4Scene_self_<voice>_<topic>`."""
    xref = CrossRefGraph()
    xref.edid_to_formid.update({'sarantha02': '001EDA0E', 'mq02saranthaoff': '001EDA00'})
    xref.record_type.update({'001EDA0E': 'NPC_', '001EDA00': 'DIAL'})
    src = 'scn T\nbegin GameMode\nsay MQ02SaranthaOff 1 "Sarantha02" 1\nend\n'
    out = ScriptConverter(xref).convert_standalone('T', src, 'ObjectReference', 'T')
    assert 'TES4Polyfill.SpeakAs(MQ02SaranthaOff, TES4Scene_self_sarantha02_mq02saranthaoff' in out


@pytest.mark.parametrize('trigger', [TRIGGER, TRIGGER.replace('MQ02SaranthaOff', '"MQ02SaranthaOff"')])
def test_every_placed_reference_of_the_script_is_an_emitter(trigger):
    """Each REFR whose base runs the script is a site, its names in quotes or not; a commented-out Say is none."""
    speak_as.reset()
    by_type = {
        'SCPT': [{'FormID': '001ED959', 'SCTX': trigger}],
        'ACTI': [{'FormID': '001ED9DC', 'SCRI': '001ED959'}],
        'REFR': [{'FormID': '001EE249', 'NAME': '001ED9DC'}, {'FormID': '001EE24A', 'NAME': '00000001'}],
        'DIAL': [{'EditorID': 'MQ02SaranthaOff'}, {'EditorID': 'Other'}],
        'NPC_': [{'EditorID': 'Sarantha02'}],
    }
    sites = speak_as.scan_speak_as_calls(by_type)
    assert sites == [('ref001ee249', 'sarantha02', 'mq02saranthaoff', True)]
