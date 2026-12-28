"""A weapon's common parts: turned grips, single-edged blades, wound cord, plates and frames, the blade running along +y."""
import numpy as np

from joinery import loft
from parts import lathe, runs, sweep
from refine import unit

UP = (0, 1, 0)


def turned(model, skin, outline, sides=16, tile=(.4, 10.0), tint=1.0, flat=None):
    """Turned work about the grip; `flat` presses it to that share of its depth."""
    rows = lathe((0, 0, 0), UP, outline, sides, tile)
    if flat:
        rows[:, 2] *= flat
        rows[:, 5] /= flat
        rows[:, 3:6] /= np.linalg.norm(rows[:, 3:6], axis=1, keepdims=True)
    model.add(skin, rows, tint)


def drawn_on(rows, low, high, left, right):
    """Rows of a blade with its page laid flat on them: its length across the page, its width down it."""
    rows[:, 6] = (rows[:, 1] - low) / (high - low)
    rows[:, 7] = np.clip((rows[:, 0] - left) / (right - left), .004, .996)
    return rows


def saber(model, skin, low, high, back, edge, thick, clip=9.0, groove=.8, stop=.8):
    """A single-edged blade: a flat back, a groove down both sides until `stop` of its length, and the edge curving up to the back at the point."""
    places = np.r_[np.linspace(low, low + (high - low) * stop, 7), np.linspace(low + (high - low) * (stop + .03), high - clip, 3), high - clip * (1 - np.linspace(.1, 1, 9))]
    full, loops = edge - back, []
    for y in places:
        near = np.clip((y - (high - clip)) / clip, 0, 1)
        wide = full * max(1 - near ** 2.2, .012)
        t = thick * (1 - .45 * (y - low) / (high - low)) * max(1 - near ** 3, .15)
        deep = groove * np.clip((low + (high - low) * stop - y) / 3, 0, 1)
        side = [(0, .82), (.05, 1), (.13, 1), (.19, 1 - .5 * deep), (.33, 1 - .5 * deep), (.40, 1), (.62, .92), (.955, .17), (1, .02)]
        ring = [(back + a * wide, b * t) for a, b in side] + [(back + a * wide, -b * t) for a, b in side[::-1]]
        loops.append([(x, y, z) for x, z in ring])
    model.add(skin, drawn_on(loft(np.array(loops), 1, crease=22.0), low, high, min(back, edge), max(back, edge)))


def rounded(corners, around, soft=.3):
    """`around` places on a polygon of (across, out) `corners`, its corners eased toward an ellipse."""
    spots = np.array((*corners, corners[0]), float)
    along = runs(spots)
    at = np.linspace(0, along[-1], around + 1)[:-1]
    line = np.column_stack([np.interp(at, along, spots[:, i]) for i in (0, 1)])
    turn = np.arctan2(line[:, 1] / np.abs(spots[:, 1]).max(), line[:, 0] / np.abs(spots[:, 0]).max())
    oval = np.column_stack([np.abs(spots[:, 0]).max() * np.cos(turn), np.abs(spots[:, 1]).max() * np.sin(turn)])
    return line * (1 - soft) + oval * soft


def backward(rows):
    """Rows facing the other way."""
    out = rows.reshape(-1, 3, 8)[:, ::-1].reshape(-1, 8).copy()
    out[:, 3:6] *= -1
    return out


def spiral(model, skin, low, high, radius, turns, thick, flat=1.0, tint=1.0, hand=1):
    """A cord or wire wound round the grip."""
    count = int(turns * 14) + 1
    turn, y = np.linspace(0, 2 * np.pi * turns, count), np.linspace(low, high, count)
    reach = np.array([radius(v) for v in y])
    path = np.column_stack([reach * np.cos(turn), y, hand * flat * reach * np.sin(turn)])
    model.add(skin, sweep(path, thick, 5, (.2, 6.0)), tint)


def strap(model, skin, path, out, wide, thick, tile=6.0, tint=1.0):
    """A flat strap `wide` across laid along `path`, its face to `out` (a way per point), a little rounded at its edges."""
    way, out = unit(np.gradient(path, axis=0)), unit(out)
    side = unit(np.cross(way, out))
    outline = ((-.5, 0), (-.42, .7), (-.2, 1), (.2, 1), (.42, .7), (.5, 0), (.4, -.4), (-.4, -.4))
    loops = np.stack([path + a * wide * side + b * thick * out for a, b in outline], 1)
    model.add(skin, loft(loops, model.count, crease=60.0, tile=tile), tint)


def framed(model, skin, corners, level, high, wide=.17):
    """A raised frame along a flat outline of (across, along) `corners` on the plane z = `level`."""
    spots = np.array([(a, b, level) for a, b in (*corners, corners[0])], float)
    for start, end in zip(spots, spots[1:]):
        model.board(skin, start, end, wide, high, up=(0, 0, 1), bevel=.05, tile=10.0)


def plate(model, skin, corners, low, high, bevel, tile=10.0):
    """A plate across the grip cut to `corners` (across, out), its rims eased."""
    ring = np.array(corners, float)
    loops = [[(x, y, z) for x, z in ring * s] for y, s in ((low, 1 - bevel), (low + .1, 1), (high - .1, 1), (high, 1 - bevel))]
    model.add(skin, loft(np.array(loops), 3, crease=30.0, tile=tile))
