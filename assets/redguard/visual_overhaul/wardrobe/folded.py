"""Clothes as they lie on the ground and in the inventory: pressed flat front up, sleeves drawn in, the lower part folded under.

A garment's rows are (triangles * 3, 8): place, normal and texture place, as it is worn at rest.
See: docs/commentary/assets_redguard_visual_overhaul.md#folded-clothes
"""
import numpy as np

from cage_sculpt import smoothstep

#: By biped slot: the length after which cloth is folded under, and how thick one layer of it lies.
FOLDS = {32: (46.0, 5.6), 49: (27.0, 3.6)}
#: How thick a piece lies that is laid on its back whole: jewelry about the neck, and armor of the body.
LAID = {35: 5.0, 32: 11.0}
#: The steps of its length a garment's thickness is measured in, and how many of them are evened out together.
STEP, EVENED = 2.0, 5
#: Where an arm hangs from (across, height) and where its elbow is; how far each part is turned in, in degrees.
SHOULDER, ELBOW, TURNED = (13.5, 104.0), (22.0, 86.0), (9.0, 24.0)
#: How much shorter each layer is than the one over it, and the flat pieces a fold's bend is made of.
SHORTER, BENDS = 1.2, 4
#: How high the shoulders of a top lie: a collar or a hood above them stays on top and is not counted in its length.
SHOULDERS = 108.0
#: How far a pair of gloves lies apart.
PAIRED = 3.0


def folded(rows, slot, stiff=False):
    """The rows of a garment of a biped `slot` lying as Skyrim's do, its middle over the origin and its underside at 0.

    A `stiff` one, armor, is not folded.
    """
    out = rows.copy()
    if slot in FOLDS and not stiff:
        rise = max(rows[:, 2].max() - SHOULDERS, 0) if slot == 32 else 0
        out = under(pressed(drawn_in(out) if slot == 32 else out, FOLDS[slot][1]), FOLDS[slot][0], rise)
    elif slot in LAID:
        out = pressed(drawn_in(out) if slot == 32 else out, LAID[slot], False)[:, :8]
    elif slot == 33:
        out = paired(out)
    low, high = out[:, :3].min(0), out[:, :3].max(0)
    out[:, :3] -= (*(low + high)[:2] / 2, low[2])
    return out


def on_arm(points):
    """0 on the trunk to 1 on the arms and their sleeves, by the line between the two."""
    return smoothstep(-1.5, 1.5, np.abs(points[:, 0]) - 15.0 - .13 * np.clip(100 - points[:, 2], 0, 60)) * (points[:, 2] > 40)


def turned(rows, pivot, degrees, share):
    """Rows turned toward the middle about `pivot` (across, height) on either side, by a `share` of the angle."""
    out, side = rows.copy(), np.sign(rows[:, 0])
    turn = np.radians(degrees) * share * side
    c, s = np.cos(turn), np.sin(turn)
    x, z = rows[:, 0] - pivot[0] * side, rows[:, 2] - pivot[1]
    out[:, 0], out[:, 2] = c * x + s * z + pivot[0] * side, -s * x + c * z + pivot[1]
    out[:, 3], out[:, 5] = c * rows[:, 3] + s * rows[:, 5], -s * rows[:, 3] + c * rows[:, 5]
    return out


def drawn_in(rows):
    """The sleeves brought in beside the trunk and bent at the elbow; a ninth column says how far each row is a sleeve's."""
    arm = on_arm(rows)
    below = arm * smoothstep(ELBOW[1] + 4, ELBOW[1] - 4, rows[:, 2])
    out = turned(turned(rows, ELBOW, TURNED[1], below), SHOULDER, TURNED[0], arm)
    return np.column_stack([out, arm])


def pressed(rows, thick, even=True):
    """Rows as (across, down from the top, up from the table), pressed to lie `thick`; the ninth column is kept.

    Cloth is pressed `even`ly thick all along; other things keep their shape from front to back.
    """
    out = np.column_stack([rows, np.zeros(len(rows))])[:, :9]
    out[:, 1] = rows[:, 2].max() - rows[:, 2]
    middle, deep = depths(out[:, 1] if even else np.zeros(len(rows)), rows[:, 1], out[:, 8] < .5)
    share = np.minimum(thick / deep, 1)
    out[:, 2] = share * (rows[:, 1] - middle)
    if even:
        past = np.maximum(np.abs(out[:, 2]) - .5 * thick, 0) / (.25 * thick)
        out[:, 2] = np.sign(out[:, 2]) * (np.minimum(np.abs(out[:, 2]), .5 * thick) + .25 * thick * past / (1 + past))
    out[:, 4], out[:, 5] = -rows[:, 5], rows[:, 4] / share ** .5
    out[:, 3:6] /= np.maximum(np.linalg.norm(out[:, 3:6], axis=1, keepdims=True), 1e-9)
    return out


