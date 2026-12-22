"""Two-sided mesh collision: every face both ways with welding NONE, for the meshes that need it.

See: docs/commentary/asset_convert_collision.md#two-sided-collision
"""
import pytest

from asset_convert.nif.sse_nif import NifFormat
from asset_convert.collision import collision_falloutnv
from asset_convert.collision.cms import WELD_NONE, decode_cms, decode_cms_authored
from asset_convert.collision.cms_builder import build_cms_collision
from asset_convert.collision.collision_winding import authored_facing
from core.collision_options import TWO_SIDED_ENV_VAR, default_for_plugin

#: One down-facing quad, as random source winding leaves half a floor.
_QUAD = [((0.0, 0.0, 0.0), (0.0, 2.0, 0.0), (2.0, 0.0, 0.0)),
         ((2.0, 0.0, 0.0), (0.0, 2.0, 0.0), (2.0, 2.0, 0.0))]

#: A triangle wider than a chunk can hold, so it is stored as a big tri.
_BIG = [((0.0, 0.0, 5.0), (90.0, 0.0, 5.0), (0.0, 90.0, 5.0))]


def _z_signs(keyed):
    """Sorted z sign of each decoded triangle's normal."""
    out = []
    for _key, (a, b, c) in keyed:
        u = [b[i] - a[i] for i in range(3)]
        v = [c[i] - a[i] for i in range(3)]
        out.append(1 if u[0] * v[1] - u[1] * v[0] > 0 else -1)
    return sorted(out)


def _data(tris):
    """The CMS data built for `tris`."""
    return build_cms_collision(tris, [0] * len(tris), NifFormat).shape.data


@pytest.fixture
def two_sided(monkeypatch):
    """The toggle switched on."""
    monkeypatch.setenv(TWO_SIDED_ENV_VAR, '1')


@pytest.fixture
def one_sided(monkeypatch):
    """The toggle switched off, on a non-Fallout mesh."""
    monkeypatch.setenv(TWO_SIDED_ENV_VAR, '0')
    monkeypatch.setattr(collision_falloutnv, '_SOURCE', [False])


def test_every_face_ships_both_ways_without_welding(two_sided):
    """Each face and its reverse, welding type NONE, zero welding words."""
    data = _data(_QUAD + _BIG)
    assert _z_signs(decode_cms(data)) == [-1, -1, -1, 1, 1, 1]
    assert data.unknown_byte_1 == WELD_NONE
    assert all(int(w) == 0 for ch in data.chunks for w in ch.indices_2)
    assert all(int(bt.unknown_short_1) == 0 for bt in data.big_tris)


def test_the_authored_half_is_the_input_facing(two_sided):
    """The navmesh reads back exactly the facing the builder was given."""
    assert _z_signs(decode_cms_authored(_data(_QUAD + _BIG))) == [-1, -1, 1]


def test_fallout_is_two_sided_without_the_toggle(one_sided, monkeypatch):
    """An FO3/FNV source is always two-sided, as FNV collides it."""
    monkeypatch.setattr(collision_falloutnv, '_SOURCE', [True])
    assert _data(_QUAD).unknown_byte_1 == WELD_NONE


def test_other_meshes_stay_one_sided(one_sided):
    """With the toggle off, a mesh keeps one copy of each face and welding type 0."""
    data = _data(_QUAD)
    assert _z_signs(decode_cms(data)) == [-1, -1]
    assert data.unknown_byte_1 == 0
    assert len(decode_cms_authored(data)) == len(decode_cms(data))


def test_authored_normal_decides_the_facing():
    """A face against its stored normal is rewound; one without a normal keeps its winding."""
    up = (0.0, 0.0, 1.0)
    assert _z_signs([(0, t) for t in authored_facing(_QUAD, [up, up])]) == [1, 1]
    assert authored_facing(_QUAD, [None, None]) == _QUAD
    assert authored_facing(_QUAD, None) == _QUAD


@pytest.mark.parametrize('plugin, expected', [
    ('Oblivion.esm', False), ('C:/Data/knights.ESP', False), ('Nehrim.esm', False), ('', False),
    ('Better Cities Resources.esm', True), ('Morrowind_ob.esm', True), ('Some Mesh Pack', True)])
def test_everything_but_the_base_games_defaults_to_two_sided(plugin, expected):
    """A mod's winding is not trusted; Oblivion's own plugins and Nehrim stay one-sided."""
    assert default_for_plugin(plugin) is expected
