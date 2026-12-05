"""quest_brief finds every place a Fallout export sets a stage."""
import os

from tools.live import quest_brief

QUST = """---RECORD_BEGIN---
Signature=QUST
FormID=00014E87
EditorID=MQ01
Stage[0].Index=40
Stage[0].LogCount=1
Stage[0].Log[0].Text=
Stage[0].Log[0].ResultScript=
---RECORD_END---
"""
DIAL = """---RECORD_BEGIN---
Signature=DIAL
FormID=00014F42
EditorID=MegMoriartyChoice2a
FULL=I was kidding!
---RECORD_END---
"""
INFO = """---RECORD_BEGIN---
Signature=INFO
FormID=00014F45
ParentDIAL=00014F42
Response[0].ResponseText=Did he?
ResultScriptEnd=SetStage MQ01 40
---RECORD_END---
"""
TERM = """---RECORD_BEGIN---
Signature=TERM
FormID=00000001
EditorID=MQ01MoriartysTerminalVisitors
Item[1].Text=James (Vault 101)
Item[1].Script=SetStage MQ01 40
---RECORD_END---
"""


def test_fallout_line_end_scripts_and_terminal_items_are_setters(tmp_path):
    """A line's ResultScriptEnd and a terminal item's script both name the stage they set."""
    for name, text in (('QUST', QUST), ('DIAL', DIAL), ('INFO', INFO), ('TERM', TERM), ('SCPT', '')):
        with open(os.path.join(tmp_path, name + '.txt'), 'w', encoding='utf-8') as handle:
            handle.write(text)
    lines = '\n'.join(quest_brief.brief(str(tmp_path), 'MQ01', False))
    assert 'INFO 00014F45, topic MegMoriartyChoice2a' in lines
    assert 'terminal MQ01MoriartysTerminalVisitors, item "James (Vault 101)"' in lines
    assert 'nothing found' not in lines
