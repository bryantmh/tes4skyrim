"""The gremlin's arms as he sees them himself: lean and knobby, with three clawed fingers and a thumb.

First person has a skeleton of a person's build, so they are drawn on the bones of Skyrim's own bodies.
His claws are short enough to close into a fist.
See: docs/commentary/assets_redguard_visual_overhaul.md#gremlin
"""
import numpy as np

from asset_convert.character.worn import resting
from cage_sculpt import polyline_distance, smoothstep
from grain import cells, hide, mixed, soft, srgb
from gremlin.body import HORN, TIP
from gremlin.head import DEEP, FLUSH, PALE, SPOT, TAN
from remains.build import bare


def spot(name):
    """Where a bone of the right arm rests."""
    return resting()[name][0]


def finger(*bones):
    """The joints of a finger that lies midway between `bones`, and its tip."""
    joints = [np.mean([spot(f"NPC R Finger{bone}{k} [RF{bone}{k}]") for bone in bones], axis=0) for k in range(3)]
    return np.array([*joints, joints[2] + (joints[2] - joints[1])])


SHOULDER, ELBOW, WRIST = spot("NPC R UpperArm [RUar]"), spot("NPC R Forearm [RLar]"), spot("NPC R Hand [RHnd]")
#: His fingers from the root to the tip, thumb first, and how thick each is at its root.
FINGERS = ((finger(0), 1.3), (finger(1), 1.16), (finger(2, 3), 1.2), (finger(4), 1.05))
ROOTS = np.array([line[0] for line, _ in FINGERS[1:]])
#: Down the hand, and out of its back, square to that.
DOWN = (ROOTS.mean(0) - WRIST) / np.linalg.norm(ROOTS.mean(0) - WRIST)
ACROSS = (ROOTS[0] - ROOTS[2]) / np.linalg.norm(ROOTS[0] - ROOTS[2])
BACK = np.cross(ACROSS, DOWN) * np.sign(np.cross(ACROSS, DOWN)[0]) / np.linalg.norm(np.cross(ACROSS, DOWN))
#: The two bones of the forearm, whose sinews show under the skin, as (offset out of the back, offset across).
SINEWS = ((1.5, .9), (1.5, -.7))
CREASE = srgb(92, 46, 30)


def between(start, end, share):
    """The point `share` of the way from `start` to `end`."""
    return start + share * (end - start)


def arm(brush):
    """Upper arm and forearm no thicker than sticks, with a knobby elbow and wrist."""
    bare(brush)
    half = brush.fold(0)
    half.tube((SHOULDER, between(SHOULDER, ELBOW, .4), ELBOW), (3.5, 3.3, 2.5), k=1.5)
    half.tube((ELBOW, between(ELBOW, WRIST, .3), between(ELBOW, WRIST, .7), WRIST), (2.6, 3.0, 2.25, 1.75), k=1.5)
    half.ball(ELBOW + (.6, -1.0, 0), (2.5, 2.5, 2.8), k=1.6)
    half.ball(WRIST + .9 * BACK - .7 * ACROSS - .6 * DOWN, 1.15, k=1.3)
    for out, aside in SINEWS:
        half.tube([between(ELBOW, WRIST, t) + out * lift * BACK + aside * ACROSS for t, lift in ((.45, 1.1), (.75, 1.0), (1.0, .9))], (.5, .5, .4), k=1.0)


def palm(brush):
    """A narrow hand: a pad under the thumb and one opposite, and a sinew to every knuckle."""
    half = brush.fold(0)
    for root in ROOTS:
        half.tube((WRIST, between(WRIST, root, .5), root), (1.6, 1.45, 1.25), k=1.4)
        half.tube((WRIST + 1.0 * BACK, between(WRIST, root, .55) + 1.45 * BACK, root + 1.0 * BACK), (.35, .32, .35), k=.7)
    thumb = FINGERS[0][0]
    half.tube((WRIST + .6 * DOWN, between(WRIST, thumb[0], .6), thumb[0]), (1.5, 1.7, 1.35), k=1.4)
    half.ball(between(WRIST, thumb[1], .55) - .6 * BACK, (1.7, 1.7, 1.9), k=1.6)
    half.ball(between(WRIST, ROOTS[2], .55) - .9 * BACK, (1.3, 1.5, 2.0), k=1.6)


