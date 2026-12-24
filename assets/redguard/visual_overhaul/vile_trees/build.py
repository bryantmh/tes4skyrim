"""Build Clavicus Vile's great round trees: gnarled red trunks on spread roots, and domed crowns of leafy sprays."""
from functools import partial
from pathlib import Path
import sys

import numpy as np

SOURCE = Path(__file__).resolve().parent
sys.path[:0] = [str(SOURCE.parents[3]), str(SOURCE.parent), str(SOURCE)]

from foliage import muted
from joinery import material
from overhaul_build import source_image
from parts import resampled, sheet, sweep
from refine import Shell, corner_normals, unit
from remodel import Family, Look, Model, run
from scans import Stuff, surface
from setpiece import add_faces, pushed
from skins import Skin, noise, source_pixels, step

BARK = "280_8"
#: Texels a side of the page of sprays, which holds four of them.
PAGE = 1024


def palette(stem):
    """Leaf colors of the source page `stem`, dark to light, a little less poisonous than painted."""
    pixels = source_pixels(source_image(stem)).reshape(-1, 3)
    chosen = np.random.default_rng(4).choice(pixels[pixels.mean(1).argsort()][int(.25 * len(pixels)):int(.97 * len(pixels))], 400)
    chosen = chosen[chosen.mean(1).argsort()]
    return np.clip([muted(color, .36) for color in chosen], 0, 1)


def draw_leaf(page, spot, turn, long, shape, paint):
    """Paint one leaf over `page` (color+alpha, height): from `spot` (row, column) toward `turn`, `shape` (width, lobes)."""
    canvas, height = page
    wide, lobes = shape
    low = np.maximum(np.array(spot, int) - int(1.1 * long), 0)
    high = np.minimum(np.array(spot, int) + int(1.1 * long), canvas.shape[0])
    row, column = np.mgrid[low[0]:high[0], low[1]:high[1]]
    down, across = row - spot[0], column - spot[1]
    share = (across * np.cos(turn) + down * np.sin(turn)) / long
    side = (down * np.cos(turn) - across * np.sin(turn)) / long - .10 * np.sin(2.2 * share)
    inside = np.clip(share, 0, 1)
    edge = wide * np.sin(np.pi * inside ** .72) ** .8 * (1 + lobes * np.cos(inside * 13 + .6)) * (1 - .25 * inside)
    on = (share > 0) & (share < 1) & (np.abs(side) < edge)
    reach = np.abs(side) / np.maximum(edge, 1e-4)
    vein = step(.80, 1.0, np.abs(np.mod((share - .8 * np.abs(side)) * 7, 1) - .5) * 2) * step(1.0, .7, reach)
    rib = step(.030, .008, np.abs(side))
    light = .80 + .28 * reach * (1 - reach) * 2 + .10 * np.sign(side) + .16 * vein + .30 * rib - .22 * step(.18, 0, inside)
    where = np.nonzero(on)
    place = where[0] + low[0], where[1] + low[1]
    canvas[place] = np.column_stack([np.clip(paint * light[on][:, None], 0, 1), np.ones(on.sum())])
    height[place] = 6 * (1 - reach[on] ** 2) + 3 * rib[on] + 1.5 * vein[on] + 2


def spray(page, middle, colors, shape, rng):
    """One leafy spray about `middle` (row, column) of the page: twigs fanning out, leaves in pairs down each, lightest on top."""
    size, leaves = PAGE / 4, []
    for fan in rng.permutation(np.linspace(0, 2 * np.pi, 10)[:-1]):
        fan, long = fan + rng.uniform(-.25, .25), size * rng.uniform(.62, .80)
        for share in np.linspace(.03, 1, 7):
            bend = fan + .35 * (share - .5)
            spot = np.array(middle) + long * share * np.array((np.sin(bend), np.cos(bend)))
            for side in (-1, 1) if share < 1 else (0,):
                leaves.append((share + rng.uniform(-.2, .2), spot, bend + side * rng.uniform(.6, 1.15), size * rng.uniform(.24, .34)))
    for number, (_, spot, turn, long) in enumerate(sorted(leaves, key=lambda one: -one[0])):
        tone = int(len(colors) * np.clip(.30 * number / len(leaves) + rng.uniform(.05, .68), 0, .99))
        reach = np.abs(spot + long * np.array((np.sin(turn), np.cos(turn))) - middle).max()
        if reach < size - 6:
            draw_leaf(page, spot, turn, long, shape, colors[tone] * rng.uniform(1.15, 1.55))


