"""Dependencies: what this PC has, the tools the steps need, and where things go.

Checked on every start on a worker thread. The window opens here only while Skyrim, SKSE or the Address Library is
missing; a button under the steps opens it, and says how much there is to fix.
See: docs/commentary/core_gui.md#dependencies
"""

import preflight
import version as version_info
import slint

from asset_convert.sources.skyrim_assets import set_skyrim_data
from core.gui import checks, exe_update, games, install, native, patch_notes
from core.gui.config import step_names
from core.gui.destinations import ENDERAL, SKYRIM, enderal_data
from core.gui.window import model
from core.mo2 import find_mo2
from source_paths import data_folder

#: Lines whose problems make the window open here.
BLOCKING = frozenset({"skyrim", "skse", "addresslib"})
#: Setting: the question whether to download xWMAEncode was asked.
XWMA_ASKED_KEY = "xwmaAsked"
#: Folder line -> (the setting it is saved as, what the folder picker asks for).
FOLDERS = {"skyrim": ("tes5DataPath", "Skyrim Special Edition's folder"),
           "enderal": ("enderalDataPath", "Enderal Special Edition's folder"),
           "output": ("outputDir", "Folder for converted output"),
           "mo2": (SKYRIM.mo2_key, "Mod Organizer 2's folder"),
           "mo2-enderal": (ENDERAL.mo2_key, "Mod Organizer 2's Enderal instance"),
           "staging": (SKYRIM.staging_key, "Vortex's staging folder for Skyrim SE"),
           "staging-enderal": (ENDERAL.staging_key, "Vortex's staging folder for Enderal SE")}


