"""FO3/FNV alternate textures reach the converted record at the place their shape has in our mesh.

See: docs/commentary/tes4_export_falloutnv.md#alternate-textures
"""
import struct

from tes4_export.record_types.equipment import export_ARMO
from tes4_export.tes4_reader import Record, Subrecord
from tes5_import.base.text_reader import unescape_value
from tes5_import.base.writer import pack_record, pack_subrecord
from tes5_import.record_types import texture_swaps_falloutnv as swaps


def _swap(*entries) -> bytes:
    """An alternate-texture subrecord's data: (shape, texture set, index) each."""
    return struct.pack('<I', len(entries)) + b''.join(
        struct.pack('<I', len(name)) + name + struct.pack('<II', texture, index) for name, texture, index in entries)


def _suit() -> dict:
    """A vault suit worn and dropped with its own texture, as the exporter writes it."""
    subs = [Subrecord('EDID', b'Suit\0'), Subrecord('MODL', b'suit.nif\0'),
            Subrecord('MODS', _swap((b'Outfit', 0x111, 0), (b'Outfit', 0x222, 1))),
            Subrecord('MOD2', b'go.nif\0'), Subrecord('MO2S', _swap((b'Pile', 0x333, 4)))]
    return {k: unescape_value(v) for k, v in (line.split('=', 1) for line in export_ARMO(Record('ARMO', 0, 0, 0x10, subs)))}


def _entries(sub: bytes) -> list:
    """(shape, texture set's low bytes, place) of a packed swap subrecord."""
    out, at = [], 10
    for _ in range(struct.unpack_from('<I', sub, 6)[0]):
        size = struct.unpack_from('<I', sub, at)[0]
        texture, place = struct.unpack_from('<II', sub, at + 4 + size)
        out.append((sub[at + 4:at + 4 + size].decode(), texture & 0xFFFFFF, place))
        at += 12 + size
    return out


def test_a_swap_takes_the_place_its_shape_has_in_the_converted_mesh(monkeypatch):
    """Two shapes of one name keep their order; a shape the mesh lost keeps no swap."""
    monkeypatch.setattr(swaps, '_shapes', lambda model: ('Skin', 'Outfit', 'Belt', 'Outfit'))
    assert _entries(swaps.pack_swaps(_suit(), 'Male.BipedModel', 'MO2S', 'suit.nif')) == [
        ('Outfit', 0x111, 1), ('Outfit', 0x222, 3)]
    assert swaps.pack_swaps(_suit(), 'Male.WorldModel', 'MO2S', 'go.nif') == b''


def test_the_ground_models_swaps_follow_it_on_the_record(monkeypatch):
    """MO2S lands right after MOD2, with the authored index while the mesh is not built."""
    monkeypatch.setattr(swaps, '_shapes', lambda model: ())
    body = pack_subrecord('EDID', b'Suit\0') + pack_subrecord('MOD2', b'x\\go.nif\0') + pack_subrecord('BOD2', b'\0' * 8)
    out = swaps.with_texture_swaps(_suit(), pack_record('ARMO', 0x10, 0, body))
    at = out.index(b'MO2S')
    assert out.index(b'MOD2') < at < out.index(b'BOD2')
    assert _entries(out[at:]) == [('Pile', 0x333, 4)]
    assert struct.unpack_from('<I', out, 4)[0] == len(out) - 24


def test_a_record_without_swaps_is_untouched():
    """The bytes come back as they went in."""
    record = pack_record('STAT', 0x10, 0, pack_subrecord('MODL', b'a.nif\0'))
    assert swaps.with_texture_swaps({'Model.MODL': 'a.nif'}, record) is record
