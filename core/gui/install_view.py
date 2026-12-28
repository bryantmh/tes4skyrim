"""Step 5, Install & play: every converted mod listed with a tick box, installed where a mod manager uses it.

Three ways: into Mod Organizer 2 (hardlinked into its mods folder, listed in the profile), into
Vortex's staging folder (hardlinked, then registered so Vortex lists them), or by hand: zips made here
for the mods whose zip is missing or older than their files. Copying replaces hardlinks only when the
target is on another drive. Each installed row uninstalls on its own.
See: docs/commentary/core_gui.md#mod-managers
"""

from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass

from asset_convert.lod.sibling_lod import LOD_DIR_NAME
from core.gui import checks, enderal_nehrim, install, lod_share, native, play_in
from core.gui import install_mods as mods
from core.gui.destinations import DESTINATIONS, GAME_CONFIG_KEY, SKYRIM, by_key, installs_into
from core.gui.session import MANAGER_CONFIG_KEY
from core.gui.window import model, paint_rail
from output_layout import FINISHED_DIR_NAME, finished_dir

#: (saved key, label) per way of installing, in the order the switch shows them.
MANAGERS = (("mo2", "Mod Organizer 2"), ("vortex", "Vortex"), ("zips", "Manual install"))
#: Status -> (pill text, tone).
STATUS = {"new": ("New", "accent"), "update": ("Update", "warn"), "installed": ("Installed", "good"),
          "missing": ("No zip", "warn"), "stale": ("Old zip", "warn"), "ready": ("Zip ready", "good")}
#: Statuses that still need doing.
TODO = frozenset({"new", "update", "missing", "stale"})
#: Statuses of a mod that is in the manager's folder, so its row can uninstall it.
IN_PLACE = frozenset({"installed", "update"})
#: Status of a finished mod -> its status once part of it must be built again.
REBUILT = {"installed": "update", "ready": "stale"}
#: Way of installing -> the folder button's text.
FOLDER_LABELS = {"mo2": "Open mods folder", "vortex": "Open staging folder", "zips": "Open Finished Mods"}
#: Way of installing -> what the folder line says when that manager was not found.
NOT_FOUND = {"mo2": "Mod Organizer 2 not found for {game}: set its folder in Dependencies",
             "vortex": "Vortex's folder for {game} not found: set it in Dependencies"}


@dataclass
class Row:
    """One listed mod: what it is, how many files, and what is left to do for it."""

    mod: mods.Mod
    summary: dict
    status: str = ""
    games: tuple = ()


def megabytes(size: int) -> str:
    """A size in MB, or GB from 1 GB."""
    return f"{size / 1073741824:,.1f} GB" if size >= 1073741824 else f"{size / 1048576:,.1f} MB"


def status_of(mod: mods.Mod, summary: dict, key: str, target: str) -> str:
    """One mod's status for the chosen way of installing; one whose Enderal files must be built again is not done."""
    if key == "zips":
        found = mods.zip_state(mod, summary)
    else:
        found = install.mod_status(target, mod, summary) if target else "new"
    return REBUILT.get(found, found) if enderal_nehrim.stale(mod) else found


def played(row: Row, rows: list, game, places: dict) -> bool:
    """Whether a mod is played in `game`: its own games' answer in `places`, and for a shared mod any of `rows`'."""
    own = [places[p.lower()] for p in row.games if p.lower() in places]
    known = own or [places[p.lower()] for r in rows for p in r.games if p.lower() in places]
    return not known or any(game in where for where in known)


def names_here(rows: list, game, places: dict) -> set:
    """The mods that go into `game`: those played there, and those installed there anyway."""
    return {r.mod.name for r in rows if r.status in IN_PLACE or played(r, rows, game, places)}


def _with_lod(rows: list, lods: list, way: tuple, game, places: dict) -> list:
    """`rows` and the LOD mod's (`lods`: it, or nothing), cut to the mods of `rows` that go into `game`.

    `way` is (way of installing, target folder). See: docs/commentary/core_gui.md#lod-per-game
    """
    listed, here = [r.mod for r in rows], names_here(rows, game, places)
    for lod in lods:
        mod = lod_share.for_game(lod, listed, here, game)
        found = mods.summary(mod)
        rows = [*rows, Row(mod, found, status_of(mod, found, *way))]
    return rows


