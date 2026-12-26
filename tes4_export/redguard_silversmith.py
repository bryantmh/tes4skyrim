"""Krisandra's trade, which Redguard never gave her: her answers to being asked what she sells, each opening the barter menu.

See: docs/commentary/tes4_export_redguard.md#silversmith
"""

from .record_types.common import escape_value
from .record_types.morrowind_bark_conditions import ctda
from .redguard_dialogue import BARTER, GET_GLOBAL_VALUE, GET_IS_ID, SHARED, voice_folder
from .redguard_talk import Speaker, Talk

#: Her script's name, her talk's quest, and the global that says she was asked before.
KEEPER, TRADE_QUEST, ASKED = 'KRISAND', ('RGTrade', 'Redguard Trade', 60), 'RGSilversmithAsked'
#: What Cyrus asks.
QUESTION = 'What do you have for sale?'
#: Her variables as (index, operator against 1): Cyrus refused to help her, and has not helped since.
REFUSED, HELPED = (21, 0x00), (22, 0x20)


def export_silversmith(run, people, dialogue, lines: list, voices: dict) -> None:
    """Her answers (`lines`, said by `voices`): a cold one while she is let down, else her first, else her usual."""
    asked = run.form_id(f'glob:{ASKED}')
    run.out['GLOB'].append((asked, [f'EditorID={ASKED}', 'FNAM.Type=s', 'FLTV.Value=0.0']))
    speaker = Speaker((ctda(GET_IS_ID, int(people.made[KEEPER], 16)), ''), voice_folder(run, *people.voices[KEEPER]))
    talk, topic = Talk(run, TRADE_QUEST, speaker, lines, voices), (SHARED['barter'], BARTER)

    def variable(index: int, operator: int) -> tuple:
        """The test of one of her script's variables against 1."""
        name = dialogue.global_for(f'L:{KEEPER}:{index}', [])
        return ctda(GET_GLOBAL_VALUE, int(run.form_id(f'glob:{name}'), 16), 1.0, operator), ''

    more = [f'RNAM={escape_value(QUESTION)}', 'ChoiceCount=0']
    talk.say('trade_cold', 'info:trade:cold', topic, 0, [variable(*REFUSED), variable(*HELPED)], more)
    talk.say('trade_first', 'info:trade:first', topic, 0, [(ctda(GET_GLOBAL_VALUE, int(asked, 16), 0.0), '')],
             [*more, f'ResultScript=set {ASKED} to 1'])
    talk.say('trade_again', 'info:trade:again', topic, 0, [], more)
