"""Redguard readers: CD image and cabinet access, models, archives, land, scenes, WORLD.INI.

Synthetic files pin each layout; `test_real_game` reads a real copy when
REDGUARD_SOURCE names one (install folder, install disc .cue/.bin, or DATA1.CAB).
"""

import math
import os
import struct
import zlib
from pathlib import Path

import pytest

from tes4_export.redguard_formats import (HEIGHT_TABLE, WLD_SIZE, load_rob, load_texbsi, load_texture_bank,
                                          load_world, load_world_ini)
from tes4_export.redguard_library import RedguardLibrary, art_folder
from tes4_export.redguard_media import RAW_SECTOR, SECTOR_DATA, SECTOR_HEADER, Cabinet, PlainFile, RawTrack, RedguardFiles, movie_images
from tes4_export.redguard_model import load_model, map_like, unwrap
from tes4_export.redguard_scene import (grid_point_to_skyrim, load_scene, skyrim_matrix,
                                        to_skyrim_point, transform)

_DESCRIPTOR_AT = 0x200
_FILE_TABLE = 0x40
_DATA_AT = _DESCRIPTOR_AT + 0x1000
_QUAD = [(0, 0, 0), (256, 0, 0), (256, 0, 256), (0, 0, 256)]


def _model_v26(corners_uv, tex=(2 << 7) | 5):
    """A v2.6 model: one quad (vertex refs as byte offsets) over a unit square in x/z."""
    face = struct.pack('<BBH4x', 4, 0, tex)
    for k, (u, v) in enumerate(corners_uv):
        face += struct.pack('<Ihh', k * 12, u, v)
    header = bytearray(64)
    header[:4] = b'v2.6'
    struct.pack_into('<ii', header, 4, 4, 1)
    struct.pack_into('<i', header, 0x3C, 64)
    struct.pack_into('<i', header, 0x30, 64 + len(face))
    body = b''.join(struct.pack('<3i', *(c * 256 for c in v)) for v in _QUAD)
    return bytes(header) + face + body


def _animated_v26(marker: int, frames: list, compressed: bool = False, reference: int = 0, shift: int = 0):
    """`_model_v26`'s quad with several frames, found only through 0x14; 0x30 and the bytes after the faces are decoys.

    `frames` holds per-vertex (x, y, z) in model units, or for a compressed non-reference frame raw i16 deltas.
    """
    data = bytearray(_model_v26([(0, 0)] * 4))
    decoy = struct.pack('<12i', *([0x7FFF0000] * 12))
    data[struct.unpack_from('<i', data, 0x30)[0]:] = decoy
    struct.pack_into('<4i', data, 0x10, len(frames), 0, 0, 0)
    struct.pack_into('<i', data, 0x2C, marker)
    offsets = []
    for f, frame in enumerate(frames):
        offsets.append(len(data))
        if compressed and f != reference:
            data += struct.pack('<12h', *(c for v in frame for c in v))
        else:
            data += struct.pack('<12i', *(c * 256 for v in frame for c in v))
    size = 12 if compressed else 16
    records = b''.join(struct.pack('<3i', o, 0, 0) + (b'' if compressed else bytes(4)) for o in offsets)
    if marker != 1:
        struct.pack_into('<i', data, 0x14, len(data))
        return bytes(data + records)
    table = len(data)
    data += records + bytes(size)
    struct.pack_into('<i', data, 0x14, len(data))
    data += struct.pack('<iiiHHiHBB', table, 0, 0, int(compressed), reference, 0, 0, 0, shift)
    return bytes(data)


def test_animated_v26_frames_come_from_the_directory():
    """A .3DC (marker 1) lists full-precision frames in its directory; header 0x30 and the face end are not used."""
    moved = [(x, y + 8, z) for x, y, z in _QUAD]
    model = load_model(_animated_v26(1, [_QUAD, moved]))
    assert model.vertices == [tuple(float(c) for c in v) for v in _QUAD]
    assert model.frames == [[tuple(float(c) for c in v) for v in moved]]


def test_compressed_v26_frames_are_shifted_deltas_from_the_reference():
    """Compressed: every frame, frame 0 included, is the reference frame plus its i16 deltas shifted left."""
    deltas = [(1, 0, -1)] * 4
    model = load_model(_animated_v26(1, [deltas, _QUAD], compressed=True, reference=1, shift=8))
    assert model.vertices == [(x + 1.0, float(y), z - 1.0) for x, y, z in _QUAD]
    assert model.frames == [[tuple(float(c) for c in v) for v in _QUAD]]


