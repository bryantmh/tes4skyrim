"""Woven cloth: the striped tents, their cloth sagging between the poles, and the pages of every tent and canopy."""
import numpy as np
from scipy.ndimage import gaussian_filter

from building import Fitting, fit, raised, settled
from compose import Bar, Cut
from joinery import Joiner, rivet
from overhaul_build import source_image
from parts import hang, lathe, lay_rail, resampled
from refine import Shell, crosses, unit
from remodel import Model
from scans import Stuff, aged, cut, leveled
from setpiece import add_faces, arrises
from skins import Skin, enlarge, noise, source_pixels

WOVEN = Stuff("Fabric030", .5, relief=1.6, contrast=1.1, gloss=.05, hue=.2)
#: The slit each tent paints in its door flap, in the page's texels, and the flaps' turned edges.
DOORS = {"253_1": Cut(((50, 6), (55, 6), (64, 70), (104, 254), (66, 254), (49, 80))),
         "137_1": Cut(((25, 18), (28, 18), (32, 45), (52, 127), (32, 127), (24, 60)))}


def folds(shape, seed):
    """Soft upright folds and creases about 0, deeper toward the lower edge of a page, repeating both ways."""
    wide = noise(shape, (2, 11), 3, seed, .5) + .5 * noise(shape, (3, 29), 3, seed + 1, .5)
    return wide * (.45 + .55 * np.linspace(0, 1, shape[0])[:, None] ** 1.5)


def striped(stem, scale=6, seed=0):
    """A page of woven stripes: every row in the middle color the source gives it, over real cloth, creased and stained."""
    pixels = source_pixels(source_image(stem))
    shape = tuple(n * scale for n in pixels.shape[:2])
    rows = np.median(pixels[:, pixels.sum(-1).mean(0) > np.percentile(pixels.sum(-1).mean(0), 30)], axis=1)
    rows = np.repeat(gaussian_filter(rows, (.35, 0), mode="wrap"), scale, axis=0)
    wander = np.round(3 * noise(shape, (3, 6), 3, seed + 5)).astype(int)
    color = rows[(np.arange(shape[0])[:, None] + wander) % shape[0]]
    tone, relief = cut(WOVEN, shape, seed, tiling=True)
    fold = folds(shape, seed + 2)
    worn = np.clip(noise(shape, (5, 3), 5, seed + 9, .65), -1, 1.4)[..., None]
    color = color * tone * (1 + .16 * np.tanh(1.5 * fold))[..., None] * (1 - .12 * np.maximum(worn, 0) * np.array((.7, .9, 1.2)))
    return leveled(Skin(aged(color, relief + 5 * fold, seed), relief + 9 * fold, np.full(shape, WOVEN.gloss, np.float32)), pixels)


def carpet(stem, scale=8, seed=0):
    """A bordered carpet: the source's drawing enlarged, in cloth, its pattern standing a little out of the weave."""
    pixels = source_pixels(source_image(stem))
    shape = tuple(n * scale for n in pixels.shape[:2])
    base = np.dstack([enlarge(gaussian_filter(pixels[..., i], .6, mode="wrap"), shape) for i in range(3)])
    tone, relief = cut(WOVEN, shape, seed, tiling=True)
    light = base.mean(-1)
    drawn = np.tanh(4 * (light - gaussian_filter(light, 40, mode="wrap")) / max(light.std(), 1e-6))
    fold = folds(shape, seed + 2)
    color = base * tone * (1 + .12 * drawn + .14 * np.tanh(1.5 * fold))[..., None]
    return leveled(Skin(aged(color, relief + 3 * drawn, seed), relief + 3 * drawn + 8 * fold, np.full(shape, .05, np.float32)), pixels)


def cloth(color, scale=1024, seed=0):
    """A page of plain cloth in one color (0..255), creased."""
    shape = (scale, scale)
    tone, relief = cut(WOVEN, shape, seed, tiling=True)
    fold = folds(shape, seed + 2)
    paint = np.array(color, float) / 255
    skin = Skin(aged(paint * tone * (1 + .2 * np.tanh(1.5 * fold))[..., None], relief, seed), relief + 9 * fold, np.full(shape, .05, np.float32))
    return leveled(skin, paint)


def single(shell, thick=11.0):
    """`shell` without the hidden layer of its cloth: of two faces back to back within `thick`, the one looking up or
    outward stays."""
    middles, normals = shell.points[shell.faces].mean(1), unit(crosses(shell.points, shell.faces))
    looks = (normals * (middles - shell.points[shell.points[:, 2].argmax()] * (1, 1, 0))).sum(1) + 1e3 * normals[:, 2] * (np.abs(normals[:, 2]) > .8)
    keep, corners = np.ones(len(shell.faces), bool), shell.points[shell.faces]
    across = np.roll(corners, -1, 1) - corners
    for face, (middle, normal) in enumerate(zip(middles, normals)):
        near = np.abs(((middle - corners[:, 0]) * normals).sum(1))
        within = (np.cross(across, middle - corners) * normals[:, None]).sum(-1) >= -1e-3
        behind = (normals @ normal < -.9) & (near < thick) & within.all(1)
        keep[face] = not (behind & ((looks > looks[face]) | ((looks == looks[face]) & (np.arange(len(looks)) < face)))).any()
    return shell.pick(keep)


def gap_to(points, lines):
    """The distance of each point to the nearest of the world polylines `lines`."""
    out = np.full(len(points), 1e9)
    for line in lines:
        for start, end in zip(line, line[1:]):
            way = end - start
            share = np.clip((points - start) @ way / max(way @ way, 1e-9), 0, 1)
            out = np.minimum(out, np.linalg.norm(points - start - share[:, None] * way, axis=1))
    return out


