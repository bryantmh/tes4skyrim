"""What Skyrim left on this PC of the times it was played: Papyrus logs, SKSE plugin logs and crash logs, by session.

Skyrim keeps four Papyrus logs and SKSE plugins overwrite theirs at every start, so an old session has fewer files
than a new one. A session is known by its Papyrus log, or by the SKSE logs of the last start.
See: docs/commentary/core_gui.md#which-log-belongs-to-a-problem
"""

import datetime
import re
import time
from dataclasses import dataclass, field
from pathlib import Path

from core.user_files import documents_dir

#: The folders under My Games that Skyrim's stores, Skyrim VR and Enderal write to.
GAME_FOLDERS = ("Skyrim Special Edition", "Skyrim Special Edition GOG", "Skyrim VR", "Enderal Special Edition")
#: The logs SKSE writes only while the game starts.
LAUNCH_LOGS = ("skse64.log", "sksevr.log")
#: The SKSE logs a report takes: SKSE's, TESRACT's runtime parts' and Engine Fixes'.
RUNTIME_LOGS = (*LAUNCH_LOGS, "LegacyRuntime.log", "ArchiveLoader.log", "CreatureRuntime.log", "HavokWorldSize.log",
                "EngineFixes.log")
#: Where crash loggers write, below an SKSE logs folder and below a Data folder (or MO2's Overwrite).
CRASH_PLACES = ("*", "*/*")
DATA_CRASH_PLACES = ("NetScriptFramework/Crash/*", "SKSE/Plugins/NetScriptFramework/Crash/*")
#: A crash log's name: "crash-2026-12-31-23-18-41.log", "Crash_2026_12_31_23-18-41.txt".
_CRASH_NAME = re.compile(r"crash[-_ ]*(\d{4})\D(\d+)\D(\d+)\D(\d+)\D(\d+)\D(\d+).*\.(?:log|txt)", re.IGNORECASE)
#: The program or DLL a crash log says the game stopped in.
_MODULE = re.compile(r"([\w.\-']+\.(?:dll|exe)) ?\+ ?[0-9A-Fa-f]+", re.IGNORECASE)
#: A Papyrus log's opening line.
_OPENED = re.compile(r"\[(\d+)/(\d+)/(\d+) - (\d+):(\d+):(\d+)([AP]M)\]")
#: Seconds two records of one session may lie apart: a log is opened, and a crash written, a little beside the rest.
SLACK = 180
#: Bytes of a crash log read to name its module.
CRASH_HEAD = 20000

# ---------------------------------------------------------------------------
#  What was found
# ---------------------------------------------------------------------------


@dataclass
class Session:
    """One time the game was played: when, its Papyrus log (None when it is gone) and its SKSE logs."""

    start: float
    end: float
    papyrus: Path | None = None
    runtime: list = field(default_factory=list)


@dataclass
class Crash:
    """One crash log: when it was written, the module it names, and the session it ended (None when unknown)."""

    path: Path
    when: float
    module: str
    session: Session | None = None


@dataclass
class Played:
    """Everything found: the sessions and the crashes, newest first, and whether any Papyrus log exists at all."""

    sessions: list
    crashes: list
    papyrus_on: bool

# ---------------------------------------------------------------------------
#  Reading
# ---------------------------------------------------------------------------


def _files(folder: Path, patterns) -> list:
    """The files of `folder` matching any of `patterns`; [] when it cannot be read."""
    try:
        return [path for pattern in patterns for path in folder.glob(pattern) if path.is_file()]
    except OSError:
        return []


def _head(path: Path, size: int) -> str:
    """The first `size` bytes of `path` as text, "" when it cannot be read."""
    try:
        with open(path, "rb") as handle:
            return handle.read(size).decode("utf-8", errors="replace")
    except OSError:
        return ""


