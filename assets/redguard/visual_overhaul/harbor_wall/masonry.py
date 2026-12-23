"""The harbor wall's skins: weathered masonry, its broken red face, cut coping stone and the turret's star tile."""
import numpy as np

from overhaul_build import source_image
from skins import Skin, Stuff, blend, grid, grime, noise, redraw, source_pixels, step, stone_grain, tint


def courses(shape, rows, seed, lengths=(3, 5)):
    """(distance to the nearest joint in texels, a random 0..1 per stone) of a tiling wall in uneven courses."""
    rng = np.random.default_rng(seed)
    u, v = grid(shape)
    v = v + .010 * noise(shape, (4, 5), 3, seed + 1)
    u = np.mod(u + .008 * noise(shape, (6, 4), 3, seed + 2), 1)
    lines = np.sort((np.arange(rows) + rng.uniform(-.16, .16, rows)) / rows)
    place = np.mod(v - lines[0], 1)
    bounds = np.r_[lines - lines[0], 1]
    row = np.clip(np.searchsorted(bounds, place, side="right") - 1, 0, rows - 1)
    gap = np.minimum(place - bounds[row], bounds[row + 1] - place) * shape[0]
    tone = np.empty(shape)
    for i in range(rows):
        count = rng.integers(*lengths, endpoint=True)
        cuts = (np.arange(count) + rng.uniform(-.22, .22, count) + rng.random()) / count
        near = np.abs(np.mod(u[..., None] - cuts + .5, 1) - .5)
        stone = np.mod(u[..., None] - cuts, 1).argmin(-1)
        on = row == i
        gap[on] = np.minimum(gap, near.min(-1) * shape[1])[on]
        tone[on] = rng.random(count)[stone][on]
    return gap, tone


def rubble_skin():
    """Rough earthen stone in uneven courses, in the source wall's own browns."""
    shape = (1024, 1024)
    pixels = source_pixels(source_image("90_5")).reshape(-1, 3)
    order = pixels.mean(1).argsort()
    dark, mid, pale = (pixels[order[int(a * len(order)):int(b * len(order))]].mean(0)
                       for a, b in ((0, .15), (.2, .8), (.9, 1)))
    gap, tone = courses(shape, 3, 4, (2, 3))
    grain, relief = stone_grain(shape, 6)
    ragged = gap + 13 * noise(shape, (12, 12), 6, 8, .65)
    block, worn = step(-2, 38, ragged), noise(shape, (5, 5), 4, 9)
    color = blend(np.broadcast_to(mid, (*shape, 3)), pale, np.clip(.25 + .35 * (tone - .5) + .22 * worn, 0, 1))
    color = blend(color, dark, .7 * (1 - step(-4, 15, ragged)))
    skin = Skin(tint(color, grain), 30 * block + 3.2 * relief + 14 * (tone - .5) * block, .14 + .05 * worn)
    return grime(skin, .22, 11, (.12, .12, .06))


def broken_skin():
    """The wall's broken end: red under-stone with slabs of the brown facing still clinging to it."""
    skin, covers = redraw(source_image("90_2"), [Stuff((122, 46, 30), "stone", 0, .14), Stuff((112, 90, 62), "stone", 16, .14)], 14, blur=2.6, clean=9)
    shape = skin.height.shape
    gap, tone = courses(shape, 7, 15, (4, 7))
    joint = 1 - step(2, 14, gap + 5 * noise(shape, (18, 30), 4, 16))
    skin.color = tint(skin.color, 1 - .55 * joint * covers[0] + .22 * (tone - .5) * covers[0])
    skin.height -= 9 * joint * covers[0]
    return grime(skin, .25, 17, (.10, .08, .05))


def coping_skin():
    """Dressed stone for moldings and coping, cut in long blocks across the page."""
    shape = (256, 1024)
    grain, relief = stone_grain(shape, 21)
    u, _ = grid(shape)
    joint = step(.010, .003, np.abs(np.mod(u * 4 + .5, 1) - .5) / 4)
    color = tint(np.broadcast_to(np.array((.50, .39, .27)), (*shape, 3)), grain * (1 - .6 * joint))
    return grime(Skin(color, relief - 9 * joint, np.full(shape, .18)), .25, 22)


def star(x, y, turn=0.0):
    """Size of the eight-pointed star (two crossed squares) through each point."""
    a, b = x * np.cos(turn) + y * np.sin(turn), y * np.cos(turn) - x * np.sin(turn)
    return np.minimum(np.maximum(np.abs(a), np.abs(b)), (np.abs(a) + np.abs(b)) / np.sqrt(2))


def tile_skin():
    """The turret's glazed tile: a sawtooth frame around nested eight-pointed stars, brightest at the heart."""
    shape = (1024, 1024)
    u, v = grid(shape)
    x, y = 2 * u - 1, 2 * v - 1
    edge, along = np.maximum(np.abs(x), np.abs(y)), np.where(np.abs(x) > np.abs(y), v, u)
    tone, relief = stone_grain(shape, 25)
    tooth = np.abs(np.mod(along * 9, 1) - .5) * 2
    pale = step(.03, -.03, (edge - .83) / .15 - tooth) * step(.83, .845, edge)
    field, large, small = star(x, y), step(.60, .59, star(x, y)), step(.34, .33, star(x, y))
    color = np.broadcast_to(np.array((.40, .15, .10)), (*shape, 3))
    color = blend(color, (.74, .40, .29), pale)
    color = blend(color, (.52, .23, .13), large)
    color = blend(color, (.84, .50, .22), small)
    color = blend(color, (.95, .72, .38), step(.17, .16, star(x, y, np.pi / 8)))
    groove = sum(step(.014, .005, np.abs(field - r)) for r in (.60, .47, .34)) + step(.014, .005, np.abs(edge - .80))
    groove = np.clip(groove + step(.985, .995, edge), 0, 1)
    skin = Skin(tint(blend(color, (.10, .05, .035), .85 * groove), tone),
                .35 * relief + 7 * large + 9 * small + 8 * pale - 9 * groove, .42 + .15 * small)
    return grime(skin, .3, 26)
