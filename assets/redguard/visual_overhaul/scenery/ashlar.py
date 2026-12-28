"""Masonry laid stone by stone: every block is cut, has its own face, and meets its neighbors in a recessed joint.

A course turns an outer corner in one stone, long on one side and short on the other, the next course the other way round.
Coping, bands and paving meet at a bend in a joint cut along it. Joints stand square to the wall and never over one another.
See: docs/commentary/assets_redguard_visual_overhaul.md#ashlar
"""
from dataclasses import dataclass
import itertools

import numpy as np
import shapely

from refine import unit

#: How deep a joint is recessed, half its width at the face, and the light left in it.
DEEP, WIDE, SHADE = 5.0, 2.2, .34
#: How far courses lap into each other inside the joint between them, so that no hairline shows there.
LAP = .6
#: Units one repeat of the stone's picture covers, and how much one stone's tone may differ from the next.
PICTURE, TONES = 176.0, (.86, 1.06)
#: The two arms of a stone that turns a corner, and the usual length of the stones between.
ARMS, LENGTH = (112.0, 62.0), 104.0
#: How far a joint may stray from an even division, how near one course's joint may come to the last one's, and tries.
STRAY, APART, TRIES = .1, 26.0, 6


# ----------------------------------------------------------------------------
# Plans
# ----------------------------------------------------------------------------

@dataclass(frozen=True)
class Cut:
    """One end of a block: where it is along the line, how that moves with depth, and what it is.

    A `joint` is recessed, a `seam` goes on in the block's other arm, a `face` is open to view.
    """

    at: float
    slope: float = 0.0
    kind: str = "joint"

    def moved(self, by):
        """The cut `by` units further along."""
        return Cut(self.at + by, self.slope, self.kind)


@dataclass(frozen=True)
class Frame:
    """Where a block is measured from: its origin, and the ways along it, into the wall and up."""

    origin: np.ndarray
    along: np.ndarray
    into: np.ndarray
    up: tuple = (0.0, 0.0, 1.0)

    def points(self, outline, cut):
        """The world places of (n, 2) `outline` points (into, up) at a cut."""
        along = cut.at + cut.slope * outline[:, 0]
        return self.origin + np.outer(along, self.along) + np.outer(outline[:, 0], self.into) + np.outer(outline[:, 1], self.up)


class Path:
    """The plan of a wall's face: its corners, with the wall on the left, without those where it goes straight on."""

    def __init__(self, corners, closed=False):
        """Measure the path through (n, 2) `corners`, which comes back to the first if `closed`."""
        corners = np.asarray(corners, float)
        before, after = corners - np.roll(corners, 1, 0), np.roll(corners, -1, 0) - corners
        bends = np.abs(before[:, 0] * after[:, 1] - before[:, 1] * after[:, 0]) > 1
        if not closed:
            bends[[0, -1]] = True
        corners = corners[bends]
        self.closed, self.corners = closed, np.vstack([corners, corners[:1]]) if closed else corners
        self.ways = unit(np.diff(self.corners, axis=0))
        self.into = np.column_stack([-self.ways[:, 1], self.ways[:, 0]])
        first, last = (self.into[-1:], self.into[:1]) if closed else (self.into[:1], self.into[-1:])
        before, after = np.vstack([first, self.into]), np.vstack([self.into, last])
        miter = before + after
        self.miter = miter / (miter * after).sum(1)[:, None]
        self.outer = before[:, 0] * after[:, 1] - before[:, 1] * after[:, 0] > 1e-6

    def behind(self, depth):
        """The same path `depth` units into the wall."""
        corners = self.corners + self.miter * depth
        return Path(corners[:-1] if self.closed else corners, self.closed)

    def corner(self, number):
        """A corner's number; a closed path ends at its first."""
        return number % (len(self.corners) - 1) if self.closed else number

    def stretches(self):
        """[(number, frame, length, slopes of both ends)] of its straight stretches."""
        for i, (way, into) in enumerate(zip(self.ways, self.into)):
            length = float(np.linalg.norm(self.corners[i + 1] - self.corners[i]))
            frame = Frame(np.append(self.corners[i], 0), np.append(way, 0), np.append(into, 0))
            yield i, frame, length, (float(self.miter[i] @ way), float(self.miter[i + 1] @ way))


