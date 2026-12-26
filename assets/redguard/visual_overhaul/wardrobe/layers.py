"""Which garment lies over which where they meet, and how far off the skin it lies there.

See: docs/commentary/assets_redguard_visual_overhaul.md#clothes-layers
"""
from functools import lru_cache

import numpy as np
from scipy.ndimage import gaussian_filter, map_coordinates
from scipy.spatial import cKDTree

from asset_convert.character.worn import resting
from cage_sculpt import along, smoothstep
from wardrobe.cuts import beyond
from wardrobe.figure import MIDDLE, TURNS, beside, body, fitted, taped

#: The layers about the waist from the skin out: tops tucked in, whatever is worn below, and tops that hang over it.
TUCKED, BOTTOM, OVER = "tucked", "bottom", "over"
#: The bones of the tubes cloth goes round besides the trunk, and how many units long each tube is.
LINES = {"leg": ("NPC R Thigh [RThg]", "NPC R Calf [RClf]", "NPC R Foot [Rft ]"),
         "arm": ("NPC R UpperArm [RUar]", "NPC R Forearm [RLar]", "NPC R Hand [RHnd]")}
LONG = {"trunk": 126, "leg": 66, "arm": 48}
#: The words in the names of the bones whose skin each tube is measured on.
SKIN = {"leg": (" R Thigh", " R Calf", " R Foot"), "arm": (" R UpperArm", " R Upperarm", " R Forearm", " R Hand")}
#: How far plain trousers lie off the skin.
EASE = .85


def layer_of(garment):
    """The layer a garment is at the waist, None for one that does not reach it."""
    if garment.slot == 49:
        return BOTTOM
    return (TUCKED if garment.tucked else OVER) if garment.slot == 32 else None


def about(tube, points, female):
    """(row, direction in turns of TURNS, distance from the middle, the way out, whether it is on the tube) of `points` laid on his right."""
    if tube == "trunk":
        off = (points - (0, MIDDLE, 0)) * (1, 1, 0)
        row, on = points[:, 2], beyond(points) < 0
        turn = np.arctan2(off[:, 1], off[:, 0])
    else:
        side = np.column_stack([np.abs(points[:, 0]), points[:, 1:]])
        line = np.array([resting(female is True)[bone][0] for bone in LINES[tube]])
        lengths = np.linalg.norm(np.diff(line, axis=0), axis=1)
        line = np.vstack([line, line[-1] + 12 * (line[-1] - line[-2]) / lengths[-1]])
        row, gap = along(side, line)
        ends = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(line, axis=0), axis=1))])
        middle = np.column_stack([np.interp(row, ends, line[:, k]) for k in range(3)])
        way = (line[-2] - line[0]) / np.linalg.norm(line[-2] - line[0])
        off = side - middle
        off -= (off @ way)[:, None] * way
        ahead = np.cross(way, (0, 1.0, 0))
        turn = np.arctan2(off[:, 1], off @ ahead)
        on = (gap < (9.5 if tube == "arm" else 13)) & (side[:, 0] > (19.5 if tube == "arm" else .3)) & ((points[:, 2] < 60) | (tube == "arm"))
        off[:, 0] *= np.where(points[:, 0] < 0, -1, 1)
    far = np.linalg.norm(off, axis=1)
    return row, np.mod(turn * TURNS / (2 * np.pi), TURNS), far, off / np.maximum(far, 1e-6)[:, None], on


@lru_cache(None)
def plain(female):
    """Places of plain trousers' cloth about a thin body's trunk, EASE clear of the skin, a row of TURNS for each unit of height."""
    turns, far = np.arange(TURNS) * 2 * np.pi / TURNS, np.arange(24, 2, -.1)
    out = np.zeros((LONG["trunk"], TURNS, 3))
    for high in range(LONG["trunk"]):
        spots = np.stack([np.outer(np.cos(turns), far), np.outer(np.sin(turns), far) + MIDDLE, np.full((TURNS, len(far)), float(high))], -1)
        reach = np.where(np.abs(spots[..., 0]) < 18, beside(spots.reshape(-1, 3), female, 1.6).reshape(TURNS, -1), 9.0) < EASE
        out[high] = spots[np.arange(TURNS), np.where(reach.any(1), reach.argmax(1), len(far) - 1)]
    return out


