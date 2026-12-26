"""A mesh worker that dies fails the batch at once instead of hanging it.

See: docs/commentary/asset_convert_nif_core.md#dead-worker-hangs-pool
"""
import os
import sys
import threading
import time
from concurrent.futures.process import BrokenProcessPool

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from asset_convert.collision.mopp_bridge import BridgeUnavailable
from asset_convert.nif import nif_batch

#: Seconds a batch may take before the test calls it hung.
DEADLINE = 60


def echo(task):
    """('ok', task, None) after a short pause."""
    time.sleep(0.02)
    return ('ok', str(task), None)


def die_on_seven(task):
    """`echo`, except task 7 ends its worker process the way a native abort does."""
    if task == 7:
        os._exit(3)
    return echo(task)


def unavailable(task):
    """Every task marks itself run in STOP_DIR, then stops the build."""
    open(os.path.join(os.environ['STOP_DIR'], str(task)), 'w').close()
    time.sleep(0.05)
    raise BridgeUnavailable('no bridge')


def _run(worker):
    """('done', results) or ('raised', exception) of a 4-worker batch of 40 tasks; ('hung',) past DEADLINE."""
    out = []

    def go():
        """Collect the batch, or the exception it raises."""
        try:
            out.append(('done', list(nif_batch.batch_results(list(range(40)), 4, None, worker=worker))))
        except BaseException as exc:
            out.append(('raised', exc))

    thread = threading.Thread(target=go, daemon=True)
    thread.start()
    thread.join(DEADLINE)
    return out[0] if out else ('hung',)


def test_every_result_comes_back():
    """A healthy batch yields one result per task."""
    state, results = _run(echo)
    assert state == 'done'
    assert sorted(int(r[1]) for r in results) == list(range(40))


def test_dead_worker_raises():
    """A worker killed mid-task raises BrokenProcessPool instead of waiting forever."""
    state, *rest = _run(die_on_seven)
    if state == 'hung':
        pytest.fail('batch hung after a worker died')
    assert state == 'raised' and isinstance(rest[0], BrokenProcessPool)


def test_a_stop_reaches_the_caller_and_cancels_the_queue(tmp_path, monkeypatch):
    """BridgeUnavailable crosses the pool with its message, and most of the 40 tasks never run."""
    monkeypatch.setenv('STOP_DIR', str(tmp_path))
    state, exc = _run(unavailable)
    assert state == 'raised' and isinstance(exc, BridgeUnavailable) and str(exc) == 'no bridge'
    assert len(os.listdir(tmp_path)) < 20
