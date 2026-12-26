"""Redguard scenes (.RGM): what a map places, and Redguard's space as Skyrim's.

Ported from TamrielMerge's RgModel.cs (`RgScene`) and RgMeshConverter.cs
(`RgSpace`), permission granted. A scene is tagged sections ("MPSO", "MPOB",
..., a big-endian length each) until "END ". Rotations are 3 x 3 matrices for
ROW vectors (p' = p * M), the convention the C# source composes them in.

See: docs/commentary/tes4_export_redguard.md#scenes
"""

import math
import struct
from dataclasses import dataclass, field

#: Half the side of a scene's 65,536-unit square: Skyrim's origin sits at its center.
HALF = 32768.0
_TURN = 2048
_Q28 = float(1 << 28)
#: A walk map's head: length, node count twice, center (3 x i32), radius.
_WALK_MAP_HEAD = 28


@dataclass
class Placed:
    """A placed static (MPSO) or object (MPOB): model, script, position, rotation (row vectors), and an object's own
    angles (x, y, z in 2048ths)."""
    model: str
    script: str
    position: tuple
    rotation: tuple
    is_static: bool
    kind: int = 0
    light: tuple = (0, 0, 0, 0, 0)
    angles: tuple = (0, 0, 0)


@dataclass
class Rope:
    """A rope or chain (MPRP): top, link count, what hangs at the end, the link model."""
    top: tuple
    links: int
    hang: str
    link: str


@dataclass
class Scene:
    """Everything a scene places, plus its raw sections for the script reader."""
    statics: list = field(default_factory=list)
    objects: list = field(default_factory=list)
    markers: list = field(default_factory=list)
    lights: list = field(default_factory=list)
    ropes: list = field(default_factory=list)
    flats: list = field(default_factory=list)
    walk_maps: list = field(default_factory=list)
    sections: dict = field(default_factory=dict)


def _i24(b: bytes, o: int) -> int:
    """A signed 24-bit little-endian integer."""
    v = b[o] | b[o + 1] << 8 | b[o + 2] << 16
    return v - 0x1000000 if v & 0x800000 else v


def _u24(b: bytes, o: int) -> int:
    """An unsigned 24-bit little-endian integer."""
    return b[o] | b[o + 1] << 8 | b[o + 2] << 16


def _name(b: bytes, o: int, n: int) -> str:
    """A NUL-padded name of at most `n` bytes."""
    return b[o:o + n].split(b'\0')[0].decode('latin1').strip()


def matmul(a: tuple, b: tuple) -> tuple:
    """The product of two 3 x 3 matrices (rows)."""
    return tuple(tuple(sum(a[r][k] * b[k][c] for k in range(3)) for c in range(3)) for r in range(3))


def _rot_x(t: float) -> tuple:
    """System.Numerics CreateRotationX for row vectors."""
    c, s = math.cos(t), math.sin(t)
    return ((1, 0, 0), (0, c, s), (0, -s, c))


def _rot_y(t: float) -> tuple:
    """System.Numerics CreateRotationY for row vectors."""
    c, s = math.cos(t), math.sin(t)
    return ((c, 0, -s), (0, 1, 0), (s, 0, c))


def _rot_z(t: float) -> tuple:
    """System.Numerics CreateRotationZ for row vectors."""
    c, s = math.cos(t), math.sin(t)
    return ((c, s, 0), (-s, c, 0), (0, 0, 1))


def load_scene(b: bytes) -> Scene:
    """Parse an .RGM scene's placement sections."""
    scene = Scene()
    p = 0
    while p + 8 <= len(b):
        tag = b[p:p + 4].decode('latin1')
        length = struct.unpack_from('>i', b, p + 4)[0]
        if tag == 'END ' or length < 0 or p + 8 + length > len(b):
            break
        scene.sections.setdefault(tag, (p + 8, length))
        p += 8 + length
    for tag, reader in _READERS.items():
        if tag in scene.sections:
            reader(b, *scene.sections[tag], scene)
    return scene


def _records(b: bytes, offset: int, length: int, size: int, skip: int = 4):
    """Byte offsets of a section's fixed-size records (count first)."""
    count = struct.unpack_from('<i', b, offset)[0]
    for i in range(count):
        o = offset + skip + i * size
        if o + size > offset + length:
            return
        yield o


def _read_statics(b: bytes, offset: int, length: int, scene: Scene):
    """MPSO: 66-byte statics with a 3 x 3 Q4.28 matrix stored column-major."""
    for o in _records(b, offset, length, 66):
        m = struct.unpack_from('<9i', b, o + 0x1C)
        rot = tuple(tuple(m[r + 3 * c] / _Q28 for c in range(3)) for r in range(3))
        pos = (_i24(b, o + 0x10), _i24(b, o + 0x14), _u24(b, o + 0x18))
        scene.statics.append(Placed(_name(b, o + 4, 12), '', pos, rot, True))


def _read_objects(b: bytes, offset: int, length: int, scene: Scene):
    """MPOB: 66-byte objects with Euler angles in 2048ths of a turn, roll, pitch then yaw."""
    for o in _records(b, offset, length, 66):
        angles = tuple(angle % _TURN for angle in struct.unpack_from('<3I', b, o + 0x26))
        x, y, z = (angle * math.pi / (_TURN / 2) for angle in angles)
        rot = matmul(matmul(_rot_z(-z), _rot_x(-x)), _rot_y(-y))
        pos = (_i24(b, o + 0x1B), _i24(b, o + 0x1F), _u24(b, o + 0x23))
        light = struct.unpack_from('<hh', b, o + 0x34) + struct.unpack_from('<hhh', b, o + 0x3C)
        scene.objects.append(Placed(_name(b, o + 0x0F, 9), _name(b, o + 6, 9), pos, rot,
                                    b[o + 0x18] != 0, b[o + 4], light, angles))


