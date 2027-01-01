"""A problem report: the logs that belong to the problem the user picked, a summary of this PC, and the zip of both.

Nothing is sent: the zip stays in `reports/` until the user posts it. The Windows user name is taken out of every
text file and file name in it.
See: docs/commentary/core_gui.md#report
"""

import io
import os
import re
import sys
import time
import zipfile
from dataclasses import dataclass, field
from pathlib import Path

import version as version_info
from core import load_order, run_log, run_log_index
from core.gui import checks, game_logs, runner, window_log
from core.gui.config import EXPORT_DIR, STEPS, step_names
from core.plugin_masters import master_chain
from core.user_files import decode
from output_layout import DATA_ROOT, record_dir

#: Where run logs are, and where reports go.
LOGS, REPORTS = DATA_ROOT / "logs", DATA_ROOT / "reports"
#: The kinds of problem, in the order the window shows them.
CONVERSION, CRASH, GAME, WINDOW = range(4)
#: The status of a log that no longer exists, and of a Papyrus log on a PC where Papyrus logging is off.
GONE, NOT_RECORDED = "No longer on this PC", "Not recorded"
#: The steps every plugin has; a run of all of these shows as ALL_STEPS.
CORE_STEPS = {"export", "meshes", "import_", "sounds", "scripts"}
ALL_STEPS = "All steps"
#: The quiet jobs a report takes the newest log of: (row name, what its time means, how their titles start).
JOB_LOGS = (("Install log", "Last install", ("Installing", "Making zips", "Uninstalling")),
            ("Update log", "Last update", ("Updating to",)))
#: What stands in a report for the Windows user name.
NAME_GONE = "[user name]"
#: Bytes kept from the start and the end of a longer text file.
HEAD_KEPT, TAIL_KEPT = 4 * 2 ** 20, 12 * 2 ** 20
#: Errors quoted in the summary from each chosen log, and how long one may be.
ERRORS_SHOWN, ERROR_WIDTH = 5, 300

# ---------------------------------------------------------------------------
#  What is on this PC
# ---------------------------------------------------------------------------


@dataclass
class Item:
    """One line of the report: a name, why it is there, and its files or texts ({name in the zip: text}).

    `gone` says why it has none."""

    name: str
    why: str
    paths: list = field(default_factory=list)
    texts: dict = field(default_factory=dict)
    gone: str = ""

    @property
    def key(self) -> str:
        """What tells it from the other lines."""
        return f"{self.name}|{self.why}"


@dataclass
class Found:
    """What the report can draw on: conversion runs and quiet jobs, newest first, and what Skyrim left."""

    runs: list
    jobs: list
    played: game_logs.Played


def find(session, mo2) -> Found:
    """Read every log's record; slow enough for a worker thread."""
    runs = [run_log_index.read(path) for path in run_log.existing_logs(run_log.logs_root(LOGS))]
    titles = tuple(start for *_rest, starts in JOB_LOGS for start in starts)
    jobs = [run for run in runs if run.job or run.command.startswith(titles)]
    places = [Path(session.tes5)] if session.tes5 else []
    places += [mo2.overwrite] if mo2 else []
    return Found([run for run in runs if run not in jobs], jobs, game_logs.read(places))


def title(run) -> str:
    """What a run converted, or its command when it converted no plugin."""
    if not run.plugins:
        return run.command or "Run"
    more = len(run.plugins) - 2
    return ", ".join(run.plugins[:2]) + (f" +{more}" if more > 0 else "")


def steps_text(run) -> str:
    """The steps a run went through, by their names in the window."""
    known = {key for key, *_rest in STEPS}
    done = [key for key in run.all_steps() if key in known]
    if CORE_STEPS <= set(done):
        return ALL_STEPS
    return step_names(done) or run.planned


def ending(run, open_log=None) -> tuple:
    """(text, tone) of how a run ended; `open_log` is the log being written now."""
    if run.path == open_log:
        return "Running", "run"
    if run.state == run_log_index.FAILED:
        return (f"{run.errors} error{'' if run.errors == 1 else 's'}" if run.errors else "Errors"), "bad"
    return ("Finished", "good") if run.state == run_log_index.FINISHED else ("Stopped", "warn")


