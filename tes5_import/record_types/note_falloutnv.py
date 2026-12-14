"""FO3/FNV notes as Skyrim books with the holotape model.

A note becomes a book with its own FormID: a text note shows its text, an image
note its picture, a voice note the transcript of the line it plays and plays it
when read, a sound note plays its sound. Whether the player has a note is its
own global `TES4HasNote<EditorID>`, set when the book first reaches the player.

See: docs/commentary/tes5_import_notes_falloutnv.md#design
"""

import html
import struct

from asset_convert.game_paths import find_nocase
from asset_convert.sources import source_files
from script_convert.pipeline import build_vmad_object_script

from ..base.conditions_falloutnv import has_note_global, note_flag, set_note_flags
from ..base.owned_records import adopt_or_write, global_record
from ..base.text_reader import get_formid, get_int, get_str
from ..dialogue.speak_as import VOICE_NOTE, holotape_player
from ..packages.aliases import master_records
from .common import prefix_path
from .equipment import convert_BOOK
from .sound import get_sndr_for_soun

#: Every note's world model: FO3/FNV's own holotape, which their voice notes author.
HOLOTAPE_MODEL = 'Clutter' + chr(92) + 'Holodisk' + chr(92) + 'Holodisk01.NIF'

#: The script on every note book.
NOTE_SCRIPT = 'TES4_Note'

#: NOTE DATA types Sound and Image.
_SOUND_NOTE, _IMAGE_NOTE = 0, 2

#: This run's {voice topic FormID: transcript} ('transcripts').
_state: dict = {}


def create_note_records(writer, master_index, by_type: dict, master_export: dict) -> dict:
    """{TES4HasNote<EditorID>: FormID} of every note's flag, a master note's adopted."""
    _state.clear()
    notes = list(master_records(master_export, 'NOTE'))
    notes += [(get_formid(rec, 'FormID'), rec) for rec in by_type.get('NOTE', ())]
    flags, props = {}, {}
    for fid, rec in notes:
        edid = has_note_global(get_str(rec, 'EditorID'))
        if edid not in props:
            props[edid], _ = adopt_or_write(writer, master_index, 'GLOB', edid,
                                            lambda gfid, e=edid: global_record(gfid, e, 's'))
        flags[fid] = props[edid]
    set_note_flags(flags)
    _state.update(transcripts=_transcripts(by_type))
    return props


def _transcripts(by_type: dict) -> dict:
    """{voice topic FormID: every response of its first line}, as the Pip-Boy plays one line."""
    topics = {get_formid(rec, 'TNAM') for rec in by_type.get('NOTE', ())
              if get_int(rec, 'DATA.Type') == VOICE_NOTE}
    out = {}
    for info in by_type.get('INFO', ()):
        topic = get_formid(info, 'ParentDIAL')
        if topic in topics and topic not in out:
            lines = (get_str(info, f'Response[{i}].ResponseText') for i in range(get_int(info, 'ResponseCount')))
            out[topic] = '\r\n\r\n'.join(line for line in lines if line)
    return out


def _texture_size(path: str, roots) -> 'tuple | None':
    """(width, height) of the source DDS `path` under Textures in the first root holding it."""
    parts = path.replace('/', chr(92)).strip(chr(92)).split(chr(92))
    for root in roots or ():
        found = find_nocase(root, 'textures', *parts, kind=source_files.exists)
        if found:
            with source_files.open_binary(found) as f:
                height, width = struct.unpack_from('<II', f.read(20), 12)
            return width, height
    return None


def _page(rec: dict, writer) -> str:
    """The book text: the note's text, its picture, or its recording's transcript."""
    kind = get_int(rec, 'DATA.Type')
    if kind == _IMAGE_NOTE:
        path = get_str(rec, 'XNAM')
        size = _texture_size(path, getattr(writer, 'book_roots', None)) if path else None
        if not size:
            return ''
        src = 'img://textures/' + prefix_path(path).replace(chr(92), '/')
        return f"<img src='{src}' width='{size[0]}' height='{size[1]}'>"
    if kind == VOICE_NOTE:
        text = _state.get('transcripts', {}).get(get_formid(rec, 'TNAM'), '')
    else:
        text = get_str(rec, 'TNAM')
    return html.escape(text, quote=False)


def _vmad(rec: dict, fid: int) -> bytes:
    """TES4_Note with the book, its flag, and what reading it plays."""
    props = {'Note': fid, 'Taken': note_flag(fid)}
    values = {}
    tape = holotape_player(fid)
    if tape:
        props.update(Recording=tape[0], Speaker=tape[2])
        values['RecordingAlias'] = ('int', tape[1])
    clip = get_sndr_for_soun(get_formid(rec, 'SNAM')) if get_int(rec, 'DATA.Type') == _SOUND_NOTE else 0
    if clip:
        props['Clip'] = clip
    return build_vmad_object_script(NOTE_SCRIPT, props, values)


def convert_NOTE(rec: dict, writer=None) -> bytes:
    """NOTE -> BOOK with the holotape model and the TES4_Note script.

    See: docs/commentary/tes5_import_notes_falloutnv.md#design
    """
    fid = get_formid(rec, 'FormID')
    book = {key: rec[key] for key in ('FormID', 'EditorID', 'FULL', 'RecordFlags') if key in rec}
    book['Model.MODL'] = HOLOTAPE_MODEL
    page = _page(rec, writer)
    if page:
        book['DESC'] = page
    return convert_BOOK(book, writer, vmad=_vmad(rec, fid))
