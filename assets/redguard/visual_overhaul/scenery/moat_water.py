"""The moat's water brought up to its new walls: Redguard's own pieces of it, with the squares the straight channel added.

The converter draws a stream on a grid as wide as Redguard's painted water, whose edge is stepped where the walls now run
straight. The widened pieces are models of the mod; its plugin gives them to the activators of the converted ones.
See: docs/commentary/assets_redguard_visual_overhaul.md#moat-water
"""
from dataclasses import dataclass

import numpy as np
from scipy.spatial import cKDTree
import shapely

from asset_convert.nif.sse_nif import NifFormat, read_nif
from asset_convert.nif.water_surface import HAVOK_SCALE, Surface, water_nif
from scenery.moat import CELL, REACH, built, channel, land_at
from terrain import fields, records
from tes4_export.redguard_formats import WLD_CELL
from tes4_export.redguard_streams import BED, DEEP, LIFT, NODE

#: How the converter names the activators of the island's streams, and what the mod calls their models here.
STREAM, MODEL = "RGWater_island_stream", "moatwater"
#: How far under the walls the water goes on, so that its edge is never seen.
UNDER = NODE
#: How many of a piece's points its texture is carried on from.
NEAREST = 12
#: The corners of a square of water, as steps of the grid, the way round that faces up.
CORNERS = np.array([(0, 0), (1, 0), (1, 1), (0, 1)])


@dataclass
class Piece:
    """One model of water: its activator's name, where it stands, and its surface about that place."""

    name: str
    at: np.ndarray
    surface: Surface

    def nodes(self):
        """The grid place of each of its points."""
        return np.round((self.surface.points + self.at)[:, :2] / NODE).astype(int)


def surface_of(path):
    """The Surface that `water_nif` wrote to `path`."""
    blocks = read_nif(str(path)).blocks
    data = next(block for block in blocks if isinstance(block, NifFormat.NiTriShapeData))
    boxes = []
    for placed in (block for block in blocks if isinstance(block, NifFormat.bhkConvexTransformShape)):
        x, y, z, wide, long, half = (value * HAVOK_SCALE for value in (
            placed.transform.m_14, placed.transform.m_24, placed.transform.m_34, *(getattr(placed.shape.dimensions, axis) for axis in "xyz")))
        boxes.append((x, y, z + half, wide, long, 2 * half))
    return Surface(np.array([(v.x, v.y, v.z) for v in data.vertices]), np.array([(uv.u, uv.v) for uv in data.uv_sets[0]]),
                   np.array([color.a for color in data.vertex_colors]), np.array([(t.v_1, t.v_2, t.v_3) for t in data.triangles]), boxes)


def pieces(export):
    """The Pieces of the island's streams, as the converter exported them."""
    models = {own["FormID"]: (own["EditorID"], own["Model.MODL"].replace(2 * chr(92), "/").replace(chr(92), "/"))
              for own in map(fields, records(export, "ACTI")) if own["EditorID"].startswith(STREAM)}
    out = []
    for own in map(fields, records(export, "REFR")):
        if own.get("NAME") in models:
            name, path = models[own["NAME"]]
            out.append(Piece(name, np.array([float(own[f"Pos{axis}"]) for axis in "XYZ"]), surface_of(export / "_generated/meshes" / path)))
    return out


def squares_of(piece):
    """{(column, row)} of the grid squares a piece covers."""
    return set(map(tuple, piece.nodes()[piece.surface.triangles].min(1).tolist()))


def dry(found):
    """The (n, 2) grid squares of the channel by the walls that no piece of `found` covers."""
    walls, water = built(), channel()
    region = water.intersection(walls.buffer(REACH)).union(walls.intersection(water.buffer(UNDER)))
    low = np.floor(np.array(region.bounds).reshape(2, 2) / NODE).astype(int)
    columns, rows = (axis.ravel() for axis in np.meshgrid(*(np.arange(a, b + 1) for a, b in low.T)))
    held = shapely.area(shapely.intersection(region, shapely.box(*(axis * NODE for axis in (columns, rows, columns + 1, rows + 1))))) > 1
    wet = set().union(*map(squares_of, found))
    return np.array([square for square in zip(columns[held].tolist(), rows[held].tolist()) if square not in wet], int).reshape(-1, 2)


def widened(piece, squares):
    """The surface of `piece` with more `squares` of the grid; its level, texture and volume go on as they are beside them."""
    surface, nodes = piece.surface, piece.nodes()
    index = {node: i for i, node in reversed(list(enumerate(map(tuple, nodes.tolist()))))}
    corners = (squares[:, None] + CORNERS).reshape(-1, 2)
    fresh = np.array(sorted(set(map(tuple, corners.tolist())) - set(index)), int).reshape(-1, 2)
    index |= {tuple(node): len(nodes) + i for i, node in enumerate(fresh.tolist())}
    near = cKDTree(nodes).query(fresh, NEAREST)[1]
    uvs = [np.append(node, 1) @ np.linalg.lstsq(np.column_stack([nodes[own], np.ones(NEAREST)]), surface.uvs[own], rcond=None)[0]
           for node, own in zip(fresh, near)]
    places = fresh * NODE - piece.at[:2]
    quads = np.array([index[tuple(node)] for node in corners.tolist()]).reshape(-1, 4)
    boxes, side = list(surface.boxes), WLD_CELL / 2
    has = {tuple(np.floor((np.array(box[:2]) + piece.at[:2]) / WLD_CELL).astype(int).tolist()) for box in boxes}
    for square in sorted(set(map(tuple, np.floor(squares * NODE / WLD_CELL).astype(int).tolist())) - has):
        boxes.append((*((np.array(square) + .5) * WLD_CELL - piece.at[:2]), surface.points[:, 2].max(), side, side, BED + LIFT))
    return Surface(np.vstack([surface.points, np.column_stack([places, surface.points[near[:, 0], 2]])]), np.vstack([surface.uvs, *uvs]),
                   np.append(surface.alpha, np.zeros(len(fresh))), np.concatenate([surface.triangles, quads[:, [0, 1, 2]], quads[:, [0, 2, 3]]]), boxes)


def deepened(piece, surface, land, walls):
    """Give the points of `surface` by the `walls` the opacity of their depth over the `land`: the edge there is under stone."""
    places = surface.points + piece.at
    beside = shapely.contains_xy(walls, *places[:, :2].T)
    depth = np.clip((places[:, 2] - land_at(land, places[:, :2])) / (LIFT + BED), 0, 1)
    surface.alpha = np.where(beside, DEEP * depth, surface.alpha)


def moat_water(export, land):
    """{model: NIF bytes} of the moat's water on the `land` as the masonry has it."""
    found, out = pieces(export), {}
    more, walls = dry(found), built().buffer(REACH)
    cells = {tuple(np.floor((piece.at[:2] + 1) / CELL).astype(int).tolist()): i for i, piece in enumerate(found) if np.ptp(piece.surface.points[:, 2]) < BED}
    owners = np.array([cells[tuple(cell)] for cell in np.floor((more + .5) * NODE / CELL).astype(int).tolist()], int)
    for i, piece in enumerate(found):
        if shapely.contains_xy(walls, *(piece.nodes() * NODE).T).any():
            surface = widened(piece, more[owners == i]) if (owners == i).any() else piece.surface
            deepened(piece, surface, land, walls)
            out[piece.name.replace(STREAM, MODEL)] = water_nif(surface)
    return out