def divided(low, high, length, last, rng, halves=(True, True)):
    """Where the joints between `low` and `high` fall: stones of about `length`, and half ones at the ends that take
    `halves` where that keeps the joints clear of the `last` course's."""
    best, out = -np.inf, np.array([])
    for first, final, extra in itertools.product(*[(1.0, .5)[:1 + half] for half in halves], (0, -1, 1)):
        count = max(round((high - low) / length - first - final) + 2 + extra, 1)
        shares = np.ones(count)
        shares[-1], shares[0] = final, first
        one = (high - low) / shares.sum()
        if not length * .72 < one < length * 1.4 and (count > 1 or extra or first + final < 2):
            continue
        even = low + np.cumsum(shares)[:-1] * one
        for _ in range(TRIES if len(even) else 1):
            marks = even + rng.uniform(-STRAY * one, STRAY * one, len(even))
            room = np.minimum(np.abs(marks[:, None] - last).min(1), APART) if len(last) and len(marks) else np.array([APART])
            score = 2 * room.min() + room.mean() - 3 * (first + final < 2) - 12 * abs(one / length - 1)
            if score > best:
                best, out = score, marks
    return out


def marked(long, arms, low, high, length, last, rng):
    """Where a stretch `long` units long has its joints, between the `arms` of the stones that turn its two corners; `low`
    and `high` bound what is as long at every depth."""
    if all(arms) and high - low < ARMS[1]:
        spots = long * arms[0] / sum(arms) * np.array([1.0, .9, 1.1, .8, 1.2])
        return spots[[np.minimum(np.abs(spots[:, None] - last).min(1), APART).argmax() if len(last) else 0]]
    if high - low < ARMS[1] * .7:
        return np.array([])
    return np.concatenate([[low] * bool(arms[0]), divided(low, high, length, last, rng, [not arm for arm in arms]), [high] * bool(arms[1])])


# ----------------------------------------------------------------------------
# Stones
# ----------------------------------------------------------------------------

