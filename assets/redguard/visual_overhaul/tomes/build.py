"""Build the carried books, journals, letters, maps, bills and signs."""
from functools import partial
from pathlib import Path
import sys

import numpy as np

SOURCE = Path(__file__).resolve().parent
sys.path[:0] = [str(SOURCE.parents[3]), str(SOURCE.parent), str(SOURCE)]

from joinery import Joiner, band, box, half_round, loft, rivet, turned_over
from parts import sheet
from refine import Shell, crosses, unit
from remodel import Family, Look, Model, run
from tomes.pages import SKINS

CUBES = "textures" + chr(92) + "cubemaps" + chr(92)
#: The source's pages every open book shares: the leaves' cut edges and the lining of the spine.
COMMON = {"377_4": "leaves", "377_5": "leaves", "364_8": "blank"}


def skinned(model, shell, pages, other, crease):
    """Adds a shell, each of its source `pages` in the skin named for it and the rest in `other`."""
    for page in np.unique(shell.page):
        model.add(pages.get(str(page), other), shell.pick(shell.page == page).rows(crease))


def open_book(pages, hide, shell):
    """An open book: the source's own, its leaves curved more finely, its boards' corners and its spine worn round."""
    model, pages = Model(), {**COMMON, **pages}
    fine = shell.rounded(crease=38.0, pull=.8, longest=1.9).softened(1, .22, 38.0)
    skinned(model, fine, pages, hide, 40.0)
    return model


def soul_book(shell):
    """N'Gasta's open book, propped up: its leaves are laid out anew, for the source draws them upside down and twice over."""
    fine, model = shell.rounded(crease=38.0, pull=.8, longest=1.9).softened(1, .22, 38.0), Model()
    leaf, corners = np.isin(fine.page, ("271_7", "271_8")), fine.points[fine.faces]
    right = corners[..., 0].mean(1) > -.6
    across = np.where(right[:, None], (corners[..., 0] + .6) / 14.6, (corners[..., 0] + 14) / 13.4)
    placed = Shell(fine.points, fine.faces, np.dstack([across, (12.2 - corners[..., 2]) / 24.6]).clip(.002, .998), fine.page)
    for skin, on in (("souls_left", leaf & ~right), ("souls_right", leaf & right)):
        model.add(skin, placed.pick(on).rows(70.0))
    model.add("rust_hide", fine.pick(~leaf).rows(40.0))
    return model


def folded(shell):
    """A letter folded once and stood on its edge, its panels bowed a little and its corners soft."""
    fine, model = shell.split(1.6).softened(1, .3, 40.0), Model()
    x, y, z = fine.points.T
    points = fine.points + np.column_stack([0 * x, np.sign(y) * .45 * np.sin(np.pi * (x + 4) / 8) + .18 * np.sin(.5 * z + x), .22 * np.sin(1.1 * x + .9 * y)])
    model.add("blank", Shell(points, fine.faces, fine.uv, fine.page).rows(35.0))
    return model


def rim_of(shell):
    """The points along a sheet's edges, where its printed side meets its back."""
    way, rim = unit(crosses(shell.points, shell.faces)), []
    for (first, last), sides in shell.edge_faces().items():
        if len(sides) != 2 or way[sides[0]] @ way[sides[1]] < -.6:
            rim += [first, last]
    return np.unique(np.array(rim, int))


def loose(torn, ripple, curl, back, pages, shell):
    """A sheet of paper or hide: the source's folds, `ripple` high waves, corners lifted by `curl`, its edge `torn` uneven, `back` its other side."""
    fine, model = shell.split(max(1.05, np.ptp(shell.points, axis=0).max() / 16)), Model()
    points, half = fine.points.copy(), np.abs(fine.points[:, :2]).max(0)
    x, y = points[:, 0], points[:, 1]
    wave = np.sin(.62 * x + .31 * y + .6) + .8 * np.sin(-.27 * x + .74 * y + 2.1) + .5 * np.sin(1.35 * x - .9 * y) + .4 * np.sin(1.1 * x + 1.7 * y + 1.0)
    corner = np.clip(np.abs(x) / half[0] + np.abs(y) / half[1] - 1.25, 0, 1) / .75
    points[:, 2] += ripple * wave / 2.0 + curl * corner ** 2 * (1 + .5 * np.sign(x * y))
    rim = rim_of(fine)
    a, b = points[rim, 0], points[rim, 1]
    ragged = np.sin(2.9 * a + 3.7 * b) + .7 * np.sin(6.1 * a - 5.3 * b + 1) + .5 * np.sin(11.3 * a + 9.7 * b + 2)
    points[rim, :2] *= (1 - torn * (1 + ragged / 2.2) / half.max())[:, None]
    worked = Shell(points, fine.faces, fine.uv, fine.page)
    for page in np.unique(fine.page):
        side = worked.pick(fine.page == page)
        rows = side.rows(70.0)
        rows[:, :3] += .05 * rows[:, 3:6]
        if str(page) not in pages:
            rows[:, 6:] = .5 + .49 * rows[:, :2] / half
        model.add(pages.get(str(page), back), rows)
    return model


