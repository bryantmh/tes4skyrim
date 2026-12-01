"""Instance builds drop the plugin and archive copies earlier builds of other mods left behind."""
import os

from tools.live import test_instance


def test_root_copies_this_build_did_not_place_are_removed(tmp_path):
    """A copied archive from an earlier mod goes; placed root files and anything below the root stay."""
    data = tmp_path / 'Data'
    (data / 'meshes').mkdir(parents=True)
    for name in ('Skyrim.esm', 'Oblivion.esm', 'Oblivion.bsa', 'FalloutNV.esm', 'FalloutNV - Part 2.bsa',
                 'meshes/a.nif', 'readme.txt'):
        (data / name).write_bytes(b'x')
    placed = {os.path.normcase(str(data / n)) for n in ('Skyrim.esm', 'Oblivion.esm', 'Oblivion.bsa')}
    test_instance.drop_unbuilt_root_files(str(data), placed)
    assert sorted(p.name for p in data.iterdir()) == ['Oblivion.bsa', 'Oblivion.esm', 'Skyrim.esm', 'meshes',
                                                       'readme.txt']
    assert (data / 'meshes' / 'a.nif').exists()