class Layer:
    """Lays stones into models, one a cell."""

    def __init__(self, model_at, tint, seed=0):
        """`model_at(middle)` gives the model a stone at `middle` belongs to, `tint(rows)` the light at corner rows."""
        self.model_at, self.tint, self.rng = model_at, tint, np.random.default_rng(seed)

    def look(self):
        """(tone, place on the picture) of a new stone."""
        return self.rng.uniform(*TONES), self.rng.uniform(0, 1, 2)

    def put(self, corners, uv, light, look, away):
        """Add (n, 4, 3) quads or (n, 3, 3) triangles, each facing away from the place `away`."""
        tone, shift = look
        picks = ((0, 1, 2), (0, 2, 3)) if corners.shape[1] == 4 else ((0, 1, 2),)
        tris, places, lights = (np.concatenate([part[:, pick] for pick in picks]) for part in (corners, uv, light))
        normal = np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0])
        real = np.linalg.norm(normal, axis=1) > 1e-3
        tris, places, lights, normal = tris[real], places[real], lights[real], unit(normal[real])
        turned = ((tris.mean(1) - away) * normal).sum(1) < 0
        for part in (tris, places, lights):
            part[turned] = part[turned][:, ::-1]
        normal[turned] *= -1
        rows = np.column_stack([tris.reshape(-1, 3), np.repeat(normal, 3, 0), places.reshape(-1, 2) / PICTURE + shift])
        self.model_at(corners.reshape(-1, 3).mean(0)).add("stone", rows, self.tint(rows) * (tone * lights.reshape(-1))[:, None])

    def block(self, frame, outline, start, end, look=None, offset=0.0):
        """One stone between two cuts: `outline` is its profile, ((into, up), the same at the bottom of a joint) a point."""
        look = look or self.look()
        face, core = (np.array(part, float) for part in zip(*outline))
        sunk, dark = np.array([a == b for a, b in outline]), np.ones(len(face), bool)
        rings = [(face, start.moved(WIDE) if start.kind == "joint" else start, sunk), (face, end.moved(-WIDE) if end.kind == "joint" else end, sunk)]
        rings = [(core, start, dark)] * (start.kind == "joint") + rings + [(core, end, dark)] * (end.kind == "joint")
        girth = np.append(0, np.cumsum(np.linalg.norm(np.diff(face, axis=0), axis=1)))
        spots = np.array([frame.points(shape, cut) for shape, cut, _ in rings])
        places = np.array([np.column_stack([girth, cut.at + cut.slope * shape[:, 0] + offset]) for shape, cut, _ in rings])
        light = np.array([np.where(shaded, SHADE, 1.0) for *_, shaded in rings])
        quads, uv, lights = (np.stack([part[:-1, :-1], part[1:, :-1], part[1:, 1:], part[:-1, 1:]], 2).reshape(-1, 4, *part.shape[2:]) for part in (spots, places, light))
        away = frame.points(core.mean(0)[None], Cut((start.at + end.at) / 2))[0]
        self.put(quads, uv, lights, look, away)
        for cut in (start, end):
            if cut.kind == "face":
                fan = np.array([(0, i, i + 1) for i in range(1, len(face) - 1)])
                self.put(frame.points(face, cut)[fan], (face - face[0])[fan], np.ones((len(fan), 3)), look, away)

    def course(self, path, outline, last=None, number=0, length=LENGTH, turned=True):
        """One course round a path; {stretch: where its joints are}, for the next one to keep clear of as its `last`.

        With `turned` an outer corner is one stone, its longer arm by `number` on one side or the other; else every bend is a joint.
        """
        last, out, looks = last or {}, {}, [self.look() for _ in path.corners]
        depths = [point[0][0] for point in outline]
        for i, frame, long, slopes in path.stretches():
            base, corners = float(frame.origin @ frame.along), [path.corner(i), path.corner(i + 1)]
            seams = [bool(turned and path.outer[corner]) for corner in corners]
            arms = [ARMS[(number + corner + end) % 2] if seam else 0.0 for end, (corner, seam) in enumerate(zip(corners, seams))]
            low = max(arms[0], *(slopes[0] * depth for depth in depths))
            high = long + min(-arms[1], *(slopes[1] * depth for depth in depths))
            marks = marked(long, arms, low, high, length, np.array(last.get(i, ())) - base, self.rng)
            ends = [Cut((0.0, long)[end], slopes[end], "seam" if seams[end] else "joint") for end in (0, 1)]
            cuts = [ends[0], *(Cut(float(mark)) for mark in marks), ends[1]]
            for a, b in zip(cuts[:-1], cuts[1:]):
                if b.kind == "seam":
                    self.block(frame, outline, a, b, looks[corners[1]], -long)
                else:
                    self.block(frame, outline, a, b, looks[corners[0]] if a.kind == "seam" else None)
            out[i] = (marks + base).tolist()
        return out

    def monolith(self, path, outline):
        """A course of one stone, which turns every corner of the path."""
        look = self.look()
        for _, frame, long, slopes in path.stretches():
            self.block(frame, outline, Cut(0.0, slopes[0], "seam"), Cut(long, slopes[1], "seam"), look)

    def panel(self, frame, shape, edges, length=LENGTH, arris=None):
        """A flat face of the outline `shape` (along, up) in courses between the `edges`, each stone cut to the outline. No
        joint is sunk along the `arris`, the part of the outline where another face of the same stones begins."""
        last = np.array([])
        for low, high in zip(edges[:-1], edges[1:]):
            strip = shapely.intersection(shape, shapely.box(-1e5, low, 1e5, high))
            if strip.is_empty or strip.area < 1:
                continue
            left, _, right, _ = strip.bounds
            last = divided(left, right, length, last, self.rng)
            for a, b in zip([left, *last], [*last, right]):
                piece = shapely.intersection(strip, shapely.box(a, low, b, high))
                for part in getattr(piece, "geoms", [piece]):
                    if part.geom_type == "Polygon" and part.area > 20:
                        self.slab(frame, part, arris)

    def slab(self, frame, part, arris=None):
        """One stone of a panel: its face, and the sides of the joint round it, but for its edges on the `arris`."""
        ring = np.array(shapely.geometry.polygon.orient(part.simplify(.05)).exterior.coords)[:-1]
        sharp = np.array([arris is not None and arris.distance(shapely.LineString(edge).centroid) < .1 for edge in zip(ring, np.roll(ring, -1, 0))])
        core = inset(ring, np.where(sharp, 0, WIDE))
        if not (shapely.Polygon(core).is_valid and shapely.Polygon(core).area > 0):
            core = ring
        outer, look = inset(ring, np.where(sharp, 0, -4 * LAP)), self.look()

        def world(spots, depth):
            """The places of (n, 2) spots (along, up) `depth` into the wall."""
            return frame.origin + np.outer(spots[:, 0], frame.along) + depth * np.asarray(frame.into) + np.outer(spots[:, 1], frame.up)

        away = world(np.array([(part.centroid.x, part.centroid.y)]), DEEP * 20)[0]
        tris = np.array([np.array(tri.exterior.coords)[:3] for tri in shapely.constrained_delaunay_triangles(shapely.Polygon(core)).geoms])
        self.put(world(tris.reshape(-1, 2), 0).reshape(-1, 3, 3), tris[..., ::-1], np.ones(tris.shape[:2]), look, away)
        after, beyond = np.roll(outer, -1, 0), np.roll(core, -1, 0)
        spots = np.stack([world(outer, DEEP), world(after, DEEP), world(beyond, 0), world(core, 0)], 1)
        places = np.stack([outer, after, beyond, core], 1)[..., ::-1]
        if not sharp.all():
            self.put(spots[~sharp], places[~sharp], np.tile((SHADE, SHADE, 1.0, 1.0), ((~sharp).sum(), 1)), look, away)


