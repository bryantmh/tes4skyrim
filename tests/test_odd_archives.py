"""Downloads that are not what their names say: each is read, or refused with a reason the user can act on.

See: docs/commentary/asset_convert_mod_ingest.md#odd-archives
"""

import subprocess
import zipfile

import pytest

from asset_convert.sources import archive, mod_ingest, source_view
from core.gui import mods
from tools.validate.setup_boxes import SKYRIM_PLUGIN, plugin_bytes


def _pack(tmp_path, name, *options):
    """A small mod packed by 7-Zip as `name`."""
    mod = tmp_path / 'mod'
    (mod / 'textures').mkdir(parents=True, exist_ok=True)
    (mod / 'A.esp').write_bytes(plugin_bytes(masters=['Oblivion.esm']))
    (mod / 'textures' / 'a.dds').write_bytes(bytes(range(256)) * 400)
    out = tmp_path / name
    subprocess.run([str(archive.SEVENZIP_EXE), 'a', str(out), '.', *options], cwd=mod, check=True,
                   capture_output=True)
    return out


@pytest.mark.parametrize('name, options', [
    ('seven.zip', ['-t7z']), ('zip.7z', ['-tzip']), ('explorer.zip', ['-tzip', '-mm=Deflate64'])])
def test_archive_is_read_whatever_its_name_or_codec(tmp_path, name, options):
    """The content decides how an archive is opened."""
    path = _pack(tmp_path, name, *options)
    _manifest, masters = mods.inspect_mod(path)
    assert masters == {'A.esp': ['Oblivion.esm']}
    assert archive.extract_all(path, tmp_path / 'out') == 2
    assert archive.extract_one(path, 'textures/a.dds', tmp_path / 'one.dds').stat().st_size == 256 * 400


@pytest.mark.parametrize('options', [['-t7z', '-psecret'], ['-t7z', '-psecret', '-mhe=on'], ['-tzip', '-psecret']])
def test_password_is_named(tmp_path, options):
    """A passworded archive is refused before the add-a-mod dialog."""
    with pytest.raises(archive.ArchiveError, match='needs a password'):
        mods.inspect_mod(_pack(tmp_path, 'locked.7z', *options))


@pytest.mark.parametrize('kind', ['-t7z', '-tzip'])
def test_cut_off_download_says_download_again(tmp_path, kind):
    """Half an archive is reported as damaged."""
    path = _pack(tmp_path, 'half.7z', kind)
    path.write_bytes(path.read_bytes()[:path.stat().st_size // 2])
    with pytest.raises(archive.ArchiveError, match='half.7z is damaged or incomplete'):
        mods.inspect_mod(path)


def test_flipped_byte_in_a_zip_is_damage(tmp_path):
    """A zip whose list is fine but whose data is not fails with the same message."""
    path = tmp_path / 'bad.zip'
    with zipfile.ZipFile(path, 'w') as zf:
        zf.writestr('a.dds', b'x' * 1000)
    raw = bytearray(path.read_bytes())
    raw[500] ^= 0xFF
    path.write_bytes(raw)
    with pytest.raises(archive.ArchiveError, match='damaged'):
        archive.extract_all(path, tmp_path / 'out')


def test_archive_of_archives_names_what_it_holds(tmp_path):
    """Nothing to convert but another archive inside: say which one to unpack."""
    path = tmp_path / 'outer.zip'
    with zipfile.ZipFile(path, 'w') as zf:
        zf.writestr('Inner.7z', b'')
    with pytest.raises(mod_ingest.IngestError, match='Inner.7z'):
        mods.inspect_mod(path)


def test_skyrim_mod_is_refused(tmp_path):
    """A mod already made for Skyrim has nothing to convert."""
    path = tmp_path / 'sky.zip'
    with zipfile.ZipFile(path, 'w') as zf:
        zf.writestr('Sky.esp', SKYRIM_PLUGIN)
    with pytest.raises(mod_ingest.IngestError, match='already made for Skyrim'):
        mods.inspect_mod(path)


@pytest.mark.parametrize('as_zip', [True, False])
def test_a_moved_mod_says_what_to_do(tmp_path, as_zip):
    """A mod read in place names its missing file; one that is still there says nothing."""
    original = tmp_path / ('Mod.zip' if as_zip else 'Mod')
    if as_zip:
        with zipfile.ZipFile(original, 'w') as zf:
            zf.writestr('textures/a.dds', b'x')
    else:
        (original / 'textures').mkdir(parents=True)
    entry = {'in_place': True, 'archive_original': str(original)}
    assert source_view.moved_text(entry) == '' == source_view.moved_text(None)
    original.rename(tmp_path / 'elsewhere')
    with pytest.raises(FileNotFoundError, match='has moved or was deleted'):
        source_view.payload_sources(entry, tmp_path)
    assert source_view.moved_text(dict(entry, in_place=False)) == ''
