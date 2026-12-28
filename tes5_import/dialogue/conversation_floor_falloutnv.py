"""Floor markers for FO3/FNV conversations aimed at a placed object.

A scene's stand package aimed at the object itself sends an off-screen actor onto
the object; it is aimed at a marker on the authored navmesh beside it instead.

See: docs/commentary/tes5_import_dialogue.md#conversation-floor-marker
"""
import math

from ..base.text_reader import export_formid, get_float, get_formid, get_hex_bytes, get_str
from ..record_types.navm_falloutnv import parse_triangles, parse_vertices

#: The marker base both games ship.
_MARKER_EDID = 'xmarker'

#: RecordFlags of a persistent reference.
_PERSISTENT = '1024'


def _sub(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def _dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _along(a, d, t):
    return (a[0] + d[0] * t, a[1] + d[1] * t, a[2] + d[2] * t)


def _on_segment(p, a, b):
    """The point of segment a-b closest to p."""
    ab = _sub(b, a)
    length = _dot(ab, ab)
    return a if not length else _along(a, ab, min(1.0, max(0.0, _dot(_sub(p, a), ab) / length)))


def closest_on_triangle(p, a, b, c):
    """The point of triangle a-b-c closest to p."""
    ab, ac = _sub(b, a), _sub(c, a)
    ap = _sub(p, a)
    d1, d2, d00, d01, d11 = _dot(ap, ab), _dot(ap, ac), _dot(ab, ab), _dot(ab, ac), _dot(ac, ac)
    det = d00 * d11 - d01 * d01
    if det > 0:
        v, w = (d11 * d1 - d01 * d2) / det, (d00 * d2 - d01 * d1) / det
        if v >= 0 and w >= 0 and v + w <= 1:
            return _along(_along(a, ab, v), ac, w)
    return min((_on_segment(p, a, b), _on_segment(p, b, c), _on_segment(p, c, a)), key=lambda q: math.dist(p, q))


class FloorMarkers:
    """Mints one marker reference per conversation package, on the navmesh of its target's cell."""

    def __init__(self, by_type: dict, writer):
        """Index the placed references, the marker base and each cell's navmeshes."""
        self._writer = writer
        self._refs = by_type.setdefault('REFR', [])
        self._by_fid = {get_formid(r, 'FormID'): r for r in list(self._refs)}
        self._base = next((get_str(r, 'FormID') for r in by_type.get('STAT', [])
                           if get_str(r, 'EditorID').lower() == _MARKER_EDID), '')
        self._navms = {}
        for rec in by_type.get('NAVM', []):
            self._navms.setdefault(get_str(rec, 'ParentCELL').upper(), []).append(rec)
        self._meshes = {}

    def _triangles(self, cell: str) -> list:
        """Every navmesh triangle of a cell as three points, parsed once."""
        if cell not in self._meshes:
            out = []
            for rec in self._navms.get(cell, []):
                verts = parse_vertices(get_hex_bytes(rec, 'NVVX'))
                out.extend(tuple(verts[i] for i in tri) for tri in parse_triangles(get_hex_bytes(rec, 'NVTR'))[0])
            self._meshes[cell] = out
        return self._meshes[cell]

    def mint(self, pack: str, edid: str, target: int, reach: int):
        """(marker FormID, radius) for a package talking to `target` within `reach`, else None.

        The radius keeps the authored reach: a point that far from the marker is
        within `reach` of the target.
        """
        src = self._by_fid.get(target)
        tris = self._triangles(get_str(src, 'ParentCELL').upper()) if src and self._base else []
        if not tris:
            return None
        at = tuple(get_float(src, k) for k in ('PosX', 'PosY', 'PosZ'))
        floor = min((closest_on_triangle(at, *tri) for tri in tris), key=lambda q: math.dist(at, q))
        fid = self._writer.derive_formid('CONV_FLOOR_REFR', pack)
        rec = {k: v for k, v in src.items() if k == 'Signature' or k.startswith('Parent')}
        rec.update(FormID=export_formid(fid), EditorID=f'{edid}Floor', RecordFlags=_PERSISTENT,
                   NAME=self._base, PosX=repr(floor[0]), PosY=repr(floor[1]), PosZ=repr(floor[2]),
                   RotX='0.0', RotY='0.0', RotZ='0.0')
        self._refs.append(rec)
        return fid, int(math.sqrt(max(0.0, reach * reach - math.dist(at, floor) ** 2)))
