"""The cartographer's two wall maps, inked anew over the coast, names and places of Redguard's own map of West Tamriel.

Every place is in one frame, the scale the game's loading screens show that map at; `west_tamriel.json` holds the
shores, borders and rivers traced in it. Names are spelled as the game's art spells them.
See: docs/commentary/assets_redguard_visual_overhaul.md#maps
"""
import json
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from scipy.ndimage import binary_fill_holes, distance_transform_edt, gaussian_filter

from overhaul_build import source_image
from skins import Skin, noise, step

INK, PURPLE = np.array((.105, .075, .055)), np.array((.27, .07, .13))
#: Drawn (rows, columns), before the rows are pressed into the page's `ROWS`.
DRAWN, ROWS = (1408, 2048), 1024
#: The part of the frame each map shows: left, top, right, bottom.
SUMMURSET, HAMMERFELL = (770, 775, 1375, 1190), (800, 78, 1715, 707)
#: Names: (text, middle x, middle y, length, degrees counterclockwise); capitals are cities.
NAMES = {
    SUMMURSET: (
        ("LILLANDRIL", 944, 892, 70, 78), ("Graddun Spring", 1039, 846, 75, 64), ("Kingshaven", 1081, 812, 52, 60), ("Belport Run", 1110, 814, 55, 48),
        ("Kardnar Watch", 1140, 831, 72, 26), ("CLOUDREST", 1082, 920, 71, 2), ("The Clott", 1132, 938, 44, 45), ("Slaughter", 1047, 960, 43, 22),
        ("Ebon Stadmont", 973, 975, 68, 20), ("Riverfeld", 1085, 981, 40, 2), ("Rosfeld", 1130, 980, 32, 14), ("Old fall", 1161, 961, 33, 17),
        ("Kingdom Fields", 1131, 1039, 71, 16), ("Scutters Pond", 958, 1062, 61, 16), ("Karnstern Moor", 847, 957, 75, 11), ("Croddlehurst", 1151, 1088, 58, 12),
        ("FIRSTHOLD", 1229, 825, 68, 22), ("Wight", 1264, 868, 22, -15), ("West Guard", 1262, 918, 54, 10), ("SKYWATCH", 1326, 938, 68, 19),
        ("Blakely", 1277, 1008, 33, 13)),
    HAMMERFELL: (
        ("Grims Dyke", 1285, 151, 56, 10), ("Marstern Moor", 1258, 194, 68, 5), ("Norvolk Hills", 1260, 217, 58, 15), ("Wind Keep", 1302, 220, 53, 32),
        ("WAYREST", 1236, 262, 54, 17), ("R. Bjoulsae", 1314, 251, 43, 38), ("Carn Prae", 1078, 162, 46, 22), ("CAMLARN", 907, 308, 62, 13),
        ("Orbas", 1003, 272, 29, 5), ("Skeffington Wood", 1004, 299, 84, 29), ("Ebon Wastes", 995, 336, 56, 10), ("DAGGERFALL", 888, 454, 80, 17),
        ("Herne", 822, 545, 27, 5), ("Caspar", 845, 607, 32, 8), ("The Chain", 985, 650, 44, 9), ("Stros M'kai", 1093, 680, 52, 32), ("GILANE", 1140, 556, 47, 24),
        ("HEGATHE", 1010, 605, 54, 50), ("Kelps Yat", 1041, 521, 42, 8), ("Sunkeep", 1051, 490, 37, 10), ("THE ALIK'R", 1079, 500, 74, 12),
        ("Chastown", 1074, 469, 44, 8), ("SENTINEL", 1077, 437, 56, 8), ("Lainlyn", 1108, 394, 33, 14), ("Oulnim Gate", 1169, 448, 58, 8),
        ("River View", 1173, 470, 49, 0), ("Shady Grove", 1149, 491, 56, -3), ("R. Irk", 1272, 474, 31, 75), ("Tark", 1315, 505, 21, 62), ("Mold", 1230, 367, 25, 8),
        ("Verkath City", 1310, 363, 60, -4), ("SKAVEN", 1337, 330, 47, 4), ("Cliff Keep", 1421, 342, 43, 5), ("DRANGSTOR", 1443, 220, 75, 17), ("Drear", 1366, 278, 22, 5),
        ("Heldorn Mount", 1428, 281, 70, 4), ("Karnver Falls", 1334, 448, 66, -5), ("River Point", 1425, 442, 50, 2), ("Helland", 1480, 459, 37, -6),
        ("Cartmont", 1457, 490, 44, 3), ("Stonemoor", 1497, 549, 47, 2), ("ELINHIR", 1575, 384, 50, 8), ("TANETH", 1375, 541, 51, 24), ("Rosgard", 1377, 565, 37, 20),
        ("Chasegard", 1387, 585, 47, 20), ("Hews Bane", 1261, 649, 53, 4), ("RIHAD", 1350, 660, 43, 20), ("Sutch", 1445, 690, 27, 20), ("Skingrad", 1679, 660, 40, 14))}
