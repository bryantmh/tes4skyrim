"""An Oblivion-format arrow gets Skyrim's length, and a flight mesh of one free body.

See: docs/commentary/asset_convert_arrows.md
"""

import io

import pytest

from asset_convert.character import arrow_meshes
from asset_convert.nif.nif_converter import convert_nif
from asset_convert.nif.nifcore import NifFormat
from asset_convert.sources import source_files
from tes5_import.record_types import arrow_flight
from tes5_import.record_types.thrown_morrowind import arrow_projectile

_IRON = 'export/Oblivion.esm/meshes/weapons/iron/arrow.nif'


def _read(path) -> NifFormat.Data:
    """A converted NIF."""
    data = NifFormat.Data()
    data.read(io.BytesIO(path.read_bytes()))
    return data


def _names(data) -> set:
    """Every block name of the first root's tree."""
    return {bytes(getattr(b, 'name', b'') or b'').rstrip(b'\0') for b in data.roots[0].tree()}


@pytest.fixture(scope='module')
def iron(tmp_path_factory):
    """The converted iron arrow and its flight mesh."""
    if not source_files.exists(_IRON):
        pytest.skip('no Oblivion.esm export')
    out = tmp_path_factory.mktemp('arrow') / 'arrow.nif'
    assert not convert_nif(_IRON, str(out))['error']
    return _read(out), _read(out.with_name('arrow_flight.nif'))


def test_the_nock_lies_where_the_hand_closes(iron):
    """Both meshes reach 58.23 units behind the tip, as Skyrim's iron arrow does."""
    for data in iron:
        ends = [min(v.y for v in b.data.vertices) for b in data.roots[0].tree()
                if isinstance(b, NifFormat.NiTriShape) and b'Quiver' not in bytes(b.name) and b.data.num_vertices == 221]
        assert ends == [pytest.approx(-arrow_meshes.SKYRIM_NOCK, abs=0.01)]


def test_the_flight_mesh_is_one_free_body(iron):
    """No quiver, joint, Prn or inventory marker flies; the quiver stays on the item."""
    item, flight = iron
    assert b'ArrowQuiver' in _names(item) and not _names(flight) & {b'ArrowQuiver', b'Prn', b'INV'}
    blocks = list(flight.roots[0].tree())
    assert sum(isinstance(b, NifFormat.bhkRigidBody) for b in blocks) == 1
    assert not any(isinstance(b, NifFormat.bhkConstraint) for b in blocks)
    assert [b.integer_data for b in blocks if isinstance(b, NifFormat.BSXFlags)] == [195]


def test_only_an_arrow_hung_on_the_quiver_flies_as_a_twin(tmp_path):
    """The projectile's model is the twin for a source mesh whose Prn is Quiver, else the ammo's own."""
    (tmp_path / 'arrow.nif').write_bytes(b'Prn\x06\x00\x00\x00Quiver')
    (tmp_path / 'bolt.nif').write_bytes(b'\x0b\x00\x00\x00ArrowQuiver')
    arrow, bolt = ({'Model.MODL': name} for name in ('Arrow.nif', 'Bolt.nif'))
    assert arrow_flight.index_arrow_models([arrow, bolt], [str(tmp_path)]) == 1
    assert arrow_flight.projectile_model(arrow).endswith('Arrow_flight.nif')
    assert arrow_flight.projectile_model(bolt).endswith('Bolt.nif')


def test_a_projectile_carries_the_name_its_take_prompt_needs():
    """The arrow's name is written before the model; a nameless one has no FULL."""
    named = arrow_projectile('Arrow1Iron', 'a.nif', 1.0, 0x800, name='Iron Arrow')
    assert b'FULL\x0b\x00Iron Arrow\x00MODL' in named
    assert b'FULL' not in arrow_projectile('Arrow1Iron', 'a.nif', 1.0, 0x800)
