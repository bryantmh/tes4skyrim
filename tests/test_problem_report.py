"""The problem report: what a run log records, which logs belong to a problem, and what the zip holds.

See: docs/commentary/core_gui.md#report
"""
import os
import time
import zipfile
from types import SimpleNamespace

import pytest

from core import run_log, run_log_index
from core.gui import game_logs, report
from core.phase_info import PHASE_INFO
from core.user_files import DOCUMENTS_ENV

#: Noon on a fixed day, so no session crosses midnight.
NOON = time.mktime((2026, 12, 20, 12, 0, 0, 0, 0, -1))
HOUR = 3600


def write_run(folder, when, plugins, steps=(), ending="EXIT: OK", body=(), **header):
    """A run log of `plugins` through `steps`, as the window writes one; returns its path."""
    stamp = time.localtime(when)
    lines = [f"# Started:  {time.strftime('%Y-%m-%d %H:%M:%S', stamp)}"]
    lines += [f"# {key}: {value}" for key, value in {"Command": "Convert", "File": plugins, **header}.items()]
    lines += [f"[   0:01.0    +0.0 ] {line}" for line in (*(PHASE_INFO[step][0] for step in steps), *body)]
    lines += [f"# Finished: now  (1s)  {ending}"] if ending else []
    path = folder / f"run-{time.strftime('%Y%m%d-%H%M%S', stamp)}-{plugins or 'global'}.log"
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def dated(path, text, when):
    """Write a file last changed at `when`."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    os.utime(path, (when, when))
    return path


@pytest.fixture
def skyrim(tmp_path, monkeypatch):
    """Skyrim's folder under a made-up Documents."""
    monkeypatch.setenv(DOCUMENTS_ENV, str(tmp_path))
    return tmp_path / "My Games" / "Skyrim Special Edition"


def papyrus(skyrim, number, start, end):
    """Papyrus log `number` of a session from `start` to `end`."""
    opened = time.strftime("%m/%d/%Y - %I:%M:%S%p", time.localtime(start))
    return dated(skyrim / "Logs" / "Script" / f"Papyrus.{number}.log", f"[{opened}] Papyrus log opened (PC)\n", end)


@pytest.mark.parametrize("ending, body, state", [
    ("EXIT: OK", (), run_log_index.FINISHED), ("EXIT: 0", (), run_log_index.FINISHED),
    ("EXIT: ERRORS", (), run_log_index.FAILED), ("EXIT: 1", (), run_log_index.FAILED),
    ("EXIT: ERRORS", ("  CANCELLED",), run_log_index.STOPPED), ("EXIT: 143", (), run_log_index.STOPPED),
    ("", (), run_log_index.STOPPED)])
def test_how_a_run_ended(tmp_path, ending, body, state):
    """The footer says it; a cancelled run and one without a footer were stopped."""
    assert run_log_index.read(write_run(tmp_path, NOON, "A.esm", ending=ending, body=body)).state == state


def test_steps_belong_to_the_command_that_ran_them(tmp_path):
    """One run of two commands: each plugin has only its steps, and names with spaces stay whole."""
    body = ("Running: python convert.py -f A.esm My Mod.esp --export-only", PHASE_INFO["export"][0],
            "Running: python convert.py -f B.esm --scripts-only", PHASE_INFO["scripts"][0],
            "  ERROR SUMMARY (3 error lines):")
    run = run_log_index.read(write_run(tmp_path, NOON, "A.esm, My Mod.esp, B.esm", body=body, ending="EXIT: ERRORS"))
    assert run.steps == {"A.esm": ["export"], "My Mod.esp": ["export"], "B.esm": ["scripts"]}
    assert report.ending(run) == ("3 errors", "bad")


def test_a_command_line_run_is_read_by_its_command(tmp_path):
    """A bare convert.py run has no File line; its plugins come from -f."""
    path = write_run(tmp_path, NOON, "", ("import",), Command="convert.py -f A Mod.esp B.esm --import-only")
    assert run_log_index.read(path).steps == {"A Mod.esp": ["import_"], "B.esm": ["import_"]}


