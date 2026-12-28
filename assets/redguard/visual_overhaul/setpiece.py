"""Buildings and other set pieces: the source's faces rounded, worn and pushed in and out by their own skins.

See: docs/commentary/assets_redguard_visual_overhaul.md#set-pieces
"""
from dataclasses import dataclass
from functools import lru_cache, partial

import numpy as np
from scipy.ndimage import gaussian_filter, median_filter

from overhaul_build import source_image
from parts import beam, lay_rail
from refine import Shell, chains, crosses, unit
from remodel import Model
from skins import GRAINS, Skin, enlarge, grime, noise, source_pixels, tint

BULGE = .13
#: How much brighter than its source a page is painted, for the shadows baked into the model.
LIFT = 1.12
FINIAL = [(-6, 40), (4, 42), (12, 30), (22, 20), (36, 15), (46, 21), (57, 15), (74, 9), (112, 6), (186, 0)]


def deepened(stem, grain="stone", carve=30.0, gloss=.16, seed=0, scale=8, folder="island", upright=False, dirt=.12):
    """A source page kept as painted, enlarged with half its dither, with real relief.

    Its dark lines become grooves up to `carve` texels deep between nearly flat plates, and `grain` adds what the page
    is too small to show.
    """
    pixels = source_pixels(source_image(stem, folder))
    pixels = (pixels + median_filter(pixels, (3, 3, 1), mode="wrap")) / 2
    shape = tuple(size * scale for size in pixels.shape[:2])
    color = np.dstack([enlarge(pixels[..., i], shape, .55) for i in range(3)])
    light = color.mean(-1)
    form = light - gaussian_filter(light, 7 * scale, mode="wrap")
    form = form / max(np.percentile(np.abs(form), 99), 1e-6)
    form = np.where(form < 0, -np.tanh(-1.5 * form), .35 * np.tanh(2 * form))
    extra = {"upright": True} if upright and grain == "wood" else {}
    tone, relief = GRAINS[grain](shape, seed, **extra)
    skin = Skin(tint(color, tone * (1 + .10 * form) * (1 + .05 * noise(shape, (5, 5), 4, seed + 7))),
                .6 * carve * form + relief, np.full(shape, gloss) + .08 * (tone - 1))
    grime(skin, dirt, seed + 9)
    skin.color *= LIFT * pixels.mean() / skin.color.mean()
    return skin


def plain(color, grain="stone", gloss=.15, seed=0, size=512):
    """A page of one material, for faces the source only gives a flat color, and for added parts."""
    shape = (size, size)
    tone, relief = GRAINS[grain](shape, seed)
    paint = np.broadcast_to(np.array(color, float) / 255, (*shape, 3))
    return grime(Skin(tint(paint, tone), relief, np.full(shape, gloss)), .2, seed + 3)


def page_skins(table):
    """{page: painter} from {page: `deepened` arguments}."""
    return {page: partial(deepened, page, **how) for page, how in table.items()}


def boxed(shell, pages, onto, size=256.0):
    """`shell` with the faces of flat-colored `pages` drawn with `onto`, mapped flat along the axis each one faces."""
    chosen = np.flatnonzero(np.isin(shell.page, pages))
    uv, page = shell.uv.copy(), shell.page.astype("<U24")
    spots = shell.points[shell.faces[chosen]]
    facing = np.abs(crosses(shell.points, shell.faces[chosen])).argmax(1)
    for axis, (across, down) in enumerate(((1, 2), (0, 2), (0, 1))):
        on = facing == axis
        uv[chosen[on]] = np.dstack([spots[on][:, :, across], -spots[on][:, :, down]]) / size
    page[chosen] = onto
    return Shell(shell.points, shell.faces, uv, page)


def pinned(fine, shell, height, reach=6.0):
    """`height` with the corners near `shell`'s open edges held still, where another model may meet them."""
    corners = fine.points[fine.faces.ravel()]
    for start, end in shell.points[shell.open_edges()]:
        share = np.clip((corners - start) @ (end - start) / ((end - start) @ (end - start)), 0, 1)
        height[np.linalg.norm(corners - start - share[:, None] * (end - start), axis=1) < reach] = 0
    return height


@lru_cache(None)
def relief_of(painter):
    """The (Skin, mean height, height range) `painter` paints, once per process."""
    skin = painter()
    return skin, skin.height.mean(), max(np.ptp(skin.height), 1e-6)


def pushed(fine, shell, skins, depth):
    """`fine` pushed in and out by its skins' own height, `depth` ({page: units from lowest to highest})."""
    height = np.zeros(len(fine.faces) * 3)
    for page, deep in depth.items():
        on = np.repeat(fine.page == page, 3)
        if on.any():
            skin, mean, extent = relief_of(skins[page])
            height[on] = (skin.sample(fine.uv.reshape(-1, 2)[on]) - mean) / extent * deep
    return fine.displaced(pinned(fine, shell, height))


