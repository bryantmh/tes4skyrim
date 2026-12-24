"""The catacombs' great stone mask: crested, horned and tusked, with a keyhole in its mouth, sculpted from the source's line carving."""
import numpy as np
from scipy.ndimage import gaussian_filter, map_coordinates
from scipy.spatial import ConvexHull

from joinery import material
from mold import FINE, Mold, molded
from parts import sheet
from remodel import Model
from scans import Stuff

BASALT = Stuff("Rock051", .7, relief=1.8, contrast=1.0, gloss=.3, hue=.2)
#: The middle of the head's back, across and up; its page covers `PAGE` units both ways about it.
HUB, PAGE = np.array((1.5, -1.0)), 134.0


def left(*spots):
    """Places the page draws left of the nose, as the right half that the mold mirrors."""
    return [(128 - x, y) for x, y in spots]


def upper(half):
    """The crest, the gem and beads under it, the horns, the ears and the brows running down into the nose."""
    half.strand(left((45, 22), (48, 13), (55, 6.5), (64, 4)), (2.2, 3.8, 4.2, 4.4), 1.0)
    for x, y in ((47, 17.5), (49.5, 12), (53, 8), (57.5, 5.4), (62.4, 4.2)):
        out = np.array((x - 64, y - 22.0)) / np.hypot(x - 64, y - 22.0)
        half.strand(left((x + 4.4 * out[0], y + 4.4 * out[1]), (x - 4 * out[0], y - 4 * out[1])), .9, 2.4, carve=True)
    half.ball(64, 18.5, 6.2, 4.6, 5.0)
    half.ball(64, 18.5, 3.8, 2.6, 1.8, 4.2)
    for y in (26, 30.6, 35.2):
        half.ball(64, y, 2.1, 1.9, 2.2)
    half.strand(left((41.5, 8), (35.5, 16), (33.5, 25), (35, 32)), (.8, 4.2, 6.4, 4.4), .75)
    half.strand(left((40, 13), (37, 21), (36.5, 29)), (.4, .8, .6), 1.6, carve=True)
    half.strand(left((20, 31), (13.5, 38), (11, 47), (13, 56), (18, 62)), (1.2, 3.8, 4.6, 3.8, 1.0), .8)
    half.strand(left((17.5, 36), (13, 47), (16, 58)), (.5, .8, .5), 1.5, carve=True)
    half.strand(left((22, 52), (31, 42), (44, 38), (53, 43), (57, 55), (58, 68), (58.5, 77)), (1.4, 3.2, 4.0, 4.0, 3.4, 3.0, 3.2), 1.35)
    half.strand(left((25, 50), (33, 43.6), (44, 40.4), (51.6, 45.5), (54.6, 57), (55.6, 70)), .6, 1.5, 0, carve=True)


def middle(half):
    """The heavy-lidded eyes, the flared nose, and the leaves and whorls of the cheeks."""
    half.ball(*left((43, 53))[0], 11, 7.5, 2.6, carve=True)
    half.ball(*left((43, 54.5))[0], 7.6, 4.4, 4.0)
    for line, wide in ((((32.5, 54), (37, 49), (44.5, 46.6), (52, 50.5)), 1.5), (((34, 56), (40, 52.4), (46, 51.8), (52, 54)), 1.2), (((34.5, 58), (43, 60), (52, 58)), 1.3)):
        half.strand(left(*line), wide, 1.5, 1.0)
    half.ball(64, 73, 6.6, 9, 6.5)
    half.ball(*left((57.6, 76))[0], 4.4, 4.0, 5.0)
    half.ball(*left((59.6, 78.6))[0], 1.9, 1.3, 4.0, carve=True)
    half.leaf(*left((56, 78))[0], -41, 29, 4.6, 3.6, .6)
    for line in (((26, 74), (31, 69.6), (37, 71), (38.5, 76)), ((28, 80), (33, 75.4), (38, 77), (39, 81.5)), ((31, 85), (35, 81.4), (39, 84))):
        half.strand(left(*line), (.6, 1.6, 1.7, .8)[:len(line)], 1.3)


