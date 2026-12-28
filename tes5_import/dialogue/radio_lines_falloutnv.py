"""What the dialogue converter asks of Fallout's radio: whose topic a topic is, and a line's voice files.

`radio_falloutnv.build_radio` fills the state; without a station every answer is that of any other line.

See: docs/commentary/tes5_import_radio_falloutnv.md#playing
"""

from output_layout import RADIO_VOICE

from ..base.text_reader import get_formid

#: EditorID of the quest that plays every station.
RADIO_QUEST = 'TES4Radio'

#: This run's quest, topics (DIAL low ids), links ({INFO low id: (DIAL hex, ...)}) and responses.
radio_state: dict = {'quest': 0, 'topics': set(), 'links': {}, 'responses': {}, 'stations': [], 'sounds': {}}

#: {voice file (voice type folder/name, no extension): song under sound/} of this run.
RADIO_SONGS: dict = {}


def is_radio_line(rec: dict) -> bool:
    """Whether an INFO is one of a Fallout radio's lines: by its dialogue type, or a station's first (RadioHello).

    See: docs/commentary/tes5_import_radio_falloutnv.md#playing
    """
    kind = rec.get('DATA.DialogType')
    return kind == '7' or kind is not None and rec.get('ParentDIAL') == '00000126'


def radio_topics() -> set:
    """The low ids of every radio topic this run."""
    return set(radio_state['topics'])


def radio_quest(dial_fid: int) -> int:
    """The quest owning radio topic `dial_fid`, 0 for any other topic."""
    return radio_state['quest'] if dial_fid & 0xFFFFFF in radio_state['topics'] else 0


def is_station_line(info: dict) -> bool:
    """Whether a line belongs to a station of this run."""
    return get_formid(info, 'FormID') & 0xFFFFFF in radio_state['links']


def recording_name(fid: int) -> str:
    """What the files of radio line `fid` are called, before the response number."""
    return f'{RADIO_QUEST}_{fid:08x}'


def note_radio_line(info: dict, prefix: str) -> str:
    """The voice map's entry of a line whose files start with `prefix`; a radio line's names the radio's files and
    voice, and each song it plays is filed as its voice file.

    See: docs/commentary/tes5_import_radio_falloutnv.md#songs
    """
    fid = get_formid(info, 'FormID') & 0xFFFFFF
    if not is_station_line(info):
        return prefix
    for number, song in radio_state['responses'][fid]:
        if song:
            RADIO_SONGS[f'{RADIO_VOICE}/{recording_name(fid)}_{number}'] = song.replace(chr(92), '/')
    return f'{RADIO_QUEST}\t{RADIO_VOICE}'
