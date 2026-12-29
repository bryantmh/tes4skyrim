"""Same-named plugins from different Data folders convert side by side.

See: docs/commentary/asset_convert_mod_ingest.md#same-named-plugins
"""
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import version
from asset_convert.sources import bsa_extract, source_registry
from convert_cli import build_parser, selected_steps
from output_layout import asset_root, plugin_out_root, record_dir


def _install(tmp_path, name, files):
    """A fake game Data folder holding empty `files`."""
    data = tmp_path / name / 'Data'
    data.mkdir(parents=True)
    for f in files:
        (data / f).write_bytes(b'x')
    return data


def _two_copies(tmp_path):
    """An export root with New Vegas registered BEFORE Fallout 3, both holding Fallout3.esm."""
    export = tmp_path / 'export'
    export.mkdir()
    nv = _install(tmp_path, 'Fallout New Vegas', ['Fallout3.esm', 'FalloutNV.esm'])
    fo3 = _install(tmp_path, 'Fallout 3 goty', ['Fallout3.esm'])
    source_registry.add_directory(export, str(nv))
    source_registry.add_directory(export, str(fo3))
    return export, nv, fo3


def test_real_fallout3_install_finds_its_fallout_archives(tmp_path):
    """Fallout 3 names its base archives after the game, not the plugin."""
    data = _install(tmp_path, 'Fallout 3 goty',
                    ['Fallout3.esm', 'Fallout - Meshes.bsa', 'Fallout - Textures.bsa'])
    names = [b.name for b in bsa_extract.get_bsa_files(data, 'Fallout3.esm')]
    assert names == ['Fallout - Meshes.bsa', 'Fallout - Textures.bsa']


def test_new_vegas_owns_the_ttw_main_archive_last(tmp_path):
    """Read after every base archive, so its files win, and never again by its own plugin."""
    data = _install(tmp_path, 'Fallout New Vegas',
                    ['TaleOfTwoWastelands - Main.bsa', 'Update.bsa', 'Fallout - Meshes.bsa'])
    names = [b.name for b in bsa_extract.get_bsa_files(data, 'FalloutNV.esm')]
    assert names == ['Fallout - Meshes.bsa', 'Update.bsa', 'TaleOfTwoWastelands - Main.bsa']
    assert bsa_extract.get_bsa_files(data, 'TaleOfTwoWastelands.esm') == []


def test_new_vegas_without_ttw_reads_its_own_archives(tmp_path):
    """A plain install has no such archive and is unaffected."""
    data = _install(tmp_path, 'Fallout New Vegas', ['Update.bsa', 'Fallout - Meshes.bsa'])
    names = [b.name for b in bsa_extract.get_bsa_files(data, 'FalloutNV.esm')]
    assert names == ['Fallout - Meshes.bsa', 'Update.bsa']


def test_a_same_named_esp_loader_leaves_the_archives_to_its_esm(tmp_path):
    """TamRes.esp is TamRes.esm's empty BSA loader: one TamRes.bsa can ship, so the .esm alone claims them."""
    data = _install(tmp_path, 'Oblivion', ['TamRes.esm', 'TamRes.esp', 'TamRes - Meshes.bsa'])
    assert [b.name for b in bsa_extract.get_bsa_files(data, 'TamRes.esm')] == ['TamRes - Meshes.bsa']
    assert bsa_extract.get_bsa_files(data, 'TamRes.esp') == []


def test_any_archive_named_after_the_plugin_is_claimed(tmp_path):
    """Oblivion loads `<stem>` + space, hyphen or underscore + anything: the update pack's Complement archive."""
    data = _install(tmp_path, 'Oblivion', ['TamRes.esm', 'TamRes - Meshes.bsa', 'TamRes - Complement v2_5.bsa',
                                           'TamResOther.bsa'])
    assert [b.name for b in bsa_extract.get_bsa_files(data, 'TamRes.esm')] == [
        'TamRes - Meshes.bsa', 'TamRes - Complement v2_5.bsa']


