"""Large color, height and gloss maps, and the noise, grains, wear and dirt they are painted with.

See: docs/commentary/assets_redguard_visual_overhaul.md
"""
from dataclasses import dataclass

import numpy as np
from PIL import Image
from scipy.ndimage import gaussian_filter, map_coordinates


@dataclass
class Skin:
    """One texture set of one size: sRGB color 0..1, height in texels, gloss 0..1, and the light it gives off, if any."""

    color: np.ndarray
    height: np.ndarray
    gloss: np.ndarray
    light: np.ndarray = None

    def images(self):
        """(color image, normal image with gloss in alpha); green grows down the image, as Skyrim expects."""
        down = np.roll(self.height, -1, 0) - np.roll(self.height, 1, 0)
        across = np.roll(self.height, -1, 1) - np.roll(self.height, 1, 1)
        normal = np.stack([-across / 2, -down / 2, np.ones_like(down)], -1)
        normal /= np.linalg.norm(normal, axis=-1, keepdims=True)
        packed = np.dstack([normal * .5 + .5, np.clip(self.gloss, .02, .98)])
        return (Image.fromarray((np.clip(self.color, 0, 1) * 255).astype(np.uint8)),
                Image.fromarray((packed * 255).round().astype(np.uint8), "RGBA"))

    def sample(self, uv):
        """The height at wrapped `uv` (n,2), in texels."""
        rows, cols = self.height.shape
        place = np.stack([uv[:, 1] * rows, uv[:, 0] * cols])
        return map_coordinates(self.height, place, order=1, mode="grid-wrap")


@dataclass
class Stuff:
    """A material found in a source texture: its reference color, how it is grained, its height and its gloss."""

    ref: tuple
    grain: str = "wood"
    lift: float = 0.0
    gloss: float = .3
    paint: tuple = None


def noise(shape, cells, octaves=4, seed=0, gain=.55):
    """Tiling noise about 0 (roughly -1..1); `cells` is the lattice size (rows, columns) of the first octave."""
    rng, total = np.random.default_rng(seed), np.zeros(shape, np.float32)
    weight = 1.0
    for level in range(octaves):
        lattice = rng.standard_normal([max(1, int(c)) * 2 ** level for c in cells])
        if max(lattice.shape[0] / shape[0], lattice.shape[1] / shape[1]) > .6:
            break
        axes = [np.arange(n) * m / n for n, m in zip(shape, lattice.shape)]
        spots = np.stack(np.meshgrid(*axes, indexing="ij"))
        total += weight * map_coordinates(lattice, spots, order=3, mode="grid-wrap").astype(np.float32)
        weight *= gain
    return total / max(total.std() * 2, 1e-6)


def grid(shape):
    """(u, v) at every texel, 0..1 across and down."""
    v, u = np.meshgrid((np.arange(shape[0]) + .5) / shape[0], (np.arange(shape[1]) + .5) / shape[1], indexing="ij")
    return u, v


def step(low, high, value):
    """0 at `low`, 1 at `high`, smooth between; either order."""
    t = np.clip((value - low) / (high - low), 0, 1)
    return t * t * (3 - 2 * t)


def tint(color, amount):
    """Multiply a color map by a per-texel amount."""
    return color * np.asarray(amount)[..., None]


def blend(first, second, amount):
    """Mix two color maps (or a map and one color) by a per-texel amount."""
    amount = np.asarray(amount)[..., None]
    return first * (1 - amount) + np.asarray(second) * amount