def test_v26_without_3dc_marker_reads_plain_frame_records():
    """Marker 0: 0x14 points straight at 16-byte frame records, each naming its full-precision vertices."""
    moved = [(x * 2, y, z) for x, y, z in _QUAD]
    model = load_model(_animated_v26(0, [moved, _QUAD]))
    assert model.vertices == [tuple(float(c) for c in v) for v in moved]
    assert len(model.frames) == 1


def _animated_v40(encoding: int, later: bytes) -> bytes:
    """A v4.0 model of the quad with two frames: the quad itself, then `later` as its records' encoding stores it."""
    face = struct.pack('<BBI4x', 4, 0, 0xFFF00000) + b''.join(struct.pack('<Ihh', k, 0, 0) for k in range(4))
    base = b''.join(struct.pack('<3i', *(c * 256 for c in v)) for v in _QUAD)
    at = 64 + len(face)
    header = bytearray(64)
    header[:4] = b'v4.0'
    struct.pack_into('<ii', header, 4, 4, 1)
    struct.pack_into('<ii', header, 0x10, 2, at + len(base) + len(later))
    struct.pack_into('<i', header, 0x30, at)
    struct.pack_into('<i', header, 0x3C, 64)
    return bytes(header) + face + base + later + struct.pack('<8i', at, 0, 0, encoding, at + len(base), 0, 0, 0)


def test_v40_delta_frames_are_taken_from_the_first():
    """Encoding 2: a later frame's i16 deltas are subtracted from the first frame."""
    model = load_model(_animated_v40(2, struct.pack('<12h', *([256, 0, -512] * 4))))
    assert model.vertices == [tuple(float(c) for c in v) for v in _QUAD]
    assert model.frames == [[(x - 1.0, float(y), z + 2.0) for x, y, z in _QUAD]]


def test_v40_whole_frames_are_read_as_stored():
    """Encoding 4: a later frame is a whole pose, not a change to the first."""
    model = load_model(_animated_v40(4, struct.pack('<12i', *([256, 512, 768] * 4))))
    assert model.frames == [[(1.0, 2.0, 3.0)] * 4]


def _texbsi(index: int, width: int, height: int, encoding: int, data: bytes) -> bytes:
    """One image record of a TEXBSI bank."""
    header = struct.pack('<4H6x4H2xH', 0, 0, width, height, 1, 0, 0, 0, encoding).ljust(26, b'\0')
    header = header[:24] + struct.pack('<H', encoding)
    body = b'BSIF' + bytes(4) + b'BHDR' + struct.pack('>I', 26) + header + b'DATA' + struct.pack('>I', len(data)) + data
    body += b'END ' + bytes(4)
    return b'B60%03d' % index + bytes(3) + struct.pack('<I', len(body)) + body


def test_texbsi_bank_reads_stills_and_first_frames():
    """A still is plain rows; an animation starts with a table naming where each row of each frame lies."""
    rows = struct.pack('<2I', 10, 8) + bytes([3, 4, 1, 2])
    bank = load_texbsi(_texbsi(1, 2, 2, 0, bytes([5, 6, 7, 8])) + _texbsi(12, 2, 2, 4, rows) + bytes(9))
    assert {i: (m.width, m.height, m.pixels) for i, m in bank.items()} == {
        1: (2, 2, bytes([5, 6, 7, 8])), 12: (2, 2, bytes([1, 2, 3, 4]))}


@pytest.mark.parametrize('held', ['', 'Redguard'])
@pytest.mark.parametrize('picked', ['', 'Redguard'])
def test_the_movie_image_is_found_wherever_the_install_keeps_it(tmp_path, held, picked):
    """game.gog may lie beside the game's folder or in it, and the user may pick either folder."""
    root = tmp_path / 'GOG'
    (root / 'Redguard').mkdir(parents=True)
    (root / held / 'game.gog').touch()
    assert str(root / held / 'game.gog') in {str(Path(p)) for p in movie_images(str(root / picked))}


