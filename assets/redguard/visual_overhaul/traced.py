"""Leads the stones a source page draws round the edges where they break off, so that each is one block on both of its faces.

See: docs/commentary/assets_redguard_visual_overhaul.md#traced
"""
from collections import defaultdict
from dataclasses import dataclass

import numpy as np
from scipy.spatial import cKDTree
import shapely

from quarry import FLAT, LEAST, flat_side, polygons, turned, without
from refine import Shell, crosses, unit

#: Courses meet round an edge when their joints lie this near each other, in units; the least length of a stone.
MEET, TOUCH = 2.5, 4.0
#: How far a stone goes on round an upright edge at most, by turns, and down from an edge of the top.
QUOINS, DOWN = (52.0, 32.0), 24.0
#: The deepest course a stone on top replaces, and how much of a longer stone's far end, with its joint, is kept.
COURSE, FAR = 44.0, 12.0
#: How near an edge a point lies on it, in units.
NEAR = .03


@dataclass
class Part:
    """What one stone shows on one flat side: its outline, its page, its texture there, and whether it came round an edge."""

    shape: object
    page: str
    picture: object
    led: bool = False


@dataclass(frozen=True)
class Rim:
    """A side's own measures along one of its edges: the way along it, the way in from it, and where it starts."""

    way: np.ndarray
    inward: np.ndarray
    start: np.ndarray

    def measure(self, spots):
        """(n, 2) of how far along the edge and how far in from it each of the side's `spots` lies."""
        return (np.asarray(spots) - self.start) @ np.array([self.way, self.inward]).T

    def spots(self, places):
        """The side's spots of (n, 2) measures."""
        return self.start + np.asarray(places) @ np.array([self.way, self.inward])


def rim_of(side, start, along):
    """The Rim of a `side` at the world line through `start` that runs `along`."""
    way, spot = side.axes @ along, (start - side.origin) @ side.axes.T
    inward = np.array([-way[1], way[0]])
    beside = np.array(side.shape.representative_point().coords[0]) - spot
    return Rim(way, inward if inward @ beside > 0 else -inward, spot)


def alike(shell, normal, met):
    """{face: the faces next to it that go on with its flat side and its texture}."""
    beside = defaultdict(set)
    texel = {(face, point): uv for face, corners in enumerate(shell.faces) for point, uv in zip(corners, shell.uv[face])}
    for edge, faces in met.items():
        for one in faces:
            for other in faces:
                even = all(np.abs(texel[one, spot] - texel[other, spot]).max() < .02 for spot in edge)
                if one != other and even and shell.page[one] == shell.page[other] and normal[one] @ normal[other] > FLAT:
                    beside[one].add(other)
    return beside


def panels(shell):
    """([Side] of the flat parts of `shell` that one page lies on evenly, their faces, {(first, second): edges as (2, 3) points})."""
    normal, met = unit(crosses(shell.points, shell.faces)), shell.edge_faces()
    beside, left, owner, parts = alike(shell, normal, met), {face for faces in met.values() for face in faces}, {}, []
    while left:
        first = min(left)
        stack, part = [first], []
        left.discard(first)
        while stack:
            part.append(stack.pop())
            near = {other for other in beside[part[-1]] & left if normal[other] @ normal[first] > FLAT}
            left -= near
            stack += near
        owner |= dict.fromkeys(part, len(parts))
        parts.append(np.array(part))
    corners = defaultdict(list)
    for (a, b), faces in met.items():
        if len(faces) == 2 and normal[faces[0]] @ normal[faces[1]] < FLAT and turned(shell, normal, *faces, a) > 0:
            corners[tuple(sorted(owner[face] for face in faces))].append(shell.points[[a, b]])
    return [flat_side(shell, part) for part in parts], parts, corners


def curved(shell, chosen, crease):
    """Which of the `chosen` faces are part of a curve: a neighbor of their flat side turns less than `crease` degrees from it."""
    normal, out, level = unit(crosses(shell.points, shell.faces)), np.zeros(len(chosen), bool), defaultdict(set)
    for faces in shell.edge_faces().values():
        for one in faces:
            for other in faces:
                turn = normal[one] @ normal[other]
                if one != other and chosen[one] and chosen[other] and turn > np.cos(np.radians(crease)):
                    out[one] |= turn <= FLAT
                    level[one].update({other} if turn > FLAT else ())
    stack = list(np.flatnonzero(out))
    while stack:
        near = [other for other in level[stack.pop()] if not out[other]]
        out[near] = True
        stack += near
    return out