def newest_with(runs: list, plugin: str, step: str = ""):
    """The newest run of `plugin` (and of its `step`, when given), or None."""
    name = plugin.lower()
    return next((run for run in runs if ((name, step) in run.keys() if step else name in map(str.lower, run.plugins))),
                None)

# ---------------------------------------------------------------------------
#  Which logs belong to the problem
# ---------------------------------------------------------------------------


def run_items(found: Found, picked: list) -> list:
    """The log of each picked run, and the last run of every master its plugins build on."""
    out = [Item(title(run), game_logs.moment(run.started), [run.path]) for run in picked]
    used = {run.path for run in picked}
    for plugin in dict.fromkeys(plugin for run in picked for plugin in run.plugins):
        for master in master_chain(record_dir(EXPORT_DIR, plugin)):
            run = newest_with(found.runs, master)
            if run is not None and run.path not in used:
                used.add(run.path)
                out.append(Item(master, f"Last run, {plugin} builds on it", [run.path]))
    return out


def session_items(played: game_logs.Played, session, when: str) -> list:
    """The Papyrus and SKSE logs of one session (None when nothing of it is left), named for `when`."""
    gone = GONE if played.papyrus_on else NOT_RECORDED
    papyrus = [session.papyrus] if session and session.papyrus else []
    runtime = session.runtime if session else []
    return [Item("Papyrus log", when, papyrus, gone="" if papyrus else gone),
            Item("Runtime logs", when, runtime, gone="" if runtime else GONE)]


def crash_items(found: Found, picked: list) -> list:
    """Each picked crash's log and the logs of the session it ended."""
    out = []
    for crash in picked:
        when = game_logs.span(crash.session) if crash.session else game_logs.moment(crash.when)
        out += [Item("Crash log", game_logs.moment(crash.when), [crash.path]),
                *session_items(found.played, crash.session, when)]
    return list({item.key: item for item in out}.values())


def _every_session(played: game_logs.Played) -> list:
    """Every Papyrus and SKSE log there is, for a user who can't say when it happened."""
    papyrus = [session.papyrus for session in played.sessions if session.papyrus]
    runtime = [path for session in played.sessions for path in session.runtime]
    why = "Every one still on this PC"
    return [Item("Papyrus logs", why, papyrus, gone="" if papyrus else NOT_RECORDED),
            Item("Runtime logs", why, runtime, gone="" if runtime else GONE)]


def _step_items(found: Found, plugin: str, game: str) -> list:
    """The newest log of each step of a game's main plugin; steps that ran last in one run share its line."""
    by_run = {}
    for step in (key for key, *_rest in STEPS):
        run = newest_with(found.runs, plugin, step)
        if run is not None:
            by_run.setdefault(run.path, (run, []))[1].append(step)
    return [Item(f"{ALL_STEPS if CORE_STEPS <= set(steps) else step_names(steps)} log",
                 f"{game} · last run {lower_day(game_logs.day(run.started))}", [run.path])
            for run, steps in by_run.values()]


def game_items(found: Found, session, plugin: str, game: str) -> list:
    """The logs of the session picked (None: every one) and the last conversion of `game`'s main `plugin`."""
    played = (session_items(found.played, session, game_logs.span(session)) if session is not None
              else _every_session(found.played))
    return played + (_step_items(found, plugin, game) if plugin else [])


def lower_day(text: str) -> str:
    """A day name inside a sentence: "Yesterday 21:14" becomes "yesterday 21:14"; a date stays."""
    return text[0].lower() + text[1:] if text.startswith(("Today", "Yesterday")) else text


def window_items(found: Found, manager_texts: dict) -> list:
    """The newest install and update logs, the window's logs, and the mod manager's list `manager_texts`."""
    out = []
    for name, why, starts in JOB_LOGS:
        job = next((job for job in found.jobs + found.runs if job.command.startswith(starts)), None)
        if job is not None:
            out.append(Item(name, f"{why}, {lower_day(game_logs.moment(job.started))}", [job.path]))
    now, before = window_log.paths(LOGS)
    out += [Item("Window log", why, [path]) for path, why in ((now, "Since TESRACT opened"), (before, "The time before"))
            if path.is_file()]
    if manager_texts:
        out.append(Item("Mod manager", "Mod list and its order", texts=manager_texts))
    return out


