"""The dolphin, the shark under Redguard's bare fin, the giant fish off the coast, and the swamp's tentacle."""
import numpy as np

from forms import ball, body, both, foil, mix, mottle, ramp, rod, smooth
from parts import lathe
from remodel import Model
from asset_convert.nif.rigged import FRAME_RATE, Rig, chain_turns, quaternion

SLATE, FLANK, BELLY = (.33, .38, .43), (.58, .63, .67), (1.0, 1.0, 1.0)
STEEL, PALE, INK = (.33, .35, .37), (.88, .89, .88), (.05, .05, .06)
DEEP, WEED, SPINE, SAPPHIRE = (.13, .15, .19), (.12, .24, .15), (.62, .57, .32), (.08, .13, .36)
FLESH, TEAL, CUP = (.46, .22, .17), (.08, .36, .33), (.82, .60, .50)
#: The middle of each ring of `TENTA001` in its six frames, from the root to the tip.
TENTACLE = np.array((
    ((-.7, 19.7, 19.1), (-4.4, 24.7, 46.1), (-6.7, 25.7, 62.7), (-1.9, 10.1, 80.5), (-2.4, -8.3, 85.5), (-3.2, -26.4, 68.6)),
    ((-.7, 26.3, 29.1), (-4.1, 31.4, 56.0), (-6.5, 38.3, 74.1), (-7.3, 31.6, 97.8), (-2.4, 22.3, 119.6), (3.1, -3.5, 134.7)),
    ((-.7, 29.7, 35.8), (-.9, 34.0, 63.7), (-2.0, 44.6, 84.2), (-3.7, 57.3, 103.4), (-5.5, 69.1, 122.2), (-9.3, 73.9, 156.0)),
    ((-.7, 9.7, 35.8), (11.5, 6.6, 63.9), (14.0, 11.4, 91.6), (9.6, 17.4, 111.1), (2.9, 29.1, 128.5), (-9.6, 55.8, 147.3)),
    ((-.7, -10.3, 35.8), (-1.2, -29.0, 52.1), (-6.0, -54.1, 53.7), (-22.1, -72.7, 43.8), (-32.4, -80.9, 31.9), (-38.2, -84.1, 8.7)),
    ((-.7, -18.6, 11.6), (-1.2, -37.3, 27.9), (-6.0, -62.4, 29.6), (-22.1, -81.0, 19.6), (-32.4, -89.2, 7.7), (-38.2, -92.4, -15.4))))


def swaying(joints, axis, reach, seconds, frames=17):
    """A tail that beats about `axis`, each of the `joints` (y, z), from the body back, a little later than the last."""
    names = ["Body"] + [f"Tail {i + 1}" for i in range(len(joints))]
    beat = np.linspace(0, 2 * np.pi, frames)
    turns = {name: quaternion(axis, angle * np.sin(beat - .7 * i)) for i, (name, angle) in enumerate(zip(names[1:], reach))}
    edges = [y for y, _ in joints]

    def share(points):
        """Shares by how far back each point lies, blended round every joint."""
        gap = .35 * np.abs(np.diff(edges)).mean()
        past = [np.ones(len(points))] + [ramp(y + gap, y - gap, points[:, 1]) for y in edges] + [np.zeros(len(points))]
        return np.column_stack([a - b for a, b in zip(past, past[1:])])

    return Rig(dict(zip(names, [(0, 0, 0), *((0, y, z) for y, z in joints)])), dict(zip(names, ["", *names])), share, turns,
               np.linspace(0, seconds, frames))


DOLPHIN_RIG = swaying(((-22, 5), (-46, -7), (-66, -21)), (1, 0, 0), (3, 6, 11), 1.1)
SHARK_RIG = swaying(((-40, -26), (-85, -24), (-122, -20)), (0, 0, 1), (4, 8, 12), 1.8)


def dolphin_coat(rows):
    """Slate above, a paler flank and a white belly, as the source's page paints it."""
    down = -rows[:, 5] + .1 * mottle(rows[:, :3], 40)
    return mix(mix(SLATE, FLANK, ramp(-.45, .15, down)), BELLY, ramp(.2, .45, down))


