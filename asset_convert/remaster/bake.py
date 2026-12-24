"""Paint the coats of a layered material onto one mesh's own texture page: color, bumps, shine and metal.

See: docs/commentary/asset_convert_remaster.md#layers
"""
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import numpy as np

from asset_convert.remaster.game_files import UNIT_CM, is_linear, texture_pixels
from asset_convert.remaster.layers import Coat, Grain, Mask, Tiling
from asset_convert.remaster.materials import GRAY, linear, overlaid, srgb
from asset_convert.remaster.virtual_texture import VirtualTexture, is_virtual

#: Pixels for each unit of a mesh, and the least and most a page is wide or high.
DENSITY, LEAST_SIDE, MOST_SIDE = 6, 64, 1024
#: Pixels kept free around a patch, and how far its color is carried on past its edge for the smaller mips.
ROOM, MARGIN = 4, 8
#: How much smaller patches that do not fit a page are tried next.
SHRINK = 0.94
#: The most a patch's scale may differ from the whole mesh's: one drawn as a line on the uv map has none of its own.
ODD_SCALE = 4
#: Triangles of this many units or less are not painted.
SPECK = 1e-9
#: The linear light of each sRGB byte.
LIGHT = linear(np.arange(256) / 255).astype(np.float32)


# ----------------------------------------------------------------------------
#  The page
# ----------------------------------------------------------------------------

@dataclass
class Page:
    """What lies under each painted pixel: its place on the tiling textures and on the mask, its height in centimeters,
    and the turn from the first map's bumps to the page's; `at` are the pixels, of a page `size` high and wide, `step`
    and `mask_step` how far the two places move from one to the next, `radius` the mesh's in centimeters."""

    size: tuple
    at: tuple
    tiled: np.ndarray
    mask: np.ndarray
    height: np.ndarray
    turn: np.ndarray
    step: float
    mask_step: float
    radius: float


def page_layout(rows: np.ndarray, triangles: np.ndarray) -> tuple:
    """((page height, width) in pixels, the vertices' places on it in pixels) for mesh `rows`: the patches of its second
    uv map, each as large as it is on the mesh, laid side by side."""
    patch = _patches(rows, triangles)
    owner = patch[triangles[:, 0]]
    a, b, c = (rows[triangles[:, i], :3] for i in range(3))
    count = patch.max() + 1
    real = np.bincount(owner, np.linalg.norm(np.cross(b - a, c - a), axis=1), count)
    drawn = np.bincount(owner, np.abs(_cross(rows[:, 8:10], triangles)), count)
    usual = np.sqrt(real.sum() / max(drawn.sum(), 1e-12))
    scale = np.clip(np.sqrt(real / np.maximum(drawn, 1e-12)), usual / ODD_SCALE, usual * ODD_SCALE)
    places = rows[:, 8:10] * scale[patch][:, None]
    low, high = np.full((count, 2), np.inf), np.full((count, 2), -np.inf)
    np.minimum.at(low, patch, places)
    np.maximum.at(high, patch, places)
    places, spans = places - low[patch], high - low
    lying = spans[:, 0] < spans[:, 1]
    places[lying[patch]] = places[lying[patch]][:, ::-1]
    spans[lying] = spans[lying][:, ::-1]
    density = DENSITY
    while True:
        for width in (2 ** n for n in range(int(np.log2(LEAST_SIDE)), int(np.log2(MOST_SIDE)) + 1)):
            corners, height = _shelves(np.ceil(spans * density).astype(int) + 2 * ROOM, width)
            if height <= width:
                return (max(LEAST_SIDE, 2 ** int(np.ceil(np.log2(height)))), width), places * density + corners[patch] + ROOM
        density *= SHRINK


