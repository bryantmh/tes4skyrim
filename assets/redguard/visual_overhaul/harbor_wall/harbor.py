"""The harbor's arch and its domed gate, and the timber portcullises that close the town."""
import numpy as np

from building import house, settled
from gate import MOLDINGS
from masonry import FITTINGS, LAYOUTS, SKINS
from plated import Drawing, carve
from relief import Layer, box, every
from remodel import Model
import pages as town
from setpiece import add_faces

#: The iron band of a portcullis: its rolled edges, and its rivets as domes.
BAND = Drawing({"83_2": (Layer(every(box(-9, .4, 73, 3.2), box(-9, 12.8, 73, 15.6)), 2.2, town.IRON),)}, domes={"83_2": ("83_2", tuple((x, 8, 1.7, 1.7, 5.5) for x in (6, 32, 57.5)))})


def arch(shell):
    """The harbor arch: its stones worn round, its keystone carved with the crowned fist."""
    return house(shell, SKINS, fittings=FITTINGS, crease=40, deep=0.0, wear=.3, stones=LAYOUTS)


def domed_gate(shell):
    """The harbor gate: its dome rounded, its emblems built, moldings between brick, stone and emblem."""
    shell.page = np.where(shell.page == "86_1", "90_5", shell.page)
    return house(shell, SKINS, fittings=FITTINGS, frames=[MOLDINGS[2], ("coping", ("90_1",), ("90_5",), (6, 7))], crease=55, deep=0.0, wear=.2, stones=LAYOUTS)


def portcullis(shell):
    """A portcullis: squared timbers with worn corners through an iron band, riveted on both faces."""
    model, shell = Model(), settled(shell)
    add_faces(model, shell.on("132_0").split(70).softened(1, .4, 24), 30)
    carve(model, shell.on("83_2"), BAND, 6.0, (3, 2, 2, 2))
    return model


MODELS = {"hbarch": arch, "hbgate": domed_gate, "hbgate1": portcullis, "hbgate2": portcullis}