def _read_markers(b: bytes, offset: int, length: int, scene: Scene):
    """MPMK: every marker's position first (3 x i32), then a type byte each."""
    count = struct.unpack_from('<i', b, offset)[0]
    if 4 + count * 13 <= length:
        scene.markers = [struct.unpack_from('<3i', b, offset + 4 + i * 12) for i in range(count)]


def _read_lights(b: bytes, offset: int, length: int, scene: Scene):
    """MPSL: 42-byte lights; only those with an active channel map; signed color strengths."""
    for o in _records(b, offset, length, 42):
        if b[o + 0x1F] != 1 or b[o + 0x25] != 7:
            continue
        color = tuple(min(max(v, -255), 255) for v in struct.unpack_from('<3h', b, o + 0x18))
        scene.lights.append((color, struct.unpack_from('<3i', b, o + 8), struct.unpack_from('<i', b, o + 0x14)[0]))


def _read_ropes(b: bytes, offset: int, length: int, scene: Scene):
    """MPRP: 80-byte ropes and chains."""
    for o in _records(b, offset, length, 80):
        top = tuple(v / 256 for v in struct.unpack_from('<3i', b, o + 4))
        scene.ropes.append(Rope(top, struct.unpack_from('<h', b, o + 32)[0], _name(b, o + 34, 9), _name(b, o + 43, 9)))


def _read_flats(b: bytes, offset: int, length: int, scene: Scene):
    """MPSF: 24-byte flat sprites: position and texture (bank, image)."""
    for o in _records(b, offset, length, 24):
        tex = struct.unpack_from('<H', b, o + 0x14)[0]
        scene.flats.append(((_i24(b, o + 8), _i24(b, o + 12), _u24(b, o + 16)), tex >> 7, tex & 0x7F))


def _read_walk_maps(b: bytes, offset: int, length: int, scene: Scene):
    """WDNM: walk node maps, each (node positions, {(lo, hi)} straight routes between them).

    See: docs/commentary/tes4_export_redguard.md#walk-maps
    """
    end, o = offset + length, offset + 4
    for _ in range(struct.unpack_from('<i', b, offset)[0]):
        map_length, count = struct.unpack_from('<2I', b, o)
        nodes, routes, p = [], set(), o + _WALK_MAP_HEAD
        for index in range(count):
            nodes.append(struct.unpack_from('<HhH', b, p + 4))
            for r in range(b[p + 11]):
                target = struct.unpack_from('<H', b, p + 12 + 4 * r)[0]
                routes.add((min(index, target), max(index, target)))
            p += 4 + struct.unpack_from('<I', b, p)[0]
        scene.walk_maps.append((nodes, {(lo, hi) for lo, hi in routes if lo != hi and hi < count}))
        o += 4 + map_length
        if o > end:
            return


_READERS = {'MPSO': _read_statics, 'MPOB': _read_objects, 'MPMK': _read_markers,
            'MPSL': _read_lights, 'MPRP': _read_ropes, 'MPSF': _read_flats, 'WDNM': _read_walk_maps}


def to_skyrim_point(p: tuple) -> tuple:
    """A scene position (x east, y down, z north) as Skyrim's (x east, y north, z up)."""
    return (p[0] - HALF, p[2] - HALF, -p[1])


def grid_point_to_skyrim(gx: int, gz: int, cell: int = 256) -> tuple:
    """A WLD grid point's Skyrim (x, y): row 0 is the north edge (scene z = 65536 - 256 * row)."""
    return (gx * cell - HALF, HALF - gz * cell)


def to_skyrim_dir(v: tuple) -> tuple:
    """A model-space vector as Skyrim's axes."""
    return (v[0], v[2], -v[1])


def transform(v: tuple, m: tuple) -> tuple:
    """Row vector `v` times matrix `m`."""
    return tuple(v[0] * m[0][c] + v[1] * m[1][c] + v[2] * m[2][c] for c in range(3))


def skyrim_matrix(rotation: tuple) -> tuple:
    """A scene rotation re-expressed in Skyrim's axes (rows: images of Skyrim's x, y, z)."""
    def row(axis):
        redguard_axis = (axis[0], -axis[2], axis[1])
        return to_skyrim_dir(transform(redguard_axis, rotation))
    return (row((1, 0, 0)), row((0, 1, 0)), row((0, 0, 1)))


def skyrim_angles(m: tuple) -> tuple:
    """Skyrim's reference angles (RotX, RotY, RotZ, each 0..2pi) for a row-vector rotation `m`.

    Skyrim applies v * RotZ(-z) * RotY(-y) * RotX(-x); ported from TamrielMerge's
    SkyrimRotation.Angles, which tells the quarter-turn case by the matrix element.
    """
    b = math.asin(min(max(m[2][0], -1.0), 1.0))
    if abs(m[2][0]) < 0.999999:
        a, c = math.atan2(-m[2][1], m[2][2]), math.atan2(-m[1][0], m[0][0])
    else:
        b, a, c = math.copysign(math.pi / 2, m[2][0]), 0.0, math.atan2(m[0][1], m[1][1])
    return tuple((-t) % math.tau for t in (a, b, c))


def skyrim_rotation(angles: tuple) -> tuple:
    """The row-vector matrix Skyrim builds from reference angles (the inverse of `skyrim_angles`)."""
    x, y, z = angles
    return matmul(matmul(_rot_z(-z), _rot_y(-y)), _rot_x(-x))