def test_pruning_keeps_the_last_log_of_every_step(tmp_path):
    """Old logs go, except the newest one that converted a plugin through a step."""
    meshes = write_run(tmp_path, NOON, "A.esm", ("meshes",))
    old = write_run(tmp_path, NOON + 60, "A.esm", ("scripts",))
    newest = [write_run(tmp_path, NOON + 60 * n, "A.esm", ("scripts",)) for n in (2, 3)]
    assert run_log.prune(tmp_path, keep=3)
    assert sorted(tmp_path.iterdir()) == sorted([meshes, *newest]) and not old.exists()


def test_sessions_own_their_logs(skyrim):
    """The SKSE logs belong to the last start only; a crash finds the session it ended, or none."""
    papyrus(skyrim, 0, NOON, NOON + HOUR)
    papyrus(skyrim, 1, NOON - 3 * HOUR, NOON - 2 * HOUR)
    dated(skyrim / "SKSE" / "skse64.log", "", NOON - 20)
    dated(skyrim / "SKSE" / "LegacyRuntime.log", "", NOON + HOUR)
    dated(skyrim / "SKSE" / "CreatureRuntime.log", "", NOON - 50 * HOUR)
    for when in (NOON + HOUR, NOON - 100 * HOUR):
        name = time.strftime("crash-%Y-%m-%d-%H-%M-%S.log", time.localtime(when))
        dated(skyrim / "SKSE" / name, "Unhandled exception at 0x7FF6 SkyrimSE.exe+0123ABC\n", when)
    dated(skyrim / "SKSE" / "CrashLogger.log", "", NOON)
    played = game_logs.read()
    last, before = played.sessions
    assert [path.name for path in last.runtime] == ["LegacyRuntime.log", "skse64.log"] and not before.runtime
    assert [(crash.module, crash.session) for crash in played.crashes] == [("SkyrimSE.exe", last), ("SkyrimSE.exe", None)]


def test_a_pc_without_papyrus_logs_says_so(skyrim):
    """Papyrus logging is off by default: the session comes from SKSE's logs, its Papyrus log was never recorded."""
    dated(skyrim / "SKSE" / "skse64.log", "", NOON)
    dated(skyrim / "SKSE" / "LegacyRuntime.log", "", NOON + HOUR)
    played = game_logs.read()
    log, runtime = report.session_items(played, played.sessions[0], "then")
    assert log.gone == report.NOT_RECORDED and len(runtime.paths) == 2


def test_a_lost_session_says_its_logs_are_gone(skyrim):
    """A crash older than the four Papyrus logs Skyrim keeps."""
    papyrus(skyrim, 0, NOON, NOON + HOUR)
    assert {item.gone for item in report.session_items(game_logs.read(), None, "then")} == {report.GONE}


def test_a_game_takes_the_last_log_of_each_step(tmp_path, skyrim):
    """The newest log is rarely the one that converted the models; steps of one run share a line."""
    runs = [run_log_index.read(write_run(tmp_path, when, "A.esm", steps)) for when, steps in
            ((NOON + 120, ("scripts",)), (NOON + 60, ("import", "scripts")), (NOON, ("meshes", "import")))]
    found = report.Found(runs, [], game_logs.read())
    steps = [item for item in report.game_items(found, None, "a.esm", "Game") if "last run" in item.why]
    assert [(item.name, item.paths) for item in steps] == [
        ("Models and textures log", [runs[2].path]), ("Build the Skyrim plugin log", [runs[1].path]),
        ("Scripts log", [runs[0].path])]


@pytest.mark.parametrize("text, clean", [
    (r"C:\Users\Zoe Smith\Documents", r"C:\Users\[user name]\Documents"),
    ("c:/users/zoe smith/x", "c:/users/[user name]/x"),
    (r"C:\Users\ZOESMI~1\AppData", r"C:\Users\[user name]\AppData"),
    ("Zoe Smithson", "Zoe Smithson")])
