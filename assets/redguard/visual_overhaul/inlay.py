"""Inlaid pages: metal tracery a texture paints over enamel, wood or stone, cut out along its own outline and raised.

One smooth outline per page serves both the mesh and the redrawn texture, so the two always agree.
See: docs/commentary/assets_redguard_visual_overhaul.md#inlays
"""
from dataclasses import dataclass, field
from functools import lru_cache

import cv2
import numpy as np
from scipy.ndimage import (binary_closing, binary_opening, distance_transform_edt, gaussian_filter, label,
                           map_coordinates, median_filter)

from building import LONGEST, fanned, halves, raised, welded
from overhaul_build import source_image
from refine import halve
from remodel import Model
from scans import Stuff, aged, cut
from setpiece import add_faces
from skins import Skin, noise, source_pixels, step
from thin import thinned


@dataclass(frozen=True)
class Inlay:
    """How a page is inlaid: metal height, holes ((x, y, radius) in source texels) and their depth, least patch kept,
    `plates` of plain metal.

    `metals` scans the tracery, and `fields` the ground by kind: "red", "dark" and "green".
    """

    height: float = 7.0
    holes: tuple = ()
    depth: float = 14.0
    least: int = 40
    plates: tuple = ()
    metals: Stuff = Stuff("Metal007", .6, relief=1.6, contrast=1.1, gloss=.62)
    fields: dict = field(default_factory=lambda: {
        "red": Stuff("PaintedMetal004", .5, relief=.8, contrast=.8, gloss=.5, hue=.35),
        "dark": Stuff("Wood067", .7, relief=2.2, contrast=.8, gloss=.2),
        "green": Stuff("Metal007", .6, relief=2.4, contrast=1.6, gloss=.3)}, hash=False)


def kinds(pixels):
    """{kind: mask} of what each source pixel shows: gold, red enamel, dark wood or green patina."""
    soft = np.dstack([median_filter(pixels[..., i], 3, mode="nearest") for i in range(3)])
    r, g, b = np.moveaxis(soft, -1, 0)
    green = (g > .8 * r) & (r < .62) & (b < .7 * r)
    gold = (r > .42) & (g > .40 * r) & (b < .8 * r) & ~green
    dark = (soft.mean(-1) < .22) & (r - g < .13) & ~green
    return {"gold": gold, "red": ~(gold | dark | green), "dark": dark & ~gold, "green": green}


def without_specks(mask, least):
    """`mask` without its patches, and without its holes, of fewer than `least` pixels."""
    for value in (True, False):
        parts, _ = label(mask == value)
        size = np.bincount(parts.ravel())
        mask = np.where((parts > 0) & (size[parts] < least), not value, mask)
    return mask


@lru_cache(None)
def tracery(page, least, plates=(), stray=.9, fine=8):
    """How deep each spot of a page lies in its metal, in source pixels (negative outside), at `fine` times its size.

    Its outline is redrawn with straight runs that stay within `stray` source pixels, so the source's dither leaves no
    wobble; `plates` are polygons that are metal throughout.
    """
    gold = kinds(source_pixels(source_image(page)))["gold"]
    gold = without_specks(binary_closing(binary_opening(gold, np.ones((2, 2))), np.ones((2, 2))), least)
    rough = magnified(gaussian_filter(gold.astype(np.float32), 1.25, mode="nearest"), tuple(n * fine for n in gold.shape))
    padded = np.pad((rough > .5).astype(np.uint8), 1, mode="edge")
    lines, _ = cv2.findContours(padded, cv2.RETR_CCOMP, cv2.CHAIN_APPROX_NONE)
    drawn = np.zeros_like(padded)
    lines = [cv2.approxPolyDP(line, stray * fine, True) for line in lines]
    cv2.fillPoly(drawn, [line for line in lines if len(line) > 2], 1)
    for plate in plates:
        cv2.fillPoly(drawn, [np.round(np.array(plate) * fine + 1).astype(np.int32)], 1)
    on = drawn[1:-1, 1:-1] > 0
    away = distance_transform_edt(on) - distance_transform_edt(~on)
    return gaussian_filter(away.astype(np.float32), .5 * fine, mode="nearest") / fine


