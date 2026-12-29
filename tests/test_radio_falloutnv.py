"""Fallout's radio and New Vegas's reputations: records, line scripts, reach, songs and script commands.

See: docs/commentary/tes5_import_radio_falloutnv.md
"""

import re
import struct

import pytest

import output_layout
from asset_convert.audio.audio_converter import voice_destination
from asset_convert.audio.radio_songs_falloutnv import radio_songs
from script_convert.converter import ScriptConverter
from script_convert.cross_ref import CrossRefGraph
from tes5_import.actors import reputation_falloutnv as reputation
from tes5_import.base.text_reader import get_formid
from tes5_import.dialogue.converter import _info_vmad
from tes5_import.dialogue import radio_falloutnv, radio_lines_falloutnv as lines, radio_range_falloutnv as reach
from tes5_import.dialogue.unlocks import build_unlock_plan

#: Record flags: Radio Station; the same with Continuous Broadcast.
_STATION, _ENDLESS = 0x20000, 0x40020000


class _Writer:
    """The writer calls the radio and the reputations make."""

    masters: tuple = ()

    def __init__(self):
        """Nothing written yet."""
        self.records, self.ids = [], {}

    def derive_formid(self, site, key):
        """One id per site and key."""
        return self.ids.setdefault((site, key), 0x00F00001 + len(self.ids))

    def add_record(self, sig, blob):
        """Keep `blob`."""
        self.records.append((sig, blob))

    def count(self, sig: str) -> int:
        """How many records were written under `sig`."""
        return sum(s == sig for s, _blob in self.records)


def _is(form: int) -> str:
    """A 28-byte Fallout CTDA `GetIsID(form) == 1`, as hex."""
    return struct.pack('<B3xfHxxIIII', 0, 1.0, 72, form, 0, 0, 0).hex()


def _line(fid: str, topic: str, quest: str, *links, station: int = 0, song: str = '') -> dict:
    """One radio INFO of `topic` linking to `links`."""
    out = {'FormID': fid, 'ParentDIAL': topic, 'QSTI.Quest': quest, 'ChoiceCount': str(len(links)),
           **{f'Choice[{i}]': link for i, link in enumerate(links)}, 'ConditionCount': '0', 'ResponseCount': '1',
           'Response[0].ResponseNumber': '1', 'Response[0].ResponseText': 'PLAY SONG' if song else 'Hello.'}
    if station:
        out.update({'ConditionCount': '1', 'Condition[0].Raw': _is(station)})
    if song:
        out['Response[0].Sound'] = song
    return out


@pytest.fixture
def export() -> dict:
    """Two stations sharing RadioHello: one goes on forever and is heard within 100, one everywhere."""
    return {
        'TACT': [{'FormID': '00000A01', 'EditorID': 'Mojave', 'FULL': 'Mojave Radio', 'RecordFlags': str(_ENDLESS)},
                 {'FormID': '00000A02', 'EditorID': 'Beacon', 'FULL': 'Beacon', 'RecordFlags': str(_STATION)}],
        'QUST': [{'FormID': '00000B01', 'EditorID': 'QMojave', 'ConditionCount': '1',
                  'Condition[0].Raw': _is(0xA01)}, {'FormID': '00000B02', 'EditorID': 'QBeacon'}],
        'DIAL': [{'FormID': '00000126', 'EditorID': 'RadioHello'}, {'FormID': '00000C01', 'EditorID': 'Songs'}],
        'INFO': [_line('00000D01', '00000126', '00000B01', '00000C01'),
                 _line('00000D02', '00000126', '00000B02', station=0xA02),
                 _line('00000D03', '00000C01', '00000B01', song='00000E01')],
        'SOUN': [{'FormID': '00000E01', 'EditorID': 'MUSJohnny', 'FNAM.Filename': 'songs' + chr(92) + 'johnny.mp3'},
                 {'FormID': '00000E02', 'EditorID': 'AMLRadio', 'SNDD.MinAttDist': '30', 'SNDD.MaxAttDist': '18',
                  'SNDD.StaticAttenuation': '2000'}],
        'ACTI': [{'FormID': '00000A11', 'EditorID': 'JukeBox', 'RNAM.RadioStation': '00000A01'},
                 {'FormID': '00000A12', 'EditorID': 'Lamp'}],
        'CELL': [{'FormID': '00000F01', 'DATA.Flags': '0', 'ParentWRLD': '00000F00'},
                 {'FormID': '00000F11', 'DATA.Flags': '0', 'ParentWRLD': '00000F10'},
                 *({'FormID': f'00000F{n}', 'DATA.Flags': '1'} for n in ('02', '03', '05', '08'))],
        'REFR': [{'FormID': '00001001', 'NAME': '00000A01', 'ParentCELL': '00000F01', 'XRDO.Range': '0',
                  'XRDO.Radius': '100', 'PosX': '0', 'PosY': '0', 'PosZ': '0'},
                 {'FormID': '00001002', 'NAME': '00000A02', 'ParentCELL': '00000F01', 'XRDO.Range': '1'},
                 {'FormID': '00001021', 'NAME': '00000A11', 'ParentCELL': '00000F02'},
                 {'FormID': '00001022', 'NAME': '00000A11', 'ParentCELL': '00000F03', 'XACT.ActionFlag': '13'},
                 {'FormID': '00001023', 'NAME': '00000A12', 'ParentCELL': '00000F03'},
                 *_doorway('00001010', '00000F01', 60, '00001011', '00000F02', 0),
                 *_doorway('00001012', '00000F02', 30, '00001013', '00000F03', 0),
                 *_doorway('00001014', '00000F03', 30, '00001015', '00000F04', 0),
                 *_doorway('00001030', '00000F01', 20, '00001031', '00000F05', 0),
                 *_doorway('00001032', '00000F05', 10, '00001033', '00000F11', 0),
                 *_doorway('00001034', '00000F11', 10, '00001035', '00000F08', 0)]}