def closed(half, skins, hide, clasp, shell):
    """A closed book lying on its back, its spine toward +x: boards standing out past the leaves, with a gold frame and clasp or without.

    `skins` are the front's, the back's and the spine's; `half` is half its size.
    """
    model, (a, b, c) = Joiner(seed=4, vary=.03), half
    thick, edge = .34, .42 if clasp else .30
    for side, skin in ((1, skins[0]), (-1, skins[1])):
        across, along = np.meshgrid(np.r_[-a, np.linspace(-a + .12, a - .9, 8), a - .55, a - .2], np.r_[-b, np.linspace(-b + .12, b - .12, 9), b])
        dip = np.interp(across, (-a, -a + .12, a - .9, a - .55, a - .2), (.08, 0, 0, .14, .05)) + .08 * (np.abs(along) > b - .06)
        points = np.dstack([across, along, side * (c - dip)])
        uv = np.dstack([(along + b) / (2 * b), (side * across + a) / (2 * a)])
        rows = sheet(points, uv)
        model.add(skin, rows if rows[:, 5].mean() * side > 0 else turned_over(rows))
        low, high = sorted((side * (c - .07), side * (c - thick)))
        model.add(hide, box((-a, -b, low), (a - .25, b, high), 1, bevel=.07, worn=.01, tile=12.0))
    model.add("leaves", leaved(a - edge, b - edge, c - thick))
    turn = np.linspace(-np.pi / 2, np.pi / 2, 9)
    for out, skin in ((0, skins[2]), (-.18, hide)):
        ring = np.column_stack([a - .3 + (.75 + out) * np.cos(turn), (c + out) * np.sin(turn)])
        rows = np.array([np.column_stack([ring[:, 0], np.full(9, y), ring[:, 1]]) for y in (-b, -b / 3, b / 3, b)])
        strip = sheet(rows, np.dstack(np.broadcast_arrays(np.linspace(0, 1, 4)[:, None], np.linspace(1, 0, 9)[None])))
        model.add(skin, strip if (strip[:, 3].mean() > 0) == (out == 0) else turned_over(strip))
    if clasp:
        framed(model, a, b, c)
        path = np.array(((-a + 2.3, 0, c + .10), (-a + .4, 0, c + .10), (-a - .22, 0, c - .15), (-a - .22, 0, -c + .15), (-a + .4, 0, -c - .10), (-a + 2.3, 0, -c - .10)))
        out = np.array(((0, 0, 1), (0, 0, 1), (-1, 0, .3), (-1, 0, -.3), (0, 0, -1), (0, 0, -1.0)))
        model.add("gold", plated(path, out, 2.95, .10))
        for z in (c + .2, -c - .2):
            for y in (-2.3, 2.3):
                model.add("gold", rivet((-a + 1.7, y, z), (0, 0, np.sign(z)), .22, 8))
    return model


def plated(path, out, wide, thick):
    """A bent metal strap `wide` to each side of y = 0 along `path`, `thick` either way along `out`."""
    loops = [np.array([spot + (0, y, 0) + way * z for y, z in ((-wide, -thick), (wide, -thick), (wide, thick * .4), (wide - .1, thick), (-wide + .1, thick), (-wide, thick * .4))]) for spot, way in zip(path, unit(out.astype(float)))]
    return loft(np.array(loops), 2, crease=30.0, tile=6.0)