class Tracing:
    """The stones of some walls, side by side, and how they go on round the edges."""

    def __init__(self, shell, layouts):
        """Trace every stone that `layouts`, {page: (size, stones as (left, right, top, bottom) texels)}, draws on `shell`."""
        self.sides, self.faces, corners = panels(shell)
        self.parts = [traced(side, *layouts[side.pages[0]]) for side in self.sides]
        for (first, second), edges in sorted(corners.items(), key=lambda item: item[0]):
            self.turn(first, second, np.array(edges))

    def spans(self, index, rim, along):
        """[(low, high, Part)] of a side's stones that reach its `rim` in the `along` stretches, by their places along it."""
        out = []
        seam = shapely.union_all([shapely.Polygon(rim.spots([(a, -1), (b, -1), (b, 1), (a, 1)])) for a, b in along])
        for part in self.parts[index]:
            met = part.shape.intersection(seam)
            if met.area > TOUCH / 2:
                places = rim.measure(shapely.get_coordinates(met))[:, 0]
                out += [(places.min(), places.max(), part)] * int(np.ptp(places) > TOUCH)
        return sorted(out, key=lambda span: span[:2])

    def turn(self, first, second, edges):
        """Where the stones of two sides do not meet along their shared `edges`, lead those of one round.

        That is a long top over a wall, and otherwise the broader side, so a wall's stones go on into its openings.
        """
        start, way = edges[0, 0], unit(edges[0, 1] - edges[0, 0])
        along = np.sort((edges - start) @ way, axis=1)
        rims = [rim_of(self.sides[index], start, way) for index in (first, second)]
        spans = [self.spans(index, rim, along) for index, rim in zip((first, second), rims)]
        if len(spans[0]) == len(spans[1]) and all(max(abs(a[0] - b[0]), abs(a[1] - b[1])) < MEET for a, b in zip(*spans)):
            return
        flat, long = [self.sides[index].normal[2] for index in (first, second)], np.ptp(along, axis=1).sum()
        wide = [float(rim.measure(shapely.get_coordinates(self.sides[index].shape))[:, 1].max()) for index, rim in zip((first, second), rims)]
        rank = [(up > .5 and long > 2 * width, width) for up, width in zip(flat, wide)]
        over = int(rank[1] > rank[0])
        deep = [float(rims[1 - over].measure(shapely.get_coordinates(part.shape))[:, 1].max()) for *_, part in spans[1 - over]]
        course = max(deep) if deep and np.ptp(deep) < MEET and 8 < max(deep) < COURSE else None
        for count, (low, high, part) in enumerate(spans[over]):
            most = course or min(DOWN if max(np.abs(flat)) > .6 else QUOINS[count % 2], wide[1 - over] / 2)
            self.lead((first, second)[1 - over], part, rims[over], rims[1 - over], (low, high), most)

    def lead(self, index, part, near, far, span, most):
        """Show the stone `part` on the side `index` too, up to `most` in from its edge, `near` and `far` being the edge on both."""
        long = float(near.measure(shapely.get_coordinates(part.shape))[:, 1].max())
        reach = min(long, most)
        breaks = [0, reach] if long - reach < .5 else [0, max(reach - FAR, 0), reach]
        for low, high, skipped in zip(breaks[:-1], breaks[1:], (0.0, long - reach)):
            ring = [(span[0], low - (low == 0)), (span[1], low - (low == 0)), (span[1], high), (span[0], high)]
            strip = shapely.Polygon(far.spots(ring)).intersection(self.sides[index].shape)
            for old in self.parts[index]:
                old.shape = without(old.shape, strip)
            self.parts[index] += [Part(shape, part.page, mirrored(part.picture, near, far, skipped), True) for shape in polygons(strip)]


def traced(side, size, stones):
    """[Part] of the `stones` a page of `size` texels draws on one side; none where the page is drawn out to a line."""
    spread = np.abs(np.linalg.det(side.uv[:, 1:] - side.uv[:, :1]))
    corners, uv = side.corners[spread.argmax()], side.uv[spread.argmax()]
    if spread.max() < 1e-5:
        return []
    way = np.linalg.solve(np.column_stack([uv, np.ones(3)]), corners)
    back = np.linalg.solve(np.column_stack([corners, np.ones(3)]), uv)
    low, high, out, left = np.floor(side.uv.min((0, 1))).astype(int), np.ceil(side.uv.max((0, 1))).astype(int), [], side.shape

    def picture(spots):
        """The texture places of the side's spots."""
        return np.column_stack([spots, np.ones(len(spots))]) @ back

    for u in range(low[0] - 2, high[0] + 1):
        for v in range(low[1] - 2, high[1] + 1):
            for near, far, top, bottom in stones:
                ring = np.array([(near, top), (far, top), (far, bottom), (near, bottom)]) / size + (u, v)
                piece = left.intersection(shapely.Polygon(np.column_stack([ring, np.ones(4)]) @ way))
                if piece.area > LEAST:
                    left = without(left, piece)
                    out += [Part(part, str(side.pages[0]), picture) for part in polygons(piece)]
    return out


def mirrored(picture, near, far, skipped):
    """The texture of a stone led round an edge: that as far behind it, but for a `skipped` stretch."""
    return lambda spots: picture(near.spots(far.measure(spots) + (0, skipped)))


