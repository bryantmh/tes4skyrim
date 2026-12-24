"""Joiner's, cooper's and smith's parts: boards, staves, hoops, straps, rivets and turned work, as face-corner rows.

Small furniture and vessels are built from these on the source's own measures, the way they would be made. A texture
repeats every TILE units and its grain runs across it (u), so every part is as sharp as every other.
See: docs/commentary/assets_redguard_visual_overhaul.md#joinery
"""
import numpy as np
from scipy.ndimage import gaussian_filter

from parts import beam, lathe, runs, sheet, sweep
from refine import Shell, unit
from remodel import Model
from scans import aged, cut, leveled
from skins import Skin, grime, noise

#: World units one repeat of a material's texture covers.
TILE = 72.0


def material(stuff, paint, seed=0, size=1024, dirt=.15):
    """A page of one scanned material in the color `paint` (0..255), repeating both ways."""
    tone, relief = cut(stuff, (size, size), seed, tiling=True)
    paint = np.array(paint, float) / 255
    skin = Skin(aged(paint * tone, relief, seed), relief, np.full((size, size), stuff.gloss, np.float32))
    return leveled(grime(skin, dirt, seed + 9), paint)


def patchy(stuff, paint, patches, seed=0, size=1024, dirt=.15, cells=(5, 5), edge=.32):
    """A `material` with stains grown over it: `patches` are (color 0..255, share of the page covered, how solid);
    `edge` is how gradually a stain fades out."""
    skin = material(stuff, paint, seed, size, dirt)
    tone = skin.color.mean(-1, keepdims=True) / skin.color.mean()
    low = np.clip((gaussian_filter(skin.height, 6, mode="wrap") - skin.height) / 4, -.5, .5)
    for number, (color, share, solid) in enumerate(patches):
        cloud = noise((size, size), cells, 6, seed + 40 + number, .62) + .35 * low
        start = np.quantile(cloud, 1 - share)
        cover = np.clip((cloud - start) / edge + .5, 0, 1)[..., None] * solid
        skin.color = skin.color * (1 - cover) + np.array(color, float) / 255 * tone ** .8 * cover
        skin.height = skin.height - .6 * cover[..., 0]
    return skin


class Joiner(Model):
    """A model put together of boards, each with its own cut of the wood and its own shade."""

    def __init__(self, seed=0, vary=.09):
        """Start with nothing; `vary` is how far one board's shade may be from another's."""
        super().__init__()
        self.rng, self.vary, self.count = np.random.default_rng(seed), vary, 100 * seed

    def lay(self, skin, build, *places, tint=1.0, seen=None, **how):
        """Add the part `build(*places, **how)` in its own shade, without the faces looking away from the way `seen`."""
        self.count += 1
        rows = build(*places, seed=self.count, **how)
        if seen is not None:
            rows = rows.reshape(-1, 3, 8)
            rows = rows[(rows[:, :, 3:6].mean(1) @ np.asarray(seen, float)) > -.3].reshape(-1, 8)
        self.add(skin, rows, tint * (1 + self.rng.uniform(-self.vary, self.vary)))

    def box(self, skin, low, high, grain=0, **how):
        """A board filling a box."""
        self.lay(skin, box, low, high, grain, **how)

    def board(self, skin, start, end, wide, thick, **how):
        """A board from `start` to `end`."""
        self.lay(skin, board, start, end, wide, thick, **how)

    def rivets(self, skin, spots, way, radius=1.0, tint=1.0):
        """Nail or rivet heads at `spots`."""
        for spot in spots:
            self.add(skin, rivet(spot, way, radius), tint * (1 + self.rng.uniform(-.12, .12)))

    def chain(self, skin, start, end, thick, reach, wide):
        """Forged links from `start` to `end`, each `reach` by `wide` in half size and turned across the last."""
        start, end = np.asarray(start, float), np.asarray(end, float)
        way, long = unit(end - start), np.linalg.norm(end - start)
        across, turn = unit(np.cross(way, (0, 1, 0) if abs(way[1]) < .9 else (1, 0, 0))), np.linspace(0, 2 * np.pi, 11)
        for number, at in enumerate(np.linspace(reach, long - reach, max(2, round((long - 2 * reach) / (2 * reach - 2.6 * thick)) + 1))):
            side = across if number % 2 else np.cross(way, across)
            bend = np.sign(np.sin(turn)) * np.abs(np.sin(turn)) ** .7
            loop = start + way * (at + reach * np.cos(turn))[:, None] + side * (wide * bend)[:, None]
            self.add(skin, sweep(loop, thick, 6, (.2, 40.0)), 1 + self.rng.uniform(-.1, .1))