def waist(female, weight):
    """The table of the trunk: as plain trousers lie on this body above the crotch, a tape round both legs below it."""
    spots = fitted(plain(female).reshape(-1, 3), female, female, weight, True, BOTTOM) - (0, MIDDLE, 0)
    turns = np.arange(TURNS) * 2 * np.pi / TURNS
    round_legs = taped(spots[:, :2], spots[:, 2], LONG["trunk"])
    row, turn, far = spots[:, 2], np.mod(np.arctan2(spots[:, 1], spots[:, 0]) * TURNS / (2 * np.pi), TURNS), np.hypot(*spots[:, :2].T)
    grid = np.stack(np.meshgrid(np.arange(LONG["trunk"]), turns * TURNS / (2 * np.pi), indexing="ij"), -1).reshape(-1, 2)
    gap, near = cKDTree(np.column_stack([np.tile(row, 3), np.concatenate([turn - TURNS, turn, turn + TURNS])])).query(grid, k=4)
    pull = 1 / np.maximum(gap, .05) ** 2
    own = ((np.tile(far, 3)[near] * pull).sum(1) / pull.sum(1)).reshape(-1, TURNS)
    share = smoothstep(62, 70, np.arange(LONG["trunk"]))[:, None]
    return gaussian_filter(own * share + round_legs * (1 - share), (1.0, 1.0), mode=("nearest", "wrap")) - EASE


@lru_cache(None)
def tight(tube, female, weight):
    """(row, direction) table of how far the skin of a tube, as cloth drawn over it lies, is from its middle."""
    if tube == "trunk":
        return waist(female, weight)
    person = body(female, weight)
    held = person.shares[:, [k for k, bone in enumerate(person.bones) if any(word.lower() in bone.lower() for word in SKIN[tube])]].sum(1) > .5
    points = person.points[person.tris[held[person.tris].all(1)]]
    shares = np.array([(a, b, 4 - a - b) for a in range(5) for b in range(5 - a)]) / 4
    row, turn, far, _, on = about(tube, np.einsum("pk,tkd->ptd", shares, points).reshape(-1, 3), female)
    on = on | (far < 12)
    angle = turn[on] * 2 * np.pi / TURNS
    return taped(np.column_stack([np.cos(angle), np.sin(angle)]) * far[on, None], row[on], LONG[tube])


def off_skin(tube, points, female, weight):
    """(row, direction, how far outside the tape about a tube, the way out, whether on the tube) of `points`."""
    row, turn, far, way, on = about(tube, points, female)
    table = tight(tube, female, weight)
    wide = map_coordinates(np.column_stack([table, table[:, 0]]), (np.clip(row, 0, LONG[tube] - 1), turn), order=1)
    return row, turn, far - wide, way, on


def typical(points, tube, start, end, female=False, weight=0):
    """How far off a body's skin cloth typically lies between two rows of a tube, None for no cloth."""
    row, _, off, _, on = off_skin(tube, points, female, weight)
    held = on & (row > start) & (row < end) & (off > -.5)
    return float(np.percentile(off[held], 70)) if held.sum() > 20 else None


def wide_sleeved(points, female=False, weight=0):
    """Whether a top's sleeves are wide or rolled thick at their ends, to lie over gloves."""
    long = typical(points, "arm", 33, 38, female, weight)
    return long is None or long >= 2.0


def blouses(points, female=False, weight=0):
    """Whether trousers stand off the calf, to lie over boots."""
    calf = typical(points, "leg", 34, 38, female, weight)
    return calf is not None and calf >= 1.3
