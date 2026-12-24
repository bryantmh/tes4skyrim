"""The entrance hall's great medallion: a painted disk in gold rings, a blue wreath round its rosette, and a key border."""
import numpy as np

from palace_entrance.friezes import CLAY, PAINT
from relief import Layer, box, carved, every, less, oval, polygon, rim, stroke

GOLD, BLUE, SLATE, DARK = (138, 104, 48), (44, 86, 104), (84, 92, 88), (44, 26, 14)


def disk(radius):
    """A disk about the page's middle."""
    return oval(128, 128, radius)


def ring(inner, outer):
    """A ring about the page's middle."""
    return less(disk(outer), disk(inner))


def leaves(count, near, far, wide, start=0.0):
    """Pointed leaves standing outward between two radii."""
    found = []
    for t in np.linspace(0, 2 * np.pi, count, endpoint=False) + start:
        along, over = np.array((np.cos(t), np.sin(t))), np.array((-np.sin(t), np.cos(t)))
        spots = ((0, -.2), (.3, -1), (.62, -.7), (1, 0), (.62, .7), (.3, 1), (0, .2))
        found.append(polygon(*(128 + near * along + a * (far - near) * along + b * wide * over for a, b in spots)))
    return every(*found)


def keys():
    """The key pattern cut in the gold border, on all four sides."""
    paths = [((x, 10), (x, 3.4), (x + 6, 3.4), (x + 6, 8), (x + 3, 8), (x + 3, 6)) for x in np.arange(16, 238, 9.4)]
    sides = paths + [tuple((y, x) for x, y in path) for path in paths]
    sides += [tuple((x, 256 - y) for x, y in path) for path in paths] + [tuple((256 - y, x) for x, y in path) for path in paths]
    return every(*(stroke(.9, *path) for path in sides))


def beads():
    """Beads round the outer ring and along the square."""
    round_ = [oval(128 + 109.5 * np.cos(t), 128 + 109.5 * np.sin(t), 2.4) for t in np.radians(np.arange(0, 360, 4))]
    return every(*round_, *(oval(a, b, 2.0) for i in range(16, 242, 6) for a, b in ((i, 18), (i, 238), (18, i), (238, i))))


BOSSES = every(*(box(x, y, x + 7, y + 7, 1) for x in (3.5, 245.5) for y in (3.5, 245.5)))
SQUARE = box(23.5, 23.5, 232.5, 232.5)
CORNERS = less(SQUARE, disk(114))
LAYERS = (Layer(BOSSES, 1.6, CLAY, (112, 46, 26), lift=6.0, dome=6.0, wear=.1), Layer(keys(), -.5, CLAY, DARK, lift=5.0, flat=True, wear=0),
          Layer(leaves(8, 3, 17, 3.4), 1.4, CLAY, (150, 104, 48), lift=6.0, dome=5.0, wear=.1), Layer(leaves(8, 8, 21, 3.4, np.pi / 8), .8, CLAY, (116, 92, 60), lift=5.0, dome=4.0, wear=.1),
          Layer(disk(3.6), 2.4, CLAY, (196, 140, 40), lift=7.0, dome=6.0, wear=0), Layer(leaves(12, 30, 47, 4.6), 1.2, CLAY, (112, 94, 70), lift=6.0, dome=5.0, wear=.15),
          Layer(leaves(12, 36, 51, 3.0, np.pi / 12), .7, PAINT, (92, 104, 96), lift=5.0, dome=4.0, wear=.15),
          Layer(every(ring(25.5, 29), ring(52, 55), ring(97.5, 100.5), ring(102, 104.6)), 2.2, CLAY, GOLD, lift=7.0, dome=5.0),
          Layer(every(ring(23, 25.5), ring(55, 59), ring(100.5, 102)), .4, CLAY, DARK, lift=2.0), Layer(ring(29, 52), .2, PAINT, BLUE, lift=2.0), Layer(disk(23), .4, CLAY, (94, 50, 28), lift=2.0),
          Layer(beads(), 1.2, PAINT, (120, 128, 120), lift=5.0, dome=5.0, flat=True, wear=.1), Layer(disk(97.5), .6, PAINT, (150, 82, 30), lift=2.0),
          Layer(ring(104.6, 114), 1.2, PAINT, SLATE, lift=5.0), Layer(every(rim(CORNERS, 1.8), rim(box(12, 12, 244, 244), 1.8)), 1.8, CLAY, GOLD, lift=6.0, dome=4.0),
          Layer(CORNERS, -.4, PAINT, (120, 46, 34), lift=2.0), Layer(less(box(13.8, 13.8, 242.2, 242.2), SQUARE), .8, PAINT, SLATE, lift=4.0))


def medallion():
    """The page of the medallion."""
    return carved("126_1", CLAY, LAYERS, (112, 86, 42), 8, 6.0)


SKINS = {"126_1": medallion}
