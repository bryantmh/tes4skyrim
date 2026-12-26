"""The seagull, the bat and Gerrick's parrot, on the source's own measures and moving as its frames do."""
from functools import partial

import numpy as np

from forms import ball, body, both, feather, foil, mix, mottle, ramp, rod, smooth
from parts import lathe, sheet
from refine import unit
from remodel import Model
from asset_convert.nif.rigged import FRAME_RATE, Rig, quaternion

#: Degrees each half of the right wing stands above level, frame by frame, measured from `SEALOW` and `BAT`.
GULL_FLAP = ((18.4, 9.6, -24.1, -27.6, -12.4, 13.4, 19.2, 29.3, 36.6), (23.3, 7.1, -33.4, -48.1, -42.0, -17.2, -17.5, 12.7, 46.9))
BAT_FLAP = ((36.8, -32.0, -6.8, 21.5), (36.3, -41.2, -15.1, 19.5))
#: Degrees the parrot bows about its feet in `PRRTA001`'s first seven frames.
PARROT_BOW = (0.0, 5.0, 9.5, 11.5, 9.0, 4.5, 0.0)
WHITE, PEARL, INK = (.98, .98, .97), (.62, .67, .72), (.10, .10, .12)
BILL, LEG = (.93, .68, .16), (.86, .47, .30)
RUST, WEB, DARK_WEB = (.42, .21, .13), (.50, .24, .15), (.24, .11, .08)
LEAF, MOSS, LIME = (.16, .52, .09), (.08, .34, .07), (.30, .66, .12)
YELLOW, NIGHT, EMBER, SHELL = (.96, .82, .10), (.05, .16, .16), (.58, .24, .05), (.84, .62, .50)
LID, CERE = (.46, .42, .34), (.66, .52, .42)
#: The parrot's right eye: its middle on the side of the head, and the way it looks.
PARROT_EYE, PARROT_GAZE = np.array((2.00, -1.72, 10.6)), unit(np.array((.87, -.47, .10)))


def wing_share(shoulder, elbow, soft, points):
    """(body, right inner, right outer, left inner, left outer) shares of points: out along x, blended at each joint."""
    out = np.abs(points[:, 0])
    on, far = ramp(shoulder - soft / 2, shoulder + soft / 2, out), ramp(elbow - soft, elbow + soft, out)
    right = points[:, 0] > 0
    return np.column_stack([1 - on, *(side * share for side in (right, ~right) for share in (on * (1 - far), on * far))])


def flapping(shoulder, elbow, flap, soft):
    """A body with two hinged wings that beat as `flap` gives, one loop back to its first frame."""
    inner, outer = (np.array([*part, part[0]]) for part in flap)
    turns = {}
    for side, way in (("Right", -1), ("Left", 1)):
        turns[f"{side} Wing"] = quaternion((0, 1, 0), way * (inner - inner[0]))
        turns[f"{side} Wing Tip"] = quaternion((0, 1, 0), way * ((outer - outer[0]) - (inner - inner[0])))
    flip = np.array((-1, 1, 1))
    pivots = {"Body": (0, 0, 0), "Right Wing": shoulder, "Right Wing Tip": elbow,
              "Left Wing": flip * shoulder, "Left Wing Tip": flip * elbow}
    parents = {"Body": "", "Right Wing": "Body", "Right Wing Tip": "Right Wing", "Left Wing": "Body", "Left Wing Tip": "Left Wing"}
    return Rig(pivots, parents, partial(wing_share, shoulder[0], elbow[0], soft), turns, np.arange(len(inner)) / FRAME_RATE)


GULL_RIG = flapping(np.array((3.9, 5.7, -10.3)), np.array((32.8, 3.7, -.7)), GULL_FLAP, 4.0)
BAT_RIG = flapping(np.array((2.1, -.6, .2)), np.array((13.1, -1.8, 8.5)), BAT_FLAP, 1.6)


def gull_coat(rows):
    """White below, pearl gray on the back and wings, black at the wing tips."""
    out = np.abs(rows[:, 0])
    gray = ramp(.1, .5, rows[:, 5]) * ramp(17, 11, rows[:, 1]) * ramp(-15, -9, rows[:, 1])
    return mix(mix(WHITE, PEARL, gray), INK, ramp(45, 49, out))


