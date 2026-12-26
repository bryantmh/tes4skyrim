"""What fighters shout (COMBAT.INI's taunts), as the lines of Skyrim's combat topics.

See: docs/commentary/tes4_export_redguard.md#shouts
"""

import re
from collections import defaultdict

from .record_types.morrowind_bark_conditions import ctda
from .redguard_actors import CYRUS
from .redguard_crime import COMBAT_TOPIC, GREATER, RANDOM
from .redguard_dialogue import GET_IS_ID, OR_FLAG, voice_folder
from .redguard_script import sentence_case
from .redguard_talk import Speaker, Talk

QUEST = ('RGShouts', 'Redguard Shouts', 100)
#: The topic of each taunt type, 0 to 9 in COMBAT.INI's order; 10 and 11 (an unarmed foe) are Cyrus's alone.
TOPICS = ('NormalToCombat', 'Attack', 'Hit', 'Taunt', 'Block', 'Taunt', 'Death', 'CombatToNormal', 'Taunt', 'Taunt')
#: The taunt types said to a friend in the same fight, and Skyrim's condition function that counts them.
TO_A_FRIEND, GROUP_SIZE = (8, 9), 709


def load_taunts(text: str) -> dict:
    """{index: (type, RTX label)} of COMBAT.INI's [tauntNN] sections."""
    taunts = {}
    for index, body in re.findall(r'(?ims)^\[taunt(\d+)\](.*?)(?=^\[|\Z)', text):
        values = dict(re.findall(r'(?m)^\s*(\w+)\s*=\s*([^;\s]+)', body))
        if 'type' in values and 'rtx_label' in values:
            taunts[int(index)] = int(values['type']), values['rtx_label'].lower()
    return taunts


def shouters(people) -> dict:
    """{(first taunt, how many): scripts} of everyone made who has taunts, but Cyrus."""
    found = defaultdict(set)
    for actors in people.scenes.values():
        for script, actor in actors.items():
            count = people.value(actor, 'attr_num_taunts')
            if count and script in people.made and script != CYRUS:
                found[actor.first_taunt, count].add(script)
    return found


def _speaker(people, scripts: set) -> Speaker:
    """The people of `scripts` as one speaker: any of them, in each one's voice."""
    actors = sorted({people.made[s] for s in scripts})
    tests = [(ctda(GET_IS_ID, int(fid, 16), flags=OR_FLAG if fid != actors[-1] else 0), '') for fid in actors]
    folders = {voice_folder(people.run, *people.voice_of(s)) for s in scripts}
    return Speaker(tests, sorted(folders))


def export_shouts(run, people) -> None:
    """Every fighter's taunts, each a random line of its topic, in the recorded voice."""
    taunts = load_taunts(run.library.files.read('combat.ini').decode('latin1'))
    entries = {tag.lower(): (tag, entry) for tag, entry in run.library.rtx_entries().items()}
    said = {label: entries[label] for _, label in taunts.values() if label in entries}
    lines = [{'key': label, 'text': sentence_case(entry.text, people.nouns)} for label, (_, entry) in said.items()]
    voices = {label: run.library.recording(tag) for label, (tag, _) in said.items()}
    talk = Talk(run, QUEST, None, lines, voices)
    topics = {edid: talk.topic(edid, edid, COMBAT_TOPIC) for edid in dict.fromkeys(TOPICS)}
    for (first, count), scripts in sorted(shouters(people).items()):
        talk.speaker = _speaker(people, scripts)
        for index in range(first, first + count):
            kind, label = taunts.get(index, (len(TOPICS), ''))
            if kind < len(TOPICS) and label in said:
                friend = [(ctda(GROUP_SIZE, 0, 1.0, GREATER), '')] if kind in TO_A_FRIEND else []
                talk.say(label, f'info:shout:{first}:{index}', (TOPICS[kind], topics[TOPICS[kind]]), RANDOM, friend)