def sprays(stem, shape, seed):
    """The page of four sprays; its clear parts carry the leaves' mean color, so that no edge turns dark."""
    rng, colors = np.random.default_rng(seed), palette(stem)
    canvas = np.zeros((PAGE, PAGE, 4), np.float32)
    canvas[..., :3] = colors.mean(0)
    height = np.zeros((PAGE, PAGE), np.float32)
    for row in (PAGE / 4, 3 * PAGE / 4):
        for column in (PAGE / 4, 3 * PAGE / 4):
            spray((canvas, height), (row, column), colors, shape, rng)
    return Skin(canvas, height, np.full((PAGE, PAGE), .30))


def gloom(stem):
    """The dark leaf mass seen between the sprays."""
    size, colors = (256, 256), palette(stem)
    patch = np.clip(.5 + .5 * noise(size, (20, 20), 3, 5), 0, 1)[..., None]
    return Skin(np.clip((colors[40] * (1 - patch) + colors[200] * patch) * .6, 0, 1), 4 * patch[..., 0], np.full(size, .08))


def lumps(places, size, seed):
    """How far a crown swells at `places`: clumps of boughs about `size` wide, 0 to 1."""
    rng, total = np.random.default_rng(seed), np.zeros(len(places))
    for _ in range(5):
        way = unit(rng.normal(size=3)) * 2 * np.pi / size
        total += np.sin(places @ way + rng.uniform(0, 6.28) + .8 * np.sin(places[:, rng.integers(3)] / size * 2))
    return np.clip(.5 + total / 5, 0, 1)


def crown(model, shell, page, seed, count=900):
    """The crown: a dark mass inside, sprays of leaves on its clumps, each bent back toward the middle, lit as one dome."""
    rng, whole = np.random.default_rng(seed), shell.on(page).rounded(180, .9, 120)
    middle = whole.points.mean(0)
    ways = unit(whole.points - middle)
    swell = 62 * lumps(whole.points, 330, seed) - 34
    inner = Shell(whole.points + ways * (swell - 78)[:, None], whole.faces, whole.points[whole.faces][..., :2] / 260, np.full(len(whole.faces), f"gloom{seed}"))
    add_faces(model, inner, 180, .1)
    corners = whole.points[whole.faces]
    area = np.linalg.norm(np.cross(corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0]), axis=1)
    faces = rng.choice(len(area), count, p=area / area.sum())
    mix = rng.dirichlet((1, 1, 1), count)
    spots = np.einsum("nk,nkj->nj", mix, corners[faces])
    normals = np.einsum("nk,nkj->nj", mix, corner_normals(whole.points, whole.faces, 180).reshape(-1, 3, 3)[faces])
    spots += unit(spots - middle) * (62 * lumps(spots, 330, seed) - 34 - rng.choice((0, 34), count, p=(.7, .3)))[:, None]
    for spot, normal, tall in zip(spots, unit(normals), rng.uniform(150, 215, count)):
        shade = .84 + .20 * (spot[2] - middle[2]) / 400 + rng.uniform(-.10, .10)
        model.add(f"sprays{seed}", spray_card(spot, normal, tall / 2, rng, middle), np.clip(shade, .4, 1.0))


def spray_card(spot, normal, half, rng, middle=None):
    """The corner rows of one spray, `half` its size: a square leaning off the `normal`, its corners drooping, lit from `middle`."""
    lean = unit(normal + .55 * rng.normal(size=3))
    side = unit(np.cross(lean, rng.normal(size=3)))
    up = np.cross(lean, side)
    a, b = np.meshgrid((-1, 0, 1), (-1, 0, 1), indexing="ij")
    points = spot + half * (a[..., None] * side + b[..., None] * up) - (.24 * half * (a ** 2 + b ** 2))[..., None] * lean
    corner = .5 * rng.integers(0, 2, 2)
    rows = sheet(points, corner + .25 + .245 * np.dstack([a, b]))
    out = unit(rows[:, :3] - middle) if middle is not None else np.tile(normal, (len(rows), 1))
    rows[:, 3:6] = unit(out + .35 * rows[:, 3:6] * np.sign((rows[:, 3:6] * out).sum(1, keepdims=True)))
    return rows