def quoined(shell, layouts, crease=40):
    """`shell` with the stones that `layouts` find broken off at an edge led round it, in place of what the next face drew there.

    Curves, which turn by less than `crease` degrees, and edges round which the stones meet stay as they are.
    """
    chosen = np.isin(shell.page, tuple(layouts))
    index = np.flatnonzero(chosen & ~curved(shell, chosen, crease))
    if not len(index):
        return shell
    tracing = Tracing(shell.pick(index), layouts)
    kept, rows = np.ones(len(shell.faces), bool), []
    for side, faces, parts in zip(tracing.sides, tracing.faces, tracing.parts):
        led = [part for part in parts if part.led and not part.shape.is_empty]
        if led:
            kept[index[faces]] = False
            rows += recut(side, shell.points[shell.faces[index[faces]]], led)
    return stitched(shell.pick(kept), *zip(*rows)) if rows else shell


def recut(side, world, led):
    """[(corners, uv, page)] of the triangles of a side, whose own lie at the `world` places, cut round the parts `led` onto it."""
    out, over = [], shapely.union_all([part.shape for part in led])
    for tri, uv, place in zip(side.corners, side.uv, world):
        whole, flat = shapely.Polygon(tri), np.linalg.solve(np.column_stack([tri, np.ones(3)]), np.column_stack([place, uv]))
        for shape, part in [(whole.difference(over), None), *((whole.intersection(part.shape), part) for part in led)]:
            for spots in filled(shape):
                at = np.column_stack([spots, np.ones(3)]) @ flat
                out.append((at[:, :3], part.picture(spots) if part else at[:, 3:], part.page if part else str(side.pages[0])))
    return out


def filled(shape):
    """The (3, 2) triangles, wound counterclockwise, that fill the polygons of a shape."""
    for part in polygons(shape):
        for tri in shapely.constrained_delaunay_triangles(part).geoms:
            yield np.array(shapely.geometry.polygon.orient(tri).exterior.coords)[:3]


def stitched(shell, corners, uvs, pages):
    """`shell` with more triangles, and with a point wherever a corner of one lies on the edge of another."""
    points, index = welded(np.concatenate([shell.points[shell.faces].reshape(-1, 3), np.reshape(corners, (-1, 3))]))
    shell = Shell(points, index.reshape(-1, 3), np.concatenate([shell.uv, np.array(uvs)]), np.concatenate([shell.page.astype("<U24"), np.array(pages, "<U24")]))
    shell = shell.pick(np.linalg.norm(crosses(shell.points, shell.faces), axis=1) > 1e-3)
    edges, faces, uv, page = shell.open_edges(), [], [], []
    opened, spots = {tuple(edge) for edge in edges}, np.unique(edges)
    for corners, texels, name in zip(shell.faces, shell.uv, shell.page):
        ring, sides = list(zip(corners, texels)), []
        for (a, first), (b, second) in zip(ring, ring[1:] + ring[:1]):
            found = between(shell.points, spots, a, b) if (min(a, b), max(a, b)) in opened else ()
            sides.append([(point, first + share * (second - first)) for point, share in found if point not in corners])
        cut = fanned(ring, sides)
        faces += [[point for point, _ in tri] for tri in cut]
        uv += [[at for _, at in tri] for tri in cut]
        page += [name] * len(cut)
    return Shell(shell.points, np.array(faces), np.array(uv), np.array(page))


def between(points, spots, a, b):
    """[(point, its share of the way)] of the `spots` on the edge from the point `a` to `b`, in their order along it."""
    way, away = points[b] - points[a], points[spots] - points[a]
    long = np.linalg.norm(way)
    share = away @ way / long ** 2
    on = (np.linalg.norm(away - share[:, None] * way, axis=1) < NEAR) & (share * long > NEAR) & ((1 - share) * long > NEAR)
    return sorted(zip(spots[on], share[on]), key=lambda found: found[1])


def fanned(ring, sides):
    """The triangles of one triangle, `ring`, that has more points on its `sides`, each a list in order round it."""
    first = next((side for side in range(3) if sides[side]), None)
    if first is None:
        return [ring]
    a, b, c = ring[first:] + ring[:first]
    more, after, last = sides[first:] + sides[:first]
    line = [a, *more, b]
    out = [[one, other, c] for one, other in zip(line[1:-2], line[2:-1])]
    return [*fanned([a, line[1], c], [[], [], last]), *out, *fanned([line[-2], b, c], [[], after, []])]


def welded(points, near=.02):
    """(the distinct ones of `points`, the index of each) with those that lie within `near` made one."""
    first = np.array([min(group) for group in cKDTree(points).query_ball_point(points, near)])
    for _ in range(3):
        first = first[first]
    used, index = np.unique(first, return_inverse=True)
    return points[used], index
