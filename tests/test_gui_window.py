"""The TESRACT window: the interface compiles, runs are followed and grouped, settings default sanely."""

import ast
import os
import shutil
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from core.gui import runner
from core.gui.session import Session
from core.phase_info import PHASE_INFO
from core.subprocess_flags import POPEN_FLAGS

slint = pytest.importorskip("slint")

# ---------------------------------------------------------------------------
# The interface
# ---------------------------------------------------------------------------


def test_the_interface_compiles():
    """Every .slint file loads, and the window exposes the globals the controllers bind to."""
    from core.gui.window import UI_FILE

    app = slint.load_file(UI_FILE).App()
    assert app.Ui.view == "choose" and app.Theme.mode in ("system", "dark", "light")


def test_the_window_imports_no_scipy():
    """Every GUI module loads without scipy, which only the converter's own steps need.

    See: docs/commentary/core_gui.md#light-imports
    """
    root = Path(__file__).resolve().parents[1]
    names = [f"core.gui.{p.stem}" for p in (root / "core" / "gui").glob("*.py") if p.stem != "__init__"]
    code = f"import sys, {', '.join(names)}; print('scipy' in sys.modules)"
    out = subprocess.run([sys.executable, "-c", code], cwd=root, capture_output=True, text=True, **POPEN_FLAGS)
    assert out.stdout.strip() == "False", out.stdout + out.stderr


def test_the_class_and_birthsign_question_starts_at_yes():
    """Unset, every game asks; the saved 'off' shows as No."""
    from core.gui.morrowind import MENU_KEYS, menu_choices

    assert menu_choices({})["ask"] == (["Yes", "No"], 0, ["on", "off"])
    assert menu_choices({MENU_KEYS["ask"]: "off"})["ask"][1] == 1
    assert menu_choices({})["look"][0][0] == "Automatic" and menu_choices({})["look"][1] == 0
    assert menu_choices({})["wear"] == (["Off", "Converted games", "Skyrim too"], 1, ["off", "converted", "all"])
    assert menu_choices({MENU_KEYS["wear"]: "all", MENU_KEYS["markers"]: "on"})["wear"][1] == 2
    assert [menu_choices({})[name][1] for name in ("cap", "markers")] == [0, 1]
    assert menu_choices({})["signs"] == (["Oblivion", "Morrowind"], 0, ["oblivion", "morrowind"])


def test_both_gauntlet_choices_are_settings():
    """Pairs until chosen otherwise, each choice saved under its own key as the true or false the steps read."""
    from core import gauntlet_option
    from core.gui.morrowind import MENU_KEYS, menu_choices

    for name, key in (("gauntlets", gauntlet_option.CONFIG_KEY), ("skyrim_gauntlets", gauntlet_option.SKYRIM_KEY)):
        assert MENU_KEYS[name] == key
        assert menu_choices({})[name] == (["Pairs", "Left and right"], 0, [False, True])
        assert menu_choices({key: True})[name][1] == 1


def test_the_first_start_goes_on_to_the_menus(monkeypatch):
    """Keep these and Cancel both open Menus from Choose, and stay on Dependencies while it has something to fix."""
    from core.gui import choose_view

    monkeypatch.setattr(choose_view.games, "keep_game_dirs", lambda *_: None)
    for answer, view, opened in (("accept", "choose", ["menus"]), ("cancel", "choose", ["menus"]), ("accept", "dependencies", [])):
        went, saved = [], []
        ctx = SimpleNamespace(ui=SimpleNamespace(dialog="pick", view=view), go=went.append,
                              session=SimpleNamespace(save=lambda *pair, to=saved: to.append(pair)))
        owner = SimpleNamespace(ctx=ctx, reload=lambda: None)
        owner.games_asked = lambda view=owner: choose_view.ChooseView.games_asked(view)
        getattr(choose_view.FoundGames(owner, ["C:/Game/Data"]), answer)(ctx)
        assert went == opened and saved == [(choose_view.games.GAMES_ASKED_KEY, True)] and ctx.ui.dialog == ""


def test_the_sheets_tabs_open_in_the_preview():
    """A click on a tab of the previewed character sheet opens its page; one beside the tabs changes nothing."""
    from asset_convert.ui.menu_art import STYLE_SKYRIM, menu_art
    from tools.generators.menu_preview_screens import LABELS, screen

    sheet = screen(menu_art("no such folder", STYLE_SKYRIM), "no such folder", LABELS.index("Character sheet"), "oblivion")
    name, (x, y, w, h), _hover = next(t for t in sheet.pages[0].targets if t[0] == "TabName1")
    before = sheet.frame().tobytes()
    assert sheet.press((x + w / 2, y + h / 2)) and sheet.at == 1 and sheet.frame().tobytes() != before
    assert not sheet.press((x + w / 2, y + h / 2)) and not sheet.press((5, 5)) and name


