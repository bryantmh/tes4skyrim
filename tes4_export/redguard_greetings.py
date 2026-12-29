"""The greetings Redguard's people give as Cyrus walks up, as Hello lines of the talk he opens; their scripts say none.

`redguard_greetings.json`: each person's groups in order, the first whose `when` holds speaks one of its lines at random.
`when` names a Redguard flag (F<i>), a variable of theirs (V<i>) or `talked` (Cyrus has talked to them), and its value.
See: docs/commentary/tes4_export_redguard.md#greetings
"""

import json
import struct
from pathlib import Path

from .record_types.morrowind_bark_conditions import ctda
from .redguard_routes import EQ, Atom
from .redguard_script import function_names, tag_string
from .redguard_soup import CallStmt, statements

GREETINGS = json.loads(Path(__file__).with_name('redguard_greetings.json').read_text(encoding='utf-8'))
#: TES4's GetTalkedToPC, and the INFO DATA.Flags of a line picked at random and of the last of such lines.
GET_TALKED_TO_PC, RANDOM, RANDOM_END = 50, 0x02, 0x20
#: All that the script of a person who only greets calls: Cyrus uses them, is held still and shown, and lines are said.
SMALL_TALK = frozenset(('ACTIVATE', 'PlayerDistance', 'lockoutPlayer', 'SetAttribute', 'PushAnimation', 'showObjLoc', 'showPlayer',
                        'RTX', 'rtxAnim', 'RTXp', 'RTXpAnim'))


def is_greeting(actor: str, tag: int) -> bool:
    """Whether the RTX line `tag` is one of `actor`'s greetings, which no script says."""
    return any(tag_string(tag) in group['lines'] for group in GREETINGS.get(actor.upper(), ()))


def only_greeters(library, scene: str) -> set:
    """The people of `scene` whose script does nothing but answer Cyrus with a greeting: they need no script.

    See: docs/commentary/tes4_export_redguard.md#only-greeters
    """
    names, called = function_names(library.soup_def()), {}
    for call in library.calls(scene):
        called.setdefault(call.actor.upper(), set()).add(names[call.function])
    return {actor for actor, functions in called.items() if actor in GREETINGS and functions <= SMALL_TALK}


def openers(library, program) -> list:
    """The RTX lines Cyrus addresses the person with, one each time in turn, as `program` has them.

    See: docs/commentary/tes_runtime_player_voice.md#openers
    """
    names = function_names(library.soup_def())
    return [st.args[0].v for st in statements(program.body)
            if isinstance(st, CallStmt) and names[st.function].startswith('RTXp')]


def add_greetings(conversation, again: bool = False) -> None:
    """The person's greetings on the GREETING topic: after those that ask for something, before one that asks nothing.
    `again`: they are all the person has to say, and may be said again at once."""
    dialogue, actor = conversation.d, conversation.actor
    always = [t for t in dialogue.topics if t['kind'] == 'greeting' and t['infos']
              and all(info['conditions'] == [(conversation.speaker, '')] for info in t['infos'])]
    for n, group in enumerate(GREETINGS.get(actor, ())):
        topic = dialogue.topic(f'RG{actor}Greet{n}', None, 'greeting')
        last = len(group['lines']) - 1
        for i, tag in enumerate(group['lines']):
            topic['infos'].append({
                'conditions': [(conversation.speaker, ''), *(_condition(conversation, *test) for test in group.get('when', {}).items())],
                'prompt': None, 'lines': [struct.unpack('<i', tag.encode('latin1'))[0]], 'script': '', 'choices': [],
                'goodbye': False, 'again': again, 'random': RANDOM | (RANDOM_END if i == last else 0) if last else 0})
    for topic in always if actor in GREETINGS else ():
        dialogue.topics.remove(topic)
        dialogue.topics.append(topic)


def _condition(conversation, key: str, value: int) -> tuple:
    """One `when` test as (CTDA hex, run-on)."""
    if key == 'talked':
        return ctda(GET_TALKED_TO_PC, 0, value), ''
    return conversation.condition(Atom(f'L:{conversation.actor}:{key[1:]}' if key[0] == 'V' else key, EQ, value), 0)
