"""FO3/FNV notes: books with the holotape model, has-note flags, holotape scenes, AddNote/GetHasNote.

See: docs/commentary/tes5_import_notes_falloutnv.md#design
"""

import struct

import pytest

from script_convert.converter import ScriptConverter
from script_convert.cross_ref import CrossRefGraph
from script_convert.resolve_name import papyrus_type_for
from tes5_import.base.conditions import convert_ctda
from tes5_import.base.conditions_falloutnv import set_note_flags
from tes5_import.base.text_reader import set_formid_index_offset
from tes5_import.dialogue import speak_as
from tes5_import.record_types import note_falloutnv as notes

#: Fallout's GetIsID and GetHasNote, and Skyrim's GetGlobalValue.
_GET_IS_ID, _GET_HAS_NOTE, _GET_GLOBAL_VALUE = 72, 382, 74

#: SuitHolo's speaker (Fallout3.esm), and the voice type it is given here.
_SPEAKER, _VTYP = 0x000824AB, 0x00000777


class _Writer:
    """The two writer calls the note and scene passes make."""

    def __init__(self):
        """Nothing written yet."""
        self.records = []
        self.next = 0x00F00000

    def derive_formid(self, site, key):
        """The next free id."""
        self.next += 1
        return self.next

    def add_record(self, sig, blob):
        """Keep `blob`."""
        self.records.append((sig, blob))

    def of(self, sig: str) -> list:
        """Every record written under `sig`."""
        return [blob for s, blob in self.records if s == sig]


def _subs(blob: bytes) -> list:
    """[(signature, payload)] of one packed record."""
    out, i = [], 24
    while i < len(blob):
        size = struct.unpack_from('<H', blob, i + 4)[0]
        out.append((blob[i:i + 4].decode(), blob[i + 6:i + 6 + size]))
        i += 6 + size
    return out


def _ctda(func: int, param: int) -> str:
    """A 28-byte Fallout CTDA `func(param) == 1`, as hex."""
    return struct.pack('<B3xfHxxIIII', 0, 1.0, func, param, 0, 0, 0).hex()


def _by_type(line_speaker: int = _SPEAKER, **voice) -> dict:
    """A voice note on its topic's one line, and a text note."""
    return {
        'NOTE': [dict({'FormID': '00052394', 'EditorID': 'SuitHolo', 'FULL': 'Burn this Goddamn Jumpsuit',
                       'DATA.Type': '3', 'TNAM': '00052390', 'SNAM': f'{_SPEAKER:08X}'}, **voice),
                 {'FormID': '000151D5', 'EditorID': 'LeoNotes', 'FULL': 'Leo Notes', 'DATA.Type': '1',
                  'TNAM': '<<BEGIN FILE>> Leo & the caps.\r\nAndy'}],
        'DIAL': [{'FormID': '00052390', 'EditorID': 'SuitHolotape1'}],
        'INFO': [{'FormID': '00052391', 'ParentDIAL': '00052390', 'ResponseCount': '2',
                  'Response[0].ResponseText': 'Like I told ya.', 'Response[1].ResponseText': 'Get rid of it.',
                  'ConditionCount': '1', 'Condition[0].Raw': _ctda(_GET_IS_ID, line_speaker)}],
    }


@pytest.fixture(autouse=True)
def _clean():
    """Every test starts and ends with no notes, flags or scenes."""
    set_formid_index_offset(0)
    speak_as.reset()
    yield
    speak_as.reset()
    set_note_flags({})


def _convert(by_type: dict) -> tuple:
    """(writer, flag properties, {EditorID: BOOK}) after the scene, flag and note passes."""
    writer = _Writer()
    speak_as.build_speaker_activators(by_type, writer, {_SPEAKER: _VTYP}, 0)
    props = notes.create_note_records(writer, None, by_type, None)
    books = {rec['EditorID']: notes.convert_NOTE(rec, writer) for rec in by_type['NOTE']}
    return writer, props, books


