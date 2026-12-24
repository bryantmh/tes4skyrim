"""The carried books', letters', maps' and signs' pages: the source's own words set again and its drawings traced.

`texts.json` holds the words as the source prints them. The rune book's smallest lines are only partly legible there;
its gaps are filled in the same voice.
"""
from functools import partial
import json
from pathlib import Path

import numpy as np
from PIL import Image
from scipy.ndimage import gaussian_filter

from joinery import material
from overhaul_build import source_image
from papers.charts import INK
from skins import Skin, noise, step
from tomes.sheet import LEATHER, PAGE, Sheet
from weapons.pages import cast_gold, pitted

TEXTS = json.loads(Path(__file__).with_name("texts.json").read_text(encoding="utf-8"))
#: Where each rune stands in the rune book (left, top, right, bottom), and the first line beside it.
RUNES = {"364_2": (((22, 20, 34, 37), 22), ((23, 56, 34, 72), 58), ((22, 80, 34, 92), 82), ((22, 105, 36, 125), 106), ((24, 157, 35, 172), 158.5), ((24, 180, 36, 196), 182)),
         "364_3": (((14, 19, 27, 36), 21), ((14, 51, 27, 70), 53), ((14, 141, 28, 154), 143.5), ((14, 166, 28, 184), 168))}


def letter():
    """Tobias's letter to Cyrus."""
    sheet = Sheet("361_2")
    for number, words in enumerate(TEXTS["letter"][:12]):
        sheet.line(words.strip(), 37 if not number else 21 + 4 * words.startswith(" "), 25 + 15.4 * number, 13.2, "MTCORSVA.TTF")
    sheet.line("Tobias", 83, 216, 14.5, "MTCORSVA.TTF", "mm")
    k = sheet.scale
    sheet.draw().line([(68 * k, 227 * k), (84 * k, 225 * k), (103 * k, 223 * k)], fill=235, width=5)
    for x, y, r in ((138, 54, 2.6), (137, 61, 1.3), (143, 51, .8)):
        sheet.draw().ellipse([(x - r) * k, (y - r) * k, (x + r) * k, (y + r) * k], fill=230)
    return sheet.printed(1, (.80, .64, .42))


def runes(stem, key, number, right):
    """A page of the book of dwarven lore: runes down its side, and what each is said to mean."""
    sheet = Sheet(stem, 1)
    left = 31 if right else 39
    for (box, top), text in zip(RUNES[stem], TEXTS[key]):
        sheet.trace(box, .25, .5)
        sheet.column(text, left, left + 121, top, 6.0, 5.65, "OLDENGL.TTF", even=False)
    sheet.line(number, 162 if right else 14, 224, 9, "OLDENGL.TTF", "mm")
    return sheet.printed(11 + right, (.82, .72, .50), 0 if right else 1)


def flask_story():
    """Elven Artifacts, left: the finding of the Flask, a drawing of it, and the ruin by the sea."""
    sheet, (first, beside, after, last) = Sheet("365_2", 1), TEXTS["elven_left"]
    end = sheet.column(first, 27, 172, 26, 8.1, 7.36, "GARABD.TTF")
    sheet.column(beside, 86, 173, end, 8.1, 7.36, "GARABD.TTF")
    sheet.trace((29, 61, 80, 106), .10, .30)
    sheet.column(after, 27, 172, 113.5, 8.1, 7.36, "GARABD.TTF")
    sheet.trace((29, 145, 172, 194), .10, .30)
    sheet.column(last, 27, 175, 200, 8.1, 7.36, "GARABD.TTF")
    boxed(sheet, (28, 60, 82, 108), (28, 144, 173, 195))
    return sheet.printed(21, (.76, .64, .50), 1)


