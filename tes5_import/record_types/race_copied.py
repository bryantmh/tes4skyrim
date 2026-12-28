"""Races of our own that are copies of a Skyrim race with another skeleton, height and skin (an export's `XRAC`).

A copy wears nothing (no armor names it) and holds nothing (no weapon type is allowed it), and has no face.
See: docs/commentary/tes4_export_redguard.md#gremlin
"""

import struct

from ..base.text_reader import get_float, get_formid, get_int, get_str
from ..base.vanilla_races import vanilla_subs
from ..base.writer import pack_formid_subrecord, pack_obnd, pack_record, pack_string_subrecord, pack_subrecord
from .common import prefix_path

#: RACE DATA offsets: male and female height, flags; the flags a copy loses, playable and FaceGen head.
_HEIGHTS, _FLAGS, _PLAYABLE, _FACE = 16, 32, 0x1, 0x2
#: What a copy names anew or goes without: names, racial spells, its armor's race, and every default head part.
_LEFT_OUT = {b'EDID', b'FULL', b'DESC', b'SPCT', b'SPLO', b'RNAM', b'NAM8', b'INDX', b'HEAD'}
#: ARMO record flag: not playable; BOD2's armor type: clothing; ARMA DNAM as Skyrim's naked bodies have it.
_NON_PLAYABLE, _CLOTHING = 0x4, 2
_ARMATURE_DATA = bytes(12)


def _skin(rec: dict, race: int, writer) -> int:
    """Write the armature and the skin ARMO of the race's body; the skin's FormID."""
    edid, body, first = get_str(rec, 'EditorID'), *(prefix_path(get_str(rec, key)) for key in ('Body', 'First'))
    slots = pack_subrecord('BOD2', struct.pack('<II', get_int(rec, 'Slots'), _CLOTHING))
    worn_by = pack_formid_subrecord('RNAM', race)
    arma, armo = (writer.derive_formid(sig, ('XRAC_SKIN', edid)) for sig in ('ARMA', 'ARMO'))
    writer.add_record('ARMA', pack_record('ARMA', arma, 0, b''.join((
        pack_string_subrecord('EDID', f'{edid}SkinAA'), slots, worn_by, pack_subrecord('DNAM', _ARMATURE_DATA),
        *(pack_string_subrecord(model, mesh) for model, mesh in zip(('MOD2', 'MOD3', 'MOD4', 'MOD5'), (body, body, first, first), strict=True))))))
    writer.add_record('ARMO', pack_record('ARMO', armo, _NON_PLAYABLE, b''.join((
        pack_string_subrecord('EDID', f'{edid}Skin'), pack_obnd(), slots, worn_by, pack_subrecord('DESC', b'\x00'),
        pack_formid_subrecord('MODL', arma), pack_subrecord('DATA', struct.pack('<If', 0, 0.0)),
        pack_subrecord('DNAM', struct.pack('<f', 0.0))))))
    return armo


def _data(rec: dict, data: bytes) -> bytes:
    """The copied DATA at the race's own height, neither playable nor with a face."""
    out = bytearray(data)
    struct.pack_into('<2f', out, _HEIGHTS, *[get_float(rec, 'Height', 1.0)] * 2)
    struct.pack_into('<I', out, _FLAGS, struct.unpack_from('<I', out, _FLAGS)[0] & ~(_PLAYABLE | _FACE))
    return bytes(out)


def build_copied_races(by_type: dict, writer) -> int:
    """Write this plugin's copied races and their skins; how many."""
    recs = by_type.get('XRAC', ())
    for rec in recs:
        fid = get_formid(rec, 'FormID')
        skeleton = prefix_path(get_str(rec, 'Skeleton')).encode('latin-1') + b'\0'
        subs = [(t, d) for t, d in vanilla_subs(b'RACE', int(get_str(rec, 'Copied'), 16)) if t not in _LEFT_OUT]
        swaps = {b'WNAM': struct.pack('<I', _skin(rec, fid, writer)), b'ANAM': skeleton, b'VNAM': bytes(4),
                 b'DATA': _data(rec, dict(subs)[b'DATA'])}
        out = b''.join((pack_string_subrecord('EDID', get_str(rec, 'EditorID')), pack_string_subrecord('FULL', get_str(rec, 'FULL')),
                        pack_subrecord('DESC', b'\0'), pack_subrecord('SPCT', struct.pack('<I', 1)),
                        pack_formid_subrecord('SPLO', get_formid(rec, 'Ability')), *(pack_subrecord(t.decode('ascii'), swaps.get(t, d)) for t, d in subs)))
        writer.add_record('RACE', pack_record('RACE', fid, 0, out))
    return len(recs)
