"""The greetings of the hideout's four pirates, the only people Redguard has talk without recording a greeting.

See: docs/commentary/tes4_export_redguard.md#greetings
"""

from .record_types.morrowind_bark_conditions import ctda
from .redguard_dialogue import GET_IS_ID, SHARED, voice_folder
from .redguard_talk import Speaker, Talk

QUEST = ('RGGreetings', 'Redguard Greetings', 40)


def export_hideout(run, people, lines: list, voices: dict) -> None:
    """Each pirate's greeting (`lines`, said by `voices`) on the GREETING topic."""
    talk = Talk(run, QUEST, None, lines, voices)
    greeting = (SHARED['greeting'], run.form_id(f'dial:{SHARED["greeting"]}'))
    for line in lines:
        who = line['who']
        talk.speaker = Speaker([(ctda(GET_IS_ID, int(people.made[who], 16)), '')], [voice_folder(run, *people.voices[who])])
        talk.say(line['key'], f'info:{line["key"]}', greeting, 0, [])
