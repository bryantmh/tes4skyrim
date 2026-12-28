"""A Fallout mod's script-extender handlers and radio settings, from its export to LegacyRuntime's rows.

See: docs/commentary/tes4_export_falloutnv.md#event-handlers
"""

import pytest

from script_convert.converter import ScriptConverter
from script_convert.cross_ref import CrossRefGraph
from tes4_export import nvse_events_falloutnv as events
from tes4_export.record_types.common import escape_value
from tes5_import.base.text_reader import group_records_by_type, parse_export_file
from tes5_import.dialogue.radio_moved_falloutnv import moved_rows

_SCRIPT = '''scn ModScript
Begin GameMode
\tIf ( GetGameLoaded )
\t\tSetOnDialogTopicEventHandler (Begin Function { ref rForm }
\t\t\tSetStage Q1 10
\t\tEnd) 1 0x00000A01
\t\tSetOnQuestStageEventHandler (Begin Function { ref rQuest, int iStage }
\t\t\tSetObjectiveDisplayed Q1 10 1
\t\tEnd) 1 Q1 10 1
\t\tSetJohnnyOnStartQuestEventHandler 1 (Begin Function { ref rQuest }
\t\t\tStation.SetRadioBroadcastType 1
\t\tEnd) 0 Q2
\t\tStation.SetRadioBroadcastType 0
\t\tStation.SetRadioPosRef Marker
\t\tStation.SetRadioRadius Reach
\t\tStation.SetRadioStatic 18
\t\tPlayer.AuxiliaryVariableSetFloat "*Once" 1
\t\tCallAfterSeconds 35 (Begin Function {}
\t\t\tSetStage Q1 20
\t\tEnd)
\tEndIf
\tIf ( Player.AuxiliaryVariableGetFloat "*Once" ) && ( GetPipboyRadio == Station )
\t\tSetStage Q1 30
\tEndIf
End
'''


class _Record:
    """The one field of a parsed record the rewrite reads."""

    def __init__(self, form_id: int):
        """A record with `form_id`."""
        self.form_id = form_id


class _Writer:
    """What the rows ask of the writer."""

    masters = ('Base.esm',)


def _write(folder, sig: str, *records) -> None:
    """Write `records` as the export file of `sig`."""
    blocks = [''.join(f'{k}={escape_value(v)}\n' for k, v in {'Signature': sig, **rec}.items()) for rec in records]
    folder.mkdir(parents=True, exist_ok=True)
    (folder / f'{sig}.txt').write_text(
        ''.join(f'---RECORD_BEGIN---\n{b}---RECORD_END---\n\n' for b in blocks), encoding='utf-8')


def _header(folder, version: str, *masters) -> None:
    """Write an export's header."""
    folder.mkdir(parents=True, exist_ok=True)
    rows = [f'HEDR.Version={version}', *(f'Master[{i}]={name}' for i, name in enumerate(masters))]
    (folder / '_HEADER.txt').write_text('\n'.join(rows) + '\n', encoding='utf-8')


def _placed(fid: str, cell: str, x: int, **more) -> dict:
    """A reference `x` units east of its world's origin."""
    return {'FormID': fid, 'ParentCELL': cell, 'PosX': str(x), 'PosY': '0', 'PosZ': '0', **more}


@pytest.fixture
def mod(tmp_path):
    """The export folder of a mod on one master, its handlers rewritten."""
    base, folder = tmp_path / 'Base.esm', tmp_path / 'Mod.esp'
    _header(base, '1.34')
    _header(folder, '1.34', 'Base.esm')
    _write(base, 'INFO', {'FormID': '00000A01', 'Response[0].ResponseText': 'Hello.', 'ResultScript': 'set x to 1'})
    _write(base, 'REFR', _placed('00000B01', '00000C01', 0, EditorID='Station'),
           _placed('00000B02', '00000C02', 100, EditorID='Marker'),
           _placed('00000B03', '00000C02', 150, **{'XTEL.Door': '00000B04'}),
           _placed('00000B04', '00000C03', 0, **{'XTEL.Door': '00000B03'}))
    _write(base, 'CELL', {'FormID': '00000C01', 'ParentWRLD': '00000D01', 'DATA.Flags': '0'},
           {'FormID': '00000C02', 'ParentWRLD': '00000D02', 'DATA.Flags': '0'}, {'FormID': '00000C03', 'DATA.Flags': '1'})
    _write(folder, 'SCPT', {'FormID': '01000900', 'EditorID': 'ModScript', 'SCTX': _SCRIPT.replace('\n', '\r\n')})
    _write(folder, 'QUST', {'FormID': '01000901', 'EditorID': 'ModQuest', 'SCRI': '01000900'})
    _write(folder, 'GLOB', {'FormID': '01000902', 'EditorID': 'Reach', 'FNAM.Type': 'f', 'FLTV.Value': '500.0'})
    exported = {'SCPT': [_Record(0x01000900)], 'QUST': [_Record(0x01000901)], 'GLOB': [_Record(0x01000902)]}
    events.rewrite(str(folder), exported)
    return folder


