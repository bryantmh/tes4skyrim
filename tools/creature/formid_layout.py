"""Where the records a Skyrim patch copies hold FormIDs, and moving them into another master list.

Covers the record types the body-slot patch writes (xEdit wbDefinitionsTES5).
See: docs/commentary/asset_convert_armor.md#body-slot-layout
"""

import struct

from tes5_import.base.tes5_reader import subrecords
from tes5_import.base.writer import FORM_VERSION_SSE, pack_record, pack_subrecord
from tes5_import.generated.ctda_param_types import CTDA_FORMID_PARAMS

#: Subrecords that are FormIDs or FormID arrays, by record type.
_FORMID_SUBS = {
    'ARMO': {'EITM', 'BIDS', 'BAMT', 'RNAM', 'TNAM', 'MODL', 'KWDA', 'YNAM', 'ZNAM'},
    'ARMA': {'RNAM', 'NAM0', 'NAM1', 'NAM2', 'NAM3', 'SNDD', 'ONAM', 'MODL'},
    'RACE': {'WNAM', 'SPLO', 'KWDA', 'VTCK', 'DNAM', 'HCLF', 'ATKR', 'HNAM', 'ENAM', 'GNAM',
             'NAM4', 'NAM5', 'NAM7', 'ONAM', 'LNAM', 'MTYP', 'QNAM', 'UNES', 'WKMV', 'RNMV',
             'SWMV', 'FLMV', 'SNMV', 'SPMV', 'HEAD', 'RPRM', 'RPRF', 'AHCM', 'AHCF', 'FTSM',
             'FTSF', 'DFTM', 'DFTF', 'TIND', 'TINC', 'NAM8', 'RNAM'},
    'COBJ': {'CNAM', 'BNAM'},
    'CONT': {'SNAM', 'QNAM'},
    'LVLI': {'LVLG'},
    'OTFT': {'INAM'},
    'NPC_': {'INAM', 'VTCK', 'TPLT', 'RNAM', 'SPLO', 'WNAM', 'ANAM', 'ATKR', 'SPOR', 'OCOR', 'GWOR', 'ECOR', 'PKID',
             'KWDA', 'CNAM', 'PNAM', 'HCLF', 'ZNAM', 'GNAM', 'CSDI', 'CSCR', 'DOFT', 'SOFT', 'DPLT', 'CRIF', 'FTST'},
    'REFR': {'NAME', 'XOWN', 'XEZN', 'XLRM', 'XMBR', 'XLIB', 'XSPC', 'XLRT', 'XLCN', 'XLRL', 'XEMI', 'XTNM', 'XATR', 'XLTW',
             'XORD', 'XPOD', 'XCZC', 'XCZR', 'LNAM', 'INAM'},
    'CELL': {'LTMP', 'XCLR', 'XLCN', 'XCWT', 'XOWN', 'XILL', 'XCCM', 'XCAS', 'XEZN', 'XCMO', 'XCIM'},
    'WRLD': {'LTMP', 'XEZN', 'XLCN', 'WNAM', 'CNAM', 'NAM2', 'NAM3', 'ZNAM'},
}

#: Struct subrecords -> the byte offsets of their FormIDs, in every record type that holds them.
_FORMID_AT = {'ATKD': (8,), 'CNTO': (0,), 'COED': (0, 4), 'LVLO': (4,), 'PRKR': (0,), 'SNAM': (0,), 'XESP': (0,),
              'XLKR': (0, 4), 'XAPR': (0,), 'XNDP': (0,), 'XTEL': (0,), 'XLOC': (4,), 'XPWR': (0,),
              'DSTD': (8, 12)}

#: Alternate-texture lists: a count, then per entry a sized name, a TXST FormID and an index.
_ALT_TEXTURES = frozenset({'MODS', 'MO2S', 'MO3S', 'MO4S', 'MO5S', 'DMDS'})

#: A condition's byte offsets: its operator, function and two parameters, and its reference.
_CTDA_FUNC, _CTDA_PARAMS, _CTDA_REF, _CTDA_VALUE = 8, (12, 16), 24, 4
#: Operator bit of a condition comparing with a global.
_CTDA_GLOBAL = 0x04

#: Bytes of a script property value of a fixed size, by type.
_FIXED = {1: 8, 3: 4, 4: 4, 5: 1}
#: Added to a property type to make its array type.
_ARRAY = 10


