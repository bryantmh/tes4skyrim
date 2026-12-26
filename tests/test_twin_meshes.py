"""An import that names a twin mesh finds the ones the output folder lacks."""

from asset_convert.nif import twin_meshes
from asset_convert.sources import output_files

BOX = 'tes4/dungeons/trigzone02'


def _plugin(tmp_path, *models):
    """An output folder whose plugin names `models` and which ships the plain trigger box mesh."""
    records = b''.join(b'MODL' + len(m).to_bytes(2, 'little') + m.encode() + b'\x00' for m in models)
    (tmp_path / 'A.esm').write_bytes(b'TES4' + records)
    mesh = tmp_path / 'meshes' / (BOX + '.nif')
    mesh.parent.mkdir(parents=True)
    mesh.write_bytes(b'nif')
    output_files.forget()
    return tmp_path


def test_a_named_twin_without_its_mesh_is_missing(tmp_path):
    """The twin of a shipped mesh is missing until it is written; one whose own mesh is not shipped is not listed."""
    out = _plugin(tmp_path, 'tes4\\Dungeons\\TrigZone02_actorzone.NIF', 'tes4\\other_moved.nif', 'tes4\\plain.nif')
    assert twin_meshes.missing_twins('A.esm', out) == [BOX + '_actorzone.nif']
    (out / 'meshes' / (BOX + '_actorzone.nif')).write_bytes(b'nif')
    output_files.forget()
    assert not twin_meshes.missing_twins('A.esm', out)