def dolphin(_shell):
    """A dolphin in the bent leap of the source."""
    model = Model()
    spine = ((0, 63, -4.4, .5, .5, .4), (0, 57, -.6, 2.6, 1.9, 1.7), (0, 50, 1.6, 3.7, 2.8, 2.9), (0, 46, 4.6, 7.0, 6.4, 6.3), (0, 40, 8.4, 10.2, 9.8, 9.6),
             (0, 31, 11.0, 12.4, 12.2, 12.2), (0, 14, 11.3, 14.0, 12.4, 13.8), (0, -6, 8.6, 13.8, 11.4, 13.0), (0, -26, 2.8, 10.8, 9.8, 10.6),
             (0, -46, -7.0, 6.4, 7.6, 7.4), (0, -62, -18.6, 2.9, 5.0, 4.8), (0, -73, -29.0, 1.8, 2.6, 2.4), (0, -79, -36.0, .5, .5, .5))
    model.add("hide", rows := body(spine, 70, 30, tile=(1, 60)), dolphin_coat(rows))
    dorsal = foil(((0, 9, 21.5), (0, -4, 30), (0, -17.5, 37.4)), ((0, -13, 17), (0, -13.6, 25), (0, -18, 37)), 1.5, 14)
    model.add("hide", dorsal, SLATE)
    flipper = foil(((9.5, 24, 1.5), (26, 6, -7), (41, -20, -12)), ((11, 7, -.5), (24, -8, -8), (40, -21.5, -12)), 1.5, 16)
    both(model, "hide", flipper, SLATE)
    fluke = foil(((0, -64, -20), (12, -72, -28), (23.5, -86, -41)), ((0, -78, -37.5), (11, -79.5, -36), (23, -87.5, -42)), 1.3, 16)
    both(model, "hide", fluke, SLATE)
    both(model, "eye", ball((9.2, 41.5, 5.2), (.8, 1.2, .9), 10), INK)
    both(model, "hide", rod(((.6, 62.4, -4.6), (3.0, 55, -1.2), (4.2, 49, .4), (8.4, 44, 2.2)), .28, 6), (.16, .18, .2))
    return model


def shark_coat(rows):
    """Steel gray above with a hard line down to a pale belly."""
    return mix(STEEL, PALE, ramp(.12, .5, -rows[:, 5] + .12 * mottle(rows[:, :3], 30)))


def shark(_shell):
    """A reef shark below the source's fin, which keeps its size and place."""
    model = Model()
    spine = ((0, 106, -27, 1.0, .8, .8), (0, 100, -26.5, 7.5, 3.8, 4.4), (0, 86, -26, 13.5, 8.0, 8.8), (0, 64, -25, 18.5, 14.0, 14.0), (0, 34, -24, 21.5, 20.5, 19.0),
             (0, 0, -24, 21.5, 24.5, 20.5), (0, -34, -24, 17.0, 20.0, 17.0), (0, -72, -23, 10.0, 12.5, 11.0), (0, -104, -21, 5.0, 7.0, 6.4), (0, -124, -19, 3.0, 5.0, 4.6), (0, -134, -17, .8, 1.6, 1.4))
    model.add("hide", rows := body(spine, 76, 30, tile=(1, 80)), shark_coat(rows))
    dorsal = foil(((0, 20, -3), (0, 11, 13), (0, -2, 28.5), (0, -18, 35)), ((0, -22, -5), (0, -17, 8), (0, -15.4, 22), (0, -18.6, 34.6)), 1.6, 18)
    model.add("hide", dorsal, STEEL)
    small = foil(((0, -82, -13), (0, -90, -4)), ((0, -93, -14), (0, -95, -5)), .7, 8)
    model.add("hide", small, STEEL)
    upper = foil(((0, -118, -17), (0, -138, 6), (0, -160, 30)), ((0, -134, -20), (0, -146, 0), (0, -161, 29)), 1.4, 16)
    lower = foil(((0, -122, -21), (0, -136, -38), (0, -143, -46)), ((0, -134, -19), (0, -139, -32), (0, -144, -45)), 1.2, 12)
    for fin in (upper, lower):
        model.add("hide", fin, STEEL)
    both(model, "hide", foil(((16, 44, -34), (36, 24, -43), (58, -2, -51)), ((16, 20, -35), (34, 8, -43), (57, -5, -51)), 1.6, 16), shark_coat)
    both(model, "hide", foil(((8, -56, -35), (19, -72, -41)), ((8, -70, -35), (18, -76, -41)), .8, 8), shark_coat)
    both(model, "eye", ball((12.6, 87, -23.0), (1.0, 1.6, 1.4), 10), INK)
    for i in range(5):
        place = 56 - 4.6 * i
        both(model, "hide", rod(((20.2 + .25 * i, place, -15), (20.9 + .3 * i, place - 1.4, -23), (18.4 + .4 * i, place, -31)), .4, 6), INK)
    both(model, "hide", rod(((0, 88, -34.9), (7.5, 84, -34.2), (13.4, 73, -33.0)), .5, 6), INK)
    return model


def giant_coat(rows):
    """Near-black hide with a faint cold sheen, paler under the throat."""
    return mix(DEEP, (.34, .38, .38), .55 * ramp(.35, .9, -rows[:, 5]) + .10 * (1 + mottle(rows[:, :3], 500)))