def gull_wing(model):
    """The right wing and its mirror: an airfoil along the arm, ten secondaries and nine primaries, two rows of coverts."""
    lead = np.array(((3, 9.4, -10.4), (18, 10.2, -5.2), (33, 9.6, -.7), (46, 4.4, 4.9), (56, -3.6, 9.2)), float)
    rear = np.array(((3, .6, -10.8), (18, 2.4, -5.5), (33, 3.2, -.9), (46, .6, 4.7), (56, -4.6, 9.1)), float)
    both(model, "plumage", foil(lead, rear, 1.0, 26, 10), gull_coat)
    front, back = smooth(lead, 60), smooth(rear, 60)
    up = np.array((-.33, 0, .95))
    for i in range(12):
        at = 3 + 3 * i
        root = .4 * front[at] + .6 * back[at]
        both(model, "feather", feather(root, back[at] + (.4 + .1 * i, -6.2 + .12 * i, -.5), 4.1, up, .05), gull_coat)
        cover = .7 * front[at] + .3 * back[at] + (0, 0, .55)
        both(model, "feather", feather(cover, back[at] + (.3, -1.6, .35), 4.4, up, .06), gull_coat)
    for i in range(9):
        t = i / 8
        at = int(38 + 19 * t)
        root = .45 * front[at] + .55 * back[at] + (0, 0, .03 * i)
        tip = np.array((38 + 20.5 * t, -8.8 + 3.0 * t ** 1.5, 1.0 + 9.2 * t))
        both(model, "feather", feather(root, tip, 3.5 - .9 * t, up, .04, sweep_back=.03), gull_coat)


def gull(_shell):
    """A gull in full spread, as large as the source's."""
    model = Model()
    spine = ((0, -17, -12.0, .7, .5, .6), (0, -12, -11.9, 2.6, 1.7, 2.0), (0, -4, -11.9, 4.6, 3.0, 3.9), (0, 5, -12.0, 5.0, 3.6, 4.6),
             (0, 12, -11.7, 4.0, 3.3, 3.9), (0, 16, -11.1, 2.9, 2.8, 3.0), (0, 19, -10.8, 2.7, 2.7, 2.5), (0, 21.4, -11.0, 1.7, 1.7, 1.6),
             (0, 22.4, -11.3, .5, .5, .5))
    model.add("plumage", rows := body(spine, 44, 22, tile=(1.4, 17)), gull_coat(rows))
    bill = ((0, 21, -11.2, 1.0, .9, .8), (0, 23.4, -11.5, .75, .75, .65), (0, 25.0, -11.9, .5, .45, .6), (0, 25.6, -12.8, .12, .1, .1))
    model.add("horn", rows := body(bill, 14, 10), mix(BILL, (.78, .16, .08), ramp(24.0, 24.6, rows[:, 1]) * ramp(-12.0, -12.3, rows[:, 2])))
    both(model, "eye", ball((2.25, 19.9, -10.2), (.35, .5, .5), 8), INK)
    for i in range(9):
        lean = (i - 4) / 4
        tip = (8.2 * lean, -27.0 + 1.2 * lean ** 2, -12.4)
        model.add("feather", rows := feather((1.6 * lean, -12, -11.6 + .12 * (4 - abs(i - 4))), tip, 3.1, (0, 0, 1), .02), gull_coat(rows))
    gull_wing(model)
    both(model, "horn", rod(((1.4, -8, -14.6), (1.6, -12, -14.4), (1.7, -16, -13.7)), .32, 6), LEG)
    return model


def bat_coat(rows):
    """Reddish brown fur, darker on the back."""
    return mix(RUST, DARK_WEB, .35 + .3 * rows[:, 5] + .15 * mottle(rows[:, :3], 5))


def web_coat(rows):
    """Wing skin: dark near the arm and paler between the fingers."""
    return mix(DARK_WEB, WEB, .55 + .3 * mottle(rows[:, :3], 11, 2))


def web(first, second, scoop=.16, steps=9):
    """The skin stretched between two bones given as lines, its free edge scooped in."""
    fine = 60
    a, b = smooth(first, fine), smooth(second, fine)
    t, s = np.linspace(0, 1, steps)[None], np.linspace(0, 1, steps)[:, None]
    place = np.rint(s * (1 - scoop * s ** 2 * np.sin(np.pi * t)) * (fine - 1)).astype(int)
    points = a[place] * (1 - t[..., None]) + b[place] * t[..., None]
    return sheet(points, np.dstack(np.broadcast_arrays(t, s)))