def limb_ends(shell):
    """Where the bare limbs of the trunk end: the points farthest from its axis, one for each limb."""
    points = shell.on(BARK).points
    out, ends = np.hypot(*points[:, :2].T), []
    for index in np.argsort(-out):
        if out[index] > 130 and points[index, 2] < -130 and all(np.linalg.norm(points[index] - end) > 130 for end in ends):
            ends.append(points[index])
    return ends


def trunk(model, shell, seed):
    """The trunk: rounded, gnarled limbs with deep bark, spread roots, boughs into the crown and leaves on the bare limbs."""
    rng, bare = np.random.default_rng(seed), shell.on(BARK)
    points, low = bare.points.copy(), bare.points[:, 2].min()
    foot = points[points[:, 2] < low + 40, :2].mean(0)
    fine = Shell(points, bare.faces, bare.uv, bare.page).rounded(130, .9, 34, .28)
    twist = np.arctan2(fine.points[:, 1] - foot[1], fine.points[:, 0] - foot[0]) * 5 + fine.points[:, 2] / 90
    away = np.column_stack([fine.points[:, :2] - foot, np.zeros(len(fine.points))])
    grow = .12 * np.sin(twist) * (np.hypot(*away[:, :2].T) < 110) + .30 * np.exp(-(fine.points[:, 2] - low) / 55)
    add_faces(model, pushed(Shell(fine.points + away * grow[:, None], fine.faces, fine.uv, fine.page), bare, SKINS, {BARK: 7.0}), 80, .12)
    for number, turn in enumerate(np.linspace(0, 2 * np.pi, 8)[:-1] + rng.uniform(-.25, .25, 7)):
        way, reach = np.array((np.cos(turn), np.sin(turn))), rng.uniform(135, 185)
        line = [(*(foot + way * out), low + up) for out, up in ((14, 190), (52, 70), (100, 20), (reach, -5))]
        line[2] = (line[2][0] - 16 * way[1] * (-1) ** number, line[2][1] + 16 * way[0] * (-1) ** number, line[2][2])
        model.add(BARK, sweep(resampled(line, 12), np.interp(np.arange(12), (0, 5, 11), (22, 30, 2.5)) * (1 + .1 * np.sin(np.arange(12) * 1.9)), 8, (1.0, 150.0)))
    top = points[points[:, 2] > points[:, 2].max() - 30].mean(0)
    for turn in np.linspace(0, 2 * np.pi, 8)[:-1] + rng.uniform(-.3, .3, 7):
        way = np.array((np.cos(turn), np.sin(turn)))
        line = [top - (0, 0, 40)] + [np.array((*(top[:2] + out * way), top[2] + up)) for out, up in ((60, 50), (170, 130), (300, 170 + rng.uniform(-40, 60)))]
        model.add(BARK, sweep(resampled(np.array(line), 11), np.linspace(26, 7, 11), 7, (1.0, 150.0)), .7)
    for end in limb_ends(shell):
        way = unit(end - (0, 0, end[2] - 60))
        for _ in range(5):
            tip = end + way * rng.uniform(30, 85) + rng.normal(size=3) * 26
            model.add(BARK, sweep(resampled(np.array((end - 12 * way, (end + tip) / 2 + rng.normal(size=3) * 6, tip)), 6), np.linspace(7, 1.6, 6), 5, (.4, 90.0)))
            model.add(f"sprays{seed}", spray_card(tip, unit(way + (0, 0, .9)), rng.uniform(44, 62), rng), rng.uniform(.75, 1.0))


