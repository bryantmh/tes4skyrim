"""Runs `<name>.py` of this folder as a hook, trying again while another session's half-saved file breaks its imports.

    python .claude/hooks/run_hook.py <name>

The hooks import project code that other sessions edit; a hook that crashes checks nothing.
See: docs/audits/hook_gate_census.md#hooks-that-crash
"""
import io
import os
import runpy
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
#: Seconds to wait before each new try.
WAITS = (1, 2, 4)
#: What a file caught halfway through a save raises.
BROKEN = (ImportError, SyntaxError, NameError, AttributeError)


def forget_project() -> None:
    """Drops the project's modules, so the next try reads them from disk again."""
    for name, module in list(sys.modules.items()):
        if name != '__main__' and (getattr(module, '__file__', None) or '').startswith(ROOT):
            del sys.modules[name]


def run(name: str, payload: bytes) -> None:
    """Runs the hook on `payload` as its stdin; its own exit code passes through as SystemExit."""
    encoding = sys.stdin.encoding
    for wait in (*WAITS, None):
        sys.stdin = io.TextIOWrapper(io.BytesIO(payload), encoding=encoding, errors='replace')
        try:
            runpy.run_path(os.path.join(HERE, name + '.py'), run_name='__main__')
            return
        except BROKEN:
            if wait is None:
                raise
        forget_project()
        time.sleep(wait)


if __name__ == '__main__':
    sys.path[:0] = [HERE, ROOT]
    run(sys.argv[1], sys.stdin.buffer.read())
