"""Cuts a source model's stone faces into real blocks: every joint is where a block of stone ends, on all the faces it shows.

A model is filled with solid blocks, in the places where its source draws stones, and each of its faces shows the blocks it cuts
through. A stone on a corner therefore turns it, and one on top goes on down the side.
See: docs/commentary/assets_redguard_visual_overhaul.md#quarry
"""
from collections import defaultdict
from dataclasses import dataclass, field

import numpy as np
import shapely

from refine import crosses, unit
from scenery.ashlar import DEEP, LAP, SHADE, WIDE, Layer, inset

UP = np.array([0, 0, 1.0])
#: Faces belong to one flat side while their normals agree this well; how far inside a side its blocks are looked up.
FLAT, INSIDE = .9985, .5
#: The least area of a stone's face worth drawing.
LEAST = 1.0


@dataclass(frozen=True)
class Block:
    """A solid stone: the places p with `ways` @ p <= `ends`, and its color as a share of its skin's."""

    ways: np.ndarray
    ends: np.ndarray
    tint: tuple = (1.0, 1.0, 1.0)

    def outline(self, side):
        """What of the flat `side` lies in the block, as a polygon of the side's own two measures, or None."""
        across, over = self.ways @ side.axes.T, self.ends - self.ways @ (side.origin - side.normal * INSIDE)
        left, bottom, right, top = side.shape.bounds
        ring = np.array([(left - 9, bottom - 9), (right + 9, bottom - 9), (right + 9, top + 9), (left - 9, top + 9)])
        for way, end in zip(across, over):
            ring = clipped(ring, end - ring @ way)
            if len(ring) < 3:
                return None
        return shapely.Polygon(ring)


def clipped(ring, room):
    """The part of the convex polygon `ring` where `room`, one value a corner, is positive."""
    out = []
    for here, there, a, b in zip(ring, np.roll(ring, -1, 0), room, np.roll(room, -1)):
        if a >= 0:
            out.append(here)
        if a * b < 0:
            out.append(here + (there - here) * a / (a - b))
    return np.array(out)


def between(*limits, tint=(1.0, 1.0, 1.0)):
    """The block of a `tint` between pairs of planes: each limit is (way, low, high), either end None where it has none."""
    ways, ends = [], []
    for way, low, high in limits:
        way = np.asarray(way, float)
        for sign, end in ((-1, low), (1, high)):
            if end is not None:
                ways.append(sign * way)
                ends.append(sign * end)
    return Block(np.array(ways), np.array(ends, float), tuple(tint))


@dataclass
class Side:
    """One flat side of a model: its place, its two measures, its triangles and outline there, and the edges of that outline."""

    origin: np.ndarray
    normal: np.ndarray
    axes: np.ndarray
    corners: np.ndarray
    lift: np.ndarray
    pages: np.ndarray
    uv: np.ndarray
    shape: object
    edges: list = field(default_factory=list)

    def place(self, spots, depth):
        """The world places of (n, 2) `spots`, `depth` into the stone, on the source's own not quite flat surface."""
        weight, best = self.found(spots)
        off = (weight * self.lift[best]).sum(1)
        return self.origin + spots @ self.axes + (off - depth)[:, None] * self.normal

    def bent(self, shape, least):
        """`shape` in the parts of at least the area `least` that lie on one triangle of the source each, where they are not all level."""
        if np.ptp(self.lift) < .05:
            return shape
        parts = [shape.intersection(shapely.Polygon(tri)) for tri in self.corners] + [shape.difference(self.shape)]
        return shapely.MultiPolygon([one for part in parts for one in polygons(part, least)])

    def found(self, spots):
        """((n, 3) weights, the triangle) of the source's triangle over or nearest to each spot."""
        a, b, c = self.corners.transpose(1, 0, 2)
        whole = (b[:, 0] - a[:, 0]) * (c[:, 1] - a[:, 1]) - (b[:, 1] - a[:, 1]) * (c[:, 0] - a[:, 0])
        p = np.asarray(spots)[:, None]

        def share(m, n):
            """Twice the area of the triangles from the spots to the edges m-n."""
            return (m[:, 0] - p[..., 0]) * (n[:, 1] - p[..., 1]) - (m[:, 1] - p[..., 1]) * (n[:, 0] - p[..., 0])

        weight = np.dstack([share(b, c), share(c, a), share(a, b)]) / whole[None, :, None]
        best = weight.min(2).argmax(1)
        weight = np.clip(weight[np.arange(len(p)), best], 0, None)
        return weight / weight.sum(1, keepdims=True), best


