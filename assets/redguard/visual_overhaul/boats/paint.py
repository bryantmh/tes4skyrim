"""The boats' skins: every hull, sail and spar page of the source, in scanned timber, cloth and metal under its own paint."""
from dataclasses import replace
from functools import partial

import numpy as np
from scipy.ndimage import gaussian_filter, gaussian_filter1d, median_filter

import drawings as drawn
from drawings import SCALE, Patch, patched, places
from overhaul_build import source_image
from scans import Stuff as Scan, cut
from setpiece import plain
from skins import Boards, Skin, Stuff, blend, enlarge, grid, grime, noise, rope_skin, source_pixels, step, tint
from timber import OAK, bare, coated, deal, joined, round_timber, timbered

#: The oak for pages that show few texels of it.
FINE = replace(OAK, size=.55, relief=1.1)
#: The scans of everything on a boat that is not wood.
FABRICS = {"metal": Scan("Metal007", relief=.7, contrast=.55, hue=.2), "iron": Scan("Rust004", relief=1.1, contrast=.7, hue=.35),
           "cloth": Scan("Fabric036", relief=.55, contrast=.8, hue=0), "smooth": Scan("Concrete034", relief=.15, contrast=.12)}

RED = Stuff((150, 14, 8), gloss=.24)
GREEN = Stuff((22, 112, 4), gloss=.24, paint=(34, 88, 24))
OCHRE = Stuff((196, 122, 24), gloss=.22)
GILT_PAINT = Stuff((214, 160, 36), "wood", 8, .32, (188, 134, 44))
GRAY = Stuff((108, 108, 112), gloss=.18)
PALE = Stuff((165, 165, 166), gloss=.2)
BROWN = Stuff((62, 20, 5), gloss=.18)
TIMBER = Stuff((120, 66, 32), gloss=.18)
DARK_TIMBER = Stuff((66, 50, 30), gloss=.15)
MAROON = Stuff((78, 26, 14), "wood", 4, .2)
PEACH = Stuff((200, 142, 108), gloss=.16, paint=(172, 128, 96))
LOCKER = Stuff((84, 36, 20), gloss=.16)
GILT = Stuff((226, 172, 44), "metal", 9, .6, (184, 134, 50))
KNOB = Stuff((165, 165, 170), "iron", 12, .4, (134, 131, 126))
PIT = Stuff((10, 10, 14), "smooth", -16, .3, (12, 13, 18))
WHITE, SKY = Stuff((222, 222, 208), gloss=.2, paint=(186, 182, 166)), Stuff((130, 170, 205), gloss=.2, paint=(88, 116, 138))
INK = Stuff((22, 34, 44), gloss=.2, paint=(24, 34, 46))
IRON = Stuff((96, 100, 108), "iron", 8, .4, (66, 62, 60))
GLASS = Stuff((30, 37, 46), "smooth", -14, .92, (26, 36, 42))
NIGHT = Stuff((12, 12, 62), "smooth", -3, .5)
SAIL = Stuff((200, 198, 200), "cloth", gloss=.1, paint=(200, 190, 166))
STRIPE = Stuff((214, 18, 18), "cloth", gloss=.1, paint=(150, 38, 30))
FADED_STRIPE = Stuff((236, 128, 128), "cloth", gloss=.1, paint=(168, 66, 54))
WHITE_CLOTH = Stuff((232, 226, 228), "cloth", gloss=.1, paint=(204, 194, 172))


def aged(skin, seed, dirt=.22, fade=.26):
    """Take the source's palette glare out of a finished skin, then dirty it."""
    gray = skin.color @ np.array((.3, .59, .11))
    skin.color = skin.color * (1 - fade) + fade * gray[..., None] * np.array((1.06, 1.0, .9))
    return grime(skin, dirt, seed)


def framed(laid, patches, wood):
    """Lay the "beam" patches over the boards `laid` as whole timbers of the scan `wood`, in order."""
    for number, patch in enumerate(patches):
        if patch.kind == "beam":
            away = patch.away(*places(laid.edge.shape)) * SCALE
            timbered(laid, away, patch.bottom - patch.top > patch.right - patch.left, wood, 100 + number)
    return laid


