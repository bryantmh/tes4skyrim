"""The town gate and the walls beside it: the harbor wall's masonry, with cut moldings, corner posts and finials."""
from building import CLAY_TILES, house
from masonry import FITTINGS, LAYOUTS, SKINS
import pages as town
from parts import beam, lathe, lay_rail
from remodel import Model
from setpiece import arrises

SPIKE = 160.0
POINT = [(-4, 30), (3, 31), (9, 22), (18, 13), (34, 11), (42, 18), (52, 20), (62, 14), (76, 9), (SPIKE, 0)]
MOLDINGS = [("coping", ("90_8",), None, (8, 7)), ("coping", ("90_7",), ("90_5",), (6, 6)), ("coping", ("94_0",), None, (9, 9))]
COPING = [("coping", (page,), ("90_5",), (5, 6)) for page in ("90_0", "90_1")]


def finials(model, shell):
    """A turned finial for every source spike; returns `shell` without the spikes."""
    top = shell.points[:, 2].max()
    for x, y in shell.points[shell.points[:, 2] > top - 1, :2]:
        model.add("coping", lathe((x, y, top - SPIKE), (0, 0, 1), POINT, 16, (1.0, 120.0)))
    return shell.pick((shell.points[shell.faces][:, :, 2] < top - SPIKE + 1).any(1))


def gate(shell, spiked=False, ruined=False):
    """A gate piece: its walls, its tiles and emblem built, moldings around its tile bands and posts at their corners."""
    trim = Model()
    shell = finials(trim, shell) if spiked else shell
    lay_rail(trim, "coping", arrises(shell, ("90_8",)), beam(9, 9), 40, 40)
    lay_rail(trim, "coping", arrises(shell, ("90_7",)), beam(5, 5), 40, 40)
    model = house(shell, SKINS, fittings=FITTINGS, frames=MOLDINGS + COPING * (not ruined), deep=0.0, wear=.15, stones=LAYOUTS)
    for skin, parts in trim.rows.items():
        model.rows.setdefault(skin, []).extend(parts)
    return model


#: The old quarter's gate: the spike on its dome, and its turret's roof.
STEM = [(0, 30), (8, 30), (12, 20), (30, 15), (52, 20), (70, 22), (90, 17), (104, 12), (118, 14), (130, 9), (192, 0)]
TILED = {"133_1": CLAY_TILES}


def old_gate(shell, spire=None):
    """A piece of the old quarter's wall: its domes and turret rounded, `spire` the foot its turned finial stands on."""
    trim = Model()
    if spire:
        trim.add("coping", lathe(spire, (0, 0, 1), STEM, 16, (1.0, 120.0)))
        shell = shell.pick((shell.points[shell.faces][:, :, 2] < spire[2] + 31).any(1))
    lay_rail(trim, "coping", arrises(shell, ("90_7",)), beam(5, 5), 40, 40)
    model = house(shell, SKINS, roofs=TILED, fittings=FITTINGS | {"16_7": town.FITTINGS["16_7"]}, frames=MOLDINGS[1:], deep=0.0, wear=.3, crease=52, stones=LAYOUTS)
    for skin, parts in trim.rows.items():
        model.rows.setdefault(skin, []).extend(parts)
    return model
