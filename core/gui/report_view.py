"""The "Report a problem" window: the user says what happened and picks the run, the crash or the time it happened in.

The right-hand list follows the picks and shows every log that goes in, each of which can be left out. Nothing is
assumed from a log being the newest, except which row starts ticked.
See: docs/commentary/core_gui.md#report
"""

from pathlib import Path

from core.gui import game_logs, install, native, report
from core.gui.window import model
from core.run_log import format_size
from core.run_log_index import FAILED

#: The kinds of problem, in `report`'s order, as the window names them.
KINDS = ("A conversion failed", "The game crashed", "Something is wrong in the game", "TESRACT or installing")
#: The last choice of the time a problem was seen.
NOT_SURE = "Not sure"
#: What the left-hand list says while it is empty: the logs are being read, or there are none, by kind.
READING, NONE_LEFT = "Looking for logs…", ("No conversion logs on this PC.", "No crash logs on this PC.", "", "")


class ReportView:
    """The report being put together; the text and the added files last until a report is created."""

    def __init__(self, ctx):
        """Wire the window; logs are read each time it opens."""
        self.ctx = ctx
        self.found = None
        self.about = {}
        self.manager = {}
        self.kind = report.CONVERSION
        self.picked = {report.CONVERSION: set(), report.CRASH: set()}
        self.game = self.when = 0
        self.off = set()
        self.files = []
        self.made = None
        ui = ctx.ui
        ui.report_kinds = model(KINDS)
        ui.report_pick_kind = lambda i: self._set("kind", i)
        ui.report_pick = self._pick
        ui.report_pick_game = lambda i: self._set("game", i)
        ui.report_pick_when = lambda i: self._set("when", i)
        ui.report_include = self._include
        ui.report_add_file = self._add_file
        ui.report_read = self._read
        ui.report_create = self._create
        ui.report_show_file = lambda: native.show_file(self.made)
        ui.report_this = lambda: self.show(ctx.screens["convert"].log_path)

    def show(self, run_log=None) -> None:
        """Open the window at once and read the logs; `run_log` starts ticked, else the newest failed run."""
        self.found, self.about, self.off = None, {}, set()
        self.kind = report.CONVERSION if run_log else self.kind
        self.picked = {report.CONVERSION: {run_log} if run_log else set(), report.CRASH: set()}
        self.game = self.when = 0
        self.ctx.ui.report_stage = "edit"
        self.paint()
        self.ctx.ui.dialog = "report"
        session, mo2 = self.ctx.session, self._mo2()
        self.ctx.work(lambda: report.find(session, mo2), self._show_found, counted=False)
        self.ctx.work(self._read_pc, self._show_pc, counted=False)

    def _mo2(self):
        """The Mod Organizer 2 instance Dependencies found, or None."""
        return self.ctx.screens["dependencies"].mo2

    def _read_pc(self) -> tuple:
        """(the summary's facts, the mod manager's lists), read on a worker."""
        session, mo2 = self.ctx.session, self._mo2()
        converted = [name for name, row in self.ctx.screens["choose"].all_rows().items() if row["status"] != "new"]
        staging = install.vortex_staging(session.cfg.get("vortex.staging", "")) if session.manager == "vortex" else ""
        return (report.facts(session, mo2, converted, self.ctx.screens["dependencies"].missing),
                report.manager_texts(session, mo2, staging))

    def _show_found(self, found) -> None:
        """The logs are read: tick the newest failed run and the newest crash, unless a run was handed over."""
        self.found = found
        if not self.picked[report.CONVERSION]:
            failed = next((run for run in found.runs if run.state == FAILED), None)
            self.picked[report.CONVERSION] = {failed.path} if failed else set()
        self.picked[report.CRASH] = {crash.path for crash in found.played.crashes[:1]}
        self.paint()

    def _show_pc(self, read: tuple) -> None:
        """The PC's facts are read: the report can be created."""
        self.about, self.manager = read
        self.paint()

    def _games(self) -> list:
        """(name, main converted plugin) of every game with something converted."""
        view, out = self.ctx.screens["choose"], []
        for game in view.games:
            done = [row for row in view.rows.get(game["id"], []) if row["status"] != "new"]
            if done:
                out.append((game["name"], next((row for row in done if row["base"]), done[0])["name"]))
        return out

    def _choices(self) -> list:
        """What the left-hand list offers for the kind picked: runs or crashes."""
        if self.found is None or self.kind not in self.picked:
            return []
        return self.found.runs if self.kind == report.CONVERSION else self.found.played.crashes

    def items(self) -> list:
        """The report's lines for what is picked, in the order shown."""
        if self.found is None:
            return []
        chosen = [choice for choice in self._choices() if choice.path in self.picked[self.kind]]
        if self.kind == report.CONVERSION:
            out = report.run_items(self.found, chosen)
        elif self.kind == report.CRASH:
            out = report.crash_items(self.found, chosen)
        elif self.kind == report.GAME:
            out = self._game_items()
        else:
            out = report.window_items(self.found, self.manager)
        return out + [report.Item(path.name, "Added by you", [path]) for path in self.files]

    def _game_items(self) -> list:
        """The lines for a problem seen in the game."""
        games, sessions = self._games(), self.found.played.sessions
        name, plugin = games[min(self.game, len(games) - 1)] if games else ("", "")
        return report.game_items(self.found, sessions[self.when] if self.when < len(sessions) else None, plugin, name)

    def _kept(self) -> list:
        """The lines that go in: not unticked, and still on this PC."""
        return [item for item in self.items() if item.key not in self.off and not item.gone]

    def _set(self, name: str, value) -> None:
        """Take one choice and repaint."""
        setattr(self, name, value)
        self.paint()

    def _pick(self, index: int, on: bool) -> None:
        """Tick or untick a run or a crash."""
        path = self._choices()[index].path
        (self.picked[self.kind].add if on else self.picked[self.kind].discard)(path)
        self.paint()

    def _include(self, index: int, on: bool) -> None:
        """Leave a line out, or put it back."""
        key = self.items()[index].key
        (self.off.discard if on else self.off.add)(key)
        self.paint()

    def _add_file(self) -> None:
        """Add a file the user picks, such as a screenshot or a save."""
        path = self.ctx.pick_file("Add a file to the report", [("All files", "*.*")])
        if path and Path(path) not in self.files:
            self.files.append(Path(path))
            self.paint()

    def _choice_row(self, choice) -> dict:
        """A run's or a crash's row in the left-hand list."""
        row = {"note": "", "status": "", "tone": "idle", "gone": False, "checked": choice.path in self.picked[self.kind]}
        if self.kind == report.CRASH:
            return {**row, "name": game_logs.moment(choice.when), "note": choice.module}
        status, tone = report.ending(choice, self.ctx.screens["convert"].sink.path())
        when = game_logs.moment(choice.started)
        return {**row, "name": report.title(choice), "status": status, "tone": tone,
                "note": " · ".join(filter(None, (when, report.steps_text(choice))))}

    def paint(self) -> None:
        """Show the picks and the lines they bring in."""
        ui = self.ctx.ui
        ui.report_kind = self.kind
        choices = self._choices()
        ui.report_choices = model(map(self._choice_row, choices))
        ui.report_empty = READING if self.found is None else "" if choices else NONE_LEFT[self.kind]
        ui.report_games = model(name for name, _plugin in self._games())
        sessions = self.found.played.sessions if self.found else []
        ui.report_times = model([game_logs.span(session) for session in sessions] + [NOT_SURE])
        ui.report_game, ui.report_when = self.game, self.when
        ui.report_items = model({"name": item.name, "note": item.why, "status": item.gone, "tone": "warn",
                                 "gone": bool(item.gone), "checked": item.key not in self.off} for item in self.items())
        ui.report_ready = self.found is not None and bool(self.about)

    def _read(self) -> None:
        """Show the summary as it goes into the report."""
        ui = self.ctx.ui
        ui.report_summary = report.summary(self.about, KINDS[self.kind], ui.report_text, self._kept())
        ui.report_stage = "read"

    def _create(self) -> None:
        """Write the zip on a worker, then show where it is."""
        items, text = self._kept(), self.ctx.ui.report_text
        about, kind = self.about, KINDS[self.kind]
        self.ctx.ui.report_ready = False
        self.ctx.work(lambda: report.create(items, report.summary(about, kind, text, items)), self._created)

    def _created(self, path: Path) -> None:
        """The zip is written: show its name and size, and start the next report empty."""
        ui = self.ctx.ui
        self.made, self.files = path, []
        ui.report_text = ""
        ui.report_file, ui.report_size = path.name, format_size(path.stat().st_size)
        ui.report_stage = "ready"