def test_the_longest_plugin_name_owns_an_archive(tmp_path):
    """`TamRes_LandscapeResource.bsa` starts with `TamRes_` too, but it is the landscape plugin's own."""
    data = _install(tmp_path, 'Oblivion', ['TamRes.esm', 'TamRes_LandscapeResource.esm',
                                           'TamRes_LandscapeResource.bsa', 'TamRes - Landscape.bsa'])
    assert [b.name for b in bsa_extract.get_bsa_files(data, 'TamRes.esm')] == ['TamRes - Landscape.bsa']
    assert [b.name for b in bsa_extract.get_bsa_files(data, 'TamRes_LandscapeResource.esm')] == [
        'TamRes_LandscapeResource.bsa']


def test_archive_tables_match_any_case_of_the_plugin_name(tmp_path):
    """Every table key is in the lowercase form the lookup uses, so no row is dead.

    See: docs/plans/source_view.md#case-and-linux
    """
    tables = (bsa_extract._EXTRA_BSA_BASES, bsa_extract._MERGED_DLC_BSA_BASES)
    assert all(key == key.lower() for table in tables for key in table)
    data = _install(tmp_path, 'Arktwend', ['Morrowind.bsa', 'Tribunal.bsa'])
    names = [b.name for b in bsa_extract.get_bsa_files(data, 'Arktwend_English.esm')]
    assert names == ['Morrowind.bsa', 'Tribunal.bsa']


def test_selected_folder_wins_over_registration_order(tmp_path):
    """The selected Data folder decides which copy converts."""
    export, nv, fo3 = _two_copies(tmp_path)
    source_registry.select_directory(str(fo3))
    assert source_registry.directory_for(export, 'Fallout3.esm') == str(fo3)
    source_registry.select_directory(str(nv))
    assert source_registry.directory_for(export, 'Fallout3.esm') == str(nv)


def test_home_wins_when_the_selected_folder_lacks_the_plugin(tmp_path):
    """A master outside the selected folder resolves to its home, not the first registered."""
    export, _nv, fo3 = _two_copies(tmp_path)
    source_registry.select_directory(str(fo3))
    source_registry.claim_home(export, 'Fallout3.esm')
    source_registry.select_directory(str(tmp_path / 'elsewhere'))
    assert source_registry.directory_for(export, 'Fallout3.esm') == str(fo3)


def test_a_plugins_masters_come_from_beside_it(tmp_path, monkeypatch):
    """With another game selected, a New Vegas plugin took the GOTY Fallout3.esm for its master."""
    export, nv, fo3 = _two_copies(tmp_path)
    monkeypatch.setenv(source_registry.SELECTED_DIR_ENV, str(fo3))
    source_registry.claim_home(export, 'Fallout3.esm')
    monkeypatch.setenv(source_registry.SELECTED_DIR_ENV, str(tmp_path / 'Oblivion'))
    source_registry.select_shared_directory(export, ['FalloutNV.esm'])
    assert source_registry.directory_for(export, 'Fallout3.esm') == str(nv)


def test_second_copy_gets_its_own_export_and_output_folders(tmp_path):
    """The home keeps the plain folders; the other copy gets `<plugin> (<install>)`."""
    export, nv, fo3 = _two_copies(tmp_path)
    out = tmp_path / 'output'
    source_registry.select_directory(str(fo3))
    source_registry.claim_home(export, 'Fallout3.esm')
    assert record_dir(export, 'Fallout3.esm') == export / 'Fallout3.esm'
    assert plugin_out_root(out, 'Fallout3.esm', export) == out / 'Fallout3.esm'

    source_registry.select_directory(str(nv))
    variant = 'Fallout3.esm (Fallout New Vegas)'
    assert record_dir(export, 'Fallout3.esm') == export / variant
    assert asset_root(export, 'Fallout3.esm') == export / variant
    assert plugin_out_root(out, 'Fallout3.esm', export) == out / variant
    assert Path(variant).stem == 'Fallout3'


def test_a_pinned_home_never_moves(tmp_path):
    """A later run from another folder cannot take over the plain folders."""
    export, nv, fo3 = _two_copies(tmp_path)
    source_registry.select_directory(str(fo3))
    source_registry.claim_home(export, 'Fallout3.esm')
    source_registry.select_directory(str(nv))
    source_registry.claim_home(export, 'Fallout3.esm')
    assert source_registry.home_directory(export, 'Fallout3.esm') == str(fo3)