def _doorway(a: str, cell: str, x: int, b: str, far: str, far_x: int) -> list:
    """Two doors leading to each other."""
    return [{'FormID': a, 'ParentCELL': cell, 'PosX': str(x), 'PosY': '0', 'PosZ': '0', 'XTEL.Door': b},
            {'FormID': b, 'ParentCELL': far, 'PosX': str(far_x), 'PosY': '0', 'PosZ': '0', 'XTEL.Door': a}]


@pytest.fixture
def built(export):
    """(export, writer, the radio's properties) after the radio was built; nothing of it stays."""
    writer = _Writer()
    props = radio_falloutnv.build_radio(export, writer)
    yield export, writer, props
    radio_falloutnv.build_radio({}, _Writer())


def test_each_station_says_only_its_own_lines(built):
    """RadioHello is split, each line under its station's topic and free of the conditions on the station."""
    export, writer, props = built
    first, second, song = export['INFO']
    assert first['ParentDIAL'] != second['ParentDIAL'] and '00000126' not in (first['ParentDIAL'], second['ParentDIAL'])
    assert song['ParentDIAL'] == '00000C01'
    assert (second['ConditionCount'], export['QUST'][0]['ConditionCount']) == ('0', '0')
    assert writer.count('SCEN') == 0 and writer.count('QUST') == 1
    assert lines.radio_quest(get_formid(song, 'ParentDIAL')) == props['TES4Radio']
    assert not lines.radio_quest(0x126)


def _rows(export, writer) -> dict:
    """The runtime's rows as {key: value}."""
    return dict(row.split('=', 1) for row in reach.radio_rows(export, 'X.esm', writer, str))


def test_a_line_row_names_its_recordings_and_what_may_follow(built):
    """The links leave the record for the runtime's rows; no script is attached for them."""
    export, writer = built[:2]
    first = export['INFO'][0]
    assert first['ChoiceCount'] == '0' and _info_vmad(first, None, '', None, {}) == b''
    rows = _rows(export, writer)
    assert rows['radio.line.000d01'] == 'TES4Radio_00000d01|1|000c01'
    assert rows['radio.line.000d03'] == 'TES4Radio_00000d03|1s|'
    assert (rows['radio.1.endless'], rows['radio.2.endless'], rows['radio.1.hidden']) == ('1', '0', '0')


class _Masters:
    """The masters of a plugin: their export, and an output holding every global asked for."""

    def __init__(self, records: dict):
        """`records` by signature."""
        self.master_export = {rec['FormID']: {**rec, 'Signature': sig} for sig, recs in records.items() for rec in recs}
        self.master_index = self

    def find_by_edid(self, _sig, _edid):
        """One id for any name."""
        return 0x01000999


