"""The painted world map shipped for Enderal, and the clouds the LOD sweep must keep.

See: docs/commentary/enderal.md#world-map
"""
import struct

import pytest

from asset_convert.lod.sibling_lod import drop_staged_meshes
from asset_convert.nif.nifcore import NifFormat
from asset_convert.nif.sse_nif import read_nif
from tools.release import painted_map

#: Nehrim's MNAM: usable width and height, then its northwest and southeast cells.
MNAM = (2070, 2138, -66, 50, 30, -55)


@pytest.fixture
def area():
    """Where Nehrim's 2048 px picture lies."""
    return painted_map.picture_area(MNAM, (2048, 2048))


def test_the_picture_is_placed_by_mnam(area):
    """Its northwest corner is the NW cell's, and its size the picture's share of the usable size."""
    assert (area.west, area.north) == (-66 * 4096, 50 * 4096)
    assert area.east == pytest.approx((-66 + 96 * 2048 / 2070) * 4096)
    assert area.south == pytest.approx((50 - 105 * 2048 / 2138) * 4096)


def test_every_shape_has_what_the_engine_draws(area):
    """Segments (else closing the map crashes), tangents (else it is hidden), and small vertices under its scale."""
    root = read_nif(painted_map.map_tile(area, r'Data\textures\map\nehrimworldspace.dds')).roots[0]
    shapes = [node.children[0] for node in root.children]
    assert len(shapes) == 2
    for shape in shapes:
        assert isinstance(shape, NifFormat.BSSegmentedTriShape) and shape.num_segments == 1
        assert shape.data.has_normals and [t.x for t in shape.data.tangents] == [1.0] * 4
        assert max(abs(v) for vert in shape.data.vertices for v in (vert.x, vert.y)) <= painted_map.CELL
    picture = shapes[1]
    assert picture.data.vertices[0].x * picture.scale + picture.translation.x == pytest.approx(area.west)
    assert picture.data.vertices[3].y * picture.scale + picture.translation.y == pytest.approx(area.north)


def test_the_grid_has_one_full_tile(area, tmp_path):
    """The tile under the picture's center is the map, the rest are empty, and an older grid's tiles go."""
    (tmp_path / 'World.32.0.0.bto').write_bytes(b'old')
    painted_map._write_tiles(tmp_path, 'World', area, struct.unpack('<2hI', struct.pack('<2hI', -96, -64, 128)), b'map')
    tiles = {f.name: f.read_bytes() for f in tmp_path.iterdir()}
    assert len(tiles) == 16 and [n for n, data in tiles.items() if data == b'map'] == ['World.32.-32.-32.bto']


def test_the_sweep_keeps_every_games_clouds(tmp_path):
    """Clouds of any namespace survive a sweep that drops staged meshes beside them."""
    kept = [tmp_path / 'meshes' / game / 'worldmapclouds' / 'world.nif' for game in ('nehrim', 'morrowind', 'tes4')]
    staged = tmp_path / 'meshes' / 'nehrim' / 'architecture' / 'house_far.nif'
    for path in (*kept, staged):
        path.parent.mkdir(parents=True)
        path.write_bytes(b'nif')
    assert drop_staged_meshes(tmp_path) == 1
    assert all(path.is_file() for path in kept) and not staged.exists()