def paint_of(stuff, stuffs, pixels):
    """The color of `stuff`: its own, else the mean of the source's texels nearer to it than to the other `stuffs`."""
    if stuff.paint:
        return np.array(stuff.paint) / 255
    apart = [((pixels - np.array(other.ref) / 255) ** 2).sum(-1) for other in stuffs]
    own = pixels[np.argmin(apart, 0) == stuffs.index(stuff)]
    return own.mean(0) if len(own) else np.array(stuff.ref) / 255


def painted(stem, stuffs, boards, chipped=(), wear=.10, base=0, patches=(), flow=None, covers=None, shading=.3, dirt=.22, wood=OAK):
    """A page in scanned materials, its wood laid as `boards`; the ones numbered in `chipped` are painted and lose `wear` of it.

    `patches` are drawn over plain number `base`, or over `covers` when given.
    """
    pixels = source_pixels(source_image(stem))
    shape = tuple(size * SCALE for size in pixels.shape[:2])
    plain_page = np.stack([np.full(shape, float(i == base)) for i in range(len(stuffs))]) if covers is None else covers
    covers = patched(plain_page, patches)
    laid = framed(deal(shape, boards, flow, wood), patches, wood)
    color, height, gloss = np.zeros((*shape, 3)), np.zeros(shape), np.zeros(shape)
    for number, (stuff, cover) in enumerate(zip(stuffs, covers)):
        paint, timber = paint_of(stuff, stuffs, pixels), stuff.grain == "wood"
        if timber and number in chipped:
            face, film = coated(laid, paint, wear, boards.seed + 50 + number)
            relief, shine = .7 * laid.relief + 1.3 * film, stuff.gloss - .10 * (1 - film)
        elif timber:
            face, relief, shine = bare(laid, paint), laid.relief, stuff.gloss
        else:
            tone, relief = cut(FABRICS[stuff.grain], shape, boards.seed + number, tiling=True)
            face, shine = paint * tone, stuff.gloss * tone.mean(-1)
        color += cover[..., None] * face
        height += cover * relief + stuff.lift * gaussian_filter(cover, 1.5)
        gloss += cover * shine
    color, height, gloss = joined(color, height, gloss, laid, sum(c for s, c in zip(stuffs, covers) if s.grain == "wood"))
    light = enlarge(gaussian_filter(pixels.mean(-1), 3, mode="wrap"), shape, 2.5)
    light = light / np.maximum(gaussian_filter(color.mean(-1), 24, mode="wrap"), .02)
    return aged(Skin(tint(color, 1 + shading * (np.clip(light, .6, 1.5) - 1)), height, gloss), boards.seed + 60, dirt)


def side_page(stem, field, seed):
    """A cutter's side: a solid strip under the rail, then the source's row of chevrons pointing astern."""
    u, v = grid((512, 1024))
    turn = np.mod(4 * u + 2.05 * np.abs(v - .5) - 1.26, 1)
    band = np.maximum(step(.135, .125, v), step(.245, .255, np.abs(turn - .5)))
    return painted(stem, [OCHRE, field], Boards(8, 1, seed=seed), (0, 1), .13, covers=np.stack([1 - band, band]))


def bow_page(stem, field, seed, chevrons):
    """A cutter's bow and quarter: its painted band drawn along the source's curve, with chevrons if it has them."""
    pixels = median_filter(source_pixels(source_image(stem)), (5, 3, 1))
    shown = ((pixels - np.array(field.ref) / 255) ** 2).sum(-1) < ((pixels - np.array(OCHRE.ref) / 255) ** 2).sum(-1)
    tops = np.array([np.flatnonzero(column).min() if column.any() else np.nan for column in shown.T]) / len(shown)
    columns = (np.arange(len(tops)) + .5) / len(tops)
    good = np.isfinite(tops)
    curve = np.poly1d(np.polyfit(columns[good], tops[good], 3))
    u, v = grid((pixels.shape[0] * SCALE, pixels.shape[1] * SCALE))
    down = (v - curve(u)) / .37
    band = step(-.006, .006, down)
    if chevrons:
        turn = np.mod(u * 11 + .85 * np.abs(down - .58), 1)
        bars = step(.265, .245, np.abs(turn - .5))
        band = band * np.maximum(step(.165, .15, down), bars)
    return painted(stem, [OCHRE, field], Boards(14, 2, seed=seed), (0, 1), .13, covers=np.stack([1 - band, band]))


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


