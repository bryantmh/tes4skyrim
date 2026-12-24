"""Build the observatory's orrery: a gilded dais, the domed hub with its claw, jointed arms, piped rings, and the worlds they carry."""
from functools import partial
from pathlib import Path
import sys

import numpy as np

SOURCE = Path(__file__).resolve().parent
sys.path[:0] = [str(SOURCE.parents[3]), str(SOURCE.parent), str(SOURCE)]

from building import settled
from joinery import material
import pages
from parts import beam, lathe, sheet, sweep
from planets import world
from plated import Drawing, carve
from refine import unit
from remodel import Family, Look, Model, run
from scans import Stuff
from setpiece import BULGE, molding, painted_lines

PLATES = ("240_0", "240_2", "240_3", "240_4", "240_8")
DRAWING = Drawing(pages.LAYERS, pages.FITTINGS, pages.DOMES, PLATES)
TURNS = np.radians(np.arange(8) * 45)
#: Each ring's corners: the outer one, the great blade's tilted one, and the small one on its handle.
OUTER = np.column_stack([362 * np.cos(TURNS), 362 * np.sin(TURNS), 0 * TURNS])
TILTED = np.array([(-230, 0, 127), (-161, 191, 87), (4, 270, -12), (168, 191, -103), (200, 93, -122), (238, 0, -143), (200, -93, -122),
                   (168, -191, -103), (4, -270, -12), (-161, -191, 87)], float)
SMALL = np.column_stack([-636 + 153 * np.cos(TURNS), 0 * TURNS, 153 * np.sin(TURNS)])
#: A turned collar as (place along, radius), both in tube radii.
COLLAR = np.array(((-.34, .9), (-.3, 1.22), (.3, 1.22), (.34, .9)))


# ---------------------------------------------------------------------------
# Parts
# ---------------------------------------------------------------------------

def carved_faces(model, shell, fineness, trim=0.0):
    """Every page of `shell` cut to its drawing, with a bead of `trim` half width round the plates' outlines."""
    carve(model, shell, DRAWING, fineness)
    if trim:
        molding(model, "gilt", shell, PLATES, None, (trim, trim), least=6 * trim)


def mitred(model, corners, up):
    """A closed ring of beveled bars that meet at true corners, each corner held in a wider sleeve; `up` is its axis."""
    for before, corner, after in zip(np.roll(corners, 1, 0), corners, np.roll(corners, -1, 0)):
        model.add("gilt", sweep(np.linspace(corner, after, 3), 1.0, beam(9, 11), (1.0, 90.0), up=up))
        for end in (before, after):
            way = unit(end - corner)
            model.add("gilt", sweep(np.linspace(corner - 3 * way, corner + 22 * way, 2), 1.0, beam(11.5, 13), (1.0, 90.0), up=up))
            model.add("pipe", sweep(np.linspace(corner + 22 * way, corner + 27 * way, 2), 1.0, beam(10.5, 12.2), (1.0, 90.0), up=up))


def ring(model, corners, radius):
    """A closed ring of straight tubes: a gilded elbow between two collars at each corner."""
    shares = np.linspace(0, 1, 5)[:, None]
    for before, corner, after in zip(np.roll(corners, 1, 0), corners, np.roll(corners, -1, 0)):
        ends = [corner + unit(end - corner) * min(.15 * np.linalg.norm(end - corner), 42.0) for end in (before, after)]
        bend = (1 - shares) ** 2 * ends[0] + 2 * shares * (1 - shares) * corner + shares ** 2 * ends[1]
        model.add("gilt", sweep(np.vstack([1.15 * ends[0] - .15 * corner, bend, 1.15 * ends[1] - .15 * corner]), .96 * radius, 10, (1.0, 90.0)))
        for end in ends:
            model.add("gilt", lathe(end, corner - end, radius * COLLAR, 10, (1.0, 60.0)))
        model.add("pipe", sweep(np.array([ends[1], (corner + after) / 2, after + corner - ends[1]]), .9 * radius, 10, (1.0, 120.0)))


def rod(model, start, end, radius):
    """A copper rod along x with turned gilded ends."""
    long, way = end - start, (1, 0, 0)
    turned = ((0, 0), (0, 1), (.1, 1.18), (.25, 1.18), (.32, 1), (.68, 1), (.75, 1.18), (.9, 1.18), (1, 1), (1, 0))
    for low in (start, end - .16 * long):
        model.add("gilt", lathe((low, 0, 0), way, [(.16 * long * share, radius * wide) for share, wide in turned], 14, (1.0, 80.0)))
    model.add("pipe", sweep(np.array([(start + share * long, 0, 0) for share in (.15, .5, .85)]), .92 * radius, 14, (1.0, 120.0)))


# ---------------------------------------------------------------------------
# Models
# ---------------------------------------------------------------------------

def dais(shell):
    """The round floor plate: its sixteen sides drawn out to a true circle, with its slotted rim and banded edge."""
    fine = settled(shell).split(60)
    place = fine.points.copy()
    off = (np.arctan2(place[:, 1], place[:, 0]) % (np.pi / 8)) - np.pi / 16
    place[:, :2] *= (np.cos(off) / np.cos(np.pi / 16))[:, None]
    model = Model()
    fine = type(fine)(place, fine.faces, fine.uv, fine.page)
    carved_faces(model, fine, 14.0)
    for line in painted_lines(fine, "243_0", 1, .184):
        model.add("pipe", sweep(line, 5.5, 8, (1.0, 120.0)))
    return model


