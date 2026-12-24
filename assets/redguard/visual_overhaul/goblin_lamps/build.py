"""Build the goblins' lamps: green glass in a copper frame, the claw of ribs one hangs in, and the bone arms that hold them."""
from functools import partial
from pathlib import Path
import sys

import numpy as np

SOURCE = Path(__file__).resolve().parent
sys.path[:0] = [str(SOURCE.parents[3]), str(SOURCE.parent), str(SOURCE)]

from joinery import Joiner, loft, material
from organic import finer, tusk
from parts import beam, resampled, sheet, sweep
from refine import unit
from remodel import Family, Look, run
from scans import Stuff
from skins import Skin, blend, noise, step

BONE = Stuff("Concrete034", .6, relief=2.6, contrast=1.5, gloss=.25, hue=.3)
COPPER = Stuff("Metal023", .6, relief=1.8, contrast=1.1, gloss=.45, hue=.4)
#: The lamp's five-sided rings from the top down, as (height, radius); the first is open in the plain lamp.
PLAIN = ((18.0, 33.0), (-45.1, 57.4), (-88.0, 0.0))
CAGED = ((-100.0, 6.6), (-120.0, 36.4), (-167.0, 50.8), (-203.0, 0.0))
#: One rib of the claw: its height, its middle's distance from the axis, half its width and half its thickness.
RIB = ((-62, 3, 5.4, 4.4), (-70, 14, 6.0, 5.0), (-84, 40, 7.4, 5.6), (-97, 60, 8.4, 6.0), (-122, 78, 8.6, 6.2), (-153, 85.5, 8.6, 6.4), (-182, 77, 8.2, 6.0), (-207, 60, 7.0, 5.0), (-226, 40, 4.8, 3.6), (-241, 18, 1.2, 1.0))
#: The arms' cross-sections from foot to tip: the middle (x, z), half the thickness in the arm's plane, half the width.
SHORT = (((-6, -492), 104, 62), ((-7, -440), 76, 54), ((-8, -370), 53, 44), ((-8, -226), 36, 36), ((-13, -45), 30, 32), ((14, 118), 25, 30), ((64, 278), 19, 26), ((74, 382), 16, 21), ((44, 440), 13, 17), ((14, 474), 9, 13), ((-64, 516), 2, 3))
LONG = (((550, -765), 118, 102), ((556, -700), 100, 92), ((560, -634), 88, 84), ((560, -430), 74, 82), ((498, -4), 60, 78), ((410, 226), 46, 72), ((303, 416), 35, 65), ((79, 616), 25, 61), ((-213, 743), 23, 56), ((-530, 723), 15, 40), ((-670, 693), 3, 5))


def glass(size=512):
    """Thick green glass: clouds, bubbles and paler lumps, lit from behind."""
    broad, fine = noise((size, size), (4, 4), 4, 3), noise((size, size), (13, 13), 3, 8)
    lumps = np.clip(1.6 * fine - .5, 0, 1)
    color = np.array((.07, .50, .07)) * (1 + .4 * broad)[..., None] + np.array((.22, .40, .12)) * lumps[..., None]
    return Skin(np.clip(color, 0, 1), 3.0 * broad + 2.0 * lumps, np.full((size, size), .85, np.float32))


def old_bone(size=1024):
    """Bone long in the damp: checked, stained, moss in its hollows."""
    skin = material(BONE, (112, 102, 88), 5, size, .5)
    checks = noise((size, size), (5, 26), 4, 11)
    crack = step(.07, .0, np.abs(checks)) * step(-.1, .3, noise((size, size), (6, 6), 3, 12))
    moss = step(.15, .75, noise((size, size), (9, 9), 5, 13) + .4 * noise((size, size), (40, 40), 2, 14))
    color = blend(blend(skin.color, (.07, .06, .045), .75 * crack), (.15, .165, .075), .7 * moss)
    return Skin(color, skin.height - 5 * crack + 2 * moss, skin.gloss * (1 - .6 * moss))


def corners(height, radius, middle):
    """The five corners of a ring of the lamp, the first at the source's own angle."""
    turn = np.radians(90 + 72 * np.arange(5))
    return np.column_stack([middle[0] + radius * np.cos(turn), middle[1] + radius * np.sin(turn), np.full(5, height)])


