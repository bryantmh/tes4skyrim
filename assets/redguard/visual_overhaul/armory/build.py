"""Build the palace's arms: halberds with a forged axe head, leaf-bladed spears, and the checkered heater shields.

They are carried, so each is made to be looked at in the hand: a ground edge, grain along the shaft, and behind the shield a
loop for the forearm and a grip for the hand. Each is drawn in the frame its item is held or worn in (redguard_armory.json).
"""
from functools import partial
from pathlib import Path
import sys

import numpy as np

SOURCE = Path(__file__).resolve().parent
sys.path[:0] = [str(SOURCE.parents[3]), str(SOURCE.parent), str(SOURCE)]

from asset_convert.character.equipment_rig import shield_attach_transform
from joinery import Joiner, loft, material, rivet, turned_about
from parts import beam, lathe, resampled, runs, sweep
from refine import unit
from relief import Layer, box, carved, every, less, polygon, rim
from remodel import Family, Look, run
from scans import Stuff
from tes4_export.redguard_armory import TABLE, held_frame, worn_frame
from weapons.pages import LEATHER, STEEL, ground

CUBES = "textures" + chr(92) + "cubemaps" + chr(92)
ASH, OAK, PAINT = (Stuff("Wood062", .5, relief=1.2, contrast=.7, gloss=.3, turn=90), Stuff("Wood062", .7, relief=1.6, contrast=.8, gloss=.2, turn=90),
                   Stuff("Wood067", 1.2, relief=1.2, contrast=.5, gloss=.3, turn=90, hue=.1))
#: Metal drawn along its length.
DRAWN = Stuff("Metal009", .5, relief=.3, contrast=.3, gloss=.7, turn=90, hue=.15)
#: The halberd's axe as (out along the head's own line, height), from the socket to the edge: its upper and its lower side.
UPPER, LOWER = ((-.8, 115.0), (-3.4, 116.4), (-7.4, 118.3), (-11.3, 121.3)), ((-.8, 94.2), (-1.4, 93.4), (-2.4, 92.2), (-3.6, 90.4))
#: The beak behind it, likewise.
OVER, UNDER = ((.8, 115.0), (2.6, 108.6), (5.0, 104.2), (7.6, 101.7)), ((.8, 94.6), (2.4, 100.4), (4.8, 101.0), (7.5, 101.3))
#: The way the head lies across the shaft, in degrees from x.
TURN = TABLE["weapons"]["ar-hlbrd"]["turn"]
#: The shield's outline as (across, up), from its left shoulder round to the right one, and how far its middle stands out.
SHIELD, BOW = ((-16, 32), (-16, 1), (-14.2, -7.5), (-11.6, -15), (-8, -21), (-4, -27.2), (0, -32), (4, -27.2), (8, -21), (11.6, -15), (14.2, -7.5), (16, 1), (16, 32)), 1.6
#: The rim's section as (out from the outline, toward the front), clasping the board.
LIP = ((-1.15, -.5), (-1.0, -.28), (.1, -.22), (.42, -.45), (.42, -1.45), (.1, -1.7), (-1.0, -1.64), (-1.15, -1.4))
#: Where the forearm lies behind the shield (up), and the places across of the loop round it and of the grip.
ARM, LOOP, GRIP = 9.8, -10.5, 5.5


def shaft(model, low, high, radius, seed):
    """An ash shaft, a little uneven, with an iron foot."""
    heights, rng = np.linspace(low + 3, high, 17), np.random.default_rng(seed)
    path = np.column_stack([rng.uniform(-.04, .04, (17, 2)), heights])
    path[[0, -1], :2] = 0
    model.add("ash", sweep(path, radius * (1 + rng.uniform(-.02, .02, 17)), 16, (.16, 40.0)))
    model.add("iron", lathe((0, 0, 0), (0, 0, 1), ((low, .02), (low + 1.2, .55 * radius), (low + 3.6, 1.16 * radius), (low + 6, 1.2 * radius), (low + 6.2, radius)), 16, (.3, 20.0)))


def langets(model, low, high, radius, turn):
    """Two iron strips nailed down the shaft below a head."""
    for way in (turn + 90, turn - 90):
        side = np.array((np.cos(np.radians(way)), np.sin(np.radians(way)), 0))
        model.board("iron", side * radius + (0, 0, low), side * radius + (0, 0, high), .7, .24, up=side, bevel=.08, tile=20.0)
        for z in (low + 1.6, (low + high) / 2, high - 3):
            model.add("iron", rivet(side * (radius + .1) + (0, 0, z), side, .2, 10))


