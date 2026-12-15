"""Writing a split body mesh and reading it back.

See: docs/commentary/asset_convert_armor.md#body-slot-layout
"""

import os

import numpy as np
import pytest

from asset_convert.character.body_slots import skin_bytes, slot_shapes, vertex_arrays, write_split_mesh
from asset_convert.character.wrap_mesh import iter_skinned_geoms, read_nif


@pytest.mark.skipif(skin_bytes('malebody_0.nif') is None, reason='vanilla Skyrim meshes unavailable')
def test_split_body_round_trips(tmp_path):
    """The legs file of malebody_0 reads back with each vertex's position and UV taken from vanilla."""
    rel = write_split_mesh(tmp_path, 'malebody', 0, 'legs')
    data = read_nif(os.path.join(tmp_path, *rel.split(chr(92))).replace(os.sep, '/'))
    written = [vertex_arrays(shape) for shape, _skel in iter_skinned_geoms(data)]
    source = [ss.arrays for ss in slot_shapes('malebody_0.nif')]
    assert written
    for got in written:
        n = len(got['verts'])
        assert 0 < n < max(len(s['verts']) for s in source)
        assert got['uvs'].shape == (n, 2)
        pairs = np.hstack([got['verts'], got['uvs']]).astype(np.float32)
        vanilla = np.vstack([np.hstack([s['verts'], s['uvs']]) for s in source]).astype(np.float32)
        assert {tuple(r) for r in pairs.tolist()} <= {tuple(r) for r in vanilla.tolist()}