def wood_grain(shape, seed=0, upright=False):
    """(tone, height) of timber: long fibers with darker pores, running across or, if `upright`, down."""
    size = shape[::-1] if upright else shape
    warp = noise(size, (4, 3), 3, seed + 5) * size[0] * .012
    fiber = noise(size, (size[0] // 14, 3), 3, seed, .7)
    pores = noise(size, (size[0] // 5, 14), 1, seed + 1)
    rows, cols = np.indices(size)
    fiber = map_coordinates(fiber, [rows + warp, cols], order=1, mode="grid-wrap")
    pores = map_coordinates(pores, [rows + warp, cols], order=1, mode="grid-wrap")
    cracks = step(.95, 1.5, pores)
    tone = 1 + .13 * fiber + .06 * pores - .30 * cracks
    height = .5 * fiber + .25 * pores - 1.6 * cracks
    return (tone.T, height.T) if upright else (tone, height)


def cloth_grain(shape, seed=0):
    """(tone, height) of coarse woven cloth with soft creases."""
    rows, cols = np.indices(shape)
    weave = .5 * (np.sin(rows * np.pi / 2.5) * np.sin(cols * np.pi / 2.5))
    crease = noise(shape, (5, 5), 4, seed)
    return 1 + .05 * crease + .05 * weave + .04 * noise(shape, (60, 60), 2, seed + 1), 2.2 * crease + .5 * weave


def metal_grain(shape, seed=0):
    """(tone, height) of hammered, slightly pitted metal."""
    dents, pits = noise(shape, (14, 14), 3, seed), noise(shape, (70, 70), 2, seed + 1)
    return 1 + .12 * dents - .12 * step(.7, 1.4, pits), .9 * dents - .8 * step(.7, 1.4, pits)


def stone_grain(shape, seed=0):
    """(tone, height) of weathered stone: broad lumps, pits and fine grit."""
    lumps, grit = noise(shape, (6, 6), 6, seed, .62), noise(shape, (90, 90), 2, seed + 1)
    pits = step(.75, 1.5, noise(shape, (26, 26), 4, seed + 2))
    return 1 + .14 * lumps + .05 * grit - .22 * pits, 5 * lumps + .5 * grit - 4 * pits


def smooth_grain(shape, seed=0):
    """(tone, height) of glass or lacquer: nearly even."""
    return 1 + .05 * noise(shape, (4, 4), 2, seed), .2 * noise(shape, (6, 6), 2, seed + 1)


GRAINS = {"wood": wood_grain, "cloth": cloth_grain, "metal": metal_grain, "stone": stone_grain, "smooth": smooth_grain}


def source_pixels(image):
    """A source texture as an sRGB (rows, columns, 3) array 0..1."""
    return np.asarray(image.convert("RGB"), np.float32) / 255


def enlarge(field, shape, blur=0.0):
    """A wrapped low-resolution field, blurred and resampled to `shape`."""
    field = gaussian_filter(field, blur, mode="wrap") if blur else field
    axes = [(np.arange(n) + .5) * m / n - .5 for n, m in zip(shape, field.shape)]
    return map_coordinates(field, np.stack(np.meshgrid(*axes, indexing="ij")), order=3, mode="grid-wrap")


@dataclass
class Boards:
    """How a page is divided into boards (boats/timber.py): board count, butt joints per board, gap width, direction, and nails."""

    count: int
    joints: int = 1
    gap: float = .045
    upright: bool = False
    nails: bool = True
    seed: int = 0


def grime(skin, amount=.25, seed=0, color=(.09, .075, .055)):
    """Dirt settled in the low places of the relief, in patches."""
    low = step(.3, -1.2, (skin.height - gaussian_filter(skin.height, 14, mode="wrap")) / 2)
    patch = .5 + .5 * np.clip(noise(skin.height.shape, (5, 5), 4, seed), -1, 1)
    skin.color = blend(skin.color, color, amount * (.55 * low + .45 * patch))
    return skin


def rope_skin(size=256, strands=3, light=(.52, .40, .25), dark=(.10, .06, .03), seed=0):
    """Twisted rope that tiles both ways: across runs around the rope, down runs along it."""
    shape = (size, size)
    u, v = grid(shape)
    turn = np.mod(u * strands + v * strands, 1)
    bulge = np.sqrt(np.clip(1 - (2 * turn - 1) ** 2, 0, 1))
    fiber = np.sin(2 * np.pi * (u * strands * 6 - v * strands * 3)) * .5 + noise(shape, (40, 40), 2, seed)
    tone = np.clip((.15 + .85 * bulge ** .8) * (1 + .13 * fiber), 0, 1.2)
    color = blend(np.broadcast_to(np.array(dark), (*shape, 3)), light, tone)
    return Skin(color, size * .05 * bulge + .8 * fiber, .12 + .1 * bulge)
