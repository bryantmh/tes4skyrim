"""A pool worker that dies before it reads its start-up data fails its pool, and a pool dies with its parent.

On Windows, `multiprocessing` writes each new worker's preparation data down a
pipe whose read end the parent itself keeps open (the child duplicates it), so
when the worker dies first the write blocks forever. While a spawn writes, a
watcher waits on the worker's process handle; if the worker exits it cancels
the blocked write (`CancelSynchronousIo`) and the spawn raises `WorkerDiedAtStart`.

The worker first joins a kill-on-close job only this process holds, so no worker outlives it, however it ends.
Nothing else this process starts (a game, a viewer) is in that job.

See: docs/commentary/performance.md#spawn-guard
"""

import ctypes
import io
import os
import pickle
import sys
import tempfile
import threading
from concurrent.futures import ProcessPoolExecutor
from contextlib import contextmanager
from ctypes import wintypes
from multiprocessing import reduction
from multiprocessing.context import get_spawning_popen

from core.kill_job import create_kill_job, kernel32

#: How often, in seconds, the watcher checks whether the worker is still alive.
POLL_SECONDS = 0.5

#: OpenThread access right CancelSynchronousIo needs.
_THREAD_TERMINATE = 0x0001

#: WaitForSingleObject's result for a signalled (exited) process.
_WAIT_OBJECT_0 = 0

#: The original `reduction.dump`, once `install` has replaced it.
_ORIGINAL = {}

#: The job holding this process's workers, made with the first; its handle stays open while this process lives.
_WORKER_JOB = {}


class WorkerDiedAtStart(RuntimeError):
    """A pool worker exited before it read the data it needs to start."""


def install() -> None:
    """Guard every Windows spawn of this process; idempotent, a no-op elsewhere."""
    if sys.platform != 'win32' or _ORIGINAL:
        return
    _ORIGINAL['dump'] = reduction.dump
    reduction.dump = guarded_dump


def _contain(process: int) -> None:
    """Put worker `process` (a handle) in this process's worker job; a refusal leaves it as it was.

    See: docs/commentary/performance.md#every-pool-is-contained
    """
    if 'handle' not in _WORKER_JOB:
        _WORKER_JOB['handle'] = create_kill_job()
    if _WORKER_JOB['handle']:
        kernel32().AssignProcessToJobObject(_WORKER_JOB['handle'], process)


def guarded_dump(obj, file, protocol=None):
    """`reduction.dump`, cancelled with `WorkerDiedAtStart` when the worker being spawned exits mid-write.

    The pickle goes straight to the raw pipe, never through `file`'s buffer: a cancelled
    write must leave nothing buffered, or the spawn's close retries it, unwatched, forever.
    See: docs/commentary/performance.md#spawn-guard
    """
    dump = _ORIGINAL.get('dump', reduction.dump)
    popen = get_spawning_popen()
    handle = getattr(popen, '_handle', None)
    if handle is None:
        return dump(obj, file, protocol)
    _contain(int(handle))
    payload = io.BytesIO()
    dump(obj, payload, protocol)
    done, died = threading.Event(), threading.Event()
    watcher = threading.Thread(target=_watch, args=(int(handle), threading.get_native_id(), done, died),
                               daemon=True)
    watcher.start()
    try:
        _write_raw(file, payload.getbuffer())
    except OSError as exc:
        if died.is_set():
            raise WorkerDiedAtStart(f'pool worker {popen.pid} exited with code {_exit_code(int(handle))} '
                                    'before it read its start-up data') from exc
        raise
    finally:
        done.set()
        watcher.join()


def _write_raw(file, data) -> None:
    """Write all of `data` to `file`'s unbuffered stream, after anything already buffered."""
    file.flush()
    raw, view = getattr(file, 'raw', file), memoryview(data)
    while view:
        view = view[raw.write(view):]


def _watch(process: int, thread_id: int, done: threading.Event, died: threading.Event) -> None:
    """Until `done`, cancel thread `thread_id`'s blocked write once `process` has exited."""
    kernel32 = ctypes.WinDLL('kernel32', use_last_error=True)
    while not done.wait(POLL_SECONDS):
        if kernel32.WaitForSingleObject(wintypes.HANDLE(process), 0) != _WAIT_OBJECT_0:
            continue
        died.set()
        thread = kernel32.OpenThread(_THREAD_TERMINATE, False, thread_id)
        if thread:
            kernel32.CancelSynchronousIo(wintypes.HANDLE(thread))
            kernel32.CloseHandle(wintypes.HANDLE(thread))
        return


@contextmanager
def init_once_pool(max_workers: int, initializer, initargs):
    """A ProcessPoolExecutor whose workers run `initializer(*initargs)`, pickled once to a file every worker loads.

    See: docs/commentary/performance.md#initargs-pickled-once
    """
    fd, path = tempfile.mkstemp(prefix='pool_init_', suffix='.pkl')
    with os.fdopen(fd, 'wb') as fh:
        pickle.dump((initializer, initargs), fh, protocol=pickle.HIGHEST_PROTOCOL)
    try:
        with ProcessPoolExecutor(max_workers=max_workers, initializer=_init_from_file, initargs=(path,)) as pool:
            yield pool
    finally:
        os.remove(path)


def _init_from_file(path: str) -> None:
    """Run the initializer `init_once_pool` pickled to `path`."""
    with open(path, 'rb') as fh:
        initializer, initargs = pickle.load(fh)
    initializer(*initargs)


def _exit_code(process: int) -> int:
    """The exit code of `process`, a process handle."""
    code = wintypes.DWORD()
    ctypes.WinDLL('kernel32').GetExitCodeProcess(wintypes.HANDLE(process), ctypes.byref(code))
    return code.value