def loft(loops, seed=0, turned=False, caps=(True, True), crease=48.0, tile=TILE):
    """Corner rows of a body through `loops` ((m,k,3) points, each loop open), closed around and at its ends.

    The grain runs from loop to loop, or around them if `turned`; `seed` picks where in the texture the part lies.
    """
    loops = np.asarray(loops, float)
    count, sides = loops.shape[:2]
    shut = np.concatenate([loops, loops[:, :1]], 1)
    around = np.linalg.norm(np.diff(shut, axis=1), axis=2).max(0)
    along = np.linalg.norm(np.diff(loops, axis=0), axis=2).max(1)
    v, u = np.r_[0, np.cumsum(around)] / tile, np.r_[0, np.cumsum(along)] / tile
    index = np.arange(count * sides).reshape(count, sides)
    faces, uvs = [], []
    for i in range(count - 1):
        for j in range(sides):
            ahead = (j + 1) % sides
            a, b, c, d = index[i, j], index[i + 1, j], index[i + 1, ahead], index[i, ahead]
            pa, pb, pc, pd = (u[i], v[j]), (u[i + 1], v[j]), (u[i + 1], v[j + 1]), (u[i], v[j + 1])
            faces += [(a, b, c), (a, c, d)]
            uvs += [(pa, pb, pc), (pa, pc, pd)]
    points = loops.reshape(-1, 3)
    for wanted, loop, order in ((caps[0], index[0], 1), (caps[1], index[-1], -1)):
        if wanted:
            flat = _flattened(points[loop]) / tile
            for corners in ears(flat):
                pick = corners[::order]
                faces.append(loop[pick])
                uvs.append(flat[pick])
    uv = np.array(uvs, float)
    uv = uv[..., ::-1] if turned else uv
    uv = uv + np.random.default_rng(seed).random(2)
    shell = _outward(Shell(points, np.array(faces), uv, np.full(len(faces), "")))
    return shell.rows(crease)


def ears(loop):
    """The triangles filling a flat outline ((k,2) places in order), hollows and all, each in the outline's own order."""
    left, out = list(range(len(loop))), []
    x, y = loop.T
    way = np.sign(np.dot(x, np.roll(y, -1)) - np.dot(y, np.roll(x, -1)))

    def area(a, b, c):
        """How far c lies inside the line from a to b."""
        return way * np.linalg.det(np.array([loop[b] - loop[a], loop[c] - loop[a]]))

    while len(left) > 3:
        for i, tip in enumerate(left):
            before, after = left[i - 1], left[(i + 1) % len(left)]
            others = [p for p in left if p not in (before, tip, after)]
            if area(before, tip, after) > 0 and not any(
                    min(area(before, tip, p), area(tip, after, p), area(after, before, p)) >= 0 for p in others):
                break
        out.append([before, tip, after])
        left.pop(i)
    return np.array([*out, left])


def _flattened(loop):
    """The points of a flat loop as (n,2) places in its own plane."""
    middle = loop.mean(0)
    _, _, ways = np.linalg.svd(loop - middle)
    return (loop - middle) @ ways[:2].T


def _outward(shell):
    """`shell` with its faces turned outward: its signed volume made positive."""
    a, b, c = shell.points[shell.faces].transpose(1, 0, 2)
    if np.einsum("ij,ij->i", a - shell.points.mean(0), np.cross(b - shell.points.mean(0), c - shell.points.mean(0))).sum() > 0:
        return shell
    return Shell(shell.points, shell.faces[:, ::-1], shell.uv[:, ::-1], shell.page)


def board(start, end, wide, thick, up=(0, 0, 1), bevel=.7, seed=0, taper=1.0, worn=.25, stations=0, tile=TILE):
    """A beveled board or post from `start` to `end`, `wide` across and `thick` along `up`, `taper` times as large at its
    end; its edges wander by up to `worn`, at `stations` places along it."""
    start, end = np.asarray(start, float), np.asarray(end, float)
    way = unit(end - start)
    side = unit(np.cross(way, up))
    above = np.cross(side, way)
    long, rng = np.linalg.norm(end - start), np.random.default_rng(seed)
    bevel = min(bevel, .3 * wide, .3 * thick, .3 * long)
    places = np.r_[0, bevel, np.linspace(0, long, stations + 2)[1:-1], long - bevel, long]
    outline, loops = beam(wide / 2, thick / 2, bevel / min(wide, thick) * 2)[:-1], []
    small = outline * (1 - 2 * bevel / np.array([wide, thick]))
    for i, place in enumerate(places):
        size = 1 + (taper - 1) * place / long
        ring = (small if i in (0, len(places) - 1) else outline) * size + rng.uniform(-worn, worn, (8, 2)) * bevel
        loops.append(start + way * place + ring[:, :1] * side + ring[:, 1:] * above)
    return loft(loops, seed, tile=tile)