def fingers(brush):
    """Thin fingers with swollen joints, padded tips and hooked claws set in a rim of skin."""
    half = brush.fold(0)
    for line, thick in FINGERS:
        half.tube(line, thick * np.array((1.0, .84, .78, .62)), k=.7)
        half.ball(line[0] + .15 * BACK, thick * 1.14, k=.8)
        for joint, size in zip(line[1:3], (1.10, .98)):
            half.ball(joint, thick * size, k=.6)
        way = (line[3] - line[2]) / np.linalg.norm(line[3] - line[2])
        out = BACK - (BACK @ way) * way
        half.ball(line[3] - .25 * way - .25 * out, thick * .70, k=.5)
        root = line[3] + .30 * thick * way + .16 * thick * out
        half.tube((root - .5 * way, root + .15 * way), thick * .50, k=.35, smooth=False)
        half.tube((root, root + .5 * way + .14 * out, root + 1.0 * way + .06 * out, root + 1.45 * way - .16 * out), thick * np.array((.43, .37, .24, .05)), k=.08, material=1.0)


def rings(spots):
    """The wrinkles across the finger joints, 0 to 1 at their deepest."""
    out = np.zeros(len(spots))
    for line, thick in FINGERS:
        for k in (1, 2):
            way = (line[k + 1] - line[k - 1]) / np.linalg.norm(line[k + 1] - line[k - 1])
            along = (spots - line[k]) @ way
            near = smoothstep(1.45, 1.0, np.linalg.norm(spots - line[k], axis=1) / thick)
            out = np.maximum(out, near * np.exp(-((np.abs((along + .15 * soft(spots, .8, 91, 2)) / (.36 * thick)) % 1 - .5) / .16) ** 2) * (np.abs(along) < thick))
    return out


def mirrored(points):
    """Places with the left arm folded onto the right."""
    return np.column_stack([np.abs(points[:, 0]), points[:, 1:]]).astype(float)


def skin(brush):
    """Leathery plates that shrink toward the fingers, wrinkled joints, veins and a few warts."""
    near = np.flatnonzero(np.abs(brush.clay.dist) < 1.2 * brush.size)
    if not len(near):
        return
    spots = brush.points[near].astype(float)
    half = mirrored(spots)
    hand = smoothstep(-3, 2, (half - WRIST) @ DOWN)
    lift = .11 * (1 - hand) * hide(spots, 1.5, 92) + .04 * hide(spots, .62, 93) + .015 * soft(spots, .22, 94, 2) + .16 * soft(spots, 2.6, 95, 3) * (1 - .6 * hand)
    lift -= .065 * rings(half)
    for k, aside in enumerate((1.0, -.6)):
        vein = [between(ELBOW, WRIST, t) + 2.0 * BACK + (aside + .5 * np.sin(5 * t + k)) * ACROSS for t in np.linspace(.25, 1.0, 6)]
        lift += .16 * np.exp(-(np.maximum(polyline_distance(half, np.array(vein), np.zeros(6)) - .5, 0) / .35) ** 2)
    warts, _ = cells(spots, 3.4, 96)
    lift += .22 * smoothstep(.14, .04, warts) * smoothstep(.2, .55, soft(spots, 9, 97, 2)) * (1 - hand)
    brush.clay.dist[near] -= (lift * (brush.clay.material[near] < .5) * brush.size).astype(np.float32)


def paint(points, material):
    """(red, green, blue, gloss) of his skin: pale palms, flushed knuckles, dark creases, horn claws."""
    half, small, wide = mirrored(points), soft(points, .8, 98, 3, .6), soft(points, 5, 99, 4, .6)
    down = (half - WRIST) @ DOWN
    inner = smoothstep(.4, -1.2, (half - WRIST) @ BACK - .05 * down) * smoothstep(-2, 2, down)
    color = mixed(TAN, PALE, .22 + .6 * soft(points, 8, 73, 3) + .6 * inner)
    joints = np.array([joint for line, _ in FINGERS for joint in line[:3]])
    knuckle = smoothstep(1.9, .7, np.linalg.norm(half[:, None] - joints[None], axis=2).min(1))
    elbow = smoothstep(4.6, 2.6, np.linalg.norm(half - ELBOW - (.6, -1.0, 0), axis=1))
    color = mixed(color, FLUSH, .7 * np.maximum.reduce([smoothstep(.05, .8, wide), .75 * knuckle * (1 - inner), .8 * elbow]))
    color = mixed(color, CREASE, .45 * rings(half))
    color = mixed(color, DEEP, .22 * smoothstep(-.1, -.6, hide(points, .62, 93)))
    freckles, _ = cells(points, 1.9, 74)
    color = mixed(color, SPOT, .6 * smoothstep(.28, .12, freckles) * smoothstep(0, .5, soft(points, 7, 75, 2)) * (1 - inner))
    color = color * (1 + .15 * small)[:, None]
    tips = np.array([line[3] for line, _ in FINGERS])
    along = np.linalg.norm(half[:, None] - tips[None], axis=2).min(1)
    horn = mixed(HORN, TIP, smoothstep(.6, 2.8, along + .3 * wide)) * (1 + .22 * small)[:, None]
    nail = smoothstep(.45, .6, material)
    return np.column_stack([mixed(color, horn, nail), .32 + .08 * small + .20 * nail])
