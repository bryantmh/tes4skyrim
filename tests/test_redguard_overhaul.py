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
from asset_convert.sources import mod_pack, output_files
from core import release_assets
from core.gui import redguard
from tes4_export import redguard_overhaul as overhaul
from tes4_export import redguard_overhaul_plugin as overhaul_plugin
from tes4_export import redguard_pack as packs

MEMBERS = {'a': {'meshes/redguard/island/palm.nif': b'island palm', 'meshes/redguard/island/gone.nif': b'gone',
                 'meshes/redguard/island/palm_actorzone.nif': b'palm twin'},
           'b': {'textures/redguard/palm_remodel/bark.dds': b'bark', 'meshes/landscape/grass/redguard_fern.nif': b'fern'}}
#: The steps that make files from Skyrim's own meshes: no part of a pack, and a minute's work.
MADE_FROM_SKYRIM = ('write_bodies', 'write_wardrobe', 'write_swaps', 'write_performers')
#: A ground of the palace grounds that shares its page with the palm's bark, held once in the pack.
REPEATED = 'textures/redguard/sunset/302_2.dds'


@pytest.fixture
def pack(tmp_path, monkeypatch):
    """Two pinned packs not yet downloaded, an export holding `palm` in two folders, and a release server."""
    served, export = tmp_path / 'served', tmp_path / 'export'
    served.mkdir()
    pins = tuple(tmp_path / f'pack_{part}.json' for part in MEMBERS)
    for pin, members, listed in zip(pins, MEMBERS.values(), ({REPEATED: 'textures/redguard/palm_remodel/bark.dds'}, {})):
        packed = served / f'{pin.stem}.zip'
        with zipfile.ZipFile(packed, 'w') as archive:
            for name, raw in members.items():
                archive.writestr(name, raw)
            archive.writestr(overhaul.REPEATS, json.dumps(listed))
        raw = packed.read_bytes()
        pin.write_text(json.dumps({'release': 'r1', 'sha256': hashlib.sha256(raw).hexdigest(), 'bytes': len(raw)}))
    models = export / 'Redguard.esm' / overhaul.GENERATED / 'meshes'
    for folder in ('island', 'redcave'):
        (models / folder).mkdir(parents=True)
        (models / folder / 'palm.nif').write_bytes(b'source')
    monkeypatch.setattr(packs, 'PACK_PINS', pins)
    for made in MADE_FROM_SKYRIM:
        monkeypatch.setattr(overhaul, made, lambda *_, **__: [])
    monkeypatch.setattr(packs, 'DATA_ROOT', tmp_path)
    monkeypatch.setattr(output_layout, 'LEDGER_EXPORT', tmp_path / 'ledger')
    monkeypatch.delenv(release_assets.NO_DOWNLOAD_ENV_VAR, raising=False)
    server = http.server.ThreadingHTTPServer(('127.0.0.1', 0), functools.partial(
        http.server.SimpleHTTPRequestHandler, directory=str(served)))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    fetch = release_assets.download
    monkeypatch.setattr(release_assets, 'download', lambda url, dest, label: fetch(
        f'http://127.0.0.1:{server.server_port}/{url.rsplit("/", 1)[1]}', dest, label, quiet=True))
    yield SimpleNamespace(export=export, out=tmp_path / 'out', served=served / 'pack_b.zip',
                          mod=tmp_path / 'out' / overhaul.MOD_NAME)
    server.shutdown()


def choose(pack, key) -> bool:
    """Run the Meshes step's part with the choice `key` saved."""
    return overhaul.apply_models({overhaul.MODELS_KEY: key} if key else {}, pack.export, pack.out)


def files(pack) -> dict:
    """{relative path: bytes} of the overhaul's folder."""
    return {p.relative_to(pack.mod).as_posix(): p.read_bytes() for p in pack.mod.rglob('*') if p.is_file()}


def test_overhaul_downloads_and_goes_to_every_folder_holding_the_model(pack):
    """The palm lands in both its folders; a model this export lacks does not land at all.

    A texture repeated from another pack lands too, the grass at the path the plugin names, and a twin the conversion makes.
    """
    assert packs.owed_bytes()
    assert choose(pack, overhaul.MODELS_OVERHAUL) and not packs.owed_bytes()
    assert files(pack) == {'meshes/redguard/island/palm.nif': b'island palm',
                           'meshes/redguard/redcave/palm.nif': b'island palm',
                           'meshes/redguard/island/palm_actorzone.nif': b'palm twin',
                           'meshes/redguard/redcave/palm_actorzone.nif': b'palm twin',
                           'meshes/landscape/grass/redguard_fern.nif': b'fern',
                           'textures/redguard/palm_remodel/bark.dds': b'bark', REPEATED: b'bark'}


