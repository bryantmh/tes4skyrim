"""Build N'Gasta's other ingredients and his red jewel: a tuft of Saint's hair, a lump of amber and the great cut stone."""
from pathlib import Path
import sys

import cv2
import numpy as np
from scipy.ndimage import map_coordinates

SOURCE = Path(__file__).resolve().parent
sys.path[:0] = [str(SOURCE.parents[3]), str(SOURCE.parent), str(SOURCE)]

from joinery import Joiner, turned_over
from parts import sheet
from remodel import Family, Look, Model, run
from skins import Skin, noise, step

CUBES = "textures" + chr(92) + "cubemaps" + chr(92)
#: Where the tuft of hair is held by its scrap of skin, and the outline its loose ends reach, in order.
ROOT, ENDS = np.array((-4.2, -6.8)), np.array(((-11.0, -4.4), (-11.3, -.3), (-9.4, 3.8), (-6.7, 7.1), (-2.4, 8.6), (2.2, 9.1), (7.2, 6.4), (11.3, 2.8), (10.0, -2.8), (7.5, -8.4)))
#: The amber's six sides as the source has them, as (way out, distance) from its middle, and the chips broken off it.
SIDES = (((0, 0, -1), 3.1), ((0, 0, 1), 3.05), ((1, 0, -.05), 4.3), ((-.93, 0, .36), 3.05), ((0, .995, .10), 3.35), ((0, -.99, .14), 3.35),
         ((.7, .6, .45), 4.35), ((.62, -.7, -.4), 4.5), ((-.5, .62, .62), 3.75), ((-.62, -.55, -.5), 4.55), ((.45, -.45, .78), 4.0), ((-.2, .75, -.65), 4.15), ((-.4, -.62, .68), 3.7), ((.8, .1, -.6), 4.5))
#: Hollows struck out of the amber, as (way out, distance of the striking ball's middle, its radius).
CHIPS = (((.55, .3, .8), 6.6, 3.3), ((-.35, -.9, .2), 7.0, 3.9), ((.9, -.4, .1), 7.6, 3.6), ((-.5, .8, -.1), 6.6, 3.2))


def hair(source):
    """A tuft of white hair torn out with a scrap of skin: layers of combed strands, waved and parting toward their ends."""
    model, rng = Joiner(seed=11, vary=.06), np.random.default_rng(11)
    t, steps = np.linspace(0, 1, 9), np.linspace(0, 1, len(ENDS))
    for layer, count in enumerate((17, 16, 14, 10)):
        for share in np.linspace(.03, .97, count) + rng.uniform(-.02, .02, count):
            end = np.array([np.interp(share, steps, ENDS[:, axis]) for axis in (0, 1)])
            away = (end - ROOT) * rng.uniform(.84, 1.0) * (1 - .07 * layer)
            side = np.array((-away[1], away[0])) / np.linalg.norm(away)
            bend = rng.uniform(-1.0, 1.0) * np.sin(t * np.pi) + rng.uniform(.15, .4) * np.sin(t * rng.uniform(4, 7) + rng.uniform(0, 6)) * t
            line = ROOT + np.outer(t ** .92, away) + np.outer(bend, side)
            high = -.82 + .30 * layer * (1 - .55 * t) + (.45 + .18 * layer) * np.sin(np.pi * np.minimum(t * 1.1 + .15, 1))
            half = np.interp(t, (0, .15, .55, 1), (.50, 1.0, 1.55, 1.35))
            across = np.linspace(-1, 1, 4)
            points = np.dstack([line[:, None, axis] + half[:, None] * across * side[axis] for axis in (0, 1)] + [high[:, None] - .22 * across ** 2 * half[:, None] + 0 * across])
            slot = rng.integers(4)
            uv = np.dstack(np.broadcast_arrays((slot + .5 + .47 * across)[None] / 4, t[:, None] * .97 + .01))
            rows = sheet(points, uv)
            model.add("hair", rows if rows[:, 5].mean() > 0 else turned_over(rows), .80 + .07 * layer)
    return scalp(model, rng)