def _patches(rows: np.ndarray, triangles: np.ndarray) -> np.ndarray:
    """The number of the patch each vertex is on: triangles that share an edge on the mesh and on its second uv map."""
    _, spot = np.unique(np.round(rows[:, [0, 1, 2, 8, 9]], 4), axis=0, return_inverse=True)
    spot = spot.reshape(-1)
    above = list(range(spot.max() + 1))

    def top(number):
        """The spot that stands for `number`'s patch."""
        while above[number] != number:
            above[number] = number = above[above[number]]
        return number

    for a, b, c in spot[triangles].tolist():
        above[top(b)] = above[top(c)] = top(a)
    tops = np.array([top(n) for n in range(len(above))])[spot]
    return np.unique(tops, return_inverse=True)[1].reshape(-1)


def _shelves(spans: np.ndarray, width: int) -> tuple:
    """(the corner of each patch, the height filled) with patches of `spans` pixels set in rows on a page `width` wide,
    highest first; a height past every page when one is wider."""
    if spans[:, 0].max() > width:
        return spans, MOST_SIDE * MOST_SIDE
    corners, x, y, row = np.zeros_like(spans), 0, 0, 0
    for number in np.argsort(-spans[:, 1], kind='stable'):
        if x + spans[number, 0] > width:
            x, y, row = 0, y + row, 0
        corners[number] = x, y
        x, row = x + spans[number, 0], max(row, spans[number, 1])
    return corners, y + row


def _cross(places: np.ndarray, triangles: np.ndarray) -> np.ndarray:
    """Twice the signed area of each triangle on the page."""
    a, b, c = (places[triangles[:, i]] for i in range(3))
    return (b - a)[:, 0] * (c - a)[:, 1] - (b - a)[:, 1] * (c - a)[:, 0]


def page_of(rows: np.ndarray, triangles: np.ndarray, size: tuple, places: np.ndarray) -> Page:
    """The Page of a mesh laid out by `page_layout`: for each pixel, the triangle whose patch is drawn there last."""
    owner, spots = np.full(size, -1), places - 0.5
    twice = _cross(spots, triangles)
    corners = spots[triangles]
    first, last = np.ceil(corners.min(1)).astype(int), np.floor(corners.max(1)).astype(int)
    for number in np.flatnonzero(np.abs(twice) > SPECK):
        (x0, y0), (x1, y1) = first[number], last[number]
        grid = np.stack(np.meshgrid(np.arange(x0, x1 + 1), np.arange(y0, y1 + 1)), -1)
        inside = (_weights(corners[number], twice[number], grid) >= -1e-6).all(-1)
        owner[y0:y1 + 1, x0:x1 + 1][inside] = number
    y, x = np.nonzero(owner >= 0)
    mine = owner[y, x]
    weight = _weights(corners[mine], twice[mine], np.stack([x, y], -1))
    under = np.einsum('ij,ijk->ik', weight, rows[triangles[mine]][:, :, [2, 6, 7, 8, 9]])
    steps = [float(np.sqrt(np.median(np.abs(_cross(rows[:, at:at + 2], triangles)[mine] / twice[mine])))) for at in (6, 8)]
    middle = (rows[:, :3].min(0) + rows[:, :3].max(0)) / 2
    radius = float(np.linalg.norm(rows[:, :3] - middle, axis=1).max()) * UNIT_CM
    return Page(size, (y, x), under[:, 1:3], under[:, 3:5], (under[:, 0] - middle[2]) * UNIT_CM, _turns(rows, triangles, places)[mine],
                *steps, radius)


def _weights(corners: np.ndarray, twice, points: np.ndarray) -> np.ndarray:
    """The share of each corner in `points` on a triangle, [..., 3]."""
    a, b, c = (corners[..., i, :] for i in range(3))
    along, down = points[..., 0], points[..., 1]

    def share(p, q):
        """The share of the corner across from the side p-q."""
        return ((q[..., 0] - p[..., 0]) * (down - p[..., 1]) - (q[..., 1] - p[..., 1]) * (along - p[..., 0])) / twice

    return np.stack([share(b, c), share(c, a), share(a, b)], -1)


def _turns(rows: np.ndarray, triangles: np.ndarray, places: np.ndarray) -> np.ndarray:
    """[triangles, 2, 2]: what carries bumps lit along the first uv map to the directions of `places`."""
    first, second = (_directions(rows[:, :3], triangles, uv) for uv in (rows[:, 6:8], places))
    return np.einsum('nik,njk->nij', second, first)


