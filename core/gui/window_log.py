"""The window's record of what it printed and which messages it showed, since it has no console to print to.

One file for this start, `logs/window.log`, and one for the start before it, which holds what a crash left behind.
See: docs/commentary/core_gui.md#window-log
"""

import faulthandler
import os
import sys
import traceback
from pathlib import Path

from core import run_log

#: This start's log, and the one before it.
NOW, BEFORE = "window.log", "window.previous.log"
#: The open log, kept for `note`; empty until `start`.
_OPEN = []


def start(logs_dir, version: str) -> None:
    """Keep the last start's log as BEFORE and copy everything printed from now on into a new NOW.

    Does nothing when the folder can't be written or another TESRACT window has the log open.
    """
    folder = run_log.logs_root(logs_dir)
    try:
        folder.mkdir(parents=True, exist_ok=True)
        if (folder / NOW).exists():
            os.replace(folder / NOW, folder / BEFORE)
        log = run_log.RunLog(folder / NOW, {"Version": version})
        faults = open(folder / NOW, "a", encoding="utf-8")
    except OSError:
        return
    _OPEN[:] = [log, faults]
    faulthandler.enable(faults)
    sys.stdout = run_log.Tee(sys.stdout or open(os.devnull, "w", encoding="utf-8"), log)
    sys.stderr = run_log.Tee(sys.stderr or open(os.devnull, "w", encoding="utf-8"), log)


def note(text: str) -> None:
    """Write `text` into the log only."""
    for line in text.splitlines() if _OPEN else ():
        _OPEN[0].write_line(line)


def note_error(exc: BaseException) -> None:
    """Write an exception and where it came from into the log only."""
    note("".join(traceback.format_exception(exc)))


def paths(logs_dir) -> tuple:
    """(this start's log, the one before it), whether or not they exist."""
    folder = Path(run_log.logs_root(logs_dir))
    return folder / NOW, folder / BEFORE