def test_a_copy_with_only_the_3dfx_art_is_read_from_it():
    """A GOG install has no 3dart folder: its models, palettes and textures come from fxart."""
    held = {'world.ini': b'', 'fxart/island.rob': b'', 'fxart/island.col': bytes(8) + bytes([9, 8, 7]) * 256,
            'fxart/texbsi.160': _texbsi(1, 1, 1, 0, bytes([5])) + bytes(9)}
    lib = RedguardLibrary(RedguardFiles('gog', held, lambda data: data))
    assert lib.image_rgba(160, 1, 'ISLAND') == (1, 1, bytes([9, 8, 7, 255]))
    assert art_folder(RedguardFiles('none', {'world.ini': b''}, None)) is None


def test_model_v26_quad_uvs_follow_first_three_corners():
    """Corners past the third take the affine plane of the first three, not their stored value."""
    model = load_model(_model_v26([(0, 0), (16 * 64, 0), (0, 16 * 64), (999, 999)]))
    assert model.version == 'v2.6'
    assert model.vertices[2] == (256.0, 0.0, 256.0)
    face = model.faces[0]
    assert (face.bank, face.image, face.solid) == (2, 5, False)
    assert face.uv[:3] == [(0.0, 0.0), (64.0, 0.0), (64.0, 64.0)]
    assert face.uv[3] == pytest.approx((0.0, 64.0))


def test_model_solid_face_below_bank_two():
    """A v2 texture field under bank 2 is a flat palette color: its low byte, bank bit included."""
    face = load_model(_model_v26([(0, 0)] * 4, tex=(1 << 7) | 0x33)).faces[0]
    assert face.solid and face.color == 0xB3


def test_unwrap_brings_a_corner_back_by_whole_textures():
    """A corner stored a whole texture away is moved back when that evens the stretch."""
    model = load_model(_model_v26([(0, 0), (16 * 64, 0), (16 * 64 * 3, 16 * 64), (0, 0)]))
    assert unwrap(model, model.faces[0], 64, 64)
    assert model.faces[0].uv[2] == pytest.approx((64.0, 64.0))


def test_map_like_takes_the_coordinates_of_the_same_faces():
    """An animated model is drawn with the coordinates of its 3dfx copy; a model of other faces lends none."""
    animated = load_model(_animated_v26(1, [_QUAD, _QUAD]))
    copy = load_model(_model_v26([(0, 0), (16 * 64, 0), (0, 16 * 64), (0, 0)]))
    assert map_like(animated, copy)
    assert animated.faces[0].uv == copy.faces[0].uv
    copy.faces[0].vertices = copy.faces[0].vertices[::-1]
    assert not map_like(animated, copy)
    assert not map_like(animated, None)


def test_rob_segments():
    """OARC header, then 80-byte segment headers with the data size at 0x4C."""
    seg = bytearray(80)
    struct.pack_into('<i', seg, 0, 80 + 4)
    seg[4:12] = b'TV_BAR\0\0'
    struct.pack_into('<i', seg, 0x4C, 4)
    data = b'OARC' + struct.pack('>i', 4) + struct.pack('<i', 1) + b'OARD' + struct.pack('>i', 84) + bytes(seg) + b'abcd'
    (s,) = load_rob(data)
    assert (s.name, s.kind, s.offset, s.size) == ('TV_BAR', 0, 100, 4)


def test_texture_bank_band_stride():
    """An image in a 256-wide band reads rows 256 bytes apart."""
    head = bytearray(0x1B + 20)
    struct.pack_into('<H', head, 0, 1)
    struct.pack_into('<BII', head, 0x1B, 9, len(head), 1)
    rec = bytearray(28)
    struct.pack_into('<HH', rec, 4, 2, 2)
    struct.pack_into('<I', rec, 14, 28)
    pixels = bytes([1, 2]) + bytes(254) + bytes([3, 4])
    img = load_texture_bank(bytes(head) + bytes(rec) + pixels)[0]
    assert (img.width, img.height, img.pixels) == (2, 2, bytes([1, 2, 3, 4]))


def test_texture_bank_animation_is_its_first_frame():
    """A record of several frames holds a frame table, then rows as (clear, solid, pixels) runs."""
    head = bytearray(0x1B + 20)
    struct.pack_into('<H', head, 0, 1)
    struct.pack_into('<BII', head, 0x1B, 9, len(head), 0)
    rec = bytearray(28)
    struct.pack_into('<HH', rec, 4, 3, 2)
    struct.pack_into('<IHH', rec, 14, 28, 0, 2)
    frames = struct.pack('<II', 8, 8) + struct.pack('<HH', 3, 2) + bytes([1, 2, 5, 6]) + bytes([0, 1, 7, 1, 1, 8])
    img = load_texture_bank(bytes(head) + bytes(rec) + frames)[0]
    assert (img.width, img.height, img.pixels) == (3, 2, bytes([0, 5, 6, 7, 0, 8]))


