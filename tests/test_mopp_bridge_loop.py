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