def test_a_patch_is_all_that_is_downloaded_and_its_files_win(pack, monkeypatch):
    """The packs already here stay. The patch's bark wins over the old pack's repeat of it, and a file it calls gone goes."""
    choose(pack, overhaul.MODELS_OVERHAUL)
    raw, pin = pack.served.parent / 'patch.zip', pack.served.parent / 'patch.json'
    with zipfile.ZipFile(raw, 'w') as archive:
        archive.writestr('meshes/redguard/island/palm.nif', b'new palm')
        archive.writestr(REPEATED, b'new bark')
        archive.writestr(overhaul.REMOVED, json.dumps(['meshes/landscape/grass/redguard_fern.nif']))
    pin.write_text(json.dumps({'release': 'p1', 'sha256': hashlib.sha256(raw.read_bytes()).hexdigest(), 'bytes': raw.stat().st_size}))
    pack.served.unlink()
    monkeypatch.setattr(packs, 'PACK_PINS', (*packs.PACK_PINS, pin))
    assert packs.owed_bytes() == raw.stat().st_size
    assert choose(pack, overhaul.MODELS_OVERHAUL)
    assert files(pack) == {'meshes/redguard/island/palm.nif': b'new palm', 'meshes/redguard/redcave/palm.nif': b'new palm',
                           'meshes/redguard/island/palm_actorzone.nif': b'palm twin',
                           'meshes/redguard/redcave/palm_actorzone.nif': b'palm twin',
                           'textures/redguard/palm_remodel/bark.dds': b'bark', REPEATED: b'new bark'}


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


def test_a_packed_overhaul_is_in_place_and_can_be_removed(pack):
    """Packed files count as there, so nothing is unpacked from the packs again; vanilla takes the archives too, and
    leaves a texture the user added."""
    choose(pack, overhaul.MODELS_OVERHAUL)
    want = files(pack)
    (pack.mod / 'textures/mine.dds').write_bytes(b'mine')
    (pack.mod / overhaul_plugin.PLUGIN).write_bytes(b'TES4')
    packs.add_files(pack.mod, [overhaul_plugin.PLUGIN])
    assert mod_pack.pack_mod(pack.mod, {})
    assert sorted(files(pack)) == [f'{pack.mod.name}.bsa', overhaul_plugin.PLUGIN]
    assert choose(pack, overhaul.MODELS_OVERHAUL)
    assert all(output_files.read_bytes(pack.mod / rel) == raw for rel, raw in want.items())
    assert not any(path.startswith('textures/') for path in files(pack))
    assert choose(pack, overhaul.MODELS_VANILLA) and files(pack) == {'textures/mine.dds': b'mine'}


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
    """Not on the release, another file, or downloads off: the step fails, says why, and leaves no partial file.

    A part already fetched is kept for the next try.
    """
    if break_it == 'missing':
        pack.served.unlink()
    elif break_it == 'wrong':
        pack.served.write_bytes(b'something else')
    else:
        monkeypatch.setenv(release_assets.NO_DOWNLOAD_ENV_VAR, '1')
    assert not choose(pack, overhaul.MODELS_OVERHAUL)
    assert ('pack_a.zip' if break_it == 'off' else 'pack_b.zip') in capsys.readouterr().out
    kept = [] if break_it == 'off' else ['pack_a.zip']
    assert not pack.mod.exists() and [path.name for path in packs.pack_path(packs.PACK_PINS[0]).parent.glob('*')] == kept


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
        packs.PACK_PINS[1].write_text(json.dumps({'release': 'r2', 'sha256': 'f' * 64, 'bytes': 10}))
    monkeypatch.setattr(redguard, 'forget_step', lambda step, plugins: len(plugins))
    session = SimpleNamespace(cfg={overhaul.MODELS_KEY: choice}, out_root=lambda: pack.out)
    assert redguard.owe_new_pack(session) == owed


def test_a_family_stays_in_one_part_and_the_parts_share_the_load():
    """Every file of a folder goes to the same part, so a changed family is one new download."""
    names = [f'textures/redguard/family{n}/{page}.dds' for n in range(40) for page in range(3)]
    by_family = {}
    for name in names:
        by_family.setdefault(name.split('/')[2], set()).add(packs.part_of(name))
    assert all(len(parts) == 1 for parts in by_family.values())
    assert set().union(*by_family.values()) == set(packs.PARTS)
