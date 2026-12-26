"""What the Empire's guards wear: a black helmet, a black steel cuirass with the red dragon over mail, gauntlets, breeches and boots.

See: docs/commentary/assets_redguard_visual_overhaul.md#wardrobe
"""
from functools import lru_cache

from PIL import Image, ImageDraw
import numpy as np
from scipy.ndimage import distance_transform_edt, map_coordinates
from shapely.affinity import translate
from shapely.ops import unary_union

from cage_sculpt import smoothstep
from grain import soft, srgb
from imperial_banners.pages import dragon, seal
from wardrobe import cuts
from wardrobe.cuts import WRIST, armhole, leg_middle, neck_gap, sleeve_gap
from wardrobe.figure import whose
from wardrobe.tailor import belt, buckle, chosen, down_arm, dyed, edge, finished, folds, half, joined, lay, leather, metal, ringed, rounded, sat_on, stitched

MAIL, BLACK, STRAP, BRASS, STEEL = 0.0, .25, .5, .75, 1.0
RUSSET, IRON = srgb(100, 52, 27), srgb(96, 97, 100)
GILT, BRIGHT, SCARLET = srgb(176, 128, 58), srgb(178, 178, 176), srgb(136, 20, 16)
NAVY, SKY, INK = srgb(30, 38, 92), srgb(62, 72, 124), srgb(12, 14, 36)
#: The dragon on a man's breast, a woman's, and the back: (middle across, middle height, units per unit of the drawing).
BREAST, BACK = ((-6.4, 92.2, .084), (-5.8, 91.0, .080)), (0.0, 99.2, .165)
#: Dots per unit of the drawing in the dragon's mask, and the drawing's middle and half its size.
FINE, MIDDLE, SPAN = 8, 58.0, (34, 106)
#: The panel round the dragon on a man's breast and a woman's: left, right, bottom and top.
PANEL = (-11.2, -1.6, 81.8, 98.6), (-10.0, -1.6, 82.2, 98.0)
#: The heights of the band the helmet's neck guard hangs from, and of its brow's lower edge.
BAND, BROW = 119.8, 126.9
#: How many strips hang round the skirt.
STRIPS = 34
#: How far down the arm the mail's sleeves go.
MAILED = 30
#: The slope of either belt and how far off the hips it lies.
BELTS = ((-.32, 4.4), (.32, 4.9))


@lru_cache(None)
def dragon_gap():
    """How far outside the dragon in its diamond every dot of its drawing is."""
    image = Image.new("L", (2 * SPAN[0] * FINE, 2 * SPAN[1] * FINE))
    shape = unary_union([seal(0, True), translate(dragon(), 0, 56)])
    for part in getattr(shape, "geoms", (shape,)):
        for ring, fill in ((part.exterior, 255), *((hole, 0) for hole in part.interiors)):
            ImageDraw.Draw(image).polygon([((x + SPAN[0]) * FINE, (y - MIDDLE + SPAN[1]) * FINE) for x, y in ring.coords], fill=fill)
    drawn = np.asarray(image) > 127
    return ((distance_transform_edt(~drawn) - distance_transform_edt(drawn)) / FINE).astype(np.float32)


def painted_dragon(points):
    """1 where the red dragon is painted on the breast or the back, 0 elsewhere, worn thin in places."""
    x, y, z = points.T
    out = np.zeros(len(points))
    for (across, high, size), turn, side in ((BREAST[whose()], -1, y > 0), (BACK, 1, y < 0)):
        place = np.array([((high - z) / size + SPAN[1]) * FINE, (turn * (x - across) / size + SPAN[0]) * FINE])
        gap = map_coordinates(dragon_gap(), place, order=1, cval=9.0) * size
        out = np.maximum(out, side * smoothstep(.05, -.05, gap))
    return out * smoothstep(-.95, -.35, soft(points, 1.3, 401, 4, .7))