def box(low, high, grain=0, **how):
    """A board filling the box `low` to `high`, its grain along the axis `grain`."""
    low, high = np.asarray(low, float), np.asarray(high, float)
    middle, size = (low + high) / 2, high - low
    start, end = middle.copy(), middle.copy()
    start[grain], end[grain] = low[grain], high[grain]
    up = 2 if grain != 2 else 1
    across = 3 - grain - up
    return board(start, end, size[across], size[up], np.eye(3)[up], **how)


def shaped(outline, low, high, axis, seed=0, bevel=.6, crease=48.0, upright=False, tile=TILE):
    """A board cut to a flat `outline` ((k,2) places on the two other axes, in order), from `low` to `high` on `axis`.

    The grain runs along the first of the two other axes, or the second when `upright`.
    """
    outline = np.asarray(outline, float)
    middle = outline.mean(0)
    small = middle + (outline - middle) * (1 - bevel / np.maximum(np.abs(outline - middle).max(0), 1e-6))
    others = [i for i in range(3) if i != axis]
    loops = np.empty((4, len(outline), 3))
    for loop, ring, place in zip(loops, (small, outline, outline, small), (low, low + bevel, high - bevel, high)):
        loop[:, others], loop[:, axis] = ring, place
    shell_rows = loft(loops, seed, crease=crease, tile=tile)
    offset = np.random.default_rng(seed).random(2)
    flat = np.abs(shell_rows[:, 3 + axis]) > .8
    shell_rows[flat, 6:] = shell_rows[flat][:, others[::-1] if upright else others] / tile + offset
    return shell_rows


def banded(strips, sides, repeats=1.0):
    """A vessel turned round the z axis from `strips` of its outline, foot to rim, each drawn with its own part of a page.

    A strip is (((height, radius), ...), (v at its start, v at its end)) and begins where the one before it ends.
    """
    outline, spans = [strips[0][0][0]], []
    for line, (first, last) in strips:
        line = np.asarray(line, float)
        down = first + (last - first) * runs(line) / runs(line)[-1]
        spans += zip(down, down[1:])
        outline += list(line[1:])
    rows = lathe((0, 0, 0), (0, 0, 1), outline, sides, (repeats, 1.0)).reshape(-1, 6, 8)
    first, last = np.repeat(spans, sides, 0).T[..., None]
    rows[:, [0, 3, 4], 7], rows[:, [1, 2, 5], 7] = first, last
    return rows.reshape(-1, 8)


def rivet(spot, way, radius=1.0, sides=6):
    """A domed nail or rivet head at `spot`, standing along `way`."""
    return lathe(spot, way, ((-.2 * radius, radius), (.35 * radius, .85 * radius), (.65 * radius, .02 * radius)), sides, (.2, 60.0))


def band(path, wide, thick, up, tile=TILE):
    """A flat strap `wide` across along `path`, `thick` along `up` (which way its face looks)."""
    path = np.asarray(path, float)
    return sweep(path, 1.0, beam(wide / 2, thick / 2, .5), (.12, tile), up, turned=True)


def staves(profile, count, thick, seed=0, groove=.5):
    """The staves of a barrel round the z axis, outside `profile` ((z, radius), bottom to top); each bulges a little."""
    out, rng = [], np.random.default_rng(seed)
    turns = np.arange(count + 1) / count * 2 * np.pi + rng.uniform(-.12, .12, count + 1) / count * 2
    turns[-1] = turns[0] + 2 * np.pi
    for number, (first, last) in enumerate(zip(turns, turns[1:])):
        loops, middle, half = [], (first + last) / 2, (last - first) / 2
        raise_by = rng.uniform(-.25, .25)
        for z, radius in profile:
            ring = [(first, radius - groove), (first + .14 * half, radius + raise_by), (middle, radius + raise_by + .012 * radius),
                    (last - .14 * half, radius + raise_by), (last, radius - groove), (last, radius - thick), (first, radius - thick)]
            loops.append([(r * np.cos(t), r * np.sin(t), z) for t, r in ring])
        out.append((loft(loops, seed + number), 1 + rng.uniform(-.1, .1)))
    return out