def round_hole(page, x, y, radius, fine=8):
    """A field like `tracery`'s, above zero inside one round hole."""
    wide, tall = source_image(page).size
    down, across = (np.mgrid[:tall * fine, :wide * fine] + .5) / fine
    return (radius - np.hypot(across - x, down - y)).astype(np.float32)


def read_field(values, uv):
    """`values` at texture places `uv` (..., 2), held at the page's edges."""
    rows, cols = values.shape
    place = np.stack([uv[..., 1].ravel() * rows - .5, uv[..., 0].ravel() * cols - .5])
    return map_coordinates(values, place, order=1, mode="nearest").reshape(uv.shape[:-1])


def divided(corners, values):
    """The triangles `corners` ((n,3,5) position and uv) cut along the zero line of a page field: (inside, outside)."""
    far = read_field(values, corners[..., 3:])
    inside, outside = [corners[(far > 0).all(1)]], [corners[(far <= 0).all(1)]]
    rings = {True: [], False: []}
    for ring, away in zip(corners[(far > 0).any(1) & (far <= 0).any(1)], far[(far > 0).any(1) & (far <= 0).any(1)]):
        parts = halves(ring, away)
        for part, over in zip(parts, (True, False) if len(parts) == 2 else (away.max() > 1e-5,)):
            rings[over].append(part)
    for over, kept in ((True, inside), (False, outside)):
        if rings[over]:
            kept.append(fanned(rings[over]))
    return np.concatenate(inside), np.concatenate(outside)


def split_along(shell, outlines, longest):
    """`shell` with the edges near the zero line of any of the page fields `outlines` split down to `longest`."""
    shape = np.array(outlines[0].shape[::-1])
    inside = [field > 0 for field in outlines]
    gap = np.min([distance_transform_edt(on) + distance_transform_edt(~on) for on in inside], axis=0).astype(np.float32)

    def near(uv):
        """Which edges have their middle closer to an outline than their own length."""
        after = np.roll(uv, -1, 1)
        return read_field(gap, (uv + after) / 2) < 6 + .55 * np.linalg.norm((after - uv) * shape, axis=2)

    while True:
        after = halve(shell, longest, near)
        if len(after.faces) == len(shell.faces):
            return shell
        shell = after


def inlaid(model, shell, page, inlay, fineness=5.0, limit=(6.0, 3.0, 2.0, 2.0)):
    """Build `page` of `shell`: its metal standing off the ground, its round holes sunk in.

    It is thinned to `limit` here: once shaded, the small differences between its many points would keep them all.
    Its outline is a little simpler than the texture's, which also keeps the smallest inlays.
    """
    built = Model()
    part, wide = shell.on(page), source_image(page).size[0]
    sides = part.points[part.faces] - np.roll(part.points[part.faces], 1, 1), part.uv - np.roll(part.uv, 1, 1)
    texel = np.median(np.linalg.norm(sides[0], axis=2) / np.maximum(np.linalg.norm(sides[1], axis=2), 1e-6)) / wide
    outlines = [tracery(page, 3 * inlay.least, inlay.plates, 1.7), *(round_hole(page, *spot) for spot in inlay.holes)]
    fine = split_along(part.split(LONGEST), outlines, max(fineness * texel, 5.0))
    metal, ground = divided(np.dstack([fine.points[fine.faces], fine.uv]), outlines[0])
    for outline in outlines[1:]:
        hole, ground = divided(ground, outline)
        if len(hole):
            add_faces(built, raised(welded(hole, page), -inlay.depth), 30, 0)
    if len(ground):
        add_faces(built, welded(ground, page), 40, .04)
    if len(metal):
        add_faces(built, raised(welded(metal, page), inlay.height), 40, .04)
    for skin, rows in thinned(built.joined(), limit).items():
        model.rows.setdefault(skin, []).append(rows)


def spread(pixels, mask, blur):
    """The colors of the pixels in `mask`, blurred among themselves and carried on over the others."""
    if not mask.any():
        return np.zeros_like(pixels)
    near = distance_transform_edt(~mask, return_distances=False, return_indices=True)
    filled = pixels[tuple(near)]
    return np.dstack([gaussian_filter(filled[..., i], blur, mode="nearest") for i in range(3)])