def sides_of(shell):
    """[Side] of every connected flat part of `shell`, each knowing how sharply the next one turns away over each edge."""
    normal, met, beside = unit(crosses(shell.points, shell.faces)), shell.edge_faces(), defaultdict(set)
    for faces in met.values():
        for one in faces:
            beside[one].update(faces)
    left, owner, out = set(beside), {}, []
    while left:
        first = min(left)
        stack, part = [first], []
        left.discard(first)
        while stack:
            face = stack.pop()
            part.append(face)
            near = [other for other in beside[face] if other in left and normal[other] @ normal[first] > FLAT]
            left.difference_update(near)
            stack += near
        owner |= dict.fromkeys(part, len(out))
        out.append(flat_side(shell, np.array(part)))
    for (a, b), faces in met.items():
        for own, face in {owner[face]: face for face in faces}.items():
            others = [other for other in faces if owner[other] != own]
            if others or len(faces) == 1:
                line = shapely.LineString((shell.points[[a, b]] - out[own].origin) @ out[own].axes.T)
                out[own].edges.append((line, turned(shell, normal, face, others[0], a) if others else 0.0))
    return out


def turned(shell, normal, face, other, corner):
    """How far a joint's bottom ends before the edge to the face `other`; less than nothing at an inner corner."""
    half = np.tan(np.arccos(np.clip(normal[face] @ normal[other], -1, 1)) / 2)
    hollow = (shell.points[shell.faces[other]].mean(0) - shell.points[corner]) @ normal[face] > 0
    return float(DEEP * min(half, 1.6) * (-1 if hollow else 1))


def flat_side(shell, faces):
    """The Side made of some `faces`."""
    corners = shell.points[shell.faces[faces]]
    normal = unit(crosses(shell.points, shell.faces[faces]).sum(0))
    up = np.array((0, 1.0, 0)) if abs(normal[2]) > .8 else UP
    up = unit(up - normal * (up @ normal))
    axes, origin = np.array([np.cross(up, normal), up]), corners.reshape(-1, 3).mean(0)
    flat, lift = (corners - origin) @ axes.T, (corners - origin) @ normal
    whole = shapely.union_all([shapely.Polygon(tri).buffer(.02, join_style="mitre") for tri in flat])
    return Side(origin, normal, axes, flat, lift, shell.page[faces], shell.uv[faces], whole.buffer(-.02, join_style="mitre"))