def head(radius, low, high, planks, seed=0, turn=0.0):
    """The round end of a barrel or a round table top: `planks` boards side by side cut to a circle of `radius`."""
    out, rng = [], np.random.default_rng(seed)
    edges = np.linspace(-radius, radius, planks + 1)
    edges[1:-1] += rng.uniform(-.12, .12, planks - 1) * 2 * radius / planks
    for number, (left, right) in enumerate(zip(edges, edges[1:])):
        gap = min(.35, .1 * (right - left))
        places = np.linspace(max(left + gap, -radius * .995), min(right - gap, radius * .995), 5)
        reach = np.sqrt(np.maximum(radius ** 2 - places ** 2, (.02 * radius) ** 2))
        outline = np.concatenate([np.stack([reach, places], 1), np.stack([-reach, places], 1)[::-1]])
        rows = shaped(outline, low, high + rng.uniform(-.2, .2), 2, seed + number, .5, 60.0)
        out.append((turned_about(rows, turn), 1 + rng.uniform(-.09, .09)))
    return out


def hoop(profile, top, bottom, thick, tile=TILE):
    """An iron hoop lying on `profile` from height `bottom` to `top`."""
    z, r = np.asarray(profile, float).T
    low, high = np.interp(bottom, z, r), np.interp(top, z, r)
    rim = min(.4 * thick, .15 * (top - bottom))
    outline = ((bottom, low - .3), (bottom, low + thick - rim), (bottom + rim, low + thick), (top - rim, high + thick),
               (top, high + thick - rim), (top, high - .3))
    return lathe((0, 0, 0), (0, 0, 1), outline, 32, (2 * np.pi * r.max() / tile, tile))


def cushion(half, rise, sink, seed=0, steps=(13, 19)):
    """A filled sack or pillow lying at the origin, `half` its size, bulging `rise` up and `sink` down: creased, gathered
    at its ends, its sewn corners sticking out. Its uv runs 0 to 1 across and along."""
    along, across = np.meshgrid(*(np.sin(np.linspace(-1, 1, n) * np.pi / 2) for n in steps[::-1]), indexing="ij")
    full = (1 - np.abs(across) ** 3) ** .42 * (1 - np.abs(along) ** 4.5) ** .42
    flat = np.dstack([half[0] * across * (.93 + .07 * along ** 4), half[1] * along * (.95 + .05 * across ** 4)])
    uv, seam, out = np.dstack([(across + 1) / 2, (along + 1) / 2]), creased(across, along, seed), []
    for side, thick in ((1, rise), (-1, sink)):
        lift = side * full * (thick + .1 * thick * creased(across, along, seed + 7 + 7 * side)) + .08 * rise * seam * (1 - full)
        rows = sheet(np.dstack([flat, lift]), uv)
        out.append(rows if rows[:, 5].mean() * side > 0 else turned_over(rows))
    return np.concatenate(out)


def creased(across, along, seed):
    """How far each place of a sack, -1 to 1 both ways, stands off a smooth pillow: sags, and gathers at its sewn ends."""
    rng, out = np.random.default_rng(seed), np.zeros(across.shape)
    for _ in range(5):
        a, b, c = rng.uniform(-3, 3), rng.uniform(-3, 3), rng.uniform(0, 6)
        out += .22 * np.sin(a * across + b * along + c)
    return out + .5 * np.sin(across * rng.uniform(9, 12) + rng.uniform(0, 6)) * np.abs(along) ** 5


def turned_over(rows):
    """Rows facing the other way."""
    out = rows.reshape(-1, 3, 8)[:, ::-1].reshape(-1, 8).copy()
    out[:, 3:6] *= -1
    return out


def turned_about(rows, degrees, axis=2, center=(0, 0, 0)):
    """Rows turned about one axis through `center`."""
    angle = np.radians(degrees)
    first, second = [i for i in range(3) if i != axis]
    turn = np.eye(3)
    turn[first, first] = turn[second, second] = np.cos(angle)
    turn[first, second], turn[second, first] = -np.sin(angle), np.sin(angle)
    turn = turn.T if axis == 1 else turn
    out = rows.copy()
    out[:, :3] = (rows[:, :3] - center) @ turn.T + center
    out[:, 3:6] = rows[:, 3:6] @ turn.T
    return out


def half_round(model):
    """`model` turned half round about z, to lie as its source does."""
    model.rows = {skin: [turned_about(rows, 180) for rows in parts] for skin, parts in model.rows.items()}
    return model


def moved(rows, by):
    """Rows moved by `by`."""
    out = rows.copy()
    out[:, :3] += by
    return out