#: Countries and waters: (text, letter height, then the first and last letters' middles, and how far the run bows up).
TITLES = {
    SUMMURSET: (("SUMMURSET", 21, (960, 1001), (1145, 1001), 0), ("ISLE", 21, (1024, 1046), (1079, 1046), 0)),
    HAMMERFELL: (("HAMMERFELL", 28, (1141, 419), (1504, 419), 0), ("HIGH ROCK", 21, (1037, 238), (1230, 181), 27), ("ILIAC BAY", 13, (1056, 351), (1122, 307), 0),
                 ("dragontail mts.", 14, (1296, 293), (1509, 239), 12), ("IMPERIAL", 24, (1494, 653), (1670, 572), 0), ("PROVINCE", 24, (1511, 696), (1686, 609), 0))}
#: The walled towns, where the map draws a little castle.
CASTLES = {SUMMURSET: ((1078, 903), (928, 955), (1192, 854), (1288, 958)),
           HAMMERFELL: ((1271, 250), (965, 301), (949, 430), (1184, 541), (1046, 549), (1032, 449), (1382, 326), (1459, 200), (1609, 378), (1348, 538), (1395, 640))}
#: The ranges of the Dragontail Mountains: (start, end, how many rows of peaks).
RANGES = {SUMMURSET: (), HAMMERFELL: (((1385, 273), (1482, 261), 2), ((1480, 264), (1606, 246), 4), ((1258, 324), (1332, 312), 2), ((1328, 309), (1398, 299), 3), ((1398, 308), (1440, 297), 1))}
SHIP = (935, 556)
#: The names on the third map: (text, middle in drawn texels, letter height, degrees counterclockwise).
ISLES = (("NALONGA", (1230, 246), 84, 11), ("RAVAN", (1372, 1045), 84, 8))
TRACED = json.loads((Path(__file__).parent / "west_tamriel.json").read_text(encoding="utf-8"))


