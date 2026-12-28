"""A Say whose line sets a stage its own script waits on asks until the line begins.

See: docs/commentary/script_convert.md#a-line-the-script-waits-on
"""
from script_convert.awaited_lines import awaited_lines

_SCRIPT = """scn Guard
begin gamemode
if ( GetStage MQ08 == 20 ) && ( state == 0 )
  Say First 1
endif
if ( timer > 4.6 )
  Say Second 1 ; Say Third
endif
if ( getStage MQ08 == 22 )
  Other.SayTo Player Third
endif
end"""


def _records(script: str, quests=('0A', '0B')) -> dict:
    """An export holding `script` and three topics whose lines, one per quest, set MQ08 21, 22 and 22."""
    topics = (('First', 21), ('Second', 22), ('Third', 22))
    return {'DIAL': [{'FormID': f'0000000{i}', 'EditorID': name} for i, (name, _) in enumerate(topics)],
            'INFO': [{'ParentDIAL': f'0000000{i}', 'ResultScript': f'SetStage MQ08 {stage}', 'QSTI.Quest': quest}
                     for i, (_, stage) in enumerate(topics) for quest in quests],
            'SCPT': [{'EditorID': 'GuardScript', 'SCTX': script}]}


def test_only_the_speakers_later_line_with_a_tested_stage_is_awaited():
    """`First` sets a stage nobody tests, and `Third` is its speaker's only line."""
    assert awaited_lines(_records(_SCRIPT)) == {'guardscript': {'second'}}


def test_a_line_of_one_quest_is_awaited_whoever_tests_its_stage():
    """A topic only one quest uses is scripted dialogue, not a bark: `First`'s stage must come too."""
    assert awaited_lines(_records(_SCRIPT, ('0A',))) == {'guardscript': {'first', 'second'}}


def test_a_lone_line_is_left_alone():
    """With nothing said before it there is no line to cut in on."""
    assert not awaited_lines(_records(_SCRIPT.replace('Say First 1', '')))
