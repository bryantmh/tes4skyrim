"""Small JSON files the user's PC can damage: settings, conversion records, the list of added mods.

Reading never fails and never writes. Writing goes through a temporary file, flushed to the disk before it takes
the old one's place, so a crash or a power cut leaves the old file or the new one, never half of one. A file that
cannot be read is kept as `<name>.damaged` before it is replaced. `changing` holds a machine-wide lock over a
read, a change and the write, so two windows, or the window and a running conversion, never undo each other.
See: docs/commentary/core_gui.md#damaged-files
"""

import copy
import ctypes
import hashlib
import json
import os
import shutil
import stat
import sys
import threading
import time
from contextlib import contextmanager
from pathlib import Path

#: Suffix of the copy kept of a file that could not be read.
DAMAGED = ".damaged"
#: Tries, and seconds between them, to replace a file another program (a virus scanner, a sync tool) holds open.
REPLACE_TRIES, REPLACE_WAIT = 20, 0.1
#: Milliseconds to wait for another process that is changing the same file; then go ahead without the lock.
LOCK_WAIT_MS = 10000
#: WaitForSingleObject results that mean the lock is ours (the second: its last holder died).
ACQUIRED = (0x0, 0x80)

# ---------------------------------------------------------------------------
#  Reading
# ---------------------------------------------------------------------------


def _parse(path: Path):
    """The JSON object in `path`, or None when it is there but holds none (OSError when it cannot be opened)."""
    try:
        data = json.loads(path.read_bytes().decode("utf-8-sig"))
    except ValueError:
        return None
    return data if isinstance(data, dict) else None


def read_object(path) -> dict:
    """The JSON object in `path`; {} when the file is missing, unreadable, damaged or not an object."""
    try:
        return _parse(Path(path)) or {}
    except OSError:
        return {}

# ---------------------------------------------------------------------------
#  Writing
# ---------------------------------------------------------------------------


def _keep_damaged(path: Path) -> None:
    """Copy `path` to `<name>.damaged` when it is a file no JSON object can be read from."""
    try:
        if path.is_file() and path.stat().st_size and _parse(path) is None:
            shutil.copyfile(path, path.with_name(path.name + DAMAGED))
    except OSError:
        pass


def _replace(source: Path, target: Path) -> None:
    """Move `source` over `target`, clearing its read-only mark and waiting while another program holds it."""
    for left in reversed(range(REPLACE_TRIES)):
        try:
            os.replace(source, target)
            return
        except PermissionError:
            if not left:
                raise
            if target.is_file() and not os.access(target, os.W_OK):
                os.chmod(target, stat.S_IWRITE)
            else:
                time.sleep(REPLACE_WAIT)


def write_object(path, data: dict, **options) -> None:
    """Write `data` as `path`'s JSON (`options` go to `json.dumps`); raises OSError when the folder can't be written."""
    raw = json.dumps(data, **{"indent": 2, **options}).encode("utf-8")
    _keep_damaged(Path(path))
    write_bytes(path, raw)


def writable(folder) -> bool:
    """Whether this user can make files in `folder` (tried, since Windows' answers about it are unreliable)."""
    probe = Path(folder, f".tesract-{os.getpid()}.tmp")
    try:
        probe.write_bytes(b"")
        probe.unlink()
    except OSError:
        return False
    return True


def write_bytes(path, raw: bytes) -> None:
    """Replace `path` with `raw` in one step; raises OSError when the folder can't be written."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    part = path.with_name(f"{path.name}.{os.getpid()}-{threading.get_ident()}.tmp")
    try:
        with open(part, "wb") as handle:
            handle.write(raw)
            handle.flush()
            os.fsync(handle.fileno())
        _replace(part, path)
    finally:
        part.unlink(missing_ok=True)

# ---------------------------------------------------------------------------
#  Changing
# ---------------------------------------------------------------------------


@contextmanager
def locked(path):
    """Hold the machine-wide lock for changing `path` (re-entrant in one thread); goes ahead after LOCK_WAIT_MS."""
    if sys.platform != "win32":
        yield
        return
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.CreateMutexW.restype = ctypes.c_void_p
    kernel.CreateMutexW.argtypes = (ctypes.c_void_p, ctypes.c_int, ctypes.c_wchar_p)
    kernel.WaitForSingleObject.argtypes = (ctypes.c_void_p, ctypes.c_uint32)
    kernel.ReleaseMutex.argtypes = kernel.CloseHandle.argtypes = (ctypes.c_void_p,)
    name = hashlib.sha1(os.path.normcase(os.path.abspath(path)).encode("utf-8")).hexdigest()
    handle = kernel.CreateMutexW(None, False, "Local\\TESRACT-file-" + name)
    held = bool(handle) and kernel.WaitForSingleObject(handle, LOCK_WAIT_MS) in ACQUIRED
    try:
        yield
    finally:
        if held:
            kernel.ReleaseMutex(handle)
        if handle:
            kernel.CloseHandle(handle)


@contextmanager
def changing(path, **options):
    """`path`'s object to edit in place, read and written back under `locked`; not written on an error or unchanged."""
    with locked(path):
        data = read_object(path)
        before = copy.deepcopy(data)
        yield data
        if data != before:
            write_object(path, data, **options)
