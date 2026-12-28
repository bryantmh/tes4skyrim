"""The gilded ornaments the source paints in a few texels, drawn again as carved relief.

See: docs/commentary/assets_redguard_visual_overhaul.md#scanned-materials
"""
import numpy as np

from skins import noise, step


def domed(distance, radius):
    """The height 0..1 of a round bead or strand of `radius`, `distance` from its middle."""
    return np.sqrt(np.clip(1 - (distance / radius) ** 2, 0, 1))


def wreath(x, y):
    """(relief 0..1, which color) of a wreath of gilded beads with leaves inside it; x and y run -1..1."""
    turn, away = np.arctan2(y, x), np.hypot(x, y)
    ring = .76 + .06 * np.cos(4 * turn)
    beads = domed(np.hypot((turn / (2 * np.pi) * 14 % 1 - .5) * 2 * np.pi / 14 * ring, away - ring), .19)
    leaves = domed(np.hypot(((turn / (2 * np.pi) * 14 + .5) % 1 - .5) * 2 * np.pi / 14 * .55, (away - .53) * .6), .11)
    boss = domed(away, .16)
    relief = np.maximum.reduce([beads, .55 * leaves, .6 * boss])
    return relief, np.where((leaves > beads) & (leaves > 0), 1, 0)


def medallion(x, y):
    """(relief 0..1, which color) of a diamond of linked rings between two strands, a lattice in its middle."""
    one, two = np.abs(x + y), np.abs(x - y)
    out, along = np.maximum(one, two), np.minimum(one, two) * np.sign((x + y) * (x - y))
    strands = np.maximum(domed(out - .94, .055), domed(out - .56, .05))
    cell = .27
    links = domed(np.hypot((along / cell % 1 - .5) * cell, out - .75) - .10, .04) * (out > .56)
    lattice = np.maximum(domed(((x + y) * 5 + .5) % 1 - .5, .16), domed(((x - y) * 5 + .5) % 1 - .5, .16)) * (out < .55)
    return np.maximum.reduce([strands, links, .5 * lattice]), np.where(out < .55, 1, 0)


def rosette(x, y):
    """(relief 0..1, which color) of a small flower of glazed tile."""
    turn, away = np.arctan2(y, x), np.hypot(x, y)
    petals = domed(away - .55, .42) * np.clip(1.3 * np.abs(np.cos(3 * turn)) - .2, 0, 1)
    return np.maximum(petals, domed(away, .2)), np.where(away < .22, 1, 0)


def chance(first, second):
    """A steady value 0..1 for each pair of whole numbers."""
    return np.modf(np.abs(np.sin(first * 12.9898 + second * 78.233) * 43758.5453))[0]


def jointed(down, across, tall, wide):
    """(shade, relief in texels) of small bricks given their running coordinates in bricks and their size in texels."""
    away = np.minimum(np.abs(down - np.round(down)) * tall, np.abs(across - np.round(across)) * wide)
    face = step(.18, .55, away)
    return ((.55 + .45 * face) * (.86 + .28 * chance(np.floor(down), np.floor(across))))[..., None], 5 * (face - 1)


def brick(down, across):
    """Small bricks in running bond."""
    level = down / 3.4
    return jointed(level, across / 7 + .5 * (np.floor(level) % 2), 3.4, 7)


def chevron(down, across):
    """Bricks on edge in a zigzag."""
    half = across / 4
    return jointed((down + 4 * np.abs(half % 2 - 1)) / 3.2, half, 3.2, 4)


def mosaic(palette, down, across):
    """Square glazed tiles, each one of the `palette`'s colors."""
    shade, laid = jointed(down / 2.4, across / 2.4, 2.4, 2.4)
    pick = (chance(np.floor(down / 2.4) + 7, np.floor(across / 2.4)) * len(palette)).astype(int)
    return shade * np.array(palette)[np.minimum(pick, len(palette) - 1)], laid


def beads(middle, down, across):
    """A row of carved beads round the line `middle`."""
    bead = domed(np.hypot(((across / 4) % 1 - .5) * 4, down - middle), 1.9)
    return (.42 + .75 * bead)[..., None], 14 * bead - 6


#: The gilding and the second color of each ornament.
COLORS = {wreath: ((.60, .47, .28), (.27, .29, .16)), medallion: ((.68, .51, .34), (.47, .36, .24)),
          rosette: ((.40, .44, .56), (.62, .50, .36))}


def lay_ornament(page, draw, scale, x, y, radius, seed):
    """Carve the ornament `draw` round the source texel (x, y) into `page` (color, height, gloss), worn and dirty."""
    color, height, gloss = page
    rows, cols = (np.arange(int((at - radius) * scale), int((at + radius) * scale)) for at in (y, x))
    window = np.ix_(rows % height.shape[0], cols % height.shape[1])
    down, across = np.meshgrid((rows + .5) / scale - y, (cols + .5) / scale - x, indexing="ij")
    relief, which = draw(across / radius, down / radius)
    worn = noise(relief.shape, (9, 9), 4, seed + 5)
    cover = step(.12, .4, relief) * (1 - .55 * step(.5, 1.1, worn))
    ground = np.where(np.hypot(across, down) < radius, .72, 1.0)
    ground = 1 - (1 - ground) * step(1.0, .8, np.hypot(across, down) / radius)
    paint = np.array(COLORS[draw])[which] * (.62 + .5 * relief + .12 * worn)[..., None]
    grain = color[window].mean(-1, keepdims=True) / color[window].mean()
    color[window] = color[window] * ((1 - cover) * ground)[..., None] + paint * grain ** .7 * cover[..., None]
    height[window] += 7 * relief - 1.5 * (relief == 0) * (ground < 1)
    gloss[window] += .18 * cover
