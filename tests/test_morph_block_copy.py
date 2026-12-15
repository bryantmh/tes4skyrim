"""Morph-emulation clones keep their geometry's UV sets.

Under PyFFI the copier zeroed the 2-D uv_sets array, so every flipbook frame of a morphing mesh
(the Oblivion gates, exploding root pods) shipped untextured.

See: docs/commentary/asset_convert_nif_core.md#morph-clone-uvs
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from asset_convert.nif.morphs import copy_block_fields
from asset_convert.nif.nifcore import NifFormat


def _shape_data(uvs):
    """A NiTriShapeData with one UV set holding `uvs`."""
    data = NifFormat.NiTriShapeData()
    data.num_vertices = len(uvs)
    data.has_vertices = True
    data.vertices.update_size()
    data.num_uv_sets = 1
    data.has_uv = True
    data.uv_sets.update_size()
    for t, (u, v) in zip(data.uv_sets[0], uvs):
        t.u, t.v = u, v
    return data


def test_clone_keeps_uv_sets():
    """The copy holds the source's texture coordinates, in its own objects."""
    uvs = [(0.25, 0.5), (0.5, 0.5), (0.75, 1.0)]
    src = _shape_data(uvs)
    dst = NifFormat.NiTriShapeData()
    copy_block_fields(src, dst)
    assert [(t.u, t.v) for t in dst.uv_sets[0]] == uvs
    dst.uv_sets[0][0].u = 9.0
    assert src.uv_sets[0][0].u == 0.25
