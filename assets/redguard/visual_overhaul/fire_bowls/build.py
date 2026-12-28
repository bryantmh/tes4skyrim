"""Build the fire bowls: the city's three-legged braziers, and the great pyre's granite bowl and curved arms of cut stone."""
from functools import partial
from pathlib import Path
import sys

import numpy as np

SOURCE = Path(__file__).resolve().parent
sys.path[:0] = [str(SOURCE.parents[3]), str(SOURCE.parent), str(SOURCE)]

from joinery import Joiner, loft, material, rivet, shaped
from parts import beam, lathe, resampled, runs, sweep
from remodel import Family, Look, run
from scans import Stuff

ROCK = Stuff("Rock030", .8, relief=3.0, contrast=1.1, gloss=.12, hue=.35)
GRANITE = Stuff("Granite001A", .8, relief=1.6, contrast=1.3, gloss=.25, hue=.3)
#: The two sides of the pyre's arm from its foot to its neck, as (x, z).
BACK = ((-63, -226), (-92, -130), (-113, -42), (-108, -4), (-88, 25), (-32, 80), (33, 144))
BELLY = ((-4, -226), (-36, -130), (-63, -42), (-63, -6), (-54, 25), (10, 74), (80, 126))


def ring(radius, height, corner=.16):
    """A six-sided loop round z with cut corners."""
    turns = np.radians(np.arange(0, 360, 60))
    spots = radius * np.column_stack([np.cos(turns), np.sin(turns)])
    pairs = [((1 - corner) * a + corner * b, (1 - corner) * b + corner * a) for a, b in zip(spots, np.roll(spots, -1, 0))]
    return [(*spot, height) for pair in pairs for spot in pair]


def coals(model, middle, wide, size, count, seed):
    """Burning lumps heaped about `middle`, dark on top and glowing between."""
    rng = np.random.default_rng(seed)
    for number in range(count):
        out, turn, big = wide * np.sqrt(rng.random()), rng.uniform(0, 2 * np.pi), size * rng.uniform(.7, 1.3)
        spot = np.array(middle) + (out * np.cos(turn), out * np.sin(turn), .55 * size * (1 - (out / wide) ** 2) + rng.uniform(-.3, .3) * size)
        model.add("ember" if number % 3 == 0 else "coal", lathe(spot, rng.normal(size=3), ((-big, .02), (-.6 * big, .8 * big), (.5 * big, .9 * big), (big, .02)), 7, (.4, 20.0)))


def brazier(shell):
    """The city brazier: a six-sided stone bowl with a cut rim, on three bowed oak legs under an iron ring."""
    model = Joiner(seed=2, vary=.06)
    outside = ((15.4, 5.6), (17.2, 6.4), (17.8, 8.6), (17.4, 9.4), (24.4, 20.6), (26.0, 21.2), (28.0, 22.6), (28.2, 25.2), (27.4, 26.0))
    inside = ((23.6, 26.0), (22.6, 25.0), (15, 19.4), (6, 17.6))
    model.lay("pale stone", loft, [ring(r, z) for r, z in (*outside, *inside)], turned=True, crease=34.0, tile=40.0)
    for turn in np.radians((-60, 60, 180)):
        way, side = np.array((np.cos(turn), np.sin(turn), 0)), np.array((-np.sin(turn), np.cos(turn), 0))
        line = resampled(np.array(((8, 6.5), (14.4, 3), (18.6, -4), (20.6, -12), (23.4, -20), (28.2, -26))), 9)
        shares = np.linspace(0, 1, 9)
        loops = []
        for (out, height), share in zip(line, shares):
            wide, thick = np.interp(share, (0, .2, .7, 1), (7.4, 7.0, 3.4, 2.2)), np.interp(share, (0, .3, 1), (2.8, 2.5, 1.7))
            tilt = np.array((.35, .94)) if share < .9 else np.array((.7, .7))
            loops.append([out * way + (0, 0, height) + a * side + b * (tilt[1] * way + (0, 0, tilt[0])) for a, b in beam(wide, thick, .3)[:-1]])
        model.lay("oak", loft, loops, tile=48.0)
        model.add("iron", rivet(17.9 * way + (0, 0, 1.4), way, 1.5, 8), 1.2)
    turn = np.linspace(0, 2 * np.pi, 25)
    model.add("iron", sweep(np.column_stack([15.2 * np.cos(turn), 15.2 * np.sin(turn), 0 * turn + 1.4]), 1.0, beam(1.0, 2.2, .3), (.3, 40.0), up=(0, 0, 1)))
    coals(model, (0, 0, 19.6), 17, 3.4, 34, 3)
    return model


