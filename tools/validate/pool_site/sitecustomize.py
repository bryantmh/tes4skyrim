"""Loaded at start-up by every Python that `safe_run` launches: its pool workers die with it, whatever it imports.

See: docs/commentary/performance.md#every-pool-is-contained
"""

import os
import sys


def _contain_pools() -> None:
    """Install the repo's spawn guard, leaving no trace of the repo in `sys.path` or `sys.modules`."""
    repo = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
    sys.path.insert(0, repo)
    try:
        from core import spawn_guard
        spawn_guard.install()
    finally:
        sys.path.remove(repo)
        for name in [m for m in sys.modules if m == 'core' or m.startswith('core.')]:
            del sys.modules[name]


if sys.platform == 'win32' and sys.version_info >= (3, 12):
    _contain_pools()