def _opened(path: Path) -> float:
    """When a Papyrus log was opened, by its first line, else when it was last written."""
    hit = _OPENED.match(_head(path, 200).lstrip("\ufeff"))
    if hit is None:
        return path.stat().st_mtime
    month, day_number, year, hour, minute, second = map(int, hit.groups()[:6])
    hour = hour % 12 + (12 if hit.group(7) == "PM" else 0)
    try:
        return datetime.datetime(year, month, day_number, hour, minute, second).timestamp()
    except (ValueError, OSError):
        return path.stat().st_mtime


def _papyrus_sessions(folder: Path) -> list:
    """A session for each Papyrus log of one My Games folder."""
    logs = _files(folder / "Logs" / "Script", ("Papyrus.[0-9].log",))
    return [Session(min(_opened(log), log.stat().st_mtime), log.stat().st_mtime, log) for log in logs]


def _add_runtime(folder: Path, sessions: list) -> None:
    """Give the SKSE logs of the last start to its session, which is made when no Papyrus log records it."""
    logs = [path for path in _files(folder / "SKSE", ("*.log",)) if path.name in RUNTIME_LOGS]
    if not logs:
        return
    times = {path: path.stat().st_mtime for path in logs}
    started = next((times[path] for path in logs if path.name in LAUNCH_LOGS), max(times.values()))
    owner = session_at(sessions, started)
    if owner is None:
        owner = Session(started, max(times.values()))
        sessions.append(owner)
    owner.runtime = sorted(path for path in logs if times[path] >= started - SLACK)


def session_at(sessions: list, when: float):
    """The session going on at `when` (give or take SLACK), the one starting last when two fit, or None."""
    fits = [s for s in sessions if s.start - SLACK <= when <= s.end + SLACK]
    return max(fits, key=lambda s: s.start, default=None)


def _crash(path: Path):
    """The `Crash` a file is the log of, or None when its name is no crash log's."""
    hit = _CRASH_NAME.match(path.name)
    if hit is None:
        return None
    try:
        when = datetime.datetime(*map(int, hit.groups())).timestamp()
    except (ValueError, OSError):
        when = path.stat().st_mtime
    module = _MODULE.search(_head(path, CRASH_HEAD))
    return Crash(path, when, module.group(1) if module else "")


def read(data_folders=()) -> Played:
    """The sessions and crashes on this PC; `data_folders` are Skyrim's Data and MO2's Overwrite, for .NET Script
    Framework's crash logs."""
    sessions, found = [], []
    for name in GAME_FOLDERS:
        folder = documents_dir() / "My Games" / name
        here = _papyrus_sessions(folder)
        _add_runtime(folder, here)
        sessions += here
        found += _files(folder / "SKSE", CRASH_PLACES)
    for data in data_folders:
        found += _files(Path(data), DATA_CRASH_PLACES)
    crashes = [crash for crash in map(_crash, found) if crash is not None]
    for crash in crashes:
        crash.session = session_at(sessions, crash.when)
    return Played(sorted(sessions, key=lambda s: -s.start), sorted(crashes, key=lambda c: -c.when),
                  any(s.papyrus for s in sessions))

# ---------------------------------------------------------------------------
#  Saying when
# ---------------------------------------------------------------------------


def day(when: float, now: float = None) -> str:
    """"Today", "Yesterday", "Dec 27", or "Dec 27 2025" for a date over half a year back."""
    now = time.time() if now is None else now
    date, today = datetime.date.fromtimestamp(when), datetime.date.fromtimestamp(now)
    away = (today - date).days
    if away in (0, 1):
        return ("Today", "Yesterday")[away]
    shown = f"{date:%b} {date.day}"
    return shown if away < 180 else f"{shown} {date.year}"


def moment(when: float, now: float = None) -> str:
    """A day and a time: "Yesterday 21:14"."""
    return f"{day(when, now)} {time.strftime('%H:%M', time.localtime(when))}"


def span(session: Session, now: float = None) -> str:
    """When a session began and ended: "Yesterday 20:02 to 21:14"."""
    return f"{moment(session.start, now)} to {time.strftime('%H:%M', time.localtime(session.end))}"
