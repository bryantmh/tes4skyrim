"""The boats' rigs: the source's own masts, yards and sails made round and full, and the lines that hold them."""
import numpy as np

from parts import hang, lathe, resampled, runs, sheet, sweep
from refine import spar_ends, unit

BAND_LENGTH = 268.0


def masts(model, shell, bands=BAND_LENGTH, page="103_3"):
    """Round, tapered masts with a hoop on every painted band; returns their (foot, head) lines, tallest first.

    `bands` is the length one copy of the page covers.
    """
    out = []
    for piece in shell.on(page).pieces():
        ends, radii = spar_ends(piece)
        order = [0, 1] if radii[0] >= radii[1] else [1, 0]
        ends, thick, thin = ends[order], radii[order[0]] * .92, radii[order[1]] * .92
        size = np.linalg.norm(ends[1] - ends[0])
        path = np.linspace(ends[0], ends[1], 14)
        model.add(page, sweep(path, np.linspace(thick, thin, 14), 14, (1.0, bands)))
        way = unit(ends[1] - ends[0])
        for band in np.arange(.455, size / bands, .5):
            place = band * bands / size
            radius = thick + (thin - thick) * place
            hoop = [(-5, radius), (-4.4, radius + 2), (4.4, radius + 2), (5, radius)]
            model.add("gilt", lathe(ends[0] + way * size * place, way, hoop, 14, (2.0, 40.0)))
        knob = [(-1, thin * 1.1), (2, thin * 1.35), (5, thin * 1.35), (9, thin * .9), (12, 0)]
        model.add("gilt", lathe(ends[1], way, knob, 12))
        out.append(ends)
    return sorted(out, key=lambda line: -line[1][2])


def yards(model, shell, page="105_7"):
    """Tapered yards bound with rope; returns each one's end points and middle radius."""
    out = []
    for piece in shell.on(page).pieces():
        ends, radii = spar_ends(piece)
        size, radius = np.linalg.norm(ends[1] - ends[0]), np.mean(radii) * .88
        share = np.linspace(0, 1, 13)
        thick = radius * (1.08 - .45 * np.abs(2 * share - 1) ** 2.2)
        path = np.linspace(ends[0], ends[1], 13)
        model.add("spar", sweep(path, thick, 10, (.5, 240.0), turned=True))
        for place in (.04, .27, .5, .73, .96):
            wind(model, path[0] + (path[-1] - path[0]) * place, unit(ends[1] - ends[0]),
                 np.interp(place, share, thick), 5 if place == .5 else 3)
        out.append((ends, radius, size))
    return out


def wind(model, center, way, radius, turns, thick=1.5):
    """A few turns of rope around a spar."""
    turn = np.linspace(0, 2 * np.pi * turns, 9 * turns + 1)
    side = unit(np.cross(way, (0, 0, 1) if abs(way[2]) < .9 else (0, 1, 0)))
    out = np.cos(turn)[:, None] * side + np.sin(turn)[:, None] * np.cross(way, side)
    path = center + out * (radius + thick * .6) + way * ((turn / (2 * np.pi) - turns / 2) * thick * 1.9)[:, None]
    model.add("rope", sweep(path, thick, 5, (1.0, 12.0)))


def sail_corners(piece):
    """A flat sail's corners in order around it, starting along its longest edge."""
    middle = piece.points.mean(0)
    first, second, _ = np.linalg.svd(piece.points - middle)[2]
    spots = piece.points - middle
    ring = piece.points[np.arctan2(spots @ second, spots @ first).argsort()]
    longest = np.linalg.norm(np.roll(ring, -1, 0) - ring, axis=1).argmax()
    return np.roll(ring, -longest, 0)


def sails(model, shell, page, tile, belly=.09):
    """Every sail strip: hung from its long edge, bellied, gathered by ties and edged with rope."""
    for piece in shell.on(page).pieces():
        ring = sail_corners(piece)
        head = np.linspace(ring[0], ring[1], 25)
        corners = np.vstack([ring[0], ring[:1:-1], ring[1]])
        place = runs(corners) / runs(corners)[-1]
        share = np.linspace(0, 1, 25)
        foot = np.stack([np.interp(share, place, corners[:, i]) for i in range(3)], 1)
        deep = np.linalg.norm(foot - head, axis=1)
        way = unit(np.cross(ring[1] - ring[0], ring[2] - ring[0]))
        down = np.linspace(0, 1, 6)
        gather = 1 - .10 * np.abs(np.cos(share * np.pi * 6)) ** 3
        points = head[:, None] + (foot - head)[:, None] * (down * gather[:, None])[..., None]
        fold = belly * np.sin(down * np.pi * .85) + .035 * np.sin(share * np.pi * 12)[:, None] * down
        points = points + (deep[:, None] * fold)[..., None] * way
        uv = np.dstack(np.broadcast_arrays((share * tile[0])[:, None], down[None] * tile[1]))
        model.add(page, sheet(points, uv))
        model.add("rope", sweep(points[:, -1], 1.3, 5, (1.0, 12.0)))
        model.add("rope", sweep(head, 1.3, 5, (1.0, 12.0)))


def outermost(lines, y, side):
    """The sheer point nearest to `y` on one side of the hull."""
    spots = np.concatenate(lines)
    spots = spots[spots[:, 0] * side > 5]
    score = np.abs(spots[:, 1] - y) - .4 * np.abs(spots[:, 0])
    return spots[score.argmin()]


def shrouds(model, mast, sheer, spread, height, rungs):
    """Lines from a mast to both sides of the hull, with deadeyes at the rail and `rungs` ratlines."""
    foot, head = mast
    top = foot + (head - foot) * height
    for side in (-1, 1):
        lines = []
        for shift in spread:
            low = outermost(sheer, foot[1] + shift, side) + (side * 3, 0, 4)
            path = np.linspace(low, top + (side * 5, 0, 0), 8)
            model.add("rope", sweep(path, 1.5, 5, (1.0, 14.0)))
            way = unit(top - low)
            for lift in (3, 15):
                model.add("spar", lathe(low + way * lift, (side, 0, .2), [(-2.6, 0), (-2.6, 4), (0, 5), (2.6, 4), (2.6, 0)], 9))
            lines.append(path)
        for share in np.linspace(.12, .86, rungs):
            rung = np.array([low + (line[-1] - low) * share for line in lines for low in line[:1]])
            model.add("rope", sweep(resampled(rung, 4), .8, 4, (1.0, 14.0)))


def stays(model, pairs, sag=5.0):
    """Single ropes between point pairs."""
    for start, end in pairs:
        model.add("rope", sweep(hang(start, end, sag), 1.5, 5, (1.0, 14.0)))


def coil_on_deck(model, center, radius=13.0):
    """A flat coil of spare rope."""
    turn = np.linspace(0, 2 * np.pi * 4, 57)
    size = np.linspace(4, radius, 57)
    path = np.column_stack([size * np.cos(turn), size * np.sin(turn), 1.5 + .4 * np.sin(turn * 3)]) + center
    model.add("rope", sweep(path, 1.6, 5, (1.0, 14.0)))
