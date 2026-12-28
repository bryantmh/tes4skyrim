"""A model drawn with the terrain's own pictures, made part of the land: rough ground, the land's textures, its blend.

Everything is worked out in the world, where the model stands, so its foot fades into the grounds the land shows there.
See: docs/commentary/assets_redguard_visual_overhaul.md#ground-models
"""
from dataclasses import dataclass

import numpy as np
from scipy.ndimage import map_coordinates
from scipy.spatial import cKDTree

from refine import Shell, corner_normals, unit
from skins import step

#: Units the land's textures repeat over: 12 times a cell.
REPEAT = 4096 / 12
#: The texture laid whole under every other, since cliffs are most of what these models show.
ROCK = "4"
#: {source page: the ground it is}, and {ground: what it shows level, on a bank and on a wall}.
PAGES = {"302_2": "2", "302_28": "28", "302_35": "37", "302_49": "37edge", "302_63": "63", "302_3": "3", "302_41": "3",
         "302_40": "4", "302_4": "4", "310_4": "4"}
FACES = {"2": ("2", "37steep", ROCK), "28": ("28", "37steep", ROCK), "37": ("37", "37steep", ROCK),
         "37edge": ("37edge", "37steep", ROCK), "63": ("63", "1steep", ROCK), "3": ("3", "3steep", ROCK),
         "4": ("4worn", ROCK, ROCK)}
#: Sizes (units) and weights of the noise that roughens a face.
ROUGH = ((420, 1.0), (170, .55), (70, .25))
#: The strata that notch a wall: how far each runs level, and how thick it is in longest edges, which must carry it.
STRATA = ((1400, 4.0), (900, 2.6))
#: Units over the land within which the land's own grounds run up a model's foot.
FADE = 95.0


@dataclass
class Work:
    """How one model is worked: longest edge, how far walls and level faces are roughened, the pages it takes over,
    and the height over the land under which its walls stay calmer, where people touch them."""

    longest: float
    wall: float
    level: float = 2.5
    pages: tuple = tuple(PAGES)
    calm: float = 0.0


def lattice(spots, size, seed):
    """Smooth noise about 0 at world points, its hills `size` units apart (one number, or one an axis)."""
    field = np.random.default_rng(seed).standard_normal((32, 32, 32))
    return map_coordinates(field, (spots / np.asarray(size, float)).T, order=3, mode="grid-wrap")


def roughness(spots, seed=5, least=0.0):
    """Noise of every size in ROUGH over `least` at world points."""
    return sum(weight * lattice(spots, size, seed + i) for i, (size, weight) in enumerate(ROUGH) if size > least)


