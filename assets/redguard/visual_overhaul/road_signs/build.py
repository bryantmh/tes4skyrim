"""Build the road's signposts with their carved arrows, the alchemist's broken signpost and the city jail's stone name."""
from functools import lru_cache, partial
from pathlib import Path
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFont
from scipy.ndimage import distance_transform_edt, gaussian_filter, map_coordinates

SOURCE = Path(__file__).resolve().parent
sys.path[:0] = [str(SOURCE.parents[3]), str(SOURCE.parent), str(SOURCE)]

from joinery import Joiner, loft, material
from parts import sheet
from relief import Layer, box, carved, emboss
from remodel import Family, Look, Model, run
from scans import Stuff
from skins import Skin, noise, step

OAK = Stuff("Wood062", .7, relief=2.4, contrast=1.3, gloss=.14, hue=.25)
FINE, STONE = Stuff("Wood067", .9, relief=2.0, contrast=1.1, gloss=.2), Stuff("Granite001A", .5, relief=1.8, contrast=.9, gloss=.16, hue=.3)
IRON = Stuff("Metal023", .5, relief=1.6, contrast=.9, gloss=.45, hue=.3)
#: What each arrow says, and which way it points (-1 toward -x).
ARROWS = {"rdsign1a": ("Isle of N'Gasta", 1), "rdsign1b": ("Stros M'Kai", 1), "rdsign2b": ("Saintsport", -1), "rdsign2c": ("Stros M'Kai", -1)}
#: The part of the wall an arrow's page covers, in world units from its left end and top.
BOARD = (86.0, 21.5)


@lru_cache(None)
def inside(words, font, size, wide, tall, middle, stretch):
    """How deep each hundredth of a page `wide` by `tall` lies in `words`, `size` high about `middle`, spread `stretch` times."""
    fine = 16
    slip = Image.new("L", (int(wide * fine / stretch), tall * fine))
    ImageDraw.Draw(slip).text((middle[0] * fine / stretch, middle[1] * fine), words, font=ImageFont.truetype(font, int(size * fine)), fill=255, anchor="mm")
    on = np.asarray(slip.resize((wide * fine, tall * fine), Image.LANCZOS)) > 127
    return gaussian_filter((distance_transform_edt(on) - distance_transform_edt(~on)).astype(np.float32), 1.2) / fine


def lettered(words, font, size, wide, tall, middle, stretch=1.0):
    """Words as a shape of the carving tools."""
    def depth(x, y):
        """Distance inside the letters."""
        field = inside(words, font, size, wide, tall, middle, stretch)
        return map_coordinates(field, [np.ravel(y) * 16 - .5, np.ravel(x) * 16 - .5], order=1, mode="nearest").reshape(np.shape(x))
    return depth


