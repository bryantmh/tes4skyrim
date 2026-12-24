"""Redguard's models choice: the pinned pack's download, where its files go, and going back to vanilla."""
import functools
import hashlib
import http.server
import json
import threading
import zipfile
from types import SimpleNamespace

import pytest

import output_layout
from core import release_assets
from core.gui import redguard
from tes4_export import redguard_overhaul as overhaul

MEMBERS = {'meshes/redguard/island/palm.nif': b'island palm', 'meshes/redguard/island/gone.nif': b'gone',
           'textures/redguard/palm_remodel/bark.dds': b'bark'}
#: A ground of the palace grounds that shares its page with the palm's bark, held once in the pack.
REPEATED = 'textures/redguard/sunset/302_2.dds'


@pytest.fixture
def pack(tmp_path, monkeypatch):
    """A pinned pack not yet downloaded, an export holding `palm` in two folders, and a release server."""
    served, export = tmp_path / 'served', tmp_path / 'export'
    served.mkdir()
    with zipfile.ZipFile(served / 'pack.zip', 'w') as archive:
        for name, raw in MEMBERS.items():
            archive.writestr(name, raw)
        archive.writestr(overhaul.REPEATS, json.dumps({REPEATED: 'textures/redguard/palm_remodel/bark.dds'}))
    pin = tmp_path / 'pin.json'
    digest = hashlib.sha256((served / 'pack.zip').read_bytes()).hexdigest()
    pin.write_text(json.dumps({'release': 'r1', 'sha256': digest, 'bytes': 10}))
    models = export / 'Redguard.esm' / overhaul.GENERATED / 'meshes'
    for folder in ('island', 'redcave'):
        (models / folder).mkdir(parents=True)
        (models / folder / 'palm.nif').write_bytes(b'source')
    monkeypatch.setattr(overhaul, 'PACK_PIN', pin)
    monkeypatch.setattr(overhaul, 'pack_path', lambda: tmp_path / 'packs' / 'pack.zip')
    monkeypatch.setattr(output_layout, 'LEDGER_EXPORT', tmp_path / 'ledger')
    monkeypatch.delenv(release_assets.NO_DOWNLOAD_ENV_VAR, raising=False)
    server = http.server.ThreadingHTTPServer(('127.0.0.1', 0), functools.partial(
        http.server.SimpleHTTPRequestHandler, directory=str(served)))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    fetch = release_assets.download
    monkeypatch.setattr(release_assets, 'download', lambda url, dest, label: fetch(
        f'http://127.0.0.1:{server.server_port}/{url.rsplit("/", 1)[1]}', dest, label, quiet=True))
    yield SimpleNamespace(export=export, out=tmp_path / 'out', served=served / 'pack.zip',
                          mod=tmp_path / 'out' / overhaul.MOD_NAME)
    server.shutdown()


def choose(pack, key) -> bool:
    """Run the Meshes step's part with the choice `key` saved."""
    return overhaul.apply_models({overhaul.MODELS_KEY: key} if key else {}, pack.export, pack.out)


def files(pack) -> dict:
    """{relative path: bytes} of the overhaul's folder."""
    return {p.relative_to(pack.mod).as_posix(): p.read_bytes() for p in pack.mod.rglob('*') if p.is_file()}


def test_overhaul_downloads_and_goes_to_every_folder_holding_the_model(pack):
    """The palm lands in both its folders; a model this export lacks does not land at all."""
    assert choose(pack, overhaul.MODELS_OVERHAUL)
    assert files(pack) == {'meshes/redguard/island/palm.nif': b'island palm',
                           'meshes/redguard/redcave/palm.nif': b'island palm',
                           'textures/redguard/palm_remodel/bark.dds': b'bark', REPEATED: b'bark'}


def test_vanilla_removes_only_what_the_pack_put_there(pack):
    """A file the user added survives; without one the whole folder goes."""
    choose(pack, overhaul.MODELS_OVERHAUL)
    (pack.mod / 'mine.txt').write_text('mine')
    assert choose(pack, overhaul.MODELS_VANILLA)
    assert files(pack) == {'mine.txt': b'mine'}
    (pack.mod / 'mine.txt').unlink()
    choose(pack, overhaul.MODELS_OVERHAUL)
    choose(pack, overhaul.MODELS_VANILLA)
    assert not pack.mod.exists()


def test_no_answer_touches_nothing(pack):
    """A build before the question was answered keeps the overhaul that is there."""
    choose(pack, overhaul.MODELS_OVERHAUL)
    before = files(pack)
    assert choose(pack, None) and files(pack) == before


def test_a_second_run_leaves_files_in_place(pack):
    """The same pack is not unpacked again, so a locally rebuilt model survives."""
    choose(pack, overhaul.MODELS_OVERHAUL)
    (pack.mod / 'meshes/redguard/island/palm.nif').write_bytes(b'rebuilt')
    assert choose(pack, overhaul.MODELS_OVERHAUL)
    assert files(pack)['meshes/redguard/island/palm.nif'] == b'rebuilt'


@pytest.mark.parametrize('break_it', ['missing', 'wrong', 'off'])
def test_a_pack_that_cannot_be_had_fails_the_step(pack, monkeypatch, capsys, break_it):
    """Not on the release, another file, or downloads off: the step fails, says why, and leaves no partial file."""
    if break_it == 'missing':
        pack.served.unlink()
    elif break_it == 'wrong':
        pack.served.write_bytes(b'something else')
    else:
        monkeypatch.setenv(release_assets.NO_DOWNLOAD_ENV_VAR, '1')
    assert not choose(pack, overhaul.MODELS_OVERHAUL)
    assert 'pack.zip' in capsys.readouterr().out
    assert not pack.mod.exists() and not list(overhaul.pack_path().parent.glob('*'))


@pytest.mark.parametrize('before, index, owed', [(None, 0, False), (None, 1, True), ('vanilla', 1, True),
                                                 ('overhaul', 0, True), ('overhaul', 1, False)])
def test_only_a_changed_choice_owes_the_meshes_step(monkeypatch, before, index, owed):
    """Vanilla is what an unanswered Redguard already has, so choosing it owes nothing."""
    dropped = []
    monkeypatch.setattr(redguard, 'forget_step', lambda step, plugins: dropped.append((step, plugins)) or 1)
    session = SimpleNamespace(cfg={overhaul.MODELS_KEY: before})
    session.save = session.cfg.__setitem__
    redguard.save_mode(session, index)
    assert session.cfg[overhaul.MODELS_KEY] == redguard.MODES[index][0]
    assert dropped == ([('meshes', ['Redguard.esm'])] if owed else [])


@pytest.mark.parametrize('choice, repinned, owed', [('overhaul', False, 0), ('overhaul', True, 1), ('vanilla', True, 0)])
def test_a_newer_pack_owes_the_meshes_step_again(pack, monkeypatch, choice, repinned, owed):
    """Only a user of the overhaul is asked to convert again, and only when the converter pins another pack."""
    choose(pack, overhaul.MODELS_OVERHAUL)
    if repinned:
        overhaul.PACK_PIN.write_text(json.dumps({'release': 'r2', 'sha256': 'f' * 64, 'bytes': 10}))
    monkeypatch.setattr(redguard, 'forget_step', lambda step, plugins: len(plugins))
    session = SimpleNamespace(cfg={overhaul.MODELS_KEY: choice}, out_root=lambda: pack.out)
    assert redguard.owe_new_pack(session) == owed