def skiff_side(stem, stuffs, seed, patches=()):
    """One end of the skiff's side, `patches` on its boards, which run along its painted waterline."""
    curve = band_curve(stem)
    u, v = grid(tuple(size * SCALE for size in source_image(stem).size[::-1]))
    flow = v - np.interp(u, (np.arange(len(curve)) + .5) / len(curve), curve)
    covers = np.zeros((len(stuffs), *flow.shape))
    covers[0] = 1
    covers, bottom = patched(covers, patches), step(-.002, .002, flow)
    covers = covers * (1 - bottom)
    covers[1] += bottom
    return painted(stem, stuffs, Boards(13, 2, seed=seed), (0, 2), .11, flow=flow + 2, covers=covers, dirt=.12)


def cloth(stem, stuffs, seed, dirt=.2, covers=None):
    """(skin, u, v) of a page of scanned canvas in the source's colors."""
    skin = painted(stem, stuffs, Boards(1, 0, seed=seed), shading=.2, dirt=dirt, covers=covers)
    skin.color = tint(skin.color, 1 + .07 * np.clip(noise(skin.height.shape, (5, 5), 5, seed + 3, .65), -1.5, 1.2))
    return (skin, *grid(skin.height.shape))


def tarp(stem):
    """The skiff's cloth cover, stitched where it crosses each hoop."""
    skin, u, v = cloth(stem, [Stuff((150, 106, 72), "cloth", gloss=.1, paint=(138, 109, 76))], 5, .3)
    stitch = sum(step(.006, .002, np.abs(u - x)) for x in (.225, .32, .725, .82)) * step(-.2, .2, np.sin(v * 420))
    skin.color = blend(skin.color, (.20, .14, .08), .7 * stitch)
    skin.height += 2 * stitch + 5 * noise(skin.height.shape, (7, 4), 4, 9)
    return skin


def stripes(stem, stuffs):
    """The covers of a page of bowed stripes: the bow that sharpens them most is undone, and each stripe drawn whole along it."""
    pixels = source_pixels(source_image(stem))
    u, v = grid(pixels.shape[:2])
    rows = np.indices(u.shape)[0]

    def unbent(bow, more):
        """The mean color of every column once the stripes are straight."""
        cols = u + (bow + more * u) * (2 * v - 1) ** 2
        return pixels[rows, (cols * u.shape[1]).astype(int) % u.shape[1]].mean(0)

    bows = [(a, b) for a in np.linspace(-.12, .12, 25) for b in np.linspace(-.1, .1, 11)]
    bow, more = max(bows, key=lambda pair: unbent(*pair).var(0).sum())
    line = unbent(bow, more)
    label = ((line[:, None] - np.array([stuff.ref for stuff in stuffs]) / 255) ** 2).sum(-1).argmin(-1)
    u, v = grid(tuple(size * SCALE for size in pixels.shape[:2]))
    bend = (2 * v - 1) ** 2
    spot = np.mod((u - bow * bend) / (1 + more * bend), 1) * len(line)
    soft = [np.interp(spot, np.arange(-1, len(line) + 1) + .5, np.pad(gaussian_filter1d((label == i) * 1.0, .7, mode="wrap"), 1, "wrap"))
            for i in range(len(stuffs))]
    covers = np.exp(26 * (np.stack(soft) - np.max(soft, 0)))
    return covers / covers.sum(0)


def sail(stem, stuffs, seams=6):
    """Sailcloth sewn from narrow panels."""
    skin, u, _ = cloth(stem, stuffs, 12, covers=stripes(stem, stuffs) if len(stuffs) > 1 else None)
    near = np.abs(np.mod(u * seams, 1) - .5) * 2
    skin.color = tint(skin.color, 1 - .22 * step(.955, .985, near))
    skin.height += 2.5 * step(.90, .93, near) - 2 * step(.97, 1, near)
    return skin


