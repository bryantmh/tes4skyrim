"""Made parts for a remodel: sheets, swept rails and ropes, and turned fittings, as rows of face corners.

A corner row is position (3), normal (3) and uv (2); three rows make a triangle.
"""
import numpy as np

from cage_sculpt import spline
from refine import unit


def sheet(points, uv, flip=False):
    """Corner rows of an (a, b, 3) grid of points with an (a, b, 2) grid of uvs; `flip` faces it the other way."""
    around = np.gradient(points, axis=1)
    if points.shape[1] > 3 and np.allclose(points[:, 0], points[:, -1]):
        around[:, 0] = around[:, -1] = points[:, 1] - points[:, -2]
    normal = unit(np.cross(np.gradient(points, axis=0), around))
    weak = np.linalg.norm(normal, axis=-1) < .5
    if weak.any() and not weak.all():
        normal[weak] = unit(normal[~weak].mean(0))
    rows = np.dstack([points, -normal if flip else normal, uv])
    a, b, c, d = rows[:-1, :-1], rows[1:, :-1], rows[1:, 1:], rows[:-1, 1:]
    return np.stack([a, c, b, a, d, c] if flip else [a, b, c, a, c, d], 2).reshape(-1, 8)


def moving_frames(path, up=None):
    """(side, up) unit rows along a polyline, carried without twisting."""
    way = unit(np.gradient(path, axis=0))
    above = np.array(up if up is not None else ((0, 0, 1) if abs(way[0, 2]) < .9 else (0, 1, 0)), float)
    ups = []
    for tangent in way:
        above = unit(above - tangent * (above @ tangent))
        ups.append(above)
    return np.cross(way, ups), np.array(ups)


def circle(sides):
    """A closed unit circle of `sides` + 1 (side, up) offsets."""
    turn = np.linspace(0, 2 * np.pi, sides + 1)
    return np.column_stack([np.cos(turn), np.sin(turn)])


def beam(wide, tall, bevel=.22):
    """A closed, beveled rectangle of half sizes `wide` and `tall`, as (side, up) offsets."""
    cut = bevel * min(wide, tall)
    spots = [(wide, -tall + cut), (wide, tall - cut), (wide - cut, tall), (-wide + cut, tall), (-wide, tall - cut),
             (-wide, -tall + cut), (-wide + cut, -tall), (wide - cut, -tall)]
    return np.array(spots + spots[:1], float)


def runs(points):
    """Distance along a polyline at each of its points."""
    return np.r_[0, np.cumsum(np.linalg.norm(np.diff(points, axis=0), axis=1))]


def sweep(path, radius, outline=8, tile=(1.0, 100.0), up=None, turned=False):
    """Corner rows of an outline (a side count, or closed (k,2) offsets) carried along `path`, scaled by `radius`.

    `tile` is (texture repeats around, world length of one repeat along); `turned` runs the texture's across along it.
    """
    path = np.asarray(path, float)
    shape = circle(outline) if np.isscalar(outline) else np.asarray(outline, float)
    size = np.broadcast_to(np.asarray(radius, float), len(path))[:, None, None]
    side, above = moving_frames(path, up)
    points = path[:, None] + size * (shape[None, :, :1] * side[:, None] + shape[None, :, 1:] * above[:, None])
    edge = runs(shape)
    uv = np.dstack(np.broadcast_arrays(edge[None] / edge[-1] * tile[0], (runs(path) / tile[1])[:, None]))
    uv = uv[..., ::-1] if turned else uv
    if np.isscalar(outline):
        body = [sheet(points, uv)]
    else:
        body = [sheet(points[:, i:i + 2], uv[:, i:i + 2]) for i in range(len(shape) - 1)]
    return np.concatenate([*body, cap(points[0], path[0] - path[1]), cap(points[-1], path[-1] - path[-2])])