class Quarry:
    """Draws the sides of a model with the blocks that fill it."""

    def __init__(self, model, skin_of, seed=0):
        """Draw into `model`; `skin_of(page, uv)` is the skin of a stone's face that shows a page at a place."""
        self.model, self.skin_of = model, skin_of
        self.skin, self.tint, self.layer = None, (1.0, 1.0, 1.0), Layer(lambda _: self, lambda rows: np.tile(self.tint, (len(rows), 1)), seed)

    def add(self, _, rows, tint):
        """Take a stone's rows from the layer into the model, with the skin of the face being drawn."""
        self.model.add(self.skin, rows, tint)

    def cut(self, shell, blocks):
        """Draw the sides of `shell` with the `blocks`, an earlier one going before a later one; what none of them fills stays open."""
        shown, sides, sound = defaultdict(list), sides_of(shell), defaultdict(list)
        for side in sides:
            left = side.shape
            for number, block in enumerate(blocks):
                outline = block.outline(side)
                if outline is None or not outline.intersects(left):
                    continue
                shown[number] += [(side, part) for part in polygons(shapely.intersection(left, outline, grid_size=1e-3)) if part.area > LEAST]
                left = without(left, outline)
        for number, parts in sorted(shown.items()):
            self.tint = blocks[number].tint
            look, skins, size = self.layer.look(), [self.seen(side, part) for side, part in parts], defaultdict(float)
            ways = [tuple(side.normal.round(1) + 0.0) for side, _ in parts]
            for way, skin, (_, part) in zip(ways, skins, parts):
                size[way, skin] += part.area
            for way, (side, part) in zip(ways, parts):
                self.skin = max((area, skin) for (one, skin), area in size.items() if one == way)[1]
                sound[id(side)] += [part] * self.face(side, part, look)
        self.tint = (1.0, 1.0, 1.0)
        for side in sides:
            self.skin = self.seen(side, side.shape)
            self.bed(side, sound[id(side)])

    def seen(self, side, part):
        """The skin of the source's page in the middle of a stone's face."""
        spot = part.representative_point()
        weight, at = side.found(np.array([(spot.x, spot.y)]))
        return self.skin_of(side.pages[at[0]], weight[0] @ side.uv[at[0]])

    def bed(self, side, sound):
        """The mortar of a side at the bottom of its joints, but for behind the `sound` stones, whose joints close it."""
        outer, inner = ([line.buffer(abs(shift), cap_style="flat") for line, shift in side.edges if shift * way > 0] for way in (1, -1))
        low = shapely.union_all([side.shape, *inner]).difference(shapely.union_all([*outer, *(shape.buffer(-.05) for shape in sound)]))
        tris = triangles(side.bent(low, .1))
        if len(tris):
            away = side.origin + tris[0].mean(0) @ side.axes - side.normal * 100
            self.layer.put(side.place(tris.reshape(-1, 2), DEEP).reshape(-1, 3, 3), tris[..., ::-1], np.full(tris.shape[:2], SHADE), (1.0, 0.0), away)

    def face(self, side, part, look):
        """One face of a stone, and the slopes down into the joints round it; whether it has a face that they close."""
        narrow = part.buffer(-WIDE).is_empty
        spot, whole = part.representative_point(), side.axes @ side.origin
        part = shapely.geometry.polygon.orient(part.simplify(.02))
        ring = np.array(part.exterior.coords)[:-1]
        shifts = [edge_of(side, a, b) for a, b in zip(ring, np.roll(ring, -1, 0))]
        joint = np.array([shift is None for shift in shifts])
        if narrow and joint.all():
            return False
        core = nudged(ring, np.where(joint, WIDE, 0.0), 3 * WIDE)
        face = shapely.Polygon(core, [hole.coords for hole in part.interiors])
        sound = not narrow and face.is_valid and 0 < face.area <= part.area + .1
        if not sound:
            core, face, joint = ring, part, np.zeros(len(ring), bool)
        away = side.origin + np.array([spot.x, spot.y]) @ side.axes - side.normal * 100
        tris = triangles(side.bent(face, .001))
        self.layer.put(side.place(tris.reshape(-1, 2), 0).reshape(-1, 3, 3), (tris + whole)[..., ::-1], np.ones(tris.shape[:2]), look, away)
        if not joint.any():
            return sound
        low = nudged(ring, np.array([-LAP if shift is None else shift for shift in shifts]), 2.4 * DEEP)
        after, beyond = np.roll(low, -1, 0), np.roll(core, -1, 0)
        corners = np.stack([side.place(low, DEEP), side.place(after, DEEP), side.place(beyond, 0), side.place(core, 0)], 1)
        spots = (np.stack([low, after, beyond, core], 1) + whole)[..., ::-1]
        self.layer.put(corners[joint], spots[joint], np.tile((SHADE, SHADE, 1.0, 1.0), (joint.sum(), 1)), look, away)
        return True


def polygons(shape, least=.05):
    """The polygons of any shape that are large enough to draw."""
    return [part for part in getattr(shape, "geoms", [shape]) if part.geom_type == "Polygon" and part.area > least]


def without(shape, other):
    """What a polygon or several leave outside the `other`, as polygons alone."""
    return shapely.MultiPolygon(polygons(shapely.difference(shape, shapely.MultiPolygon(polygons(other)), grid_size=1e-3)))


def triangles(shape):
    """The (n, 3, 2) triangles that fill a polygon, or several."""
    parts = getattr(shape, "geoms", [shape])
    return np.array([np.array(tri.exterior.coords)[:3] for part in parts for tri in shapely.constrained_delaunay_triangles(part).geoms])


def nudged(ring, by, most):
    """`ring` with each edge moved inward `by` its own amount, no corner by over `most`: flat ones shoot out."""
    move = inset(ring, by) - ring
    return ring + move * np.minimum(1, most / np.maximum(np.linalg.norm(move, axis=1, keepdims=True), 1e-9))


def edge_of(side, a, b):
    """How far a joint ends before the edge a-b of the `side`, or None where a-b is a joint itself."""
    middle = shapely.Point((a + b) / 2)
    distance, shift = min(((line.distance(middle), shift) for line, shift in side.edges), default=(9.0, 0.0))
    return shift if distance < .12 else None
