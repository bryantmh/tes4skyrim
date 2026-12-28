"""A converted master record restated in the load order of the plugin that copies it.

See: docs/commentary/tes5_import_override.md#restating-a-copied-record
"""

import struct

from ..base.tes5_reader import REC_HDR, decompress, subrecords
from ..base.writer import pack_subrecord
from ..generated.ctda_param_types import CTDA_FORMID_PARAMS
from .formid_fields import TYPED, Every, formid_fields

_COMPRESSED = 0x00040000

#: Bytes one value of each fixed-size VMAD property type takes: Int32, Float, Bool.
_VALUE_SIZES = {3: 4, 4: 4, 5: 1}


def shift_formid(fid: int, index_map: dict) -> int:
    """`fid` with its index byte restated via `index_map`; null and unmapped indices stay."""
    mapped = index_map.get(fid >> 24) if fid else None
    return fid if mapped is None else (mapped << 24) | (fid & 0x00FFFFFF)


def _shift_at(payload: bytearray, offsets, index_map: dict) -> None:
    """Restate the u32 at each of `offsets` that lies inside `payload`."""
    for off in offsets:
        if off + 4 <= len(payload):
            value, = struct.unpack_from('<I', payload, off)
            struct.pack_into('<I', payload, off, shift_formid(value, index_map))


def _condition_spots(payload: bytes) -> list:
    """The offsets of a CTDA's FormIDs: its global, its typed parameters and its run-on reference."""
    if len(payload) < 28:
        return []
    func, = struct.unpack_from('<H', payload, 8)
    spots = [8 + 4 * slot for slot in CTDA_FORMID_PARAMS.get(func, ())]
    if payload[0] & 0x04:
        spots.append(4)
    if struct.unpack_from('<I', payload, 20)[0] == 2:
        spots.append(24)
    return spots


def _navmesh_spots(payload: bytes) -> list:
    """The offsets of an NVNM's FormIDs: its world or cell, linked navmeshes and doors."""
    exterior = struct.unpack_from('<I', payload, 8)[0]
    pos, spots = 16, [8] if exterior else [12]
    for stride, offset in ((12, None), (16, None), (10, 4), (10, 6)):
        count, = struct.unpack_from('<I', payload, pos)
        pos += 4
        if offset is not None:
            spots += range(pos + offset, pos + count * stride, stride)
        pos += count * stride
    return spots


class VmadWalk:
    """A VMAD read entry by entry: `found`, the offsets of its FormIDs; `scripts`, its attached
    scripts as (name, offset of the property count, lowercase property names, end offset); and, for a quest,
    `aliases_at`, where its alias scripts begin, and `alias_scripts`, each as (alias id, start, end)."""

    def __init__(self, payload: bytes, quest: bool):
        """Walk `payload`; a quest's also carries fragments and alias scripts."""
        self.data, self.pos, self.found, self.scripts = payload, 0, [], []
        self.aliases_at, self.alias_scripts = len(payload), []
        version, layout, count = self._read('<hhH')
        if (version, layout) != (5, 2):
            raise ValueError(f'unhandled VMAD version {version} format {layout}')
        self._entries(count)
        if quest and self.pos < len(payload):
            self._aliases()

    def _read(self, fmt: str) -> tuple:
        """The values of `fmt` at the cursor, which moves past them."""
        values = struct.unpack_from(fmt, self.data, self.pos)
        self.pos += struct.calcsize(fmt)
        return values

    def _text(self) -> str:
        """The length-prefixed string at the cursor, which moves past it."""
        size, = self._read('<H')
        self.pos += size
        return self.data[self.pos - size:self.pos].decode('latin-1')

    def _object(self) -> None:
        """Note one object value: unused, alias, FormID."""
        self.found.append(self.pos + 4)
        self.pos += 8

    def _value(self, kind: int) -> None:
        """Move past one property value, an array's elements included."""
        if kind > 10:
            for _ in range(self._read('<I')[0]):
                self._value(kind - 10)
        elif kind == 1:
            self._object()
        elif kind == 2:
            self._text()
        else:
            self.pos += _VALUE_SIZES[kind]

    def _entries(self, count: int) -> None:
        """Walk `count` attached scripts."""
        for _ in range(count):
            name, held = self._text(), set()
            count_at = self.pos + 1
            for _ in range(self._read('<BH')[1]):
                held.add(self._text().lower())
                self._value(self._read('<BB')[0])
            self.scripts.append((name, count_at, held, self.pos))

    def _aliases(self) -> None:
        """Walk a quest's fragments, then the scripts of its aliases."""
        fragments = self._read('<bH')[1]
        self._text()
        for _ in range(fragments):
            self._read('<Hhib')
            self._text()
            self._text()
        self.aliases_at = self.pos
        for _ in range(self._read('<H')[0]):
            start = self.pos
            self._object()
            self._entries(self._read('<hhH')[2])
            self.alias_scripts.append((struct.unpack_from('<h', self.data, start + 2)[0], start, self.pos))


def _table_spots(sig: bytes, tag: bytes, size: int):
    """The offsets the field table names in a payload of `size` bytes."""
    spec = formid_fields(sig).get(tag, ())
    if isinstance(spec, Every):
        return (at + off for at in range(0, size, spec.stride) for off in spec.offsets)
    return spec


def _payload_spots(sig: bytes, tag: bytes, payload: bytes, before: dict):
    """The offsets of the FormIDs in one subrecord; `before` maps the tags already read of its record."""
    if tag == b'CTDA':
        return _condition_spots(payload)
    if tag == b'VMAD':
        return VmadWalk(payload, sig == b'QUST').found
    if tag == b'NVNM':
        return _navmesh_spots(payload)
    if tag in TYPED:
        return (4,) if struct.unpack_from('<I', payload)[0] in TYPED[tag] else ()
    if sig == b'PACK' and tag == b'CNAM':
        return (0,) if b'PKCU' not in before or before.get(b'ANAM') == b'ObjectList\x00' else ()
    if sig == b'PERK' and tag == b'DATA':
        return (0,) if len(payload) in (4, 8) else ()
    if tag == b'EPFD':
        return (0,) if before.get(b'EPFT', b'')[:1] in (b'\x03', b'\x04', b'\x05') else ()
    return _table_spots(sig, tag, len(payload))


def _shift_body(body: bytes, index_map: dict, sig: bytes) -> bytes:
    """One record's subrecords with every FormID restated."""
    out = bytearray()
    before = {}
    for tag, data in subrecords(body):
        payload = bytearray(data)
        _shift_at(payload, _payload_spots(sig, tag, data, before), index_map)
        before[tag] = data
        out += pack_subrecord(tag.decode('ascii'), bytes(payload))
    return bytes(out)


def shift_record(rec: bytes, index_map: dict) -> bytes:
    """A converted record restated in the child's load order, its body decompressed.

    `index_map` is {the master's index byte: the child's}, holding only the bytes that move.
    """
    if len(rec) < REC_HDR:
        return rec
    size, flags, fid = struct.unpack_from('<III', rec, 4)
    body = _shift_body(decompress(rec[REC_HDR:REC_HDR + size], flags), index_map, rec[:4])
    head = bytearray(rec[:REC_HDR])
    struct.pack_into('<III', head, 4, len(body), flags & ~_COMPRESSED, shift_formid(fid, index_map))
    return bytes(head) + body