class Chart:
    """One map's window on the frame, and the ink laid on it."""

    def __init__(self, window):
        """An empty drawing of `window`."""
        self.window, self.scale = window, DRAWN[1] / (window[2] - window[0])
        self.ink = Image.new("L", DRAWN[::-1])
        self.draw = ImageDraw.Draw(self.ink)

    def at(self, spots):
        """Frame places as texels of the drawing."""
        return [((x - self.window[0]) * self.scale, (y - self.window[1]) * self.scale) for x, y in spots]

    def letters(self, words, face, spot, turn):
        """Letter `words` about texel `spot`, `turn` degrees counterclockwise."""
        slip = Image.new("L", (int(face.getlength(words) + 2 * face.size), int(2.4 * face.size)))
        ImageDraw.Draw(slip).text((slip.width / 2, slip.height / 2), words, font=face, fill=255, anchor="mm")
        slip = slip.rotate(turn, Image.BICUBIC, expand=True)
        self.ink.paste(255, (round(spot[0] - slip.width / 2), round(spot[1] - slip.height / 2)), slip)

    def name(self, words, x, y, long, turn):
        """A place's name, set to the length it has on the game's map."""
        font = "palab.ttf" if words.isupper() else "palabi.ttf"
        size = long * self.scale * 100 / ImageFont.truetype(font, 100).getlength(words)
        self.letters(words, ImageFont.truetype(font, size), self.at([(x, y)])[0], turn)

    def title(self, words, tall, first, last, bow):
        """A country's name, letter by letter along a run that bows up `bow` in the middle."""
        face = ImageFont.truetype("palabi.ttf", tall * self.scale * 1.3)
        widths = np.array([face.getlength(c) for c in words])
        middles = np.cumsum(widths) - widths / 2
        start, run = np.array(first, float), np.subtract(last, first)
        for letter, t in zip(words, (middles - middles[0]) / (middles[-1] - middles[0])):
            if letter != " ":
                rise = np.degrees(np.arctan2(4 * bow * (1 - 2 * t) - run[1], run[0]))
                self.letters(letter, face, self.at([start + run * t - (0, 4 * bow * t * (1 - t))])[0], rise)

    def castle(self, spot):
        """A walled town: a tall keep between two lower towers."""
        x, y = self.at([spot])[0]
        s = 1.5 * self.scale
        for low, high, top, roof in ((-4.2, -1.6, -2.2, 0), (1.4, 4.4, -2.6, 0), (-1.8, 1.6, -4.0, 4.0)):
            self.draw.rectangle((x + low * s, y + top * s, x + high * s, y + 2.4 * s), outline=255, width=2, fill=45)
            if roof:
                self.draw.polygon([(x + low * s, y + top * s), (x, y + (top - roof) * s), (x + high * s, y + top * s)], outline=255, fill=120)
                continue
            for k in range(3):
                left = x + (low + (high - low) * (k + .15) / 3) * s
                self.draw.rectangle((left, y + (top - .8) * s, left + .5 * s, y + top * s), fill=255)
        self.draw.line([(x - 6 * s, y + 3.2 * s), (x - 3 * s, y + 2.5 * s), (x + 3.5 * s, y + 2.5 * s), (x + 6 * s, y + 3 * s)], fill=220, width=3)

    def peaks(self, start, end, deep, rng):
        """A range of small shaded peaks, `deep` rows of them, the nearer over the farther."""
        start, end = np.array(start, float), np.array(end, float)
        count = int(np.hypot(*(end - start)) / 7.0)
        for row, k in np.ndindex(deep, count):
            spot = start + (end - start) * (k + .5 * (row % 2) + rng.uniform(-.35, .35)) / count + (0, (row - deep / 2) * 3.6 + rng.uniform(-1.4, 1.4))
            x, y = self.at([spot])[0]
            s = self.scale * rng.uniform(2.0, 4.4)
            outline = [(x - s, y + .8 * s), (x - .45 * s, y - .25 * s), (x, y - .9 * s), (x + .4 * s, y - .1 * s), (x + s, y + .8 * s)]
            self.draw.polygon(outline, fill=0)
            self.draw.line(outline, fill=255, width=2, joint="curve")
            for t in (.25, .5, .75):
                self.draw.line([(x + t * s, y + (1.7 * t - .85) * s), (x + (t - .25) * s, y + .75 * s)], fill=190, width=2)

    def ship(self, spot):
        """The caravel under sail that the map draws off Hegathe."""
        x, y = self.at([spot])[0]
        s = self.scale * 1.9

        def place(*spots):
            """Places on the ship as texels."""
            return [(x + a * s, y + b * s) for a, b in spots]
        self.draw.polygon(place((-9, 5), (-10, 1.5), (-6, 2.6), (4, 3), (8, .5), (11, 0), (9, 6), (6, 9), (-6, 9)), outline=255, fill=130)
        for across, top, wide in ((-5, -9, 3.0), (1.5, -14, 4.2), (7, -8, 2.6)):
            self.draw.line(place((across, 3), (across, top - 1.5)), fill=255, width=4)
            for low, high in ((2, -3.6), (-4.2, top)):
                sail = ((across - wide, low), (across - .8 * wide, high), (across + .8 * wide, high), (across + wide, low), (across, low - 1.3))
                self.draw.polygon(place(*sail), outline=255, fill=40)
        for k in range(3):
            self.draw.line(place((-14 + 2 * k, 10 + k), (-6 + 3 * k, 9.6 + k), (4 + 2 * k, 10.2 + k), (15 - 2 * k, 9.8 + k)), fill=190, width=3)

    def lines(self, kind, width):
        """The traced `kind` of line as a mask of its own."""
        mask = Image.new("L", DRAWN[::-1])
        for line in TRACED[kind]:
            ImageDraw.Draw(mask).line(self.at(line), fill=255, width=width, joint="curve")
        return np.asarray(mask, np.float32) / 255

    def shores(self):
        """How far inside the land each texel lies, in texels; negative at sea. A ring within land is water."""
        mask = Image.new("1", DRAWN[::-1])
        for ring in sorted(TRACED["land"], key=len, reverse=True):
            ring = self.at(ring)
            corner = tuple(int(np.clip(v, 0, n - 1)) for v, n in zip(ring[0], DRAWN[::-1]))
            ImageDraw.Draw(mask).polygon(ring, fill=0 if mask.getpixel(corner) else 1)
        soft = gaussian_filter(np.asarray(mask, np.float32), 2.4) + .16 * noise(DRAWN, (90, 130), 3, 11, .7) > .5
        return distance_transform_edt(soft) - distance_transform_edt(~soft)


