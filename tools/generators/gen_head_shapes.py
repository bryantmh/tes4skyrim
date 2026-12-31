"""
Measure the head shapes of Skyrim's own people, the range converted faces are held to.

    python -m tools.generators.gen_head_shapes "references/Skyrim Meshes/meshes/actors/character/facegendata/facegeom"

Reads the prebuilt heads of the four human races under the folder given and writes
`asset_convert/generated/head_shapes_{male,female}.npz`: the average head, the features (principal components)
that hold 98% of how the heads differ, and how far each spreads.

See: docs/commentary/asset_convert_facegen.md#shape-range
"""

import argparse
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

from asset_convert.character.face_bake import positions
from asset_convert.character.face_range import table
from asset_convert.nif.nifcore import NifFormat
from asset_convert.nif.sse_nif import read_nif
from core.worker_budget import worker_count

#: How the head shape of a prebuilt human face is named, by gender: its start and the endings of the races.
_HEADS, _HUMANS = ('malehead', 'femalehead'), ('nord', 'imperial', 'breton', 'redguard')

#: The share of the heads' differences the features kept account for.
_KEPT = 0.98


def head_of(path: Path):
    """(female, vertices) of a prebuilt human head; None for any other."""
    for shape in read_nif(str(path)).roots[0].tree():
        name = shape.name.decode('latin-1').lower() if isinstance(shape, NifFormat.NiTriBasedGeom) else ''
        if name.startswith(_HEADS) and name.endswith(_HUMANS):
            return int(name.startswith(_HEADS[1])), positions(shape).astype(np.float32)
    return None


def measured(heads: np.ndarray) -> dict:
    """The table of (N,V,3) `heads`."""
    average = heads.mean(axis=0)
    _own, size, features = np.linalg.svd((heads - average).reshape(len(heads), -1), full_matrices=False)
    count = int(np.searchsorted(np.cumsum(size ** 2) / (size ** 2).sum(), _KEPT)) + 1
    return {'average': average.astype(np.float32), 'features': features[:count].astype(np.float16),
            'spreads': (size[:count] / np.sqrt(len(heads))).astype(np.float32)}


def main() -> None:
    """Write both genders' tables."""
    parser = argparse.ArgumentParser(description=__doc__.strip().splitlines()[0])
    parser.add_argument('folder', type=Path)
    with ProcessPoolExecutor(worker_count()) as pool:
        found = [head for head in pool.map(head_of, sorted(parser.parse_args().folder.rglob('*.nif')), chunksize=20) if head]
    for female in (0, 1):
        mine = [verts for sex, verts in found if sex == female]
        usual = np.bincount([len(verts) for verts in mine]).argmax()
        heads = np.unique(np.array([verts for verts in mine if len(verts) == usual]).round(3), axis=0).astype(np.float64)
        shapes = measured(heads)
        np.savez_compressed(table(female), **shapes)
        print(f"{table(female).name}: {len(heads)} heads, {len(shapes['spreads'])} features")


if __name__ == '__main__':
    main()
