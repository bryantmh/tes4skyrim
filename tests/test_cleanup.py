"""The session cleanup keeps what a session may still need, and instance links survive a rebuild."""
import os
import subprocess
import time
from types import SimpleNamespace

import pytest

from tools.live import cleanup, test_instance


def _names(folder) -> list:
    """Every file under `folder`, relative, sorted."""
    return sorted(p.relative_to(folder).as_posix() for p in folder.rglob('*') if p.is_file())


def _later(hours: float) -> cleanup.Sweep:
    """A sweep that runs `hours` from now."""
    sweep = cleanup.Sweep()
    sweep.now = time.time() + hours * cleanup.HOUR
    return sweep


def test_only_current_checkpoints_and_recent_saves_stay(tmp_path):
    """A current case's save stays with its .skse; its .bak, autosaves and removed cases go once not recent."""
    for name in ('mwtest_a.ess', 'mwtest_a.skse', 'mwtest_a.ess.bak', 'mwtest_gone.ess', 'Autosave1_x.ess'):
        (tmp_path / name).write_bytes(b'x')
    cleanup.sweep_saves(_later(1), str(tmp_path), {'mwtest_a'})
    assert len(_names(tmp_path)) == 5
    cleanup.sweep_saves(_later(3), str(tmp_path), {'mwtest_a'})
    assert _names(tmp_path) == ['mwtest_a.ess', 'mwtest_a.skse']


def test_every_current_case_has_a_checkpoint_name():
    """The real case files are found; without them the sweep would delete every checkpoint."""
    assert len(cleanup.checkpoints()) > 1000


@pytest.fixture
def temp(tmp_path, monkeypatch):
    """A temp/ of its own on a drive with room, and a writer of files `hours` old into it."""
    folder = tmp_path / 'temp'
    monkeypatch.setattr(cleanup, 'TEMP', str(folder))
    monkeypatch.setattr(cleanup.shutil, 'disk_usage', lambda _path: SimpleNamespace(free=cleanup.LOW_DISK * 2))
    monkeypatch.setattr(cleanup, 'written', lambda stat: stat.st_mtime)

    def write(name, hours, size=10):
        """Writes `size` bytes as `name`."""
        path = folder / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b'x' * size)
        os.utime(path, (time.time() - hours * cleanup.HOUR,) * 2)
    return folder, write


def test_temp_loses_the_oldest_past_each_limit(temp, monkeypatch):
    """Each kind has its own limit, so old proof is not lost to new plugin copies."""
    folder, write = temp
    monkeypatch.setattr(cleanup, 'LIMITS', {'proof': 20, 'bulk': 20, 'picture': 20, 'note': 20})
    for name, hours in (('a/old.esm', 90), ('a/mid.nif', 50), ('a/new.npz', 5), ('a/proof/before.png', 900),
                        ('a/notes.md', 900), ('a/look.png', 900), ('session_state/s.log', 900)):
        write(name, hours)
    cleanup.sweep_temp(cleanup.Sweep())
    assert _names(folder) == ['a/look.png', 'a/mid.nif', 'a/new.npz', 'a/notes.md', 'a/proof/before.png', 'session_state/s.log']


def test_dumps_go_by_age_and_recent_files_never_go(temp, monkeypatch):
    """A dump goes after two hours with room to spare; a file still being used stays though it is over the limit."""
    folder, write = temp
    write('a/old.dmp', 3)
    write('a/new.dmp', 1)
    monkeypatch.setitem(cleanup.LIMITS, 'bulk', 5)
    write('a/copy.esm', 1)
    cleanup.sweep_temp(cleanup.Sweep())
    assert _names(folder) == ['a/copy.esm', 'a/new.dmp']


def test_a_nearly_full_drive_keeps_only_recent_bulk(temp, monkeypatch):
    """Proof and notes stay even then."""
    folder, write = temp
    monkeypatch.setattr(cleanup.shutil, 'disk_usage', lambda _path: SimpleNamespace(free=1))
    for name in ('a/copy.esm', 'a/proof/before.png', 'a/fix.py'):
        write(name, 3)
    write('a/now.esm', 1)
    cleanup.sweep_temp(cleanup.Sweep())
    assert _names(folder) == ['a/fix.py', 'a/now.esm', 'a/proof/before.png']


def test_temp_never_enters_a_junction(temp, tmp_path, monkeypatch):
    """The target of a link in a task folder is untouched."""
    folder, write = temp
    write('a/x.esm', 3)
    real = tmp_path / 'export'
    real.mkdir()
    (real / 'keep.esm').write_bytes(b'x')
    subprocess.run(['cmd', '/c', 'mklink', '/J', str(folder / 'a' / 'export'), str(real)], check=True, capture_output=True)
    monkeypatch.setitem(cleanup.LIMITS, 'bulk', 0)
    cleanup.sweep_temp(_later(3))
    assert not (folder / 'a/x.esm').exists() and (real / 'keep.esm').is_file()


def test_a_large_file_of_any_kind_is_bulk(temp):
    """A dump written as .json fills the disk like any other; a small one is a note."""
    path = str(temp[0] / 'a' / 'cells.json')
    assert cleanup.kind(path, cleanup.BULK_SIZE + 1) == 'bulk' and cleanup.kind(path, 100) == 'note'


def test_system_temp_only_loses_our_own_old_folders(tmp_path):
    """Another program's folder is never touched, and ours stays for a day."""
    for name in ('redguard_treble_ab12cd34/a.wav', 'tmpab12cd34/x', 'claude/s', 'tmp_other_program/x'):
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_bytes(b'x')
    cleanup.sweep_system_temp(_later(3), str(tmp_path))
    assert len(_names(tmp_path)) == 4
    cleanup.sweep_system_temp(_later(30), str(tmp_path))
    assert _names(tmp_path) == ['claude/s', 'tmp_other_program/x']


def test_a_repack_replaces_the_archive_while_a_game_holds_the_linked_file(tmp_path):
    """The instance's link keeps the old bytes, and the write is not refused."""
    built, linked = tmp_path / 'Mod.bsa', tmp_path / 'Data' / 'Mod.bsa'
    built.write_bytes(b'old')
    test_instance.link(str(built), str(linked))
    assert os.path.samefile(built, linked)
    with open(linked, 'rb') as game:
        (tmp_path / 'Mod.bsa.tmp').write_bytes(b'new')
        os.replace(tmp_path / 'Mod.bsa.tmp', built)
        assert game.read() == b'old'
    assert (built.read_bytes(), linked.read_bytes()) == (b'new', b'old')
