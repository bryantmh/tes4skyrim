"""The TESRACT window: loads the Slint interface, owns the shared helpers every screen uses, and
wires the steps, the rail and the dialogs that are not one screen's own.

Slint is not thread-safe and offers no way to post from a worker, so work that blocks (reading
plugins, inspecting an archive, installing) runs on a thread and hands its result back through
`Ctx.post`; a 50 ms timer on the UI thread runs whatever was posted.
See: docs/commentary/core_gui.md#threads
"""

import datetime
import gc
import os
import queue
import threading
import time
import traceback
from pathlib import Path

import slint
from PIL import Image

import version as version_info
from core import json_files
from core.gui import exe_update, native, navmesh_editor, window_log
from core.gui.config import (NAVMESH_PINS_CONFIG_KEY, REPO_ROOT, STEPS, navmesh_pins_dir, save_setting,
                             write_default_config)
from core.gui.loadorder import MasterPick
from core.gui.session import PARALLAX_CONFIG_KEY, THEME_CONFIG_KEY, UPDATE_CHECK_CONFIG_KEY, Session
from output_layout import DATA_ROOT

#: The interface definition.
UI_FILE = Path(__file__).with_name("ui") / "app.slint"
#: The banner shown at the top of the rail and in About.
BANNER = REPO_ROOT / "docs" / "assets" / "banner.png"
#: The window and taskbar icon.
ICON = REPO_ROOT / "docs" / "assets" / "favicon.ico"
#: How often posted work and the run are checked, in milliseconds.
TICK_MS = 50
#: Shown at the start when Windows refuses files in TESRACT's own folder.
NOT_WRITABLE = ("Windows doesn't let TESRACT write to its own folder:\n{}\n\nClose TESRACT, move the whole TESRACT folder "
                "somewhere of your own, such as C:\\TESRACT, and start it from there. Program Files doesn't work.")
#: Longest the window stays hidden while its first data loads, in seconds.
STARTUP_WAIT = 20
#: Ticks between full garbage collections (the others collect only new objects).
FULL_GC_TICKS = 100
#: How long a notice stays up, in seconds.
TOAST_SECONDS = 2.6
#: The project's links, as About shows them.
LINKS = {"github": version_info.REPO_URL, "issues": f"{version_info.REPO_URL}/issues/new", "youtube": "https://www.youtube.com/@bryanthinton",
         "discord": "https://discord.gg/NTkCDfYUru"}
#: The steps of the rail: (key, title).
RAIL = (("menus", "Settings"), ("choose", "Choose"), ("convert", "Convert"), ("loadorder", "Shared mods"),
        ("install", "Install & play"))
#: Skyrim builds and what each supports, as the versions dialog shows them.
VERSIONS = (("1.6 and 1.7", "Full support · Steam, GOG, Epic"),
            ("1.5.97 Special Edition", "Full support, with Backported Extended ESL Support"),
            ("VR 1.4.15", "Full support, with Skyrim VR ESL Support"))

# ---------------------------------------------------------------------------
#  Small helpers
# ---------------------------------------------------------------------------

def model(rows) -> slint.ListModel:
    """A Slint list model of `rows` (dicts or plain values)."""
    return slint.ListModel(list(rows))


def banner_clip(path) -> tuple:
    """(x, y, width, height) of the banner's opaque area, so the rail shows no empty margin."""
    try:
        with Image.open(path) as im:
            box = (im.getchannel("A").getbbox() if im.mode == "RGBA" else None) or (0, 0, im.width, im.height)
    except (OSError, ValueError):
        return 0, 0, 0, 0
    return box[0], box[1], box[2] - box[0], box[3] - box[1]


# ---------------------------------------------------------------------------
#  Shared helpers
# ---------------------------------------------------------------------------

