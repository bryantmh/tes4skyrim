"""The boats' hulls: the source hull rounded, with rails, frames, glazing and fittings laid where its pages paint them."""
import numpy as np

from paint import band_curve
from parts import beam, lathe, resampled, runs, sweep
from refine import unit

RED_PAGES = ("104_0", "104_1", "104_3", "104_5", "104_6")
GREEN_PAGES = ("106_0", "106_1", "106_3", "106_5", "106_6")
WINDOW = ((.205, .785), (.27, .875))
SCROLL = [(.33, .05), (.345, .17), (.275, .31), (.285, .42), (.305, .53), (.375, .77), (.405, .95)]
SUN, HOOPS, EYE = (.483, .287), (.27, .77), (.333, .345)


def lay_rail(model, skin, lines, shape, least=30.0, spacing=18.0, taper=0.0):
    """Sweep `shape` ((k,2) offsets, or a round radius) along every line over `least`, ends drawn out over `taper`."""
    for line in lines:
        size = runs(line)[-1]
        if size < least:
            continue
        path = resampled(line, max(4, int(size / spacing)))
        if np.isscalar(shape):
            model.add(skin, sweep(path, shape * thinned(path, taper), 7, (.25, 220.0), turned=True))
        else:
            model.add(skin, sweep(path, thinned(path, taper), shape, (.6, 220.0), up=(0, 0, 1), turned=True))


def thinned(path, taper):
    """The size of a timber at each point of `path`: full, narrowing to a fifth over `taper` units at both ends."""
    along = runs(path)
    return np.clip(np.minimum(along, along[-1] - along) / max(taper, 1e-6), .2 if taper else 1, 1)


def lay_strokes(model, skin, shell, page, strokes, radius, sides=6):
    """Tubes along texture strokes wherever `page` draws them; one that spans split faces is laid link by link."""
    for stroke in strokes:
        lines = shell.locate(page, stroke, radius * .35)
        lines = lines or bridged(shell, page, stroke, radius * .35)
        for line in lines:
            model.add(skin, sweep(line, radius, sides, (.3, 60.0)))


def bridged(shell, page, stroke, lift):
    """One world line for a stroke painted once across faces whose UVs do not join: its links, in order."""
    found = [shell.locate(page, link, lift)[:1] for link in zip(stroke, stroke[1:])]
    spots = [spot for lines in found for line in lines for spot in line]
    return [resampled(spots[::2], len(stroke))] if len(spots) > 4 else []


def line_between(first, second, count=9):
    """A straight texture stroke with enough points to follow a bent hull."""
    return np.linspace(first, second, count)


def refined(body, bottom, longest):
    """The rounded hull; faces of the flat-colored page `bottom` get the bottom planking."""
    body.uv = body.uv.copy()
    flat = body.page == bottom
    spots = body.points[body.faces[flat]]
    body.uv[flat] = np.dstack([spots[:, :, 1] / 230, spots[:, :, 0] / 120])
    body.page = np.where(flat, "104_2", body.page)
    return body.rounded(38, .7, longest)


def glaze(model, shell, page):
    """The stern window's gilt frame and glazing bars."""
    (left, right), (top, foot) = WINDOW
    corners = [(left, top), (right, top), (right, foot), (left, foot), (left, top)]
    lay_strokes(model, "gilt", shell, page, [line_between(a, b) for a, b in zip(corners, corners[1:])], 3.2)
    bars = [line_between((u, top), (u, foot)) for u in np.linspace(left, right, 7)[1:-1]]
    bars += [line_between((left, v), (right, v)) for v in np.linspace(top, foot, 4)[1:-1]]
    lay_strokes(model, "gilt", shell, page, bars, 1.5, 5)


def crest(model, shell, page):
    """The stern plaque: gilt scrolls down both sides and a rayed sun."""
    outline = resampled(np.column_stack([SCROLL, np.zeros(len(SCROLL))]), 40)[:, :2]
    mirrored = outline * (-1, 1) + (2 * SUN[0], 0)
    lay_strokes(model, "gilt", shell, page, [outline, mirrored], 3.4, 7)
    rays = [line_between((SUN[0] + .040 * np.cos(a), SUN[1] + .052 * np.sin(a)),
                         (SUN[0] + .075 * np.cos(a), SUN[1] + .098 * np.sin(a)), 3)
            for a in np.linspace(0, 2 * np.pi, 13)[:-1]]
    lay_strokes(model, "gilt", shell, page, rays, 1.3, 5)
    boss(model, "gilt", shell, page, SUN, [(0, 11), (2.5, 10.5), (5.5, 7), (7, 0)])


def boss(model, skin, shell, page, spot, outline):
    """A turned stud standing on `page` at uv `spot`."""
    stroke = np.array([spot, spot])
    for low, high in zip(shell.locate(page, stroke), shell.locate(page, stroke, 5.0)):
        model.add(skin, lathe(low[0], high[0] - low[0], outline, 14))


