"""Uncompressed DDS formats Skyrim cannot read become BGRA8; a truncated mip chain keeps its whole levels.

See: docs/commentary/asset_convert_texture.md#uncompressed-dds-formats
"""

import os
import struct

from asset_convert.texture import texture_repair
from asset_convert.texture import uncompressed_textures as ut


def _dds(width, height, mips, pf_flags, bits, masks, body, fourcc=b'\0\0\0\0'):
    """A DDS file: a 128-byte header declaring the given pixel format, then `body`."""
    hdr = bytearray(128)
    hdr[:4] = b'DDS '
    struct.pack_into('<7I', hdr, 4, 124, 0x1007 | 0x20000, height, width, 0, 0, mips)
    struct.pack_into('<II', hdr, 76, 32, pf_flags)
    hdr[84:88] = fourcc
    struct.pack_into('<5I', hdr, 88, bits, *masks)
    struct.pack_into('<I', hdr, 108, 0x1000 | 0x8 | 0x400000)
    return bytes(hdr) + body


def _chain_pixels(width, height, mips, pixel: bytes) -> bytes:
    """`pixel` repeated over a full chain of `mips` levels."""
    return b''.join(pixel * (w * h) for w, h in ut.level_dims(width, height, mips))


def _write(tmp_path, name, data):
    """Write `data` to `tmp_path/name` and return the path as a str."""
    path = tmp_path / name
    path.write_bytes(data)
    return str(path)


def _repair(path):
    """Repair the DDS file at `path` in place; `repair_bytes`'s result."""
    data, result = ut.repair_bytes(open(path, 'rb').read())
    if result:
        open(path, 'wb').write(data)
    return result


def _info(path):
    """The parsed header of the DDS file at `path`."""
    return ut.parse_header(open(path, 'rb').read(128))


def _first_bgra(path):
    """The first pixel (b, g, r, a) and the parsed header of a repaired file."""
    blob = open(path, 'rb').read()
    return tuple(blob[128:132]), ut.parse_header(blob[:128])


def test_x1r5g5b5_normal_map_becomes_bgra(tmp_path):
    """Oblivion's 16-bit X1R5G5B5 normal maps decode per channel, alpha opaque, whole chain kept."""
    px = struct.pack('<H', (31 << 10) | (16 << 5) | 0)
    path = _write(tmp_path, 'roof01_n.dds', _dds(8, 8, 4, ut.DDPF_RGB, 16, (0x7C00, 0x3E0, 0x1F, 0),
                                                _chain_pixels(8, 8, 4, px)))
    assert _repair(path) == 'transcoded'
    (b, g, r, a), info = _first_bgra(path)
    assert (b, g, r, a) == (0, 132, 255, 255)
    assert info.bits == 32 and info.mips == 4 and not ut.is_foreign(info)
    assert os.path.getsize(path) == 128 + 4 * sum(w * h for w, h in ut.level_dims(8, 8, 4))
    assert _repair(path) is None, 'a repaired file must be left alone'


def test_a4r4g4b4_keeps_its_alpha(tmp_path):
    """A4R4G4B4 carries its 4-bit alpha (Oblivion's specular) into the 8-bit alpha."""
    px = struct.pack('<H', 0xA5F0)
    path = _write(tmp_path, 'barrelmetal_n.dds', _dds(4, 4, 1, ut.DDPF_RGB | ut.DDPF_ALPHAPIXELS, 16,
                                                     (0xF00, 0xF0, 0xF, 0xF000), px * 16))
    assert _repair(path) == 'transcoded'
    assert _first_bgra(path)[0] == (0, 255, 85, 170)


def test_l8_glow_map_replicates_into_rgb(tmp_path):
    """An L8 glow map turns grey, never red: the luminance fills R, G and B."""
    path = _write(tmp_path, 'candle_g.dds', _dds(4, 4, 3, ut.DDPF_LUMINANCE, 8, (0xFF, 0, 0, 0),
                                                _chain_pixels(4, 4, 3, b'\x7b')))
    assert _repair(path) == 'transcoded'
    (b, g, r, a), info = _first_bgra(path)
    assert (b, g, r, a) == (0x7B, 0x7B, 0x7B, 255) and info.mips == 3


def test_24_bit_rgb_becomes_bgra(tmp_path):
    """24-bit RGB has no Skyrim format either; its bytes keep their channels."""
    path = _write(tmp_path, 'sky.dds', _dds(2, 2, 1, ut.DDPF_RGB, 24, (0xFF0000, 0xFF00, 0xFF, 0),
                                           bytes((10, 20, 30)) * 4))
    assert _repair(path) == 'transcoded'
    assert _first_bgra(path)[0] == (10, 20, 30, 255)


def test_truncated_dxt1_keeps_its_whole_levels(tmp_path):
    """A DXT1 shorter than its declared chain declares only the levels it holds whole."""
    whole = 8 * 8 * 8 // 16 + 4 * 4 * 8 // 16
    path = _write(tmp_path, 'doorwooden02.dds', _dds(8, 8, 4, ut.DDPF_FOURCC, 0, (0, 0, 0, 0),
                                                    b'\x11' * (whole + 3), fourcc=b'DXT1'))
    assert _repair(path) == 'trimmed'
    info = _info(path)
    assert info.mips == 2 and info.fourcc == b'DXT1'
    assert os.path.getsize(path) == 128 + whole
    assert _repair(path) is None


def test_complete_and_native_files_are_untouched(tmp_path):
    """A full DXT5 chain and a 32-bit BGRA file need nothing."""
    dxt5 = _write(tmp_path, 'a.dds', _dds(4, 4, 3, ut.DDPF_FOURCC, 0, (0, 0, 0, 0), b'\0' * 48, b'DXT5'))
    bgra = _write(tmp_path, 'b.dds', _dds(2, 2, 1, ut.DDPF_RGB | ut.DDPF_ALPHAPIXELS, 32,
                                         (0xFF0000, 0xFF00, 0xFF, 0xFF000000), b'\1' * 16))
    before = {p: open(p, 'rb').read() for p in (dxt5, bgra)}
    stats = {}
    texture_repair.repair_texture_tree(tmp_path, stats)
    assert stats['uncompressed_textures'] == {'checked': 2, 'transcoded': 0, 'trimmed': 0}
    assert all(open(p, 'rb').read() == data for p, data in before.items())


def test_hard_linked_copy_receives_the_fix(tmp_path):
    """A deployed hard link to the output file sees the repaired texture.

    See: docs/commentary/asset_convert_texture.md#texture-repairs-write-in-place
    """
    out = _write(tmp_path, 'n.dds', _dds(2, 2, 1, ut.DDPF_RGB, 16, (0x7C00, 0x3E0, 0x1F, 0), b'\0\0' * 4))
    deployed = str(tmp_path / 'deployed_n.dds')
    os.link(out, deployed)
    assert _repair(out) == 'transcoded'
    assert not ut.is_foreign(_info(deployed))
    assert os.stat(out).st_nlink == 2


def test_a_texture_of_partial_blocks_is_resized(tmp_path):
    """Nehrim's 2x16 lowres roof edging becomes 4x16, which D3D11 loads; whole blocks are left alone."""
    block = struct.pack('<HHI', 0xF800, 0xF800, 0)
    path = _write(tmp_path, 'roofedging01.dds', _dds(2, 16, 2, ut.DDPF_FOURCC, 0, (0, 0, 0, 0), block * 6, b'DXT1'))
    assert _repair(path) == 'transcoded'
    assert (_info(path).width, _info(path).height) == (4, 16)
    assert _repair(path) is None
