"""The boats' skins: every hull, sail and spar page of the source, redrawn as planking, cloth, glass, iron and gilding."""
from functools import partial

import numpy as np
from scipy.ndimage import gaussian_filter1d, median_filter

from overhaul_build import source_image
from setpiece import deepened, plain
from skins import (Boards, Skin, Stuff, blend, grid, grime, noise, plank, redraw, rope_skin, source_pixels, step, tint,
                   wear_paint, wood_grain)

RED = Stuff((150, 14, 8), gloss=.34)
GREEN = Stuff((22, 112, 4), gloss=.34)
OCHRE = Stuff((196, 122, 24), gloss=.32)
GILT_PAINT = Stuff((214, 160, 36), "wood", 8, .45, (198, 142, 40))
GRAY = Stuff((108, 108, 112), gloss=.2)
PALE = Stuff((165, 165, 166), gloss=.26)
BROWN = Stuff((62, 20, 5), gloss=.22)
TIMBER = Stuff((120, 66, 32), gloss=.24)
DARK_TIMBER = Stuff((66, 50, 30), gloss=.2)
GILT = Stuff((226, 172, 44), "metal", 9, .72, (196, 142, 48))
IRON = Stuff((96, 100, 108), "metal", 8, .5, (74, 74, 78))
GLASS = Stuff((30, 37, 46), "smooth", -14, .92, (26, 36, 42))
HOLE = Stuff((10, 10, 14), "smooth", -16, .05)
NIGHT = Stuff((12, 12, 62), "smooth", -3, .5)
SAIL = Stuff((200, 198, 200), "cloth", gloss=.1, paint=(206, 196, 172))
STRIPE = Stuff((214, 18, 18), "cloth", gloss=.1, paint=(168, 34, 26))
FADED_STRIPE = Stuff((236, 128, 128), "cloth", gloss=.1, paint=(178, 62, 52))
WHITE_CLOTH = Stuff((232, 226, 228), "cloth", gloss=.1, paint=(212, 202, 182))


def aged(skin, seed, dirt=.22, fade=.18):
    """Take a little of the source's palette glare out of a finished skin, then dirty it."""
    gray = skin.color @ np.array((.3, .59, .11))
    skin.color = skin.color * (1 - fade) + fade * gray[..., None] * np.array((1.06, 1.0, .9))
    return grime(skin, dirt, seed)


def painted(stem, stuffs, boards, chipped=(), wear=.5, blur=.9, clean=0):
    """A page of painted boards; the materials numbered in `chipped` lose paint."""
    skin, covers = redraw(source_image(stem), stuffs, boards.seed, blur=blur, upright=boards.upright,
                          clean=clean)
    wood = sum(cover for stuff, cover in zip(stuffs, covers) if stuff.grain == "wood")
    plank(skin, boards, cover=wood)
    if chipped:
        wear_paint(skin, sum(covers[i] for i in chipped), amount=wear, seed=boards.seed + 50)
    return aged(skin, boards.seed + 60)


def side_page(stem, field, seed):
    """A cutter's side: a solid strip under the rail, then the source's row of chevrons pointing astern."""
    u, v = grid((512, 1024))
    turn = np.mod(4 * u + 2.05 * np.abs(v - .5) - 1.26, 1)
    band = np.maximum(step(.135, .125, v), step(.24, .27, np.abs(turn - .5)))
    skin, _ = redraw(source_image(stem), [OCHRE, field], seed, covers=np.stack([1 - band, band]))
    plank(skin, Boards(8, 1, seed=seed))
    wear_paint(skin, np.ones_like(band), amount=.5, seed=seed + 50)
    return aged(skin, seed + 60)


def bow_page(stem, field, seed, chevrons):
    """A cutter's bow and quarter: its painted band drawn along the source's curve, with chevrons if it has them."""
    pixels = median_filter(source_pixels(source_image(stem)), (5, 3, 1))
    shown = ((pixels - np.array(field.ref) / 255) ** 2).sum(-1) < ((pixels - np.array(OCHRE.ref) / 255) ** 2).sum(-1)
    tops = np.array([np.flatnonzero(column).min() if column.any() else np.nan for column in shown.T]) / len(shown)
    columns = (np.arange(len(tops)) + .5) / len(tops)
    good = np.isfinite(tops)
    curve = np.poly1d(np.polyfit(columns[good], tops[good], 3))
    u, v = grid((pixels.shape[0] * 8, pixels.shape[1] * 8))
    down = (v - curve(u)) / .37
    band = step(-.012, .012, down)
    if chevrons:
        turn = np.mod(u * 11 + .85 * np.abs(down - .58), 1)
        bars = step(.27, .24, np.abs(turn - .5))
        band = band * np.maximum(step(.17, .145, down), bars)
    skin, _ = redraw(source_image(stem), [OCHRE, field], seed, covers=np.stack([1 - band, band]))
    plank(skin, Boards(14, 2, seed=seed))
    wear_paint(skin, np.ones_like(band), amount=.5, seed=seed + 50)
    return aged(skin, seed + 60)