def read_rows(out_root, key: str, target: str, game=SKYRIM, places=None) -> list:
    """Every mod for `game` with its files summarized and its status; the folders are read side by side (disk waits)."""
    def _one(mod):
        """One mod's row."""
        row = Row(mod, mods.summary(mod), games=tuple(mods.games_in(mod)))
        row.status = status_of(mod, row.summary, key, target)
        return row

    listed = [enderal_nehrim.for_game(m, game) for m in mods.list_mods(out_root) if installs_into(m.name, game)]
    with ThreadPoolExecutor(max_workers=8) as pool:
        rows = list(pool.map(_one, [m for m in listed if m.name != LOD_DIR_NAME]))
    return _with_lod(rows, [m for m in listed if m.name == LOD_DIR_NAME], (key, target), game, places or {})


def restatus(rows: list, key: str, target: str, game=SKYRIM, places=None) -> list:
    """The same rows with statuses for another way of installing or other `places`."""
    kept = [Row(r.mod, r.summary, status_of(r.mod, r.summary, key, target), r.games) for r in rows
            if r.mod.name != LOD_DIR_NAME]
    return _with_lod(kept, [r.mod for r in rows if r.mod.name == LOD_DIR_NAME], (key, target), game, places or {})


def how_placed(out_root, target: str) -> str:
    """Whether installing into `target` hardlinks or copies, in a few words."""
    return "hardlinked, same drive" if install.same_volume(out_root, target) else \
        "copied: the output folder is on another drive"


