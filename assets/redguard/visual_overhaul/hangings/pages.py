"""The pages of hung cloth: dotted blue cotton, velvet sewn with gold, and both sides of the tavern's banner."""
import numpy as np

from parts import sweep
from relief import Layer, box, carved, every, polygon, rim, stroke, within
from scans import Stuff
from skins import grid, step
from wagons.cloth import cloth

FELT = Stuff("Fabric030", .6, relief=1.4, contrast=.9, gloss=.05, hue=.15)
RED, BLACK, WHITE, GRAY, GOLD, BROWN = (150, 24, 14), (20, 18, 18), (186, 178, 172), (92, 94, 98), (176, 138, 26), (112, 58, 18)
#: Where the gold flowers of a curtain sit (across, down), and how large each is across.
FLOWERS = ((.30, .15, .10), (.62, .20, .07), (.44, .31, .12), (.74, .37, .06), (.28, .49, .10), (.60, .52, .07), (.20, .66, .07), (.50, .71, .14), (.80, .70, .08), (.26, .83, .10), (.62, .88, .08))


def hem(line, uv, thick):
    """A rolled hem along `line`, drawn with the texture places `uv` of the line's own points."""
    rows = sweep(line, thick, 6, (.03, 60.0))
    rows[:, 6:8] = uv[np.linalg.norm(line[None] - rows[:, None, :3], axis=2).argmin(1)]
    return rows


def dotted(size=512):
    """Blue cotton with pale dots in staggered rows."""
    skin = cloth((40, 48, 178), size, 4)
    u, v = grid((size, size))
    row = np.floor(v * 14)
    off = np.hypot((u * 10 + .5 * (row % 2)) % 1 - .5, ((v * 14) % 1 - .5) * 10 / 14 * 1.0)
    dot = step(.2, .13, off)[..., None]
    tone = skin.color.mean(-1, keepdims=True) / skin.color.mean()
    skin.color = skin.color * (1 - dot) + np.array((.45, .53, .82)) * tone * dot
    return skin


def velvet(size=1024):
    """One curtain: dark red velvet inside a gold border, sewn over with gold flowers."""
    skin = cloth((132, 18, 30), size, 7)
    u, v = grid((size, size))
    edge = np.minimum(np.minimum(u, 1 - u), np.minimum(v + .01, 1 - v) * 2.6)
    sewn = step(.012, .02, np.abs(edge - .052) * -1 + .034) + step(.014, .006, np.abs(edge - .1)) * .8
    for x, y, narrow in FLOWERS:
        wide = 1.9 * narrow
        across, down = (u - x) * 1.0, (v - y) * 2.7
        reach, turn = np.hypot(across, down), np.arctan2(down, across)
        petals = wide / 2 * (.55 + .45 * np.abs(np.cos(4 * turn)))
        sewn = np.maximum(sewn, step(0, -.006, reach - petals) * (1 - .9 * step(.010, .004, np.abs(reach - .22 * wide))))
    sewn = np.clip(sewn, 0, 1)
    thread = 1 + .22 * np.sin((u + .6 * v) * 2 * np.pi * 170)
    tone = skin.color.mean(-1) / skin.color.mean()
    skin.color = skin.color * (1 - sewn[..., None]) + (np.array((.66, .50, .13)) * (thread * tone ** .7)[..., None]) * sewn[..., None]
    skin.height = skin.height + sewn * (3.0 + 1.2 * thread)
    skin.gloss = skin.gloss + .4 * sewn
    return skin


def turned(corners, middle, degrees):
    """`corners` round (0, 0) turned and set at `middle`."""
    turn = np.radians(degrees)
    return [(middle[0] + x * np.cos(turn) - y * np.sin(turn), middle[1] + x * np.sin(turn) + y * np.cos(turn)) for x, y in corners]


def patched():
    """The banner's front: gray patches sewn askew down a black stripe on red, between checked borders."""
    square, marks, patches = ((-9, -11), (9, -11), (9, 11), (-9, 11)), [], []
    for number, y in enumerate((21, 59, 96, 134, 171, 209)):
        lean, side = (-6, 1) if number % 2 == 0 else (6, -1)
        patches.append(polygon(*turned(square, (16, y), lean)))
        marks.append(rim(polygon(*turned(((-1.6, -2.6), (1.6, -2.6), (1.6, 2.6), (-1.6, 2.6)), (16 + side * 5.6, y - 3), lean)), .9))
    checks = every(*(box(x, y, x + 1.6, y + 2) for x in (0, 30.4) for y in np.arange(0, 256, 4)), *(box(x, y, x + 1.6, y + 2) for x in (1.6, 28.8) for y in np.arange(2, 256, 4)))
    return carved("188_25", FELT, (Layer(every(*marks), .3, FELT, WHITE, lift=3.0, flat=True), Layer(every(*(rim(one, 1.1) for one in patches)), .4, FELT, WHITE, lift=5.0, flat=True), Layer(every(*patches), .3, FELT, GRAY, lift=3.0, flat=True),
                                   Layer(checks, .2, FELT, WHITE, lift=2.0, flat=True), Layer(box(10, 2, 22, 260), .1, FELT, BLACK, lift=1.0, flat=True)), RED, 16, tiling=False)


def stag(x, y):
    """A stag's head from the front, its antlers up from the place (x, y): (the white outline, the brown inside)."""
    parts = [polygon((x - 5, y + 22), (x + 5, y + 22), (x + 7.6, y + 27), (x + 6.4, y + 34), (x + 2.6, y + 40), (x - 2.6, y + 40), (x - 6.4, y + 34), (x - 7.6, y + 27))]
    for s in (-1, 1):
        at = lambda *spots, s=s: [(x + s * a, y + b) for a, b in spots]
        parts += [polygon(*at((4, 23), (11.6, 18.6), (11.6, 25), (6, 28))), stroke(3.4, *at((2.4, 23), (4.4, 17), (9.4, 13.4), (11.6, 7), (11, 0))),
                  stroke(3.2, *at((6.4, 15), (4.6, 9), (4.8, 1.4))), stroke(3.0, *at((11, 8), (8, 5.6), (7.8, .6)))]
    whole = every(*parts)
    return rim(whole, 1.05), whole


def stags():
    """The banner's back: two stags' heads over red and checks, quartered, each red field edged in gold."""
    heads = [stag(16, top) for top in (17, 69)]
    fields = (box(.6, 5.5, 15.6, 127), box(16.4, 128.5, 31.6, 255.5))
    checked = every(box(16, 5, 32, 128), box(0, 128, 16, 256))
    white = every(*(box(x, y, x + 4, y + 4) for y in np.arange(4, 256, 4) for x in np.arange(0, 32, 4) if (x + y) % 8 == 0))
    return carved("188_21", FELT, (Layer(every(*(line for line, _ in heads)), .4, FELT, WHITE, lift=5.0, flat=True), Layer(every(*(face for _, face in heads)), .3, FELT, BROWN, lift=3.0, flat=True),
                                   Layer(every(*(rim(one, 1.2) for one in fields)), .3, FELT, GOLD, lift=4.0, flat=True), Layer(within(white, checked), .1, FELT, WHITE, lift=1.0, flat=True), Layer(checked, .1, FELT, BLACK, flat=True)), RED, 16, tiling=False)