def paper(shape, seed, color=(.75, .62, .42)):
    """(color, height) of an old sheet: fibers, foxing, and broad stains."""
    fiber = noise(shape, (shape[0] // 14, shape[1] // 22), 4, seed, .7)
    stain, spots = noise(shape, (4, 5), 5, seed + 1, .6), noise(shape, (26, 40), 3, seed + 2, .5)
    fox = step(1.25, 2.2, spots)[..., None]
    tone = np.clip(1 + .045 * fiber + .10 * stain, .6, 1.25)[..., None]
    page = np.array(color) * tone ** np.array((1.0, 1.25, 1.7))
    return page * (1 - fox * (.12, .22, .34)), .8 * fiber


def lay_ink(color, cover, ink):
    """Darken `color` to `ink` where `cover` says."""
    color += (ink - color) * np.clip(cover, 0, 1)[..., None]


def hachures(deep, seed):
    """The short strokes the map draws inland from every shore, square to it and of uneven length."""
    down, across = np.gradient(gaussian_filter(deep, 5))
    rows, columns = np.nonzero(np.abs(deep - 1) < .8)
    rng, sheet = np.random.default_rng(seed), Image.new("L", DRAWN[::-1])
    draw, free = ImageDraw.Draw(sheet), np.ones(deep.shape, bool)
    for k in rng.permutation(len(rows)):
        y, x = rows[k], columns[k]
        if free[y, x]:
            free[max(y - 4, 0):y + 5, max(x - 4, 0):x + 5] = False
            way = np.array((across[y, x], down[y, x])) / (np.hypot(across[y, x], down[y, x]) + 1e-6)
            tip = np.array((x, y)) + way * rng.uniform(13, 34) + rng.uniform(-3, 3, 2)
            draw.line([(x, y), tuple(tip)], fill=235, width=2)
    return np.asarray(sheet, np.float32) / 255


def chart(window):
    """A map: tinted land inside an inked and hachured coast, ranges, rivers, borders, towns and names."""
    seed = window[0]
    sheet, rng = Chart(window), np.random.default_rng(seed)
    deep = sheet.shores()
    color, height = paper(DRAWN, seed, (.88, .74, .50))
    wash = noise(DRAWN, (12, 18), 4, seed + 5)
    color = color * (1 - step(-2, 2, deep)[..., None] * (np.array((.24, .28, .34)) * (1 + .22 * wash[..., None])))
    color = color * (1 - .22 * np.exp(-np.clip(deep, 0, None) / 22) * (deep > 0))[..., None]
    for start, end, rows in RANGES[window]:
        sheet.peaks(start, end, rows, rng)
    for spot in CASTLES[window]:
        sheet.castle(spot)
    if window == HAMMERFELL:
        sheet.ship(SHIP)
    for name in NAMES[window]:
        sheet.name(*name)
    for title in TITLES[window]:
        sheet.title(*title)
    border = sheet.lines("borders", 7)
    lay_ink(color, .9 * gaussian_filter(border, 7) + .5 * gaussian_filter(border, 2), PURPLE)
    faded = np.clip(1 + .22 * noise(DRAWN, (90, 130), 3, seed + 9), .5, 1.2)
    lettering = gaussian_filter(np.asarray(sheet.ink, np.float32) / 255, .7)
    coast = np.exp(-(np.abs(deep) / (4.6 + 1.0 * np.clip(wash, -2, 2))) ** 4)
    clear = 1 - np.clip(2.2 * gaussian_filter(lettering, 4), 0, .85)
    shore = .95 * gaussian_filter(hachures(deep, seed) * (deep > 0), .6)
    ink = np.maximum.reduce([lettering * 1.3, coast * clear, shore * clear, .9 * gaussian_filter(sheet.lines("rivers", 5), .8)])
    lay_ink(color, ink * faded, INK)
    return pressed(color, height - 1.0 * ink, wash)


def isles(stem):
    """The mapmaker's third map: the isles of the source's page `stem` with their coasts inked and hachured anew."""
    gray = np.asarray(source_image(stem).convert("L"), np.float32).copy()
    long, tall = gray.shape[1] / 128, gray.shape[0] / 64
    name, clean = (tuple(slice(int(a * s), int(b * s)) for (a, b), s in ((rows, tall), (across, long))) for rows, across in (((5, 17), (62, 86)), ((5, 17), (90, 114))))
    gray[name] = gray[clean]
    dark = cv2.resize(gaussian_filter(gray, .8 * tall), DRAWN[::-1], interpolation=cv2.INTER_CUBIC)
    land = gaussian_filter((dark < .68 * np.median(dark)).astype(np.float32), 13) + .24 * noise(DRAWN, (44, 64), 4, 71, .7) > .5
    _, label, sizes, _ = cv2.connectedComponentsWithStats(land.astype(np.uint8))
    land = binary_fill_holes(land & (sizes[label, cv2.CC_STAT_AREA] > 9000))
    deep = distance_transform_edt(land) - distance_transform_edt(~land)
    (color, height), wash = paper(DRAWN, 61, (.82, .62, .36)), noise(DRAWN, (12, 18), 4, 66)
    color = color * (1 - step(-2, 2, deep)[..., None] * (np.array((.34, .37, .38)) * (1 + .2 * wash[..., None])))
    sheet = Chart((0, 0, 128, 88))
    for words, spot, size, turn in ISLES:
        sheet.letters(words, ImageFont.truetype("palab.ttf", size), spot, turn)
    lettering = gaussian_filter(np.asarray(sheet.ink, np.float32) / 255, .7)
    clear = 1 - np.clip(2.2 * gaussian_filter(lettering, 4), 0, .85)
    coast = np.exp(-(np.abs(deep) / (5.4 + 1.2 * np.clip(wash, -2, 2))) ** 4)
    ink = np.maximum.reduce([1.3 * lettering, coast * clear, .95 * gaussian_filter(hachures(deep, 61) * (deep > 0), .6) * clear])
    lay_ink(color, ink * np.clip(1 + .22 * noise(DRAWN, (90, 130), 3, 70), .5, 1.2), INK)
    return pressed(color, height - 1.0 * ink, wash)


def pressed(color, height, wash):
    """The finished page: darkened toward its handled edges, its rows pressed into the texture's."""
    y, x = (np.minimum(np.linspace(0, 1, n), np.linspace(1, 0, n)) * n for n in DRAWN)
    edge = np.minimum(y[:, None], x[None]) / DRAWN[1]
    color = color * (1 - .34 * np.exp(-edge / .018) * (1 + .4 * wash))[..., None]
    size = (DRAWN[1], ROWS)
    planes = [np.asarray(Image.fromarray(plane.astype(np.float32)).resize(size, Image.LANCZOS)) for plane in (*np.moveaxis(color, -1, 0), height)]
    return Skin(np.clip(np.dstack(planes[:3]), 0, 1), planes[3], np.full(size[::-1], .08, np.float32))
