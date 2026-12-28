"""The palace front's pages: borders of star lattice between cut triangles and twisted bands, blue flowers and pointed arches."""
from functools import partial

import numpy as np

from palace_doors.pages import BLUE, FIELD, INLAY, STRAP, lattice, medallion, spokes
from palace_halls.pages import PLASTER
from relief import Layer, box, carved, every, less, oval, polygon, rim, stroke, within
from scans import Stuff

CLAY = Stuff("Rock051", .6, relief=1.4, contrast=.8, gloss=.15, hue=.2)
SAND, CREAM, DUSK, SLATE = (166, 118, 78), (164, 114, 70), (92, 70, 42), (102, 96, 92)


def framed(near, far, across=False, start=-9.0):
    """A strip of the border `near` to `far` pixels in, down the page or along its top, from `start` on."""
    return box(start, near, 400, far) if across else box(near, start, far, 400)


def slants(pitch, wide, across=False, lean=1.0):
    """Slanting bars every `pitch` pixels."""
    return lambda x, y: .7 * (wide - np.abs(np.mod((x if across else y) + lean * (y if across else x), pitch) - pitch / 2))


def chevrons(across=False):
    """A band of zigzags."""
    return lambda x, y: .8 * (2.1 - np.abs(np.mod((x if across else y) + np.abs(np.mod(y if across else x, 8) - 4), 8) - 4))


def flowers(spots, size, color=BLUE):
    """Blue flowers with pale hearts at `spots`."""
    return (Layer(every(*(oval(x, y, .22 * size) for x, y in spots)), 1.6, INLAY, (196, 176, 130), lift=5.0, dome=4.0, flat=True, fade=.3), Layer(every(*(spokes(x, y, .2, size, .36 * size, 8, .5) for x, y in spots)), 1.2, INLAY, color, lift=6.0, dome=5.0, flat=True, fade=.35))


def tile(x, y, size):
    """A square mosaic tile set on its corner over another, a flower in the middle."""
    square = every(box(x - .72 * size, y - .72 * size, x + .72 * size, y + .72 * size), polygon((x, y - size), (x + size, y), (x, y + size), (x - size, y)))
    return (*flowers(((x, y),), .7 * size, (74, 76, 128)), Layer(rim(square, 1.2), 1.4, INLAY, (112, 106, 86), lift=5.0, fade=.2), Layer(square, 1.0, INLAY, (132, 122, 96), lift=4.0, flat=True, fade=.3))


def meadow(across, start=-9.0):
    """The blue border: rows of flowers on slate."""
    spots = [(x, 8.0) for x in range(8, 264, 16)] if across else [(8.0, y) for y in range(8, 264, 16)]
    return (*flowers(spots, 6.4), Layer(framed(-9, 16, across, start), .4, INLAY, SLATE, lift=4.0, flat=True, fade=.2))


def strapped(start, end, first):
    """The straps down a strip of the border from `start` to `end`, a star at `first`, and the flowers in them."""
    field = (36, start, 77, end)
    spots = [(56.5, y) for y in np.arange(first % 22.2, end, 22.2) if start < y < end]
    return lattice(field, 56.5, first), within(box(*field), every(*(spokes(x, y, .5, 7.5, 2.0, 8, .5) for x, y in spots)))


def turned(shape):
    """`shape` with across and down exchanged."""
    return lambda x, y: shape(y, x)