def _directions(points: np.ndarray, triangles: np.ndarray, uv: np.ndarray) -> np.ndarray:
    """[triangles, 2, 3]: where on the mesh the map `uv` runs along and down, square to each other."""
    a, b, c = (points[triangles[:, i]] for i in range(3))
    one, two = b - a, c - a
    down = [(uv[triangles[:, i]] - uv[triangles[:, 0]])[:, 1:] for i in (1, 2)]
    sign = np.where(_cross(uv, triangles) < 0, -1.0, 1.0)[:, None]
    along = _unit((one * down[1] - two * down[0]) * sign)
    return np.stack([along, _unit(np.cross(np.cross(one, two), along)) * sign], 1)


def _unit(vectors: np.ndarray) -> np.ndarray:
    """`vectors` at length 1."""
    return vectors / np.maximum(np.linalg.norm(vectors, axis=-1, keepdims=True), 1e-12)


# ----------------------------------------------------------------------------
#  Textures under the page
# ----------------------------------------------------------------------------

@lru_cache(maxsize=24)
def _pixels(file: Path, side: int) -> tuple:
    """(a texture's RGBA bytes, whether its color is sRGB)."""
    return texture_pixels(file, side), not is_linear(file)


def _light(pixels: np.ndarray, colored: bool) -> np.ndarray:
    """RGBA bytes [n, 4] as 0 to 1, a `colored` one's color as linear light."""
    light = pixels.astype(np.float32) / 255
    if colored:
        light[:, :3] = LIGHT[pixels[:, :3]]
    return light


def sampled(file: Path, places: np.ndarray, step: float) -> np.ndarray:
    """RGBA of the texture `file` at `places`, which lie `step` apart, repeated past its edges."""
    pixels, colored = _pixels(file, 2 ** int(np.clip(np.ceil(np.log2(1 / max(step, 1e-6))), 4, 12)))
    height, width = pixels.shape[:2]
    x, y = (places[:, i] * size - 0.5 for i, size in enumerate((width, height)))
    left, top = np.floor(x).astype(int), np.floor(y).astype(int)
    fx, fy = (x - left)[:, None].astype(np.float32), (y - top)[:, None].astype(np.float32)
    upper, lower = (_light(pixels[(top + i) % height, left % width], colored) * (1 - fx)
                    + _light(pixels[(top + i) % height, (left + 1) % width], colored) * fx for i in range(2))
    return upper * (1 - fy) + lower * fy


def _from_sheet(file: Path, places: np.ndarray, step: float) -> np.ndarray:
    """RGBA of the mask texture `file` at `places`, whose whole numbers count the squares of a virtual one."""
    if not is_virtual(file):
        return sampled(file, places, step)
    sheet = VirtualTexture(file)
    finest = sheet.size[0] / sheet.blocks[0] * step
    mip = int(np.clip(np.floor(np.log2(max(finest, 1e-6))), 0, sheet.mips - 1))
    width, height = (max(1, side >> mip) for side in sheet.size)
    x, y = ((places[:, i] / sheet.blocks[i] % 1) * size - 0.5 for i, size in enumerate((width, height)))
    left, top = (np.clip(np.floor(v).astype(int), 0, size - 2) for v, size in ((x, width), (y, height)))
    pixels, column, row = sheet.window(mip, left.min(), top.min(), left.max() + 2, top.max() + 2)
    fx, fy = (np.clip(v - low, 0, 1)[:, None].astype(np.float32) for v, low in ((x, left), (y, top)))
    upper, lower = (pixels[top - row + i, left - column] * (1 - fx) + pixels[top - row + i, left - column + 1] * fx
                    for i in range(2))
    return (upper * (1 - fy) + lower * fy) / 255


