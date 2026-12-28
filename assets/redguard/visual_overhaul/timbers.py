"""Turn the square timbers a source model is framed with into hewn beams: found by their long faces, bent ones kept whole.

See: docs/commentary/assets_redguard_visual_overhaul.md#timbers
"""
from collections import defaultdict

import numpy as np

from joinery import loft, shaped
from openings import parts_of, rectangle
from parts import beam
from refine import crosses, unit

#: How far two parts of one bent timber may turn from each other, as the cosine of the angle.
BEND = .8


def face_ways(shell):
    """The direction each triangle's timber runs: along its second longest edge, the longest being the quad's diagonal."""
    corners = shell.points[shell.faces]
    edges = np.roll(corners, -1, 1) - corners
    second = np.linalg.norm(edges, axis=2).argsort(1)[:, 1]
    return unit(edges[np.arange(len(edges)), second])


def long_groups(shell, even=.995):
    """The shells of faces joined along edges that run the way their timber does; lower `even` for tapered timbers."""
    ways, looks = face_ways(shell), unit(crosses(shell.points, shell.faces))
    owners = defaultdict(list)
    for number, face in enumerate(shell.faces):
        for a, b in zip(face, np.roll(face, -1)):
            owners[min(a, b), max(a, b)].append(number)
    root = np.arange(len(shell.faces))
    for (a, b), faces in owners.items():
        edge = unit(shell.points[b] - shell.points[a])
        for i, first in enumerate(faces):
            for other in faces[i + 1:]:
                along = min(abs(edge @ ways[first]), abs(edge @ ways[other])) > even
                if along or min(abs(ways[first] @ ways[other]), looks[first] @ looks[other] + .003) > .998:
                    root[root == root[other]] = root[first]
    return [shell.pick(root == one) for one in np.unique(root)]


def section(piece):
    """The two end rings ((2,4,3) corners) of a straight timber from what faces of it there are, or None for a lone cap."""
    ways, looks = face_ways(piece), unit(crosses(piece.points, piece.faces))
    way = unit((ways * np.sign(ways @ ways[0])[:, None]).sum(0))
    side = looks[np.abs(looks @ way).argmin()]
    side = unit(side - way * (side @ way))
    above = np.cross(way, side)
    place, middle = (piece.points - piece.points.mean(0)) @ way, piece.points.mean(0)
    rings = []
    for end in (place < 0, place >= 0):
        flat = (piece.points[end] - middle) @ np.column_stack([side, above, way])
        low, high = flat.min(0), flat.max(0)
        ring = np.array([(low[0], low[1]), (high[0], low[1]), (high[0], high[1]), (low[0], high[1])])
        apart = np.linalg.norm(ring[:, None] - flat[None, :, :2], axis=2)
        outer = np.where(apart <= apart.min(1)[:, None] + .2 * (high - low)[:2].min(), flat[:, 2], np.inf if len(rings) == 0 else -np.inf)
        ends = outer.min(1) if len(rings) == 0 else outer.max(1)
        rings.append(middle + ring[:, :1] * side + ring[:, 1:] * above + ends[:, None] * way)
    rings = np.array(rings)
    sides = np.linalg.norm(np.roll(rings, -1, 1) - rings, axis=2)
    if (sides.min(1) < .3 * sides.min(1).max()).any():
        good = sides.min(1).argmax()
        rings[1 - good] = rings[good] + way * ((rings[1 - good] - rings[good]) @ way)[[0, 1, 2, 3]].mean()
    wide = np.linalg.norm(rings[:, 1] - rings[:, 0], axis=1).min(), np.linalg.norm(rings[:, 2] - rings[:, 1], axis=1).min()
    return rings if min(wide) > 2 and np.linalg.norm(rings[1].mean(0) - rings[0].mean(0)) > .5 * max(wide) else None


def matched(ring, other):
    """`other` with its corners in the order that lies nearest to `ring`'s."""
    orders = [np.roll(turned, shift, 0) for turned in (other, other[::-1]) for shift in range(4)]
    around = ring - ring.mean(0)
    return min(orders, key=lambda one: np.linalg.norm(one - one.mean(0) - around))


def spars(shell, near=50.0, even=.995):
    """Every timber of `shell` as its corner rings ((n,4,3)) from end to end; parts that meet end to end are one."""
    left, out = [ring for ring in map(section, long_groups(shell, even)) if ring is not None], []
    while left:
        whole, grown = left.pop(0), True
        while grown:
            grown = False
            for number, other in enumerate(left):
                joined = spliced(whole, other, near)
                if joined is not None:
                    whole, grown = joined, bool(left.pop(number) is not None)
                    break
        out.append(let_in(shell, whole))
    return out