def forged(over, under, thick, shares, reach):
    """A blade standing out from the socket between two curves, `thick` (half) at each of `shares` of its way out, its page laid
    along its edge and `reach` across."""
    over, under = (resampled(np.array(line, float), 25) for line in (over, under))
    loops = []
    for share, half in zip(shares, thick):
        top, foot = (np.array([np.interp(share, np.linspace(0, 1, 25), line[:, i]) for i in (0, 1)]) for line in (over, under))
        line = foot + np.linspace(0, 1, 13)[:, None] * (top - foot)
        loops.append([(x, half, z) for x, z in line] + [(x, -half, z) for x, z in line[::-1]])
    rows = loft(np.array(loops), 1, crease=16.0)
    foot, along = under[-1], over[-1] - under[-1]
    long = max(np.linalg.norm(along), 12.0)
    along = unit(along)
    off = rows[:, [0, 2]] - foot
    rows[:, 6] = np.clip(off @ along / long, 0, 1)
    rows[:, 7] = np.clip(1 - np.abs(off @ np.array((along[1], -along[0]))) / reach, .004, .996)
    return rows


def halberd(shell):
    """The halberd: axe, beak and spike on a socket, on the source's measures."""
    model = Joiner(seed=1, vary=.03)
    shaft(model, 0, 94, .95, 1)
    langets(model, 74, 95, .95, TURN)
    socket = ((91, 1.0), (91.2, 1.42), (91.6, 1.5), (92.2, 1.5), (92.6, 1.42), (93, 1.2), (114, 1.15), (114.3, 1.45), (114.7, 1.55), (115.4, 1.55), (115.8, 1.45), (116.3, 1.0))
    model.add("iron", lathe((0, 0, 0), (0, 0, 1), socket, 20, (.3, 20.0)))
    four = np.array(((1, 0), (0, 1), (-1, 0), (0, -1)))
    spike = [[(a * w, b * w, z) for a, b in four] for z, w in ((115.6, 1.0), (117.5, 1.02), (121, .72), (125, .36), (128, .02))]
    model.add("steel", turned_about(loft(np.array(spike), 2, crease=20.0, tile=16.0), TURN))
    model.add("blade", turned_about(forged(UPPER, LOWER, (.62, .5, .42, .40, .20, .015), (0, .3, .62, .70, .86, 1), 13.0), TURN))
    model.add("blade", turned_about(forged(OVER, UNDER, (.6, .48, .34, .16, .03), (0, .3, .6, .85, 1), 40.0), TURN), .97)
    return model


def leaf(low, high, wide, thick):
    """A leaf blade along z with a ridge down both faces, its edges ground bright."""
    share = np.linspace(0, 1, 19)
    across = np.interp(share, (0, .05, .12, .22, .4, .6, .8, .94, 1), (.34, .70, .97, 1.0, .86, .62, .34, .12, .01)) * wide
    ridge = np.interp(share, (0, .3, .7, 1), (1, .85, .5, .03)) * thick
    loops = [[(x, 0, z), (0, y, z), (-x, 0, z), (0, -y, z)] for x, y, z in zip(across, ridge, low + share * (high - low))]
    rows = loft(np.array(loops), 3, crease=16.0)
    half = np.interp(rows[:, 2], low + share * (high - low), across)
    rows[:, 6] = (rows[:, 2] - low) / (high - low) * .5
    rows[:, 7] = .66 + .33 * np.clip(np.abs(rows[:, 0]) / np.maximum(half, .01), 0, 1)
    return rows


def spear(shell):
    """The spear: a leaf blade with a ridge, its socket, two rings and a cord binding."""
    model = Joiner(seed=2, vary=.03)
    shaft(model, -64, 47, .85, 2)
    socket = ((41.6, .9), (41.8, 1.12), (42.1, 1.2), (42.5, 1.2), (42.8, 1.12), (43, 1.02), (49, .85), (49.2, 1.08), (49.5, 1.15), (49.9, 1.14), (50.2, 1.06), (50.6, .7), (54, .42), (56.5, .1))
    model.add("iron", lathe((0, 0, 0), (0, 0, 1), socket, 20, (.3, 20.0)))
    model.add("blade", leaf(50.4, 64, 1.55, .5))
    coil = np.linspace(0, 2 * np.pi * 9, 145)
    model.add("cord", sweep(np.column_stack([.98 * np.cos(coil), .98 * np.sin(coil), 38.2 + coil / coil[-1] * 3.1]), .185, 6, (.25, 6.0)))
    return model