def test_a_station_belongs_to_the_plugin_that_places_it(export):
    """TTW holds the records of Fallout 3's stations, and a beacon's place, in its FalloutNV.esm: who speaks for a station
    has it, and topics of a master are split."""
    masters = _Masters({sig: export.pop(sig) for sig in ('TACT', 'SOUN', 'ACTI')} | {'DIAL': export['DIAL']})
    export['DIAL'] = []
    masters.master_export['00001002'] = {**export['REFR'].pop(1), 'Signature': 'REFR'}
    writer = _Writer()
    props = radio_falloutnv.build_radio(export, writer, masters)
    rows = dict(row.split('=', 1) for row in reach.radio_rows(export, 'X.esm', writer, str, masters.master_export))
    assert (rows['radio.1.name'], rows['radio.2.name']) == ('Mojave Radio', 'Beacon')
    assert rows['radio.1.sound'] == '1800,0.1000' and rows['radio.line.000d03'].split('|')[1] == '1s'
    assert len(export['DIAL']) == 3 and props['TES4RadioOnMojave'] == 0x01000999
    edits = {'REFR': export['REFR'][:1], 'INFO': [_line('00000D77', '00000126', '00000B05', station=0xA01)], 'DIAL': []}
    masters.master_export['00000D01'] = {**_line('00000D01', '00000126', '00000B01', station=0xA01), 'Signature': 'INFO'}
    masters = _Masters({'TACT': [], 'DIAL': [{'FormID': '00000126', 'EditorID': 'RadioHello'}]}
                       | {sig: [rec for rec in masters.master_export.values() if rec['Signature'] == sig]
                          for sig in ('TACT', 'INFO')})
    assert 'TES4Radio' not in radio_falloutnv.build_radio(edits, _Writer(), masters)


def test_a_topic_a_script_starts_is_the_stations(export):
    """Black Mountain shouts what no line leads to; a line of another speaker stays where it was."""
    export['REFR'][1]['EditorID'] = 'BeaconRef'
    export['SCPT'] = [{'FormID': '00000E11', 'SCTX': 'BeaconRef.StartRadioConversation Shout ; loud'}]
    export['DIAL'].append({'FormID': '00000C09', 'EditorID': 'Shout'})
    export['INFO'] += [_line('00000D08', '00000C09', '00000B09'), _line('00000D09', '00000C09', '00000B09', station=0xA77)]
    writer = _Writer()
    radio_falloutnv.build_radio(export, writer)
    rows = _rows(export, writer)
    assert rows['radio.2.start.shout'].endswith('00000C09') and 'radio.line.000d08' in rows
    assert 'radio.line.000d09' not in rows and not any(key.startswith('radio.1.start') for key in rows)


def test_the_worlds_radios_play_their_station(built):
    """A placed activator naming a station is a row of it, `playing` when placed open; the sound is AMLRadio's."""
    export, writer = built[:2]
    rows = _rows(export, writer)
    assert rows['radio.1.speaker.0'].endswith('00001021') and rows['radio.1.playing.1'].endswith('00001022')
    assert rows['radio.1.sound'] == '1800,0.1000' and 'radio.1.model' in rows
    assert not any(key.startswith(('radio.2.speaker', 'radio.2.playing', 'radio.2.model')) for key in rows)


@pytest.mark.parametrize('kind, marked', [('7', False), ('0', True)])
def test_a_radio_line_keeps_the_engines_say_once(kind, marked):
    """A line said once with a choice gets a said-once global, a radio's line never: its links are scenes."""
    dials = [{'FormID': f'0000100{i}', 'EditorID': f'Topic{i}', 'DATA.Type': '0'} for i in (1, 2)]
    infos = [{'FormID': '00002001', 'ParentDIAL': '00001001', 'DATA.DialogType': kind, 'DATA.Flags': '4',
              'ChoiceCount': '1', 'Choice[0]': '00001002'},
             {'FormID': '00002002', 'ParentDIAL': '00001002', 'DATA.DialogType': kind, 'DATA.Flags': '0'}]
    plan = build_unlock_plan({'DIAL': dials, 'INFO': infos})
    assert bool(plan['said_once']) is marked