def arrow_page(words, seed, size=2048):
    """An arrow board's face: gray oak, the words cut into it with a gouge and blackened, a crack along the grain."""
    skin, shape = material(OAK, (132, 100, 62), seed, size, .3), (size // 4, size)
    color, height = skin.color[:shape[0]].copy(), skin.height[:shape[0]].copy()
    y, x = (np.mgrid[:shape[0], :size] + .5) / size * BOARD[0]
    deep = lettered(words, "GOUDOSB.TTF", 10.5, 86, 22, (43, 8.2))(x, y)
    cut, burr = step(-.12, .12, deep), np.exp(-((deep + .25) / .22) ** 2)
    crack = np.exp(-((y - 12.6 - .5 * np.sin(x / 9) - .25 * noise(shape, (2, 20), 3, seed)) / .10) ** 2) * step(20, 44, x)
    color *= (1 - .86 * cut + .22 * burr - .7 * crack)[..., None]
    return Skin(np.clip(color, 0, 1), height - 9 * cut + 2 * burr - 7 * crack, np.full(shape, .1, np.float32))


def arrow(shell, way, skin):
    """A road arrow: one thick board, notched behind and pointed before, its edges weathered round, nailed to the post."""
    model, x = Joiner(seed=5, vary=.03), way * -1.0
    outline = np.array([(way * a + x * -2, z) for a, z in ((40, 2), (32, 10), (-40, 10), (-32, 2), (-40, -6), (32, -6))])
    outline[:, 0] += -2 * way - outline[:, 0].mean() + (-2 if way > 0 else 2) + (4 / 3) * way
    model.lay("oak", weathered, outline, bevel=.5)
    rows = model.rows["oak"][0]
    corners = rows.reshape(-1, 3, rows.shape[1])
    front = corners[:, :, 4].min(1) > .8
    face = corners[front].reshape(-1, rows.shape[1])
    face[:, 6], face[:, 7] = (outline[:, 0].max() - face[:, 0] + 2) / BOARD[0], (10 - face[:, 2]) / BOARD[1]
    model.rows["oak"][0] = corners[~front].reshape(-1, rows.shape[1])
    model.rows[skin] = [face]
    model.rivets("iron", [(-2 * way + a, 2.0, z) for a, z in ((-1.8, 7), (1.8, -3))], (0, 1, 0), .55)
    return model


def weathered(outline, seed, bevel):
    """A thick board on the (x, z) `outline`, its long edges wandering a little."""
    rng, ring = np.random.default_rng(seed), []
    for a, b in zip(outline, np.roll(outline, -1, 0)):
        count = max(int(np.linalg.norm(b - a) / 9), 1)
        for share in np.arange(count) / count:
            ring.append(a + (b - a) * share + (0 if share == 0 else rng.uniform(-.3, .3)) * np.array((0, 1)))
    ring = np.array(ring)
    small = ring.mean(0) + (ring - ring.mean(0)) * (1 - bevel / np.abs(ring - ring.mean(0)).max(0))
    return loft([np.column_stack([part[:, 0], np.full(len(part), y), part[:, 1]]) for part, y in ((small, -2), (ring, -2 + bevel), (ring, 2 - bevel), (small, 2))], seed, crease=35.0)


def post(shell):
    """The signpost: a pole hewn to six sides, checked by the weather, its top cut to shed the rain."""
    model, turn = Joiner(seed=6), np.radians(np.arange(12) * 30)
    rng, loops = np.random.default_rng(6), []
    way = np.column_stack([np.cos(turn), np.sin(turn)]) * np.where(np.arange(12) % 2, .93, 1.0)[:, None]
    for z, size in ((-59, 1.03), (-20, 1.01), (20, 1), (60, .98), (100, .97), (128, .95), (132, .84), (133.4, .5)):
        loops.append(np.column_stack([way * (7, 6.8) * size * (1 + rng.uniform(-.012, .012, (12, 1))) + rng.uniform(-.25, .25, 2), np.full(12, z)]))
    model.lay("oak", loft, loops, crease=24.0, tile=60.0)
    return model


def splintered(model, low, high, broken):
    """The alchemist's post, 16 across: a square timber whose `broken` end (1 above, -1 below) is torn into long splinters."""
    end, whole = (high, low) if broken > 0 else (low, high)
    neck, rng = end - broken * 14, np.random.default_rng(9)
    model.box("charred", (-8, -8, min(whole, neck)), (8, 8, max(whole, neck)), 2, bevel=.9, stations=3)
    edges = np.linspace(-7.7, 7.7, 5)
    for left, right in zip(edges, edges[1:]):
        for near, far in zip(edges, edges[1:]):
            tip = end + broken * rng.uniform(-9, 4)
            middle, half = np.array(((left + right) / 2, (near + far) / 2)), np.array((right - left, far - near)) / 2
            square = np.array(((-1, -1), (1, -1), (1, 1), (-1, 1))) * half
            lean = rng.uniform(-1.4, 1.4, 2)
            loops = [np.column_stack([middle + square * size + lean * share, np.full(4, neck - broken * 2 + (tip - neck + broken * 2) * share)])
                     for share, size in ((0, 1.02), (.45, .96), (.8, .6), (1, .10))]
            model.lay("splinter" if rng.uniform() < .6 else "charred", loft, loops[::broken], crease=30.0)


def shop_sign(shell):
    """The alchemist's sign: a framed oak box on the stump of its post, a flask of red painted on each sunk panel, iron nail heads."""
    model = Joiner(seed=8, vary=.08)
    model.box("mahogany", (-27, -5, -13), (27, 5, 41), 0, bevel=.2)
    for side in (-1, 1):
        for low, high in zip((-26, -8.6, 8.8), (-8.8, 8.6, 26)):
            model.box("dark", (low, min(side * 5, side * 6), -12), (high, max(side * 5, side * 6), 40), 2, bevel=.35, stations=1)
        model.lay("flask", flask, side)
    for x in (-29, 29):
        model.box("mahogany", (x - 3, -8, -18), (x + 3, 8, 46), 2, bevel=.9, stations=1)
    for z in (-15, 43):
        model.box("mahogany", (-25.9, -7.7, z - 3), (25.9, 7.7, z + 3), 0, bevel=.9, stations=1)
    for side in (-1, 1):
        model.rivets("iron", [(x, side * 8, z) for x in (-29, 29) for z in (-15, 43)], (0, side, 0), 1.5)
    splintered(model, -46, -17.8, -1)
    return model


def flask(side, seed):
    """The painted flask, a skin of paint on one panel."""
    up = np.array((0, .06, .2, .42, .62, .74, .82, .97, 1.0))
    half = np.array((2.5, 5.4, 7.6, 8.0, 5.6, 3.4, 2.7, 2.7, 3.6))
    z = -3 + 33 * up
    points = np.stack([np.column_stack([share * half, np.full(9, side * 6.12), z]) for share in np.linspace(-1, 1, 7)], 1)
    rows = sheet(points, np.dstack([1 - points[..., 2] / 60, points[..., 0] / 60 + .5]))
    return rows if rows[:, 4].mean() * side > 0 else sheet(points, np.dstack([1 - points[..., 2] / 60, points[..., 0] / 60 + .5]), True)


def sign_stump(shell):
    """The post the sign has broken off."""
    model = Joiner(seed=10)
    splintered(model, -102, 100, 1)
    return model


#: The jail's name on its page, 128 by 32: the raised field with its letters cut out.
NAME = lettered("CITY JAIL", "GOUDOSB.TTF", 20, 128, 32, (64, 16.2), 1.16)
LAYERS = (Layer(NAME, -2.0, STONE, (40, 32, 28), 10.0), Layer(box(4.4, 4.0, 123.6, 28.0), .9, STONE, (150, 116, 100), 6.0, 3.0))


def jail_name(shell):
    """The jail's name cut into a slab of reddish stone with a sunk margin."""
    model = Model()
    emboss(model, shell, "277_17", LAYERS, 1.6, limit=(3, 1.2, .8, .8))
    return model


def jail_page():
    """The jail's name stone."""
    return carved("277_17", STONE, LAYERS, (112, 84, 72), scale=16)


def paint(size=256):
    """The flask's old red paint, worn through to the wood."""
    skin = material(STONE, (104, 14, 10), 12, size, .3)
    worn = step(.7, 1.5, noise((size, size), (9, 5), 4, 13))[..., None]
    return Skin(skin.color * (1 - worn) + np.array((.17, .08, .05)) * worn, skin.height - 2 * worn[..., 0], skin.gloss)


SKINS = {name: partial(arrow_page, words, 20 + number) for number, (name, (words, _)) in enumerate(ARROWS.items())} | {
    "oak": partial(material, OAK, (126, 95, 58), 1), "charred": partial(material, OAK, (66, 55, 50), 2, 1024, .5), "splinter": partial(material, OAK, (116, 86, 58), 3, 512),
    "mahogany": partial(material, FINE, (98, 42, 26), 4), "dark": partial(material, FINE, (48, 24, 18), 5, 512, .4), "flask": paint, "iron": partial(material, IRON, (70, 68, 66), 6, 256),
    "277_17": jail_page}
MODELS = {**{name: partial(arrow, way=way, skin=name) for name, (_, way) in ARROWS.items()}, "rdpost": post, "alcsign": shop_sign, "alcsign2": sign_stump, "jailsign": jail_name}
LOOKS = {**dict.fromkeys(SKINS, Look(glossiness=20, specular=.25)), "iron": Look(glossiness=45, specular=.8), "277_17": Look(True, glossiness=20, specular=.3)}
FAMILY = Family("road_signs", MODELS, SKINS, LOOKS, reach=12.0, shade=.55, thin=.2)

if __name__ == "__main__":
    run(FAMILY, __doc__)