def pole(shape, color, seed, upright, wide, share=0.0):
    """A skin of one whole timber, its grain along it; `share` of its paint is gone (none: it is bare)."""
    tone, relief = round_timber(shape, seed=seed, upright=upright, wide=wide)
    face = np.array(color) / 255 * tone
    if share:
        worn = noise(shape, (18, 7), 5, seed + 1, .72) + .12 * relief
        limit = np.quantile(worn, 1 - share)
        face = np.array(color) / 255 * (1 + (tone - 1) * .5)
        face = blend(face, np.array((.45, .39, .31)) * tone, step(limit - .04, limit + .06, worn))
    return Skin(face, relief, np.full(shape, .2) + .05 * (tone.mean(-1) - 1))


def mast(stem):
    """Mast timber running down the page, with the source's gilt bands."""
    skin = pole((1024, 256), (112, 66, 34), 17, True, 320)
    covers = np.zeros((2, *skin.height.shape))
    covers[0] = 1
    band = patched(covers, (Patch(1, 0, 55, 32, 64), Patch(1, 0, 118.5, 32, 128)))[1]
    tone, relief = cut(FABRICS["metal"], skin.height.shape, 17, tiling=True)
    skin.color = blend(skin.color, np.array(GILT.paint) / 255 * tone, band)
    skin.height = skin.height * (1 - band) + band * relief + 6 * gaussian_filter(band, 1.5)
    skin.gloss = skin.gloss * (1 - band) + band * GILT.gloss
    return aged(skin, 18, .15)


def trim(color, seed, share=.12):
    """Plain painted molding whose grain runs across the page."""
    return aged(pole((256, 1024), color, seed, False, 220, share), seed + 2, .15)


def solid_metal(grain, color, gloss, seed):
    """A plain metal page for fittings."""
    tone, relief = cut(FABRICS[grain], (512, 512), seed, tiling=True)
    return Skin(np.array(color) / 255 * tone, relief, gloss * tone.mean(-1))


def cutter_pages(side, wale, bow, window, plaque, field, crest):
    """The pages one cutter owns: `field` is its band's paint and `crest` the ground of its sun plaque."""
    red = field is RED
    return {
        side: partial(side_page, side, field, 21) if red else partial(
            painted, side, [field, OCHRE], Boards(8, 1, seed=21), (0, 1), patches=drawn.rails(1, ((-4, 7.5),))),
        wale: partial(painted, wale, [OCHRE, GRAY], Boards(4, 1, seed=22), (0, 1), base=1 if red else 0,
                      patches=(Patch(0, 0, 0, 128, 8), Patch(0, 0, 24.5, 128, 32))),
        bow: partial(bow_page, bow, field, 23, red),
        window: partial(painted, window, [OCHRE, field, GLASS, GILT], Boards(8, 1, seed=24), (0, 1), base=0 if red else 1,
                        patches=drawn.RED_WINDOW if red else drawn.GREEN_WINDOW),
        plaque: partial(painted, plaque, [OCHRE, GRAY, RED, GILT, Stuff((52, 30, 10), "metal", -3, .3), crest],
                        Boards(12, 1, seed=25), (0, 1, 2), base=1,
                        patches=(drawn.RED_PLANKS if red else drawn.GREEN_PLANKS) + drawn.PLAQUE),
    }


SHIP = [OCHRE, PALE, MAROON, PEACH, GILT, PIT]
DOOR = [MAROON, DARK_TIMBER, IRON, GILT, TIMBER]