def mail(brush):
    """A mail shirt with long sleeves and a high collar; only its sleeves and collar show."""
    points = brush.points
    x, y, z = points.T
    side, (place, _) = half(points), down_arm(points)
    arm = cuts.upper_arm(points)
    turn = np.where(arm > .5, 5.0 * np.arctan2(y + 3, side[:, 2] - 100 + .8 * side[:, 0]), 8.0 * np.arctan2(x, y + 3))
    inside = np.maximum.reduce([67.5 - z, sleeve_gap(points, MAILED), neck_gap(points, 113.5, 1.6)])
    sag = folds(side, (.42, 0, -.90), 3.0, 9, .22, 402) * arm * smoothstep(24, 21, place)
    room = 1.0 + .35 * arm + sag
    room = arm * room + (1 - arm) * (cuts.over_hips(points, room) + np.exp(-(np.clip(np.min([np.abs(crossed(points, slope)) - 1.25 for slope, _ in BELTS], 0), 0, 9) / 1.1) ** 2))
    lay(brush, inside, room + ringed(turn, np.where(arm > .5, place, z)), thick=.4, material=MAIL, skin=cuts.gowned(points))


def sleeves(brush):
    """Short sleeves of leather strips laced along the arm."""
    points = brush.points
    place, gap = down_arm(points)
    side = half(points)
    inside = np.where((gap < 13) & (np.abs(points[:, 0]) > 13), np.maximum.reduce([place - 16.5, -2 - place, -.6 - armhole(points)]), 9.0)
    turn = np.arctan2(side[:, 1] + 3.6, (side[:, 0] - 17) * .91 + (side[:, 2] - 98) * .41)
    strips = -.24 * np.exp(-((np.mod(turn / .62, 1) - .5) / .07) ** 2)
    rim = .16 * smoothstep(-1.3, -1.1, inside) + stitched(inside + .95, 6 * turn)
    lay(brush, inside, 2.5 + strips + rim + .07 * soft(points, 1.2, 403, 3), thick=.5, soften=2.0, material=STRAP)


def plated(points):
    """How far off his skin the cuirass lies: farther over the hips, where the mail is thick."""
    z = points[:, 2]
    side = .8 * smoothstep(-3.6, -1.2, np.abs(points[:, 0]) - cuts.side_room(z)) * smoothstep(82, 86, z)
    neck = neck_gap(points, 110.6, 2.0)
    return cuts.over_hips(points, 2.3 - side - .4 * smoothstep(-2, 0, neck)) + .7 * smoothstep(90, 80, z)


def on_plate(spot, ease, behind=False):
    """The place `ease` off the cuirass at `spot`, (across, height)."""
    return sat_on(spot, ease + float(plated(np.array([[spot[0], 0, spot[1]]]))[0]), soften=2.4, behind=behind)


def body(brush):
    """The blackened steel cuirass: a breast and a back plate, smooth, with rolled edges, that meet at riveted joints down the sides."""
    points = brush.points
    x, y, z = points.T
    inside = np.maximum.reduce([armhole(points), 77.6 + 1.8 * smoothstep(8, 13, np.abs(x)) - z, neck_gap(points, 110.6, 2.0)])
    joint = (np.abs(x) > 9) * (np.abs(y + 1.2) - .9)
    lapped = .22 * smoothstep(.12, -.12, joint) * (np.abs(x) > 9)
    rolled = .34 * np.exp(-((inside + .45) / .38) ** 2) - .10 * np.exp(-((inside + 1.15) / .16) ** 2)
    lay(brush, inside, plated(points) + lapped + rolled + .05 * soft(points, 7, 404, 2), thick=.5, soften=3.0, material=BLACK, wall=cuts.side_wall(points))


def boxed(points, left, right, low, high):
    """How far outside an upright rectangle on his front places are."""
    x, y, z = points.T
    return np.maximum.reduce([left - x, x - right, low - z, z - high, 1 - y])