class Painter:
    """Paints coats over one Page; `files` are the unpacked textures by package name in lower case."""

    def __init__(self, page: Page, files: dict):
        """Paint on `page`."""
        self.page, self.files = page, files

    def tiled(self, texture: str, tiling: Tiling) -> np.ndarray:
        """The tiling texture's RGBA under each pixel."""
        turn = np.radians(tiling.turn)
        places = self.page.tiled * tiling.repeat + np.array(tiling.shift) - 0.5
        around = np.array(((np.cos(turn), -np.sin(turn)), (np.sin(turn), np.cos(turn))))
        step = self.page.step * float(np.sqrt(abs(np.prod(tiling.repeat))))
        return sampled(self.files[texture.lower()], places @ around.T + 0.5, step)

    def grain(self, grain: Grain) -> np.ndarray:
        """How much of a mask `grain` leaves at each pixel, before its power."""
        return self.tiled(grain.texture, grain.tiling) @ np.array(grain.channel, np.float32)

    def mask(self, mask: Mask, alpha) -> np.ndarray:
        """(how far a coat covers each pixel, the same before its detail), for a coat of the given `alpha`."""
        if mask.rise:
            shown = self._rise(mask.rise) * mask.channel[0]
        else:
            sheet = _from_sheet(self.files[mask.sheet.lower()], self.page.mask, self.page.mask_step)
            shown = sheet @ np.array(mask.channel, np.float32)
        if mask.cut and alpha is not None:
            shown = shown * (mask.cut[0] + (mask.cut[1] - mask.cut[0]) * alpha)
        plain = mask.power * contrasted(shown, mask.contrast)
        cover = mask.opacity * np.clip(plain, 0, 1)
        if mask.twice:
            cover = mask.power * contrasted(cover, mask.contrast)
        if mask.breakup:
            holes = contrasted(np.clip(self.grain(mask.breakup), mask.breakup.least, 1), mask.breakup.contrast) ** 2
            broken = holes * plain * mask.breakup.power if mask.breakup.multiplied else (holes * mask.breakup.power + plain) * plain
            cover = mask.opacity * np.clip(broken, 0, 1)
        before = cover
        if mask.detail:
            detail = mask.detail
            fine = detail.power * np.clip(contrasted(self.grain(detail), detail.contrast), detail.least, 1)
            cover = _within(overlaid(cover, fine), detail)
        return cover, before

    def _rise(self, rise) -> np.ndarray:
        """The mask by height at each pixel."""
        height = ((self.page.height - rise.shift) / min(1 - rise.radius * self.page.radius, -1e-3) + 1) / 2
        shown = np.clip(rise.strength * np.maximum(height, 0) ** rise.contrast, 0, 1)
        noise = contrasted(self.grain(rise.noise), rise.noise.contrast) ** rise.noise.power * rise.noise_strength
        return _within(overlaid(shown, noise), rise.noise)

    def color(self, coat: Coat) -> tuple:
        """(the linear color, the alpha or None) a coat's texture paints at each pixel; its flat color without one."""
        if not coat.color:
            return np.broadcast_to(np.array(coat.flat, np.float32), (len(self.page.tiled), 3)), None
        shown = self.tiled(coat.color, coat.tiling)
        color, alpha = shown[:, :3], shown[:, 3]
        if coat.tint:
            color = color + (overlaid(color, np.array(coat.tint, np.float32)) - color) * coat.tint_amount
        color = color * coat.multiply * (1 - coat.fuzz)
        color = color + (color @ np.array(GRAY, np.float32)[:, None] - color) * coat.desaturation
        return (color * self._varied(coat.varied) if coat.varied else color), alpha

    def _varied(self, varied: tuple) -> np.ndarray:
        """What a color that varies by where the thing stands is multiplied by on average."""
        tint, texture, channel, contrast, most, strength = varied
        pixels, colored = _pixels(self.files[texture.lower()], 256)
        shown = _light(pixels.reshape(-1, 4), colored) @ np.array(channel, np.float32)
        share = np.clip(strength * np.clip(contrasted(shown, contrast), 0, most), 0, 1).mean()
        return 1 + (np.array(tint, np.float32) - 1) * share

    def bumps(self, coat: Coat) -> tuple:
        """(bumps along and down the first uv map, roughness, metal) of a coat at each pixel."""
        if not coat.normal:
            return np.zeros((len(self.page.tiled), 2), np.float32), coat.rough[1], coat.metal[1]
        shown = self.tiled(coat.normal, coat.tiling)
        turn = np.radians(coat.tiling.turn)
        back = np.array(((np.cos(turn), np.sin(turn)), (-np.sin(turn), np.cos(turn))))
        bumps = (shown[:, :2] * 2 - 1) @ back.T * coat.bump
        if coat.relief:
            texture, tiling, strength = coat.relief
            bumps = bumps + (self.tiled(texture, tiling)[:, :2] * 2 - 1) * strength
        metal = coat.metal[0] + (coat.metal[1] - coat.metal[0]) * (shown[:, 3] if coat.metal_map else 1.0)
        return bumps, coat.rough[0] + (coat.rough[1] - coat.rough[0]) * shown[:, 2], metal