def bat(_shell):
    """A bat with furred body, great ears, and wings of skin over four fingers."""
    model = Model()
    spine = ((0, 10.6, -1.0, .3, .3, .3), (0, 7, -1.4, 1.5, 1.2, 1.4), (0, 2, -1.6, 2.6, 2.0, 2.4), (0, -3, -1.6, 2.8, 2.3, 2.7),
             (0, -6, -1.3, 2.2, 2.0, 2.0), (0, -8, -.9, 2.1, 2.1, 1.9), (0, -10, -1.2, 1.4, 1.3, 1.2), (0, -11.4, -1.6, .8, .6, .7), (0, -11.9, -1.7, .2, .2, .2))
    model.add("fur", rows := body(spine, 34, 18, tile=(2, 9)), bat_coat(rows))
    ear = foil(((2.0, -8.6, .3), (2.6, -9.2, 2.6), (2.0, -9.6, 4.4)), ((.5, -8.9, .9), (1.2, -9.3, 2.8), (1.9, -9.6, 4.4)), .3, 10, 6)
    both(model, "membrane", ear, (.55, .30, .22))
    both(model, "eye", ball((1.15, -10.0, -.6), (.3, .3, .3), 8), INK)
    wrist, elbow = (14.2, -8.4, 8.6), (7.6, -1.6, 3.4)
    arm = ((1.9, -2.2, .2), elbow, wrist)
    tip, third, fourth = (27.1, 6.5, 18.7), (20.6, 8.2, 13.6), (12.1, 6.2, 8.2)
    fingers = [((wrist, (20.4, -2.6, 13.4), tip), .3), ((wrist, (18.6, .4, 11.9), third), .26), ((wrist, (13.6, -.6, 8.9), fourth), .26)]
    both(model, "fur", rod(arm, (.8, .6, .45), 8), bat_coat)
    for line, thick in fingers:
        both(model, "fur", rod(line, np.linspace(thick, .08, 3), 6), DARK_WEB)
    both(model, "horn", rod((wrist, (14.6, -9.6, 9.4), (14.0, -10.4, 9.0)), (.25, .2, .05), 6), INK)
    for first, second in zip(fingers, fingers[1:]):
        both(model, "membrane", web(first[0], second[0]), web_coat)
    side = ((1.9, -2.2, .2), (1.9, 2.4, -.4), (1.0, 7.4, -1.0))
    a, b = smooth(np.array(side, float), 12), smooth(np.array((elbow, (10.0, 1.6, 6.2), fourth), float), 12)
    t = np.linspace(0, 1, 10)[None, :, None]
    panel = a[:, None] * (1 - t) + b[:, None] * t
    panel[..., 1] -= 1.8 * np.sin(np.pi * t[..., 0]) * np.linspace(0, 1, 12)[:, None] ** 2
    uv = np.dstack(np.broadcast_arrays(t[..., 0], np.linspace(0, 1, 12)[:, None]))
    both(model, "membrane", sheet(panel, uv), web_coat)
    c, d = smooth(np.array((elbow, (11, -5, 6), wrist), float), 8), smooth(np.array((fourth, (13.6, -.6, 8.9), wrist), float), 8)
    t = np.linspace(0, 1, 6)[None, :, None]
    both(model, "membrane", sheet(c[:, None] * (1 - t) + d[:, None] * t, np.dstack(np.broadcast_arrays(t[..., 0], np.linspace(0, 1, 8)[:, None]))), web_coat)
    return model


def parrot_coat(rows):
    """Leaf green, lighter on the breast, the head and nape yellow down to a ragged edge at the shoulders."""
    front = ramp(0, -3, rows[:, 1]) * ramp(-6, 2, rows[:, 2])
    hood = ramp(4.6, 5.8, rows[:, 2] + .7 * mottle(rows[:, :3], 1.6))
    return mix(mix(LEAF, LIME, .55 * front + .12 * mottle(rows[:, :3], 3)), YELLOW, hood)


def flight_coat(rows):
    """Wing and tail feathers: green with dark, bluish wing tips and a yellow streak down the wing's front edge."""
    points = rows[:, :3]
    tips = ramp(-.5, -3.6, points[:, 2]) * ramp(1.5, 1.9, np.abs(points[:, 0]))
    streak = ramp(-.7, -1.3, points[:, 1]) * ramp(-2.5, 0, points[:, 2]) * ramp(1.2, 2, np.abs(points[:, 0]))
    return mix(mix(mix(LEAF, MOSS, .35 + .3 * mottle(points, 4)), NIGHT, .85 * tips), YELLOW, .22 * streak)


