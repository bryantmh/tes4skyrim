"""Path-toggling bases people walk on: a lowered drawbridge or raised stair must not cut the navmesh it carries.

See: docs/commentary/tes5_import_navmesh.md#a-path-toggle-that-is-a-floor
"""

import os
from collections import defaultdict

import numpy as np

from asset_convert.collision.collision_extract import read_nif_data
from asset_convert.collision.end_pose import carries
from asset_convert.sources import source_files

from ..navmesh.world import rot_matrix
from .obstacles import path_toggling, set_floor_bases
from .text_reader import get_float, get_int, get_str


def _linked_points(pgrds: list, refs: dict) -> dict:
    """{base FormID: [its linked path points in the model's space]}; `refs` is {REFR FormID: record}."""
    out = defaultdict(list)
    for grid in pgrds:
        for i in range(get_int(grid, 'RefMapCount')):
            ref = refs.get(get_str(grid, f'RefMap[{i}].Reference').upper())
            if ref is None:
                continue
            turn = rot_matrix(*(get_float(ref, k) for k in ('RotX', 'RotY', 'RotZ'))).T
            origin = np.array([get_float(ref, k) for k in ('PosX', 'PosY', 'PosZ')])
            j = 0
            while f'RefMap[{i}].Point[{j}]' in grid:
                k = get_int(grid, f'RefMap[{i}].Point[{j}]')
                at = np.array([get_float(grid, f'Point[{k}].{a}') for a in 'XYZ'])
                out[get_str(ref, 'NAME').upper()].append(turn @ (at - origin) / (get_float(ref, 'XSCL.Scale') or 1.0))
                j += 1
    return out


def _mesh(model: str, roots: list):
    """The parsed source mesh from the first tree holding `model`, or None."""
    for root in roots:
        path = os.path.join(root, *model.lower().replace(chr(92), '/').split('/'))
        if source_files.exists(path):
            return read_nif_data(path)
    return None


def index_path_floors(by_type: dict, mesh_roots: list) -> int:
    """Record the path-toggling bases whose own linked path points stand on them; returns the count."""
    bases = {get_str(r, 'FormID').upper(): r for r in path_toggling(by_type)}
    refs = {get_str(r, 'FormID').upper(): r for r in by_type.get('REFR', [])
            if get_str(r, 'NAME').upper() in bases}
    floors = set()
    for base, points in _linked_points(by_type.get('PGRD', []) if refs else [], refs).items():
        data = _mesh(get_str(bases[base], 'Model.MODL'), mesh_roots)
        if data is not None and carries(data, points):
            floors.add(base)
    set_floor_bases(floors)
    return len(floors)
