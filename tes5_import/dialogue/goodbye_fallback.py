"""A greeting that opens no Dialogue Menu ends in its quest's Goodbye line.

Oblivion, Fallout 3 and New Vegas always opened the dialogue menu, so leaving
a conversation always spoke a GOODBYE line and ran its result. Skyrim opens
the menu only when the speaker has a topic to offer; otherwise the greeting
is spoken alone and no Goodbye follows. A GREETING line of a quest whose
GOODBYE lines run a result therefore gets a Topic property naming that
quest's Goodbye topic, and its OnEnd says it when no menu is open.

See: docs/commentary/tes5_import_dialogue.md#goodbye-after-a-menu-less-greeting
"""

from ..base.text_reader import info_result_script

#: Property-name prefix of a greeting's Goodbye topic (TES4Goodbye_<quest low-24 FormID>).
GOODBYE_PREFIX = 'TES4Goodbye_'

#: Skyrim subtype number the converter gives GOODBYE topics (converter._EDID_SUBTYPE).
GOODBYE_SUBTYPE = 72

#: INFO DATA.Flags bit 0: the line ends the conversation.
GOODBYE_FLAG = 0x01


def goodbye_property(quest_fid24: int) -> str:
    """The property naming the Goodbye topic of the quest `quest_fid24`."""
    return f'{GOODBYE_PREFIX}{quest_fid24:06X}'


def _low24(fid: str) -> int:
    """The low 24 bits of a hex FormID string, 0 when unparseable."""
    try:
        return int(fid or '0', 16) & 0xFFFFFF
    except ValueError:
        return 0


def _runs_code(rec: dict) -> bool:
    """Does the INFO's result script hold a line that is not a comment?"""
    return any(ln.strip() and not ln.strip().startswith(';')
               for ln in info_result_script(rec).splitlines())


def goodbye_fallbacks(infos: list, dial_by_fid24: dict) -> dict:
    """{GREETING INFO low-24 FormID: {property}} for each greeting of a quest whose Goodbye lines run a result.

    A greeting flagged Goodbye ends the conversation itself, so no Goodbye line follows it.
    """
    def topic(rec):
        """The upper-case EditorID of the INFO's topic."""
        return (dial_by_fid24.get(_low24(rec.get('ParentDIAL')), {}).get('EditorID') or '').upper()
    quests = {_low24(r.get('QSTI.Quest')) for r in infos
              if topic(r) == 'GOODBYE' and _runs_code(r)} - {0}
    return {_low24(r.get('FormID')): {goodbye_property(_low24(r.get('QSTI.Quest')))}
            for r in infos
            if topic(r) == 'GREETING' and _low24(r.get('QSTI.Quest')) in quests
            and not int(r.get('DATA.Flags') or 0) & GOODBYE_FLAG}


def property_type(name: str) -> str:
    """The Papyrus type of a fragment property from the unlock plan."""
    return 'Topic' if name.startswith(GOODBYE_PREFIX) else 'GlobalVariable'


def goodbye_says(names) -> list:
    """OnEnd lines saying each Goodbye topic among `names` when the line opened no Dialogue Menu."""
    return [ln for n in names if n.startswith(GOODBYE_PREFIX)
            for ln in (f'  If {n} && !UI.IsMenuOpen("Dialogue Menu")',
                       f'    akSpeakerRef.Say({n})', '  EndIf')]


def goodbye_topics(groups: dict, said: dict) -> dict:
    """{property: Goodbye DIAL FormID} from the bark groups and the topic each is said from."""
    return {goodbye_property(_low24(rec.get('QSTI.Quest'))): said[key]
            for key, g in groups.items() if key[1] == GOODBYE_SUBTYPE
            for rec in g['infos']}
