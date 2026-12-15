"""Keep Python's `platform` module off WMI in this process: call `skip_wmi()` before anything imports `platform`.

On Windows `platform` answers `machine()`, `win32_ver()` and the like with a WMI query that loads the
COM/WMI stack: 52.6 MB private per process, and numpy's test module (pulled in by scipy) asks at import.
Without `_wmi`, `platform` takes its documented fallback (environment variables, `sys.getwindowsversion`),
which gives the same answers.
See: docs/commentary/performance.md#no-wmi
"""
import sys


def skip_wmi() -> None:
    """Make `_wmi` unimportable here, so `platform` uses its fallback; no effect once `platform` loaded it."""
    sys.modules.setdefault('_wmi', None)
