"""The written pages of two open books: a herbal open at Dragon's Tongue, and a spell book.

What the herbal says is what "Special Flora of Tamriel" tells of the plant: the source's page has a D and a red plant.
"""
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from scipy.ndimage import gaussian_filter

from papers.charts import INK, lay_ink, paper
from skins import Skin, noise

PAGE = 1024
RUST, GOLD = np.array((.36, .10, .05)), np.array((.62, .40, .10))


def lines_of(text, face, widths):
    """`text` broken into (line, whether it runs full), line k no longer than `widths`(k); a paragraph ends at each newline."""
    out = []
    for paragraph in text.split("\n"):
        line = ""
        for word in paragraph.split():
            longer = f"{line} {word}".strip()
            if face.getlength(longer) > widths(len(out)):
                out.append((line, True))
                line = word
            else:
                line = longer
        out.append((line, False))
    return out


def column(ink, text, box, size, initial=False):
    """Text set in a column over `box` (left, top, right), even at the right where the words allow it, stepping round an initial if there is one."""
    left, top, right = box
    face, leading = ImageFont.truetype("GARA.TTF", size), int(size * 1.12)
    held = 3 if initial else 0
    indent = held * leading * .92 + 12
    draw = ImageDraw.Draw(ink)
    for number, (line, full) in enumerate(lines_of(text, face, lambda k: right - left - (indent if k < held else 0))):
        x, words = left + (indent if number < held else 0), line.split()
        space = face.getlength(" ")
        spare = (right - x - sum(face.getlength(w) for w in words)) / max(len(words) - 1, 1)
        space = spare if full and spare < 1.9 * space else space
        for word in words:
            draw.text((x, top + number * leading), word, font=face, fill=255)
            x += face.getlength(word) + space


def framed(rust, ink, letter, corner, side):
    """An illuminated initial: a square frame in rust with the letter inside in ink."""
    x, y = corner
    draw = ImageDraw.Draw(rust)
    draw.rectangle((x, y, x + side, y + side), outline=255, width=6)
    draw.rectangle((x + 12, y + 12, x + side - 12, y + side - 12), outline=200, width=2)
    for k in range(5):
        at = 22 + (side - 44) * k / 4
        for a, b in ((at, 17), (at, side - 17), (17, at), (side - 17, at)):
            draw.ellipse((x + a - 3, y + b - 3, x + a + 3, y + b + 3), fill=220)
    ImageDraw.Draw(ink).text((x + side / 2, y + side / 2), letter, font=ImageFont.truetype("OLDENGL.TTF", int(side * .74)), fill=255, anchor="mm")


def fleuron(rust, ink, middle):
    """The little ornament that closes a page: three leaves between two dots."""
    x, y = middle
    draw = ImageDraw.Draw(ink)
    for turn, long in ((0, 26), (62, 34), (-62, 34)):
        a = np.radians(turn)
        tip = (x + long * 1.3 * np.sin(a), y - long * np.cos(a))
        side = (8 * np.cos(a), 8 * np.sin(a))
        half = ((x + tip[0]) / 2, (y + tip[1]) / 2)
        draw.polygon([(x, y), (half[0] + side[0], half[1] + side[1]), tip, (half[0] - side[0], half[1] - side[1])], fill=225)
    for way in (-1, 1):
        draw.arc((x + min(0, way * 70), y - 12, x + max(0, way * 70), y + 16), 0, 180, fill=220, width=4)
        ImageDraw.Draw(rust).ellipse((x + way * 82 - 6, y - 8, x + way * 82 + 6, y + 4), fill=255)


def printed(ink, rust, seed, gutter, gold=None):
    """A page from its two ink masks, and one of `gold` if there is one, shaded toward the `gutter` (a share across)."""
    shape = ink.size[::-1]
    color, height = paper(shape, seed, (.77, .66, .47))
    fade = np.clip(.86 + .16 * noise(shape, (60, 60), 4, seed + 7), .45, 1)
    across = np.linspace(0, 1, shape[1])[None]
    color = color * (1 - .42 * np.exp(-np.abs(across - gutter) / .045))[..., None]
    for mask, tone in ((gold, GOLD), (rust, RUST), (ink, INK)):
        if mask is not None:
            lay_ink(color, gaussian_filter(np.asarray(mask, np.float32) / 255, .7) * fade, tone)
    return Skin(np.clip(color, 0, 1), height, np.full(shape, .08, np.float32))


def blank():
    """The two empty ink masks of a page."""
    return Image.new("L", (PAGE, PAGE)), Image.new("L", (PAGE, PAGE))


def herbal():
    """The herbal's left page."""
    ink, rust = blank()
    framed(rust, ink, "D", (70, 70), 176)
    column(ink, "ragon's Tongue is the common name of a fernlike herb of Black Marsh. It grows thickest about the Ultherus Swamp, "
           "where fronds of fire red close over a golden flower. From these it has its name.\n"
           "Fair as it is, it is a deadly poison. Let no one touch it with a bare hand.", (70, 74, 885), 62, True)
    fleuron(rust, ink, (490, 960))
    return printed(ink, rust, 31, 1.0)