def test_world_quarters_and_heights():
    """Four 128 x 128 quarters, heights through the table, row 0 the north edge."""
    data = bytearray(1184 + 4 * 65558)
    second = 1184 + 1 * 65558 + 22
    data[second + 5 * 128 + 7] = 127
    world = load_world(bytes(data))
    assert world.height_at(128 + 7, 5) == HEIGHT_TABLE[127] == 7760
    assert grid_point_to_skyrim(0, 0) == (-32768.0, 32768.0)
    assert grid_point_to_skyrim(WLD_SIZE, WLD_SIZE) == (32768.0, -32768.0)


def test_world_ini_maps_and_start():
    """world_<key>[id] lines group by id; paths reduce to upper-case stems."""
    ini = load_world_ini('start_world=3\nstart_marker=1\nworld_map[3]=MAPS\\island.rgm\n'
                         'world_world[3]=MAPS\\ISLAND.WLD ; terrain\nworld_palette[3]=3dart\\island.col\n')
    entry = ini.maps[3]
    assert (ini.start_world, ini.start_marker) == (3, 1)
    assert (entry.scene, entry.world, entry.palette) == ('ISLAND', 'ISLAND', 'ISLAND')


def _section(tag: bytes, body: bytes) -> bytes:
    """An RGM section: tag, big-endian length, body."""
    return tag + struct.pack('>i', len(body)) + body


def test_scene_object_yaw_and_position():
    """An MPOB yaw of 512 is a quarter turn; positions are i24 with an unsigned z."""
    rec = bytearray(66)
    rec[4] = 1
    rec[6:6 + 5] = b'TOBIA'
    rec[0x0F:0x0F + 6] = b'TOBIAS'
    rec[0x1B:0x1E] = (100).to_bytes(3, 'little')
    rec[0x1F:0x22] = (-50 & 0xFFFFFF).to_bytes(3, 'little')
    rec[0x23:0x26] = (40000).to_bytes(3, 'little')
    struct.pack_into('<I', rec, 0x2A, 512)
    scene = load_scene(_section(b'MPOB', struct.pack('<i', 1) + bytes(rec)) + b'END ' + bytes(4))
    obj = scene.objects[0]
    assert (obj.model, obj.script, obj.position, obj.kind) == ('TOBIAS', 'TOBIA', (100, -50, 40000), 1)
    assert transform((1, 0, 0), obj.rotation) == pytest.approx((0, 0, 1), abs=1e-9)
    assert to_skyrim_point(obj.position) == (100 - 32768, 40000 - 32768, 50)
    assert skyrim_matrix(obj.rotation)[0] == pytest.approx((0, 1, 0), abs=1e-9)


def _walk_node(x, y, z, routes):
    """One WDNM node: its length, position, unknown byte, route count, (target, cost) routes."""
    body = struct.pack('<HhHBB', x, y, z, 0, len(routes)) + b''.join(struct.pack('<HH', *r) for r in routes)
    return struct.pack('<I', len(body)) + body


def test_scene_walk_maps_routes_become_undirected_edges():
    """WDNM: a map count, then per map its head and nodes; routes fold to (lo, hi) pairs, self-routes dropped."""
    nodes = (_walk_node(100, -146, 200, [(1, 276), (0, 0)]) + _walk_node(300, -146, 200, [(0, 276)])
             + _walk_node(500, -10, 900, []))
    walk_map = struct.pack('<3I3iI', 0, 3, 3, 0, 0, 0, 512) + nodes
    walk_map = struct.pack('<I', len(walk_map) - 4) + walk_map[4:]
    scene = load_scene(_section(b'WDNM', struct.pack('<i', 1) + walk_map) + b'END ' + bytes(4))
    assert scene.walk_maps == [([(100, -146, 200), (300, -146, 200), (500, -10, 900)], {(0, 1)})]


def test_scene_static_matrix_is_column_major():
    """MPSO stores its Q4.28 matrix column by column."""
    rec = bytearray(66)
    rec[4:4 + 6] = b'PALMTR'
    m = [0, 1, 0, -1, 0, 0, 0, 0, 1]
    struct.pack_into('<9i', rec, 0x1C, *(int(v * (1 << 28)) for v in m))
    scene = load_scene(_section(b'MPSO', struct.pack('<i', 1) + bytes(rec)))
    assert scene.statics[0].rotation == ((0, -1, 0), (1, 0, 0), (0, 0, 1))
    assert math.isclose(transform((1, 0, 0), scene.statics[0].rotation)[1], -1)