def parrot_face(model):
    """Hooked bill, the bare cere with its nostrils over it, and eyes level with the head in rings of bare skin."""
    upper = ((0, -1.5, 10.5, 1.10, .8, 1.1), (0, -2.8, 10.65, 1.10, .78, 1.15), (0, -3.85, 10.25, .92, .62, 1.0), (0, -4.6, 9.4, .60, .44, .62),
             (0, -4.75, 8.6, .28, .24, .28), (0, -4.55, 8.0, .05, .05, .05))
    lower = ((0, -1.6, 9.2, .95, .6, .62), (0, -2.8, 9.05, .88, .6, .55), (0, -3.6, 9.15, .62, .45, .36), (0, -4.0, 9.35, .2, .15, .14))
    for line in (upper, lower):
        model.add("horn", rows := body(line, 22, 16, square=1.8), mix(SHELL, INK, .85 * ramp(9.6, 8.5, rows[:, 2]) * ramp(-3.4, -4.4, rows[:, 1])))
    model.add("hide", lathe((0, -2.45, 10.45), (0, -1, .1), ((-.5, 1.0), (-.15, 1.13), (.08, 1.12), (.22, 1.02), (.26, .86)), 24, (1.0, 6.0)), CERE)
    both(model, "horn", ball((.42, -2.74, 11.36), (.12, .09, .07), 8), INK)
    ring = ((-.45, .50), (-.12, .46), (-.04, .40), (.03, .335), (.04, .30), (-.02, .26))
    both(model, "hide", lathe(PARROT_EYE, PARROT_GAZE, ring, 20, (1.0, 4.0)), LID)
    both(model, "eye", lathe(PARROT_EYE, PARROT_GAZE, ((-.09, .33), (0, .29), (.04, .23), (.055, .15), (.055, .02)), 18, (1.0, 4.0)), EMBER)
    both(model, "eye", lathe(PARROT_EYE, PARROT_GAZE, ((.03, .205), (.062, .175), (.080, .10), (.085, .01)), 16, (1.0, 4.0)), INK)


def parrot(_shell):
    """A green parrot standing as the source's does: hooked beak, folded wings, long tail."""
    model = Model()
    spine = ((0, 2.9, -6.0, .5, .4, .4), (0, 2.3, -4.2, 2.0, 1.4, 1.6), (0, 1.2, -1.0, 2.8, 2.6, 2.8), (0, .5, 2.5, 3.0, 2.9, 3.1), (0, .2, 5.6, 2.75, 2.5, 2.7),
             (0, -.2, 7.7, 2.32, 2.1, 2.2), (0, -.5, 9.3, 2.42, 2.25, 2.3), (0, -.6, 10.7, 2.3, 2.2, 2.15), (0, -.5, 11.7, 1.85, 1.8, 1.7),
             (0, -.35, 12.35, 1.1, 1.1, 1.05), (0, -.3, 12.6, .3, .3, .3))
    model.add("plumage", rows := body(spine, 56, 60, up=(0, 1, 0), tile=(2.0, 9)), parrot_coat(rows))
    parrot_face(model)
    for row, (count, high, reach) in enumerate(((7, 4.6, 5.2), (6, 2.6, 6.4), (6, .8, 8.6))):
        for i in range(count):
            t = i / (count - 1)
            root = np.array((2.72 - .35 * t + .12 * (2 - row), -.75 + 2.7 * t, high + .5 * np.sin(3 * t)))
            tip = root + (-1.0 - .35 * row, 1.2 + .5 * row, -reach)
            both(model, "feather", feather(root, tip, 1.9, (1, .25, .15), .07, 6), flight_coat)
    both(model, "plumage", ball((2.45, .1, 2.7), (.95, 2.55, 3.7), 28), lambda rows: mix(LEAF, MOSS, .3 + .3 * mottle(rows[:, :3], 3)))
    for i in range(7):
        lean = (i - 3) / 3
        tip = (1.5 * lean, 5.2, -13.0 + 1.6 * abs(lean))
        model.add("feather", rows := feather((.8 * lean, 3.0 + .1 * (3 - abs(i - 3)), -4.6), tip, 1.6, (0, 1, .25), -.02), flight_coat(rows))
    both(model, "horn", rod(((1.2, .6, -3.2), (1.3, .1, -5.2), (1.4, -.4, -6.9)), (.75, .5, .4), 8), (.36, .35, .36))
    for out, ahead in ((-.6, -1.5), (.55, -1.6), (-.35, 1.3), (.45, 1.2)):
        toe = ((1.4, -.4, -6.9), (1.4 + .6 * out, -.4 + .6 * ahead, -7.1), (1.4 + out, -.4 + ahead, -7.9))
        both(model, "horn", rod(toe, (.36, .3, .08), 6, count=10), (.36, .35, .36))
    return model


def standing_share(points):
    """(feet, body) shares of the parrot's points: everything above its ankles bows."""
    lift = ramp(-6.2, -4.4, points[:, 2]) + ramp(1.5, 3.0, points[:, 1]) * (points[:, 2] < -4.4)
    lift = np.clip(lift, 0, 1)
    return np.column_stack([1 - lift, lift])


BOW_TIMES = np.r_[0.0, 2.4 + np.arange(len(PARROT_BOW)) / FRAME_RATE, 4.6]
PARROT_RIG = Rig({"Feet": (0, 0, 0), "Bird": (0, -.4, -5.4)}, {"Feet": "", "Bird": "Feet"}, standing_share,
                 {"Bird": quaternion((1, 0, 0), np.r_[0.0, PARROT_BOW, 0.0])}, BOW_TIMES)