def lamp(model, rings, middle=(0.0, 0.0), thick=2.6):
    """The glass between five-sided `rings`, a little proud between its bars, and a forged copper bar along every edge."""
    loops = [corners(*ring, middle) for ring in rings]
    bar = beam(1, .8, .3)
    for upper, lower in zip(loops, loops[1:]):
        for i in range(5):
            quad = np.array([[upper[i], upper[(i + 1) % 5]], [lower[i], lower[(i + 1) % 5]]])
            across, down = np.meshgrid(np.linspace(0, 1, 5), np.linspace(0, 1, 5))
            spots = (quad[0, 0] * ((1 - across) * (1 - down))[..., None] + quad[0, 1] * (across * (1 - down))[..., None] + quad[1, 0] * ((1 - across) * down)[..., None] + quad[1, 1] * (across * down)[..., None])
            way = unit(np.cross(quad[1, 0] + quad[1, 1] - quad[0, 0] - quad[0, 1], quad[0, 1] - quad[0, 0] + quad[1, 1] - quad[1, 0]))
            way = way * np.sign(way @ (quad.reshape(-1, 3).mean(0) - (*middle, -45.0 if rings is PLAIN else -150.0)))
            proud = 2.2 * (16 * across * (1 - across) * down * (1 - down))[..., None]
            model.add("glass", sheet(spots + way * proud, np.dstack([across + .37 * i, down + .21 * i]), flip=True))
            model.add("copper", sweep(resampled(np.array([upper[i], lower[i]]), 4), thick, bar, (.3, 60.0), way, turned=True))
    for ring in loops:
        if np.ptp(ring[:, 0]) > 1:
            for a, b in zip(ring, np.roll(ring, -1, 0)):
                model.add("copper", sweep(resampled(np.array([a, b]) + (b - a) * np.array([[-.01], [.01]]), 4), thick * 1.1, bar, (.3, 60.0), (0, 0, 1), turned=True))


def plain_lamp(shell):
    """The lamp that hangs alone: open above, on a three-sided copper hook bar held by struts."""
    model, middle = Joiner(seed=1, vary=.04), (.9, .6)
    lamp(model, PLAIN, middle)
    foot, top = np.array(((-10.2, -13.5, -3.1), (-10.2, 14.7, -3.1), (14.1, .6, -3.1))), np.array(((-5.0, -6.0, 80.2), (-5.0, 7.1, 80.2), (6.5, .6, 73.0)))
    loops = []
    for share, size in ((0, .9), (.02, 1), (.3, 1), (.6, 1), (.97, 1), (1, .85)):
        ring = foot + (top - foot) * share
        ring = ring.mean(0) + (ring - ring.mean(0)) * size
        loops.append(np.concatenate([[a + (b - a) * .12, a + (b - a) * .88] for a, b in zip(ring, np.roll(ring, -1, 0))]))
    model.lay("copper", loft, loops, crease=35.0)
    for spot in corners(18.0, 32.0, middle):
        model.add("copper", sweep(np.array([(middle[0], middle[1], 6.0), (*(np.array(middle) + .5 * (spot[:2] - middle)), 13.0), spot]), 1.5, 6, (.2, 60.0)))
    return model


def caged_lamp(shell):
    """The lamp in its claw: five curved ribs growing from one bone, their points drawn in under the glass."""
    size = np.ptp(shell.points[:, 2]) / 242
    model = Joiner(seed=2, vary=.07)
    lamp(model, CAGED, thick=2.2)
    stem = [((0, 0, z), size, size, (1, 0, 0)) for z, size in ((-101, 5.4), (-92, 6.2), (-74, 7.4), (-64, 9.6), (-56, 9.4), (-46, 7.2), (-24, 6.2), (-6, 6.6), (1, 6.2))]
    tusk(model, "bone", stem, 10, 5)
    for number, turn in enumerate(np.radians(72 * np.arange(5) + 1)):
        out, side = np.array((np.cos(turn), np.sin(turn), 0)), np.array((-np.sin(turn), np.cos(turn), 0))
        fine, _ = finer([(out * far + (0, 0, z), thick, wide) for z, far, wide, thick in RIB], side, 22)
        tusk(model, "bone", fine, 8, 20 + number)
    for rows in model.rows.values():
        for part in rows:
            part[:, :3] *= size
    return model


def arm(shell, sections=SHORT, count=40):
    """A bone arm rooted in the cave floor, swelling where one length of it grows into the next."""
    model = Joiner(seed=3, vary=.03)
    fine, at = finer([((x, 0, z), thick, wide) for (x, z), thick, wide in sections], (0, 1, 0), count)
    ringed = []
    for where, (spot, thick, wide, across) in zip(np.linspace(0, at[-1], count), fine):
        swell = 1 + .09 * np.exp(-(np.abs(at[2:-1:2] - where).min() / (.022 * at[-1])) ** 2)
        ringed.append((spot, thick * swell, wide * swell, across))
    tusk(model, "bone", ringed, 16, 9, .045)
    return model


SKINS = {"glass": glass, "copper": partial(material, COPPER, (124, 58, 28), 3, 512, .35), "bone": old_bone}
LOOKS = {"glass": Look(True, glossiness=110, specular=1.4, glow=1.2), "copper": Look(True, glossiness=45, specular=.8, mirror=.25), "bone": Look(glossiness=28, specular=.35)}
FAMILY = Family("goblin_lamps", {"cv_lamp1": plain_lamp, "cv_lamp2": arm, "cv_lamp3": caged_lamp, "cv_lamp4": partial(arm, sections=LONG, count=44), "cv_lamp5": caged_lamp},
                SKINS, LOOKS, reach=30.0, shade=.6)

if __name__ == "__main__":
    run(FAMILY, __doc__)