def mouth(half):
    """The open mouth: fangs from both jaws, tusks at its corners, the keyhole, and the banded jaw."""
    half.ball(64, 94, 39, 12, 4.5, carve=True)
    half.strand(left((64, 81.6), (46, 81.4), (35, 85), (25, 82)), (2.4, 2.4, 2.2, .8), 1.3)
    half.leaf(*left((53, 82))[0], 96, 16.5, 3.8, 4.4)
    for x, foot, long, wide in ((41.5, 106, 17, 4.2), (30.5, 102, 14, 3.6)):
        half.leaf(*left((x, foot))[0], -88, long, wide, 4.4)
    half.strand(left((64, 109.6), (42, 108.6), (28, 104), (20.5, 98), (19, 88)), (4.0, 4.0, 3.8, 3.2, 1.6), 1.2)
    half.strand(left((64, 109.8), (42, 108.8), (28, 104.2), (21, 98)), .6, 1.6, carve=True)
    half.strand(left((26, 91), (20, 83), (17, 75), (14.5, 66)), (4.0, 3.6, 2.6, .5), 1.3)
    half.ball(64, 97.5, 6.0, 6.0, 9.0, carve=True)


def carving():
    """The whole face as heights over its page."""
    mold = Mold(128, 128)
    half = mold.fold(64)
    half.strand(((64, 118), (64, 90), (64, 60), (64, 30)), (30, 46, 48, 30), .06, soft=2)
    upper(half)
    middle(half)
    mouth(half)
    return mold


def basalt():
    """The mask's page: dark blue-gray stone, pale where hands and robes have rubbed its high places."""
    return molded(material(BASALT, (38, 41, 47), 3, 2048, .3), carving(), pale=(88, 89, 90), dark=1.5, strong=.8)


def front(points):
    """(size, x of the head's face on an even grid over the page): the source's hull rounded like worn stone."""
    size, hull = 201, ConvexHull(points)
    y, z = np.meshgrid(np.linspace(-.5, .5, size) * PAGE + HUB[0], np.linspace(-.5, .5, size) * PAGE + HUB[1], indexing="ij")
    planes = hull.equations[hull.equations[:, 0] < -.05]
    face = np.max([-(b * y + c * z + d) / a for a, b, c, d in planes], axis=0)
    return size, gaussian_filter(np.minimum(face, 60), 7)


def mask(shell):
    """The mask on rings from the tip of its nose to its outline against the wall."""
    points = shell.points
    size, face = front(points)
    rim = points[points[:, 0] > 32][:, 1:]
    rim = rim[np.argsort(np.arctan2(*(rim - HUB).T[::-1]))]
    around, out = np.linspace(-np.pi, np.pi, 161), np.linspace(0, 1, 60) ** .9
    way = np.column_stack([np.cos(around), np.sin(around)])
    side = np.roll(rim, -1, 0) - rim
    normal = np.column_stack([side[:, 1], -side[:, 0]])
    reach = np.min(np.where(way @ normal.T > 1e-6, ((rim - HUB) * normal).sum(1) / np.maximum(way @ normal.T, 1e-6), 1e9), axis=1)
    reach = gaussian_filter(reach[:-1], 1.5, mode="wrap")[np.r_[0:160, 0]]
    flat = HUB + out[:, None, None] * reach[None, :, None] * way[None]
    cell = ((flat - HUB) / PAGE + .5) * (size - 1)
    deep = map_coordinates(face, np.moveaxis(cell, -1, 0), order=1, mode="nearest")
    near = np.clip((1 - out) / .10, 0, 1)[:, None] ** .5
    base = np.dstack([33 - (33 - np.minimum(deep, 33)) * near, flat])
    uv = np.dstack([.5 - (flat[..., 0] - HUB[0]) / PAGE, .5 - (flat[..., 1] - HUB[1]) / PAGE])
    high = gaussian_filter(carving().high, .5 * FINE)
    lift = map_coordinates(high, [uv[..., 1] * high.shape[0] - .5, uv[..., 0] * high.shape[1] - .5], order=1, mode="nearest") * PAGE / 128
    normals = np.cross(np.gradient(base, axis=0), np.gradient(base, axis=1))
    normals /= np.maximum(np.linalg.norm(normals, axis=-1, keepdims=True), 1e-6)
    normals *= np.where(normals[..., :1] > 0, -1, 1)
    normals[0] = (-1, 0, 0)
    points = base + normals * (lift * near)[..., None]
    rows = sheet(points, uv)
    model = Model()
    model.add("mask", rows if rows[:, 3].mean() < 0 else sheet(points, uv, True))
    return model