def trims(brush):
    """The russet leather on the cuirass: the strap down the front, the panel's frame, two buckled straps, and one under either shoulder."""
    points = brush.points
    x, _, z = points.T
    left, right, low, high = panel = PANEL[whose()]
    pieces = [boxed(points, -1.5, .5, 78, 108.3), np.maximum(boxed(points, *panel), -boxed(points, left + 1, right - 1, low + 1, high - 1))]
    pieces += [boxed(points, -1.4, 6.6, at - .8, at + .8) for at in (95.2, 87.6)]
    slope = (z - 104 + 1.25 * (np.abs(x) - 9.5)) / 1.6
    pieces.append(np.maximum.reduce([np.abs(slope) - 1.1, np.abs(np.abs(x) - 9.6) - 3.4, armhole(points) - .3]))
    inside = np.minimum.reduce(pieces)
    lay(brush, inside, plated(points) + .7 + .10 * smoothstep(-.3, -.2, inside) - .08 * soft(points, 1.1, 407, 2), thick=.4, soften=2.4, material=STRAP, k=.05)
    for at in (95.2, 87.6):
        buckle(brush, on_plate((4.4, at), .9), (2.3, 2.6), material=STEEL)


def studs(brush):
    """Brass studs on the cuirass, before and behind."""
    high = [(10.9, 102.2), (8.6, 105.1), (-10.9, 102.2), (-8.6, 105.1)]
    front, back = [(8.2, 91.2), (7.8, 82.6)], [(8.8, 97.5), (-8.8, 97.5), (7.2, 88), (-7.2, 88), (0, 80.6)]
    for low, behind in ((front, False), (back, True)):
        for spot in low:
            brush.ball(on_plate(spot, 0, behind), (.85, .28, .85), k=.1, material=BRASS)
        for spot in high:
            brush.ball(on_plate(spot, .75, behind), (.62, .38, .62), k=.10, material=BRASS)


def guards(brush):
    """Shaped leather over the shoulders, coming down to a point before and behind, with a rolled edge."""
    points = brush.points
    side = half(points)
    x, z = side[:, 0], side[:, 2]
    inner, outer = (112.5 - z - 1.25 * (x - 5.4)) / 1.6, ((x - 15.4) * .80 - (z - 99.5)) / 1.28
    neck = 10.8 - np.hypot(x, side[:, 1] + 2) - 2 * np.clip(106 - z, 0, 9)
    inside = np.maximum.reduce([-joined(-inner, -neck, 3.0), outer, 3.5 - x, z - 114])
    rim = .24 * np.exp(-((inside + .5) / .32) ** 2) + edge(inside, 1.35, .10, -.10)
    lay(brush, inside, 3.7 - .6 * smoothstep(-3, 0, neck) + rim + .08 * soft(points, 1.5, 408, 3), thick=.55, soften=2.2, material=STRAP)


def skirt(brush):
    """The skirt of leather strips, each with a brass stud near its end."""
    points = brush.points
    x, y, z = points.T
    turn = np.mod(np.arctan2(x / cuts.OVAL, y + .6) / (2 * np.pi), 1) * STRIPS
    strip, off = np.floor(turn), np.abs(np.mod(turn, 1) - .5)
    inside = np.maximum.reduce([56.4 + .35 * np.sin(strip * 2.4) - z, z - 72, np.where(np.abs(x) > 22, 9.0, -9)])
    split = .30 * (np.mod(strip, 2) == 0) - .55 * smoothstep(.40, .49, off) * smoothstep(70, 67, z)
    rim = .08 * smoothstep(.30, .33, off)
    lay(brush, inside, 3.8 + split + rim + .10 * soft(points, 2.5, 410, 2), thick=.55, material=STRAP, skin=cuts.hung(points))
    for k in range(STRIPS):
        brush.ball(strip_spot((k + .5) / STRIPS * 2 * np.pi, 58.6, 3.62 + .30 * (k % 2 == 0)), .62, k=.1, material=BRASS)


