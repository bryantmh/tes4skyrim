"""Redguard models (.3D, .3DC, or a segment of a .ROB archive) and their UVs.

Ported from TamrielMerge's RgModel.cs (permission granted), which follows the
Redguard Preservation notes and RGUnity's RG3DFile.cs. A model is a header
("v2.6", "v2.7", "v4.0", "v5.0"), faces naming vertices with per-corner texel
coordinates, and vertices as 3 x i32 / 256; animated v2.x files carry further
frames as i16 deltas from the first.

See: docs/commentary/tes4_export_redguard.md#models
"""

import itertools
import struct
from dataclasses import dataclass, field

#: Larger than any coordinate a real model stores (i32 / 256 = 4.26 million units).
_IMPLAUSIBLE = 1_090_519_040
_MAX_COUNT = 100_000
#: First three corners closer to a line than this share of their spans give no plane.
_FLAT_RATIO = 1e-3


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
    """A model's first frame (`vertices`), its `faces`, and any later frames."""
    version: str
    vertices: list = field(default_factory=list)
    faces: list = field(default_factory=list)
    frames: list = field(default_factory=list)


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
    face_end = _read_faces(b, at + _i32(b, at + 0x3C), n_faces, v2, model)
    if face_end is None:
        return None
    vertex_offset = _vertex_offset(b, at, face_end - at, n_vertices, v2)
    if at + vertex_offset + n_vertices * 12 > len(b):
        return None
    model.vertices = [tuple(c / 256 for c in struct.unpack_from('<3i', b, at + vertex_offset + i * 12))
                      for i in range(n_vertices)]
    if any(not 0 <= i < n_vertices for f in model.faces for i in f.vertices):
        return None
    if v2:
        model.frames = _read_frames(b, at, vertex_offset, n_vertices)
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


def _vertex_offset(b: bytes, at: int, face_end: int, n_vertices: int, v2: bool) -> int:
    """Where the first frame's vertices are: the header's offset, or after the faces in animated v2.x."""
    offset = _i32(b, at + 0x30)
    n_frames, frame_table = _i32(b, at + 0x10), _i32(b, at + 0x14)
    if v2 and n_frames > 1 and frame_table > 0 and at + frame_table + 16 <= len(b):
        offset = face_end + max(0, _i32(b, at + frame_table + 8))
        if not _plausible(b, at + offset, n_vertices):
            offset = face_end
    return offset


def _plausible(b: bytes, o: int, n: int) -> bool:
    """True when the first coordinates at `o` look like vertex data."""
    if o < 0 or o + n * 12 > len(b):
        return False
    return all(abs(_i32(b, o + i * 4)) <= _IMPLAUSIBLE for i in range(min(n * 3, 30)))


def _read_frames(b: bytes, at: int, vertex_offset: int, n: int) -> list:
    """The frames after the first: i16 deltas from it, shifted, in the measured layout only."""
    n_frames, frame_table = _i32(b, at + 0x10), _i32(b, at + 0x14)
    if n_frames <= 1 or frame_table <= 0 or at + frame_table + 24 > len(b):
        return []
    table = _i32(b, at + frame_table)
    flags, reference = struct.unpack_from('<HH', b, at + frame_table + 12)
    shift = b[at + frame_table + 0x17] & 31
    if not (flags & 1 and reference == 0 and table > 0 and at + table + n_frames * 12 <= len(b)
            and _i32(b, at + table) == vertex_offset):
        return []
    base = [struct.unpack_from('<3i', b, at + vertex_offset + i * 12) for i in range(n)]
    frames = []
    for f in range(1, n_frames):
        o = at + _i32(b, at + table + f * 12)
        if o < at or o + n * 6 > len(b):
            return []
        deltas = struct.unpack_from(f'<{n * 3}h', b, o)
        frames.append([tuple((base[i][k] + (deltas[i * 3 + k] << shift)) / 256 for k in range(3))
                       for i in range(n)])
    return frames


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