def test_uncounted_work_waits_for_the_first_counted_jobs_only():
    """At startup an uncounted job starts once the counted ones end; after that it starts at once."""
    from core.gui.window import Ctx

    ctx = Ctx(SimpleNamespace(Ui=None), None)
    ran = []
    ctx.work(lambda: ran.append("counted"))
    ctx.work(lambda: ran.append("held"), counted=False)
    ctx.posted.get(timeout=5)()
    ctx.posted.get(timeout=5)()
    assert ran == ["counted", "held"] and ctx.busy == 0
    ctx.busy = 1
    ctx.work(lambda: ran.append("later"), counted=False)
    ctx.posted.get(timeout=5)()
    assert ran[-1] == "later"


def _returns_value(fn) -> bool:
    """Whether a def has a `return <expr>` other than None."""
    return any(isinstance(n, ast.Return) and n.value is not None
               and not (isinstance(n.value, ast.Constant) and n.value.value is None) for n in ast.walk(fn))


def test_no_interface_callback_returns_a_value():
    """Slint raises on any value a void callback returns (a tuple from `lambda: (a(), b())` broke every filter)."""
    bad = []
    for path in sorted((Path(__file__).resolve().parents[1] / "core" / "gui").glob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        methods = {f.name: f for c in ast.walk(tree) if isinstance(c, ast.ClassDef)
                   for f in c.body if isinstance(f, ast.FunctionDef)}
        for node in ast.walk(tree):
            target = node.targets[0] if isinstance(node, ast.Assign) and len(node.targets) == 1 else None
            if not (isinstance(target, ast.Attribute) and getattr(target.value, "id", "") == "ui"):
                continue
            value = node.value
            if isinstance(value, ast.Lambda) and isinstance(value.body, (ast.Tuple, ast.BoolOp, ast.List, ast.Dict)):
                bad.append(f"{path.name}:{node.lineno} ui.{target.attr}")
            called = value.body.func if isinstance(value, ast.Lambda) and isinstance(value.body, ast.Call) else value
            if isinstance(called, ast.Attribute) and getattr(called.value, "id", "") == "self" \
                    and called.attr in methods and _returns_value(methods[called.attr]):
                bad.append(f"{path.name}:{node.lineno} ui.{target.attr} -> {called.attr}()")
    assert not bad


def test_a_finished_lod_rescan_never_reopens_a_closed_dialog():
    """Reset rescans on a worker; pressing Done before it ends must not show it."""
    from types import SimpleNamespace

    from core.gui.loadorder_view import LoadOrderView

    painted = []
    view = SimpleNamespace(ctx=SimpleNamespace(ui=SimpleNamespace(dialog="")), edit="old",
                           _paint_lod=lambda: painted.append(True))
    LoadOrderView._reset_read(view, "new")
    assert (view.ctx.ui.dialog, view.edit, painted) == ("", "old", [])
    view.ctx.ui.dialog = "lod"
    LoadOrderView._reset_read(view, "new")
    assert (view.edit, painted) == ("new", [True])


def test_a_plugin_unticked_in_the_lod_dialog_stays_unticked_when_reread(monkeypatch):
    """Done keeps an unticked plugin off and in its place on the next read; a plugin it never saw comes in ticked."""
    from core.gui import loadorder

    names = ["Oblivion.esm", "Morrowind_ob.esm"]
    monkeypatch.setattr(loadorder, "all_lod_plugins", lambda session: list(names))
    monkeypatch.setattr(loadorder, "_scan_lod", lambda session, n: ({x: set() for x in n}, {}, {}))
    monkeypatch.setattr(loadorder, "masters_first", lambda plugins, masters_of: list(plugins))
    session = Session(cfg={})
    pick = loadorder.LodPick(session)
    pick.toggle_plugin(1, False)
    assert pick.confirm(session) == ""
    names.insert(0, "New.esp")
    reread = loadorder.LodPick(session)
    assert (reread.order, reread.checked()) == (["Oblivion.esm", "Morrowind_ob.esm", "New.esp"],
                                                ["Oblivion.esm", "New.esp"])
    sel = session.selection
    launched = Session(cfg={"lodChoice": {"order": sel.lod_order, "off": sel.lod_off, "force": True}})
    assert loadorder.LodPick(launched).checked() == ["Oblivion.esm", "New.esp"] and launched.selection.lod_force


def test_only_morroblivion_mode_loads_the_compatibility_patch_in_place_of_morrowinds_masters():
    """The patch is no plugin of the vanilla or hybrid game; in Morroblivion mode it replaces Morrowind's masters."""
    from core.gui.morrowind import PATCH_NAME, mode_loads

    assert [mode_loads(mode, PATCH_NAME) for mode in ("vanilla", "hybrid", "morroblivion")] == [False, False, True]
    assert [mode_loads(mode, "Tribunal.esm") for mode in ("vanilla", "hybrid", "morroblivion")] == [True, True, False]
    assert mode_loads("hybrid", "TR_Mainland.esm") and mode_loads("morroblivion", "TR_Mainland.esm")
    assert [mode_loads(mode, "Morrowind_ob.esm") for mode in (None, "vanilla", "hybrid", "morroblivion")] == [
        True, False, False, True]


def test_lod_ticks_follow_the_morrowind_mode(monkeypatch):
    """Hybrid ticks Morrowind's masters and unticks Morroblivion, whatever was saved; other plugins keep the user's."""
    from core.gui import loadorder

    names = ["Morrowind.esm", "Tribunal.esm", "Oblivion.esm", "Morrowind_ob.esm", "TR_Mainland.esm"]
    monkeypatch.setattr(loadorder, "all_lod_plugins", lambda session: list(names))
    monkeypatch.setattr(loadorder, "_scan_lod", lambda session, n: ({x: set() for x in n}, {}, {}))
    saved = {"order": names, "off": ["Morrowind.esm", "Oblivion.esm"], "force": False}
    hybrid = Session(cfg={"morrowindSource": "hybrid", "lodChoice": saved})
    assert loadorder.LodPick(hybrid).checked() == ["Morrowind.esm", "Tribunal.esm", "TR_Mainland.esm"]
    morroblivion = Session(cfg={"morrowindSource": "morroblivion", "lodChoice": saved})
    assert loadorder.LodPick(morroblivion).checked() == ["Morrowind_ob.esm", "TR_Mainland.esm"]


def _lod_view(rows, plugin_status):
    """A LoadOrderView holding worldspace `rows` [(world, owners, stale)], with no window."""
    from core.gui.destinations import SKYRIM
    from core.gui.loadorder_view import LoadOrderView

    view = LoadOrderView.__new__(LoadOrderView)
    view.world_rows, view.world_ticks, view.plugin_status = rows, {}, plugin_status
    view.status, view.games = {}, (SKYRIM,)
    asked, built = [], []
    view.ctx = SimpleNamespace(session=Session(cfg={"include.lod": True}),
                               confirm=lambda *a, **k: asked.append((a, k)))
    view.build = built.append
    return view, asked, built


def test_only_out_of_date_worldspaces_start_ticked_and_a_tick_holds_until_a_run_ends():
    """The ticks start on the stale worldspaces; the user's own tick wins until `run_finished` drops it."""
    view, _asked, _built = _lod_view([("A", ["X.esm"], True), ("B", ["X.esm"], False)], {})
    assert view.ticked_worlds() == ["A"] and "lod" in view.ready_keys()
    view.world_ticks.update({"A": False, "B": True})
    assert view.ticked_worlds() == ["B"]
    view.world_ticks.clear()
    view.world_rows = [("B", ["X.esm"], False)]
    assert view.ticked_worlds() == [] and "lod" not in view.ready_keys()


def test_build_asks_only_when_a_ticked_worldspace_has_an_out_of_date_plugin():
    """A stale plugin under an unticked worldspace builds at once; under a ticked one, Build asks first."""
    from core.gui.loadorder_view import LoadOrderView

    view, asked, built = _lod_view([("A", ["Old.esm"], False), ("B", ["New.esm"], True)], {"Old.esm": "out"})
    LoadOrderView._build_ready(view)
    assert asked == [] and "lod" in built[0]
    view.world_ticks["A"] = True
    LoadOrderView._build_ready(view)
    (title, text, yes, no, _on_yes), extra = asked[0]
    assert ("Old.esm" in text, yes, no, extra["alt"]) == (True, "Build anyway", "Cancel", "Update them first")


def _run(lanes):
    """A RunView holding `lanes`, with no window and no log file."""
    from core.gui.run_view import RunView

    view = RunView.__new__(RunView)
    view.lanes, view.cmd_now, view.started, view.waiting, view.shown_frac = lanes, None, 0.0, None, 0.0
    view.planned = True
    view.lines, view.total, view.pushed, view.log_rows = [], 0, 0, []
    view.sink = SimpleNamespace(take=lambda line: None)
    return view


def test_a_failed_run_names_the_step_that_stopped_and_those_never_started():
    """Neither reads as still queued, and only the one that ran takes time."""
    from core.gui.run_view import Lane, bar_text

    lanes = [Lane("Creatures", "", 0, "creatures", ["B.esm"]), Lane("Sounds", "", 0, "sounds", ["B.esm"])]
    lanes[0].begin(10.0)
    for lane in lanes:
        lane.halt(75.0)
    view = _run(lanes)
    assert [view._sub(lane, (0, 65)) for lane in lanes] == ["Stopped", "Not started"]
    assert [lane.length(99.0, 1.0) for lane in lanes] == [65.0, 0.0]
    assert [bar_text(lane, (0, 65))[0] for lane in lanes] == ["1:05", ""]


def test_masters_flags_only_chosen_plugins_that_are_still_converted(monkeypatch):
    """A deleted plugin is skipped; with none of the choice left there is nothing to flag, and that is up to date."""
    from core.gui import loadorder, runner

    monkeypatch.setattr(loadorder, "default_master_plugins", lambda _session: ["A.esm", "B.esp"])
    monkeypatch.setattr(loadorder, "esm_flags", lambda _session, names: dict.fromkeys(names, False))
    session = SimpleNamespace(selection=SimpleNamespace(master_plugins=["b.esp", "Gone.esp"]), output="")
    assert "B.esp" in runner.global_cmd(session, "make_master") and "Gone.esp" not in runner.global_cmd(session, "make_master")
    session.selection.master_plugins = ["Gone.esp"]
    assert runner.global_stamp(session, "make_master") == ""


def test_a_step_banner_moves_to_its_lane_and_never_closes_the_one_it_started():
    """Creatures then Sounds in one command, then Meshes in the next: each lane runs and ends in turn."""
    from core.gui.run_view import Lane

    lanes = [Lane("Creatures", "", 0, "creatures", ["B.esm"]), Lane("Sounds", "", 0, "sounds", ["B.esm"]),
             Lane("Meshes", "", 1, "meshes", ["T.esm"])]
    view = _run(lanes)
    view._event("cmd", 0)
    view._event("line", PHASE_INFO["creatures"][0])
    assert [lane.state for lane in lanes] == ["run", "idle", "idle"]
    view._event("line", PHASE_INFO["sounds"][0])
    view._event("cmd", 1)
    view._event("line", PHASE_INFO["meshes"][0])
    assert [lane.state for lane in lanes] == ["done", "done", "run"]


def test_the_pack_is_the_last_sub_step_of_each_commands_last_lane(monkeypatch):
    """Each command's last lane times one pack per plugin, follows its lines, and learns under the pack's own key."""
    from core.gui import eta
    from core.gui.run_view import Lane, estimates

    learned = []
    monkeypatch.setattr(eta, "learn", lambda *args: learned.append(args[:2]))
    monkeypatch.setattr(eta, "plugin_plan", lambda plugin, steps, workers: {steps[0]: [("Voices", 5.0)]})
    monkeypatch.setattr(eta, "pack_seconds", lambda plugin: 7.0)
    lanes = [Lane("Meshes", "", 0, "meshes", ["A.esm", "B.esm"]), Lane("Sounds", "", 0, "sounds", ["A.esm", "B.esm"]),
             Lane("Export", "", 1, "export", ["A.esm"])]
    plans = estimates(lanes, 4)
    assert [[(p, name) for p, name, *_ in plan] for plan in plans] == [
        [("A.esm", "Voices"), ("B.esm", "Voices")],
        [("A.esm", "Voices"), ("B.esm", "Voices"), ("A.esm", "Packing BSAs"), ("B.esm", "Packing BSAs")],
        [("A.esm", "Voices")]]
    view, lane = _run(lanes[1:2]), lanes[1]
    lane.plan(plans[1], 0.0)
    lane.begin(0.0)
    seen = []
    for line in ("[B.esm] Converting sounds", "[A.esm] Packing BSAs...", "[A.esm] BSA pack complete: 1 written",
                 "[B.esm] Packing BSAs..."):
        view._substep(line)
        seen.append((lane.current().plugin, lane.current().name))
    assert seen == [("B.esm", "Voices"), ("A.esm", "Packing BSAs"), ("A.esm", "Packing BSAs"),
                    ("B.esm", "Packing BSAs")]
    assert learned == [("sounds", "Voices"), ("sounds", "Voices"), ("pack", "Packing BSAs")]


def _meshes_lane(plugins=("T.esm",)):
    """A Meshes lane with three sub-steps per plugin, as `eta` plans them."""
    from core.gui.run_view import Lane

    lane = Lane("Meshes", "", 0, "meshes", list(plugins))
    lane.plan([(p, name, secs, marker) for p in plugins for name, secs, marker in (
        ("Assembling Morrowind armor", 10.0, None), ("Converting NIFs", 100.0, r"^Found \d+ NIF files"),
        ("Copying textures", 20.0, r"^Copy Textures to Output"))], 0.0)
    return lane


def test_a_lane_follows_its_sub_steps_through_each_plugin(monkeypatch):
    """A sub-step's first line moves the lane to it; a later plugin's '[plugin] ' line moves to that plugin's
    first sub-step, closing whatever it skipped; the lane learns each finished sub-step's time."""
    from core.gui import eta

    learned = []
    monkeypatch.setattr(eta, "learn", lambda *args: learned.append(args))
    lane = _meshes_lane(("A.esm", "B.esm"))
    view = _run([lane])
    lane.begin(0.0)
    monkeypatch.setattr("time.monotonic", lambda: 12.0)
    view._substep("Found 900 NIF files in export")
    assert (lane.cur, lane.current().name, lane.subs[0].took()) == (1, "Converting NIFs", 12.0)
    monkeypatch.setattr("time.monotonic", lambda: 50.0)
    view._substep("[B.esm] Converting meshes (NIFs + textures)...")
    assert (lane.current().plugin, lane.current().name, lane.subs[2].took()) == ("B.esm", "Assembling Morrowind armor", 0)
    assert [(a[1], a[3]) for a in learned] == [("Assembling Morrowind armor", 12.0), ("Converting NIFs", 38.0)]
    view._substep("Found 9 NIF files in export")
    assert lane.current().name == "Converting NIFs" and lane.current().plugin == "B.esm"


def test_a_shared_mods_run_is_estimated_and_teaches_create_lod(monkeypatch):
    """Create LOD's lane is timed from the worldspaces and plugins the page chose, and learns."""
    from core.gui import eta, runner

    learned = []
    monkeypatch.setattr(eta, "learn", lambda *args: learned.append(args))
    monkeypatch.setattr(eta, "lod_plan", lambda worlds, plugins: [(eta.LOD_SUBSTEP, 900.0)]
                        if (worlds, plugins) == ({"W"}, ["F.esm"]) else [])
    view = _run([])
    view.job, view.code, view.paint, view._log = None, None, lambda force=False: None, lambda line: None
    view.tasks = SimpleNamespace(active=lambda: False)
    view.sink.begin = lambda *a: None
    view.ctx = SimpleNamespace(session=SimpleNamespace(worker_count=lambda: 4, selection=SimpleNamespace(
        lod_worldspaces=["W"], lod_from=["F.esm"])), ui=SimpleNamespace(view="loadorder"),
                               go=lambda _v: None, work=lambda fn, done, counted: done(fn()))
    monkeypatch.setattr(runner.Run, "start", lambda _self: None)
    monkeypatch.setattr(runner, "run_env", lambda *a: {})
    view.start_commands([("Create LOD", ["x"], "create_lod")], "Building the shared mods")
    assert view.lanes[0].estimate == 900.0
    view._advance(0)
    view._advance(None)
    assert [a[:3] for a in learned] == [("create_lod", eta.LOD_SUBSTEP, 900.0)]


def test_a_running_bar_never_ends_before_now_and_queued_lanes_follow_it():
    """Running: what it has run, what its sub-step still needs (a margin past its estimate) and the later
    sub-steps; the progress rate replaces the estimate once it counts; queued lanes start at its end."""
    from core.gui.run_view import OVERRUN_MIN, OVERRUN_SHARE, SPEED_PRIOR, Lane

    running, queued = _meshes_lane(), Lane("Import", "", 0, "import_", ["T.esm"])
    queued.plan([("T.esm", "Loading masters", 30.0, None)], 0.0)
    running.begin(0.0)
    view = _run([running, queued])
    assert view._times(4.0) == [(0.0, 130.0), (130.0, 160.0)]
    assert view._times(200.0)[0] == (0.0, 200.0 + OVERRUN_SHARE * 200.0 + 100.0 + 20.0)
    running.observe("Found 1000 NIF files", 10.0)
    running.report(100, 1000, 20.0)
    running.report(200, 1000, 30.0)
    assert view._times(30.0)[0] == (0.0, 30.0 + 80.0 + 20.0)
    assert view._times(30.0)[1][0] == 130.0
    running.observe("Copy Textures to Output", 300.0)
    speed = (300.0 + SPEED_PRIOR) / (110.0 + SPEED_PRIOR)
    assert view._times(330.0)[0][1] == pytest.approx(330.0 + 20.0 * speed - 30.0)
    assert view._times(400.0)[0][1] == pytest.approx(400.0 + max(OVERRUN_MIN, OVERRUN_SHARE * 100.0))


def _painted(monkeypatch, lanes, now: float):
    """(the run view, its page's fields) at `now` seconds; call the view's `paint(True)` to draw again."""
    from core.gui import run_view

    monkeypatch.setattr("time.monotonic", lambda: now)
    monkeypatch.setattr(run_view, "paint_rail", lambda ctx: None)
    view, ui = _run(lanes), SimpleNamespace(log_follow=False)
    view.ctx = SimpleNamespace(ui=ui, session=SimpleNamespace(worker_count=lambda: 4))
    view.title, view.code, view.finished_at, view.selected, view.stripe, view.painted = "Run", None, None, 0, 0, 0.0
    view.paint(True)
    return view, ui


def test_everything_the_convert_page_can_run_has_a_time(monkeypatch):
    """Each shared mod, the journal, a download, Morroblivion's patch and any plugin's every step: never a default."""
    from core.gui import eta, morrowind
    from core.gui.config import STEPS
    from core.gui.loadorder_view import EXTRAS, ITEMS
    from core.gui.run_view import Lane, estimates

    monkeypatch.setattr(eta, "corrections", dict)
    monkeypatch.setattr(eta, "content", lambda plugin: {} if plugin == "Gone.esm" else {"format": "tes4"})
    session = SimpleNamespace(selection=SimpleNamespace(lod_worldspaces=["W"], lod_from=["F.esm"]), out_root=lambda: "out")
    lanes = [Lane(a, "", 0, a, []) for _key, actions, *_r in ITEMS + EXTRAS for a in actions]
    lanes += [Lane("Journal", "", 0, "journal", []), Lane("Update", "", 0, None, [], lambda: 50_000_000)]
    lanes += [Lane(label, "", 0, key, plugins) for label, _cmd, key, plugins in morrowind.patch_items(session, "Data Files")]
    lanes += [Lane(key, "", 0, key, [plugin]) for key, *_r in STEPS for plugin in ("A.esm", "Gone.esm", "Redguard.esm")]
    for lane, plan in zip(lanes, estimates(lanes, 4, session)):
        assert plan and all(seconds > 0 for _plugin, _name, seconds, *_r in plan), (lane.label, lane.plugins)


def test_a_download_is_timed_by_its_own_progress_once_it_reports(monkeypatch):
    """Its size over this connection's speed at first, then what its `done/total MB` lines say."""
    from core.gui.run_view import Lane
    from core.release_assets import progress_line

    lane = Lane("Update", "", 0, None, [], lambda: 0)
    lane.plan([("internet", "Downloading", 100.0, None)], 0.0)
    lane.begin(0.0)
    view, ui = _painted(monkeypatch, [lane], 8.0)
    assert ui.run_time == "0:08 · about 1:32 left"
    view._substep(progress_line("Downloaded", 0, 100 << 20))
    monkeypatch.setattr("time.monotonic", lambda: 18.0)
    view._substep(progress_line("Downloaded", 50 << 20, 100 << 20))
    view.paint(True)
    assert ui.run_time == "0:18 · about 0:10 left" and list(ui.ticks)


def test_the_top_bar_is_the_elapsed_share_and_never_moves_back(monkeypatch):
    """Half the time is half the bar though no step is done; a lane that then takes longer leaves it where it was."""
    lane = _meshes_lane()
    lane.begin(0.0)
    view, ui = _painted(monkeypatch, [lane], 65.0)
    half = ui.run_frac
    assert 0.3 < half < 0.6
    lane.subs[2].estimate = 900.0
    view.paint(True)
    assert ui.run_frac == half


def test_waiting_in_the_build_queue_is_shown_and_is_nobodys_work(monkeypatch):
    """The page says what it waits for; the wait moves the running lane later and never counts as its time."""
    from core.gui.run_view import WAITING_SHOWN, WAITING_TEXT

    lane = _meshes_lane()
    lane.begin(0.0)
    view, ui = _painted(monkeypatch, [lane], 2.0)
    view._queue_line(f"  {WAITING_TEXT}: convert.py -f B.esm (0 min so far)")
    monkeypatch.setattr("time.monotonic", lambda: 302.0)
    view._hold(302.0)
    view.paint(True)
    assert (ui.run_time, ui.status_step, ui.lanes[0]["bar_text"]) == (
        "5:02 · about 2:08 once it starts", WAITING_SHOWN, WAITING_SHOWN)
    view._queue_line("[T.esm] Converting meshes")
    assert (view.waiting, lane.start, lane.subs[0].start) == (None, 300.0, 300.0)


def test_the_queue_says_it_as_the_window_listens_for_it():
    """The wait is found by the heavy lock's own words."""
    from core import heavy_lock
    from core.gui.run_view import WAITING_TEXT

    assert WAITING_TEXT in Path(heavy_lock.__file__).read_text(encoding="utf-8")


def test_an_unreadable_plugin_ends_at_once_and_the_other_lanes_keep_their_times(monkeypatch):
    """convert.py stops at a file it cannot open, so that lane is timed as the moment that takes."""
    from core.gui import eta
    from core.gui.run_view import Lane, estimates

    def plan(plugin, steps, _workers):
        """B.esm's archive has moved."""
        if plugin == "B.esm":
            raise OSError("gone")
        return {steps[0]: [("Exporting records", 5.0)]}
    monkeypatch.setattr(eta, "plugin_plan", plan)
    lanes = [Lane("Export", "", i, "export", [name]) for i, name in enumerate(("A.esm", "B.esm"))]
    assert [found[0][2] for found in estimates(lanes, 4)] == [5.0, eta.IDLE_SECONDS]


def test_a_short_sub_step_running_long_does_not_stretch_the_rest():
    """A 0.3 s sub-step that took 1 s says nothing about the run's speed (seen: a 12 s Creatures bar drawn 40 s)."""
    lane = _meshes_lane()
    lane.subs[0].estimate = 0.3
    lane.begin(0.0)
    lane.observe("Found 9 NIF files", 1.0)
    assert _run([lane])._speed() == 1.0


def test_the_bar_says_what_runs_and_a_queued_lane_its_estimate():
    """The running bar names its sub-step (and plugin when the lane has several, and its count); a queued one
    says Queued and its estimate; each has a short form for a narrow bar."""
    from core.gui.run_view import bar_text

    lane = _meshes_lane(("A.esm", "B.esm"))
    assert bar_text(lane, (0, 0)) == ("Queued · ~4:20", "Queued")
    lane.begin(0.0)
    lane.observe("Found 9 NIF files", 1.0)
    lane.report(3, 9, 2.0)
    assert bar_text(lane, (0, 0)) == ("Converting NIFs · A.esm · 3/9", "Running")


def test_the_log_waits_while_scrolled_up_and_keeps_its_last_lines():
    """New lines reach the log only while it follows its end, row by row, and only the last LOG_SHOWN of them; the
    lines are kept with their color tags."""
    from core.gui.run_view import LOG_SHOWN, RunView

    view = _run([])
    view.ctx = SimpleNamespace(ui=SimpleNamespace(log_follow=False))
    view.sink = SimpleNamespace(take=lambda line: "err" if "ERROR" in line else None)
    for i in range(LOG_SHOWN + 5):
        view._log(f"ERROR {i}" if i % 7 == 0 else str(i))
    RunView._push_log(view)
    assert view.log_rows == []
    view.ctx.ui.log_follow = True
    RunView._push_log(view)
    assert [r["text"] for r in view.log_rows] == [str(i) if i % 7 else f"ERROR {i}" for i in range(5, LOG_SHOWN + 5)]
    assert view.log_rows[-1 - (LOG_SHOWN + 4) % 7]["tag"] == "err"
    view._log("next")
    RunView._push_log(view)
    assert len(view.log_rows) == LOG_SHOWN and view.log_rows[-1] == {"text": "next", "tag": ""}
    view._copy()
    assert view.ctx.ui.log_copy.splitlines()[-1] == "next"


# ---------------------------------------------------------------------------
# Following and grouping runs
# ---------------------------------------------------------------------------

def test_every_phase_banner_names_its_step():
    """The Convert screen moves to a lane on the banner convert.py prints for it."""
    for _step, (banner, key, _scope) in PHASE_INFO.items():
        assert runner.phase_step(f"  {banner}  ") == key
    assert runner.phase_step("Reading Oblivion.esm") is None


def test_plugins_owing_the_same_steps_share_one_process():
    """One convert.py per group; steps come back in pipeline order, empty plans are dropped."""
    session = Session(cfg={})
    groups = runner.group_plugins(session, {"A.esp": ["scripts", "export"], "B.esp": ["export", "scripts"],
                                            "C.esp": ["meshes"], "D.esp": []})
    assert [(plugins, steps) for plugins, steps, _two_sided in groups] == [
        (["A.esp", "B.esp"], ["export", "scripts"]), (["C.esp"], ["meshes"])]


# ---------------------------------------------------------------------------
# Settings
# ---------------------------------------------------------------------------

def test_load_order_mods_default_on_or_off():
    """SKSE runtime, body patch, start mod and journal build unless turned off; the rest wait to be turned on."""
    session = Session(cfg={})
    assert [k for k in ("runtime", "body", "start", "journal", "masters", "lod", "ui") if session.included(k)] == [
        "runtime", "body", "start", "journal"]
    session.cfg["include.lod"] = True
    session.cfg["include.journal"] = False
    session.cfg["include.runtime"] = False
    assert session.included("lod") and not session.included("journal") and not session.included("runtime")


def test_the_runtime_reads_out_of_date_when_any_built_dll_is_newer_than_its_packaged_copy(tmp_path, monkeypatch):
    """A rebuilt DLL other than TESRuntime.dll, on a fresh launch with nothing remembered, needs packaging."""
    from tools.release import runtime_files

    dist, out = tmp_path / "dist", tmp_path / "out"
    files = [(dist / name, runtime_files.PLUGINS / name) for name in ("TESRuntime.dll", "MorrowindRuntime.dll")]
    for src, arc in files:
        src.parent.mkdir(exist_ok=True)
        src.write_bytes(b"old")
        (out / runtime_files.MOD_NAME / arc).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, out / runtime_files.MOD_NAME / arc)
    monkeypatch.setitem(runtime_files.MODS, runtime_files.MOD_NAME, (tuple(files), ()))
    monkeypatch.setattr(runtime_files.source_registry, "directory_for", lambda *_a: None)
    monkeypatch.setattr(runner, "choices_packaged", lambda *_a: True)
    session = SimpleNamespace(out_root=lambda: out, cfg={})
    assert runner.global_is_current(session, "package_runtime_dll", {})
    files[1][0].write_bytes(b"rebuilt")
    assert not runner.global_is_current(session, "package_runtime_dll", {})