def flask_lost():
    """Elven Artifacts, right: the shipwreck, and the Lagan Text's symbols."""
    sheet, (first, last) = Sheet("365_3", 1), TEXTS["elven_right"]
    sheet.column(first, 27, 176, 25, 8.0, 7.3, "GARABD.TTF")
    sheet.trace((28, 112, 175, 155), .10, .30)
    boxed(sheet, (27, 111, 176, 156))
    sheet.column(last, 27, 178, 162, 8.0, 7.3, "GARABD.TTF")
    return sheet.printed(22, (.76, .64, .50), 0)


def boxed(sheet, *boxes):
    """Thin ruled frames round plates."""
    for box in boxes:
        sheet.draw().rectangle([v * sheet.scale for v in box], outline=170, width=2)


def hunding():
    """Redguards, left: Frandar Hunding at rest after battle, and the start of his life."""
    sheet = Sheet("367_2", 1)
    sheet.trace((29, 15, 184, 125), .12, .34, least=5)
    boxed(sheet, (27, 13, 187, 127))
    sheet.line("Fig 15  Hunding  (p17)", 104, 137, 9.5, anchor="mm")
    sheet.column(TEXTS["hunding"], 20, 190, 149, 9.3, 10.3)
    sheet.line("18", 104, 247, 8, anchor="mm")
    return sheet.printed(31, (.79, .67, .54), 1)


def leki():
    """Redguards, right: Leki with the Spirit Sword."""
    sheet = Sheet("367_3", 1)
    sheet.trace((19, 15, 190, 221), .12, .34, least=5)
    boxed(sheet, (17, 13, 193, 223))
    sheet.line("Fig 16  Leki, saint of the Spirit Sword  (p21)", 104, 235, 9, anchor="mm")
    sheet.line("19", 104, 247, 8, anchor="mm")
    return sheet.printed(32, (.79, .67, .54), 0)


def aloe():
    """Flora of Hammerfell, left: the aloe."""
    sheet = Sheet("366_2", 1)
    sheet.line("Herbs", 14, 13, 8.5, "segoepr.ttf")
    sheet.line("Aloe", 66, 14, 13, "segoepr.ttf")
    sheet.trace((28, 23, 120, 122), .20, .44, least=2)
    sheet.column(TEXTS["aloe"], 16, 184, 133, 8.4, 11.8, "segoepr.ttf", even=False)
    sheet.line("46", 98, 247, 8, "segoepr.ttf", "mm")
    return sheet.printed(41, (.84, .74, .50), 1, tint=.8, plates=[(28, 23, 120, 122)])


def herbs():
    """Flora of Hammerfell, right: angelica and basil."""
    sheet, (first, last) = Sheet("366_3", 1), TEXTS["basil"]
    sheet.line("Angelica", 44, 15, 13, "segoepr.ttf")
    sheet.trace((58, 8, 172, 78), .26, .52, without=[(40, 0, 100, 22)], least=2)
    end = sheet.column(TEXTS["angelica"], 14, 184, 90, 7.8, 10.8, "segoepr.ttf", even=False)
    sheet.line("Basil", 20, end + 7, 13, "segoepr.ttf")
    end = sheet.column(first, 80, 186, end + 5, 7.8, 10.8, "segoepr.ttf", even=False)
    sheet.trace((16, 152, 76, 224), .26, .52, least=2)
    sheet.column(last, 80, 186, end, 7.8, 10.8, "segoepr.ttf", even=False)
    sheet.line("47", 98, 249, 8, "segoepr.ttf", "mm")
    return sheet.printed(42, (.84, .74, .50), 0, tint=.8, plates=[(100, 8, 172, 78), (60, 22, 172, 78), (16, 152, 76, 224)])