def _cab_descriptor(entries: list) -> bytes:
    """A cabinet descriptor: one folder 'data', then a 64-byte record per (name, size, comp, at)."""
    count = 1 + len(entries)
    base_strings = struct.calcsize(f'<{count}I')
    base_records = base_strings + 64
    strings = bytearray(b'data\0')
    offsets, records = [base_strings], bytearray()
    for i, (name, size, comp, at) in enumerate(entries):
        offsets.append(base_records + i * 64)
        rec = bytearray(64)
        struct.pack_into('<IIHII', rec, 0, base_strings + len(strings), 0, 4, size, comp)
        struct.pack_into('<I', rec, 18 + 0x14, at)
        strings += name
        records += rec
    descriptor = bytearray(_FILE_TABLE) + struct.pack(f'<{count}I', *offsets) + strings.ljust(64, b'\0') + records
    struct.pack_into('<I', descriptor, 0x0c, _FILE_TABLE)
    struct.pack_into('<I', descriptor, 0x14, len(descriptor) - _FILE_TABLE)
    struct.pack_into('<I', descriptor, 0x1c, 1)
    struct.pack_into('<I', descriptor, 0x28, len(entries))
    return bytes(descriptor)


def _cabinet(members: dict) -> bytes:
    """A minimal InstallShield 5 cabinet holding `members` (name -> bytes), one deflated chunk each."""
    entries, blobs = [], bytearray()
    for name, payload in members.items():
        packer = zlib.compressobj(9, zlib.DEFLATED, -15)
        packed = packer.compress(payload) + packer.flush()
        entries.append((name.encode() + b'\0', len(payload), len(packed) + 2, _DATA_AT + len(blobs)))
        blobs += struct.pack('<H', len(packed)) + packed
    descriptor = _cab_descriptor(entries)
    head = b'ISc(' + struct.pack('<IIII', 0x01000004, 0, _DESCRIPTOR_AT, len(descriptor))
    out = bytearray(_DATA_AT)
    out[:len(head)] = head
    out[_DESCRIPTOR_AT:_DESCRIPTOR_AT + len(descriptor)] = descriptor
    return bytes(out) + bytes(blobs)


def test_cabinet_members_inflate(tmp_path):
    """Members are found by folder/name and inflated from their u16-sized chunks."""
    path = tmp_path / 'DATA1.CAB'
    path.write_bytes(_cabinet({'WORLD.INI': b'start_world=0\n' * 50}))
    source = PlainFile(str(path))
    cab = Cabinet(source)
    assert cab.read(cab.members['data/world.ini']) == b'start_world=0\n' * 50
    source.close()


def test_raw_track_skips_sector_headers(tmp_path):
    """A MODE1/2352 image's logical bytes skip each sector's 16-byte header and 288-byte tail."""
    tail = RAW_SECTOR - SECTOR_HEADER - SECTOR_DATA
    raw = b''.join(b'\xee' * SECTOR_HEADER + bytes([s + 1]) * SECTOR_DATA + b'\xee' * tail for s in range(2))
    path = tmp_path / 'disc.bin'
    path.write_bytes(raw)
    track = RawTrack(str(path))
    assert track.read(SECTOR_DATA - 2, 4) == bytes([1, 1, 2, 2])
    track.close()


@pytest.mark.skipif(not os.environ.get('REDGUARD_SOURCE'), reason='REDGUARD_SOURCE not set')
def test_real_game():
    """Every placed model of every scene resolves, and the known totals read back."""
    from tes4_export.redguard_library import RedguardLibrary
    from tes4_export.redguard_media import open_redguard
    lib = RedguardLibrary(open_redguard(os.environ['REDGUARD_SOURCE']))
    scenes = sorted({m.scene for m in lib.world_ini.maps.values()})
    assert len(scenes) == 26 and len(lib.world_ini.maps) == 29
    placed = [(sc, p) for sc in scenes for p in lib.scene(sc).statics + lib.scene(sc).objects if p.model]
    assert len(placed) == 5699
    assert all(lib.model(sc, p.model.split('.')[0]) is not None for sc, p in placed)
    assert sum(len(lib.scene(sc).lights) for sc in scenes) == 1441