def giant_fish(_shell):
    """The giant fish: a blunt black hulk with stalked blue eyes, tall yellow spines, green fins and a flat tail."""
    model = Model()
    spine = ((0, 953, -80, 6, 6, 6), (0, 948, -78, 90, 85, 95), (0, 915, -60, 205, 190, 215), (0, 850, -20, 285, 240, 300), (0, 690, -45, 350, 320, 345), (0, 460, -40, 395, 375, 350), (0, 200, -45, 405, 365, 340),
             (0, -80, -80, 380, 320, 315), (0, -350, -115, 320, 280, 285), (10, -700, -150, 205, 215, 215), (30, -1000, -300, 110, 135, 130), (70, -1270, -455, 55, 65, 60), (100, -1420, -535, 20, 25, 22))
    model.add("rough_hide", rows := body(spine, 90, 40, tile=(3, 900), square=2.5), giant_coat(rows))
    both(model, "rough_hide", foil(((330, 330, -300), (610, 60, -430), (824, -360, -540)), ((330, -330, -330), (600, -330, -440), (815, -400, -541)), 34, 20, tile=300), WEED)
    for tip, notch in (((629, -1615, -668), 1), ((-355, -1724, -668), -1)):
        fluke = foil(((80, -1260, -455), (80 + .5 * (tip[0] - 80), -1390, -560), tip), ((133, -1573, -601), (100 + 160 * notch, -1570, -615), (tip[0] - 14 * notch, tip[1] - 14, tip[2])), 24, 18, tile=300)
        model.add("rough_hide", fluke, DEEP)
    for foot, end, top in ((218, 114, (25, -55, 594)), (-120, -219, (-17, -444, 524)), (-520, -592, (-17, -668, 210))):
        middle, rise = (foot + end) / 2, 300 if foot > 0 else (225 if foot > -300 else 95)
        model.add("horn", rod(((0, middle + 20, rise - 60), (2, .6 * middle + .4 * top[1] + 30, .6 * rise + .4 * top[2]), top), ((foot - end) * .42, (foot - end) * .3, 4), 14, (2, 200), 20), SPINE)
    both(model, "rough_hide", rod(((235, 400, 190), (272, 392, 290), (282, 392, 370)), (130, 112, 112), 20, (2, 400)), giant_coat)
    both(model, "eye", ball((288, 408, 384), (98, 106, 84), 24), SAPPHIRE)
    both(model, "eye", ball((302, 484, 396), (42, 34, 44), 18), INK)
    both(model, "rough_hide", rod(((0, 948, -150), (150, 900, -160), (290, 720, -190)), 13, 8, (1, 300)), INK)
    return model


def tentacle_coat(rows):
    """Red-brown flesh with the source's teal ridge down its back."""
    path = smooth(TENTACLE[0], 60)
    near = np.linalg.norm(rows[:, None, :3] - path[None], axis=2).argmin(1)
    way = np.gradient(path, axis=0)[near]
    back = np.cross(np.broadcast_to((1.0, 0, 0), way.shape), way)
    lift = np.einsum("ij,ij->i", rows[:, 3:6], back / np.linalg.norm(back, axis=1, keepdims=True))
    return mix(FLESH, TEAL, ramp(-.15, -.7, lift) + .15 * mottle(rows[:, :3], 16))


def tentacle(_shell):
    """A tapering arm along the source's six rings, with two rows of suckers on the side it curls to."""
    model = Model()
    path = np.vstack([(1.0, 12.0, -22.0), TENTACLE[0]])
    wide = np.array((11.5, 9.6, 8.0, 6.6, 4.8, 3.2, .5))
    model.add("rough_hide", rows := body(np.column_stack([path, wide, wide, wide]), 64, 22, up=(1, 0, 0), tile=(1, 40)), tentacle_coat(rows))
    line = smooth(np.column_stack([path, wide]), 200)
    way = np.gradient(line[:, :3], axis=0)
    way /= np.linalg.norm(way, axis=1, keepdims=True)
    inner = np.cross((1.0, 0, 0), way)
    inner /= np.linalg.norm(inner, axis=1, keepdims=True)
    at = 34.0
    while at < 190:
        i, size = int(at), line[int(at), 3] * .3
        for lean in (-1, 1):
            face = inner[i] * .86 + np.cross(way[i], inner[i]) * .5 * lean
            cup = ((-.6 * size, .9 * size), (.25 * size, size), (.5 * size, .82 * size), (.3 * size, .5 * size), (0, .05))
            model.add("hide", lathe(line[i, :3] + face * line[i, 3] * .95, face, cup, 10), CUP)
        at += 1.9 * size + 2.2
    return model


def tentacle_rig():
    """The source's grab: every link of the arm turned as the rings of its frames lie, rooted where they stand."""
    centers = np.concatenate([TENTACLE, TENTACLE[:1]])
    names = [f"Arm {i + 1}" for i in range(centers.shape[1] - 1)]
    joints = centers[0, :-1]

    def share(points):
        """Shares by the nearest place along the arm, blended across each joint."""
        fine = smooth(centers[0], 101)
        place = np.linalg.norm(points[:, None] - fine[None], axis=2).argmin(1)
        spots = [np.linalg.norm(fine - joint, axis=1).argmin() for joint in joints]
        past = [np.ones(len(points))] + [ramp(at - 7, at + 7, place) for at in spots[1:]] + [np.zeros(len(points))]
        return np.column_stack([a - b for a, b in zip(past, past[1:])])

    return Rig(dict(zip(names, joints)), dict(zip(names, ["", *names])), share, dict(zip(names, chain_turns(centers))),
               np.arange(len(centers)) / FRAME_RATE)


TENTACLE_RIG = tentacle_rig()
