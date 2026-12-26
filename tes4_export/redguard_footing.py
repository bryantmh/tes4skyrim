"""Structures Redguard stands a little over its ground, their feet carried down into it.

Redguard places many buildings and walls 4 to 20 units over flat land, which 320 x 200 hid. The reference, the land and
what hangs on the building keep their places; only the lowest points of the model go down.
See: docs/commentary/tes4_export_redguard.md#footing
"""

import json
from dataclasses import replace
from pathlib import Path

import numpy as np

from asset_convert.nif.render_shapes import nif_bytes, points_of, set_points, shapes_of
from asset_convert.nif.sse_nif import read_nif

from .redguard_scene import to_skyrim_dir, to_skyrim_point, transform

#: The file the export leaves for the Meshes step: {model name: {"foot": its lowest z, "drop": how far down}}.
TABLE = 'footings.json'
#: A foot clear of the land by less than the least is not seen; more than the most stands on something else.
LEAST_GAP, MOST_GAP = 4.0, 48.0
#: The least span of a foot, so that trunks, posts and small things stay as they are.
STRUCTURE = 150.0
#: How far under the land a lowered foot ends.
BURIED = 4.0
#: Points this near the lowest one are the foot.
BAND = 2.0


def ground_at(heights: np.ndarray, x: np.ndarray, y: np.ndarray) -> np.ndarray:
    """The land under the points (x, y): `heights` is 513 x 513 vertices 128 apart from the southwest corner."""
    at = np.clip(np.stack([x, y]) / 128 + 256, 0, heights.shape[0] - 1.001)
    (i, j), (fx, fy) = at.astype(int), at - at.astype(int)
    south = heights[j, i] * (1 - fx) + heights[j, i + 1] * fx
    north = heights[j + 1, i] * (1 - fx) + heights[j + 1, i + 1] * fx
    return south * (1 - fy) + north * fy


def footings(library, scene: str, heights: np.ndarray) -> dict:
    """{model name: {"foot", "drop"}} of the scene's structures whose whole foot stands clear of its land."""
    out = {}
    for item in library.scene(scene).statics:
        name = item.model.split('.')[0].strip().upper()
        model = None if name.startswith('BOAT') else library.model(scene, name)
        if model is None or not model.vertices or abs(to_skyrim_dir(transform((0, 1, 0), item.rotation))[2]) < .999:
            continue
        points = np.array([to_skyrim_dir(transform(v, item.rotation)) for v in model.vertices]) + to_skyrim_point(item.position)
        foot = points[points[:, 2] < points[:, 2].min() + BAND]
        gap = foot[:, 2] - ground_at(heights, foot[:, 0], foot[:, 1])
        if np.ptp(foot[:, :2], axis=0).max() < STRUCTURE or gap.min() <= LEAST_GAP or gap.max() > MOST_GAP:
            continue
        drop = max(float(gap.max()) + BURIED, out.get(name, {}).get('drop', 0.0))
        out[name] = {'foot': -max(v[1] for v in model.vertices), 'drop': round(drop, 1)}
    return out


def sunk(model, footing: dict):
    """`model` (Redguard's axes, y down) with its foot `footing['drop']` lower."""
    foot = -footing['foot'] - BAND
    return replace(model, vertices=[(x, y + footing['drop'], z) if y > foot else (x, y, z) for x, y, z in model.vertices])


def write_table(assets: Path, table: dict) -> None:
    """Leave `table` where the Meshes step finds it."""
    assets.mkdir(parents=True, exist_ok=True)
    (assets / TABLE).write_text(json.dumps(table, indent=1, sort_keys=True), encoding='utf-8')


def _sink_nif(path: Path, footing: dict) -> bool:
    """Lower the foot of the render shapes of the NIF at `path`; False when it already reaches down."""
    data = read_nif(path.read_bytes())
    shapes = list(shapes_of(data))
    lowest, end = min(points_of(shape)[:, 2].min() for shape in shapes), footing['foot'] - footing['drop']
    if lowest < end + BAND:
        return False
    foot = max(lowest, footing['foot'])
    for shape in shapes:
        points = points_of(shape)
        points[points[:, 2] < foot + BAND, 2] -= foot - end
        set_points(shape, points)
    path.write_bytes(nif_bytes(data))
    return True


def sink_overrides(folder: Path, assets: Path) -> list:
    """Lower the feet of the visual overhaul's own meshes in the mod `folder`; the paths written, none for an older export."""
    table = json.loads((assets / TABLE).read_text(encoding='utf-8')) if (assets / TABLE).is_file() else {}
    written = [path for path in sorted((Path(folder) / 'meshes' / 'redguard').rglob('*.nif'))
               if path.stem.upper() in table and _sink_nif(path, table[path.stem.upper()])]
    print(f'  Feet carried down into the land: {len(written)} overhaul meshes')
    return [path.relative_to(folder).as_posix() for path in written]