def band_curve(stem):
    """The painted line where the skiff's dark bottom begins, as v at 256 even u positions."""
    pixels = source_pixels(source_image(stem))
    dark = (pixels[..., 0] < .42) & (pixels[..., 1] < .16) & (pixels[..., 2] < .12)
    rows = np.arange(len(dark))
    dark &= rows[:, None] > .28 * len(dark)
    first = np.array([rows[column].min() if column.any() else np.nan for column in dark.T])
    good, columns = np.isfinite(first), np.arange(len(first))
    fit = np.poly1d(np.polyfit(columns[good], first[good], 4))
    near = good & (np.abs(first - fit(columns)) < 8)
    line = np.interp(columns, columns[near], first[near])
    return gaussian_filter1d(line, 6, mode="nearest") / len(dark)


def skiff_side(stem, stuffs, seed):
    """One end of the skiff's side: boards that run along its painted waterline."""
    skin, covers = redraw(source_image(stem), stuffs, seed, blur=1.3, clean=5)
    u, v = grid(skin.height.shape)
    curve = band_curve(stem)
    flow = v - np.interp(u, (np.arange(len(curve)) + .5) / len(curve), curve)
    plank(skin, Boards(13, 2, seed=seed), flow=flow + 2)
    wear_paint(skin, 1 - covers[1], amount=.45, seed=seed + 1)
    return aged(skin, seed + 2, .3)


def tarp(stem):
    """The skiff's cloth cover, stitched where it crosses each hoop."""
    skin, covers = redraw(source_image(stem), [Stuff((150, 106, 72), "cloth", gloss=.1, paint=(142, 108, 72)),
                                               Stuff((206, 146, 112), "cloth", 5, .1, (166, 128, 88))], 5, blur=1.0)
    u, v = grid(skin.height.shape)
    stitch = sum(step(.006, .002, np.abs(u - x)) for x in (.225, .32, .725, .82)) * step(-.2, .2, np.sin(v * 420))
    skin.color = blend(skin.color, (.20, .14, .08), .7 * stitch)
    skin.height += 2 * stitch + 5 * noise(skin.height.shape, (7, 4), 4, 9)
    return aged(skin, 8, .3)


def sail(stem, stuffs, seams=6):
    """Sailcloth sewn from narrow panels."""
    skin, _ = redraw(source_image(stem), stuffs, 12, blur=1.0, shading=.25)
    u, _ = grid(skin.height.shape)
    near = np.abs(np.mod(u * seams, 1) - .5) * 2
    skin.color = tint(skin.color, 1 - .22 * step(.955, .985, near))
    skin.height += 2.5 * step(.90, .93, near) - 2 * step(.97, 1, near)
    return aged(skin, 13, .18, .05)


def mast(stem):
    """Mast timber running down the page, with the source's gilt bands."""
    skin, _ = redraw(source_image(stem), [Stuff((112, 62, 28), gloss=.3), GILT], 17, upright=True, blur=.7)
    return aged(skin, 18, .15)


def trim(color, seed):
    """Plain painted molding whose grain runs across the page."""
    shape = (256, 1024)
    tone, relief = wood_grain(shape, seed)
    skin = Skin(tint(np.broadcast_to(np.array(color) / 255, (*shape, 3)), tone), relief, np.full(shape, .32))
    wear_paint(skin, np.ones(shape), amount=.45, seed=seed + 1)
    return aged(skin, seed + 2, .15)


def solid_metal(color, gloss, seed):
    """A plain metal page for fittings."""
    shape = (256, 256)
    dents, fine = noise(shape, (8, 8), 4, seed), noise(shape, (40, 40), 2, seed + 1)
    color = tint(np.broadcast_to(np.array(color) / 255, (*shape, 3)), 1 + .18 * dents + .08 * fine)
    return Skin(color, 1.4 * dents + .4 * fine, gloss + .1 * dents)


def cutter_pages(side, wale, bow, window, plaque, field, crest):
    """The pages one cutter owns: `field` is its band's paint and `crest` the ground of its sun plaque."""
    return {
        side: partial(side_page, side, field, 21) if field is RED else partial(
            painted, side, [field, OCHRE], Boards(8, 1, seed=21), (0, 1), blur=1.1, clean=5),
        wale: partial(painted, wale, [OCHRE, GRAY, PALE], Boards(4, 1, seed=22), (0,), .4, clean=3),
        bow: partial(bow_page, bow, field, 23, field is RED),
        window: partial(painted, window, [OCHRE, field, GLASS, GILT], Boards(8, 1, seed=24), (0, 1), .4, .7, 3),
        plaque: partial(painted, plaque, [OCHRE, GRAY, RED, GILT, Stuff((52, 30, 10), "metal", -3, .3), crest],
                        Boards(12, 1, seed=25), (0, 2), .4, .8, 5),
    }