def test_a_song_is_its_lines_voice_file(built, tmp_path, monkeypatch):
    """The importer lists the song under the line's name; the sound stage finds it whatever its case, and a folder's first file."""
    song = built[0]['INFO'][2]
    assert lines.note_radio_line(song, 'TES4Radio_Songs') == 'TES4Radio\tTES4RadioVoice'
    assert lines.note_radio_line({'FormID': '00009999'}, 'a_b') == 'a_b'
    assert lines.RADIO_SONGS == {'TES4RadioVoice/TES4Radio_00000d03_1': 'songs/johnny.mp3'}
    assert song['Response[0].ResponseText'] == ' '
    monkeypatch.setattr(output_layout, 'LEDGER_EXPORT', tmp_path / 'export')
    listing = output_layout.ledger_file(tmp_path / 'out', 'X.esm' + output_layout.RADIOSONGS_SUFFIX)
    listing.parent.mkdir(parents=True)
    listing.write_text('V/TES4Radio_Songs_00000d03_1=songs/johnny.mp3\nV/b=songs/gone.mp3\nV/c=fx/click/\n', encoding='utf-8')
    (tmp_path / 'in' / 'Sound' / 'Songs').mkdir(parents=True)
    (tmp_path / 'in' / 'Sound' / 'Songs' / 'Johnny.mp3').write_bytes(b'x')
    (tmp_path / 'in' / 'Sound' / 'Songs' / 'Johnny_mono.ogg').write_bytes(b'x')
    (tmp_path / 'in' / 'Sound' / 'fx' / 'click').mkdir(parents=True)
    for name in ('on_02.wav', 'on_01.wav'):
        (tmp_path / 'in' / 'Sound' / 'fx' / 'click' / name).write_bytes(b'x')
    made = {line.name: song.name.lower() for song, line in radio_songs(tmp_path / 'in', tmp_path / 'out', 'X.esm')}
    assert made == {'tes4radio_songs_00000d03_1.xwm': 'johnny.mp3', 'tes4radio_songs_00000d03_1_mono.xwm': 'johnny_mono.ogg',
                    'c.xwm': 'on_01.wav', 'c_mono.xwm': 'on_01.wav'}


def test_the_players_radio_has_its_games_sounds(export, monkeypatch):
    """The sounds of finding, losing and clicking a station are rows of the plugin that has them."""
    export['SOUN'] += [{'FormID': '00000E03', 'EditorID': 'UIRadioSignalFound'},
                       {'FormID': '00000E05', 'EditorID': 'UIRadioSignalLost'},
                       {'FormID': '00000E04', 'EditorID': 'UIMenuPrevNext'}]
    monkeypatch.setattr(reach, 'get_sndr_for_soun', lambda fid: fid + 0x100)
    writer = _Writer()
    radio_falloutnv.build_radio(export, writer)
    rows = _rows(export, writer)
    assert rows['radio.found'].endswith('0F03') and rows['radio.click'].endswith('0F04')
    assert rows['radio.lost'].endswith('0F05')


def test_reach_walks_the_doors(built):
    """A radius reaches the interiors whose way in is shorter, through a second worldspace too."""
    export, writer = built[:2]
    keys = _rows(export, writer)
    assert keys['radio.1.world'].endswith('00000F00') and keys['radio.1.place'] == '0,0,0,100'
    assert [value[-8:] for key, value in keys.items() if key.startswith('radio.1.cell.')] == [
        '00000F02', '00000F03', '00000F05', '00000F08']
    assert keys['radio.2.everywhere'] == '1' and keys['radio.2.name'] == 'Beacon'


def test_a_weak_signal_is_measured_and_heard(export):
    """A radius gives its weak share (XRDO's, else 10 percent) and each interior's ways in; the static is one file."""
    export['SOUN'].append({'FormID': '00000E06', 'EditorID': 'UIRadioStaticLP', 'SNDD.StaticAttenuation': '2000',
                           'FNAM.Filename': chr(92).join(('fx', 'ui', 'static.wav'))})
    writer = _Writer()
    radio_falloutnv.build_radio(export, writer)
    rows = _rows(export, writer)
    assert rows['radio.1.static'] == '10' and 'radio.2.static' not in rows
    assert rows['radio.1.way.0'] == '0,0,0,60' and rows['radio.1.way.1'] == '0,0,0,90'
    assert re.fullmatch(r'sound/.*fx/ui/static\.wav\|0\.1000', rows['radio.static'])
    export['REFR'][0]['XRDO.Static'] = '40.0'
    assert _rows(export, writer)['radio.1.static'] == '40'


def test_a_worldspace_range_stops_at_the_next_worldspace(export):
    """Worldspace and Linked Interiors leaves out what lies beyond another worldspace."""
    station = {**export['REFR'][0], 'XRDO.Range': '2'}
    keys = _reach_of(export, station)
    assert '00000F05' in keys and '00000F08' not in keys


def _reach_of(export: dict, station: dict) -> list:
    """The interiors hearing the first station when it is placed as `station`."""
    export['REFR'][0] = station
    writer = _Writer()
    radio_falloutnv.build_radio(export, writer)
    return [value[-8:] for key, value in _rows(export, writer).items() if key.startswith('radio.1.cell.')]