def alt_textures(data: bytes) -> list:
    """(name, byte offset of the TXST FormID, shape index) of each entry of an alternate-texture list."""
    out, pos = [], 4
    for _ in range(struct.unpack_from('<I', data, 0)[0] if len(data) >= 4 else 0):
        size = struct.unpack_from('<I', data, pos)[0]
        name = data[pos + 4:pos + 4 + size]
        pos += 4 + size
        out.append((name, pos, struct.unpack_from('<I', data, pos + 4)[0]))
        pos += 8
    return out


def _condition_offsets(data: bytes) -> list:
    """Byte offsets of the FormIDs in one CTDA."""
    slots = CTDA_FORMID_PARAMS.get(struct.unpack_from('<H', data, _CTDA_FUNC)[0], ())
    offsets = [_CTDA_PARAMS[slot - 1] for slot in slots]
    offsets += [_CTDA_VALUE] if data[0] & _CTDA_GLOBAL else []
    return offsets + ([_CTDA_REF] if len(data) >= _CTDA_REF + 4 else [])


def _after_wstring(data: bytes, pos: int) -> int:
    """The position after the sized string at `pos`."""
    return pos + 2 + struct.unpack_from('<H', data, pos)[0]


def _value_end(data: bytes, pos: int, kind: int, found: list) -> int:
    """The position after a script property value of type `kind`, its object positions added to `found`."""
    if kind == 1:
        found.append(pos)
    return _after_wstring(data, pos) if kind == 2 else pos + _FIXED[kind]


def script_objects(data: bytes) -> list:
    """Byte offsets of the FormIDs bound to the scripts of a VMAD (its fragments' aside).

    Raises on a property type it does not know. Object format 2 keeps the FormID last, 1 first.
    """
    fmt, count = struct.unpack_from('<hH', data, 2)
    pos, found = 6, []
    for _ in range(count):
        pos = _after_wstring(data, pos)
        properties = struct.unpack_from('<H', data, pos + 1)[0]
        pos += 3
        for _ in range(properties):
            pos = _after_wstring(data, pos)
            kind = data[pos]
            pos += 2
            repeat = 1
            if kind > _ARRAY:
                kind, repeat, pos = kind - _ARRAY, struct.unpack_from('<I', data, pos)[0], pos + 4
            for _ in range(repeat):
                pos = _value_end(data, pos, kind, found)
    return [at + (4 if fmt == 2 else 0) for at in found]


def formid_offsets(rec_type: str, sig: str, data: bytes) -> list:
    """Byte offsets of the non-null FormIDs in one subrecord."""
    if sig in _FORMID_SUBS.get(rec_type, ()) and len(data) % 4 == 0:
        offsets = range(0, len(data), 4)
    elif sig in _FORMID_AT:
        offsets = [at for at in _FORMID_AT[sig] if len(data) >= at + 4]
    elif sig == 'CTDA':
        offsets = _condition_offsets(data)
    elif sig == 'VMAD':
        offsets = script_objects(data)
    else:
        offsets = [at for _name, at, _index in alt_textures(data)] if sig in _ALT_TEXTURES else []
    return [at for at in offsets if struct.unpack_from('<I', data, at)[0]]


def remap(rec_bytes: bytes, slot_map: dict) -> bytes:
    """A packed record with its own FormID and every FormID it holds moved through slot_map."""
    rec_type = rec_bytes[:4].decode('ascii')
    flags, form_id = struct.unpack_from('<II', rec_bytes, 8)
    form_version = struct.unpack_from('<H', rec_bytes, 20)[0]
    form_id = (slot_map.get(form_id >> 24, form_id >> 24) << 24) | (form_id & 0xFFFFFF)
    out = []
    for tag, data in subrecords(rec_bytes[24:]):
        sig = tag.decode('ascii')
        data = bytearray(data)
        for off in formid_offsets(rec_type, sig, data):
            data[off + 3] = slot_map.get(data[off + 3], data[off + 3])
        out.append(pack_subrecord(sig, bytes(data)))
    return pack_record(rec_type, form_id, flags, b''.join(out), form_version or FORM_VERSION_SSE)


def formid_tops(rec_bytes: bytes) -> set:
    """The master-index bytes a packed record's own FormID and the FormIDs it holds use."""
    rec_type = rec_bytes[:4].decode('ascii')
    tops = {struct.unpack_from('<I', rec_bytes, 12)[0] >> 24}
    for tag, data in subrecords(rec_bytes[24:]):
        tops.update(data[off + 3] for off in formid_offsets(rec_type, tag.decode('ascii'), data))
    return tops
