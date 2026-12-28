"""A pool worker that dies before reading its start-up data fails the pool; the build never hangs on it."""

import os
import subprocess
import sys
import time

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


#: A pool in a script that only asks how many workers to use; it prints their pids, then dies without cleanup.
_ABANDONED = r'''
import os, time
from concurrent.futures import ProcessPoolExecutor
{setup}
def pid(_n):
    time.sleep(0.5)
    return os.getpid()
if __name__ == '__main__':
    pool = ProcessPoolExecutor(3)
    print(*set(pool.map(pid, range(6))), flush=True)
    os._exit(1)
'''


def _alive(pids) -> list:
    """The `pids` still running."""
    listed = subprocess.run(['tasklist', '/FO', 'CSV', '/NH'], capture_output=True, text=True).stdout
    running = {int(line.split('","')[1]) for line in listed.splitlines() if line.count('","') > 1}
    return sorted(running & set(pids))


@pytest.mark.skipif(sys.platform != 'win32', reason='Windows jobs only')
@pytest.mark.parametrize('setup, site', [('from core.worker_budget import worker_count', ''), ('', 'pool_site')])
def test_workers_die_with_a_parent_that_never_cleans_up(tmp_path, setup, site):
    """Sizing a pool is enough to contain it; under `safe_run`, so is nothing at all."""
    script = tmp_path / 'abandon.py'
    script.write_text(_ABANDONED.replace('{setup}', setup), encoding='utf-8')
    paths = [os.getcwd()] + ([os.path.join(os.getcwd(), 'tools', 'validate', site)] if site else [])
    done = subprocess.run([sys.executable, str(script)], stdout=subprocess.PIPE, text=True, timeout=30,
                          env={**os.environ, 'PYTHONPATH': os.pathsep.join(paths)})
    pids = [int(p) for p in done.stdout.split()]
    time.sleep(1)
    assert pids and not _alive(pids)


def _run(guard: bool, size: int = 4_000_000, script: str = _SCRIPT) -> str:
    """Run a pool in a fresh interpreter, guarded or not; its output, or 'HUNG'."""
    env = {k: v for k, v in os.environ.items() if k != 'PYTHONPATH'}
    try:
        done = subprocess.run([sys.executable, '-c', script.format(guard=guard, size=size)], capture_output=True,
                              text=True, timeout=30, cwd='.', env=env)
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
