"""The creatures' skins: pale plumage, feathers, hide, scales, membrane, horn and eyes, colored by the model's points."""
import numpy as np
from scipy.spatial import cKDTree

from skins import Skin, grid, noise, step


def skin_of(tone, height, gloss):
    """A gray Skin of `tone` (1 is bright) with `height` in texels."""
    gray = np.clip(.88 * tone, 0, 1)
    return Skin(np.repeat(gray[..., None], 3, -1).astype(np.float32), height, np.broadcast_to(gloss, gray.shape))


def shingled(size, across, down):
    """(place across, place down, shade) of the topmost rounded tile at each texel, its rows overlapping downward."""
    u, v = grid((size, size))
    place, own = np.zeros((2, *u.shape)), np.zeros(u.shape)
    shades = np.random.default_rng(3).random((down, across))
    for back in (0, 1):
        row = np.floor(v * down) - back
        x = u * across + .5 * np.mod(row, 2)
        a, b = np.mod(x, 1) * 2 - 1, (v * down - row) / 1.7
        inside = (b < 1) & (np.abs(a) < np.sqrt(np.clip(1 - np.clip((b - .45) / .55, 0, 1) ** 2, 0, 1)))
        shade = shades[np.mod(row, down).astype(int), np.mod(np.floor(x), across).astype(int)]
        place[0][inside], place[1][inside], own[inside] = a[inside], b[inside], shade[inside]
    return place[0], place[1], own


def plumage():
    """Small overlapping body feathers."""
    a, b, own = shingled(1024, 22, 26)
    barbs = np.sin((np.abs(a) * 9 + b * 26) * 2)
    tone = .93 + .07 * own - .16 * step(.72, 1, b) + .03 * barbs
    return skin_of(tone, 5 * (1 - b) + 2 * (1 - a * a) + .5 * barbs, .12)


def feather():
    """One feather, its shaft up the middle and its barbs swept to the tip."""
    u, v = grid((512, 128))
    out = np.abs(u - .5) * 2
    barbs = np.sin(v * 190 - out * 34) * .5 + .5 * noise(u.shape, (60, 4), 2, 1)
    shaft = step(.09, .02, out)
    splits = step(1.25, 1.7, noise(u.shape, (22, 1), 2, 7)) * step(.35, .9, out)
    return skin_of(.94 + .05 * barbs - .2 * shaft - .25 * splits, 1.2 * barbs + 6 * shaft - 5 * splits, .18)


def hide():
    """Wet, nearly even skin with faint scars."""
    shape = (512, 512)
    soft, fine = noise(shape, (5, 5), 5, 2), noise(shape, (70, 70), 2, 3)
    scars = step(1.5, 2.1, noise(shape, (60, 5), 2, 5))
    return skin_of(.95 + .05 * soft + .02 * fine + .1 * scars, .7 * soft + .3 * fine - .8 * scars, .62 + .06 * soft)


def rough_hide():
    """Lumpy, leathery skin."""
    shape = (1024, 1024)
    lumps, warts = noise(shape, (12, 12), 5, 4, .6), step(.7, 1.5, noise(shape, (44, 44), 2, 6))
    creases = step(.32, 0, np.abs(noise(shape, (9, 9), 4, 8)))
    return skin_of(.9 + .1 * lumps + .06 * warts - .2 * creases, 3 * lumps + 4 * warts - 5 * creases, .45 + .1 * warts)


def scales():
    """Uneven reptile scales, no two alike: domed, weakly keeled, tucked under each other, with skin in the gaps."""
    shape, across, down = (1024, 1024), 22, 28
    rng = np.random.default_rng(5)
    row, column = np.divmod(np.arange(across * down), across)
    middles = np.column_stack([column + .5 * (row % 2), row]) + rng.uniform(-.21, .21, (across * down, 2))
    middles = np.mod(middles / (across, down), 1) * (across, down)
    u, v = grid(shape)
    spots = np.column_stack([np.ravel(u + .006 * noise(shape, (9, 9), 3, 41)) % 1 * across, np.ravel(v + .006 * noise(shape, (9, 9), 3, 42)) % 1 * down])
    gaps, whose = cKDTree(middles, boxsize=(across, down)).query(spots, k=2, workers=-1)
    off = (spots - middles[whose[:, 0]] + (across / 2, down / 2)) % (across, down) - (across / 2, down / 2)
    a, b, rim = off[:, 0].reshape(shape), off[:, 1].reshape(shape), (gaps[:, 1] - gaps[:, 0]).reshape(shape)
    own = rng.random(across * down)[whose[:, 0]].reshape(shape)
    gap, wear = step(.20, .02, rim), noise(shape, (70, 70), 3, 43)
    keel = np.exp(-(a / .10) ** 2) * step(.55, .2, np.abs(b))
    tone = .84 + .15 * own + .05 * wear + .07 * keel - .5 * gap - .10 * step(.1, .5, b)
    return skin_of(tone, 7 * np.sqrt(np.clip(rim, 0, 1)) - 3 * b + 1.6 * keel + .5 * wear - 3 * gap, .5 - .35 * gap + .06 * wear)


def fur():
    """Short, dense fur lying along the body."""
    shape = (512, 512)
    strands, tufts = noise(shape, (8, 130), 3, 1, .8), noise(shape, (12, 26), 3, 2)
    return skin_of(.88 + .13 * strands + .08 * tufts, 2.6 * strands + 2 * tufts, .1)


def membrane():
    """Thin wing skin with veins and fine wrinkles."""
    shape = (512, 512)
    veins = step(.09, 0, np.abs(noise(shape, (4, 5), 4, 11)))
    folds = noise(shape, (60, 9), 3, 12)
    return skin_of(.92 + .05 * folds - .22 * veins, 1.1 * folds + 2 * veins, .25)


def horn():
    """Beak, claw, tooth and spine: smooth with long growth lines."""
    shape = (256, 256)
    lines = noise(shape, (4, 50), 3, 21)
    return skin_of(.94 + .06 * lines, .7 * lines, .6)


def grain():
    """Close wood grain running along the oar, with a few dark checks."""
    shape = (1024, 256)
    strands, checks = noise(shape, (5, 60), 4, 31), step(1.7, 2.3, noise(shape, (9, 26), 3, 32))
    return skin_of(.9 + .11 * strands - .3 * checks, 2.2 * strands - 5 * checks, .2)


def eye():
    """A wet eye, even in color."""
    shape = (64, 64)
    return skin_of(np.full(shape, .98, np.float32), np.zeros(shape, np.float32), .95)


COATS = {painter.__name__: painter for painter in (plumage, feather, hide, rough_hide, scales, fur, membrane, horn, grain, eye)}