def hub(shell):
    """The domed hub with the claw standing over it; the dome is rounded, the claw's plates stay flat."""
    model, fine = Model(), settled(shell).rounded(38, .8, 40, BULGE, (*PLATES, "243_8"))
    carved_faces(model, fine.pick(fine.page != "240_5"), 8.0, 2.0)
    model.add("world_240_5", wrapped(fine.on("240_5").rows(60)))
    return model


def wrapped(rows):
    """Corner `rows` of a dome about the z axis with the map of a globe laid round it, unbroken where the map meets itself."""
    turn = (np.arctan2(rows[:, 1], rows[:, 0]) / (2 * np.pi)).reshape(-1, 3)
    turn -= np.round(turn - turn[:, :1])
    rows[:, 6], rows[:, 7] = turn.ravel(), .5 - .42 * (rows[:, 2] - rows[:, 2].min()) / np.ptp(rows[:, 2])
    return rows


def arm(shell):
    """The jointed arm."""
    model = Model()
    carved_faces(model, settled(shell), 3.0, 1.3)
    return model


def blade(shell):
    """The great blade on its toothed ring, with the tilted ring of pipes and the rod that holds the next arm."""
    model, shell = Model(), settled(shell)
    far = shell.points[shell.faces][..., 0].min(1) > 322
    carved_faces(model, shell.pick((shell.page != "243_3") & ~far), 13.0, 3.5)
    ring(model, TILTED, 11.0)
    rod(model, 318, 513, 13.0)
    return model


def handled(shell):
    """The gilded ring on its rod, and the socket the rod sits in."""
    model = Model()
    carved_faces(model, settled(shell).on("243_2", "243_7"), 4.0)
    mitred(model, SMALL, (0, 1, 0))
    model.add("gilt", lathe((-494, 0, 0), (1, 0, 0), ((0, 0), (0, 11), (6, 17), (16, 18), (22, 15), (30, 15)), 14, (1.0, 80.0)))
    rod(model, -470, -322, 15.0)
    return model


def wings(shell):
    """The two winged brackets and the bars that join them to the arm."""
    model, shell = Model(), settled(shell)
    carved_faces(model, shell.pick(shell.page != "243_3"), 10.0, 2.0)
    for low, high in ((-101, -14), (14, 101)):
        model.add("pipe", sweep(np.array([(1, low, -2), (1, (low + high) / 2, -2), (1, high, -2)]), 1.0, beam(8, 4.5), (.6, 90.0)))
    return model


def outer(_):
    """The great ring round the whole."""
    model = Model()
    ring(model, OUTER, 13.0)
    return model


def ball(radius, stem, _):
    """A world of the given `radius`."""
    turn, tilt = np.meshgrid(np.linspace(0, 2 * np.pi, 37), np.linspace(0, np.pi, 19))
    ways = np.dstack([np.sin(tilt) * np.cos(turn), np.sin(tilt) * np.sin(turn), np.cos(tilt)])
    rows, model = sheet(radius * ways, np.dstack([turn / (2 * np.pi), tilt / np.pi])), Model()
    rows[:, 3:6] = rows[:, :3] / radius
    model.add(f"world_{stem}", rows)
    return model


WORLDS = {"240_5": partial(world, swirl=.4, seed=1), "240_6": partial(world, swirl=.3, sparks=1.2, seed=2), "240_7": partial(world, swirl=.45, bands=1.8, seed=3),
          "240_9": partial(world, swirl=.2, channels=1.4, seed=4), "240_10": partial(world, swirl=.5, bands=1.3, seed=5),
          "240_11": partial(world, swirl=.4, bands=1.6, seed=6), "240_12": partial(world, swirl=.2, channels=1.4, seed=7)}
BALLS = {"04": (97, "240_10"), "07": (97, "240_6"), "08": (97, "240_7"), "09": (64, "240_9"), "10": (64, "240_11"), "11": (97, "240_5"),
         "14": (40, "240_12"), "15": (25, "240_11"), "16": (40, "240_7")}
MODELS = {"ob_ory00": dais, "ob_ory01": hub, "ob_ory02": arm, "ob_ory03": blade, "ob_ory05": handled, "ob_ory06": wings, "ob_ory12": outer}
SKINS = pages.SKINS | {f"world_{stem}": partial(painter, stem) for stem, painter in WORLDS.items()} | {
    "gilt": partial(material, pages.GOLD, (132, 90, 34), 1), "pipe": partial(material, pages.COPPER, (96, 46, 38), 2),
    "amber": partial(material, pages.COPPER, (124, 78, 28), 3, 512), "lens": partial(material, Stuff("Metal023", relief=.15, contrast=.3, gloss=.95, hue=.1), (26, 30, 38), 4, 256)}
METAL, GLOBE = Look(True, glossiness=45, specular=.8, mirror=.35), Look(glossiness=70, specular=.8)
FAMILY = Family("orrery", MODELS | {f"ob_ory{number}": partial(ball, *how) for number, how in BALLS.items()}, SKINS,
                {page: GLOBE if page.startswith(("world", "lens")) else METAL for page in SKINS}, reach=60.0, shade=.7, thin=(4.0, 2.0, 2.0, 2.0))

if __name__ == "__main__":
    run(FAMILY, __doc__)
