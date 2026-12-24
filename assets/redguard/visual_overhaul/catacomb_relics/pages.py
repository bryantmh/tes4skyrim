"""The catacomb relics' carved pages: both halves of the sun door, the arched slab, the dial's letters and the star plates."""
from functools import partial

from crypt_doors.pages import GRAY, ROCK, emblem
from joinery import material, patchy
from relief import Layer, box, carved, every, less, moved, oval, polygon, rim, star, stroke
from scans import Stuff, surface

SLATE = Stuff("Rock051", .8, relief=2.4, contrast=1.1, gloss=.22, hue=.15)
GLAZE = Stuff("Concrete034", .6, relief=.7, contrast=.7, gloss=.5, hue=.3)
MARBLE = Stuff("Marble012", .6, relief=.7, contrast=.7, gloss=.4, hue=.2)
WOOD = Stuff("Wood062", relief=2.2, contrast=1.9, gloss=.16, hue=.25)
IRON = Stuff("Metal023", .7, relief=2.0, contrast=.9, gloss=.45, hue=.4)
#: Everything a page holds.
WHOLE = box(-400, -400, 700, 700)


def halved(corners):
    """An outline given right of the upright line x = 0, with its reflection."""
    return polygon(*corners, *((-x, y) for x, y in corners[::-1]))


#: The sun door's sunk face and the line cut round its rim, about the middle of the whole door.
FACE = halved(((36, 17), (90, 57), (111, 131), (89, 198), (36, 238)))
LINE = halved(((37, 21), (87, 59), (106, 131), (85, 196), (36, 233)))
#: The arched slab's sunk field.
FIELD = polygon((14, 170), (14, 72), (38, 34), (92, 15), (114, 15), (166, 34), (190, 72), (190, 170))
#: The chisel strokes of the letters on the dial's ring, from the top round to the right; the second is a ring with a dot.
STROKES = (((62.5, 5), (60, 5), (60, 15), (67.5, 15)), ((64, 5), (67.5, 8), (64, 11)), ((101.4, 26), (101.6, 26)), ((110, 62), (123, 62)), ((117, 57), (117, 67)),
           ((98, 96), (98, 107), (105.5, 101.4), (98, 96)), ((70.5, 111), (61.5, 111), (58, 121), (66, 120)), ((62, 115.5), (69.5, 115.5)), ((18, 98.5), (33, 98.5)), ((18, 103), (33, 103)),
           ((23.5, 98.5), (23.5, 109)), ((28, 98.5), (28, 109)), ((5.5, 64.5), (19, 60)), ((10.6, 56.5), (13.4, 67)), ((22, 22), (34, 22)), ((23, 26.5), (33.5, 26.5)), ((25, 26.5), (25, 35)),
           ((32, 26.5), (32, 31.5)))
LETTERS = every(rim(oval(101.5, 26, 6.4), 1.8), *(stroke(1.9, *line) for line in STROKES))
#: The strapwork star: a square, a square on its corner, a ring, and the four small rings that knot them.
KNOT = every(rim(box(40, 40, 88, 88), 2.9), rim(polygon((64, 30), (98, 64), (64, 98), (30, 64)), 2.9), rim(oval(64, 64, 17), 2.5),
             *(rim(oval(x, y, 5.6), 2.3) for x in (50, 78) for y in (50, 78)))
CORNERS = tuple((x, y) for x in (0, 128) for y in (0, 128))
STARS = tuple((x, y) for x in (32, 96) for y in (32, 96))


def sun_door(middle):
    """The layers of one half of the sun door, the door's upright middle at `middle` on its page."""
    stone = (182, 168, 142)
    return (*emblem(middle, 132, 80, ROCK, (92, 72, 52), 1.0), Layer(moved(rim(LINE, 2.2), middle), -1.6, ROCK, (104, 88, 68), 7.0),
            Layer(moved(less(WHOLE, FACE), middle), 3.0, ROCK, stone, 9.0, 3.0))


def star_tiles():
    """The plates' glazed ground: an eight-pointed star in each quarter inside its frame, and dark beads along the joints."""
    beads = [(x, y) for line in (0, 64, 128) for step in range(0, 129, 8) for x, y in ((line, step), (step, line))]
    beads = [oval(x, y, 3.0) for x, y in beads if max(abs(x - 64), abs(y - 64)) > 34]
    glaze, small = every(*(star(x, y, 25) for x, y in STARS)), every(star(64, 64, 9), *(star(x, y, 11) for x, y in STARS))
    frames = less(every(*(star(x, y, 30.5) for x, y in STARS)), glaze)
    return (Layer(rim(small, 1.6), .5, GLAZE, (40, 32, 38), 5.0, flat=True), Layer(less(every(*beads), KNOT), .5, GLAZE, (34, 28, 30), 5.0, 3.0, flat=True), Layer(frames, .7, GLAZE, (86, 62, 66), 6.0, flat=True),
            Layer(glaze, -.6, GLAZE, None, 5.0, flat=True))


LAYERS = {
    "199_1": sun_door(128), "199_2": sun_door(0),
    "211_7": (Layer(less(WHOLE, FIELD), 3.0, ROCK, (150, 138, 122), 10.0, 4.0),),
    "209_3": (Layer(LETTERS, -1.5, GRAY, (60, 54, 49), 8.0),),
    "208_11": (Layer(KNOT, 1.7, MARBLE, (122, 120, 118), 8.0, 5.0, wear=.6), *star_tiles())}
GROUND = {"199_1": ROCK, "199_2": ROCK, "211_7": GRAY, "209_3": GRAY, "208_11": GLAZE}
HOW = {"199_1": {"color": (172, 158, 130), "form": .3}, "199_2": {"color": (172, 158, 130), "form": .3, "seed": 4}, "211_7": {"blur": 3.0, "form": .5},
       "209_3": {"color": (150, 142, 128)}, "208_11": {"color": (52, 38, 42), "blur": .9}}


def cut_page(stem):
    """The texture of a carved page."""
    return carved(stem, GROUND[stem], LAYERS[stem], **HOW[stem])


SKINS = {page: partial(cut_page, page) for page in LAYERS} | {
    "199_3": partial(surface, "199_3", ROCK, scale=16), "205_0": partial(surface, "205_0", GRAY, blur=1.4, form=.7),
    "205_5": partial(surface, "205_5", ROCK, blur=3.0, form=1.0), "205_7": partial(surface, "205_7", ROCK, blur=3.0, form=1.0),
    "207_7": partial(surface, "207_7", ROCK, blur=3.0, form=.8), "209_2": partial(surface, "209_2", ROCK, blur=2.0, form=1.0),
    "planks": partial(material, WOOD, (84, 60, 37), 3), "peg": partial(material, WOOD, (112, 80, 46), 6, 512),
    "strap": partial(patchy, IRON, (70, 50, 38), (((104, 58, 30), .35, .7),), 5, 1024, .4), "iron": partial(material, IRON, (128, 128, 130), 7, 256),
    "spike": partial(patchy, IRON, (70, 64, 60), (((92, 14, 8), .45, .85), ((110, 62, 34), .2, .6)), 8, 512, .4),
    "slate": partial(material, SLATE, (52, 58, 74), 9), "stained": partial(patchy, SLATE, (48, 50, 50), (((50, 19, 15), .12, .5),), 10, 1024, .4),
    "white": partial(material, GLAZE, (172, 172, 186), 11, 256), "plum": partial(material, GLAZE, (104, 26, 22), 12, 256), "gray": partial(material, GLAZE, (118, 118, 134), 14, 256),
    "black": partial(material, GLAZE, (24, 24, 28), 13, 256)}
