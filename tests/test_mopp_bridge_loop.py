"""The patched MOPP bridge keeps one process across jobs and answers exactly as a fresh launch.

See: docs/commentary/asset_convert_collision.md#mopp-bridge-job-loop
"""
import hashlib
import json
import os
import subprocess
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from asset_convert import paths
from asset_convert.collision import mopp_bridge
from core.job_loop import JobLoop
from core.subprocess_flags import POPEN_FLAGS

pytestmark = pytest.mark.skipif(
    not paths.MOPP_BRIDGE.exists()
    or hashlib.sha1(paths.MOPP_BRIDGE.read_bytes()).hexdigest() != mopp_bridge.LOOP_BUILD_SHA1,
    reason='the bridge build LOOP_PATCH targets is not present')


def _box(size, offset):
    """A closed box soup: (vertices, triangles, shape keys)."""
    v = [(offset + x * size, y * size, z * size) for x in (0, 1) for y in (0, 1) for z in (0, 1)]
    quads = ((0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3))
    tris = [t for a, b, c, d in quads for t in ((a, b, c), (a, c, d))]
    return v, tris, list(range(1, len(tris) + 1))


def _fresh(tmp_path, soup):
    """The report of one unpatched launch, paths dropped."""
    v, t, k = soup
    src, out = tmp_path / 'in.json', tmp_path / 'out.json'
    src.write_text(json.dumps({'vertices': [c for p in v for c in p], 'triangles': [i for x in t for i in x],
                               'shape_keys': k}))
    subprocess.run([str(paths.MOPP_BRIDGE), '--input', str(src), '--output', str(out), '--no-stdout'],
                   capture_output=True, check=True, **POPEN_FLAGS)
    return _strip(json.loads(out.read_text()))


def _strip(report):
    """`report` without its input and output paths."""
    return {k: v for k, v in report.items() if k not in ('input_json', 'output_json')}


def test_one_process_answers_like_fresh_launches(tmp_path):
    """Three jobs, with a failing one between, run in one process and match fresh launches."""
    soups = [_box(1.5, 0.0), _box(0.7, 3.0), _box(4.0, -2.0)]
    loop_reports, pids = [], set()
    for i, soup in enumerate(soups):
        if i == 1:
            assert not mopp_bridge.job_loop().run(b'missing.json\0out.json\0')
        loop_reports.append(_strip(mopp_bridge.run_mopp_bridge(*soup)))
        pids.add(mopp_bridge.job_loop().pid)
    assert len(pids) == 1
    assert loop_reports == [_fresh(tmp_path, soup) for soup in soups]


@pytest.fixture
def no_wait(monkeypatch):
    """A bridge module with no live loop and no wait between tries, put back afterward."""
    monkeypatch.setattr(mopp_bridge, 'RETRY_WAITS', (0, 0))
    monkeypatch.setattr(mopp_bridge, '_LOOP', [None])
    return monkeypatch


def test_a_quarantined_patched_copy_falls_back_to_the_bundled_exe(no_wait, tmp_path):
    """A patched copy that is gone gives the bundled exe's report, and is not tried again."""
    no_wait.setattr(mopp_bridge, '_LOOP', [JobLoop(tmp_path / 'gone.exe', 5)])
    soup = _box(1.0, 0.0)
    assert _strip(mopp_bridge.run_mopp_bridge(*soup)) == _fresh(tmp_path, soup)
    assert mopp_bridge.job_loop() is None


def test_an_unwritable_patched_copy_falls_back_to_the_bundled_exe(no_wait, tmp_path):
    """Antivirus refusing the write of the copy costs the loop, not the collision."""
    def refuse(*_args):
        """Fail as a blocked write does."""
        raise PermissionError(5, 'Access is denied')

    no_wait.setattr(mopp_bridge, 'patched_copy', refuse)
    soup = _box(1.0, 0.0)
    assert _strip(mopp_bridge.run_mopp_bridge(*soup)) == _fresh(tmp_path, soup)


def test_no_bridge_that_starts_stops_instead_of_dropping_collision(no_wait, tmp_path):
    """Neither the patched copy nor the bundled exe starting raises, past any `except Exception`."""
    no_wait.setattr(mopp_bridge, '_LOOP', [JobLoop(tmp_path / 'gone.exe', 5)])
    no_wait.setattr(paths, 'MOPP_BRIDGE', tmp_path / 'missing.exe')
    with pytest.raises(mopp_bridge.BridgeUnavailable, match='could not run'):
        mopp_bridge.run_mopp_bridge(*_box(1.0, 0.0))
    assert not issubclass(mopp_bridge.BridgeUnavailable, Exception)


def test_missing_bridge_stops(no_wait, tmp_path):
    """No bundled bridge at all raises too."""
    no_wait.setattr(paths, 'MOPP_BRIDGE', tmp_path / 'missing.exe')
    with pytest.raises(mopp_bridge.BridgeUnavailable):
        mopp_bridge.run_mopp_bridge(*_box(1.0, 0.0))


def test_a_brief_launch_failure_is_retried(no_wait):
    """A launch that fails once and then works still gives the report."""
    real, calls = mopp_bridge._run_job, []

    def flaky(src, out):
        """Fail the first call as a launch would."""
        calls.append(src)
        if len(calls) == 1:
            raise OSError(1450, 'Insufficient system resources')
        return real(src, out)

    no_wait.setattr(mopp_bridge, '_run_job', flaky)
    assert mopp_bridge.run_mopp_bridge(*_box(1.0, 0.0)) is not None
    assert len(calls) == 2


def test_a_failed_job_is_still_only_none(no_wait):
    """A job the running bridge rejects returns None, so the scaled retry goes on."""
    no_wait.setattr(mopp_bridge, '_run_job', lambda src, out: False)
    assert mopp_bridge.run_mopp_bridge(*_box(1.0, 0.0)) is None