SKINS = {
    **cutter_pages("104_0", "104_1", "104_3", "104_5", "104_6", RED, RED),
    **cutter_pages("106_0", "106_1", "106_3", "106_5", "106_6", GREEN, NIGHT),
    "104_2": partial(painted, "104_2", [GRAY], Boards(8, 1, seed=31), (0,)),
    "104_4": partial(painted, "104_4", [OCHRE], Boards(6, 1, seed=32), (0,), .16),
    "105_5": partial(painted, "105_5", [GILT_PAINT, TIMBER, LOCKER, PIT], Boards(7, 1, seed=33), (0,), base=2, patches=drawn.BAYS),
    "105_6": partial(painted, "105_6", [TIMBER], Boards(8, 1, upright=True, seed=34)),
    "107_5": partial(painted, "107_5", DOOR, Boards(6, 0, upright=True, seed=35), base=1, patches=drawn.CABIN_DOOR),
    "107_6": partial(painted, "107_6", DOOR, Boards(6, 0, seed=36), base=1, patches=drawn.LOW_DOOR),
    "105_0": partial(painted, "105_0", [RED], Boards(8, 1, seed=37), (0,), .15),
    "102_1": partial(tarp, "102_1"),
    "102_2": partial(skiff_side, "102_2", [PALE, BROWN], 41),
    "102_3": partial(skiff_side, "102_3", [PALE, BROWN, RED, Stuff((56, 56, 58), "smooth", -2, .5)], 41, drawn.BOW),
    "102_4": partial(painted, "102_4", [Stuff((70, 44, 22), gloss=.16), Stuff((150, 102, 72), "cloth", 4, .1, (134, 106, 74)),
                                        Stuff((112, 26, 16), lift=3, paint=(104, 34, 22))], Boards(9, 1, seed=43), patches=drawn.FORE_DECK),
    "102_5": partial(sail, "102_5", [STRIPE, FADED_STRIPE, WHITE_CLOTH], 4),
    "103_6": partial(sail, "103_6", [SAIL]),
    "103_3": partial(mast, "103_3"),
    "105_1": partial(painted, "105_1", [GILT_PAINT, Stuff((58, 60, 66), gloss=.16)], Boards(6, 1, seed=61), (0, 1), base=1,
                     patches=drawn.rails(0, ((-4, 8),))),
    "105_2": partial(painted, "105_2", [GILT_PAINT, GRAY, KNOB, PIT], Boards(6, 1, seed=62), (0, 1), base=1, patches=drawn.STUDS),
    "105_3": partial(painted, "105_3", [GILT_PAINT, RED], Boards(6, 1, seed=63), (0, 1), .13, base=1, patches=drawn.POSTS),
    "105_4": partial(painted, "105_4", [RED, GILT_PAINT, INK, WHITE, SKY], Boards(9, 1, seed=64), (0, 1, 2, 3, 4), .08, patches=drawn.EAGLE,
                     shading=0),
    "101_1": partial(painted, "101_1", [Stuff((78, 36, 20), gloss=.18)], Boards(8, 1, seed=66)),
    "103_0": partial(painted, "103_0", SHIP, Boards(10, 1, seed=67), (0, 1, 2), base=3, patches=drawn.SIDE),
    "103_1": partial(painted, "103_1", SHIP, Boards(12, 2, seed=68), (0, 1, 2), base=2, patches=drawn.QUARTER),
    "103_2": partial(painted, "103_2", SHIP, Boards(12, 2, seed=69), (0, 1, 2), base=2, patches=drawn.STERN),
    "103_4": partial(painted, "103_4", [Stuff((78, 26, 14), gloss=.2)], Boards(5, 1, upright=True, seed=70), wood=FINE),
    "103_5": partial(painted, "103_5", [PEACH, MAROON], Boards(5, 0, upright=True, seed=71), wood=FINE,
                     patches=drawn.rails(1, ((-4, 5), (59, 68)))),
    "107_2": partial(painted, "107_2", SHIP, Boards(20, 2, seed=72), (0, 1, 2), .07, base=2, patches=drawn.TRANSOM),
    "107_3": partial(painted, "107_3", SHIP, Boards(10, 1, seed=73), (0, 1, 2), base=2, patches=drawn.STERN_EDGE),
    "107_4": partial(painted, "107_4", DOOR, Boards(7, 0, upright=True, seed=74), (0,), patches=drawn.SHIP_DOOR),
    "132_0": partial(painted, "132_0", [Stuff((96, 48, 28), gloss=.18)], Boards(8, 1, seed=75)),
    "289_20": partial(painted, "289_20", [Stuff((96, 48, 28), gloss=.18)], Boards(8, 1, seed=76)),
    "035474": partial(plain, (3, 84, 116), "smooth", .8),
    "trim_dark": partial(trim, (88, 42, 24), 77),
    "trim": partial(trim, (166, 112, 44), 51, .16),
    "trim_pale": partial(trim, (146, 144, 138), 52, .16),
    "spar": partial(trim, (104, 76, 48), 53, 0),
    "gilt": partial(solid_metal, "metal", (180, 132, 52), .55, 54),
    "iron": partial(solid_metal, "iron", (62, 58, 56), .4, 55),
    "rope": partial(rope_skin, 256, 3, (.50, .39, .25), (.12, .08, .045), 56),
}
