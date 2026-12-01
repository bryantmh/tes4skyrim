"""The headless Fallout instance links only the game's own files.

See: docs/commentary/headless_fallout.md#instance
"""
from tools.live import fallout_instance as fi


def _data(tmp_path, *names):
    """A Data folder holding empty `names`."""
    for name in names:
        (tmp_path / name).write_bytes(b'x')
    return tmp_path


def test_an_undeployed_file_is_the_games_own(tmp_path):
    """A file no manifest lists is linked as it is."""
    data = _data(tmp_path, 'Update.bsa')
    assert fi.own_file(data, 'Update.bsa', {}, False) == data / 'Update.bsa'


def test_a_mods_file_is_never_linked(tmp_path):
    """A file another mod deployed gives way to the shipped one, or to nothing."""
    data = _data(tmp_path, 'A.bsa', 'B.bsa', 'B.bsa.vortex_backup')
    deployed = {'a.bsa': 'some mod', 'b.bsa': 'some mod'}
    assert fi.own_file(data, 'A.bsa', deployed, False) is None
    assert fi.own_file(data, 'B.bsa', deployed, False) == data / 'B.bsa.vortex_backup'


def test_ttw_is_the_games_own_unless_vanilla(tmp_path):
    """TTW's copy is taken by default, the shipped one under --vanilla."""
    data = _data(tmp_path, 'FalloutNV.esm', 'FalloutNV.esm.vortex_backup')
    deployed = {'falloutnv.esm': fi.TTW_SOURCE}
    assert fi.own_file(data, 'FalloutNV.esm', deployed, False) == data / 'FalloutNV.esm'
    assert fi.own_file(data, 'FalloutNV.esm', deployed, True) == data / 'FalloutNV.esm.vortex_backup'


def test_the_archive_list_puts_ttw_first_and_leaves_update_out(tmp_path, monkeypatch):
    """The written INI names the linked archives, TTW's first, and the adapter's own name."""
    monkeypatch.setattr(fi, 'ROOT', tmp_path)
    monkeypatch.setattr(fi, 'adapter_name', lambda: 'Some GPU')
    inst = fi.Instance(fi.GAMES['fnv'], 1)
    (inst.root / 'Data').mkdir(parents=True)
    _data(inst.root / 'Data', fi.TTW_ARCHIVE, fi.UPDATE_ARCHIVE, 'Fallout - Meshes.bsa')
    _data(inst.root, 'Fallout_default.ini', 'VeryHigh.ini')
    fi.write_profile(inst, ['FalloutNV.esm'])
    text = (inst.my_games / 'Fallout.ini').read_text()
    assert 'SArchiveList=%s, Fallout - Meshes.bsa\n' % fi.TTW_ARCHIVE in text
    assert 'sD3DDevice="Some GPU"' in text and 'bAlwaysActive=1' in text
