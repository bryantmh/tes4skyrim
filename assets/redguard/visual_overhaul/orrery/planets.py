"""The orrery's worlds: polished globes whose swirls, seas and channels take every color the source's page gives them."""
import numpy as np
from scipy.ndimage import gaussian_filter, map_coordinates

from overhaul_build import source_image
from skins import Skin, source_pixels

#: Shades from dark to light, and hues at each shade.
SHADES, HUES = 96, 24


def globe(size):
    """The (size, 2*size, 3) directions of an even map of a sphere."""
    down, across = np.meshgrid(np.pi * (np.arange(size) + .5) / size, np.pi * np.arange(2 * size) / size, indexing="ij")
    return np.dstack([np.sin(down) * np.cos(across), np.sin(down) * np.sin(across), np.cos(down)])


def cloud(ways, cells, octaves, seed, stretch=1.0):
    """Smooth noise about 0 in space at the places `ways`, so no seam shows; `stretch` over 1 lays it in bands."""
    rng, total = np.random.default_rng(seed), np.zeros(ways.shape[:2])
    for octave in range(octaves):
        grid = gaussian_filter(rng.normal(size=(24, 24, 24)), .7, mode="wrap")
        spots = (ways * (1, 1, stretch) * cells * 2 ** octave).reshape(-1, 3).T + 7.3 * (octave + 1)
        total += (map_coordinates(grid / grid.std(), spots % 24, order=1, mode="grid-wrap") * .62 ** octave).reshape(total.shape)
    return total / total.std()


def swirled(ways, amount, seed):
    """The places `ways` pushed about, as slow currents draw a marble's colors out."""
    return ways + amount * np.dstack([cloud(ways, 2.4, 4, seed + axis) for axis in range(3)])


def ranked(values):
    """Each value's share of the ones below it, 0 to 1."""
    order = np.empty(values.size)
    order[np.argsort(values, axis=None)] = np.arange(values.size) / values.size
    return order.reshape(values.shape)


def palette(stem):
    """(SHADES, HUES, 3) colors of a page: every shade from dark to light, each from its coolest to its warmest."""
    pixels = source_pixels(source_image(stem)).reshape(-1, 3)
    rows = np.array_split(pixels[np.argsort(pixels.mean(1))], SHADES)
    table = np.stack([np.stack([part.mean(0) for part in np.array_split(row[np.argsort(row[:, 0] - row[:, 2])], HUES)]) for row in rows])
    return np.dstack([gaussian_filter(table[..., i], (1.5, 1.5), mode="nearest") for i in range(3)])


def world(stem, swirl=.35, bands=1.0, channels=0.0, sparks=0.0, size=1024, seed=0):
    """A globe in the colors of page `stem`.

    `bands` stretches its currents, `channels` cuts bright rivers with dark banks, `sparks` scatters lights.
    """
    ways = globe(size)
    drawn = swirled(ways, swirl, seed)
    shade, hue, course = cloud(drawn, 3.2, 7, seed + 11, bands), cloud(drawn, 2.6, 6, seed + 12, bands), cloud(drawn, 1.8, 2, seed + 13)
    river, bank = np.exp(-(course / .07) ** 2), np.exp(-((np.abs(course) - .17) / .07) ** 2)
    shade = shade + channels * (1.6 * river - 1.1 * bank)
    places = ranked(shade) * (SHADES - 1), ranked(hue) * (HUES - 1)
    color = np.dstack([map_coordinates(layer, places, order=1) for layer in np.moveaxis(palette(stem), -1, 0)])
    if sparks:
        lit = np.clip((cloud(ways, 34, 2, seed + 14) - 2.2) * sparks, 0, 1)[..., None]
        color = color * (1 - lit) + np.array((1.0, .82, .6)) * lit
    height = 1.6 * gaussian_filter(shade, 3) + 3.0 * channels * river
    return Skin(color, height, np.full(height.shape, .8, np.float32))
