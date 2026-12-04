"""A step whose child exits while a grandchild still holds its output pipe must end, not wait for the grandchild.

See: docs/commentary/performance.md#stall-capture
"""
import sys
import time

from core.process_job import run_process

_CHILD = (
    "import subprocess, sys;"
    "subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(40)']);"
    "print('child done', flush=True);"
    "sys.exit(3)"
)


def test_child_exit_ends_the_step_though_a_grandchild_holds_the_pipe():
    """run_process returns the child's exit code within seconds, the grandchild still asleep on the pipe."""
    lines = []
    start = time.monotonic()
    rc = run_process([sys.executable, '-c', _CHILD], lines.append)
    elapsed = time.monotonic() - start
    assert rc == 3
    assert 'child done' in lines
    assert elapsed < 20