def corner(arched):
    """The portal's upper corner: the lattice border turning, its great star, and the sandstone under it."""
    (down, buds), (across, blooms) = strapped(36, 400, 68.5), strapped(36, 400, 68.2)
    field = every(box(36, 36, 400, 77), box(36, 36, 77, 400))
    teeth = every(within(every(box(26, 25, 400, 35), box(87, 78, 400, 87)), slants(7, 1.9, True)), within(every(box(26, 36, 35, 400), box(78, 88, 87, 400)), slants(7, 1.9)))
    twists = every(within(every(box(16.6, 17, 400, 24.4), box(97, 88, 400, 96)), slants(5, 1.5, True)), within(every(box(17, 25, 25, 400), box(88, 97, 96.4, 400)), slants(5, 1.5)))
    arch = (Layer(every(stroke(1.6, (193, 97), (160, 110), (128, 129)), stroke(1.6, (193, 97), (226, 110), (258, 129))), -.8, CLAY, (92, 62, 38), lift=6.0, wear=0), *tile(114, 113, 11)) if arched else ()
    ends = every(rim(box(35, 35, 420, 420), 1.4), rim(less(box(-9, -9, 420, 420), box(77, 77, 420, 420)), 1.4))
    return (*arch, *medallion(192, 56, 21), *meadow(True), *meadow(False), Layer(every(within(down, box(0, 77, 128, 400)), turned(across)), .8, CLAY, STRAP, lift=5.0, dome=5.0, flat=True),
            Layer(every(within(buds, box(0, 77, 128, 400)), turned(blooms)), 0, CLAY, (128, 104, 48), lift=5.0, dome=6.0, flat=True), Layer(within(ends, box(34, 34, 420, 420)), 1.0, CLAY, STRAP, lift=4.0, flat=True), Layer(field, -1.0, CLAY, FIELD, lift=3.0),
            Layer(teeth, .8, CLAY, CREAM, lift=6.0, flat=True), Layer(twists, 1.0, CLAY, (118, 88, 48), lift=6.0, flat=True), Layer(every(box(16, 16, 400, 25), box(16, 16, 25, 400), box(87, 88, 400, 97), box(87, 88, 97, 400)), 1.8, CLAY, DUSK, lift=5.0),
            Layer(every(box(25, 25, 400, 36), box(25, 25, 36, 400), box(76, 76, 400, 88), box(76, 76, 88, 400)), .8, CLAY, (100, 62, 44), lift=4.0))


def foot(right):
    """The molded foot of the wall, as far as `right`: a pale fillet, a row of leaves and two bands."""
    leafy = within(box(-9, 222, right, 231), slants(6, 2.0, True, .35))
    return (Layer(box(-9, 214, right, 220.6), 2.6, CLAY, (176, 122, 88), lift=8.0, dome=5.0), Layer(leafy, 1.6, CLAY, (142, 104, 56), lift=6.0, dome=4.0, flat=True), Layer(box(-9, 220.6, right, 232), 1.0, CLAY, (72, 54, 28), lift=5.0),
            Layer(box(-9, 232, right, 245), 1.8, CLAY, (120, 90, 52), lift=6.0), Layer(box(-9, 245, right, 262), 2.6, CLAY, (142, 100, 66), lift=7.0))


def jamb():
    """The portal's side: the lattice border coming down beside the sandstone and the arch's shoulder."""
    straps, buds = strapped(-9, 214, 28.2)
    wall = box(-9, -9, 97, 214)
    teeth, twists = within(every(box(26, -9, 35, 214), box(78, -9, 87, 214)), slants(7, 1.9)), within(every(box(17, -9, 25, 214), box(88, -9, 96.4, 214)), slants(5, 1.5))
    return (*foot(97), Layer(stroke(1.6, (130, -6), (112, 22), (103, 44), (98, 70)), -.8, CLAY, (92, 62, 38), lift=6.0, wear=0), Layer(within(box(-9, 57, 15, 214), chevrons()), .5, CLAY, CREAM, lift=5.0, flat=True), Layer(box(-9, 55, 15, 214), .4, CLAY, (112, 90, 52), lift=4.0),
            *flowers(((8, 8),), 6.4), Layer(box(-9, -9, 16, 17), .4, INLAY, SLATE, lift=4.0, flat=True, fade=.2), Layer(straps, .8, CLAY, STRAP, lift=5.0, dome=5.0, flat=True), Layer(buds, 0, CLAY, (128, 104, 48), lift=5.0, dome=6.0, flat=True),
            Layer(within(wall, every(box(34.6, -9, 36, 400), box(77, -9, 78.4, 400))), 1.0, CLAY, STRAP, lift=4.0, flat=True), Layer(within(wall, box(36, -9, 77, 400)), -1.0, CLAY, FIELD, lift=3.0), Layer(teeth, .8, CLAY, CREAM, lift=6.0, flat=True), Layer(twists, 1.0, CLAY, (118, 88, 48), lift=6.0, flat=True),
            Layer(within(wall, every(box(16, -9, 25, 400), box(87, -9, 97, 400))), 1.8, CLAY, DUSK, lift=5.0), Layer(within(wall, box(25, -9, 88, 400)), .8, CLAY, (100, 62, 44), lift=4.0))