class Ctx:
    """What every screen controller shares: the interface, the session and the helpers."""

    def __init__(self, app, session):
        """Bind the window and the settings."""
        self.app = app
        self.ui = app.Ui
        self.session = session
        self.posted = queue.Queue()
        self.toast_until = 0.0
        self.on_yes = None
        self.on_alt = None
        self.pick = None
        self.screens = {}
        self.ticks = 0
        self.busy = 0
        #: Uncounted jobs waiting for the first counted ones to end; None once those have.
        self.held = []
        self.pending_update = None

    def post(self, fn) -> None:
        """Run `fn` on the UI thread at the next tick; safe from any thread."""
        self.posted.put(fn)

    def work(self, fn, done=None, failed=None, counted: bool = True) -> None:
        """Run `fn()` on a worker thread, then `done(result)` (or `failed(error)`) on the UI thread.

        `counted` jobs hold the window back at startup; one the window can open without passes
        False, and starts once the startup's counted jobs are done.
        """
        if not counted and self.busy and self.held is not None:
            self.held.append(lambda: self.work(fn, done, failed, counted=False))
            return
        step = int(counted)

        def _run():
            """The worker body: every failure is reported, never raised."""
            try:
                result = fn()
            except Exception as exc:
                window_log.note_error(exc)
                self.post(lambda err=exc: self._finish((failed or self.fail), err, step))
                return
            self.post(lambda: self._finish(done, result, step))

        self.busy += step
        threading.Thread(target=_run, daemon=True).start()

    def _finish(self, then, value, step: int) -> None:
        """A worker's job ended: count it done, then hand `value` to `then` (on the UI thread)."""
        self.busy -= step
        if then is not None:
            then(value)
        if not self.busy and self.held is not None:
            held, self.held = self.held, None
            for start in held:
                start()

    def run_posted(self, fn) -> None:
        """Run one posted `fn`; a failure is printed whole and shown, and never stops the window."""
        try:
            fn()
        except Exception as exc:
            traceback.print_exc()
            self.fail(exc)

    def fail(self, exc) -> None:
        """Show an unexpected error."""
        self.info("Something went wrong", str(exc))

    def toast(self, text: str) -> None:
        """Show a short notice at the bottom of the window."""
        self.ui.toast = text
        self.toast_until = time.monotonic() + TOAST_SECONDS

    def info(self, title: str, text: str) -> None:
        """Show a message with an OK button."""
        window_log.note(f"{title}: {text}")
        self.ui.info_title, self.ui.info_text = title, text
        self.ui.dialog = "info"

    def confirm(self, title: str, text: str, yes: str, no: str, on_yes, alt: str = "", on_alt=None) -> None:
        """Ask a yes/no question; `on_yes()` runs only on yes, `on_alt()` on the optional third button `alt`."""
        self.ui.confirm_title, self.ui.confirm_text = title, text
        self.ui.confirm_yes, self.ui.confirm_no, self.ui.confirm_alt = yes, no, alt
        self.on_yes, self.on_alt = on_yes, on_alt
        self.ui.dialog = "confirm"

    def open_pick(self, pick) -> None:
        """Show the list-picker dialog driven by `pick` (see `Pick`)."""
        self.pick = pick
        self.ui.pick_title, self.ui.pick_blurb = pick.title, pick.blurb
        self.ui.pick_ok, self.ui.pick_extra = pick.ok, pick.extra
        self.ui.pick_bulk = pick.bulk
        self.refresh_pick()
        self.ui.dialog = "pick"

    def refresh_pick(self) -> None:
        """Repaint the picker's rows and warning."""
        self.ui.pick_rows = model(self.pick.rows())
        self.ui.pick_warn = self.pick.warning()

    def go(self, view: str) -> None:
        """Show one step."""
        self.ui.view = view
        screen = self.screens.get(view)
        if screen is not None and hasattr(screen, "shown"):
            screen.shown()

    def pick_folder(self, title: str) -> str:
        """A folder the user picks, or ""."""
        return native.pick_folder(title, native.find_window("T.E.SR.A.C.T"))

    def pick_file(self, title: str, filters: list) -> str:
        """A file the user picks, or ""."""
        return native.pick_file(title, filters, native.find_window("T.E.SR.A.C.T"))


class Pick:
    """A list-picker dialog's content; subclasses override what they need."""

    title, blurb, ok, extra, bulk = "", "", "Done", "", True

    def rows(self) -> list:
        """The rows as PickRow dicts."""
        return []

    def warning(self) -> str:
        """A warning under the list, or ""."""
        return ""

    def toggle(self, index: int, on: bool) -> None:
        """A row was ticked or unticked."""

    def set_all(self, on: bool) -> None:
        """All or None was pressed."""

    def accept(self, ctx) -> None:
        """The main button was pressed; close the dialog when done."""
        ctx.ui.dialog = ""

    def cancel(self, ctx) -> None:
        """Cancel was pressed; close the dialog."""
        ctx.ui.dialog = ""

    def extra_clicked(self, ctx) -> None:
        """The extra button was pressed."""


