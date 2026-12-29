"""The two large ships: the source's hulls rounded and railed, their masts, yards, sails and shrouds made real."""
import numpy as np

from hull import glaze, hang_doors
from parts import beam, lay_rail, lay_strokes, line_between, sweep
from refine import chains, crosses, unit
from remodel import Model
from rig import masts, stays, yards
from setpiece import Band, boxed, painted_lines, straight

RIG = ("103_3", "105_7", "108_4", "102_5", "103_6")
CAPS = ("7a5d3b", "6e5537", "624f35")
BOTTOM = ("4a4a4a", "3a3a3a")
#: The page of the decks and of the ramps up to the stern deck.
DECK = "105_6"
STERN = ((.17, .83), (.34, .74))
BANDS = (Band("105_1", 1, (.06,), "trim", (4.5, 5)), Band("105_2", 1, (.04, .94), "trim", (4, 4.5)),
         Band("105_3", 1, (.06,), "trim", (5, 5)), Band("105_3", 0, (.02, .26, .50, .74), "trim", (3, 3.2)),
         Band("105_5", 1, (.10,), "trim", (4, 4.5)), Band("105_5", 0, (.02, .335, .665), "spar", (3, 3)),
         Band("103_0", 1, (.12, .47, .95), "trim_dark", (4.5, 5)), Band("103_5", 1, (.05, .95), "trim_dark", (3, 3.5)))


def one_side(sheet):
    """A two-sided sheet's faces without their backs."""
    _, first = np.unique(np.sort(sheet.faces, axis=1), axis=0, return_index=True)
    return sheet.pick(np.sort(first))


def ship_sails(model, shell):
    """Every sail as one full, smooth sheet of cloth with a bolt rope sewn around it."""
    for page in ("102_5", "103_6"):
        for piece in shell.on(page).pieces() if page in shell.page else ():
            cloth = one_side(piece).rounded(75, .9, 42, .30)
            model.add(page, cloth.rows(75))
            hem = [cloth.points[line] for line in chains(cloth.open_edges())]
            lay_rail(model, "rope", straight(hem, 40), 2.4, 40, 40)


def rope_ends(piece):
    """The middles of the places where a rope-like piece's points gather, highest first."""
    left, ends = piece.points, []
    while len(left):
        near = np.linalg.norm(left - left[0], axis=1) < 22
        ends.append(left[near].mean(0))
        left = left[~near]
    return sorted(ends, key=lambda spot: -spot[2])


def shroud_lines(model, shell):
    """The source's rope pieces as round ropes, with ratlines between two that climb side by side."""
    lines = []
    for piece in shell.on("108_4").pieces():
        top, *feet = rope_ends(piece)
        lines += [np.linspace(foot, top, 12) for foot in feet]
    for line in lines:
        model.add("rope", sweep(line, 3.0, 7, (1.0, 26.0)))
    for i, first in enumerate(lines):
        for second in lines[i + 1:]:
            if np.linalg.norm(first[-1] - second[-1]) < 40 and 10 < np.linalg.norm(first[0] - second[0]) < 260:
                for share in np.linspace(.06, .86, 15):
                    ends = [line[0] + (line[-1] - line[0]) * share for line in (first, second)]
                    model.add("rope", sweep(np.linspace(*ends, 4), 1.3, 5, (1.0, 14.0)))


def ramps(body):
    """Which faces of `body` are its sloping walkways, which stay as straight as the source has them."""
    return (body.page == DECK) & (np.abs(unit(crosses(body.points, body.faces))[:, 2] - .75) < .2)


def ship_hull(model, body):
    """The hull rounded, its painted rails and frames laid as timber, its doors and stern window fitted."""
    flat = [page for page in BOTTOM if page in body.page]
    body = boxed(body, flat, "104_2", 230.0) if flat else body
    body.page = np.where(ramps(body), "ramp", body.page)
    hull = body.rounded(38, .75, 34, .14, hold=("ramp",))
    hull.page = np.where(hull.page == "ramp", DECK, hull.page)
    for page in np.unique(hull.page):
        model.add(page, hull.on(page).rows(38))
    for band in BANDS:
        lines = [line for spot in band.spots for line in painted_lines(hull, band.page, band.axis, spot)]
        lay_rail(model, band.skin, straight(lines), beam(*band.shape), 26, 26)
    if "107_5" in hull.page:
        hang_doors(model, hull)
    if "103_2" in hull.page:
        glaze(model, hull, "103_2", STERN, (12, 3))
        lay_strokes(model, "iron", hull, "107_4", [line_between((.03, v), (.60, v)) for v in (.05, .51, .89)], 2.2)


def ship(shell):
    """A large ship."""
    model = Model()
    for piece in shell.pieces():
        if not np.isin(piece.page, RIG + CAPS).all():
            ship_hull(model, piece.pick(~np.isin(piece.page, RIG)))
    rig = shell.on(*RIG)
    lines = masts(model, rig)
    yards(model, rig)
    ship_sails(model, rig)
    shroud_lines(model, rig)
    poles = [line for line in lines if np.ptp(line[:, 2]) > 700]
    stays(model, [(poles[0][1], poles[-1][1])], 9)
    return model