def test_dots_in_the_install_name_keep_the_plugin_stem(tmp_path):
    """The variant folder's stem stays the plugin's, so its asset namespace does too."""
    export = tmp_path / 'export'
    export.mkdir()
    a = _install(tmp_path, 'Game', ['X.esm'])
    b = _install(tmp_path, 'Game v1.2', ['X.esm'])
    source_registry.select_directory(str(a))
    source_registry.claim_home(export, 'X.esm')
    source_registry.select_directory(str(b))
    folder = source_registry.asset_root_name(export, 'X.esm')
    assert folder == 'X.esm (Game v1 2)'
    assert Path(folder).stem == 'X'


def test_copies_lists_every_folder_home_first(tmp_path):
    """Each copy is listed with the folder it converts into."""
    export, nv, fo3 = _two_copies(tmp_path)
    source_registry.select_directory(str(fo3))
    source_registry.claim_home(export, 'Fallout3.esm')
    assert source_registry.copies(export, 'Fallout3.esm') == [
        (str(fo3), 'Fallout3.esm'),
        (str(nv), 'Fallout3.esm (Fallout New Vegas)')]
    assert source_registry.copies(export, 'FalloutNV.esm') == [(str(nv), 'FalloutNV.esm')]


def test_same_named_archive_from_another_folder_re_extracts(tmp_path, monkeypatch):
    """A cached archive is only reused when it came from the same path."""
    monkeypatch.setattr(bsa_extract, 'list_entries',
                        lambda _path: ('zlib', False, [('meshes\\a.nif', 1, 0, False)]))
    first = _install(tmp_path, 'A', ['Fallout - Meshes.bsa']) / 'Fallout - Meshes.bsa'
    second = _install(tmp_path, 'B', ['Fallout - Meshes.bsa']) / 'Fallout - Meshes.bsa'
    out = tmp_path / 'export'
    assert not bsa_extract.extract_bsa(first, out, source_name='P.esm')['skipped_cached']
    assert bsa_extract.extract_bsa(first, out, source_name='P.esm')['skipped_cached']
    assert not bsa_extract.extract_bsa(second, out, source_name='P.esm')['skipped_cached']


def test_selected_steps():
    """The default run leaves out zip packing; an --*-only flag runs that step, then the pack if it writes assets."""
    assert 'pack_zip' not in selected_steps(build_parser().parse_args([]))
    assert selected_steps(build_parser().parse_args(['--meshes-only'])) == ['meshes', 'pack_bsa', 'remaster']
    assert selected_steps(build_parser().parse_args(['--export-only'])) == ['export']
    assert selected_steps(build_parser().parse_args(['--lod-only'])) == ['lod']
    assert selected_steps(build_parser().parse_args(
        ['--build-morrowind-patch', 'D:/MW/Data Files'])) == [
            'export', 'meshes', 'creatures', 'import', 'sounds', 'scripts', 'pack_bsa', 'remaster']
    args = build_parser().parse_args(['--data-dir', 'D:/X/Data', '-f', 'A.esm'])
    assert args.data_dir == 'D:/X/Data'


def test_reading_from_is_this_thread_only(tmp_path):
    """`reading_from` resolves against its folder inside the block and leaves the process's selection alone."""
    export, nv, fo3 = _two_copies(tmp_path)
    source_registry.select_directory(str(fo3))
    with source_registry.reading_from(str(nv)):
        assert source_registry.directory_for(export, 'Fallout3.esm') == str(nv)
        assert os.environ[source_registry.SELECTED_DIR_ENV] == str(fo3)
    assert source_registry.directory_for(export, 'Fallout3.esm') == str(fo3)


def test_each_copy_keeps_its_own_conversion_history(tmp_path, monkeypatch):
    """Converting the home copy never makes the other install's copy read as converted, and back."""
    export, nv, fo3 = _two_copies(tmp_path)
    monkeypatch.setattr(version, 'EXPORT_DIR', export)
    monkeypatch.setattr(version, 'STATE_FILE', tmp_path / 'state.json')
    source_registry.select_directory(str(fo3))
    source_registry.claim_home(export, 'Fallout3.esm')
    version.record_step_run('scripts', 'Fallout3.esm', '0.9')
    with source_registry.reading_from(str(nv)):
        assert version.steps_run_at('Fallout3.esm') == {}
        version.record_step_run('scripts', 'Fallout3.esm', '0.8')
        assert version.steps_run_at('Fallout3.esm') == {'scripts': '0.8'}
    assert version.steps_run_at('Fallout3.esm') == {'scripts': '0.9'}