def niche():
    """The wall beside the portal: a blind pointed arch in a border of zigzags under the blue meadow."""
    arch = ((33, 262), (33, 112), (38, 94), (52, 80), (66, 74), (81, 71), (96, 74), (110, 80), (124, 94), (129, 112), (129, 262))
    zigzags = every(within(box(17, 57, 400, 70), chevrons(True)), within(box(19, 72, 31, 214), chevrons()))
    return (*foot(400), *tile(80, 66, 10), *tile(41, 81, 6.5), *tile(118, 81, 6.5), Layer(rim(polygon(*arch), 1.6), -.8, CLAY, (92, 62, 38), lift=6.0, wear=0), *meadow(True), *meadow(False), Layer(polygon(*arch), -1.4, PLASTER, (156, 110, 70), lift=4.0),
            Layer(zigzags, .5, CLAY, CREAM, lift=5.0, flat=True), Layer(every(box(16, 55, 400, 72), box(16, 55, 33, 214)), .4, CLAY, (112, 90, 52), lift=4.0))


def light():
    """A narrow window of colored glass under a pointed hood, and the blue tile below it."""
    glass = polygon((5, 82), (5, 24), (8, 18), (16, 15.4), (24, 18), (27, 24), (27, 82))
    return (*tile(16, 106, 10), Layer(within(glass, every(*(box(x - .35, 0, x + .35, 90) for x in np.arange(7.4, 27, 2.4)), *(box(0, y - .35, 32, y + .35) for y in np.arange(17, 84, 2.4)))), .4, INLAY, (46, 40, 36), lift=4.0, flat=True, wear=0), Layer(glass, -1.6, INLAY, (190, 126, 92), lift=2.0, wear=0),
            Layer(less(polygon((16, 4), (25, 14), (29, 20), (29, 87), (3, 87), (3, 20), (7, 14)), glass), 1.2, INLAY, (92, 88, 78), lift=6.0))


def lunette():
    """The head of a blind arch between two uprights, a blue tile in each corner."""
    arch = ((31.5, 70), (31.5, 61), (40, 40), (58, 18), (76, 6), (95.5, -1), (115, 6), (133, 18), (151, 40), (159.5, 61), (159.5, 70))
    return (*tile(43.5, 12, 8.5), *tile(148.5, 12, 8.5), Layer(every(rim(polygon(*arch), 1.6), box(30.4, -9, 31.8, 62), box(159.2, -9, 160.6, 62), box(-9, 62, 200, 70)), -.8, CLAY, (92, 62, 38), lift=6.0, wear=0), Layer(polygon(*arch), -1.2, PLASTER, (150, 106, 66), lift=4.0))


LAYERS = {"110_0": corner(True), "110_3": corner(False), "110_2": jamb(), "110_1": niche(), "110_4": light(), "110_5": lunette()}


def drawn(page):
    """One page of the palace front, looked up here so a worker can paint it."""
    return carved(page, PLASTER, LAYERS[page], None if page == "110_4" else SAND, 16 if page == "110_4" else 8, 2.0 if page == "110_4" else 6.0)


SKINS = {page: partial(drawn, page) for page in LAYERS}
