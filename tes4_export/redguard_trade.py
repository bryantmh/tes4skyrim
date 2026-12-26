"""Trade Redguard never gave its people: what Cyrus asks Krisandra and Urik, and their answers, each opening the barter menu.

See: docs/commentary/tes4_export_redguard.md#silversmith
See: docs/commentary/tes4_export_redguard.md#fence
"""

from dataclasses import dataclass

from .record_types.common import escape_value
from .record_types.morrowind_bark_conditions import ctda
from .redguard_dialogue import BARTER, GET_GLOBAL_VALUE, GET_IS_ID, SHARED, voice_folder
from .redguard_talk import Speaker, Talk

#: The quest of this talk.
TRADE_QUEST = ('RGTrade', 'Redguard Trade', 60)


@dataclass(frozen=True)
class Trader:
    """Who trades (the script's name), what Cyrus asks, the global that says he asked before, the start of the lines'
    keys, and, for a cold answer, the trader's variables as (index, operator against 1)."""
    name: str
    question: str
    asked: str
    key: str
    cold: tuple = ()


#: Krisandra is cold while Cyrus has refused to help her (21) and has not helped since (22).
TRADERS = (Trader('KRISAND', 'What do you have for sale?', 'RGSilversmithAsked', 'trade', ((21, 0x00), (22, 0x20))),
           Trader('URIK', "I've come by some goods. No questions asked?", 'RGFenceAsked', 'fence'))


def export_trade(run, people, dialogue, lines: list, voices: dict) -> None:
    """Each trader's answers (`lines`, said by `voices`): a cold one while let down, else the first, else the usual."""
    talk = Talk(run, TRADE_QUEST, None, lines, voices)
    for trader in TRADERS:
        talk.speaker = Speaker([(ctda(GET_IS_ID, int(people.made[trader.name], 16)), '')],
                               [voice_folder(run, *people.voices[trader.name])])
        _answers(run, dialogue, talk, trader)


def _answers(run, dialogue, talk: Talk, trader: Trader) -> None:
    """One trader's lines on the Barter topic."""
    asked, topic = run.form_id(f'glob:{trader.asked}'), (SHARED['barter'], BARTER)
    run.out['GLOB'].append((asked, [f'EditorID={trader.asked}', 'FNAM.Type=s', 'FLTV.Value=0.0']))
    more = [f'RNAM={escape_value(trader.question)}', 'ChoiceCount=0']
    if trader.cold:
        names = [(dialogue.global_for(f'L:{trader.name}:{index}', []), operator) for index, operator in trader.cold]
        talk.say(f'{trader.key}_cold', f'info:{trader.key}:cold', topic, 0,
                 [(ctda(GET_GLOBAL_VALUE, int(run.form_id(f'glob:{name}'), 16), 1.0, operator), '')
                  for name, operator in names], more)
    talk.say(f'{trader.key}_first', f'info:{trader.key}:first', topic, 0,
             [(ctda(GET_GLOBAL_VALUE, int(asked, 16), 0.0), '')], [*more, f'ResultScript=set {trader.asked} to 1'])
    talk.say(f'{trader.key}_again', f'info:{trader.key}:again', topic, 0, [], more)