def bowed(x, y):
    """How far the shield's face stands out at a place."""
    return BOW * np.clip(1 - (np.abs(x) / 16) ** 2, 0, 1) * np.clip((y + 34) / 20, 0, 1)


def edge_line():
    """The shield's outline closed, its corners kept, no step longer than 2.5; and at each place the way out, mitered."""
    corners, line = np.array((*SHIELD, SHIELD[0]), float), []
    for a, b in zip(corners[:-1], corners[1:]):
        line += [a + (b - a) * s for s in np.linspace(0, 1, int(np.linalg.norm(b - a) / 2.5) + 2)[:-1]]
    line = np.array(line)
    ahead, behind = unit(np.roll(line, -1, 0) - line), unit(line - np.roll(line, 1, 0))
    first, second = np.column_stack([-ahead[:, 1], ahead[:, 0]]), np.column_stack([-behind[:, 1], behind[:, 0]])
    return line, -(first + second) / (1 + (first * second).sum(1))[:, None]


def facing(model, skin, base, sign, repeat):
    """The shield's front or back, bowed, drawn with its page: once over the whole, or every `repeat` units."""
    line = edge_line()[0]
    middle, shares = np.array((0, 4.0)), np.array((0, .15, .3, .45, .6, .75, .88, .97))[:, None, None]
    flat = middle + shares * (line - middle)
    points = np.dstack([flat[..., 0], base + bowed(flat[..., 0], flat[..., 1]), flat[..., 1]])
    uv = flat / repeat if repeat else np.dstack([.5 + sign * flat[..., 0] / 32, (32 - flat[..., 1]) / 64])
    around = np.arange(len(line) + 1) % len(line)
    model.add(skin, faces(points[:, around], uv[:, around], sign))


def faces(points, uv, sign):
    """Corner rows of rings of `points` facing y `sign`, smooth."""
    slope = (bowed(points[..., 0] + .1, points[..., 2]) - bowed(points[..., 0] - .1, points[..., 2])) / .2
    normal = unit(np.dstack([-slope, np.ones_like(slope), np.zeros_like(slope)])) * sign
    whole = np.dstack([points, normal, uv])
    a, b, c, d = whole[:-1, :-1], whole[:-1, 1:], whole[1:, 1:], whole[1:, :-1]
    tris = np.concatenate([np.stack([a, d, c], 2), np.stack([a, c, b], 2)]).reshape(-1, 3, 8)
    turned = np.cross(tris[:, 1, :3] - tris[:, 0, :3], tris[:, 2, :3] - tris[:, 0, :3])
    real = np.linalg.norm(turned, axis=1) > 1e-6
    tris, wrong = tris[real], turned[real][:, 1] * sign < 0
    tris[wrong] = tris[wrong][:, ::-1]
    return tris.reshape(-1, 8)


def rimmed(model):
    """The steel rim, one closed band clasping the board all round, riveted through."""
    line, out = edge_line()
    loops = np.array([[(p[0] + d * o[0], y + bowed(p[0], p[1]), p[1] + d * o[1]) for d, y in LIP] for p, o in zip(line, out)])
    model.add("steel", loft(np.concatenate([loops, loops[:1]]), 1, caps=(False, False), crease=35.0, tile=16.0))
    along = runs(np.concatenate([line, line[:1]]))
    for place in np.arange(4, along[-1], 8.0):
        i = np.argmin(np.abs(along[:-1] - place))
        spot = line[i] - .45 * out[i]
        for way, y in ((1, -.27), (-1, -1.67)):
            model.add("steel", rivet((spot[0], y + bowed(*spot), spot[1]), (0, way, 0), .34, 10))


