"""Running one pipeline step in a child convert.py, so the memory the step leaves fragmented goes back to the
system when the child exits.

See: docs/commentary/performance.md#import-in-a-child
"""
import functools
import os
import sys

import core.run_log as run_log
from core.process_job import run_process

#: Set in a step child's environment to "<step>\t<plugin>": the one step it runs.
STEP_CHILD_ENV_VAR = "TESCONV_STEP_CHILD"
#: Steps that run in a child of a multi-step run.
CHILD_STEPS = frozenset({'import'})


def child_step() -> 'tuple | None':
    """(step, plugin) when this process is a step child, else None."""
    spec = os.environ.get(STEP_CHILD_ENV_VAR)
    return tuple(spec.split('\t', 1)) if spec else None


def run_in_child(step: str, plugin: str) -> bool:
    """Run `step` for `plugin` in a child with this process's command line, relaying its output; True on success.

    The child keeps the run's log and confirmations: it opens no log of its own and asks nothing.
    """
    env = {STEP_CHILD_ENV_VAR: f"{step}\t{plugin}", "PYTHONIOENCODING": "utf-8",
           run_log.RUN_LOG_ENV_VAR: os.environ.get(run_log.RUN_LOG_ENV_VAR) or "1"}
    code = run_process([sys.executable, *sys.orig_argv[1:], "--confirm-mode-change"],
                       functools.partial(print, flush=True), env=env)
    return code == 0
