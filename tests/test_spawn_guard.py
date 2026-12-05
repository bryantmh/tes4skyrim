"""A pool worker that dies before reading its start-up data fails the pool; the build never hangs on it."""

import subprocess
import sys

import pytest

#: A pool whose workers are `where.exe` (exits at once) and whose start-up data is far past a pipe's buffer.
_SCRIPT = r'''
import multiprocessing, os
from concurrent.futures import ProcessPoolExecutor
from concurrent.futures.process import BrokenProcessPool
from core import spawn_guard
if __name__ == '__main__':
    if {guard}:
        spawn_guard.install()
    multiprocessing.set_executable(os.path.join(os.environ['SystemRoot'], 'System32', 'where.exe'))
    pool = ProcessPoolExecutor(1, initializer=len, initargs=(b'x' * 4_000_000,))
    try:
        pool.submit(len, b'').result(timeout=60)
    except (spawn_guard.WorkerDiedAtStart, BrokenProcessPool) as exc:
        print('FAILED CLEANLY', type(exc).__name__, exc)
    finally:
        pool.shutdown(wait=False, cancel_futures=True)
'''


def _run(guard: bool) -> str:
    """Run the dying pool in a fresh interpreter, guarded or not; its output, or 'HUNG'."""
    try:
        done = subprocess.run([sys.executable, '-c', _SCRIPT.format(guard=guard)], capture_output=True,
                              text=True, timeout=30, cwd='.')
    except subprocess.TimeoutExpired:
        return 'HUNG'
    return done.stdout + done.stderr


@pytest.mark.skipif(sys.platform != 'win32', reason='Windows spawn only')
def test_a_worker_dying_at_start_fails_the_pool_instead_of_hanging():
    """Guarded, the spawn raises WorkerDiedAtStart naming the worker; the unguarded spawn is the hang it fixes."""
    out = _run(True)
    assert 'FAILED CLEANLY WorkerDiedAtStart' in out and 'before it read its start-up data' in out, out
    assert _run(False) == 'HUNG'