def framed(model, a, b, c):
    """The beveled gold border on both boards of the journal."""
    corners = np.array(((-a + .3, -b + .3), (a - .85, -b + .3), (a - .85, b - .3), (-a + .3, b - .3)))
    for side in (-1, 1):
        for start, end in zip(corners, np.roll(corners, -1, 0)):
            way = .3 * unit((end - start)[None])[0]
            path = np.array([(*(start - way), side * (c + .02)), (*(end + way), side * (c + .02))])
            model.add("gold", band(path, .62, .16, (0, 0, side), tile=6.0))


def leaved(a, b, c):
    """The block of leaves between the boards, its fore edge hollowed."""
    ys, zs = np.linspace(-1, 1, 9), np.linspace(-1, 1, 7)
    fore = np.array([[(-a + .28 * (1 - z * z), b * y, c * z) for y in ys] for z in zs])
    rows = [sheet(fore, np.dstack(np.broadcast_arrays(ys[None] * .7, zs[:, None] * .12)))]
    rows = [rows[0] if rows[0][:, 3].mean() < 0 else turned_over(rows[0])]
    for side in (-1, 1):
        end = np.array([[(np.interp(t, (0, 1), (-a + .28 * (1 - z * z), a)), side * b, c * z) for t in (0, .5, 1)] for z in zs])
        strip = sheet(end, np.dstack(np.broadcast_arrays(np.array((0, .3, .6))[None], zs[:, None] * .12)))
        rows.append(strip if strip[:, 4].mean() * side > 0 else turned_over(strip))
    return np.concatenate(rows)


def turned_journal(shell):
    """Izsara's journal as it lies closed in the hand: the rose at the foot of its board."""
    return half_round(JOURNAL(shell))


def bill(page, back, side, shell):
    """A sign the shape of the source's: its printed faces as they are, on a board or plate with eased edges."""
    model, fine = Joiner(seed=5, vary=.02), shell.split(4.0)
    low, high = shell.points.min(0), shell.points.max(0)
    thin = int(np.argmin(high - low))
    low[thin], high[thin] = min(low[thin], -.2), max(high[thin], .2)
    way = unit(crosses(fine.points, fine.faces))[:, thin]
    for name in np.unique(fine.page[np.abs(way) > .9]):
        part = fine.pick((fine.page == name) & (np.abs(way) > .9))
        rows = part.rows(20.0)
        rows[:, thin] = np.where(rows[:, 3 + thin] > 0, high[thin], low[thin])
        model.add(page if str(name) in ("380_2", "380_0", "376_1") else back, rows)
    ease = np.zeros(3)
    ease[thin] = .03
    model.add(side, box(low + ease, high - ease, (thin + 1) % 3, bevel=.05, worn=.0, tile=24.0))
    return model


def plate(shell):
    """The dwarven sign: a bronze plate with a domed nail in each corner."""
    model = bill("plaque", "bronze", "bronze", shell)
    for x in (-8.9, 8.9):
        for y in (-11.2, 11.2):
            model.add("bronze", rivet((x, y, .2), (0, 0, 1), .42, 10), 1.25)
    return model


def hung(pages, shell):
    """A sheet hung on a wall, its printed side toward -y."""
    flat = Shell(shell.points[:, [0, 2, 1]] * (1, 1, -1), shell.faces, shell.uv, shell.page)
    model = PAPER(pages, flat)
    for parts in model.rows.values():
        for rows in parts:
            for at in (0, 3):
                rows[:, at:at + 3] = rows[:, [at, at + 2, at + 1]] * (1, -1, 1)
    return model


def notes(order, shell):
    """Two sheets of the observer's notes, one lying across the other; `order` gives the lower and the upper."""
    model, (across, down) = Model(), np.meshgrid(np.linspace(0, 1, 9), np.linspace(0, 1, 9), indexing="ij")
    for number, name in enumerate(order):
        corner, right, foot = SHEETS[name]
        wave = np.sin(3.1 * across + 2.2 * down + number) * np.sin(2.7 * down - across + 2)
        curl = np.clip(np.abs(across - .5) + np.abs(down - .5) - .72, 0, 1) * (1 + np.sin(4 * across + number)) * (.8 if number else .25)
        spots = np.array(corner) + across[..., None] * np.array(right) + down[..., None] * np.array(foot)
        points, uv = np.dstack([spots, .10 + .16 * number + .05 * wave + curl]), np.dstack([across, down])
        for skin, side in ((name, 1), ("blank", -1)):
            rows = sheet(points + (0, 0, .015 * side), uv)
            model.add(skin, rows if rows[:, 5].mean() * side > 0 else sheet(points + (0, 0, .015 * side), uv, True))
    return model