@lru_cache(None)
def strip_spot(way, high, ease):
    """The place on the skirt at the angle `way` from his front and `high` above the ground."""
    out = np.linspace(4, 24, 300)[:, None] * (cuts.OVAL * np.sin(way), np.cos(way), 0) + (0, -.6, high)
    return out[np.argmax(cuts.hung(out) > ease)]


def crossed(points, slope):
    """How far above the middle of the belt with this `slope` places are."""
    return (points[:, 2] - 74.6 - slope * points[:, 0]) / 1.02


def belts(brush):
    """Two broad belts crossed before and behind, with a great steel buckle."""
    for slope, ease in BELTS:
        belt(brush, crossed(brush.points, slope), 2.5, ease, material=STRAP, skin=cuts.hung(brush.points), thick=2.4)
    buckle(brush, cuts.on_robe((0, 74.6), 5.1, spread=.05, laid=cuts.hung), (4.4, 4.4), material=STEEL, bar=.46)


def blackened(points):
    """The color of oil-blackened steel, faintly brushed and rubbed."""
    return metal(points, srgb(40, 42, 49), 421) * (1 + .22 * soft(points, (.5, .5, 5), 422, 3))[:, None]


def armor_paint(points, material):
    """(red, green, blue, gloss) of every guard's piece: mail, black steel, russet leather, the red dragon, brass and steel."""
    worn = np.clip(.35 + .6 * soft(points, 2.2, 411, 3), 0, 1)
    red = painted_dragon(points)[:, None]
    black = blackened(points) * (1 - red) + SCARLET * (.85 + .25 * soft(points, .8, 413, 3))[:, None] * red
    links = metal(points, IRON, 414) * (.75 + .35 * soft(points, 6, 415, 2))[:, None]
    dust = (.4 * smoothstep(8, 0, points[:, 2] + 3 * soft(points, 3, 416, 3)))[:, None]
    russet = leather(points, RUSSET, 417, .5 * worn) * (1 - dust) + srgb(108, 90, 68) * dust
    return chosen(material, (MAIL, finished(links, .62)), (BLACK, finished(black, .72 - .37 * red[:, 0])), (STRAP, finished(russet, .32)),
                  (BRASS, finished(metal(points, GILT, 418), .8)), (STEEL, finished(metal(points, BRIGHT, 419), .85)))


def helmet_skin(points):
    """How far places lie outside the helmet's inner form: a skull, straight sides and a flaring skirt."""
    high = points[:, 2]
    level = np.column_stack([points[:, 0], points[:, 1], np.maximum(high, 124.0)])
    return rounded(level, (0, 2.5, 124.0), (7.9, 9.2, 10.6)) - .34 * np.clip(BAND - high, 0, 9)


def helmet_inside(points):
    """The helmet's outline: open before the face, its skirt ending above the shoulders and lower behind."""
    x, y, z = points.T
    face = np.where(y > 3, np.minimum(5.3 - .10 * np.clip(126 - z, 0, 12) - np.abs(x), BROW + .02 * x * x - z), -9)
    rim = 117.4 + .18 * np.clip(y - 2, -9, 0) - z
    corner = np.hypot(np.maximum(face + 1.6, 0), np.maximum(rim + 1.6, 0)) - 1.6
    return np.maximum.reduce([face, rim, corner, np.where(z < 108, 9.0, -9)])