def starred(sheet, seed, gutter, *plates):
    """A page of the Firmament: each star plate is the night the source paints, its figures' lines and stars light on it."""
    turns, sheet.turns = sheet.turns, 0
    skin = sheet.printed(seed, (.78, .70, .56), gutter)
    sheet.turns = turns
    for left, top, right, bottom in plates:
        gray = Image.fromarray(sheet.pixels).convert("L").crop((left, top, right, bottom))
        rows, columns = (slice(int(a / full * PAGE), int(b / full * PAGE)) for a, b, full in ((top, bottom, sheet.tall), (left, right, sheet.wide)))
        size = (columns.stop - columns.start, rows.stop - rows.start)
        glow = np.asarray(gray.resize(size, Image.BICUBIC), float)
        dark, bright = np.percentile(glow, 45), np.percentile(glow, 99.7)
        line = step(dark + .16 * (bright - dark), dark + .50 * (bright - dark), glow)[..., None]
        star = step(.62 * bright, .92 * bright, glow)[..., None]
        night = np.array((.028, .045, .16)) * (1 + .15 * noise(size[::-1], (6, 6), 4, 9))[..., None]
        skin.color[rows, columns] = (night * (1 - line) + np.array((.34, .42, .72)) * line) * (1 - star) + np.array((.93, .92, .84)) * star
    return sheet.laid_back(skin.color, skin.height, skin.gloss)


def warrior():
    """Ffoulkes' Firmament, left: the Warrior."""
    sheet = Sheet("379_14", 1)
    boxed(sheet, (32, 20, 172, 146))
    sheet.line("Active from Sun's Height to Hearth Fire", 102, 156, 8.6, "GARABD.TTF", "mm")
    sheet.column(TEXTS["warrior"], 18, 190, 171, 10.2, 12)
    sheet.line("54", 102, 238, 8, anchor="mm")
    return starred(sheet, 51, 1, (34, 22, 170, 144))


def serpent():
    """Ffoulkes' Firmament, right: the Lord, the Lady and the Steed, and where to look for the Serpent."""
    sheet, (first, last) = Sheet("379_15", 1), TEXTS["serpent"]
    sheet.column(first, 18, 192, 24, 9.7, 11.2)
    sheet.column(last, 18, 192, 181, 10.2, 12)
    sheet.line("55", 102, 238, 8, anchor="mm")
    return starred(sheet, 52, 0, (23, 89, 78, 169), (81, 89, 134, 169), (137, 89, 190, 169))


def daedric():
    """The locked book, left: Daedric letters under the seal of its owner, traced as they are written."""
    sheet = Sheet("377_0", 1)
    sheet.trace((12, 24, 196, 232), .20, .44)
    return sheet.printed(61, (.76, .68, .58), 1, burnt=.8)


def verse():
    """The locked book, right: a rune, the verse of the jacinth and the snow, and a word in Daedric."""
    sheet = Sheet("377_1", 1)
    sheet.trace((30, 22, 180, 76), .20, .44)
    for number, words in enumerate(TEXTS["verse"]):
        sheet.line(words, 18 + 14 * (number % 2), 97 + 20 * number, 11.8, "OLDENGL.TTF")
    sheet.trace((40, 184, 170, 208), .20, .44)
    return sheet.printed(62, (.76, .68, .58), 0, burnt=.8)


def journal(stem, seed, gutter):
    """Iszara's own hand, traced from her journal's page, line for line."""
    sheet = Sheet(stem, 1)
    sheet.trace(None, .20, .46)
    return sheet.printed(seed, (.82, .75, .60), gutter)


def scrap(stem, seed, box, mark=False):
    """A torn piece of the map to the Flask: charcoal strokes on scorched hide, a red R over one of them."""
    sheet = Sheet(stem)
    sheet.trace(box, .12, .34, "red" if mark else "ink", least=4)
    return sheet.printed(seed, (.80, .64, .38), burnt=.95, inks={"red": (.46, .07, .035), "ink": (.22, .11, .06)})


