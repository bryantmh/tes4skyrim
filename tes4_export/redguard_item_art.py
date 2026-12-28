"""The model an item is held, dropped and shown as in the inventory, one for all three.

Redguard drew an item twice: a crude one for the world, and a detailed one for the inventory in `INVENTRY.ROB`.
See: docs/commentary/tes4_export_redguard.md#item-art
"""

import json
from dataclasses import replace
from pathlib import Path

import numpy as np

from .redguard_weapons import ITEM_SCENE, model_stem

#: How items are drawn: `world` and `own` choose the model, `size` and `over` lay an inventory model down.
ART = json.loads(Path(__file__).with_name('redguard_item_art.json').read_text(encoding='utf-8'))
#: `to_skyrim_dir` as a matrix: a model-space row vector times this has Skyrim's axes.
SKYRIM = np.array(((1, 0, 0), (0, 0, -1), (0, 1, 0)), float)
#: The share of a model's faces that must look one way for that way to be its front.
ONE_SIDED = .3


def item_model(library, index: int, fields: dict):
    """The Model of an item: as the world places it, else its game model, else its inventory model laid flat; None without any."""
    if str(index) in ART['world']:
        return library.model(*ART['world'][str(index)])
    game = model_stem(fields.get('game_object_file', ''))
    model = library.model(ITEM_SCENE, game) if game and str(index) not in ART['own'] else None
    if model is not None and model.vertices:
        return model
    drawn = model_stem(fields.get('inventory_object_file', ''))
    model = library.model(ART['scene'], drawn) if drawn else None
    return laid_flat(model, ART['size'][drawn], drawn in ART['over']) if model is not None and model.vertices else None


def laid_flat(model, size: float, over: bool = False):
    """`model` turned out of its display pose: longest side along Skyrim's y and `size` long, thinnest side and front up;
    `over` lays a model closed all round on its other side."""
    points = np.array(model.vertices, float) @ SKYRIM
    points -= (points.min(0) + points.max(0)) / 2
    ways = np.linalg.eigh(np.cov(points.T))[1].T
    turn = ways[[1, 2, 0]]
    if ((front(model, points) @ turn[2]) < 0) != over:
        turn[2] *= -1
    turn[0] *= np.sign(np.linalg.det(turn))
    points = squared(points @ turn.T)
    middle, long = (points.min(0) + points.max(0)) / 2, np.ptp(points, axis=0).max()
    placed = (points - middle) * size / long @ SKYRIM.T
    return replace(model, vertices=[tuple(v) for v in placed.tolist()], frames=[])


def squared(points):
    """Flat-lying `points` turned about the upright axis until they fill their box best, their longer side along y."""
    best, area = points, np.inf
    for angle in np.radians(np.arange(180)):
        turned = points @ np.array(((np.cos(angle), np.sin(angle), 0), (-np.sin(angle), np.cos(angle), 0), (0, 0, 1)))
        wide, long, _ = np.ptp(turned, axis=0)
        if long >= wide and wide * long < area * .999:
            best, area = turned, wide * long
    return best


def front(model, points):
    """The way most of a one-sided model's faces look, by area; zero for a model closed all round."""
    corners = np.array([points[face.vertices[:3]] for face in model.faces if len(face.vertices) > 2])
    cross = np.cross(corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0])
    whole = cross.sum(0)
    return whole if np.linalg.norm(whole) > ONE_SIDED * np.linalg.norm(cross, axis=1).sum() else np.zeros(3)