def helmet(brush):
    """A black iron helmet: a smooth skull, a brow plate under an arch of copper, a nose bar, and a neck guard hung from a band."""
    points = brush.points
    x, y, z = points.T
    inside, skin = helmet_inside(points), helmet_skin(points)
    lay(brush, inside, .5 + .03 * soft(points, 2.6, 420, 2), thick=.45, material=BLACK, skin=skin)
    plate = np.maximum.reduce([z - 132.4 + .085 * x * x, BROW - z, 3 - y, inside])
    lay(brush, plate, .95, thick=.5, material=BLACK, k=.05, skin=skin)
    nasal = np.maximum.reduce([np.abs(x) - 1.05, z - 128.6, 121.9 - z, 4 - y])
    lay(brush, nasal, 1.0 + .3 * smoothstep(1.0, 0, np.abs(x)), thick=.5, material=BLACK, k=.05, skin=skin)
    band = np.abs(z - BAND) - .5
    hangers = np.maximum.reduce([np.abs(np.abs(x) - 2.9) - .7, z - BAND, y])
    edges = np.maximum(inside, -inside - .85)
    lay(brush, np.maximum(np.minimum.reduce([band, hangers, edges]), inside), .85, thick=.45, material=STRAP, k=.05, skin=skin)
    arch = np.maximum.reduce([plate, -plate - .8, BROW + .5 - z])
    lay(brush, np.minimum(arch, np.maximum(nasal, -nasal - .4)), 1.35, thick=.45, material=STRAP, k=.05, skin=skin)
    for sign in (1, -1):
        for spot in ((8 * sign, 5.4, 127.6), (2.9 * sign, -8.0, BAND)):
            brush.ball(on_helmet(spot, 1.2), (1.0, 1.0, 1.0), k=.1, material=BRASS)


def helmet_paint(points, material):
    """(red, green, blue, gloss) of the helmet: blackened iron, copper edges and brass studs."""
    rows = armor_paint(points, material)
    held = np.abs(material - STRAP) < .12
    rows[held] = finished(metal(points, srgb(188, 112, 44), 423), .6)[held]
    return rows


def on_helmet(spot, ease):
    """The place `ease` clear of the helmet's inner form on the way from its middle through `spot`."""
    middle = np.array((0, 2.5, spot[2]))
    way = (np.array(spot) - middle) / np.linalg.norm(np.array(spot) - middle)
    out = middle + np.linspace(2, 16, 280)[:, None] * way
    return out[np.argmax(helmet_skin(out) > ease)]


def gauntlets(brush):
    """Thick russet gauntlets with a stitched cuff to the middle of the forearm."""
    place, _ = down_arm(brush.points)
    plates = .16 * smoothstep(WRIST - 4, WRIST - 4.3, place) + edge(place - 31, 0, .16, -.12)
    cuts.gloves(brush, 24.5, 430, flare=.45, lift=plates, material=STRAP)


def breeches(brush):
    """Dark blue breeches, tucked into the boots."""
    cuts.trousers(brush, 28.4, 440, blouse=0, tuck=36, material=MAIL)


def breeches_paint(points, _material):
    """(red, green, blue, gloss) of the breeches."""
    z = points[:, 2]
    creases = cuts.trouser_pits(points, 440)
    return finished(dyed(points, NAVY, SKY, INK, creases + .3 * smoothstep(34, 28, z), 450, .10), .10)


def boots(brush):
    """High russet boots with a turned top, held by three straps and one down the front, all studded with brass."""
    points, straps = brush.points, (25.0, 18.5, 12.0)
    side = half(points)
    y, z = side[:, 1], side[:, 2]
    cuts.boots(brush, z - 33.0 - .10 * y, 460, ease=1.0, slack=.2, high=33, lift=.35 * smoothstep(27.8, 28.3, z), material=STRAP, sole_material=BLACK)
    down = np.maximum.reduce([np.abs(side[:, 0] - leg_middle(z)) - .8, -y, np.abs(z - 19.6) - 7.6])
    inside = np.minimum.reduce([down, *(np.abs(z - at) - .8 for at in straps)])
    lay(brush, inside, 2.0 + .10 * smoothstep(-.3, -.2, inside), thick=.4, soften=1.8, material=STRAP, k=.05)
    for at in straps:
        for off, behind in ((0, False), (3.2, False), (2.4, True)):
            spot = sat_on((float(leg_middle(at)) + off, at), 2.15, soften=1.8, behind=behind)
            for sign in (1, -1):
                brush.ball(spot * (sign, 1, 1), .58, k=.1, material=BRASS)


CUIRASS = (mail, sleeves, body, trims, studs, skirt, belts, guards)
HELMET, GLOVES, BREECHES, BOOTS = (helmet,), (gauntlets,), (breeches,), (boots,)