def maikos_map():
    """Maiko's map to the Flask: cliffs, trees and the sea in color, the compass, and its names."""
    sheet = Sheet("370_1", 1)
    start, tree = (150, 128, 200, 162), (40, 154, 98, 166)
    sheet.trace(None, .10, .26, without=(start, tree))
    sheet.line("START", 175, 138, 13, "GOUDOSB.TTF", "mm", "red")
    sheet.line("(LEKI)", 175, 151, 13, "GOUDOSB.TTF", "mm", "red")
    sheet.line("LONG TREE", 69, 161, 9, "GOUDOS.TTF", "mm", "red")
    return sheet.printed(71, (.80, .67, .43), tint=.85, inks={"red": (.40, .12, .06), "ink": (.33, .15, .08)})


#: The names on the island map as (words, x, y, size, angle, font); a wide-set name is given letter by letter.
NAMES = (("STROS M'KAI", 316, 172, 17.5, 0, "GOUDOSB.TTF"), ("KINGDOM OF HAMMERFELL", 316, 185, 8.0, 0, "GOUDOS.TTF"), ("Maiko N'Etrat, Cartographer, CE 853", 326, 224, 5.8, 0, "GARA.TTF"),
         ("Hunding Bay", 237, 147.5, 7.4, 0, "GARAIT.TTF"), ("Saintsport", 262, 198.5, 5.8, 0, "GARAIT.TTF"), ("Isle of N'Gasta", 90, 47, 7.0, 6, "GARAIT.TTF"),
         *((c, 38 + 14.2 * i, 139 + 2.2 * i - .10 * i * i, 11, -7, "GOUDOSI.TTF") for i, c in enumerate("ABECEAN")), *((c, 55 + 15 * i, 171 + 2.2 * i, 11, -8, "GOUDOSI.TTF") for i, c in enumerate("SEA")),
         *((c, 125 + 4.4 * i, 80 + 4.7 * i, 7.5, -46, "GOUDOSB.TTF") for i, c in enumerate("THE SPINE") if c != " "))
#: What the names cover on the source's map.
WORDS = ((258, 155, 374, 192), (270, 217, 380, 230), (210, 140, 262, 154), (250, 193, 272, 204), (62, 38, 114, 52), (32, 132, 128, 162), (48, 160, 92, 184), (88, 160, 138, 230), (120, 72, 164, 124))


def island(half):
    """One half of the chart of Stros M'Kai: coasts, towns and hills traced, its names, compass and scaled border drawn anew."""
    both = Image.fromarray(np.hstack([np.asarray(source_image(stem).rotate(90, expand=True)) for stem in ("391_8", "391_9")]))
    sheet, middle = Sheet("", 0, both), PAGE // 2
    sheet.trace((18, 18, 383, 240), .10, .30, without=WORDS)
    for words, x, y, size, angle, font in NAMES:
        sheet.line(words, x, y, size, font, "mm", angle=angle)
    bordered(sheet)
    compass(sheet, 112.5, 205.0, 20)
    whole = sheet.printed(81, (.82, .66, .42), inks={"red": INK, "ink": (.25, .13, .06)})
    cut = np.s_[:, :middle] if not half else np.s_[:, middle:]
    return Skin(*(np.ascontiguousarray(np.rot90(np.repeat(part[cut], 2, 1), -1)) for part in (whole.color, whole.height, whole.gloss)))


def bordered(sheet):
    """A chart's border: a double line with alternate bars filled."""
    k, pen, (left, top, right, bottom) = sheet.scale, sheet.draw(), (14.5, 14.5, 385.5, 241.5)
    for inset in (0, 4):
        pen.rectangle([(left + inset) * k, (top + inset) * k, (right - inset) * k, (bottom - inset) * k], outline=255, width=2)
    for long, count, across in ((right - left, 24, True), (bottom - top, 15, False)):
        for i in range(0, count, 2):
            low, high = long * i / count, long * (i + 1) / count
            for side in (0, 1):
                edge = (bottom - 4 if side else top) if across else (right - 4 if side else left)
                box = (left + low, edge, left + high, edge + 4) if across else (edge, top + low, edge + 4, top + high)
                pen.rectangle([v * k for v in box], fill=235)