def test_a_radio_line_gets_no_lip_track():
    """The runtime plays the file itself, so it stays an .xwm whatever lips the source has."""
    named = re.match(r'(.+)_([0-9a-f]{8})_(\d+)\.(ogg)$', 'x_00000d01_1.ogg')
    for voice, name in ((output_layout.RADIO_VOICE, 'r_00000d01_1.xwm'), ('Other', 'r_00000d01_1.fuz')):
        assert voice_destination(named, {0xD01: ('r', [voice])}, 'V', None, 'ffmpeg', 'lipgen', 'x.lip')[0] == name


def test_a_radios_script_is_known(tmp_path):
    """The scripts of activators naming a station; their `Activate` would switch the radio back."""
    rows = [('00000A11', 'RNAM.RadioStation=00000A01', '00000B11'), ('00000A12', 'FULL=Lamp', '00000B12')]
    (tmp_path / '_HEADER.txt').write_text('', encoding='utf-8')
    records = [['---RECORD_BEGIN---', 'Signature=ACTI', f'FormID={fid}', field, f'SCRI={script}', '---RECORD_END---']
               for fid, field, script in rows]
    (tmp_path / 'ACTI.txt').write_text(chr(10).join(sum(records, [])) + chr(10), encoding='utf-8')
    xref = CrossRefGraph()
    xref.load_from_export(str(tmp_path), workers=1)
    assert xref.radio_scripts == {'00000B11'}


def test_another_game_has_no_radio():
    """Without a station nothing is written and every answer is that of an ordinary line."""
    writer = _Writer()
    assert radio_falloutnv.build_radio({'DIAL': [], 'INFO': []}, writer) == {} and not writer.records
    assert reach.radio_rows({}, 'X.esm', writer, str) == []


@pytest.fixture
def converter() -> ScriptConverter:
    """A converter knowing one station and one reputation."""
    xref = CrossRefGraph()
    for fid, edid in (('00001001', 'RadioRef'), ('00002001', 'RepNVNCR')):
        xref.edid_to_formid[edid.lower()], xref.formid_to_edid[fid] = fid, edid
    return ScriptConverter(xref)


@pytest.mark.parametrize('source, expected', [
    ('RadioRef.SetBroadcastState 1', 'TES4Radio.Broadcast(RadioRef, (1) != 0)'),
    ('if RadioRef.GetBroadcastState == 1\nendif', 'If TES4Radio.Broadcasting(RadioRef) == 1'),
    ('PipBoyRadio tune RadioRef', 'TES4Radio.Tune(RadioRef)'),
    ('PipboyRadio 1', 'TES4Radio.TurnOn()'), ('PipboyRadio 0', 'TES4Radio.TurnOff()'),
    ('PipBoyRadioOff', 'TES4Radio.TurnOff()'),
    ('RadioRef.StartRadioConversation RadioHello', 'TES4Radio.Broadcast(RadioRef, (1) != 0)'),
    ('RadioRef.StartRadioConversation SomeTopic', 'RadioRef.SendModEvent("LegacyRuntimeRadioStart", "SomeTopic")'),
    ('AddReputation RepNVNCR 1 4', 'TES4RepNVNCR.Add(1, 4)'),
    ('AddReputation repnvncr 1 4', 'TES4RepNVNCR.Add(1, 4)'),
    ('RemoveReputationExact RepNVNCR 0 5', 'TES4RepNVNCR.Change(0, -(5))')])
def test_commands(converter, source, expected):
    """Each command is a call on the radio's quest or the reputation's, the name spelled as its record is."""
    body = f'ScriptName T\nBegin GameMode\n{source}\nEnd'
    assert expected in str(converter.convert_standalone('T', body, 'Quest', 'T'))


def test_a_reputation_is_a_quest_over_its_globals():
    """One quest and five globals each, and the rows the Factions page reads."""
    writer = _Writer()
    props = reputation.create_reputation_records(writer, None, {
        'REPU': [{'FormID': '00002001', 'EditorID': 'RepNVNCR', 'FULL': 'NCR', 'DATA.Max': '80'}]}, {})
    rows = reputation.reputation_rows('X.esm', [], str)
    assert list(props) == ['TES4RepNVNCR'] and writer.count('GLOB') == 5 and writer.count('QUST') == 1
    assert 'reputation.max.RepNVNCR=80' in rows and 'reputation.name.RepNVNCR=NCR' in rows
    assert reputation.create_reputation_records(_Writer(), None, {}, {}) == {}
