"""What each run log is the record of: which plugins it converted, through which steps, and how it ended.

Read back from the log itself, so logs of older versions count too. Nothing here raises: an unreadable log is an
empty `Run`.
See: docs/commentary/core_run_log.md#what-a-log-records
"""

import re
import time
from dataclasses import dataclass, field
from pathlib import Path

from core.phase_info import STEP_BY_BANNER

#: The header entry (and its value) marking a quiet job, such as an install, which converts nothing.
KIND, JOB = "Kind", "job"
#: How a run ended.
FINISHED, FAILED, STOPPED = "finished", "failed", "stopped"
#: One header line: `# Command:  convert.py -f A.esm`.
_HEADER = re.compile(r"# (\w+): +(.*)")
#: The timing prefix before every logged line.
_STAMP = re.compile(r"\[[^\]]*\] ?")
#: The plugins after `-f`, up to the next option.
_FILES = re.compile(r" (?:-f|--files?)[ =](.*?)(?= --|$)")
#: One plugin name in such a list; names hold spaces.
_PLUGIN = re.compile(r"\S.*?\.es[mpl](?=\s|$)", re.IGNORECASE)
#: The line counting a failed run's errors.
_ERRORS = re.compile(r"\s*ERROR SUMMARY \((\d+)\+? error line")
#: The exit word on the footer, and those that mean success and a cancel.
_EXIT = re.compile(r".*EXIT: (\S+)")
_GOOD, _CANCELLED = ("OK", "0"), "143"
#: The body line of a cancelled run.
_CANCEL_LINE = "CANCELLED"


@dataclass
class Run:
    """One run log: when it started, its command, its plugins, the steps each went through and its end."""

    path: Path
    started: float = 0.0
    version: str = ""
    command: str = ""
    job: bool = False
    plugins: list = field(default_factory=list)
    planned: str = ""
    steps: dict = field(default_factory=dict)
    state: str = STOPPED
    errors: int = 0
    cancelled: bool = False

    def keys(self) -> set:
        """Every (lowercased plugin, step) this run went through."""
        return {(plugin.lower(), step) for plugin, steps in self.steps.items() for step in steps}

    def all_steps(self) -> list:
        """Every step any of its plugins went through, in the order they ran."""
        return list(dict.fromkeys(step for steps in self.steps.values() for step in steps))


def _plugins_in(command: str) -> list:
    """The plugins a convert.py command line names."""
    hit = _FILES.search(command)
    return _PLUGIN.findall(hit.group(1)) if hit else []


def _when(text: str) -> float:
    """A header's time stamp in seconds, 0 when it is damaged."""
    try:
        return time.mktime(time.strptime(text, "%Y-%m-%d %H:%M:%S"))
    except (ValueError, OverflowError):
        return 0.0


def _apply_header(run: Run, header: dict) -> None:
    """Fill `run` from its log's header and footer entries."""
    run.started = _when(header.get("Started", ""))
    run.version, run.command = header.get("Version", ""), header.get("Command", "")
    run.job, run.planned = header.get(KIND) == JOB, header.get("Steps", "")
    names = [name.strip() for name in header.get("File", "").split(", ")]
    run.plugins = [name for name in names if name] or _plugins_in(run.command)


def _add_step(run: Run, plugins: list, step: str) -> None:
    """Record that `plugins` went through `step`."""
    for plugin in plugins:
        steps = run.steps.setdefault(plugin, [])
        if step not in steps:
            steps.append(step)


def _read_body(run: Run, line: str, now: list) -> list:
    """Take one logged line; `now` is the plugins of the running command, and so is the answer."""
    text = line.strip()
    if text.startswith("Running:"):
        return _plugins_in(text) or now
    if text in STEP_BY_BANNER:
        _add_step(run, now, STEP_BY_BANNER[text])
    if text == _CANCEL_LINE:
        run.cancelled = True
    hit = _ERRORS.match(line)
    if hit:
        run.errors = int(hit.group(1))
    return now


def _set_state(run: Run, footer: str) -> None:
    """How the run ended, by its footer; without one it was stopped."""
    end = _EXIT.match(footer)
    if end and not run.cancelled and end.group(1) != _CANCELLED:
        run.state = FINISHED if end.group(1) in _GOOD else FAILED


def read(path) -> Run:
    """The `Run` the log at `path` records."""
    run, header, now = Run(Path(path)), {}, None
    try:
        with open(path, encoding="utf-8", errors="replace") as handle:
            lines = handle.readlines()
    except OSError:
        return run
    for line in lines:
        hit = _HEADER.match(line)
        if hit:
            header[hit.group(1)] = hit.group(2).strip()
    _apply_header(run, header)
    now = run.plugins
    for line in lines:
        if line.startswith("["):
            now = _read_body(run, _STAMP.sub("", line, count=1), now)
    _set_state(run, header.get("Finished", ""))
    return run


def still_needed(kept: list, surplus: list) -> set:
    """The logs of `surplus` (newest first, all older than `kept`) that are the newest one for some plugin and step."""
    seen = set().union(*(read(path).keys() for path in kept))
    needed = set()
    for path in surplus:
        keys = read(path).keys()
        if keys - seen:
            needed.add(path)
            seen |= keys
    return needed