def compass(sheet, x, y, radius):
    """A compass rose of eight points in a ring, north marked above it."""
    k, pen = sheet.scale, sheet.draw()
    for r, wide in ((radius, 5), (radius * .94, 2), (radius * .30, 3)):
        pen.ellipse([(x - r) * k, (y - r) * k, (x + r) * k, (y + r) * k], outline=255, width=wide)
    for i in range(8):
        turn, long = i * np.pi / 4, radius * (.98 if i % 2 == 0 else .72)
        tip = (x + long * np.sin(turn), y - long * np.cos(turn))
        for side, fill in ((-1, 255), (1, 70)):
            waist = (x + .20 * radius * np.sin(turn + side * np.pi / 8), y - .20 * radius * np.cos(turn + side * np.pi / 8))
            pen.polygon([(a * k, b * k) for a, b in ((x, y), waist, tip)], fill=fill, outline=255)
    sheet.line("N", x, y - radius - 5.5, 9, "GOUDOSB.TTF", "mm")


def wanted():
    """The bill on Cyrus's head, his likeness traced from the source's woodcut."""
    sheet = Sheet("380_4", 1)
    sheet.line("WANTED", 24, 21, 37, "GOUDOS.TTF", mask="red", wide=152)
    sheet.trace((53, 36, 148, 155), .30, .52)
    sheet.line("FOR TREASON AND MURDER", 100, 167, 11.4, "GOUDOS.TTF", "mm")
    sheet.line("'CYRUS'", 100, 180, 10, "GOUDOS.TTF", "mm")
    for y, words in zip((192, 206, 214.5, 223, 231, 239.5), TEXTS["wanted"]):
        sheet.line(words, 100, y, 6.7, "GOUDOS.TTF", "mm")
    return sheet.printed(91, (.82, .66, .45), burnt=.35)


def plans():
    """Plans for the palace's extension: the tower's lift and the control room, their lettering drawn anew."""
    sheet = Sheet("380_12")
    names = (("PALACE EXTENSION", 88, 12, 11.5), ("LEVITATION DEVICE", 67, 28.5, 9), ("OBSERVATION TOWER", 73, 40.5, 9), ("THRONE", 32, 54, 8), ("ROOM", 32, 64.5, 8), ("SCALE 100:1", 32, 73, 5.2), ("ALL UNITS", 32, 82, 5.2),
             ("IMPERIAL", 32, 89, 5.2), ("MEASURE", 32, 96, 5.2), ("Dirigible Lift", 139, 57, 9.5), ("Control Room", 139, 69, 9.5))
    sheet.trace(None, .20, .42, without=((9, 6, 169, 18), (9, 23, 136, 47), (10, 49, 54, 101), (99, 50, 181, 75)))
    for words, x, y, size in names:
        sheet.line(words, x, y, size, "GOUDOSB.TTF", "mm")
    return sheet.printed(92, (.80, .66, .42), tint=.25)


def note(key, seed, ring=None):
    """A sheet of the observatory's notes in a quick hand, its figure drawn below; `ring` is where a cup stood on it."""
    sheet, words = Sheet(None, image=Image.new("RGB", (190, 256), (225, 210, 180))), TEXTS[key]
    for number, text in enumerate(words["lines"]):
        sheet.line(text, 14 + (number * 7) % 3, 22 + 13.4 * number, 11.6, "MTCORSVA.TTF")
    k, pen = sheet.scale, sheet.draw()
    stars = [(x * k, y * k) for x, y in words["stars"]]
    for first, last in words["joined"]:
        pen.line([stars[first], stars[last]], fill=150, width=3)
    for number, (x, y) in enumerate(stars):
        reach = np.where(np.arange(8) % 2, .5, 1.25) * (2.4 if number % 3 else 3.6) * k
        pen.polygon([(x + r * np.cos(turn), y + r * np.sin(turn)) for r, turn in zip(reach, np.arange(8) * np.pi / 4)], fill=240)
    skin = sheet.printed(seed, (.82, .74, .58), burnt=.12)
    if ring:
        y, x = np.mgrid[:PAGE, :PAGE] / PAGE
        away = np.hypot((x - ring[0]) * .74, y - ring[1]) + .0022 * noise((PAGE, PAGE), (12, 12), 4, seed + 5)
        stain = np.exp(-((away - .125) / .0075) ** 2) * np.clip(.75 + .4 * noise((PAGE, PAGE), (5, 5), 3, seed + 6), .2, 1) + .16 * (away < .125)
        skin.color[:] = skin.color * (1 - stain[..., None] * np.array((.62, .78, .86)))
    return skin