def cap(loop, way):
    """A fan closing the end `loop` of a sweep, facing `way`; nothing when the end is a point."""
    middle, way = loop[:-1].mean(0), unit(way)
    if np.linalg.norm(loop - middle, axis=1).max() < .05:
        return np.empty((0, 8))
    tris = np.stack([np.broadcast_to(middle, loop[1:].shape), loop[:-1], loop[1:]], 1)
    if np.cross(tris[:, 1] - middle, tris[:, 2] - middle).sum(0) @ way < 0:
        tris = tris[:, ::-1]
    side = unit(loop[0] - middle)
    uv = np.stack([(tris - middle) @ side, (tris - middle) @ np.cross(way, side)], -1) / 60 + .5
    return np.dstack([tris, np.broadcast_to(way, tris.shape), uv]).reshape(-1, 8)


def lathe(center, axis, outline, sides=16, tile=(1.0, 40.0)):
    """Corner rows of a turned part: `outline` is ((distance along `axis`, radius), ...) from `center`."""
    outline, way = np.asarray(outline, float), unit(np.asarray(axis, float))
    side = unit(np.cross(way, (0, 0, 1) if abs(way[2]) < .9 else (0, 1, 0)))
    out = circle(sides) @ np.array([side, np.cross(way, side)])
    points = np.asarray(center, float) + outline[:, :1, None] * way + outline[:, 1:, None] * out[None]
    uv = np.dstack(np.broadcast_arrays(np.linspace(0, tile[0], sides + 1)[None], (runs(outline) / tile[1])[:, None]))
    return sheet(points, uv, flip=True)


def hang(start, end, sag, count=9):
    """A rope's path from `start` to `end`, sagging by `sag` in the middle."""
    t = np.linspace(0, 1, count)[:, None]
    line = np.asarray(start, float) * (1 - t) + np.asarray(end, float) * t
    line[:, 2] -= (4 * sag * t * (1 - t))[:, 0]
    return line


def resampled(line, count):
    """`count` evenly spaced points on the smooth curve through `line` (straight when it has only two)."""
    line = spline(np.asarray(line, float), steps=16)
    place = runs(line)
    even = np.linspace(0, place[-1], count)
    return np.stack([np.interp(even, place, line[:, i]) for i in range(line.shape[1])], 1)


def lay_rail(model, skin, lines, shape, least=30.0, spacing=18.0, taper=0.0):
    """Sweep `shape` ((k,2) offsets, or a round radius) along every line over `least`, ends drawn out over `taper`."""
    for line in lines:
        size = runs(line)[-1]
        if size < least:
            continue
        path = resampled(line, max(4, int(size / spacing)))
        if np.isscalar(shape):
            model.add(skin, sweep(path, shape * thinned(path, taper), 7, (.25, 220.0), turned=True))
        else:
            model.add(skin, sweep(path, thinned(path, taper), shape, (.6, 220.0), up=(0, 0, 1), turned=True))


def thinned(path, taper):
    """The size of a timber at each point of `path`: full, narrowing to a fifth over `taper` units at both ends."""
    along = runs(path)
    return np.clip(np.minimum(along, along[-1] - along) / max(taper, 1e-6), .2 if taper else 1, 1)


def lay_strokes(model, skin, shell, page, strokes, radius, sides=6):
    """Tubes along texture strokes wherever `page` draws them; one that spans split faces is laid link by link."""
    for stroke in strokes:
        lines = shell.locate(page, stroke, radius * .35)
        lines = lines or bridged(shell, page, stroke, radius * .35)
        for line in lines:
            model.add(skin, sweep(line, radius, sides, (.3, 60.0)))


def bridged(shell, page, stroke, lift):
    """One world line for a stroke painted once across faces whose UVs do not join: its links, in order."""
    found = [shell.locate(page, link, lift)[:1] for link in zip(stroke, stroke[1:])]
    spots = [spot for lines in found for line in lines for spot in line]
    return [resampled(spots[::2], len(stroke))] if len(spots) > 4 else []


def line_between(first, second, count=9):
    """A straight texture stroke with enough points to follow a bent hull."""
    return np.linspace(first, second, count)


def boss(model, skin, shell, page, spot, outline, sides=14):
    """A turned stud standing on `page` at uv `spot`."""
    stroke = np.array([spot, spot])
    for low, high in zip(shell.locate(page, stroke), shell.locate(page, stroke, 5.0)):
        model.add(skin, lathe(low[0], high[0] - low[0], outline, sides))