def arc(foot, tip, bow, count=40):
    """Places along a stem from `foot` to `tip`, bowed sideways by `bow` of its length."""
    foot, tip, t = np.array(foot, float), np.array(tip, float), np.linspace(0, 1, count)[:, None]
    side = np.array((-(tip - foot)[1], (tip - foot)[0])) * bow
    return foot + (tip - foot) * t + side * 4 * t * (1 - t)


def frond(rust, ink, foot, tip, bow, wide):
    """A fire-red frond: a bowed stem with leaflets in pairs, longest a third of the way up."""
    path = arc(foot, tip, bow)
    ways = np.gradient(path, axis=0)
    ways /= np.linalg.norm(ways, axis=1)[:, None]
    red, line = ImageDraw.Draw(rust), ImageDraw.Draw(ink)
    for k in range(3, len(path)):
        share = k / (len(path) - 1)
        long = wide * min(share / .3, 1) * (1 - share) ** .6 + 5
        for side in (-1, 1):
            way = ways[k] * .8 + side * np.array((-ways[k][1], ways[k][0])) * .75
            end, across = path[k] + way * long, np.array((-way[1], way[0])) * (3 + .1 * long)
            leaf = [tuple(path[k]), tuple(path[k] + way * long * .45 + across), tuple(end), tuple(path[k] + way * long * .45 - across)]
            red.polygon(leaf, fill=205 if side > 0 else 150)
            line.line([*leaf, leaf[0]], fill=105, width=1)
    line.line([tuple(spot) for spot in path], fill=230, width=4, joint="curve")


def rooted(ink, crown):
    """The forked root under the plant's crown, its shaded side hatched."""
    draw, rng = ImageDraw.Draw(ink), np.random.default_rng(12)
    for reach, deep, bow, thick in ((-118, 96, .16, 11), (108, 104, -.18, 11), (-52, 142, .08, 12), (40, 150, -.10, 13), (-4, 118, .02, 9)):
        path = arc(crown, (crown[0] + reach, crown[1] + deep), bow, 24)
        for k, spot in enumerate(path):
            half = thick * (1 - k / len(path)) + 1.5
            draw.ellipse((*(spot - half), *(spot + half)), fill=235)
            draw.ellipse((*(spot - max(half - 3, 0) - (1, 1)), *(spot + max(half - 3, 0) - (1, 1))), fill=60)
            if k % 5 == 3:
                hair = spot + rng.uniform((-34, 10), (34, 34))
                draw.line([tuple(spot), tuple((spot + hair) / 2 + rng.uniform(-4, 4, 2)), tuple(hair)], fill=190, width=2)


def dragons_tongue():
    """The herbal's right page: the plant with its fronds of fire closed over a golden flower, down to the root."""
    ink, rust = blank()
    gold = Image.new("L", (PAGE, PAGE))
    column(ink, "The Argonians alone may handle the plant unharmed. They draw a sap from its roots, and by it endure long labor.\n"
           "The traveler is advised to admire it from the path.", (120, 74, 540), 60)
    fleuron(rust, ink, (510, 960))
    crown = (786, 742)
    rooted(ink, crown)
    for tip, bow, wide in (((588, 420), .20, 46), ((984, 400), -.20, 46), ((640, 250), .16, 52), ((930, 215), -.15, 52)):
        frond(rust, ink, crown, tip, bow, wide)
    draw, line = ImageDraw.Draw(gold), ImageDraw.Draw(ink)
    for turn in np.linspace(-70, 70, 9):
        a = np.radians(turn)
        petal = np.array([(0, 0), (-13, -52), (0, -92), (13, -52)]) @ np.array([(np.cos(a), np.sin(a)), (-np.sin(a), np.cos(a))]) + (786, 470)
        draw.polygon([tuple(spot) for spot in petal], fill=225)
        line.line([tuple(spot) for spot in (*petal, petal[0])], fill=170, width=2)
    line.line([(786, 470), (788, 610), crown], fill=225, width=7, joint="curve")
    for tip, bow, wide in (((700, 150), .13, 44), ((868, 110), -.12, 44), ((610, 575), .22, 38), ((968, 560), -.22, 38)):
        frond(rust, ink, crown, tip, bow, wide)
    return printed(ink, rust, 32, 0.0, gold)


def grimoire():
    """The spell book's two facing pages."""
    ink, rust = blank()
    framed(rust, ink, "I", (36, 34), 134)
    column(ink, "n the art of flame the first lesson is patience. Fire answers a calm mind and burns an anxious one.\n"
           "Draw the breath, name the fire, and hold it between the palms until it no longer trembles.\n"
           "Only then open the hands. A flame let go in haste goes where it pleases.", (36, 36, 425), 46, True)
    column(ink, "The apprentice will feel the warmth before the light. Do not look at it. Look past it, to the place where it must go.\n"
           "Never practice among books. Water is slow to carry, and paper is quick to burn.\n"
           "When the candle can be lit from across the room, and put out again, begin the second lesson.", (600, 36, 990), 46)
    for x in (230, 795):
        fleuron(rust, ink, (x, 975))
    return printed(ink, rust, 33, .5)