def souls(key, title, number, seed, gutter):
    """N'Gasta's book of soul gems, one page: a heading in red over a large, black hand."""
    sheet = Sheet(None, image=Image.new("RGB", (150, 256), (232, 214, 158)))
    sheet.line(title, 75, 24, 17, GOTHIC, "mm", "red")
    sheet.column(TEXTS[key], 14, 137, 52, 14.5, 18.4, "MTCORSVA.TTF", even=False)
    sheet.line(number, 75, 243, 10, "MTCORSVA.TTF", "mm")
    return sheet.printed(seed, (.80, .70, .46), gutter, burnt=.25)


def keep_out():
    """Richton's order that closes an area, stamped with the Empire's dragon."""
    sheet = Sheet("380_2")
    sheet.line("KEEP OUT", 29, 34, 38, "GOUDOSB.TTF", mask="red", wide=198)
    for words, x, y, size in (("Until Further Notice & by Order of", 124, 68, 11.5), ("The Provisional Governor of Stros M'Kai", 127, 80, 11.5), ("Lord Admiral Richton", 118, 92, 11.5),
                              ("NO ONE", 117, 111, 13), ("MAY ENTER", 118, 128, 13), ("THIS AREA", 118, 144.5, 13)):
        sheet.line(words, x, y, size, "GOUDOSB.TTF", "mm")
    sheet.trace((169, 86, 203, 184), .16, .38, "red")
    return sheet.printed(93, (.80, .66, .47), burnt=.30)


def plaque():
    """The Imperial Archaeological Society's bronze plate: its words cut deep and gone dark, the plate dull and stained."""
    sheet = Sheet("380_0")
    for words, y, size, wide in (("NO TRESPASSING", 31, 27, 212), ("THIS SITE HAS BEEN CLAIMED BY", 62, 11, 174), ("THE IMPERIAL ARCHAEOLOGICAL SOCIETY", 78, 11, 228),
                                 ("AUTHORIZED", 109, 27, 164), ("PERSONNEL", 135, 27, 148), ("ONLY", 158, 27, 66), ("DWARVEN RECLAMATIONS ACT 2E 864", 187, 6.5, 132)):
        sheet.line(words, 128 - wide / 2, y, size, "GOUDOSB.TTF", wide=wide)
    skin, cut = pitted((.60, .39, .13), 94, 0, (PAGE, PAGE)), sheet.cover("ink")
    stain = step(.2, 1.5, noise((PAGE, PAGE), (5, 5), 5, 95))[..., None]
    color = skin.color * (1 - .4 * stain) + np.array((.16, .15, .07)) * .4 * stain
    return sheet.laid_back(color * (1 - .84 * cut[..., None]), .6 * skin.height - 9 * cut, skin.gloss * (1 - .6 * cut))


def board(stem, turns, tone, names, emblem=None, leaf=(.60, .42, .13), seed=1, shine=.5, bands=()):
    """A book's front or spine: `names` are (words, x, y, size, font), and `emblem` a box traced from the source."""
    sheet = Sheet(stem, turns)
    for words, x, y, size, font in names:
        sheet.line(words, x, y, size, font, "mm")
    if emblem and shine < .5:
        sheet.trace(emblem, .22, .5)
    elif emblem:
        sheet.pixels = 255 - sheet.pixels
        sheet.trace(emblem, .10, .24)
    return sheet.tooled(seed, tone, leaf, shine=shine, bands=bands)


