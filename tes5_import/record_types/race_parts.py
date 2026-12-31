"""The head parts of races that wear a beard in a mouth slot, and which of them an NPC names.

See: docs/commentary/asset_convert_facegen.md#race-beards
"""

from asset_convert.character import race_parts
from asset_convert.character.hair_plan import ENDS
from core.plugin_masters import master_dirs
from ..base.text_reader import get_formid
from ..base.writer import pack_formid_subrecord, pack_record
from .face_falloutnv import EXTRA_PART, FACIAL_HAIR, MISC, VALID_RACES, seated_part

#: Low 24 bits of a RACE's id -> the HDPT FormIDs its people wear, for this run.
_PARTS: dict = {}


def _master_part(writer, edid: str) -> int:
    """A converted master's HDPT, by EditorID; 0 if none."""
    adoption = getattr(writer, 'adoption', None)
    return adoption.master_index.find_by_edid(b'HDPT', edid) if adoption is not None else 0


def _write_part(writer, part) -> int:
    """Write a part's HDPT and the extra part that draws its see-through ends; the FormID of the first.

    See: docs/commentary/asset_convert_facegen.md#hair-layers
    """
    key, model = f'{part.model}|{part.texture}', part.stem + '.nif'
    fid, ends = writer.derive_formid('HDPT_RACE_PART', key), writer.derive_formid('HDPT_RACE_PART_ENDS', key)
    for own, subs in ((fid, seated_part(part.edid, part.edid, FACIAL_HAIR, model, flags=0, extra=(ends,))),
                      (ends, seated_part(part.edid + ENDS, part.edid, MISC, model, flags=EXTRA_PART))):
        writer.add_record('HDPT', pack_record('HDPT', own, 0, subs + pack_formid_subrecord('RNAM', VALID_RACES)))
    return fid


def write_race_parts(export_dir, writer) -> int:
    """Write the HDPT of every part the plugin's races wear and index the masters'; how many were written."""
    _PARTS.clear()
    for folder in master_dirs(export_dir):
        for race, parts in race_parts.worn_parts(folder).items():
            _PARTS[race] = list(filter(None, (_master_part(writer, part.edid) for part in parts)))
    written = {}
    for race, parts in race_parts.worn_parts(export_dir).items():
        for part in parts:
            if part not in written:
                written[part] = _write_part(writer, part)
        _PARTS[race] = [written[part] for part in parts]
    return len(written)


def race_part_subs(rec: dict) -> bytes:
    """PNAM of each part the race of this NPC wears."""
    return b''.join(pack_formid_subrecord('PNAM', fid)
                    for fid in _PARTS.get(get_formid(rec, 'RNAM.Race') & 0x00FFFFFF, ()))
