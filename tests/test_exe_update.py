"""The folder update: unpacking the release zip and swapping the program files.

See: docs/commentary/core_gui.md#updates
"""

import zipfile
from pathlib import Path
from types import SimpleNamespace

import pytest

from core.gui import exe_update


def _write(root, files: dict) -> None:
    """Create `files` ({relative path: text}) under `root`."""
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")


def test_unpack_strips_the_top_folder_and_stays_inside(tmp_path):
    """TESRACT/a.dll lands as a.dll; an entry climbing out of the target is skipped."""
    archive = tmp_path / "TESRACT.zip"
    with zipfile.ZipFile(archive, "w") as zf:
        zf.writestr("TESRACT/TESRACT.exe", "exe")
        zf.writestr("TESRACT/lib/a.dll", "dll")
        zf.writestr("TESRACT/../escaped.txt", "bad")
    exe_update.unpack(archive, tmp_path / "new")
    assert (tmp_path / "new" / "TESRACT.exe").read_text() == "exe"
    assert (tmp_path / "new" / "lib" / "a.dll").read_text() == "dll"
    assert not (tmp_path / "escaped.txt").exists()


def test_finish_replaces_only_the_manifest_files(tmp_path, monkeypatch):
    """Old program files go (an emptied folder too), the new ones arrive, user data stays."""
    monkeypatch.setattr(exe_update, "wait_for_exit", lambda pid: None)
    started = []
    monkeypatch.setattr(exe_update.subprocess, "Popen", lambda cmd, **kw: started.append(cmd))
    folder, new = tmp_path / "TESRACT", tmp_path / "new"
    _write(folder, {"TESRACT.exe": "old", "oldlib/x.dll": "old", "conversion_config.json": "{}",
                    "export/Oblivion.esm/x.txt": "data", exe_update.MANIFEST: "TESRACT.exe\noldlib/x.dll\n"})
    _write(new, {"TESRACT.exe": "new", "newlib/y.dll": "new", exe_update.MANIFEST: "TESRACT.exe\nnewlib/y.dll\n"})
    exe_update.finish(folder, 1, new, start=False)
    assert (folder / "TESRACT.exe").read_text() == "new"
    assert (folder / "newlib" / "y.dll").is_file()
    assert not (folder / "oldlib").exists()
    assert (folder / "conversion_config.json").is_file() and (folder / "export" / "Oblivion.esm" / "x.txt").is_file()
    assert started == []


@pytest.mark.parametrize("held", ["TESRACT.exe", "lib/b.dll"])
def test_a_file_that_cannot_be_replaced_leaves_the_old_program_whole(tmp_path, monkeypatch, held):
    """A file held open stops the update, says which file it was, and every old file is back in its place."""
    monkeypatch.setattr(exe_update, "wait_for_exit", lambda pid: None)
    monkeypatch.setattr(exe_update, "HELD_SECONDS", 0)
    said = []
    monkeypatch.setattr(exe_update.ctypes, "windll", SimpleNamespace(user32=SimpleNamespace(
        MessageBoxW=lambda *args: said.append(args[1]))))
    folder, new = tmp_path / "TESRACT", tmp_path / "TESRACT" / ".update" / "new"
    names = ["TESRACT.exe", "lib/a.dll", "lib/b.dll", "lib/c.dll", exe_update.MANIFEST]
    old = {**dict.fromkeys(names, "old"), exe_update.MANIFEST: "\n".join(names)}
    _write(folder, {**old, "export/x.txt": "mine"})
    _write(new, {**dict.fromkeys(names, "new"), "lib/added.dll": "new"})
    with open(folder / held, "rb"):
        exe_update.finish(folder, 1, new, start=False)
    assert Path(held).name in said[0]
    assert {name: (folder / name).read_text() for name in names} == old
    assert not (folder / "lib" / "added.dll").exists()
    exe_update.finish(folder, 1, new, start=False)
    assert (folder / held).read_text() == "new" and (folder / "export" / "x.txt").read_text() == "mine"


def test_a_full_disk_leaves_the_old_program_whole(tmp_path, monkeypatch):
    """The copy failing halfway takes the new files out again."""
    folder, new = tmp_path / "TESRACT", tmp_path / "new"
    _write(folder, {"TESRACT.exe": "old", exe_update.MANIFEST: "TESRACT.exe"})
    _write(new, {"TESRACT.exe": "new", "lib/a.dll": "new"})

    def _full(_new, target, dirs_exist_ok):
        """Copy one file, then fail as a full disk does."""
        (Path(target) / "TESRACT.exe").write_text("half")
        raise OSError(28, "No space left on device")

    monkeypatch.setattr(exe_update.shutil, "copytree", _full)
    with pytest.raises(OSError):
        exe_update.replace_program(folder, new)
    assert (folder / "TESRACT.exe").read_text() == "old" and not (folder / "lib" / "a.dll").exists()


def test_manifest_lines_outside_the_folder_are_ignored(tmp_path):
    """A manifest naming ../something never reaches outside the program folder."""
    folder = tmp_path / "TESRACT"
    _write(folder, {exe_update.MANIFEST: "../outside.txt\nTESRACT.exe\n", "TESRACT.exe": "x"})
    _write(tmp_path, {"outside.txt": "keep"})
    assert exe_update.program_files(folder) == [(folder / "TESRACT.exe").resolve()]