SKINS = {
    **cutter_pages("104_0", "104_1", "104_3", "104_5", "104_6", RED, RED),
    **cutter_pages("106_0", "106_1", "106_3", "106_5", "106_6", GREEN, NIGHT),
    "104_2": partial(painted, "104_2", [GRAY], Boards(8, 1, seed=31)),
    "104_4": partial(painted, "104_4", [OCHRE], Boards(6, 1, seed=32), (0,), .45),
    "105_5": partial(painted, "105_5", [GILT, TIMBER, Stuff((84, 36, 20), lift=-6, gloss=.2), HOLE],
                     Boards(7, 1, seed=33)),
    "105_6": partial(painted, "105_6", [TIMBER], Boards(8, 1, upright=True, seed=34)),
    "107_5": partial(painted, "107_5", [GILT, DARK_TIMBER, IRON], Boards(4, 0, upright=True, seed=35), blur=.6),
    "107_6": partial(painted, "107_6", [GILT, DARK_TIMBER, IRON], Boards(6, 0, seed=36), blur=.6),
    "105_0": partial(painted, "105_0", [RED], Boards(8, 1, seed=37), (0,), .5),
    "102_1": partial(tarp, "102_1"),
    "102_2": partial(skiff_side, "102_2", [PALE, BROWN], 41),
    "102_3": partial(skiff_side, "102_3", [PALE, BROWN, RED, Stuff((56, 56, 58), "smooth", -2, .5)], 42),
    "102_4": partial(painted, "102_4", [Stuff((70, 44, 22), gloss=.2), Stuff((150, 102, 72), "cloth", 4, .1),
                                        Stuff((112, 26, 16), lift=3)], Boards(9, 1, seed=43), blur=1.2, clean=3),
    "102_5": partial(sail, "102_5", [STRIPE, FADED_STRIPE, WHITE_CLOTH], 4),
    "103_6": partial(sail, "103_6", [SAIL]),
    "103_3": partial(mast, "103_3"),
    "105_1": partial(painted, "105_1", [GILT_PAINT, Stuff((58, 60, 66), gloss=.2)], Boards(6, 1, seed=61), (0, 1), .4),
    "105_2": partial(painted, "105_2", [GILT_PAINT, GRAY, IRON], Boards(6, 1, seed=62), (0,), .4),
    "105_3": partial(painted, "105_3", [GILT_PAINT, RED], Boards(6, 1, seed=63), (0, 1), .45),
    "105_4": partial(deepened, "105_4", "wood", 26, .3, 64),
    "106_1": partial(trim, (196, 138, 40), 65),
    "101_1": partial(painted, "101_1", [Stuff((78, 36, 20), gloss=.24)], Boards(8, 1, seed=66)),
    "103_0": partial(deepened, "103_0", "wood", 34, .24, 67),
    "103_1": partial(deepened, "103_1", "wood", 34, .24, 68),
    "103_2": partial(deepened, "103_2", "wood", 34, .3, 69),
    "103_4": partial(painted, "103_4", [Stuff((78, 26, 14), gloss=.26)], Boards(8, 1, upright=True, seed=70)),
    "103_5": partial(painted, "103_5", [Stuff((178, 118, 88), gloss=.2), Stuff((84, 34, 20), lift=5, gloss=.22)],
                     Boards(7, 0, upright=True, seed=71), clean=3),
    "107_2": partial(deepened, "107_2", "wood", 34, .3, 72),
    "107_3": partial(deepened, "107_3", "wood", 34, .3, 73),
    "107_4": partial(deepened, "107_4", "wood", 34, .22, 74),
    "132_0": partial(painted, "132_0", [Stuff((96, 48, 28), gloss=.24)], Boards(8, 1, seed=75)),
    "289_20": partial(painted, "289_20", [Stuff((96, 48, 28), gloss=.24)], Boards(8, 1, seed=76)),
    "035474": partial(plain, (3, 84, 116), "smooth", .8),
    "trim_dark": partial(trim, (92, 42, 22), 77),
    "trim": partial(trim, (178, 116, 36), 51),
    "trim_pale": partial(trim, (150, 148, 142), 52),
    "spar": partial(trim, (104, 74, 44), 53),
    "gilt": partial(solid_metal, (190, 138, 48), .7, 54),
    "iron": partial(solid_metal, (66, 66, 70), .5, 55),
    "rope": partial(rope_skin, 256, 3, (.50, .39, .25), (.12, .08, .045), 56),
}