def inset(ring, by):
    """The corners of a (n, 2) `ring`, wound counterclockwise, with each of its edges moved inward `by` its own amount."""
    ways = unit(np.roll(ring, -1, 0) - ring)
    normals = np.column_stack([-ways[:, 1], ways[:, 0]])
    level = (normals * ring).sum(1) + by
    before, under = np.roll(normals, 1, 0), np.roll(level, 1)
    turn = before[:, 0] * normals[:, 1] - before[:, 1] * normals[:, 0]
    met = np.column_stack([under * normals[:, 1] - level * before[:, 1], before[:, 0] * level - normals[:, 0] * under])
    return np.where(np.abs(turn[:, None]) > .02, met / np.where(np.abs(turn) > .02, turn, 1)[:, None], ring + normals * by[:, None])


# ----------------------------------------------------------------------------
# Profiles: ((into, up) at the face, the same at the bottom of a joint) for each point
# ----------------------------------------------------------------------------

def plain(low, high, proud=0.0):
    """The profile of a wall's stone from `low` to `high`, `proud` units before the wall."""
    sunk = DEEP - proud
    return (((sunk, low - LAP), (sunk, low - LAP)), ((-proud, low + WIDE), (sunk, low + WIDE)), ((-proud, high - WIDE), (sunk, high - WIDE)), ((sunk, high + LAP), (sunk, high + LAP)))


def band(low, high, proud, slope=8.0):
    """The profile of a projecting band, whose top sheds the rain."""
    return (((DEEP, low - LAP), (DEEP, low - LAP)), ((-proud, low), (DEEP - proud, low + DEEP)), ((-proud, high - slope), (DEEP - proud, high - slope)),
            ((DEEP, high + LAP), (DEEP, high + LAP)))


def coping(low, high, proud, deep, worn=4.0):
    """The profile of a coping stone that lies over a wall's edge, `deep` units back from its face, its arris worn."""
    return (((DEEP, low - LAP), (DEEP, low - LAP)), ((-proud, low), (DEEP - proud, low + DEEP)), ((-proud, high - worn), (DEEP - proud, high - DEEP)),
            ((worn - proud, high), (DEEP - proud, high - DEEP)), ((deep - WIDE, high), (deep - WIDE, high - DEEP)), ((deep, high - DEEP), (deep, high - DEEP)))


def paving(near, far, top):
    """The profile of a row of paving between two depths."""
    return (((near, top - DEEP), (near, top - DEEP)), ((near + WIDE, top), (near + WIDE, top - DEEP)), ((far - WIDE, top), (far - WIDE, top - DEEP)), ((far, top - DEEP), (far, top - DEEP)))