def scalp(model, rng):
    """Add the ragged scrap of skin the hair grows from."""
    turn = np.linspace(0, 2 * np.pi, 29)
    ragged = 1.55 + .22 * np.sin(turn * 3 + 1) + .16 * np.sin(turn * 7) + .10 * np.sin(turn * 11 + 2)
    rings = [np.column_stack([ROOT[0] + ragged * r * np.cos(turn), ROOT[1] - .75 + ragged * r * .8 * np.sin(turn), np.full(29, z)]) for r, z in ((.98, -1.0), (1.0, -.62), (.86, -.28), (.55, -.02), (.02, .08))]
    points = np.array(rings)
    rows = sheet(points, (points[..., :2] - ROOT) / 4.4 + (.5, .67))
    model.add("scalp", rows if rows[:, 5].mean() > 0 else turned_over(rows))
    return model


def globe(rows, columns):
    """Unit directions over a ball, as a (rows, columns, 3) grid closed around."""
    up, turn = np.meshgrid(np.linspace(-np.pi / 2, np.pi / 2, rows), np.linspace(0, 2 * np.pi, columns), indexing="ij")
    return np.stack([np.cos(up) * np.cos(turn), np.cos(up) * np.sin(turn), np.sin(up)], -1)


def amber(source):
    """A lump of raw amber: the source's block with its corners broken, shell-shaped chips struck out, and worn smooth."""
    model, way = Model(), globe(33, 49)
    out = np.array([np.array(side, float) / np.linalg.norm(side) for side, _ in SIDES])
    reach = np.array([far for _, far in SIDES]) / np.maximum(way @ out.T, .05)
    far = -np.log(np.exp(-reach * 5.0).sum(-1)) / 5.0
    for side, distance, radius in CHIPS:
        middle = np.array(side) / np.linalg.norm(side) * distance
        toward = way @ middle
        inside = radius ** 2 - (distance ** 2 - toward ** 2)
        near = np.where((inside > 0) & (toward > 0), toward - np.sqrt(np.maximum(inside, 0)), 99.0)
        far = np.minimum(far, near)
    far = far + .05 * np.sin(way @ np.array((7.0, 4.0, 5.0))) + .03 * np.sin(way @ np.array((-9.0, 11.0, 8.0)) + 2)
    points = way * far[..., None]
    points[..., 2] = np.maximum(points[..., 2], -3.05)
    rows = sheet(points, np.zeros((*points.shape[:2], 2)))
    rows = rows if np.einsum("ij,ij->", rows[:, 3:6], rows[:, :3]) > 0 else turned_over(rows)
    corners = rows.reshape(-1, 3, 8)
    toward = corners[..., :3] / np.linalg.norm(corners[..., :3], axis=2, keepdims=True)
    turn = np.arctan2(toward[..., 1], toward[..., 0]) / (2 * np.pi)
    middle = corners[..., :3].mean(1)
    about = np.arctan2(middle[:, 1], middle[:, 0])[:, None] / (2 * np.pi)
    corners[..., 6] = about + np.mod(turn - about + .5, 1) - .5
    corners[..., 7] = .5 - np.arcsin(np.clip(toward[..., 2], -1, 1)) / np.pi
    model.add("amber", corners.reshape(-1, 8))
    return model


def ring(radius, high, half):
    """Nine places round the jewel, the last the first again, turned by `half` a side."""
    turn = np.pi / 4 * (np.arange(9) + half / 2)
    return np.column_stack([radius * np.cos(turn), radius * np.sin(turn), np.full(9, high)])