def contrasted(value: np.ndarray, contrast: float) -> np.ndarray:
    """`value` of 0 to 1 stretched by `contrast` about its middle."""
    return np.clip(value * (1 + 2 * contrast) - contrast, 0, 1)


def _within(value: np.ndarray, grain: Grain) -> np.ndarray:
    """`value` with everything `grain.reach` below its threshold cut off."""
    return np.clip((grain.alpha - 1 + value) / np.clip(grain.reach, 1e-3, 1) + 1, 0, 1)


# ----------------------------------------------------------------------------
#  Painting
# ----------------------------------------------------------------------------

def painted(coats: list, page: Page, files: dict) -> tuple:
    """(color, bumps with shine as alpha, metal) images, RGB(A) of 0 to 255, of `coats` on `page`."""
    painter = Painter(page, files)
    color, _ = painter.color(coats[0])
    bumps, rough, metal = painter.bumps(coats[0])
    for coat in coats[1:]:
        own, alpha = painter.color(coat)
        cover, before = painter.mask(coat.mask, alpha)
        if coat.flat_below:
            own = np.array(coat.flat_below, np.float32) + (own - np.array(coat.flat_below, np.float32)) * (cover * before)[:, None]
        own_bumps, own_rough, own_metal = painter.bumps(coat)
        wide = cover[:, None]
        if coat.dirt:
            mixed = overlaid(color, own) if coat.overlay else color * own
            color = color + (own + (mixed - own) * coat.amount - color) * wide
            rough = rough + (rough * own_rough - rough) * cover
        else:
            color, rough, metal = color + (own - color) * wide, rough + (own_rough - rough) * cover, metal + (own_metal - metal) * cover
        if coat.normal:
            bumps = bumps + (own_bumps if coat.bumps_add else own_bumps - bumps) * wide
    return _images(page, color, bumps, rough, metal)


def _images(page: Page, color, bumps, rough, metal) -> tuple:
    """The painted values as images, carried on past the patches' edges."""
    count = len(page.tiled)
    bumps = np.einsum('nij,nj->ni', page.turn, bumps)
    normal = _unit(np.hstack([bumps, np.ones((count, 1))]))
    rough, metal = (np.clip(np.broadcast_to(v, (count,)), 0, 1) for v in (rough, metal))
    values = np.hstack([srgb(np.clip(color, 0, 1)) * 255, (normal + 1) * 127.5, rough[:, None], metal[:, None]])
    whole = np.zeros((*page.size, values.shape[1]), np.float32)
    whole[page.at] = values
    known = np.zeros(page.size, bool)
    known[page.at] = True
    whole = _carried_on(whole, known)
    return whole[..., :3], whole[..., 3:6], whole[..., 6], whole[..., 7]


def _carried_on(image: np.ndarray, known: np.ndarray) -> np.ndarray:
    """`image` with the pixels beside `known` ones filled from them, MARGIN deep, and the rest with the mean."""
    image[~known] = image[known].mean(0) if known.any() else 0
    for _ in range(MARGIN):
        for axis, way in ((0, 1), (0, -1), (1, 1), (1, -1)):
            beside, there = np.roll(image, way, axis), np.roll(known, way, axis) & ~known
            image[there] = beside[there]
            known = known | there
    return image