class DependenciesView:
    """The Dependencies screen and what it found, for the other screens to read."""

    def __init__(self, ctx):
        """Wire the screen; nothing is checked until `refresh`."""
        self.ctx = ctx
        self.mo2 = None
        self.mo2_enderal = None
        self.enderal = ""
        self.vortex = ""
        self.missing = {}
        self.update_due = False
        ui = ctx.ui
        ui.dependency_act = self._act
        ui.dependencies_done = lambda: ctx.go("menus" if ctx.screens["menus"].due else "choose")
        ui.recheck = lambda: self.refresh()
        ui.update_accept = self._update
        ui.update_button = "Update" if exe_update.can_update() else "Open download page"

    def refresh(self, first: bool = False) -> None:
        """Check everything on a worker, then paint (and at the start, pick the opening screen)."""
        self.ctx.ui.status_step = "Checking this PC…"
        self.ctx.work(self._check, lambda found: self._paint(found, first))

    def _check(self) -> dict:
        """Every line, read from the disk."""
        session = self.ctx.session
        mo2 = find_mo2(session.cfg.get("mo2Path", ""))
        enderal = enderal_data(session.cfg)
        mo2_enderal = find_mo2(session.cfg.get(ENDERAL.mo2_key, ""), ENDERAL.instances) if enderal else None
        vortex = install.find_vortex()
        staging = install.vortex_staging(session.cfg.get("vortex.staging", "")) if vortex else ""
        targets = [("Mod Organizer 2's mods folder", str(mo2.mods) if mo2 else ""), ("Vortex's staging folder", staging)]
        places = checks.place_items(session, mo2, vortex)
        missing = checks.missing_tools()
        if enderal:
            places += checks.enderal_places(session, mo2_enderal, vortex)
        return {"skyrim": checks.skyrim_items(session, mo2) + [checks.enderal_item(enderal, mo2_enderal)],
                "tools": checks.tool_items(missing), "missing": missing, "places": places, "mo2": mo2, "vortex": vortex,
                "enderal": enderal, "mo2_enderal": mo2_enderal,
                "drive": install.drive_notice(session.out_root(), targets)}

    def _paint(self, found: dict, first: bool) -> None:
        """Show what was found."""
        ui = self.ctx.ui
        self.mo2, self.vortex = found["mo2"], found["vortex"]
        self.enderal, self.mo2_enderal, self.missing = found["enderal"], found["mo2_enderal"], found["missing"]
        ui.drive_notice = found["drive"]
        ui.skyrim_checks = model(found["skyrim"])
        ui.tool_checks = model(found["tools"])
        ui.place_checks = model(found["places"])
        lines = found["skyrim"] + found["tools"]
        problems = sum(1 for line in lines if line["highlight"])
        ui.dependencies_note, ui.dependencies_warn = f"{problems} to fix" if problems else "All found", problems > 0
        blocked = any(line["highlight"] and line["key"] in BLOCKING for line in lines)
        ui.status_step = "Ready"
        for screen in ("install", "choose"):
            self.ctx.screens[screen].pc_checked()
        if first:
            self.ctx.go("dependencies" if blocked else "choose")
            if self.ctx.session.cfg.get(games.GAMES_ASKED_KEY):
                self.offer_xwma()

    def lacks(self, steps) -> str:
        """The go bar's line naming a tool one of the step keys `steps` needs and this PC lacks, or ""."""
        for tool, (_purpose, _how, labels) in sorted(self.missing.items()):
            step = next((key for key in steps if preflight.PHASE_LABELS.get(key.rstrip("_")) in labels), None)
            if step:
                return f"{step_names([step])} needs {tool}: see Dependencies"
        return ""

    def offer_xwma(self) -> None:
        """Ask once whether to download a missing xWMAEncode, beside the pages; Dependencies keeps offering it."""
        session = self.ctx.session
        if checks.XWMA_TARGET.name not in self.missing or session.cfg.get(XWMA_ASKED_KEY):
            return
        session.save(XWMA_ASKED_KEY, True)
        run = self.ctx.screens["convert"]
        self.ctx.confirm("Download xWMAEncode?", "Voice lines are converted with Microsoft's xWMAEncode, which can't be "
                         f"included with TESRACT. It comes in a {checks.DXSDK_SIZE // 2 ** 20} MB download from Microsoft, "
                         "of which only xWMAEncode is kept.", "Download", "Not now",
                         lambda: run.start_task("Getting xWMAEncode", checks.fetch_xwma, lambda _r: self.refresh()))

    def _act(self, key: str, button: int) -> None:
        """A button on a line was pressed (1 is the right-hand one, 2 the one beside it)."""
        if key == "update":
            self._act_update(button)
            return
        if key == "version":
            self.ctx.ui.dialog = "versions"
        elif key == "xwma":
            self._fetch_xwma() if button == 1 else self._locate_xwma()
        elif key in checks.PAGES:
            native.open_url(checks.PAGES[key])
        else:
            self._folder(key, button)

    def _act_update(self, button: int) -> None:
        """The newer release's line: 1 asks whether to update, 2 opens the releases page."""
        if button == 1:
            self.ctx.ui.dialog = "update"
        else:
            native.open_url(version_info.RELEASES_URL)

    @staticmethod
    def check_update() -> dict:
        """`version.check_for_update`, with the patch notes of every newer release as "notes" (NETWORK CALL)."""
        result = version_info.check_for_update()
        return {**result, "notes": patch_notes.fetch(result["current"]) if result["available"] else []}

    def update_found(self, result: dict) -> None:
        """A check ended: a newer release shows in the rail, and `ask_update` asks about it."""
        if result["available"]:
            self.ctx.ui.update_version = result["latest"]
            self.ctx.ui.update_notes = model(result["notes"])
            self.update_due = True

    def ask_update(self) -> None:
        """Ask once whether to install the release a check found, when no dialog is open and nothing runs.

        See: docs/commentary/core_gui.md#update-question
        """
        ctx = self.ctx
        if not self.update_due or ctx.ui.dialog or ctx.busy:
            return
        run = ctx.screens["convert"]
        if run.busy() or run.tasks.active():
            return
        self.update_due = False
        ctx.ui.dialog = "update"

    def _update(self) -> None:
        """Download the new version beside this one and offer to restart into it; from source, open its page."""
        if not exe_update.can_update():
            native.open_url(version_info.RELEASES_URL)
            return
        tag = self.ctx.ui.update_version
        ctx = self.ctx

        def _restart(exe):
            """Finish the update in a new process and close this window."""
            ctx.pending_update = None
            exe_update.restart(exe)
            slint.quit_event_loop()

        def _ready(exe):
            """Ask whether to restart now; otherwise the update installs when the window closes."""
            ctx.pending_update = exe
            ctx.confirm("Restart TESRACT", f"TESRACT {tag} is downloaded. It installs when TESRACT restarts, or "
                        "when you close it.", "Restart now", "Later", lambda: _restart(exe))

        ctx.screens["convert"].start_shown_task(f"Updating to {tag}", lambda log: exe_update.install_update(tag, log),
                                                _ready, size=lambda: exe_update.release_asset(tag)[1])

    def _fetch_xwma(self) -> None:
        """Take xWMAEncode.exe out of Microsoft's SDK installer, then check again."""
        self.ctx.screens["convert"].start_shown_task("Getting xWMAEncode.exe", checks.fetch_xwma,
                                                     lambda _r: self.refresh(), size=lambda: checks.DXSDK_SIZE)

    def _locate_xwma(self) -> None:
        """Pick xWMAEncode.exe and copy it where the steps look."""
        path = self.ctx.pick_file("Find xWMAEncode.exe", [("xWMAEncode.exe", "xWMAEncode.exe")])
        if path and checks.place_xwma(path):
            self.ctx.toast("xWMAEncode.exe found")
            self.refresh()

    def _folder(self, key: str, button: int) -> None:
        """Change or open one of the folders listed."""
        session = self.ctx.session
        current = {"output": str(session.out_root()),
                   **{key: install.vortex_staging(session.cfg.get(game.staging_key, ""), game.vortex)
                      for key, game in (("staging", SKYRIM), ("staging-enderal", ENDERAL))}}
        if button == 2:
            native.open_path(current.get(key, ""))
            return
        self.pick_folder(key)

    def pick_folder(self, key: str) -> bool:
        """Ask for one of `FOLDERS`, save it and check again; False when nothing was picked."""
        session = self.ctx.session
        setting, title = FOLDERS[key]
        folder = self.ctx.pick_folder(title)
        if not folder:
            return False
        if key == "skyrim":
            session.tes5 = data_folder(folder)
            session.save(setting, session.tes5)
            set_skyrim_data(session.tes5)
            self.ctx.screens["menus"].refresh()
        elif key == "output":
            session.set_output(folder)
            self.ctx.ui.output_path = str(session.out_root())
        else:
            session.save(setting, folder)
        self.refresh()
        return True