def _script(folder) -> str:
    """The mod's rewritten script, whitespace collapsed line by line."""
    text = parse_export_file(str(folder / 'SCPT.txt'))[0]['SCTX']
    return '\n'.join(' '.join(line.split()) for line in text.splitlines() if line.strip())


def test_a_handler_becomes_a_plain_script(mod):
    """Each block runs from the poll when its test turns true, and the test is noted where the handler was set."""
    text = _script(mod)
    assert 'Handler' not in text and 'Function' not in text and 'Auxiliary' not in text
    assert 'set TES4Event1 to GetStageDone Q1 10\n' in text
    assert 'if (GetStageDone Q1 10) != TES4Event1' in text
    assert 'if (GetQuestRunning Q2) != TES4Event2' in text
    assert 'set TES4Delay3 to 35' in text and 'set TES4Delay3 to TES4Delay3 - GetSecondsPassed' in text
    assert 'float TES4AuxOnce' in text and 'set ModQuest.TES4AuxOnce to 1' in text
    assert 'If ( ModQuest.TES4AuxOnce ) && ( TES4RadioListenedStation )' in text


def test_a_line_handler_overrides_the_masters_line(mod):
    """The block joins the line's own begin script; the rest of the line stays the master's."""
    line, = parse_export_file(str(mod / 'INFO.txt'))
    assert line['FormID'] == '00000A01' and line['Response[0].ResponseText'] == 'Hello.'
    assert line['ResultScript'].split() == ['set', 'x', 'to', '1', 'SetStage', 'Q1', '10']


def test_an_unhandled_command_is_left_as_written():
    """A handler the table lacks stays in the script, whose failure to compile then names it."""
    text = 'scn S\nBegin GameMode\nSetOnHitEventHandler (Begin Function { ref a }\nset x to 1\nEnd) 1 Foe\nEnd\n'
    assert events.HandlerScript(text).rewrite() == text


def test_a_moved_station_reaches_from_its_new_place(mod):
    """The rows name the master's station, the mod's globals, and the world, place and interiors around the new place."""
    by_type = group_records_by_type(parse_export_file(str(mod / 'GLOB.txt')), str(mod))
    rows = dict(row.split('=', 1) for row in moved_rows(by_type, 'Mod.esp', _Writer(), str(mod)))
    assert rows['radio.moved.1.ref'] == 'Base.esm|00000B01'
    assert rows['radio.moved.1.world'] == 'Base.esm|00000D02'
    assert rows['radio.moved.1.place'] == '100,0,0,500'
    assert rows['radio.moved.1.static'] == '18'
    assert rows['radio.moved.1.cell.0'] == 'Base.esm|00000C03'
    assert rows['radio.moved.1.way.0'] == '0,0,0,50'
    assert rows['radio.moved.1.reach'].startswith('Mod.esp|01') and rows['radio.moved.1.listened'].startswith('Mod.esp|01')


def test_the_header_says_which_game(tmp_path):
    """A plugin of any size is Fallout's by its format version; Oblivion's 0.8 and 1.0 are not."""
    for version, fallout in (('1.340000033378601', True), ('0.9399999976158142', True), ('1.0', False),
                             ('0.800000011920929', False)):
        _header(tmp_path, version)
        assert group_records_by_type([], str(tmp_path)).fallout is fallout


def _converted(extends: str, fallout: bool) -> str:
    """A script that asks whether a game was loaded, converted."""
    conv = ScriptConverter(CrossRefGraph())
    conv.fallout_source = fallout
    block = 'ScriptEffectUpdate' if extends == 'ActiveMagicEffect' else 'GameMode'
    return conv.convert_standalone('S', f'scn S\nshort x\nBegin {block}\nif GetGameLoaded\nset x to 1\nendif\nEnd\n',
                                   extends, 'S')


def test_a_loaded_game_is_asked_of_the_counter():
    """Fallout's test compares the counter with the count last seen; an effect's first ask is no; Oblivion's stays 0."""
    quest = _converted('Quest', True)
    assert 'Int Function TES4_GameLoaded()' in quest and 'If last == 0' not in quest
    assert 'GlobalVariable Property TES4GamesLoaded Auto' in quest
    assert 'If last == 0' in _converted('ActiveMagicEffect', True)
    assert 'TES4_GameLoaded' not in _converted('Quest', False)


@pytest.mark.parametrize('source, wanted', [
    ('x := 2', 'x = 2'),
    ('If eval ( x == 1 ) && ( y )\nx := x + 1\nEndIf', 'If x == 1 && y'),
    ('If ( x ) && !( y )\nx := 0\nEndIf', '!y'),
])
def test_the_extenders_own_syntax(source, wanted):
    """`:=`, `eval` and `!`, which a mod writes in place of `set`, plain tests and `== 0`."""
    conv = ScriptConverter(CrossRefGraph())
    conv.fallout_source = True
    text = conv.convert_standalone('S', f'scn S\nshort x\nshort y\nBegin GameMode\n{source}\nEnd\n', 'Quest', 'S')
    assert wanted in text and 'NE:' not in text
