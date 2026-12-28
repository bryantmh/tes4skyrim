"""Build the shop signs: painted driftwood, and plaques of stone and iron with their pieces set in them, hung from forged straps."""
from functools import partial
from pathlib import Path
import sys

import numpy as np

SOURCE = Path(__file__).resolve().parent
sys.path[:0] = [str(SOURCE.parents[3]), str(SOURCE.parent), str(SOURCE)]

from joinery import Joiner, box, loft, material, rivet
import pages
from parts import circle, lathe, sweep
from plated import Drawing, carve
from refine import Shell, unit
from relief import crags
from remodel import Family, Look, run
from scans import Stuff
from setpiece import add_faces

#: Domes on the faces: the smith's rivets.
DOMES = {"149_2": ("iron", tuple((x, y, 1.9, 1.9, 1.1) for x, y in pages.RIVETS))}
#: The slabs whose picture is only paint.
WOODEN = ("walnut", "cherry")
DRAWING = Drawing(pages.LAYERS, domes=DOMES)
#: A goblet's outline as (height, radius).
CUP = ((0, 0), (0, 9), (1.5, 9), (3, 6), (5, 2.6), (12, 2.0), (20, 1.8), (26, 2.6), (30, 3.6), (31.5, 8), (34, 10.6), (52, 11.4), (53, 11.0), (52, 10.4), (40, 9.6))
#: The hammer head's stations as (place along it, size), and its section.
HEAD = ((-11, 4.2), (-10.2, 5.0), (-5.5, 5.0), (-4.6, 4.2), (4.6, 4.2), (5.5, 5.0), (10.2, 5.0), (11, 4.2))
SECTION = ((-1, -.7), (-.7, -1), (.7, -1), (1, -.7), (1, .7), (.7, 1), (-.7, 1), (-1, .7))


def sign(page, shell):
    """One sign: its two carved faces, its worn edge, and what hangs it."""
    model, slab = Joiner(seed=3), pages.CUT_FROM.get(page, "walnut")
    spots = shell.points[shell.faces]
    level = np.abs(unit(np.cross(spots[:, 1] - spots[:, 0], spots[:, 2] - spots[:, 0]))[:, 1]) > .9
    strap = (np.abs(spots[..., 0]).max(1) < 6) & (spots[..., 2].max(1) > -8)
    named = np.where(level & (shell.page == page), page, slab)
    whole = Shell(shell.points, shell.faces, shell.uv, named).pick(~strap)
    if slab in WOODEN:
        add_faces(model, weathered(whole, page), 50)
    else:
        carve(model, whole.on(page), DRAWING, 1.6, (3, 3, 2, 2))
        add_faces(model, whole.on(slab).split(14).softened(1, .2, 60), 40)
    front, back = closed(model, whole.on(page), slab)
    hanger(model, front, back)
    if page in FITTED:
        FITTED[page](model)
    return model


def flat_map(corners, uv, places):
    """The texture places of `places` on the one map of the largest of the flat triangles `corners`."""
    sides = corners[:, 1:] - corners[:, :1]
    big = np.abs(np.linalg.det(sides)).argmax()
    way = np.linalg.solve(sides[big], uv[big, 1:] - uv[big, 0])
    return (places - corners[big, 0]) @ way + uv[big, 0]


def weathered(whole, page, size=4.2):
    """The board as a driftwood plank: its rim worn round and eaten back, splintered along the grain, its paint left in place."""
    fine, flat = whole.split(size), whole.on(page)
    front = flat.pick(unit(np.cross(*np.moveaxis(np.diff(flat.points[flat.faces], axis=1), 1, 0)))[:, 1] < 0)
    ends = front.points[front.open_edges()][..., [0, 2]]
    at, points = fine.points[:, [0, 2]], fine.points.copy()
    way = ends[:, 1] - ends[:, 0]
    share = np.clip(np.einsum("nek,ek->ne", at[:, None] - ends[None, :, 0], way) / (way ** 2).sum(1), 0, 1)
    away = np.linalg.norm(at[:, None] - ends[None, :, 0] - share[..., None] * way, axis=2)
    deep = away.min(1)
    inward = unit(np.column_stack([-way[:, 1], way[:, 0]]))
    spots = front.points[front.faces][..., [0, 2]].mean(1)
    middle = ends.mean(1)
    inward *= np.sign(np.einsum("ek,ek->e", inward, spots[np.linalg.norm(middle[:, None] - spots, axis=2).argmin(1)] - middle))[:, None]
    inward = unit(np.exp(-(away - deep[:, None]) / 2) @ inward)
    held = np.clip((np.hypot(at[:, 0], (at[:, 1] - at[:, 1].max()) / 2) - 9) / 8, 0, 1)
    waves = np.sin(at[:, 0] / 9 + 1.7 * np.sin(at[:, 1] / 13)) + .6 * np.sin(at[:, 1] / 5.3 + at[:, 0] / 17)
    eaten = held * np.exp(-deep / 6) * (1.3 + .7 * waves + .7 * crags(points * (.12, .3, 1), 12.0, 4) * np.abs(inward[:, 0]))
    points[:, [0, 2]] += inward * np.maximum(eaten, 0)[:, None]
    heart = np.ptp(points[:, 1]) / 2 + points[:, 1].min()
    points[:, 1] = heart + (points[:, 1] - heart) * (1 - .62 * held * np.exp(-deep / 3.2)) + held * (.9 * np.sin(at[:, 0] / 23 + at[:, 1] / 60) + .5 * crags(points * (.15, 1, 1), 14.0, 9))
    uv, on = fine.uv.copy(), fine.page == page
    for facing in (-1, 1):
        some, source = (chosen & (np.sign(one.points[one.faces][..., 1].mean(1) - heart) == facing) for one, chosen in ((fine, on), (flat, flat.page == page)))
        uv[some] = flat_map(flat.points[flat.faces[source]][..., [0, 2]], flat.uv[source], points[fine.faces[some]][..., [0, 2]])
    return Shell(points, fine.faces, uv, fine.page)


