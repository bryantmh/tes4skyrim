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
_VALID_RACES = 0x000A803F

#: HDPT part types, and how a Fallout part's EditorID names two of them.
_MISC, _NAMED_TYPES = 0, (('eyebrow', 6), ('beard', 4))

#: Playable, male and female; the .tri slot of NAM0.
_ANYONE, _TRI = 0x01 | 0x02 | 0x04, 1


def convert_HDPT(rec: dict) -> bytes:
    """A Fallout head part: its seated mesh, the texture set it swaps in and the parts it brings along."""
    edid, model = get_str(rec, 'EditorID'), get_str(rec, 'Model.MODL')
    kind = next((t for name, t in _NAMED_TYPES if edid.lower().startswith(name)), _MISC)
    subs = pack_string_subrecord('EDID', edid) + pack_string_subrecord('FULL', get_str(rec, 'FULL') or edid)
    if model:
        subs += pack_string_subrecord('MODL', prefix_path(output_model_path(PureWindowsPath(model).name, 0)))
    subs += pack_uint8_subrecord('DATA', _ANYONE) + pack_uint32_subrecord('PNAM', kind)
    i = 0
    while extra := get_formid(rec, f'ExtraPart[{i}]'):
        subs += pack_formid_subrecord('HNAM', extra)
        i += 1
    if model:
        subs += pack_uint32_subrecord('NAM0', _TRI)
        subs += pack_string_subrecord('NAM1', prefix_path(output_tri_path(PureWindowsPath(model).name, 0)))
    texture = get_formid(rec, 'MODS[0].TextureSet')
    if texture:
        subs += pack_formid_subrecord('TNAM', texture)
    subs += pack_formid_subrecord('RNAM', _VALID_RACES)
    return pack_record('HDPT', get_formid(rec, 'FormID'), get_int(rec, 'RecordFlags'), subs)