def pick_row(name: str, checked: bool, detail: str = "", tag: str = "", enabled: bool = True) -> dict:
    """One PickRow."""
    return {"name": name, "detail": detail, "tag": tag, "checked": checked, "enabled": enabled}


def _bind_pick(ctx) -> None:
    """The picker dialog's callbacks, forwarded to the open `Pick`."""
    ui = ctx.ui

    def _pick_toggle(i, on):
        """Forward a tick and repaint."""
        ctx.pick.toggle(i, on)
        ctx.refresh_pick()

    def _pick_all(on):
        """Forward All/None and repaint."""
        ctx.pick.set_all(on)
        ctx.refresh_pick()

    ui.pick_toggle = _pick_toggle
    ui.pick_all = _pick_all
    ui.pick_accept = lambda: ctx.pick.accept(ctx)
    ui.pick_cancel = lambda: ctx.pick.cancel(ctx)
    ui.pick_extra_clicked = lambda: ctx.pick.extra_clicked(ctx)


def _bind_common(ctx) -> None:
    """Callbacks every dialog shares: closing, confirm answers, the picker."""
    ui = ctx.ui

    def _confirm(yes):
        """Close the question and act on yes."""
        ui.dialog = ""
        if yes and ctx.on_yes is not None:
            ctx.on_yes()

    def _confirm_alt():
        """Close the question and run its third button."""
        ui.dialog = ""
        if ctx.on_alt is not None:
            ctx.on_alt()

    ui.close_dialog = lambda: setattr(ui, "dialog", "")
    ui.confirm_answer = _confirm
    ui.confirm_alt_clicked = _confirm_alt
    _bind_pick(ctx)
    ui.go = ctx.go
    ui.open_link = lambda key: native.open_url(LINKS[key])
    ui.theme_changed = lambda mode: ctx.session.save(THEME_CONFIG_KEY, mode)


# ---------------------------------------------------------------------------
#  Advanced, navmesh, about
# ---------------------------------------------------------------------------