def let_in(shell, rings, share=.5):
    """The timber `rings` run on into what it is framed to by `share` of its thickness, at each end the source leaves open."""
    looks, spots = unit(crosses(shell.points, shell.faces)), shell.points[shell.faces]
    thick, rings = np.linalg.norm(rings[0] - np.roll(rings[0], -1, 0), axis=1).min(), rings.copy()
    for end, after in ((0, 1), (-1, -2)):
        way, middle = unit(rings[end].mean(0) - rings[after].mean(0)), rings[end].mean(0)
        near = np.linalg.norm(spots - middle, axis=2).max(1) < thick
        if not (near & (looks @ way > .6)).any():
            rings[end] += way * share * thick
    return rings


def spliced(whole, other, near):
    """The timber `whole` with `other` added at the end it carries on from, or None."""
    for one in (whole, whole[::-1]):
        for two in (other, other[::-1]):
            here, there = unit(one[-1].mean(0) - one[-2].mean(0)), unit(two[1].mean(0) - two[0].mean(0))
            between = two[0].mean(0) - one[-1].mean(0)
            apart = np.linalg.norm(between)
            if here @ there > BEND and (apart < 6 or apart < near and min(between @ here, between @ there) > .96 * apart):
                return np.concatenate([one, [matched(one[-1], two[1])]])
    return None


def hewn(rings, seed=0, bevel=2.0, worn=.5, longest=70.0, tile=150.0):
    """A hewn timber through the corner `rings`: its arrises chamfered, its faces wandering by up to `worn` units."""
    rng, loops = np.random.default_rng(seed), []
    size = np.linalg.norm(rings[0][1] - rings[0][0]), np.linalg.norm(rings[0][2] - rings[0][1])
    bevel = min(bevel, .2 * min(size))
    share = beam(1, 1, bevel / min(size) * 2)[:-1]
    stations = [(0.0, 1 - bevel / min(size) * 1.2)]
    places = np.r_[0, np.cumsum(np.linalg.norm(np.diff(rings.mean(1), axis=0), axis=1))]
    for start, end in zip(places, places[1:]):
        stations += [(at, 1.0) for at in np.linspace(start, end, int(np.ceil((end - start) / longest)) + 1)[:-1]]
    stations[1] = (bevel, 1.0)
    stations += [(places[-1] - bevel, 1.0), (places[-1], stations[0][1])]
    for at, wide in stations:
        ring = np.array([[np.interp(at, places, rings[:, i, axis]) for axis in range(3)] for i in range(4)])
        middle, across, up = ring.mean(0), (ring[1] + ring[2] - ring[0] - ring[3]) / 4, (ring[2] + ring[3] - ring[0] - ring[1]) / 4
        outline = (share * wide + rng.uniform(-worn, worn, 2) / np.array(size) + rng.uniform(-worn, worn, (8, 2)) * .5 / np.array(size))
        loops.append(middle + outline[:, :1] * across + outline[:, 1:] * up)
    return loft(loops, seed, tile=tile)


def framed(model, skin, shell, even=.995, **how):
    """Lay every timber of `shell` as a hewn beam."""
    for rings in spars(shell, even=even):
        model.lay(skin, hewn, rings, **how)


def rimmed(model, skin, shape, low, high, thick=14.0, **how):
    """Joists standing from `low` to `high` along every side of the (x, y) polygon `shape`, inside it."""
    for ring in parts_of(shape):
        way = unit(np.roll(ring, -1, 0) - ring)
        inward = np.column_stack([-way[:, 1], way[:, 0]]) * np.sign((ring[:, 0] * np.roll(ring[:, 1], -1) - ring[:, 1] * np.roll(ring[:, 0], -1)).sum())
        for a, b, by in zip(ring, np.roll(ring, -1, 0), inward * thick):
            if np.linalg.norm(b - a) > 2 * thick:
                model.lay(skin, hewn, np.array([[(*one, low), (*(one + by), low), (*(one + by), high), (*one, high)] for one in (a, b)]), **how)


def decked(model, skin, shape, low, high, wide=24.0, along=0, long=220.0, seed=0, **how):
    """A floor of planks about `wide` across, laid along the axis `along` and cut to the (x, y) polygon `shape`, butted every `long`."""
    rng = np.random.default_rng(seed)
    first, last = np.reshape(shape.bounds, (2, 2))
    edges = np.linspace(first[1 - along], last[1 - along], max(2, round((last - first)[1 - along] / wide) + 1))
    edges[1:-1] += rng.uniform(-.12, .12, len(edges) - 2) * wide
    for left, right in zip(edges, edges[1:]):
        cuts = np.arange(first[along] - rng.uniform(.2, .8) * long, last[along] + long, long)
        for start, end in zip(cuts, cuts[1:]):
            low_corner, high_corner = [start + .6, left + .5], [end - .6, right - .5]
            place = rectangle(*(low_corner + high_corner if not along else low_corner[::-1] + high_corner[::-1]))
            for ring in parts_of(shape.intersection(place)):
                model.lay(skin, shaped, ring, low + rng.uniform(0, .8), high - rng.uniform(0, 1.2), 2, bevel=.9, upright=bool(along), **how)