class InstallView:
    """The Install & play screen."""

    #: The game the mods go into.
    game = SKYRIM
    #: The games there are here to install into.
    offered = (SKYRIM,)

    def __init__(self, ctx):
        """Wire the screen; rows are read when Dependencies has found the managers."""
        self.ctx = ctx
        self.rows = []
        self.others = {}
        self.places = {}
        self.checked = set()
        self.seen = {}
        self.dirty = True
        keys = [k for k, _ in MANAGERS]
        saved = ctx.session.manager
        self.index = keys.index(saved) if saved in keys else 0
        ui = ctx.ui
        ui.manager_options = model(label for _k, label in MANAGERS)
        ui.manager = self.index
        ui.set_manager = self._set_manager
        ui.set_install_game = self._set_game
        ui.build_missing = self._build_missing
        ui.install_toggle = self._toggle
        ui.install_select = self._select
        ui.install = self._install
        ui.launch = self._launch
        ui.uninstall = self._uninstall
        ui.open_target = self._open_target

    def key(self) -> str:
        """The chosen way of installing."""
        return MANAGERS[self.index][0]

    def _pc(self):
        """The Dependencies screen, which found MO2 and Vortex."""
        return self.ctx.screens["dependencies"]

    def _mo2(self, game=None):
        """The MO2 instance of `game` (the chosen one when None), or None."""
        return self._pc().mo2 if (game or self.game) is SKYRIM else self._pc().mo2_enderal

    def target(self, game=None) -> str:
        """The folder `game`'s mods go into (the chosen one's when None), or "" when the chosen manager was not found
        (and for manual installs)."""
        key, game = self.key(), game or self.game
        if key == "mo2":
            mo2 = self._mo2(game)
            return str(mo2.mods) if mo2 else ""
        if key == "vortex":
            return install.vortex_staging(self.ctx.session.cfg.get(game.staging_key, ""), game.vortex)
        return ""

    def pc_checked(self) -> None:
        """Dependencies checked again: offer Enderal when it is installed, and reread the rows."""
        ui, enderal = self.ctx.ui, bool(self._pc().enderal)
        self.offered = DESTINATIONS if enderal else (SKYRIM,)
        self.game = by_key(self.ctx.session.cfg.get(GAME_CONFIG_KEY, "")) if enderal else SKYRIM
        ui.install_games = model(d.label for d in self.offered) if enderal else model([])
        ui.install_game = DESTINATIONS.index(self.game)
        self.refresh()

    def places_changed(self, places: dict) -> None:
        """Choose knows (again) where each plugin is played: only mods whose place changed get their default tick anew."""
        before, self.places = {r.mod.name: self._plays(r, self.game) for r in self.rows}, places
        for row in self.rows:
            if self._plays(row, self.game) != before[row.mod.name]:
                self.checked.discard(row.mod.name)
                self.seen.pop(row.mod.name, None)
        if self.rows:
            self._paint(self.rows)
        if any(r.mod.name == LOD_DIR_NAME for r in self.rows):
            self._restatus()

    def aim(self, places) -> None:
        """Switch to a game in `places`, unless the chosen one is among them or it is not here."""
        wanted = next((d for d in places if d in self.offered), None)
        if wanted is not None and self.game not in places:
            self._set_game(DESTINATIONS.index(wanted))

    def _plays(self, row: Row, game) -> bool:
        """Whether a mod is played in `game`, by the answers known now."""
        return played(row, self.rows if game is self.game else self.others.get(game, self.rows), game, self.places)

    def run_finished(self) -> None:
        """A run ended: read the output again when next shown (saved summaries make that cheap)."""
        self.dirty = True

    def shown(self) -> None:
        """Opened: read the output again when it may have changed, else just each mod's install state."""
        if self.dirty or not self.rows:
            self.refresh()
        else:
            self._restatus()

    def refresh(self) -> None:
        """Read each mod's status on a worker, then paint."""
        key, target, out_root = self.key(), self.target(), self.ctx.session.out_root()
        self.dirty = False
        game, places = self.game, self.places
        others = {d: self.target(d) for d in self.offered if d is not game}
        self.ctx.work(lambda: (game, read_rows(out_root, key, target, game, places),
                               {d: read_rows(out_root, key, there, d, places) for d, there in others.items()}),
                      self._read)

    def _read(self, got: tuple) -> None:
        """Take the rows of the game they were read for and the other's, then paint; another game chosen since drops them."""
        game, rows, others = got
        if game is self.game:
            self.others = others
            self._paint(rows)

    def _restatus(self) -> None:
        """Another way of installing, or other places: new statuses for the rows already read."""
        rows, key, target, game, places = self.rows, self.key(), self.target(), self.game, self.places
        if not rows:
            self.refresh()
            return
        others = {d: (found, self.target(d)) for d, found in self.others.items()}
        self.ctx.work(lambda: (game, restatus(rows, key, target, game, places),
                               {d: restatus(found, key, there, d, places) for d, (found, there) in others.items()}),
                      self._read)

    def _paint(self, rows: list) -> None:
        """Take the rows, tick each one that newly has work to do (unseen, or its status or files changed) and is
        played or already installed here, and paint.

        See: docs/commentary/core_gui.md#install-ticks
        """
        self.rows = rows
        for row in rows:
            state = (row.status, row.summary)
            if self._owed(row, self.game) and self.seen.get(row.mod.name) != state:
                self.checked.add(row.mod.name)
            self.seen[row.mod.name] = state
        self._show()

    def _owed(self, row: Row, game) -> bool:
        """Whether a mod has work to do in `game`, where it is played or already installed."""
        return row.status in TODO and (row.status == "update" or self._plays(row, game))

    def _game_label(self, game) -> str:
        """A game's name on the switch, with how many mods it still wants when it has any to play."""
        rows = self.rows if game is self.game else self.others.get(game, [])
        count = sum(self._owed(r, game) for r in rows)
        return f"{game.label} · {count} to do" if count else game.label

    def _unbuilt(self) -> list:
        """[(key, title)] of the shared mods the converted games ticked or installed here still need built."""
        here = any(p.lower() in self.places for r in self.rows if r.mod.name in self.checked or r.status in IN_PLACE
                   for p in r.games)
        return self.ctx.screens["loadorder"].unbuilt(play_in.NEEDED, self.game) if here else []

    def paint_missing(self) -> None:
        """The line naming the mods the chosen game still needs built."""
        names = [title for _key, title in self._unbuilt()]
        self.ctx.ui.install_missing = (f"Not built, or out of date: {', '.join(names)}. The games you install into "
                                       f"{self.game.label} need {'it' if len(names) == 1 else 'them'}.") if names else ""

    def _build_missing(self) -> None:
        """Build what `paint_missing` names."""
        self.ctx.screens["loadorder"].build_needed([key for key, _title in self._unbuilt()], self.game)

    def _show(self) -> None:
        """The switch, the folder line, the list and the buttons from the rows and ticks."""
        ui, key, target = self.ctx.ui, self.key(), self.target()
        ui.manager = self.index
        if len(self.offered) > 1:
            ui.install_games = model(self._game_label(d) for d in self.offered)
        self.paint_missing()
        ui.installs = model(self._row(i, r) for i, r in enumerate(self.rows))
        ui.manager_where, ui.manager_detail, folder = self._place(key, target)
        ui.folder_label, ui.folder_enabled = FOLDER_LABELS[key], bool(folder)
        todo = self._todo()
        ready = bool(target) or key == "zips"
        ui.install_enabled = bool(todo) and ready
        ui.install_label = self._label(key, ready, len(todo))
        ui.launch_label = {"mo2": "Play through MO2", "vortex": "Open Vortex"}.get(key, "") if self._manager_exe() else ""
        paint_rail(self.ctx)

    def _todo(self) -> list:
        """The ticked rows an install would act on (a ticked, up to date zip is left alone)."""
        return [r for r in self.rows if r.mod.name in self.checked and (self.key() != "zips" or r.status in TODO)]

    def _label(self, key: str, ready: bool, count: int) -> str:
        """The main button's text, "" when this way of installing has no button."""
        if not ready:
            return ""
        if key == "zips":
            return f"Make {count} zip{'' if count == 1 else 's'}" if count else "Zips up to date"
        return f"Install {count}" if count else "Nothing ticked"

    def _place(self, key: str, target: str) -> tuple:
        """(folder line, its muted detail, the folder the button opens or "") for the chosen way."""
        out_root = self.ctx.session.out_root()
        if key == "zips":
            finished = str(out_root / FINISHED_DIR_NAME)
            return finished, "Zips of the ticked mods whose zip is missing or out of date", finished
        if not target:
            return NOT_FOUND[key].format(game=self.game.label), "", ""
        detail = how_placed(out_root, target)
        if key == "mo2":
            detail = f'profile "{self._mo2().profile}" · {detail}'
        return target, detail, target

    def _open_target(self) -> None:
        """Open the chosen way's folder: MO2's mods, Vortex's staging, or Finished Mods (made if missing)."""
        key = self.key()
        folder = str(finished_dir(self.ctx.session.out_root())) if key == "zips" else self.target()
        if folder:
            native.open_path(folder)

    def _row(self, i: int, row: Row) -> dict:
        """One InstallRow."""
        text, tone = STATUS[row.status]
        role = mods.ROLES.get(row.mod.name, "")
        detail = " · ".join(p for p in (role, f"{row.summary["count"]:,} files", megabytes(row.summary["size"])) if p)
        return {"order": str(i + 1), "name": row.mod.name, "detail": detail, "status": text, "tone": tone,
                "checked": row.mod.name in self.checked, "removable": self.key() != "zips" and row.status in IN_PLACE}

    def _manager_exe(self):
        """MO2 or Vortex as found, or a false value."""
        return {"mo2": self._mo2(), "vortex": self._pc().vortex}.get(self.key())

    def rail_state(self) -> tuple:
        """(state, summary) for the rail."""
        if not self.rows:
            return "idle", "Nothing converted yet"
        if self.key() == "vortex" and not self.target() or self.key() == "mo2" and not self._mo2():
            return "warn", f"{MANAGERS[self.index][1]} not found"
        todo = len(self._todo())
        return ("warn", f"{todo} to install") if todo else ("done", MANAGERS[self.index][1])

    def _set_manager(self, index: int) -> None:
        """Pick a way of installing; what needs doing differs, so the default ticks start again."""
        self.index = index
        self.seen, self.checked = {}, set()
        self.ctx.session.save(MANAGER_CONFIG_KEY, self.key())
        self._restatus()

    def _set_game(self, index: int) -> None:
        """Pick the game to install into: its mods and folders differ, so the rows are read again."""
        self.game = DESTINATIONS[index]
        self.ctx.ui.install_game = index
        self.rows, self.seen, self.checked = [], {}, set()
        self.ctx.session.save(GAME_CONFIG_KEY, self.game.key)
        self.refresh()

    def _toggle(self, index: int, on: bool) -> None:
        """Tick or untick one row."""
        if 0 <= index < len(self.rows):
            (self.checked.add if on else self.checked.discard)(self.rows[index].mod.name)
            self._show()

    def _select(self, on: bool) -> None:
        """Tick every row, or none."""
        self.checked = {r.mod.name for r in self.rows} if on else set()
        self._show()

    def _job(self, wanted: list):
        """The function that does the install for the chosen way, taking a log callable."""
        key, target, session = self.key(), self.target(), self.ctx.session
        everything, out_root = [r.mod for r in self.rows], session.out_root()
        mo2, exe, game = self._mo2(), self._pc().vortex, self.game.vortex
        if key == "mo2":
            return lambda log: install.mo2_install(mo2, wanted, everything, out_root, log)
        if key == "zips":
            return lambda log: [mods.build_zip(m, e, out_root, log) for m, e in wanted
                                if mods.zip_state(m, e) != "ready"]

        def _vortex(log):
            """Place the files in Vortex's staging; list the mods it does not list yet."""
            install.vortex_install(exe, target, wanted, [m.name for m in everything], out_root, log, game)
        return _vortex

    def _install(self) -> None:
        """Install the ticked mods (or make their zips), reading their files fresh on the worker and saving
        each mod's summary from that read, so the list compares against what was installed."""
        names = [r.mod for r in self._todo()]
        if not names or (self.key() != "zips" and not self.target()):
            return
        job, game, listed, ticked = self._job, self.game, [r.mod for r in self.rows], {m.name for m in names}
        here = names_here(self.rows, game, self.places) | (ticked if self.key() != "zips" else set())
        key, target, found = self.key(), self.target(), self._managers()

        def _run(log):
            """Build Nehrim's files for Enderal when stale, read each mod's files once, keep that as its summary, install."""
            chosen = [m for m in lod_share.share(listed, here, game) if m.name in ticked]
            for mod in chosen:
                enderal_nehrim.refresh(mod, log)
                if mod.extra and target and install.read_marker(target, mod.extra.name):
                    log(f"DEPRECATED: {mod.extra.name} was a mod of its own; it is part of {mod.name} now")
                    self._remove(key, target, mod.extra.name, found, log)
            wanted = [(m, mods.files(m)) for m in chosen]
            for mod, entries in wanted:
                mods.save_summary(mod, entries)
            job(wanted)(log)

        self.ctx.screens["convert"].start_task(
            "Making zips" if self.key() == "zips" else f"Installing with {MANAGERS[self.index][1]}",
            _run, lambda _r: self._installed(self.key(), [m.name for m in names]))

    def _installed(self, key: str, done: list) -> None:
        """Untick the mods just installed, say what the manager needs next, and reread the list."""
        self.checked -= set(done)
        if key == "vortex":
            note = "Open Vortex and deploy: it has the updated files. New mods are listed there; enable them first."
            if not install.vortex_owns(self.target(), self.game.vortex):
                note = "The files are in that folder. Vortex does not use it, so add the mods in Vortex yourself."
            self.ctx.info("Installed", note)
        self.refresh()

    def _launch(self) -> None:
        """Play through MO2, or open Vortex."""
        if self.key() == "mo2":
            if not install.mo2_launch(self._mo2()):
                self.ctx.toast("Mod Organizer 2's program was not found")
        elif self._pc().vortex:
            install.vortex_launch(self._pc().vortex, self.game.vortex)

    def _uninstall(self, index: int) -> None:
        """Remove one installed mod from the chosen manager, after asking."""
        key, target = self.key(), self.target()
        if key == "zips" or not 0 <= index < len(self.rows) or not target:
            return
        name = self.rows[index].mod.name
        self.ctx.confirm("Uninstall", f"Remove {name} from {MANAGERS[self.index][1]}? Your output folder keeps "
                         "its files.", "Uninstall", "Keep", lambda: self._start_uninstall(key, target, name))

    def _managers(self) -> tuple:
        """What `_remove` needs of the chosen game: its MO2 instance, Vortex, its Data folder and its Vortex id."""
        data = str(checks.skyrim_folders(self.ctx.session.tes5)[1] or "") if self.game is SKYRIM else self._pc().enderal
        return self._mo2(), self._pc().vortex, data, self.game.vortex

    def _start_uninstall(self, key: str, target: str, name: str) -> None:
        """Run the uninstall as a task; the output is untouched, so only the install states are reread."""
        found = self._managers()
        self.ctx.screens["convert"].start_task(f"Uninstalling {name}",
                                               lambda log: self._remove(key, target, name, found, log),
                                               self._uninstalled)

    @staticmethod
    def _remove(key: str, target: str, name: str, found: tuple, log) -> str:
        """Uninstall `name` from MO2 or Vortex's staging; returns what the user must still do, or ""."""
        mo2, exe, data, game = found
        if key == "mo2":
            install.mo2_uninstall(mo2, [name], log)
            return ""
        if not install.vortex_owns(target, game):
            install.uninstall_mod(target, name, log)
            return ""
        return install.vortex_uninstall(exe, target, install.vortex_data_dir(data, game), name, log, game)

    def _uninstalled(self, notice: str) -> None:
        """Say what is left to do in the manager, if anything, and reread the install states."""
        if notice:
            self.ctx.info("Uninstalled", notice)
        self._restatus()