class Advanced:
    """The Advanced dialog: steps, mesh options, masters, and TESRACT's own settings."""

    def __init__(self, ctx, steps_owner):
        """Wire the dialog; `steps_owner` (the Choose screen) supplies the automatic steps."""
        self.ctx = ctx
        self.owner = steps_owner
        self.listed = []
        self.masters = None
        ui = ctx.ui
        ui.adv_step = self._step
        ui.adv_steps_all = lambda on: self._set_steps(self.owner.listed_steps() if on else [])
        ui.adv_auto = self._auto
        ui.adv_master = self._master
        ui.adv_masters_auto = self._masters_auto
        ui.adv_mesh_folders = lambda: self.owner.open_mesh_folders()
        ui.set_parallax = self._parallax
        ui.set_tex_only = lambda on: self._show_and_set("tex_only", on)
        ui.set_two_sided = lambda i: self._pick("two_sided", i, ("auto", "on", "off")[i], "twoSidedCollision")
        ui.set_nav_cache = lambda on: self._show_and_save("nav_cache", "cache_dl", on, "navmeshCacheDownload")
        ui.set_update_check = lambda on: self._show_and_save("update_check", "update_check", on, UPDATE_CHECK_CONFIG_KEY)
        ui.set_workers = lambda i: self._save("workers", i, "workers")
        ui.set_logs_kept = self._logs_kept

    def show(self) -> None:
        """Fill every tab from the session and open the dialog."""
        ui, s = self.ctx.ui, self.ctx.session
        self.paint_steps()
        ui.parallax = int(s.parallax)
        ui.tex_only = s.tex_only
        ui.two_sided = ("auto", "on", "off").index(s.two_sided)
        ui.nav_cache = s.cache_dl
        ui.update_check = s.update_check
        ui.worker_options = model([f"Automatic ({s.worker_count()} of {s.cpu_max})"]
                                  + [str(n) for n in range(1, s.cpu_max + 1)])
        ui.workers = s.workers
        ui.logs_kept = str(s.cfg.get("logRunsKept", 20))
        ui.mesh_folders = self.owner.mesh_folder_label()
        ui.adv_masters = model([])
        self.ctx.work(lambda: MasterPick(s), self._paint_masters)
        ui.dialog = "advanced"

    def _paint_masters(self, pick) -> None:
        """The Masters tab: every converted plugin that is no master in its own game, ticked when flagged."""
        self.masters = pick
        self.ctx.ui.adv_masters = model(pick_row(name, on, detail) for name, detail, on in pick.rows())

    def _change_masters(self, change) -> None:
        """Run `change` on the flags and repaint; a plugin open in the game or an editor keeps its flag, and says so."""
        try:
            change()
        except PermissionError as e:
            self.ctx.toast(f"{os.path.basename(e.filename or 'A plugin')} is open in another program. Close it and try again.")
        self.ctx.work(lambda: MasterPick(self.ctx.session), self._paint_masters)

    def _master(self, index: int, on: bool) -> None:
        """Flag a plugin and its masters, or clear it and everything resting on it."""
        self._change_masters(lambda: self.masters.toggle(self.masters.names[index], on))

    def _masters_auto(self) -> None:
        """Back to flagging what needs it."""
        if self.masters is not None:
            self._change_masters(self.masters.automatic)

    def paint_steps(self) -> None:
        """The Steps tab: the next run's steps, ticked."""
        auto, manual = self.owner.auto_steps(), self.ctx.session.selection.steps
        on = set(manual) if manual is not None else set(auto)
        self.listed = self.owner.listed_steps()
        labels = {key: label.split(". ", 1)[-1] for key, _f, label, *_r in STEPS}
        self.ctx.ui.adv_steps = model(pick_row(f"{i + 1}. {labels[key]}", key in on, "Needed" if key in auto else "")
                                      for i, key in enumerate(self.listed))
        self.ctx.ui.adv_steps_note = ("Your choice for the ticked plugins." if manual is not None
                                      else "Automatic: only what the ticked plugins need.")

    def _step(self, index: int, on: bool) -> None:
        """Tick or untick one step, which makes the choice manual."""
        current = self.owner.current_steps()
        key = self.listed[index]
        self._set_steps([k for k in current if k != key] + ([key] if on else []))

    def _set_steps(self, keys) -> None:
        """Make `keys` the manual step choice."""
        self.ctx.session.selection.steps = [k for k, *_ in STEPS if k in set(keys)]
        self.paint_steps()
        self.owner.replan()

    def _auto(self) -> None:
        """Go back to the automatic step choice."""
        self.ctx.session.selection.steps = None
        self.paint_steps()
        self.owner.replan()

    def _parallax(self, i: int) -> None:
        """Parallax on or off; textures-only needs it."""
        self._save("parallax", bool(i), PARALLAX_CONFIG_KEY)
        self.ctx.ui.parallax = i
        if not i:
            self.ctx.session.tex_only = False
            self.ctx.ui.tex_only = False

    def _logs_kept(self, text: str) -> None:
        """Save how many run logs to keep."""
        if text.strip().isdigit():
            self.ctx.session.save("logRunsKept", int(text))

    def _save(self, attr: str, value, key: str) -> None:
        """Set and save one setting."""
        setattr(self.ctx.session, attr, value)
        self.ctx.session.save(key, value)

    def _pick(self, attr: str, index: int, value, key: str) -> None:
        """Save a choice and show it on its switch (property `attr`)."""
        self._save(attr, value, key)
        setattr(self.ctx.ui, attr, index)

    def _show_and_set(self, attr: str, on: bool) -> None:
        """Set a session flag kept for this run only, and its tick."""
        setattr(self.ctx.session, attr, on)
        setattr(self.ctx.ui, attr, on)

    def _show_and_save(self, prop: str, attr: str, on: bool, key: str) -> None:
        """Save a setting and show it on its tick."""
        self._save(attr, on, key)
        setattr(self.ctx.ui, prop, on)


class Navmesh:
    """The navmesh editor dialog: the server, its pins folder, re-running Import."""

    def __init__(self, ctx, start_import):
        """Wire the dialog; `start_import(plugin)` runs Import for one plugin."""
        self.ctx = ctx
        self.server = navmesh_editor.EditorServer()
        self.start_import = start_import
        ui = ctx.ui
        ui.nav_toggle = self._toggle
        ui.nav_open = self._open
        ui.nav_pins = self._pins
        ui.nav_import = self._import

    def show(self, plugin: str) -> None:
        """Open the dialog, starting the server if it is not running."""
        if not self.server.running():
            self.server.start()
        self.ctx.ui.nav_plugin = plugin
        self.paint()
        self.ctx.ui.dialog = "navmesh"

    def paint(self) -> None:
        """Copy the server's state into the dialog."""
        ui = self.ctx.ui
        ui.nav_state, ui.nav_tone = self.server.state()
        ui.nav_url, ui.nav_last = self.server.url, self.server.last
        ui.pins_dir = navmesh_pins_dir()

    def _toggle(self) -> None:
        """Start or stop the editor server."""
        if self.server.running():
            self.server.stop()
        else:
            self.server.start()
        self.paint()

    def _open(self) -> None:
        """Open the running editor in the browser."""
        if self.server.url:
            native.open_url(self.server.url)

    def _import(self) -> None:
        """Close the dialog and run Import for the plugin it names."""
        self.ctx.ui.dialog = ""
        self.start_import(self.ctx.ui.nav_plugin)

    def _pins(self) -> None:
        """Pick another pins folder; a running server restarts to use it."""
        folder = self.ctx.pick_folder("Folder for your navmesh pins")
        if not folder:
            return
        save_setting(NAVMESH_PINS_CONFIG_KEY, folder)
        if self.server.running():
            self.server.stop()
            self.server.start()
        self.paint()


