"""A greeting that opens no Dialogue Menu ends in its quest's Goodbye line."""

from tes5_import.dialogue.goodbye_fallback import (goodbye_fallbacks, goodbye_property, goodbye_says,
                                                   property_type)

_DIALS = {0xC8: {'EditorID': 'GREETING'}, 0xD4: {'EditorID': 'GOODBYE'}}


def _info(fid: int, dial: int, quest: int, flags: int = 0, end: str = '') -> dict:
    """A minimal exported INFO record."""
    return {'FormID': f'{fid:08X}', 'ParentDIAL': f'{dial:08X}', 'QSTI.Quest': f'{quest:08X}',
            'DATA.Flags': str(flags), 'ResultScriptEnd': end}


def test_a_greeting_of_a_quest_whose_goodbye_runs_a_result_says_that_goodbye():
    """Dad's CG03 greeting gets CG03's Goodbye; other quests' and Goodbye-flagged greetings do not."""
    infos = [_info(0x1CE14, 0xD4, 0x14E85, 1, 'SetStage CG03 10'),
             _info(0x1CE21, 0xC8, 0x14E85, 4),
             _info(0x1CE22, 0xC8, 0x14E85, 1),
             _info(0x30000, 0xD4, 0x20000, 0, '; a comment only'),
             _info(0x30001, 0xC8, 0x20000)]
    assert goodbye_fallbacks(infos, _DIALS) == {0x1CE21: {goodbye_property(0x14E85)}}


def test_the_goodbye_is_said_only_when_no_dialogue_menu_is_open():
    """The fragment property is a Topic, said from OnEnd behind the menu test."""
    name = goodbye_property(0x14E85)
    assert property_type(name) == 'Topic'
    assert property_type('TES4SaidOnce_01CE21') == 'GlobalVariable'
    assert goodbye_says(['TES4SaidOnce_01CE21', name]) == [
        f'  If {name} && !UI.IsMenuOpen("Dialogue Menu")', f'    akSpeakerRef.Say({name})', '  EndIf']