def hang_doors(model, shell):
    """Hinge straps, a bolt and handles on the two cabin doors."""
    straps = [line_between((.02, .30), (.44, .30)), line_between((.02, .80), (.28, .80))]
    lay_strokes(model, "iron", shell, "107_5", straps, 2.2)
    lay_strokes(model, "iron", shell, "107_5", [line_between((.52, .80), (.93, .80))], 1.5)
    handles = [line_between((u, .32), (u, .62)) for u in (.455, .55)]
    lay_strokes(model, "iron", shell, "107_6", handles, 1.3)


def stem_post(model, body, skin):
    """The timber that closes the two sides at the bow, from the waterline to the beak."""
    spots = body.points[(np.abs(body.points[:, 0]) < 3) & (body.points[:, 1] < -200) & (body.points[:, 1] > -500)]
    path = resampled(spots[spots[:, 2].argsort()], 14) + (0, -2.5, -1.5)
    model.add(skin, sweep(path, thinned(path, 60), beam(6.5, 7.5), (.8, 220.0), up=(0, 1, 0), turned=True))


def cutter_hull(model, shell, pages):
    """A cutter's hull and everything fixed to it; returns its sheer lines for the rigging."""
    side, wale, bow, window, plaque = pages
    body = max(shell.pieces(), key=lambda piece: len(piece.faces))
    hull = refined(body, "4a4a4a", 34.0)
    for page in np.unique(hull.page):
        model.add(page, hull.on(page).rows(38))
    outer = (side, bow)
    sheer = hull.border(outer, ("104_4",))
    lay_rail(model, "trim", hull.border(outer, (wale,)), beam(4.5, 5.0), taper=70)
    lay_rail(model, "trim_pale", hull.border((wale,), ("104_2",)), 3.4, taper=70)
    lay_rail(model, "trim", sheer, beam(6.0, 3.6))
    lay_rail(model, "trim", hull.border(("104_4",), ("105_5",)), 2.8)
    lay_rail(model, "trim", hull.border((window,), (plaque,)), beam(4.0, 5.0))
    lay_rail(model, "trim", hull.border((side, bow, window), ("105_6",)), beam(5.5, 5.0))
    lay_rail(model, "trim", hull.border(("104_4", "107_5"), ("105_6",)), 3.6)
    frames = [line_between((u, .10), (u, .90), 5) for u in (.02, .335, .665)]
    for frame in frames:
        for line in hull.locate("105_5", frame, 1.0):
            model.add("spar", sweep(line, 1.0, beam(3.0, 3.0), (.5, 220.0), turned=True))
    glaze(model, hull, window)
    crest(model, hull, plaque)
    hang_doors(model, hull)
    stem_post(model, body, "trim")
    return sheer


def skiff_hull(model, shell):
    """The skiff's hull, hooped cloth cover, painted eyes and rudder; returns its sheer lines."""
    pieces = sorted(shell.pieces(), key=lambda piece: -len(piece.faces))
    hull = refined(pieces[0], "7a5d3b", 30.0)
    u = hull.uv[:, :, 0].ravel()
    dip = np.where(np.repeat(hull.page == "102_1", 3), -5.5 * np.sin(np.pi * 2 * (u - HOOPS[0])) ** 2, 0)
    sheer = [line for line in hull.border(("102_1", "102_4", "104_2"), ("102_2", "102_3")) if line[:, 2].min() > 60]
    for shift in range(-3, 4):
        for spot in HOOPS:
            lay_rail(model, "spar", hull.contour("102_1", lambda uv, x=spot + shift: uv[:, 0] - x), 2.6, 60)
    waterline = [line for page in ("102_2", "102_3") for line in hull.contour(page, below(page))]
    hull = hull.displaced(dip)
    for page in np.unique(hull.page):
        model.add(page, hull.on(page).rows(38))
    lay_rail(model, "trim_pale", sheer, beam(5.5, 4.0))
    lay_rail(model, "trim_pale", waterline, 3.6, 60)
    turn = np.linspace(0, 2 * np.pi, 21)
    ring = np.column_stack([EYE[0] + .060 * np.cos(turn), EYE[1] + .068 * np.sin(turn)])
    lay_strokes(model, "trim_pale", hull, "102_3", [ring], 2.0)
    boss(model, "iron", hull, "102_3", EYE, [(0, 11), (1.2, 10), (2.4, 6), (2.8, 0)])
    hang_doors(model, hull)
    rudder(model, next(piece for piece in pieces if "105_0" in piece.page))
    return sheer


def below(page):
    """How far under the skiff's painted waterline a uv lies."""
    curve = band_curve(page)
    spots = (np.arange(len(curve)) + .5) / len(curve)
    return lambda uv: uv[:, 1] - np.interp(np.mod(uv[:, 0], 1.0001), spots, curve)


def rudder(model, piece):
    """The source's rudder, its edges worn, held by iron straps."""
    blade = piece.split(26)
    model.add("105_0", blade.rows(45))
    for height in (45, 105, 165):
        near = blade.points[np.abs(blade.points[:, 2] - height) < 22]
        start, end = near[:, 1].min(), near[:, 1].min() + 75
        for side in (-1, 1):
            way = unit(np.array([0, 1.0, 0]))
            path = np.array([(side * 8.2, start, height), (side * 8.0, start + 30, height), (side * 7.0, end, height)])
            model.add("iron", sweep(path + way * 2, 1.0, beam(1.1, 4.5), (.3, 60.0), up=(0, 0, 1)))