def depths(down, depth, trunk):
    """For every row, the middle and the size of the `depth` its garment's `trunk` has that far `down`."""
    step = (down / STEP).astype(int)
    held = [k for k in range(step.max() + 1) if (trunk & (step == k)).any()]
    ends = np.array([np.percentile(depth[trunk & (step == k)], (2, 98)) for k in held])
    even = np.pad(ends, ((EVENED // 2, EVENED // 2), (0, 0)), 'edge')
    even = np.mean([even[k:k + len(ends)] for k in range(EVENED)], axis=0)
    low, high = (np.interp(down, (np.array(held) + .5) * STEP, side) for side in even.T)
    return (low + high) / 2, np.maximum(high - low, .1)


def under(rows, long, rise=0.0):
    """Pressed rows with every `long` units of their length below a collar's `rise` folded under the last, sleeves on top."""
    half = np.percentile(np.abs(rows[:, 2]), 98) + .25
    bend, starts, deep = np.pi * half, [], rows[:, 1].max()
    while (reach := sum(starts[-1:]) + bend * bool(starts) + long + (0 if starts else rise) - SHORTER * len(starts)) < deep:
        starts.append(reach)
    for spot in [start + bend * k / BENDS for start in starts for k in range(BENDS + 1)]:
        rows = sliced(rows, spot)
    out, on_top = rows[:, :8].copy(), rows[:, 8] > .5
    for k, start in enumerate(starts):
        past = rows[:, 1] - start
        end = sum((-1) ** i * length for i, length in enumerate(np.diff([0, *starts[:k + 1]]) - bend * (np.arange(k + 1) > 0)))
        out = np.where(((past > 0) & ~on_top)[:, None], bent(rows, past, half, k, end), out)
    out[:, 3:6] /= np.maximum(np.linalg.norm(out[:, 3:6], axis=1, keepdims=True), 1e-9)
    return out


def bent(rows, past, half, layer, end):
    """Rows `past` the start of the fold after a `layer`, which `end`s there: round a bend of the radius `half` and back under."""
    way, up = (1, 1) if layer % 2 == 0 else (-1, -1)
    turn = np.clip(past / half, 0, np.pi)
    c, s, run = np.cos(turn), np.sin(turn), np.maximum(past - np.pi * half, 0)
    far, along, out = half + up * rows[:, 2], rows[:, 4], rows[:, :8].copy()
    out[:, 1], out[:, 2] = end + way * (s * far - run), c * far - half * (2 * layer + 1)
    out[:, 4], out[:, 5] = way * (c * along + s * up * rows[:, 5]), c * up * rows[:, 5] - s * along
    return out


def sliced(rows, spot):
    """Triangles cut along the line `spot` down from the top, so that none crosses it."""
    tris = rows.reshape(-1, 3, rows.shape[1])
    off = tris[:, :, 1] - spot
    crossed = (off.min(1) < -1e-3) & (off.max(1) > 1e-3)
    out = [tris[~crossed]]
    tris, off = tris[crossed], off[crossed]
    alone = np.where((off > 0).sum(1) == 1, off.argmax(1), off.argmin(1))
    turn, line = (alone[:, None] + np.arange(3)) % 3, np.arange(len(tris))
    (a, b, c), (da, db, dc) = (tris[line, turn[:, k]] for k in range(3)), (off[line, turn[:, k]] for k in range(3))
    ab, ac = (a + (other - a) * np.clip(da / np.where(da == far, 1, da - far), 0, 1)[:, None] for other, far in ((b, db), (c, dc)))
    out += [np.stack(corners, 1) for corners in ((a, ab, ac), (ab, b, c), (ab, c, ac))]
    return np.concatenate(out).reshape(-1, rows.shape[1])


def paired(rows):
    """A pair of gloves or bracelets lying on the table side by side, fingers down."""
    arm = np.array((31.0 - 22.0, 63.0 - 86.0)) / np.hypot(9.0, 23.0)
    out = turned(rows, SHOULDER, np.degrees(np.arctan2(arm[0], -arm[1])), 1.0)
    side = np.sign(out[:, 0])
    out[:, 0] -= side * (np.abs(out[:, 0]).min() - PAIRED / 2)
    out[:, 1], out[:, 2] = -out[:, 2], out[:, 1].copy()
    out[:, 4], out[:, 5] = -out[:, 5], out[:, 4].copy()
    return out