def dressed(shell, skins, depth, longest=34.0, crease=0.0, wear=.4, hold=()):
    """The faces split, rounded under `crease` degrees but on the pages `hold`, worn, and skins pushed out."""
    fine = shell.rounded(crease, .8, longest, BULGE, hold) if crease else shell.split(longest)
    return pushed(fine.softened(2, wear, 40), shell, skins, depth)


def add_faces(model, fine, crease=50, stain=.07):
    """Every page of `fine`, weathered in broad patches."""
    place = fine.points[fine.faces.ravel()]
    tone = 1 - stain + stain * np.sin(place[:, 1] / 170 + 1.3 * np.sin(place[:, 2] / 210) + place[:, 0] / 260)
    for page in np.unique(fine.page):
        on = np.repeat(fine.page == page, 3)
        model.add(page, fine.on(page).rows(crease), tone[on])


def simplified(line, off=2.5):
    """`line` with only the points it needs to stay within `off` units of itself."""
    if len(line) < 3:
        return line
    way = line[-1] - line[0]
    share = np.clip((line - line[0]) @ way / max(way @ way, 1e-9), 0, 1)
    gap = np.linalg.norm(line - line[0] - share[:, None] * way, axis=1)
    far = int(gap.argmax())
    if gap[far] < off:
        return line[[0, -1]]
    return np.concatenate([simplified(line[:far + 1], off)[:-1], simplified(line[far:], off)])


def straight(lines, turn=35.0, off=2.5):
    """`lines` cut wherever they turn more than `turn` degrees, so a molding meets the next one at a real corner."""
    out, limit = [], np.cos(np.radians(turn))
    for line in (simplified(line, off) for line in lines):
        way = unit(np.diff(line, axis=0))
        cuts = np.flatnonzero((way[1:] * way[:-1]).sum(1) < limit) + 1
        out += [line[low:high + 1] for low, high in zip(np.r_[0, cuts], np.r_[cuts, len(line) - 1])]
    return out


def molding(model, skin, shell, first, second=None, shape=(8.0, 7.0), least=40.0):
    """Cut moldings along every line where a page in `first` meets one in `second` (any other when None)."""
    others = tuple(np.setdiff1d(shell.page, first)) if second is None else second
    lay_rail(model, skin, straight(shell.border(first, others)), beam(*shape), least, 40.0)


def arrises(shell, pages, crease=50.0, turn=35.0, off=2.5):
    """The world lines along which two faces of `pages` meet at more than `crease` degrees."""
    part = shell.on(*pages)
    apart = {tuple(edge) for edge in part.open_edges()}
    return straight([part.points[line] for line in chains([e for e in part.sharp(crease) if tuple(e) not in apart])], turn, off)


def painted_lines(shell, page, axis, spot):
    """World lines where `page` draws its texture line at `spot` along `axis` (0 across, 1 down), in every repeat."""
    if page not in shell.page:
        return []
    place = shell.on(page).uv[:, :, axis]
    shifts = np.arange(np.floor(place.min() - spot), np.ceil(place.max() - spot) + 1)
    return [line for shift in shifts for line in shell.contour(page, lambda uv, at=spot + shift: uv[:, axis] - at)]


@dataclass(frozen=True)
class Band:
    """A molding a page only paints: its page, texture axis (0 across, 1 down) and lines, its skin and half sizes."""

    page: str
    axis: int
    spots: tuple
    skin: str
    shape: tuple = (5.0, 5.0)


def piece(shell, skins, bands=(), crease=0.0, deep=6.0, flat=None, wear=.4, joins=(), hold=()):
    """A whole set piece: worn, rounded under `crease`, its skins in relief and its painted `bands` made real.

    Relief and detail shrink with small models. `flat` is the skin flat-colored pages get when they have none of their
    own; `joins` are (skin, first pages, second pages, shape) moldings along the lines where pages meet; the pages in
    `hold` are not rounded.
    """
    model, size = Model(), np.linalg.norm(np.ptp(shell.points, axis=0))
    share = min(1.0, size / 1200)
    bare = [page for page in np.unique(shell.page) if page not in skins]
    shell = boxed(shell, bare, flat) if bare else shell
    fine = dressed(shell, skins, dict.fromkeys(np.unique(shell.page), deep * share), 12 + 22 * share, crease, wear, hold)
    smooth = shell.rounded(crease, .8, 12 + 22 * share, BULGE, hold) if crease else shell
    for band in bands:
        lines = [line for spot in band.spots for line in painted_lines(smooth, band.page, band.axis, spot)]
        lay_rail(model, band.skin, straight(lines), beam(*band.shape), 24, 30)
    for skin, first, second, shape in joins:
        molding(model, skin, smooth, first, second, shape)
    add_faces(model, fine)
    return model