def closed(model, faces, slab):
    """Board behind the carved `faces` and under the strap, where the source leaves the slab open; its (front, back)."""
    spots = faces.points[faces.faces].reshape(-1, 3)
    front, back = spots[:, 1].min(), spots[:, 1].max()
    middle, top = (front + back) / 2, spots[np.abs(spots[:, 0]) < 6, 2].max()
    if slab in WOODEN:
        model.lay(slab, box, (-10, front + .8, top - 9), (9, back - .8, top - .1), bevel=.6)
        return front, back
    behind = Shell(faces.points * (1, .75, 1) + (0, .25 * middle, 0), faces.faces, faces.uv, np.full(len(faces.faces), slab))
    model.add(slab, behind.rows(20), .7)
    model.lay(slab, box, (-13, front + .3, top - 6), (12, back - .3, top), bevel=.6)
    return front, back


def hanger(model, front, back):
    """Two forged straps bolted through the top of the slab, and the ring they hang by."""
    middle = (front + back) / 2
    for y, way in ((front, -1), (back, 1)):
        path = ((y + .8 * way, -26.2), (y + .8 * way, -22), (y + .6 * way, -12), (middle + 2.4 * way, -4), (middle + 1.4 * way, 2))
        model.add("iron", loft(np.array([[(-1 + dx, py + dy, z) for dx, dy in ((-3.4, -.7), (3.4, -.7), (3.4, .7), (-3.4, .7))] for py, z in path]), 5, tile=30.0))
        model.add("iron", rivet((-1, y + 1.5 * way, -24.4), (0, way, 0), 1.3))
    ring = circle(16) * 6.4
    model.add("iron", sweep(np.column_stack([np.full(17, -1.0), ring[:, 0] + middle, ring[:, 1] + 1]), 1.15, 7, (.3, 30.0)))
    model.lay("iron", box, (-4.4, middle - 1.6, -5.5), (2.4, middle + 1.6, -2.5), bevel=.5)


def goblets(model):
    """The silversmith's cup, standing in the niche of each face."""
    for y in (-6.4, 6.4):
        model.add("silver", lathe((-3.4, y, -86), (0, 0, 1), CUP, 14, (1.0, 40.0)))


def hammers(model):
    """The smith's hammer across the plate of each face: a wrapped haft in a forged head."""
    out, coil = np.array((0, 1, 0)), np.linspace(0, 2 * np.pi * 7, 57)[:, None]
    for y, way in ((-9.4, 1), (9.4, -1)):
        low, high = np.array((-20 * way, y, -80.0)), np.array((9 * way, y, -44.0))
        along = unit(high - low)
        side = np.cross(along, out)
        model.add("haft", sweep(np.array([low, (low + high) / 2, high + 5 * along]), 1.5, 8, (.4, 40.0)))
        model.add("cord", sweep(low + along * (1 + 13 * coil / coil[-1]) + 1.75 * (np.cos(coil) * side + np.sin(coil) * out), .5, 5, (.1, 20.0)))
        model.add("steel", loft(np.array([[high + side * far + along * a * size + out * b * size * .62 for a, b in SECTION] for far, size in HEAD]), 6, tile=24.0))


FITTED = {"149_1": goblets, "149_2": hammers}
SIGNS = {"sign01": "149_1", "sign02": "149_4", "sign03": "149_0", "sign04": "149_2", "sign05": "149_3", "sign06": "149_5", "sign07": "149_6", "sign08": "149_7"}
SKINS = pages.SKINS | {name: partial(material, *cut, seed, 512) for seed, (name, cut) in enumerate(pages.SLABS.items())} | {
    "iron": partial(material, pages.IRON, (58, 56, 54), 5, 512), "steel": partial(material, Stuff("Metal023", .8, relief=1.4, contrast=.45, gloss=.5, hue=.2), (92, 91, 90), 8, 256),
    "silver": partial(material, Stuff("Metal023", .6, relief=.6, contrast=.25, gloss=.75, hue=.1), (150, 148, 142), 7, 256, dirt=.4),
    "haft": partial(material, Stuff("Wood062", .7, relief=2.0, gloss=.14), (104, 74, 44), 9, 256), "cord": partial(material, Stuff("Fabric030", .5, relief=1.2, contrast=.8, gloss=.1), (84, 60, 38), 10, 256)}
METAL = ("iron", "silver", "steel", "plate", "149_2")
FAMILY = Family("signs", {name: partial(sign, page) for name, page in SIGNS.items()}, SKINS,
                {skin: Look(glossiness=45, specular=.8, mirror=.35) if skin in METAL else Look(glossiness=16, specular=.3) for skin in SKINS}, reach=12.0, shade=.6, thin=(1.0, 1.0, 1.0, 1.5))

if __name__ == "__main__":
    run(FAMILY, __doc__)