def great_bowl(shell):
    """The pyre's bowl: turned granite with a molded waist and rim, sooty inside, a bed of coals."""
    model = Joiner(seed=3)
    outside = ((-111, .02), (-109.6, 40), (-106, 66), (-99, 84), (-85, 103), (-62, 129), (-38, 151), (-16, 169), (-13, 175), (-8, 177), (-3, 175), (0, 173.5),
               (12, 179), (27, 184), (30, 189.5), (35, 193), (39, 192), (40.6, 188), (40.6, 150), (39.4, 138), (36, 133))
    model.add("granite", lathe((-1.5, -1, 0), (0, 0, 1), outside, 60, (16.0, 72.0)))
    model.add("soot", lathe((-1.5, -1, 0), (0, 0, 1), ((36, 133), (10, 100), (-8, 76), (-15, 52), (-18, .02)), 60, (10.0, 72.0)))
    for turn in np.radians(np.arange(12) * 30 + 15):
        way = np.array((np.cos(turn), np.sin(turn), 0))
        model.add("granite", lathe(way * 175 + (-1.5, -1, -7.5), way, ((-2, 9.4), (3.4, 9.2), (5, 7.6), (4.4, 6.2), (6.6, 4.4), (8, .02)), 14, (.8, 72.0)), .95)
    coals(model, (-1.5, -1, -12), 66, 9.5, 110, 5)
    return model


def paired(share):
    """The places on the arm's back and belly at a `share` of its length, as two (x, z) points."""
    out = []
    for line in (BACK, BELLY):
        fine = resampled(np.array(line, float), 80)
        far = runs(fine) / runs(fine)[-1]
        out.append(np.array([np.interp(share, far, fine[:, i]) for i in range(2)]))
    return out


def arm(shell):
    """One arm of the pyre: courses of cut blocks bending over into a hooked head, a flat molding at foot and neck."""
    model, count, gap = Joiner(seed=6, vary=.12), 13, .0018
    for step in range(count):
        low, high = step / count + gap, (step + 1) / count - gap
        (a, b), (m, n), (d, c) = paired(low), paired((low + high) / 2), paired(high)
        out = .9 * model.rng.uniform(-1, 1)
        split = (-5, 9)[step % 2]
        for left, right in ((-25.5, split - .35), (split + .35, 25.5)):
            across = (b - a) / np.linalg.norm(b - a) * (out + model.rng.uniform(-.5, .5))
            model.lay("stone", shaped, (a - across, b + across, n + across, c + across, d - across, m - across), left - .3 * out, right + .3 * out, 1, bevel=1.5)
    foot, neck = paired(0.0), paired(.985)
    for (a, b), tall in ((foot, 12), (neck, 9)):
        way = (b - a) / np.linalg.norm(b - a)
        up = np.array((-way[1], way[0]))
        model.lay("stone", shaped, (a - 3.6 * way, b + 3.6 * way, b + 3.6 * way + tall * up, a - 3.6 * way + tall * up), -29, 29, 1, bevel=2.2, tint=1.1)
    head = ((33, 144), (46, 168), (54, 194), (30, 193), (-5, 196), (30, 208), (66, 220), (88, 226), (103, 208), (113, 176), (100, 150), (80, 126))
    for left, right in ((-26, -9.4), (-8.8, 8.8), (9.4, 26)):
        rise = 1.4 if left == -8.8 else 0
        spots = np.array(head, float)
        spots[6:11] += rise * (spots[6:11] - (60, 175)) / np.linalg.norm(spots[6:11] - (60, 175), axis=1)[:, None]
        model.lay("stone", shaped, spots, left, right, 1, bevel=1.8)
    return model


SKINS = {"pale stone": partial(material, ROCK, (92, 88, 76), 8), "stone": partial(material, ROCK, (76, 62, 43), 1), "granite": partial(material, GRANITE, (60, 62, 68), 2), "soot": partial(material, ROCK, (34, 32, 34), 3),
         "oak": partial(material, Stuff("Wood067", .9, relief=2.2, contrast=1.0, gloss=.2), (74, 36, 24), 4), "iron": partial(material, Stuff("Metal023", .7, relief=1.8, contrast=.9, gloss=.45, hue=.4), (52, 48, 46), 5, 512),
         "coal": partial(material, Stuff("Rock030", .5, relief=3.0, contrast=1.6, gloss=.1, hue=.3), (38, 32, 30), 6, 256), "ember": partial(material, Stuff("Rock030", .5, relief=3.0, contrast=2.2, gloss=.1, hue=.3), (150, 48, 12), 7, 256)}
LOOKS = {**{page: Look(True, glossiness=18, specular=.3) for page in SKINS}, "ember": Look(True, glossiness=10, specular=.1, glow=1.6), "iron": Look(True, glossiness=45, specular=.9),
         "granite": Look(True, glossiness=30, specular=.45)}
MODELS = {"jc_braze": brazier, "pyre1": arm, "pyre2": great_bowl}
FAMILY = Family("fire_bowls", MODELS, SKINS, LOOKS, reach=30.0, shade=.55, thin=(.5, .8, 1.5, 1.6))

if __name__ == "__main__":
    run(FAMILY, __doc__)