def grown(share):
    """A 0 to 1 share of the source's pixels, smoothly enlarged to the finished page."""
    return np.asarray(Image.fromarray((np.clip(share, 0, 1) * 255).astype(np.uint8)).resize((PAGE, PAGE), Image.BICUBIC), float) / 255


def filigree(stem, jewels=True):
    """Iszara's journal: gold tendrils over rust-red leather, its rosebuds red stones, all where the source draws them."""
    pixels = np.asarray(source_image(stem)).astype(float)
    red, green, _ = np.moveaxis(pixels, -1, 0)
    metal = step(.36, .62, grown((green / np.maximum(red, 40) - .45) * 1.8) + .02 * noise((PAGE, PAGE), (60, 60), 2, 3))
    jewel = jewels * step(.45, .6, grown(gaussian_filter(1.0 * ((red > 150) & (green < 75)), 1.6) * 1.5))
    gold, hide, shade = cast_gold(PAGE), material(LEATHER, (112, 44, 20), 7, PAGE, .3), grown(pixels.mean(-1) / 255)
    color = hide.color * (1 - metal[..., None]) + gold.color * ((.62 + .55 * shade) * metal)[..., None]
    color = color * (1 - jewel[..., None]) + np.array((.50, .02, .02)) * jewel[..., None]
    height = hide.height * (1 - metal) + (gold.height + 8) * metal + 5 * jewel
    return Skin(np.clip(color, 0, 1), height, np.maximum(hide.gloss * (1 - metal) + gold.gloss * metal, .95 * jewel))


def leaves(size=512):
    """The cut edges of a book's leaves, lying along the texture."""
    lines, thumbed = noise((size, size), (150, 2), 2, 5, .6), noise((size, size), (4, 4), 4, 6)
    return Skin(np.clip(np.array((.70, .60, .42)) * (1 + .20 * lines + .10 * thumbed)[..., None], 0, 1), 2.0 * lines, np.full((size, size), .08))


def bare(seed, tone, burnt):
    """The back of a sheet, with nothing on it."""
    return Sheet("361_2").printed(seed, tone, burnt=burnt)