def ivied(shell, count, rng):
    """Places where the source paints ivy on the stump, with the way out of each: (spots, ways)."""
    faces = np.flatnonzero(shell.page != "426_8")
    corners, uv = shell.points[shell.faces[faces]], shell.uv[faces]
    normal = np.cross(corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0])
    area = np.linalg.norm(normal, axis=1)
    pick, mix = rng.choice(len(area), count, p=area / area.sum()), rng.dirichlet((1, 1, 1), count)
    places, green = np.einsum("nk,nkj->nj", mix, uv[pick]) % 1, np.zeros(count, bool)
    for page in set(shell.page[faces]):
        pixels, on = source_pixels(source_image(page)), shell.page[faces][pick] == page
        row, column = (np.minimum((places[on][:, axis] * size).astype(int), size - 1) for axis, size in ((1, pixels.shape[0]), (0, pixels.shape[1])))
        green[on] = pixels[row, column, 1] > pixels[row, column, 0]
    return np.einsum("nk,nkj->nj", mix, corners[pick])[green], unit(normal[pick])[green]


def wrapped(shell, around=4, tall=75.0):
    """The stump's bark laid round it as one piece, `around` widths of its page, each `tall` units high."""
    bark, corners = shell.page == "red bark", shell.points[shell.faces]
    turn = np.arctan2(corners[..., 1] + 14, corners[..., 0] - 5) / (2 * np.pi)
    turn -= np.round(turn - turn[:, :1])
    shell.uv = np.where(bark[:, None, None], np.dstack([turn * around, -corners[..., 2] / tall]), shell.uv)
    return shell


def stump(shell):
    """The broken red stump: furrowed bark, a torn heart of pale wood, and ivy climbing from its foot."""
    model, rng = Model(), np.random.default_rng(8)
    spots, ways = ivied(shell, 1500, rng)
    shell.page = np.where(shell.page == "426_8", "426_8", "red bark")
    shell = wrapped(shell)
    skins = {page: SKINS[page] for page in ("426_8", "red bark")}
    fine = shell.rounded(60, .6, 4)
    add_faces(model, pushed(fine, shell, skins, {"red bark": 5.0, "426_8": 1.6}), 60, .12)
    for spot, way in zip(spots, ways):
        model.add("ivy", spray_card(spot + 1.2 * way, unit(way + (0, 0, .5)), rng.uniform(4.5, 7.5), rng), rng.uniform(.7, 1.05))
    return model


def tree(shell, page, seed):
    """A whole tree."""
    model = Model()
    trunk(model, shell, seed)
    crown(model, shell, page, seed)
    return model


SKINS = {BARK: partial(material, Stuff("Bark012", .9, relief=5.0, contrast=1.35, gloss=.10, hue=.35), (112, 54, 30), 3),
         "gloom1": partial(gloom, "280_2"), "gloom2": partial(gloom, "280_3"),
         "sprays1": partial(sprays, "280_2", (.34, .16), 1), "sprays2": partial(sprays, "280_3", (.21, .05), 2),
         "ivy": partial(sprays, "426_2", (.36, .12), 3), "426_8": partial(surface, "426_8", Stuff("Wood067", .6, relief=4.0, contrast=1.2, gloss=.1, hue=.3), scale=16, blur=2.0),
         "red bark": partial(material, Stuff("Bark012", 1.0, relief=7.0, contrast=1.7, gloss=.10, hue=.3), (104, 38, 16), 6)}
LEAFY = Look(True, glossiness=9, specular=.06, through=.35, cutout=True)
LOOKS = {BARK: Look(glossiness=10, specular=.2), **dict.fromkeys(("gloom1", "gloom2"), Look(True, glossiness=5, specular=.05)), "sprays1": LEAFY, "sprays2": LEAFY, "ivy": LEAFY, "426_8": Look(True, glossiness=10, specular=.15), "red bark": Look(True, glossiness=10, specular=.2)}
MODELS = {"vr_tree1": partial(tree, page="280_2", seed=1), "vr_tree2": partial(tree, page="280_3", seed=2), "ctre0000": stump}
FAMILY = Family("vile_trees", MODELS, SKINS, LOOKS, reach=150.0, shade=.40, thin=.4)

if __name__ == "__main__":
    run(FAMILY, __doc__)