def magnified(values, shape):
    """A page field enlarged to `shape`, held at its edges."""
    axes = [(np.arange(n) + .5) * m / n - .5 for n, m in zip(shape, values.shape)]
    return map_coordinates(values, np.stack(np.meshgrid(*axes, indexing="ij")), order=1, mode="nearest")


def inlaid_page(stem, inlay, scale=8, seed=0):
    """The texture of an inlaid page: worn metal with rounded edges over domed enamel, wood or patina."""
    pixels = source_pixels(source_image(stem))
    shape, shown = tuple(n * scale for n in pixels.shape[:2]), kinds(pixels)
    metal = magnified(tracery(stem, inlay.least, inlay.plates), shape)
    on, out = distance_transform_edt(metal > 0), distance_transform_edt(metal <= 0)
    color, height, gloss = np.zeros((*shape, 3)), np.zeros(shape), np.zeros(shape)
    total = np.full(shape, 1e-6)
    for i, (kind, stuff) in enumerate(inlay.fields.items()):
        mask = without_specks(shown[kind] & ~shown["gold"], 6)
        if not mask.any():
            continue
        cover = np.clip(magnified(gaussian_filter(mask.astype(np.float32), .8), shape), 1e-4, 1) ** 3
        tone, relief = cut(stuff, shape, seed + i)
        base = np.dstack([magnified(layer, shape) for layer in np.moveaxis(spread(pixels, mask, 2.2), -1, 0)])
        color, height = color + cover[..., None] * base * tone, height + cover * relief
        gloss, total = gloss + cover * stuff.gloss, total + cover
    color, height, gloss = color / total[..., None], height / total, gloss / total
    height += 9 * np.sqrt(np.clip(out / 60, 0, 1))
    color *= (1 - .55 * np.exp(-out / 7))[..., None]
    lay_metal(stem, inlay, pixels, shown["gold"], (color, height, gloss), (metal > 0, on), seed)
    for x, y, radius in inlay.holes:
        sink = step(-.4, .4, magnified(round_hole(stem, x, y, radius), shape))
        color *= (1 - .85 * sink)[..., None]
        gloss *= 1 - .8 * sink
    return Skin(np.clip(1.1 * aged(color, height, seed), 0, 1), height, gloss.astype(np.float32))


def lay_metal(stem, inlay, pixels, gold, page, where, seed):
    """Draw the tracery into the arrays `page` (color, height, gloss): scratched metal, bright worn edges, dull hollows."""
    color, height, gloss = page
    on, inside = where
    tone, relief = cut(inlay.metals, on.shape, seed + 7)
    base = np.dstack([magnified(layer, on.shape) for layer in np.moveaxis(spread(pixels, gold, 2.6), -1, 0)])
    dulled = .5 + .5 * np.clip(noise(on.shape, (9, 9), 5, seed + 5, .7), -1, 1)
    base += .6 * (pixels[gold].mean(0) - base)
    base = base * (.76 + .14 * (1 - dulled))[..., None] * np.array((1.0, .93, .82))
    edge = np.exp(-((inside - 5) / 3.5) ** 2)
    color[on] = (base * tone * (1 + .35 * edge - .3 * np.exp(-inside / 2.0))[..., None])[on]
    height[on] = (relief + 9 * (1 - np.exp(-inside / 5)))[on]
    gloss[on] = (inlay.metals.gloss * (1 - .4 * dulled) + .15 * edge)[on]
    dots = without_specks(~gold, 4) & (tracery(stem, inlay.least, inlay.plates)[4::8, 4::8] > .1)
    if dots.any():
        cover = step(.3, .5, magnified(gaussian_filter(dots.astype(np.float32), .7), on.shape)) * on
        paint = np.dstack([magnified(layer, on.shape) for layer in np.moveaxis(spread(pixels, dots, 1.0), -1, 0)])
        color += cover[..., None] * (paint - color)
        height += 9 * cover
