"""Redguard models (.3D, .3DC, or a segment of a .ROB archive) and their UVs.

Ported from TamrielMerge's RgModel.cs (permission granted), which follows the
Redguard Preservation notes and RGUnity's RG3DFile.cs. A model is a header
("v2.6", "v2.7", "v4.0", "v5.0"), faces naming vertices with per-corner texel
coordinates, and vertices as 3 x i32 / 256; an animated v2.x file lists its
frames in a directory, full precision or as shifted i16 deltas from a reference.

See: docs/commentary/tes4_export_redguard.md#models
"""

import itertools
import struct
from dataclasses import dataclass, field

_MAX_COUNT = 100_000
#: First three corners closer to a line than this share of their spans give no plane.
_FLAT_RATIO = 1e-3
#: The v4.0 frame encoding whose later frames are i16 deltas taken from the first; any other holds whole poses.
V4_DELTAS = 2


@dataclass
class Face:
    """One polygon: vertex indices, UVs in texels, and its look (palette color or bank image)."""
    vertices: list
    solid: bool
    color: int = 0
    bank: int = 0
    image: int = 0
    raw: list = field(default_factory=list)
    uv: list = field(default_factory=list)


@dataclass
class Model:
    """A model's first frame (`vertices`), its `faces`, any later frames, and how many faces go in one shape (0: all)."""
    version: str
    vertices: list = field(default_factory=list)
    faces: list = field(default_factory=list)
    frames: list = field(default_factory=list)
    piece: int = 0


def _i32(b: bytes, o: int) -> int:
    """A little-endian signed 32-bit integer."""
    return struct.unpack_from('<i', b, o)[0]


def load_model(b: bytes, at: int = 0):
    """The model at byte `at` of `b`, or None when the data is not one."""
    if len(b) < at + 64:
        return None
    version = b[at:at + 4].decode('ascii', 'replace')
    v2 = version in ('v2.6', 'v2.7')
    if not (v2 or version.startswith(('v4', 'v5'))):
        return None
    n_vertices, n_faces = _i32(b, at + 4), _i32(b, at + 8)
    if not (0 < n_vertices <= _MAX_COUNT and 0 < n_faces <= _MAX_COUNT):
        return None
    model = Model(version)
    if _read_faces(b, at + _i32(b, at + 0x3C), n_faces, v2, model) is None:
        return None
    animation = _animation(b, at) if v2 else None
    frames = (_v2_frames(b, at, n_vertices, animation) if animation
              else _i32_frames(b, [at + _i32(b, at + 0x30)], n_vertices) if v2 else _v4_frames(b, at, n_vertices))
    if not frames or any(not 0 <= i < n_vertices for f in model.faces for i in f.vertices):
        return None
    model.vertices, *model.frames = [[tuple(c / 256 for c in v) for v in frame] for frame in frames]
    for face in model.faces:
        face_uv(model, face)
    return model