def draped(shell, lines, sag, seed=0):
    """`shell`'s cloth hung between the `lines` it is tied to: sagging `sag` units in between, in soft uneven folds."""
    fine = shell.split(20)
    corners = fine.points[fine.faces.ravel()]
    slack = 1 - np.exp(-gap_to(corners, lines) / 26)
    turn = np.arctan2(corners[:, 1] - 3, corners[:, 0] - 30)
    ripple = .35 * np.sin(23 * turn + 2.1 * np.sin(corners[:, 2] / 40) + seed) + .2 * np.sin(41 * turn + corners[:, 2] / 25)
    return fine.displaced(-sag * slack * (1 + ripple))


def upright(line, tip):
    """Whether the world polyline `line` runs up the tent, toward the axis below `tip`, and not across its cloth."""
    low, high = (line[[0, -1]] - tip)[:, :2]
    aside = abs(low[0] * high[1] - low[1] * high[0]) / max(np.linalg.norm(low), np.linalg.norm(high), 1e-6)
    return np.ptp(line[:, 2]) > 30 and aside < .25 * np.linalg.norm(line[-1] - line[0])


def door_fitting(stem):
    """The open slit of a tent's door flap, and the turned edges on both sides of it."""
    door = DOORS[stem]
    spots = door.corners
    edges = [(spots[1], spots[2]), (spots[2], spots[3]), (spots[0], spots[5]), (spots[5], spots[4])]
    wide = source_image(stem).size[0] / 26
    return Fitting(parts=((tuple(Bar(*low, *high, wide) for low, high in edges), 2.2),), holes=(((door,), 11.0),))


def tent(shell, pages, posts=(), pegs=()):
    """A striped tent: cloth sagging between its poles, corded seams, a hemmed edge, a turned finial, guy ropes to pegs.

    `pages` are the cloth pages, `posts` those of the awning's poles and `pegs` (from, to) of the ropes.
    """
    model, shell = Model(), settled(shell)
    whole = single(shell.on(*pages))
    walls = whole.on(*[page for page in pages if page not in DOORS])
    lines = arrises(whole, pages, 14.0)
    hems = [walls.points[edge] for edge in walls.open_edges()]
    tip = shell.points[shell.points[:, 2].argmax()]
    add_faces(model, draped(walls, [*lines, *hems], 5.0), 60, .05)
    for page in set(pages) & set(DOORS):
        flap = whole.on(page)
        fit(model, flap, page, door_fitting(page))
        behind = raised(flap, -12.5)
        add_faces(model, Shell(behind.points, behind.faces[:len(flap.faces)], flap.uv, np.full(len(flap.faces), "dark")), 60, 0)
    lay_rail(model, "cord", [line for line in lines if upright(line, tip)], 1.1, 30, 22)
    lay_rail(model, "hem", hems, 1.5, 12, 24)
    for part in shell.on(*posts).pieces() if posts else ():
        post_of(model, part.points[np.unique(part.faces)])
    model.add("pole", lathe(tip - (0, 0, 7), (0, 0, 1), ((0, 5.5), (3, 6.4), (7, 5), (10, 2.6), (13, 3.6), (17, 4.4), (21, 3), (28, .05)), 12))
    for start, end in pegs:
        lay_rail(model, "cord", [hang(start, end, 5)], .9, 10, 14)
        way = np.subtract(end, start) * (1, 1, 0)
        way = way / np.linalg.norm(way)
        model.add("pole", lathe(np.array(end) + 3 * way - (0, 0, 9), np.array((0, 0, 1.0)) + .35 * way, ((0, 1.6), (15, 2.0), (16.5, 1.4)), 7))
    return model


def post_of(model, spots):
    """A round pole, a little crooked, through the box corners `spots`, knobbed at its top."""
    order = spots[np.argsort(spots[:, 2])]
    low, high = order[:len(order) // 2].mean(0), order[len(order) // 2:].mean(0)
    path = resampled([low, low + .35 * (high - low) + (.8, -.6, 0), low + .7 * (high - low) + (-.7, .5, 0), high], 9)
    lay_rail(model, "pole", [path], 3.2, 10, 20)
    model.add("pole", rivet(high, (0, 0, 1), 4.0, 10))


def canopy(shell, frame, skin="carpet"):
    """The ox wagon's cloth roof: one bordered carpet over four poles, sagging in the middle, its fringe tied at the corners."""
    origin, rows = frame
    local = (shell.points - origin) @ rows.T
    shell = single(shell)
    fine = shell.split(16)
    flat = (fine.points - origin) @ rows.T
    uv = (flat[fine.faces][..., :2] - local[:, :2].min(0)) / np.ptp(local[:, :2], axis=0)
    drop = flat[fine.faces][..., 2:]
    uv[..., 1:] -= .002 * drop
    fine = Shell(fine.points, fine.faces, uv, np.full(len(fine.faces), skin, object).astype("U24"))
    x, y = fine.uv.reshape(-1, 2).T
    sag = 7 * np.sin(np.pi * np.clip(x, 0, 1)) * (.6 + .4 * np.sin(np.pi * np.clip(2.2 * y, 0, 2.2))) + 1.4 * np.sin(17 * x + 9 * y)
    model = Joiner(seed=5)
    add_faces(model, fine.displaced(-sag), 60, .04)
    lay_rail(model, "hem", [fine.points[edge] for edge in fine.open_edges()], 1.0, 3, 16)
    return model