def manager_texts(session, mo2, staging: str) -> dict:
    """{file name: text} of the chosen mod manager's mod list and plugin order."""
    texts = {}
    if session.manager == "mo2" and mo2 is not None:
        for name in ("modlist.txt", "plugins.txt"):
            path = mo2.profile_dir() / name
            if path.is_file():
                texts[name] = decode(path.read_bytes())
    elif session.manager == "vortex" and staging and os.path.isdir(staging):
        texts["mods.txt"] = "\n".join(sorted(entry.name for entry in os.scandir(staging) if entry.is_dir()))
    if "plugins.txt" not in texts:
        texts["plugins.txt"] = "\n".join(f"{'*' if on else ''}{name}" for name, on in load_order.plugins_txt())
    return {name: text for name, text in texts.items() if text.strip()}

# ---------------------------------------------------------------------------
#  The summary
# ---------------------------------------------------------------------------


def _windows() -> str:
    """The Windows version by its build number, without WMI."""
    if sys.platform != "win32":
        return sys.platform
    build = sys.getwindowsversion().build
    return f"Windows {11 if build >= 22000 else 10} ({build})"


def _plugin_line(name: str) -> str:
    """A converted plugin and the version each of its steps last ran at."""
    by_version = {}
    ran = version_info.steps_run_at(name)
    for key, *_rest in STEPS:
        if key in ran:
            by_version.setdefault(ran[key], []).append(key)
    parts = [f"{ALL_STEPS if len(by_version) == 1 and CORE_STEPS <= set(steps) else step_names(steps)} {version}"
             for version, steps in by_version.items()]
    return f"{name}: {' · '.join(parts) or 'no record'}"


def _setting_lines(settings: dict) -> list:
    """The saved settings, long values cut."""
    return [f"{key}: {str(value)[:200]}" for key, value in sorted(settings.items())
            if not key.startswith("//") and value not in ("", None)]


def facts(session, mo2, converted: list, missing) -> dict:
    """{heading: lines} about this PC for the summary; slow enough for a worker thread."""
    game, _data = checks.skyrim_folders(session.tes5)
    skyrim = ".".join(str(n) for n in checks.skyrim_version(game)[:3]) or "not found"
    manager = {"mo2": "Mod Organizer 2", "vortex": "Vortex"}.get(session.manager, "Manual install")
    found = [f"{line['title']}: {' · '.join(filter(None, (line['status'], line['detail'])))}"
             for line in checks.skyrim_items(session, mo2)]
    versions = f"TESRACT {version_info.current_version()} · Skyrim {skyrim} · SKSE {checks.skse_version(game) or 'not found'} · {_windows()}"
    return {"Versions": [versions, f"Installed with {manager} · output in {session.out_root()}"],
            "Converted plugins": [_plugin_line(name) for name in converted] or ["None"],
            "Dependencies": found + [f"{name}: Missing" for name in sorted(missing)],
            "Settings": _setting_lines(session.cfg),
            "Load order": [f"{'' if on else '(off) '}{name}" for name, on in load_order.plugins_txt()] or ["Not found"]}


def _errors_in(path: Path) -> list:
    """The first error lines of a run log, or of a Papyrus log."""
    sink, out = runner.RunLogSink(), []
    papyrus = path.name.startswith("Papyrus")
    with open(path, encoding="utf-8", errors="replace") as handle:
        for line in handle:
            text = line.strip()
            if papyrus and " error: " in text.lower():
                out.append(text)
            elif not papyrus and text.startswith("["):
                sink.take(text.partition("]")[2].strip())
                out = sink.errors
            if len(out) >= ERRORS_SHOWN:
                break
    return [text[:ERROR_WIDTH] for text in out[:ERRORS_SHOWN]]


def error_lines(items: list) -> list:
    """The first errors of each chosen run and Papyrus log, under the log's name."""
    out = []
    for path in dict.fromkeys(path for item in items for path in item.paths):
        if not path.name.startswith(("run-", "Papyrus")):
            continue
        try:
            errors = _errors_in(path)
        except OSError:
            continue
        out += [path.name, *(f"  {text}" for text in errors)] if errors else []
    return out or ["None"]