def test_the_user_name_is_taken_out(text, clean):
    """In any case and in the short form Windows makes of it, but only as a whole word."""
    assert report.without_name(text, ["Zoe Smith"]) == clean


def test_the_zip_holds_the_kept_logs_without_the_name(tmp_path, monkeypatch):
    """Texts are cleaned, other files copied as they are, equal names numbered, and a lost file leaves a note."""
    monkeypatch.setenv("USERNAME", "Zoe")
    first, second = tmp_path / "a" / "Zoe.log", tmp_path / "b" / "Zoe.log"
    for path in (first, second):
        dated(path, r"C:\Users\Zoe\x", NOON)
    picture = tmp_path / "shot.png"
    picture.write_bytes(b"\x89PNG\0Zoe")
    items = [report.Item("Logs", "", [first, second, picture, tmp_path / "gone.log"]),
             report.Item("Mod manager", "", texts={"modlist.txt": "+Zoe's mod"})]
    made = report.create(items, "the summary", tmp_path / "out")
    again = report.create([], "the summary", tmp_path / "out")
    assert made != again and made.name.startswith("TESRACT report ")
    with zipfile.ZipFile(made) as archive:
        texts = {name: archive.read(name) for name in archive.namelist()}
    assert list(texts) == ["Summary.txt", "[user name].log", "[user name] (2).log", "shot.png", "gone.log.txt",
                           "modlist.txt"]
    assert texts["[user name].log"] == rb"C:\Users\[user name]\x" and texts["shot.png"] == b"\x89PNG\0Zoe"
    assert texts["modlist.txt"] == b"+[user name]'s mod"


def test_a_very_long_log_keeps_its_start_and_end(tmp_path, monkeypatch):
    """The errors of a long log are at either end; its middle is left out, and says so."""
    monkeypatch.setattr(report, "HEAD_KEPT", 10)
    monkeypatch.setattr(report, "TAIL_KEPT", 10)
    made = report.create([report.Item("Log", "", [dated(tmp_path / "x.log", "start" * 2 + "m" * 2000 + "ending" * 2, NOON)])],
                         "", tmp_path / "out")
    text = zipfile.ZipFile(made).read("x.log").decode()
    assert text.startswith("startstart\n") and text.endswith("dingending") and "2.0 KB left out" in text


def test_the_summary_quotes_the_first_errors(tmp_path):
    """The user's words, and the errors of the chosen logs under each log's name."""
    path = write_run(tmp_path, NOON, "A.esm", body=("all well", "ERROR: no such drive", "  FAILED (exit 1)"))
    about = {"Versions": ["TESRACT 1"], "Converted plugins": ["A.esm: all"], "Load order": ["A.esm"]}
    text = report.summary(about, "A conversion failed", "It stopped.\nTwice.", [report.Item("A", "", [path])])
    assert text.startswith("TESRACT 1\n\nProblem\n  A conversion failed\n  It stopped.\n  Twice.\n")
    assert f"{path.name}\n    ERROR: no such drive\n\nLoad order" in text


def test_the_mod_managers_list_comes_from_the_one_in_use(tmp_path):
    """Mod Organizer 2's profile has both lists; Vortex's staging folder names the mods."""
    for name in ("modlist.txt", "plugins.txt"):
        dated(tmp_path / name, name, NOON)
    mo2 = SimpleNamespace(profile_dir=lambda: tmp_path)
    assert list(report.manager_texts(SimpleNamespace(manager="mo2"), mo2, "")) == ["modlist.txt", "plugins.txt"]
    (tmp_path / "staging" / "SkyUI").mkdir(parents=True)
    assert report.manager_texts(SimpleNamespace(manager="vortex"), None, str(tmp_path / "staging"))["mods.txt"] == "SkyUI"