def _read_faces(b: bytes, p: int, n_faces: int, v2: bool, model: Model):
    """Append every face to `model`; the byte after the face data, or None when truncated."""
    for _ in range(n_faces):
        if p + 8 > len(b):
            return None
        count = b[p]
        tex = struct.unpack_from('<H' if v2 else '<I', b, p + 2)[0]
        p += 8 if v2 else 10
        if p + count * 8 > len(b):
            return None
        corners = [struct.unpack_from('<Ihh', b, p + k * 8) for k in range(count)]
        p += count * 8
        face = _face_look(tex, v2)
        face.vertices = [c[0] // 12 if v2 else c[0] for c in corners]
        face.raw = [(c[1] / 16, c[2] / 16) for c in corners]
        model.faces.append(face)
    return p


def _face_look(tex: int, v2: bool) -> Face:
    """A face's palette color or texture bank and image, from its texture field."""
    if v2:
        bank = tex >> 7
        if bank < 2:
            return Face([], True, color=tex & 0xFF)
        return Face([], False, bank=bank, image=tex & 0x7F)
    if tex >> 20 == 0x0FFF:
        return Face([], True, color=(tex >> 8) & 0xFF)
    tmp = ((tex >> 8) - 4_000_000) & 0xFFFFFFFF
    ones = tmp // 250 % 40
    tens = (tmp - ones * 250) // 1000 % 100
    hundreds = (tmp - ones * 250 - tens * 1000) // 4000
    low = tex & 0xFF
    return Face([], False, bank=ones + tens + hundreds, image=low % 10 + low // 40 * 10)


@dataclass
class _Animation:
    """A v2.x animation header: frame count, directory, encoding, reference frame and delta shift."""
    frames: int
    table: int
    compressed: bool
    reference: int
    shift: int


def _animation(b: bytes, at: int):
    """How a multi-frame v2.x model finds its frames; None for a single-frame model.

    0x14 points at a software animation header when the variant marker at 0x2C is 1 (.3DC), else
    straight at 16-byte full-precision frame records.
    """
    n_frames, header = _i32(b, at + 0x10), _i32(b, at + 0x14)
    if n_frames <= 1 or header <= 0 or at + header + 24 > len(b):
        return None
    if _i32(b, at + 0x2C) != 1:
        return _Animation(n_frames, header, False, 0, 0)
    flags, reference = struct.unpack_from('<HH', b, at + header + 12)
    return _Animation(n_frames, _i32(b, at + header), bool(flags & 1), reference, b[at + header + 0x17] & 31)


def _i32_frames(b: bytes, offsets: list, n: int):
    """Full-precision frames (n x 3 i32) at each absolute offset; None when one runs out of the data."""
    if any(o < 0 or o + n * 12 > len(b) for o in offsets):
        return None
    return [list(struct.iter_unpack('<3i', b[o:o + n * 12])) for o in offsets]


def _wrap(value: int) -> int:
    """`value` as the engine's wrapping signed 32-bit sum."""
    return (value + 0x80000000) % 0x100000000 - 0x80000000


def _v2_frames(b: bytes, at: int, n: int, anim: _Animation):
    """Every frame of an animated v2.x model, from its directory; None when the directory is out of the data.

    Compressed: the reference frame is full precision, every other frame i16 deltas from it, shifted.
    """
    size = 12 if anim.compressed else 16
    if anim.table <= 0 or at + anim.table + anim.frames * size > len(b):
        return None
    offsets = [at + _i32(b, at + anim.table + f * size) for f in range(anim.frames)]
    if not anim.compressed:
        return _i32_frames(b, offsets, n)
    if anim.reference >= anim.frames:
        return None
    base = _i32_frames(b, [offsets[anim.reference]], n)
    if base is None or any(o < 0 or o + n * 6 > len(b) for o in offsets):
        return None
    frames = []
    for f, o in enumerate(offsets):
        deltas = struct.unpack_from(f'<{n * 3}h', b, o)
        frames.append(base[0] if f == anim.reference else
                      [tuple(_wrap(base[0][i][k] + (deltas[i * 3 + k] << anim.shift)) for k in range(3))
                       for i in range(n)])
    return frames


def _v4_frames(b: bytes, at: int, n: int):
    """Every frame of a v4.0/v5.0 model, from 16-byte records (vertices, normals, 0, encoding); None when out of the data.

    See: docs/commentary/tes4_export_redguard.md#v4-frames
    """
    count, table = _i32(b, at + 0x10), at + _i32(b, at + 0x14)
    if count <= 1:
        return _i32_frames(b, [at + _i32(b, at + 0x30)], n)
    if table <= at or table + count * 16 > len(b):
        return None
    offsets = [at + _i32(b, table + f * 16) for f in range(count)]
    if _i32(b, table + 12) & 0xF != V4_DELTAS:
        return _i32_frames(b, offsets, n)
    base = _i32_frames(b, offsets[:1], n)
    if base is None or any(o < 0 or o + n * 6 > len(b) for o in offsets):
        return None
    return base + [[_sub(v, d) for v, d in zip(base[0], struct.iter_unpack('<3h', b[o:o + n * 6]))] for o in offsets[1:]]


def _sub(a, b):
    """a - b for 3-vectors."""
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def _dot(a, b):
    """The dot product of two 3-vectors."""
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _add2(a, b):
    """a + b for 2-vectors."""
    return (a[0] + b[0], a[1] + b[1])


def _affine(e1, e2, uv0, uv1, uv2, q):
    """The UV at offset `q` in the plane where e1 leads to uv1 and e2 to uv2 from uv0."""
    d11, d12, d22 = _dot(e1, e1), _dot(e1, e2), _dot(e2, e2)
    det = d11 * d22 - d12 * d12
    q1, q2 = _dot(q, e1), _dot(q, e2)
    a, c = (q1 * d22 - q2 * d12) / det, (q2 * d11 - q1 * d12) / det
    return (uv0[0] + a * (uv1[0] - uv0[0]) + c * (uv2[0] - uv0[0]),
            uv0[1] + a * (uv1[1] - uv0[1]) + c * (uv2[1] - uv0[1]))


def _flat(e1, e2, scale: float) -> bool:
    """True when two edges are too close to a line to span a plane."""
    d11, d12, d22 = _dot(e1, e1), _dot(e1, e2), _dot(e2, e2)
    return abs(d11 * d22 - d12 * d12) < scale * max(1.0, d11 * d22)


def face_uv(model: Model, face: Face):
    """Set `face.uv` (texels) as Redguard's renderer maps it.

    The first three stored values are a running delta; later corners follow the
    affine plane of the first three. When those three lie in a line, the plane
    comes from the first corner, the farther of the next two and the fourth,
    whose stored value is absolute.
    """
    n = len(face.vertices)
    raw = face.raw
    if n < 3:
        face.uv = list(raw)
        return
    uv = [(0.0, 0.0)] * n
    uv[0] = raw[0]
    uv[1] = _add2(uv[0], raw[1])
    uv[2] = _add2(uv[1], raw[2])
    face.uv = uv
    if n == 3:
        return
    pts = [model.vertices[i] for i in face.vertices]
    e1, e2 = _sub(pts[1], pts[0]), _sub(pts[2], pts[0])
    if _flat(e1, e2, _FLAT_RATIO) and _uv_from_fourth(pts, uv, raw):
        return
    for i in range(3, n):
        if _flat(e1, e2, _FLAT_RATIO / 10):
            uv[i] = raw[3] if i == 3 else _add2(uv[i - 1], raw[i])
        else:
            uv[i] = _affine(e1, e2, uv[0], uv[1], uv[2], _sub(pts[i], pts[0]))


def map_like(model: Model, copy) -> bool:
    """Give `model` the texture coordinates of `copy`, a model with the same faces in the same order; False for any other."""
    if copy is None or [f.vertices for f in copy.faces] != [f.vertices for f in model.faces]:
        return False
    for face, other in zip(model.faces, copy.faces):
        face.raw = list(other.raw)
        face_uv(model, face)
    return True


def _uv_from_fourth(pts: list, uv: list, raw: list) -> bool:
    """Map a face whose first three corners are in a line from corners 0, mid and 3; False if those are too."""
    span1, span2 = _sub(pts[1], pts[0]), _sub(pts[2], pts[0])
    mid = 1 if _dot(span1, span1) >= _dot(span2, span2) else 2
    f1, f2 = _sub(pts[mid], pts[0]), _sub(pts[3], pts[0])
    if _flat(f1, f2, _FLAT_RATIO):
        return False
    uv[3] = raw[3]
    for i in range(1, len(pts)):
        if i not in (mid, 3):
            uv[i] = _affine(f1, f2, uv[0], uv[mid], uv[3], _sub(pts[i], pts[0]))
    return True


def _stretch(model: Model, face: Face, uv0, uv1, uv2) -> float:
    """Texture stretch over the first three corners: most over least stretched direction (0: degenerate)."""
    p = [model.vertices[i] for i in face.vertices[:3]]
    e1, e2 = _sub(p[1], p[0]), _sub(p[2], p[0])
    cross = (e1[1] * e2[2] - e1[2] * e2[1], e1[2] * e2[0] - e1[0] * e2[2], e1[0] * e2[1] - e1[1] * e2[0])
    x1 = _dot(e1, e1) ** 0.5
    if _dot(cross, cross) ** 0.5 < 1e-3 or x1 == 0:
        return 0.0
    x2 = _dot(e2, e1) / x1
    y2 = max(0.0, _dot(e2, e2) - x2 * x2) ** 0.5
    if y2 < 1e-4:
        return 0.0
    d1, d2 = (uv1[0] - uv0[0], uv1[1] - uv0[1]), (uv2[0] - uv0[0], uv2[1] - uv0[1])
    a11, a21 = d1[0] / x1, d1[1] / x1
    a12, a22 = (d2[0] - a11 * x2) / y2, (d2[1] - a21 * x2) / y2
    t = a11 * a11 + a12 * a12 + a21 * a21 + a22 * a22
    det = abs(a11 * a22 - a12 * a21)
    s1 = ((t + max(0.0, t * t - 4 * det * det) ** 0.5) / 2) ** 0.5
    return float('inf') if det < 1e-9 else s1 * s1 / det


def _moves(d: float, size: int) -> list:
    """Whole-texture shifts worth trying for a corner `d` texels from the first."""
    k = round(d / size)
    return [0] + ([] if k == 0 else [-j * size for j in (k - 1, k, k + 1) if j != 0])


def unwrap(model: Model, face: Face, width: int, height: int) -> bool:
    """Bring corners stored whole textures away back next to the first; True when a face changed.

    A face stretched over 4 to 1 across its first three corners whose second and
    third corners, moved by whole textures, come to 2 to 1 or better takes the move.
    """
    if face.solid or len(face.vertices) < 3 or len(face.raw) < 3 or width <= 0 or height <= 0:
        return False
    uv0 = face.raw[0]
    uv1 = _add2(uv0, face.raw[1])
    uv2 = _add2(uv1, face.raw[2])
    best, best1, best2, best_moved = _stretch(model, face, uv0, uv1, uv2), uv1, uv2, 0.0
    if best <= 4:
        return False
    shifts = itertools.product(_moves(uv1[0] - uv0[0], width), _moves(uv1[1] - uv0[1], height),
                               _moves(uv2[0] - uv0[0], width), _moves(uv2[1] - uv0[1], height))
    for u1, v1, u2, v2 in shifts:
        if u1 == v1 == u2 == v2 == 0:
            continue
        c1, c2 = (uv1[0] + u1, uv1[1] + v1), (uv2[0] + u2, uv2[1] + v2)
        s = _stretch(model, face, uv0, c1, c2)
        moved = abs(u1) + abs(v1) + abs(u2) + abs(v2)
        if s > 0 and (s < best - 1e-3 or (abs(s - best) <= 1e-3 and moved < best_moved)):
            best, best1, best2, best_moved = s, c1, c2, moved
    if best > 2:
        return False
    face.raw[1] = (best1[0] - uv0[0], best1[1] - uv0[1])
    face.raw[2] = (best2[0] - best1[0], best2[1] - best1[1])
    face_uv(model, face)
    return True
