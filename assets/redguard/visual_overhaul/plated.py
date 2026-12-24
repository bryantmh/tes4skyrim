"""Machines of carved plates: every page of a shell cut to its drawing, with real domes and gems set in it.

See: docs/commentary/assets_redguard_visual_overhaul.md#plated-machines
"""
from dataclasses import dataclass, field

import numpy as np

from building import fit
from overhaul_build import source_image
from parts import sheet
from refine import unit
from relief import emboss
from remodel import Model
from setpiece import add_faces


@dataclass(frozen=True)
class Drawing:
    """What a machine's pages show: carved `layers` per page, exact `fittings` in place of some, and `domes`.

    A page's domes are (skin, ((x, y, half width, half height, rise), ...)) in source pixels, the rise in units.
    The faces of the pages in `plates` are flat and large: they stay split, for baked shade to stay at their rims.
    """

    layers: dict
    fittings: dict = field(default_factory=dict)
    domes: dict = field(default_factory=dict)
    plates: tuple = ()


def carve(model, shell, drawing, fineness, limit=(14, 6, 4, 4)):
    """Add every page of `shell` to `model`, cut to its `drawing`; `fineness` is the longest edge along an outline."""
    for page in np.unique(shell.page):
        cut = Model()
        if page in drawing.fittings:
            fit(cut, shell, page, drawing.fittings[page])
            if drawing.fittings[page].is_wall:
                add_faces(cut, shell.on(page).split(80), 30)
        elif not all(layer.flat for layer in drawing.layers[page]):
            emboss(cut, shell, page, drawing.layers[page], fineness, limit=limit)
        else:
            add_faces(cut, shell.on(page).split(80), 30)
        for skin, parts in cut.rows.items():
            rows = np.concatenate(parts)
            model.rows.setdefault(skin, []).append(halved(rows, max(12 * fineness ** .5, 7 * fineness)) if page in drawing.plates else rows)
        skin, domes = drawing.domes.get(page, ("", ()))
        for dome in domes:
            model.add(skin, domed(shell, page, *dome))


def domed(shell, page, x, y, wide, tall, rise):
    """Corner rows of an oval dome standing `rise` units off every place where `page` shows its pixel (x, y)."""
    size, rows = np.array(source_image(page).size), [np.empty((0, 8))]
    spots = [np.array((x, y)) / size, np.array((x + wide / 4, y)) / size, np.array((x, y + tall / 4)) / size]
    sides = 20 if wide * tall > 60 else 10
    tilt, turn = np.meshgrid(np.radians((90, 70, 50, 30, 12, 0)), np.linspace(0, 2 * np.pi, sides + 1), indexing="ij")
    found = [shell.locate(page, np.array([spot, spot])) for spot in spots]
    for middle, right, below, high in zip(*found, shell.locate(page, np.array([spots[0]] * 2), 1.0)):
        across, down, up = 4 * (right[0] - middle[0]), 4 * (below[0] - middle[0]), high[0] - middle[0]
        points = middle[0] + np.cos(tilt)[..., None] * (np.cos(turn)[..., None] * across + np.sin(turn)[..., None] * down) + rise * np.sin(tilt)[..., None] * up
        map_uv = np.dstack([.5 + .45 * np.cos(tilt) * np.cos(turn), .5 + .45 * np.cos(tilt) * np.sin(turn)])
        rows.append(sheet(points, map_uv, flip=np.cross(across, down) @ up < 0))
    return np.concatenate(rows)


def halved(rows, longest):
    """Corner `rows` with every edge over `longest` cut in two, for the baked shade of a plate's rim to stay at its rim."""
    tris = rows.reshape(-1, 3, rows.shape[1])
    while True:
        sides = np.linalg.norm(np.roll(tris, -1, 1)[..., :3] - tris[..., :3], axis=2)
        wide = sides.max(1) > longest
        if not wide.any():
            return tris.reshape(-1, rows.shape[1])
        turned = np.take_along_axis(tris[wide], ((sides[wide].argmax(1)[:, None] + np.arange(3)) % 3)[..., None], 1)
        first, second, third = np.moveaxis(turned, 1, 0)
        middle = (first + second) / 2
        middle[:, 3:6] = unit(middle[:, 3:6])
        tris = np.concatenate([tris[~wide], np.stack([first, middle, third], 1), np.stack([middle, second, third], 1)])