def jewel(source):
    """The great red stone, cut as a brilliant on the source's eight sides: table, stars, kites, girdle and pavilion."""
    table, star, crown, crown_half = ring(22, 22, 0), ring(26.2, 18.3, 1), ring(31, 13.7, 0), ring(30.2, 13.7, 1)
    belt, belt_half, deep, point = ring(31, 12.3, 0), ring(30.2, 12.3, 1), ring(13.5, -5.2, 1), np.array((0, 0, -22.0))
    facets = []
    for i in range(8):
        facets += [[((0, 0, 22.0), table[i], table[i + 1])], [(table[i], star[i], table[i + 1])], [(star[i], crown[i], crown_half[i])], [(star[i], crown_half[i], crown[i + 1])]]
        facets += [[(table[i], star[i - 1], crown[i]), (table[i], crown[i], star[i])], [(belt[i], deep[i - 1], point), (belt[i], point, deep[i])]]
        facets += [[(crown[i], belt[i], belt_half[i]), (crown[i], belt_half[i], crown_half[i])], [(crown_half[i], belt_half[i], belt[i + 1]), (crown_half[i], belt[i + 1], crown[i + 1])]]
        facets += [[(belt[i], deep[i], belt_half[i])], [(belt_half[i], deep[i], belt[i + 1])]]
    model = Model()
    for number, facet in enumerate(facets):
        corners = np.array([[np.asarray(spot) for spot in face] for face in facet], float)
        way = np.cross(corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0])
        back = np.einsum("ij,ij->i", way, corners.mean(1) - (0, 0, 8)) < 0
        corners[back], way[back] = corners[back][:, ::-1], -way[back]
        normal = np.broadcast_to(way.sum(0) / np.linalg.norm(way.sum(0)), corners.shape)
        rows = np.dstack([corners, normal, corners[..., :2] / 66 + .5]).reshape(-1, 8)
        model.add("ruby", rows, 1.0 if number % 10 == 0 else .84 + .16 * np.cos(number * 2.4))
    return model


def white_hair(size=1024, cards=4, strands=210):
    """Four cards of hair, roots at the top: white and iron-gray strands drawn one by one, thinning out to loose ends."""
    rng, wide = np.random.default_rng(21), size // cards
    light, cover, down = np.full((size, size), .30, np.float32), np.zeros((size, size), np.uint8), np.linspace(0, 1, 40)
    for card in range(cards):
        clump = rng.uniform(-.9, .9, 14)
        for number in range(strands):
            start = rng.uniform(-.9, .9)
            near = clump[np.abs(clump - start).argmin()]
            place = start + (near - start) * .65 * down ** 1.5 + .05 * np.sin(down * rng.uniform(4, 9) + near * 9)
            length = rng.uniform(.62, 1.0) if number > strands // 5 else rng.uniform(.9, 1.0)
            spots = np.column_stack([(card + .5 + .48 * np.clip(place, -1, 1)) * wide, down * length * (size - 6) + 2])
            shape, tone = [np.round(spots * 16).astype(np.int32)], .38 + .52 * number / strands + rng.uniform(-.16, .10)
            thick = 1 + int(rng.random() < .45)
            cv2.polylines(light, shape, False, float(tone), thick, cv2.LINE_AA, 4)
            cv2.polylines(cover, shape, False, 255, thick + 1, cv2.LINE_AA, 4)
    light *= 1 - .45 * np.linspace(1, 0, size)[:, None] ** 6
    color = np.clip(light[..., None] * np.array((1.0, .99, .965)), 0, 1)
    return Skin(np.dstack([color, cover / 255.0]), 5.0 * light, np.clip(.25 + .35 * light, .05, 1))


def skin_scrap(size=512):
    """Pale skin with pores where the hair came out, red spots, and its torn edge brown with dried blood."""
    y, x = np.mgrid[-1:1:size * 1j, -1:1:size * 1j]
    mottle, pore = noise((size, size), (6, 6), 4, 31), step(1.0, 1.6, noise((size, size), (46, 46), 1, 32))
    spot, torn = step(1.3, 1.8, noise((size, size), (9, 9), 2, 33)), step(.52, .74, np.hypot(x, y * 1.15) + .10 * noise((size, size), (9, 9), 4, 34))
    color = np.array((.70, .49, .38)) * (1 + .08 * mottle - .22 * pore)[..., None]
    for amount, tone in ((.6 * spot, (.55, .20, .17)), (.85 * torn, (.30, .10, .065))):
        color = color * (1 - amount[..., None]) + np.array(tone) * amount[..., None]
    return Skin(np.clip(color, 0, 1), 2.0 * mottle - 2.5 * pore, np.clip(.35 + .3 * torn, 0, 1))