#: Each note sheet's upper left corner, and the ways to its right and lower edges.
SHEETS = {"note_ring": ((7, -14), (-19, 0), (0, 26)), "note_stars": ((18.6, -4.6), (-19, -6.2), (-7.6, 24.8))}
JOURNAL = partial(closed, (7.3, 8.5, 1.6), ("rose_clasped", "vines", "rose_spine"), "orange_hide", True)
SCRAP = partial(loose, .16, .06, .35, "scorched")
PAPER = partial(loose, .03, .045, .45, "blank")
MODELS = {
    "ncbook01": soul_book, "ncitem03": folded,
    "rgitem27": partial(open_book, {"364_2": "lore_left", "364_3": "lore_right", "364_0": "lore_front", "364_6": "lore_spine"}, "rust_hide"),
    "rgitem35": partial(open_book, {"365_2": "elven_left", "365_3": "elven_right", "365_0": "elven_front", "365_6": "elven_spine"}, "wine_hide"),
    "rgitem37": partial(open_book, {"367_2": "red_left", "367_3": "red_right", "367_0": "red_front", "367_6": "red_spine"}, "slate_hide"),
    "rgitem38": partial(open_book, {"366_2": "flora_left", "366_3": "flora_right", "366_0": "flora_front", "366_6": "flora_spine"}, "blue_hide"),
    "rgitem56": partial(open_book, {"379_14": "stars_left", "379_15": "stars_right", "379_17": "stars_front", "379_18": "stars_spine"}, "night_hide"),
    "rgitem61": partial(open_book, {"377_0": "verse_left", "377_1": "verse_right", "377_3": "verse_front", "377_6": "verse_spine"}, "tan_hide"),
    "rgitem53": partial(open_book, {"368_9": "hand_left", "368_10": "hand_right", "368_2": "rose", "368_0": "vines", "368_3": "rose_spine", "b56216": "orange_hide"}, "gold"),
    "rgitem55": partial(closed, (6.2, 9.6, 1.05), ("tan_hide",) * 3, "tan_hide", False), "rgitem62": turned_journal, "xiszbook": JOURNAL,
    "rgitem18": partial(PAPER, {"361_2": "letter"}), "rgitem39": partial(PAPER, {"370_1": "maiko"}), "rgitem83": partial(PAPER, {"391_8": "island_west", "391_9": "island_east"}),
    "rgitem84": partial(PAPER, {"380_4": "wanted"}), "rgitem85": partial(PAPER, {"380_12": "plans"}), "rgitem41": partial(SCRAP, {"370_4": "scrap_long"}),
    "rgitem49": partial(SCRAP, {"370_5": "scrap_back", "370_6": "scrap_mark"}), "rgitem50": partial(SCRAP, {"370_3": "scrap_joto"}),
    "rgitem71": partial(bill, "keep_out", "blank", "blank"), "rgitem72": plate, "xwanted": partial(hung, {"380_5": "wanted"}), "xplan": partial(hung, {"380_13": "plans"}),
    "ob_ers03": partial(notes, ("note_stars", "note_ring")), "ob_ers04": partial(notes, ("note_ring", "note_stars")), "xtirsign": partial(bill, "keep_out", "keep_out", "blank")}
METAL = Look(glossiness=45, specular=.8, mirror=.45)
GOLD = Look(glossiness=75, specular=1.1, mirror=.9, cube=CUBES + "ore_gold_e.dds")
HIDE = Look(glossiness=30, specular=.45)
LOOKS = {**{name: Look(glossiness=9, specular=.08) for name in SKINS}, **{name: HIDE for name in SKINS if name.endswith(("_hide", "_front", "_spine"))}, "plaque": METAL, "bronze": METAL, "gold": GOLD,
         **{name: Look(glossiness=60, specular=.8, mirror=.5, cube=CUBES + "ore_gold_e.dds") for name in ("rose", "rose_clasped", "vines", "rose_spine")}}
FAMILY = Family("tomes", MODELS, SKINS, LOOKS, reach=2.5, shade=.45, thin=.04)

if __name__ == "__main__":
    run(FAMILY, __doc__)