def strapped(model):
    """The loop the forearm goes through and the leather-bound grip the hand closes on, both upright and riveted to the board."""
    shape = ((-1.45, 0), (-1.0, 0), (-.86, .3), (-.62, .85), (0, 1), (.62, .85), (.86, .3), (1.0, 0), (1.45, 0))
    for across, half, wide, deep, thick in ((LOOP, 6.4, 1.5, 6.6, .13), (GRIP, 4.6, .62, 4.1, .3)):
        back = -1.3 + bowed(across, ARM)
        path = resampled(np.array([(across, back - thick - out * deep, ARM + up * half) for up, out in shape]), 33)
        model.add("leather", sweep(path, 1.0, beam(thick, wide, .6), (.3, 12.0), up=(1, 0, 0), turned=True))
        for sign in (-1, 1):
            for aside in (-.5 * wide, .5 * wide) if wide > 1 else (0,):
                model.add("steel", rivet((across + aside, back - 2 * thick, ARM + sign * 1.24 * half), (0, -1, 0), .36, 10))


def shield(shell):
    """The heater shield: a bowed board, painted in front, edged with a riveted steel rim, its loop and grip behind."""
    model = Joiner(seed=3, vary=.03)
    facing(model, "119_4", -.6, 1, None)
    facing(model, "back", -1.3, -1, 24.0)
    rimmed(model)
    strapped(model)
    return model


def heraldry():
    """The shield's face: worn black and white squares about a red lozenge with a dark edge."""
    lozenge = polygon((32, 8), (56, 64), (32, 120), (8, 64))
    checks = less(every(*(box(8 * x, 8 * y, 8 * x + 8, 8 * y + 8) for y in range(16) for x in range(8) if (x + y) % 2)), lozenge)
    layers = (Layer(rim(lozenge, 1.4), .1, PAINT, (44, 12, 10), lift=2.0, flat=True), Layer(lozenge, .1, PAINT, (98, 18, 14), lift=2.0, flat=True, wear=.15, fade=.05),
              Layer(checks, .1, PAINT, (30, 29, 28), lift=1.5, flat=True, wear=.1, fade=.15))
    return carved("119_4", PAINT, layers, (176, 168, 150), tiling=False, bright=.85)


def edged():
    """The axe's and the spear's steel, ground bright along the edge."""
    return ground((.50, .51, .52), 71, .80, True)[0]


def framed(shell, build, place):
    """What `build` makes, turned and moved into the frame and by the shift that `place` gives (row vectors)."""
    model, (turn, shift) = build(shell), (np.array(part, float) for part in place())
    for parts in model.rows.values():
        for rows in parts:
            rows[:, :3], rows[:, 3:6] = rows[:, :3] @ turn + shift, rows[:, 3:6] @ turn
    return model


def in_hand(stem):
    """(frame, shift) of a weapon as Skyrim holds it."""
    return held_frame(TABLE["weapons"][stem])


def on_arm():
    """(frame, shift) of the shield as Skyrim carries it: the worn frame, then the arm's own seat."""
    (frame, shift), seat = worn_frame(TABLE["shields"]["ar_sheld"]), shield_attach_transform()
    return np.array(frame) @ seat[:3, :3], np.array(shift) @ seat[:3, :3] + seat[3, :3]


SKINS = {"ash": partial(material, ASH, (84, 48, 32), 1, 1024, .1), "blade": edged, "119_4": heraldry,
         "steel": partial(material, STEEL, (118, 119, 121), 2, 512, .12), "iron": partial(material, DRAWN, (78, 78, 80), 3, 512, .25),
         "back": partial(material, OAK, (92, 66, 44), 4, 1024, .1), "leather": partial(material, LEATHER, (66, 42, 28), 5, 512),
         "cord": partial(material, Stuff("Fabric030", .5, relief=1.2, contrast=.8, gloss=.1), (96, 76, 50), 6, 256)}
BRIGHT, DULL = Look(glossiness=110, specular=1.2, mirror=.6, cube=CUBES + "ore_steel_e.dds"), Look(glossiness=60, specular=.9, mirror=.35, cube=CUBES + "ore_iron_e.dds")
WORN = partial(framed, build=shield, place=on_arm)
MODELS = {"rghalberd": partial(framed, build=halberd, place=partial(in_hand, "ar-hlbrd")), "rgspear": partial(framed, build=spear, place=partial(in_hand, "ar_spear")),
          "ar_sheld": shield, "rgcheckeredshield": WORN, "1stpersonrgcheckeredshield": WORN}
FAMILY = Family("armory", MODELS, SKINS, {**{skin: Look(glossiness=22, specular=.35) for skin in SKINS}, "blade": BRIGHT, "steel": BRIGHT, "iron": DULL, "119_4": Look(glossiness=35, specular=.5)},
                reach=4.0, shade=.5, thin=.06)

if __name__ == "__main__":
    run(FAMILY, __doc__)
