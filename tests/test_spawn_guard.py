"""A pool worker that dies before reading its start-up data fails the pool; the build never hangs on it."""

import subprocess
import sys

import pytest

#: A pool whose workers are `where.exe` (exits at once), its start-up data `{size}` bytes.
_SCRIPT = r'''
import multiprocessing, os
from concurrent.futures import ProcessPoolExecutor
from concurrent.futures.process import BrokenProcessPool
from core import spawn_guard
if __name__ == '__main__':
    if {guard}:
        spawn_guard.install()
    multiprocessing.set_executable(os.path.join(os.environ['SystemRoot'], 'System32', 'where.exe'))
    pool = ProcessPoolExecutor(1, initializer=len, initargs=(b'x' * {size},))
    try:
        pool.submit(len, b'').result(timeout=60)
    except (spawn_guard.WorkerDiedAtStart, BrokenProcessPool) as exc:
        print('FAILED CLEANLY', type(exc).__name__, exc)
    finally:
        pool.shutdown(wait=False, cancel_futures=True)
'''


#: A healthy guarded pool: real workers get their start-up data and run.
_HEALTHY = r'''
from concurrent.futures import ProcessPoolExecutor
from core import spawn_guard
if __name__ == '__main__':
    spawn_guard.install()
    with ProcessPoolExecutor(2, initializer=len, initargs=(b'x' * {size},)) as pool:
        print('RAN', sum(pool.map(len, [b'ab', b'cde'])))
'''


def _run(guard: bool, size: int = 4_000_000, script: str = _SCRIPT) -> str:
    """Run a pool in a fresh interpreter, guarded or not; its output, or 'HUNG'."""
    try:
        done = subprocess.run([sys.executable, '-c', script.format(guard=guard, size=size)], capture_output=True,
                              text=True, timeout=30, cwd='.')
    except subprocess.TimeoutExpired:
        return 'HUNG'
    return done.stdout + done.stderr


@pytest.mark.skipif(sys.platform != 'win32', reason='Windows spawn only')
@pytest.mark.parametrize('size', [6_000, 4_000_000])
def test_a_worker_dying_at_start_fails_the_pool_instead_of_hanging(size):
    """Guarded, the spawn raises WorkerDiedAtStart (6 KB sat buffered, its close unwatched); unguarded, it hangs."""
    out = _run(True, size)
    assert 'FAILED CLEANLY WorkerDiedAtStart' in out and 'before it read its start-up data' in out, out
    assert _run(False, size) == 'HUNG'


@pytest.mark.skipif(sys.platform != 'win32', reason='Windows spawn only')
@pytest.mark.parametrize('size', [2_000, 4_000_000])
def test_a_healthy_guarded_pool_still_runs(size):
    """Real workers read the raw-written start-up data and run their tasks."""
    assert 'RAN 5' in _run(True, size, _HEALTHY)