def summary(about: dict, problem: str, text: str, items: list) -> str:
    """The summary file: versions, the problem in the user's words, then the rest of `about` and the first errors."""
    sections = {"Problem": [problem, text.strip() or "(nothing written)"], **about}
    versions = sections.pop("Versions")
    load = sections.pop("Load order")
    sections["First errors in the chosen logs"] = error_lines(items)
    sections["Load order"] = load
    lines = list(versions)
    for heading, body in sections.items():
        lines += ["", heading, *(f"  {row}" for line in body for row in line.splitlines())]
    return without_name("\n".join(lines) + "\n")

# ---------------------------------------------------------------------------
#  The zip
# ---------------------------------------------------------------------------


def _name_rule(names) -> re.Pattern | None:
    """Finds any of the user names `names` as a whole word, and its short form (BRYANT~1); None without names."""
    parts = []
    for name in sorted({name for name in names if name}, key=len, reverse=True):
        short = re.sub(r"[ .]", "", name)[:6]
        parts += [re.escape(name), re.escape(short) + r"~\d"]
    return re.compile(rf"(?<![^\W_])(?:{'|'.join(parts)})(?![^\W_])", re.IGNORECASE) if parts else None


def without_name(text: str, names=None) -> str:
    """`text` with the Windows user name (the account's and its folder's) taken out."""
    names = (os.environ.get("USERNAME", ""), Path.home().name) if names is None else names
    rule = _name_rule(names)
    return rule.sub(NAME_GONE, text) if rule else text


def _shortened(path: Path) -> bytes:
    """A file's bytes, the middle of a very long one left out."""
    size = path.stat().st_size
    with open(path, "rb") as handle:
        if size <= HEAD_KEPT + TAIL_KEPT:
            return handle.read()
        head = handle.read(HEAD_KEPT)
        handle.seek(size - TAIL_KEPT)
        left_out = f"\n\n... {run_log.format_size(size - HEAD_KEPT - TAIL_KEPT)} left out ...\n\n"
        return head + left_out.encode() + handle.read()


def _content(path: Path) -> bytes:
    """What goes into the zip for `path`: text without the user name, anything else as it is."""
    with open(path, "rb") as handle:
        start = handle.read(8192)
    if b"\0" in start and start[:2] not in (b"\xff\xfe", b"\xfe\xff"):
        return path.read_bytes()
    return without_name(decode(_shortened(path))).encode("utf-8")


def _free_name(taken: set, name: str) -> str:
    """`name`, numbered when the zip has it already, and recorded in `taken`."""
    stem, dot, ending_part = name.rpartition(".")
    found, n = name, 2
    while found.lower() in taken:
        found, n = f"{stem} ({n}){dot}{ending_part}" if dot else f"{name} ({n})", n + 1
    taken.add(found.lower())
    return found


def _fill(archive, items: list) -> None:
    """Write each item's files and texts into the open zip; a file that can't be read leaves a note."""
    taken, done = {"summary.txt"}, set()
    for item in items:
        for path in item.paths:
            if path in done:
                continue
            done.add(path)
            name = _free_name(taken, without_name(path.name))
            try:
                archive.writestr(name, _content(path))
            except OSError as exc:
                archive.writestr(name + ".txt", without_name(f"This file could not be read: {exc}"))
        for name, text in item.texts.items():
            archive.writestr(_free_name(taken, name), without_name(text))


def create(items: list, summary_text: str, folder=None) -> Path:
    """Write the report and return its path: "reports/TESRACT report 2027-01-01 1432.zip"."""
    folder = Path(folder or REPORTS)
    folder.mkdir(parents=True, exist_ok=True)
    name = f"TESRACT report {time.strftime('%Y-%m-%d %H%M')}.zip"
    target = folder / _free_name({entry.name.lower() for entry in os.scandir(folder)}, name)
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
        archive.writestr("Summary.txt", summary_text)
        _fill(archive, items)
    target.write_bytes(buffer.getvalue())
    return target