def solid_noise(way, cells, octaves, seed, gain=.55):
    """Noise about 0 at the (h, w, 3) places `way` in space, so a page wrapped round a body has no seam."""
    rng, total, weight = np.random.default_rng(seed), 0.0, 1.0
    for octave in range(octaves):
        lattice = rng.normal(size=(24, 24, 24)).astype(np.float32)
        total = total + weight * map_coordinates(lattice, (way * cells * 2 ** octave).reshape(-1, 3).T, order=3, mode="grid-wrap").reshape(way.shape[:2])
        weight *= gain
    return total


def raw_amber(size=512):
    """Amber as the source paints it: honey gold clouding into deep red-orange, with faint cracks, bubbles and bark dust."""
    way = globe(size, 2 * size)[::-1]
    cloud, veil = solid_noise(way, 1.1, 5, 41), solid_noise(way, 3.0, 4, 42)
    deep = step(-.7, 1.1, cloud - .7 * way[..., 2])
    color = np.array((.80, .45, .09)) * (1 - deep[..., None]) + np.array((.56, .19, .028)) * deep[..., None]
    crack = np.exp(-(solid_noise(way, 1.6, 3, 43) / .03) ** 2) * step(.3, .9, solid_noise(way, 1.3, 2, 44))
    dust, bubble = step(1.9, 2.5, solid_noise(way, 21.0, 2, 45)), step(1.9, 2.3, solid_noise(way, 11.0, 1, 46))
    color = color * (1 + .10 * veil + .28 * crack + .25 * bubble - .40 * dust)[..., None]
    return Skin(np.clip(color, 0, 1), 1.0 * veil, np.clip(.85 + .06 * veil, 0, 1))


def red_depth(size=1024):
    """The jewel seen into: clear red broken into bright and dark shards by the cut of its back, eightfold about its middle."""
    y, x = np.mgrid[-1:1:size * 1j, -1:1:size * 1j]
    out, turn = np.hypot(x, y), np.mod(np.arctan2(y, x), np.pi / 4)
    turn = np.minimum(turn, np.pi / 4 - turn)
    folded, rng = np.stack([out * np.cos(turn), out * np.sin(turn)], -1), np.random.default_rng(6)
    seeds = np.column_stack([rng.uniform(0, 1.05, 30), rng.uniform(0, .40, 30)])
    gaps = np.stack([np.hypot(*(folded - seed).transpose(2, 0, 1)) for seed in seeds])
    order = np.argsort(gaps, 0)[:2]
    near, after = np.take_along_axis(gaps, order, 0)
    light = rng.uniform(.62, 1.25, 30)[order[0]] + .28 * np.exp(-((after - near) / .006) ** 2)
    light = light * (1 + .05 * noise((size, size), (7, 7), 4, 51)) * (1.06 - .22 * out)
    color = np.stack([.66 * light, .022 + .05 * np.clip(light - .8, 0, 1) ** 2, .020 + .04 * np.clip(light - .8, 0, 1) ** 2], -1)
    return Skin(np.clip(color, 0, 1), np.zeros((size, size)), np.full((size, size), .95))


MODELS = {"xsthair": hair, "xamber": amber, "ncjewel": jewel}
SKINS = {"hair": white_hair, "scalp": skin_scrap, "amber": raw_amber, "ruby": red_depth}
LOOKS = {"hair": Look(True, glossiness=40, specular=.45, through=.15, cutout=True), "scalp": Look(glossiness=30, specular=.4), "amber": Look(glossiness=110, specular=1.4, mirror=.45, cube=CUBES + "shinyglass_e.dds", glow=.2),
         "ruby": Look(glossiness=120, specular=1.7, mirror=.3, cube=CUBES + "shinyglass_e.dds", glow=.3)}
FAMILY = Family("ingredients", MODELS, SKINS, LOOKS, reach=3.0, shade=.6, thin=.03)

if __name__ == "__main__":
    run(FAMILY, __doc__)