def _bind_about(ctx) -> None:
    """The About and versions dialogs."""
    ui, dependencies = ctx.ui, ctx.screens["dependencies"]
    current = version_info.current_version()
    ui.about_version = current + (" (development build)" if version_info.is_dev_version(current) else "")
    ui.versions = model({"k": k, "v": v} for k, v in VERSIONS)

    def _check():
        """Ask GitHub for a newer release."""
        ctx.toast("Checking for updates…")
        ctx.work(dependencies.check_update, _checked)

    def _checked(result):
        """Report the update check."""
        if not result["reachable"]:
            ctx.toast("Could not reach GitHub")
        elif result["available"]:
            ui.dialog = ""
            dependencies.update_found(result)
            if ctx.screens["convert"].busy():
                ctx.toast(f"{result['latest']} is available")
        else:
            ctx.toast("You have the newest version")

    ui.check_updates = _check
    if ctx.session.update_check:
        ctx.work(dependencies.check_update, dependencies.update_found, counted=False)


# ---------------------------------------------------------------------------
#  Building the window
# ---------------------------------------------------------------------------

def paint_rail(ctx) -> None:
    """The five steps with each one's state and one-line summary."""
    rows = []
    for i, (key, title) in enumerate(RAIL):
        screen = ctx.screens.get(key)
        state, sub = screen.rail_state() if screen is not None else ("idle", "")
        rows.append({"key": key, "num": str(i + 1), "title": title, "sub": sub, "state": state})
    ctx.ui.rail = model(rows)


def _collect_garbage(ctx) -> None:
    """Free unreachable objects on the UI thread: Slint aborts when a worker thread frees one of its objects.

    See: docs/commentary/core_gui.md#threads
    """
    ctx.ticks += 1
    gc.collect(0 if ctx.ticks % FULL_GC_TICKS else 2)


#: Asked when the window is closed during a run.
CLOSE_WHILE_RUNNING = ("Closing TESRACT stops the run. Finished steps are kept; the step running now starts over "
                       "next time.")


def _tick(ctx, drops) -> None:
    """Run posted work, expire the notice, take dropped files, ask about closing, advance the run."""
    _collect_garbage(ctx)
    while not ctx.posted.empty():
        ctx.run_posted(ctx.posted.get_nowait())
    if ctx.ui.toast and time.monotonic() > ctx.toast_until:
        ctx.ui.toast = ""
    paths = drops.take()
    if paths:
        ctx.screens["choose"].add_mod(paths[0])
        if len(paths) > 1:
            ctx.toast(f"Adding {Path(paths[0]).name}. Drop the other {len(paths) - 1} one at a time.")
    drops.hold_open = ctx.screens["convert"].busy()
    if drops.close_asked:
        drops.close_asked = False
        ctx.confirm("Stop the conversion?", CLOSE_WHILE_RUNNING, "Stop and close", "Keep running", slint.quit_event_loop)
    ctx.screens["convert"].tick()
    ctx.screens["dependencies"].ask_update()
    if ctx.ui.dialog == "navmesh":
        ctx.screens["navmesh"].paint()