# ---------------------------------------------------------------------------
# Starting other programs
# ---------------------------------------------------------------------------

def test_a_script_is_named_by_its_module_for_the_exe():
    """Inside TESRACT.exe a script runs as `--tesract-run <module>`; the name comes from its path."""
    from core import python_cmd

    script = python_cmd.CODE_ROOT / "tools" / "release" / "pack_lod.py"
    assert python_cmd.module_name(script) == "tools.release.pack_lod"
    assert python_cmd.python_cmd(script, "--output-dir", 3)[1:] == ["-u", str(script), "--output-dir", "3"]


def test_run_from_argv_runs_the_named_module_as_main(capsys):
    """The exe's entry point runs the module it was asked for, with the arguments after it."""
    from core import python_cmd

    assert not python_cmd.run_from_argv(["TESRACT.exe"])
    with pytest.raises(SystemExit):
        python_cmd.run_from_argv(["TESRACT.exe", python_cmd.RUN_FLAG, "tools.release.pack_lod", "--help"])
    assert "usage" in capsys.readouterr().out.lower()


def test_every_module_the_exe_runs_has_a_main():
    """TESRACT.exe runs a module by calling its main(); a module without one would do nothing there."""
    import ast

    from core.python_cmd import CODE_ROOT
    from tools.release.build_exe import RUN_MODULES

    for module in RUN_MODULES:
        tree = ast.parse(CODE_ROOT.joinpath(*module.split(".")).with_suffix(".py").read_text(encoding="utf-8"))
        assert any(isinstance(n, ast.FunctionDef) and n.name == "main" for n in tree.body), module
