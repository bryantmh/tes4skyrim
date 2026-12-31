"""FO3/FNV HDPT: beards, brows and the eyepatch as Skyrim head parts.

See: docs/commentary/asset_convert_facegen.md#fallout-head-parts
"""

from pathlib import PureWindowsPath

from asset_convert.character.hair_plan import output_model_path, output_tri_path
from ..base.text_reader import get_formid, get_int, get_str
from ..base.writer import (pack_formid_subrecord, pack_record, pack_string_subrecord, pack_uint8_subrecord,
                           pack_uint32_subrecord)
from .common import prefix_path

#: HeadPartsAllRacesMinusBeast.
VALID_RACES = 0x000A803F

#: HDPT part types, and how a Fallout part's EditorID names two of them.
MISC, FACIAL_HAIR, _BROWS = 0, 4, 6
_NAMED_TYPES = (('eyebrow', _BROWS), ('beard', FACIAL_HAIR))

#: DATA flags: playable; male and female; an extra part. The .tri slot of NAM0.
_PLAYABLE, _BOTH, EXTRA_PART, _TRI = 0x01, 0x02 | 0x04, 0x08, 1


def seated_part(edid: str, name: str, kind: int, model: str, flags: int = _PLAYABLE, extra: tuple = ()) -> bytes:
    """EDID to NAM1 of a head part whose converted mesh and .tri are named after `model`, '' for a part without one."""
    subs = pack_string_subrecord('EDID', edid) + pack_string_subrecord('FULL', name)
    if model:
        subs += pack_string_subrecord('MODL', prefix_path(output_model_path(model, 0)))
    subs += pack_uint8_subrecord('DATA', _BOTH | flags) + pack_uint32_subrecord('PNAM', kind)
    subs += b''.join(pack_formid_subrecord('HNAM', fid) for fid in extra)
    if model:
        subs += pack_uint32_subrecord('NAM0', _TRI)
        subs += pack_string_subrecord('NAM1', prefix_path(output_tri_path(model, 0)))
    return subs


def convert_HDPT(rec: dict) -> bytes:
    """A Fallout head part: its seated mesh, the texture set it swaps in and the parts it brings along."""
    edid, model = get_str(rec, 'EditorID'), get_str(rec, 'Model.MODL')
    kind = next((t for name, t in _NAMED_TYPES if edid.lower().startswith(name)), MISC)
    extra, i = [], 0
    while part := get_formid(rec, f'ExtraPart[{i}]'):
        extra.append(part)
        i += 1
    subs = seated_part(edid, get_str(rec, 'FULL') or edid, kind, PureWindowsPath(model).name, extra=tuple(extra))
    texture = get_formid(rec, 'Model.MODS[0].TextureSet')
    if texture:
        subs += pack_formid_subrecord('TNAM', texture)
    subs += pack_formid_subrecord('RNAM', VALID_RACES)
    return pack_record('HDPT', get_formid(rec, 'FormID'), get_int(rec, 'RecordFlags'), subs)