def edges_of(shell, keep):
    """Points along the edges of the chosen faces that end the mesh or border on a face not chosen."""
    lines = []
    for (a, b), sides in shell.edge_faces().items():
        if keep[sides].any() and (len(sides) != 2 or not keep[sides].all()):
            first, last = shell.points[[a, b]]
            count = int(np.linalg.norm(last - first) // 12) + 2
            lines.append(first + np.linspace(0, 1, count)[:, None] * (last - first))
    return np.concatenate(lines) if lines else np.empty((0, 3))


def roughened(shell, keep, work, place, terrain=None):
    """The chosen faces split, rounded and roughened; where they meet other faces or end, they stay in their places."""
    fixed, part = edges_of(shell, keep), shell.pick(keep)
    start = part.split(work.longest)
    move = part.rounded(48.0, .8, work.longest, bulge=.12).points - start.points
    way = unit(start.averaged(corner_normals(start.points, start.faces, 180.0).reshape(-1, 3)))
    spots = place(start.points)
    steep = step(.8, .45, np.abs(way[:, 2]))
    if work.calm:
        steep = steep * (.3 + .7 * step(0, work.calm, spots[:, 2] - terrain.height(spots)))
    bands = sum(lattice(spots, (run, run, thick * work.longest), 40 + i) for i, (run, thick) in enumerate(STRATA))
    out = roughness(spots, least=1.8 * work.longest) * (work.level + steep * work.wall) + steep * work.wall * .45 * np.tanh(2 * bands)
    free = step(0, 1.6 * work.longest, cKDTree(fixed).query(start.points)[0]) if len(fixed) else 1.0
    return Shell(start.points + (move + way * out[:, None]) * np.reshape(free, (-1, 1)), start.faces, start.uv, start.page)


def land_uv(shell, place, normals):
    """(m,3,2) texture places: the land's own seen from above, and the same scale from the side on walls."""
    spots, facing = place(shell.points)[shell.faces] / REPEAT, np.abs(normals.mean(1))
    side = np.where(facing[:, 2] > .5, 2, facing[:, :2].argmax(1))
    across = np.where((side == 0)[:, None], spots[:, :, 1], spots[:, :, 0])
    down = np.where((side == 2)[:, None], -spots[:, :, 1], -spots[:, :, 2])
    return np.dstack([across, down])


def materials(shell, place, turn, terrain):
    """{ground name or texture: its share at every point}: the model's own grounds by slope, and the land's at its foot."""
    way = unit(shell.averaged(corner_normals(shell.points, shell.faces, 180.0).reshape(-1, 3))) @ turn.T
    spots = place(shell.points)
    ragged = roughness(spots, 11)
    up = way[:, 2] + .09 * ragged
    level, wall = step(.62, .84, up), step(.6, .4, up)
    kinds = np.array([PAGES[page] for page in shell.page])
    out, own = {}, {kind: shell.averaged(np.repeat(kinds == kind, 3)[:, None].astype(float))[:, 0] for kind in set(kinds)}
    for kind, share in own.items():
        for name, part in zip(FACES[kind], (level, 1 - level - wall, wall)):
            out[name] = out.get(name, 0) + share * np.clip(part, 0, 1)
    total = sum(out.values())
    foot = step(FADE, 8, (spots[:, 2] - terrain.height(spots)) * (1 + .35 * ragged)) * step(-.3, .1, way[:, 2])
    out = {terrain.icon(name): 0 for name in out} | sum_by(terrain, out, (1 - foot) / np.maximum(total, 1e-6))
    for icon, share in terrain.shares(spots).items():
        out[icon] = out.get(icon, 0) + foot * share
    return out


def mossed(shell, stone, growth, most=.8):
    """{texture: its share at every point} of a boulder: `stone`, with up to `most` of `growth` on what faces up."""
    way = unit(shell.averaged(corner_normals(shell.points, shell.faces, 180.0).reshape(-1, 3)))
    cap = most * step(.55, 1.0, way[:, 2] + .3 * roughness(shell.points * 3, 31))
    return {stone: 1 - cap, growth: cap}


def paged(shell, looks, under):
    """{texture: its share at every point} by the page each face had, `under` first; the borders between two run ragged."""
    kinds = np.array([looks.get(page, under) for page in shell.page])
    ragged = .22 * roughness(shell.points * 2, 37)
    shares = {}
    for kind in sorted(set(kinds) - {under}):
        near = shell.averaged(np.repeat(kinds == kind, 3)[:, None].astype(float))[:, 0]
        shares[kind] = step(.3, .7, near + ragged * step(0, .2, near) * step(1, .8, near))
    return {under: 1 - np.clip(sum(shares.values(), np.zeros(len(shell.points))), 0, 1)} | shares


def sum_by(terrain, shares, scale):
    """{texture: summed share times `scale`} of named grounds, two of which may be one texture."""
    out = {}
    for name, share in shares.items():
        icon = terrain.icon(name)
        out[icon] = out.get(icon, 0) + share * scale
    return out


def layers(shares, under):
    """[(texture, opacity at every point)] to draw over the texture `under` so that each shows its share."""
    run, out = shares[under].copy() if under in shares else np.zeros(len(next(iter(shares.values())))), []
    for icon in sorted((icon for icon in shares if icon != under), key=lambda icon: -np.sum(shares[icon])):
        run = run + shares[icon]
        out.append((icon, np.where(run > 1e-4, shares[icon] / np.maximum(run, 1e-4), 0)))
    return out