def test_a_voice_note_plays_only_with_its_speaker_and_an_own_topic():
    """SNAM is required, and a topic whose lines name anyone else (FNV's GREETING) never becomes a tape."""
    assert [t[1] for t in speak_as.holotapes(_by_type())] == ['suitholotape1']
    assert speak_as.holotapes(_by_type(SNAM='')) == []
    assert speak_as.holotapes(_by_type(line_speaker=0x00012345)) == []


def test_a_holotape_is_a_scene_said_through_the_empty_alias():
    """One TACT with the speaker's voice, one scene on TES4SpeakAs, and the line keeps its speaker, 2D."""
    writer, _props, _books = _convert(_by_type())
    quest = dict(_subs(writer.of('QUST')[0]))
    assert quest['ALID'] == b'TES4Holotape\0' and struct.unpack('<I', quest['ANAM'])[0] == 1
    assert 'ALFR' not in quest and struct.unpack('<I', quest['FNAM'])[0] == 0x2
    tact = dict(_subs(writer.of('TACT')[0]))
    assert struct.unpack('<I', tact['VNAM'])[0] == _VTYP and len(writer.of('SCEN')) == 1
    scene, alias, speaker = speak_as.holotape_player(0x00052394)
    assert alias == 0 and struct.unpack_from('<I', writer.of('TACT')[0], 12)[0] == speaker
    assert struct.unpack_from('<I', writer.of('SCEN')[0], 12)[0] == scene
    out = speak_as.speaker_subrecords({'ParentDIAL': '00052390', 'ConditionCount': '0'}, 0)
    assert struct.unpack('<I', out[6:10])[0] == _SPEAKER and out[10:14] == b'ONAM'


def test_a_note_is_a_book_with_the_holotape_model_and_its_flag():
    """Every note is a BOOK on the holotape model; text is escaped; a voice note shows its transcript."""
    writer, props, books = _convert(_by_type())
    assert set(props) == {'TES4HasNoteSuitHolo', 'TES4HasNoteLeoNotes'} and len(writer.of('GLOB')) == 2
    for blob in books.values():
        subs = dict(_subs(blob))
        assert blob[:4] == b'BOOK' and subs['MODL'].endswith(b'Clutter\\Holodisk\\Holodisk01.NIF\0')
        assert b'TES4_Note' in subs['VMAD'] and b'Taken' in subs['VMAD']
    leo = dict(_subs(books['LeoNotes']))
    assert b'&lt;&lt;BEGIN FILE&gt;&gt; Leo &amp; the caps.<br>' in leo['DESC'] and b'Recording' not in leo['VMAD']
    suit = dict(_subs(books['SuitHolo']))
    assert b'Like I told ya.<br>\r\n<br>\r\nGet rid of it.' in suit['DESC'] and b'Recording' in suit['VMAD']


def test_get_has_note_condition_reads_the_notes_flag():
    """A recipe's or a line's GetHasNote is GetGlobalValue on that note's flag, run on the subject."""
    _writer, props, _books = _convert(_by_type())
    out = convert_ctda(bytes.fromhex(_ctda(_GET_HAS_NOTE, 0x000151D5)), offset=0)
    func, param = struct.unpack_from('<H2xI', out, 8)
    assert (func, param) == (_GET_GLOBAL_VALUE, props['TES4HasNoteLeoNotes'])


def test_add_note_gives_the_book_once_and_get_has_note_reads_the_flag():
    """AddNote goes through TES4_Notes.Add (book and flag); GetHasNote reads the flag as an Int."""
    body = 'scn T\nbegin GameMode\nif GetHasNote LeoNotes == 0\nAddNote LeoNotes\nendif\nend\n'
    out = ScriptConverter(CrossRefGraph()).convert_standalone('T', body, 'ObjectReference', 'T')
    assert 'Book Property LeoNotes Auto' in out and 'GlobalVariable Property TES4HasNoteLeoNotes Auto' in out
    assert '(TES4HasNoteLeoNotes.GetValue() as Int) == 0' in out
    assert 'TES4_Notes.Add(LeoNotes, TES4HasNoteLeoNotes)' in out


def test_a_note_record_is_typed_book():
    """A NOTE property is a Book, as it imports (FALLOUT3_QF_MS11Fin failed to compile)."""
    assert papyrus_type_for(CrossRefGraph(), '000291EB', 'NOTE') == 'Book'