def build():
    """Create the window and every screen; returns (app, ctx, timer, drops)."""
    from core.gui.choose_view import ChooseView
    from core.gui.dependencies_view import DependenciesView
    from core.gui.install_view import InstallView
    from core.gui.loadorder_view import LoadOrderView
    from core.gui.menus_view import MenusView
    from core.gui.report_view import ReportView
    from core.gui.run_view import RunView

    app = slint.load_file(UI_FILE).App()
    write_default_config()
    session = Session()
    ctx = Ctx(app, session)
    ui = ctx.ui
    ui.version = version_info.current_version()
    ui.output_path = str(session.out_root())
    app.Theme.os_dark = native.os_dark()
    app.Theme.mode = session.theme
    if BANNER.is_file():
        ui.banner = slint.Image.load_from_path(str(BANNER))
        ui.banner_x, ui.banner_y, ui.banner_w, ui.banner_h = banner_clip(BANNER)
    _bind_common(ctx)
    run = RunView(ctx)
    choose = ChooseView(ctx, run)
    ctx.screens.update(menus=MenusView(ctx), choose=choose, convert=run, loadorder=LoadOrderView(ctx, run),
                       install=InstallView(ctx), dependencies=DependenciesView(ctx))
    ctx.screens["advanced"] = Advanced(ctx, choose)
    ctx.screens["navmesh"] = Navmesh(ctx, choose.run_import_for)
    ctx.screens["report"] = ReportView(ctx)
    ui.open_dialog = lambda name: _open_dialog(ctx, name)
    ui.reload = lambda: _reload(ctx)
    _bind_about(ctx)
    drops = native.DropTarget()
    timer = slint.Timer()
    timer.start(slint.TimerMode.Repeated, datetime.timedelta(milliseconds=TICK_MS), lambda: _tick(ctx, drops))
    return app, ctx, timer, drops


def _start_checks(ctx) -> None:
    """The first reads, side by side: Dependencies (then Choose, Install), Menus, Shared mods, the clean-up."""
    ctx.screens["dependencies"].refresh(first=True)
    ctx.screens["menus"].refresh()
    ctx.screens["loadorder"].refresh()
    ctx.work(exe_update.clean_after_update)


def _reload(ctx) -> None:
    """Ctrl+R: reread every screen from the disk, for changes made outside the GUI."""
    ctx.screens["dependencies"].refresh()
    ctx.screens["menus"].refresh()
    ctx.screens["choose"].run_finished()
    ctx.screens["loadorder"].refresh()
    ctx.screens["install"].run_finished()
    if ctx.ui.view == "install":
        ctx.screens["install"].shown()
    ctx.toast("Reloaded")


def _open_dialog(ctx, name: str) -> None:
    """Open a dialog the interface asks for by name."""
    if name == "advanced":
        ctx.screens["advanced"].show()
    elif name == "navmesh":
        ctx.screens["navmesh"].show(ctx.screens["choose"].first_ticked())
    elif name == "report":
        ctx.screens["report"].show()
    else:
        ctx.ui.dialog = name


def _hook(timer, drops, splash) -> None:
    """Once Windows has created the window: its icon, files dropped on it, and the splash closes."""
    hwnd = native.find_window("T.E.SR.A.C.T")
    if hwnd:
        timer.stop()
        native.set_window_icon(hwnd, ICON)
        drops.attach(hwnd)
        splash.close()


def _load_before_showing(ctx) -> None:
    """Start the first checks and run what they post until every job is done (or STARTUP_WAIT passes).

    See: docs/commentary/core_gui.md#splash
    """
    _start_checks(ctx)
    deadline = time.monotonic() + STARTUP_WAIT
    while (ctx.busy or not ctx.posted.empty()) and time.monotonic() < deadline:
        try:
            fn = ctx.posted.get(timeout=TICK_MS / 1000)
        except queue.Empty:
            continue
        ctx.run_posted(fn)
        _collect_garbage(ctx)


def run_window(splash) -> int:
    """Build the window and its data behind `splash`, show it finished, and run until it is closed.

    Stops the run and the editor server on the way out.
    """
    gc.disable()
    window_log.start(DATA_ROOT / "logs", version_info.current_version())
    app, ctx, timer, drops = build()
    gc.freeze()
    _load_before_showing(ctx)
    if not json_files.writable(DATA_ROOT):
        ctx.info("TESRACT can't save files here", NOT_WRITABLE.format(DATA_ROOT))
    app.show()
    hooked = slint.Timer()
    hooked.start(slint.TimerMode.Repeated, datetime.timedelta(milliseconds=TICK_MS),
                 lambda: _hook(hooked, drops, splash))
    app.run()
    timer.stop()
    ctx.screens["convert"].cancel()
    ctx.screens["navmesh"].server.stop()
    if ctx.pending_update is not None:
        exe_update.restart(ctx.pending_update, start=False)
    return 0