RUST, WINE, BLUE, SLATE, NIGHT, TAN, ORANGE = (.25, .065, .03), (.16, .025, .03), (.045, .075, .16), (.12, .16, .23), (.075, .060, .040), (.23, .10, .035), (.42, .16, .05)
OLD, GOTHIC, SCRIPT, COPPER = "GOUDOSB.TTF", "OLDENGL.TTF", "GARAIT.TTF", (.62, .33, .12)
HIDES = {"rust_hide": RUST, "wine_hide": WINE, "blue_hide": BLUE, "slate_hide": SLATE, "night_hide": NIGHT, "tan_hide": TAN, "orange_hide": ORANGE}
BOARDS = {
    "lore_front": partial(board, "364_0", 1, RUST, (("Fodoric's", 92, 56, 15, GOTHIC), ("Book", 92, 86, 21, GOTHIC), ("of", 92, 101, 10, GOTHIC), ("Dwarven Lore", 92, 120, 21, GOTHIC)), seed=1),
    "lore_spine": partial(board, "364_6", 1, RUST, (("Dwarven", 44, 22, 13, GOTHIC), ("Lore", 44, 36, 13, GOTHIC), ("Karin", 44, 184, 12, GOTHIC), ("Fodoric", 44, 198, 12, GOTHIC)), seed=2),
    "elven_front": partial(board, "365_0", 1, WINE, (("ELVEN", 98, 54, 22, OLD), ("ARTIFACTS", 98, 80, 22, OLD)), leaf=COPPER, seed=3),
    "elven_spine": partial(board, "365_6", 1, WINE, (("ELVEN", 32, 47, 9, OLD), ("ARTIFACTS", 32, 57, 9, OLD), ("Vol. VIII", 32, 164, 10, OLD), ("1E - 2E", 32, 188, 9, OLD)), leaf=COPPER, seed=4, bands=(.10, .50, .90)),
    "red_front": partial(board, "367_0", 1, SLATE, (("REDGUARDS", 100, 42, 21, OLD), ("THEIR HEROES & HISTORY", 100, 62, 10.5, OLD)), leaf=(.52, .13, .07), seed=5),
    "red_spine": partial(board, "367_6", 0, SLATE, (("REDGUARDS", 103, 22, 20, OLD),), leaf=(.52, .13, .07), seed=6),
    "flora_front": partial(board, "366_0", 1, BLUE, (("FLORA", 88, 52, 16, SCRIPT), ("of", 88, 84, 15, SCRIPT), ("HAMMERFELL", 88, 115, 17.5, SCRIPT)), (60, 146, 112, 196), seed=7),
    "flora_spine": partial(board, "366_6", 0, BLUE, (("FLORA of HAMMERFELL", 126, 34, 14.5, SCRIPT),), seed=8),
    "stars_front": partial(board, "379_17", 1, NIGHT, (("FFOULKES'", 92, 58, 19, "GOUDOS.TTF"), ("FIRMAMENT", 92, 84, 24, "GOUDOS.TTF")), (82, 134, 104, 158), seed=9),
    "stars_spine": partial(board, "379_18", 0, NIGHT, (("FFOULKES' FIRMAMENT", 122, 25, 13.5, "GOUDOS.TTF"),), (12, 14, 38, 38), seed=10),
    "verse_front": partial(board, "377_3", 1, TAN, (), (54, 38, 140, 134), leaf=(.045, .022, .012), seed=11, shine=.2),
    "verse_spine": partial(board, "377_6", 0, TAN, (), (28, 8, 66, 40), leaf=(.045, .022, .012), seed=12, shine=.2)}
SKINS = {
    "souls_left": partial(souls, "souls_left", "Of Gems", "31", 91, 1), "souls_right": partial(souls, "souls_right", "Of Names", "32", 92, 0),
    "letter": letter, "lore_left": partial(runes, "364_2", "lore_left", "64", 0), "lore_right": partial(runes, "364_3", "lore_right", "65", 1), "elven_left": flask_story, "elven_right": flask_lost,
    "red_left": hunding, "red_right": leki, "flora_left": aloe, "flora_right": herbs, "stars_left": warrior, "stars_right": serpent, "verse_left": daedric, "verse_right": verse,
    "hand_left": partial(journal, "368_9", 63, 1), "hand_right": partial(journal, "368_10", 64, 0), "scrap_long": partial(scrap, "370_4", 72, (6, 40, 200, 174)), "scrap_back": partial(scrap, "370_5", 73, (140, 14, 236, 104)), "scrap_mark": partial(scrap, "370_6", 74, (44, 24, 206, 176), mark=True),
    "scrap_joto": partial(scrap, "370_3", 75, (134, 88, 226, 166)), "maiko": maikos_map, "island_west": partial(island, 0), "island_east": partial(island, 1), "wanted": wanted, "plans": plans, "note_ring": partial(note, "note_ring", 98, (.74, .30)), "note_stars": partial(note, "note_stars", 99), "keep_out": keep_out, "plaque": plaque, **BOARDS,
    **{name: partial(material, LEATHER, tuple(255 * c for c in tone), 20 + len(name), PAGE, .35) for name, tone in HIDES.items()},
    "rose": partial(filigree, "368_2"), "rose_clasped": partial(filigree, "368_1"), "vines": partial(filigree, "368_0", False), "rose_spine": partial(filigree, "368_3", False), "gold": cast_gold, "leaves": leaves,
    "blank": partial(bare, 96, (.79, .66, .45), 0), "scorched": partial(bare, 97, (.76, .60, .36), .95), "bronze": partial(pitted, (.50, .32, .11), 98, 0, (512, 512))}
