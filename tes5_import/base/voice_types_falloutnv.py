"""The authored voice types (VTYP) of a FO3/FNV plugin that has masters.

See: docs/commentary/tes5_import_dialogue.md#the-voice-types-of-a-fallout-dependent
"""

from .equivalents import VTYP_EDID_BY_FID
from .master_export import records_of
from .owned_records import FALLOUT_VTYP_BY_SOURCE, write_vtyp
from .text_reader import get_formid, get_str


def _bind(source: int, edid: str, fid: int) -> None:
    """Note the written VTYP `fid` of a source voice type."""
    FALLOUT_VTYP_BY_SOURCE[source] = fid
    VTYP_EDID_BY_FID[fid] = edid


def bind_voice_types(writer, master_index, by_type: dict, master_export) -> tuple:
    """Bind the masters' voice types and this plugin's own, writing those no master wrote; (adopted, written)."""
    FALLOUT_VTYP_BY_SOURCE.clear()
    adopted = written = 0
    for key, rec in records_of(master_export, 'VTYP'):
        edid = get_str(rec, 'EditorID')
        fid = master_index.find_by_edid(b'VTYP', edid) if edid else 0
        if fid:
            _bind(get_formid({'FormID': key}, 'FormID'), edid, fid)
            adopted += 1
    for rec in by_type.get('VTYP', []):
        edid = get_str(rec, 'EditorID')
        if not edid:
            continue
        fid = master_index.find_by_edid(b'VTYP', edid)
        written += not fid
        _bind(get_formid(rec, 'FormID'), edid, fid or write_vtyp(writer, edid, 'female' in edid.lower()))
    if adopted or written:
        print(f"  Voice types: {adopted} of the masters bound, {written} of this plugin written")
    return adopted, written
