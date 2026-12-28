"""Step 2, Choose: the games, each game's plugins, the Morrowind mode, adding mods, and the run.

Every game's plugins are read once on a worker thread (status needs the version state). Ticks
are kept by plugin name, so filtering and searching never lose them. A Morrowind game asks for
its mode before anything else, and is refused outright on a Skyrim older than 1.6.
See: docs/commentary/core_gui.md#choose
"""

import os

from asset_convert.sources import source_view
from asset_convert.sources.source_registry import label_for_directory
from core.gui import disk, eta, games, mods, morrowind, path_room, play_in, redguard, remaster, runner
from core.gui.config import EXPORT_DIR, STEPS, scan_mesh_subdirs, scan_plugins
from core.gui.destinations import enderal_data
from core.gui.window import Pick, model, paint_rail, pick_row

#: Plugin statuses as the list shows them: (label, tone).
STATUS = {"new": ("Not converted", "idle"), "out": ("Out of date", "warn"), "ok": ("Up to date", "good")}
#: The filter chips, in order: (key, label).
FILTERS = (("all", "All"), ("done", "Converted"), ("out", "Out of date"), ("new", "Not converted"),
           ("arch", "From archives"), ("on", "Ticked"))
#: conversion_config.json key: the game shown last.
LAST_GAME_KEY = "lastGame"
#: Archive types the add-a-mod picker offers.
ARCHIVES = [("Mod archives", "*.7z;*.zip;*.rar"), ("All files", "*.*")]

# ---------------------------------------------------------------------------
#  Helpers
# ---------------------------------------------------------------------------

def mod_names(mod: dict) -> list:
    """The names `mods.remove` takes for an added mod: its plugins, else the name it registered under."""
    return mod["plugins"] or [mod["entry"].get("plugin") or mod["label"]]


# ---------------------------------------------------------------------------
#  The screen
# ---------------------------------------------------------------------------

class ChooseView:
    """The Choose screen."""

    def __init__(self, ctx, run):
        """Wire the screen; games are read once this PC is checked."""
        self.ctx = ctx
        self.run = run
        self.games = []
        self.by_game = {}
        self.rows = {}
        self.filter_chosen = False
        self.game = None
        self.ticked = set()
        self.pending = set()
        self.import_pick = None
        self.plan_seconds = None
        self.planned = 0
        self.changing_play = False
        ui = ctx.ui
        ui.pick_game = lambda i: self.select(self.games[i])
        ui.add_game = self._add_game
        ui.remove_game = self._remove_game
        ui.filter_keys = model(key for key, _label in FILTERS)
        ui.set_filter = lambda f: self._narrow("filter", f)
        ui.set_query = lambda q: self._narrow("query", q)
        ui.toggle_plugin = self._toggle
        ui.tick_shown = self._tick_shown
        ui.add_archive = lambda: self.add_mod(ctx.pick_file("Add a mod archive", ARCHIVES))
        ui.add_folder = self._add_folder
        ui.manage_mods = self._manage
        ui.plugin_parts = self._parts
        ui.clear_plugin = self._clear
        self._wire_questions(ui)
        ui.start_run = self.start
        ui.import_toggle_sub = self._import_sub
        ui.import_toggle_plugin = self._import_plugin
        ui.import_all = self._import_all
        ui.import_go = self._import_go

    def _wire_questions(self, ui) -> None:
        """The questions a game asks: how it converts, and where it is played."""
        ui.use_mode = self._use_mode
        ui.mode_switch = self._switch_mode
        ui.mode_action, ui.item_group = self._mode_action, self._tick_item_group
        ui.change_play = self._change_play
        ui.use_play = self._use_play
        ui.locate_enderal = self._locate_enderal


    def pc_checked(self) -> None:
        """Dependencies finished a check: read the games the first time (asking which to keep once), repaint after."""
        if self.games:
            self.paint_game()
            return
        self.reload()
        if not self.ctx.session.cfg.get(games.GAMES_ASKED_KEY):
            self.ctx.work(lambda: games.found_game_dirs(self.ctx.session.cfg), self._ask_games)

    def _ask_games(self, found: list) -> None:
        """Ask which of the game folders found to keep; with none found there is nothing to ask."""
        if found:
            self.ctx.open_pick(FoundGames(self, found))
        else:
            self.games_asked()

    def games_asked(self) -> None:
        """The first start's question is answered for good: go on to Settings, unless Dependencies has something to fix."""
        self.ctx.session.save(games.GAMES_ASKED_KEY, True)
        if self.ctx.ui.view == "choose":
            self.ctx.go("menus")

    def reload(self, keep=None) -> None:
        """Read every game and its plugins on a worker, then show `keep` (or the last game)."""
        self.ctx.ui.scanning = True

        def _read():
            """Games, mods per game, and every game's plugin rows."""
            found = games.list_games(self.ctx.session.cfg)
            redguard.owe_new_pack(self.ctx.session)
            redguard.owe_creatures(self.ctx.session, EXPORT_DIR)
            by_game = games.mods_by_game(self.ctx.session.cfg, found)
            return found, by_game, {g["id"]: games.plugin_rows(g, by_game.get(g["id"], [])) for g in found}

        self.ctx.work(_read, lambda got: self._loaded(*got, keep))

    def _loaded(self, found, by_game, rows, keep) -> None:
        """Show what the reload found."""
        self.games, self.by_game, self.rows = found, by_game, rows
        self.ctx.ui.scanning = False
        want = keep or self.ctx.session.cfg.get(LAST_GAME_KEY)
        pick = next((g for g in found if g["id"] == want), found[0] if found else None)
        if pick is not None:
            self.select(pick)
        self.ctx.screens["loadorder"].plugins_changed(self.all_rows())
        self.ctx.screens["install"].places_changed(self.places())
        self.ctx.screens["menus"].games_changed()

    def all_rows(self) -> dict:
        """{plugin name: row} across every game."""
        return {r["name"]: r for rows in self.rows.values() for r in rows}

    def select(self, game: dict) -> None:
        """Show one game."""
        self.changing_play = self.changing_play and self.game is not None and self.game["id"] == game["id"]
        self.game = game
        if games.data_folders([game]):
            games.select_game(game)
            self.ctx.session.save("tes4DataPath", game["path"])
        self.ctx.session.save(LAST_GAME_KEY, game["id"])
        rows = self.rows.get(game["id"], [])
        names = {r["name"] for r in rows}
        wanted = self.pending & names
        self.ticked = wanted or {r["name"] for r in rows if games.steps_for(r)
                                 and (r["status"] == "out" or (r["root"] and r["status"] == "new"))}
        self.pending -= wanted
        asks = self._asks(game)
        self.ctx.ui.pending_mode = asks.mode_index(asks.saved_mode(self.ctx.session.cfg)) if asks else 0
        self.ctx.ui.pending_throw = morrowind.throw_index(self.ctx.session.cfg)
        if not self.filter_chosen:
            self.ctx.ui.filter = "out" if wanted or any(r["status"] == "out" for r in rows) else "all"
        self.ctx.ui.query = ""
        self.paint_game()

    def _asks(self, game):
        """The module asking how `game` converts (Morrowind's mode, Redguard's models, Oblivion's and Nehrim's item
        models), or None for the others."""
        if not game:
            return None
        if game["id"] == games.REDGUARD_ID:
            return redguard
        if game["tes3"]:
            return morrowind
        return remaster if remaster.is_offered(r["name"] for r in self.rows.get(game["id"], [])) else None

    def _mode_name(self, game) -> str:
        """The answer saved for how `game` converts, or ""."""
        asks = self._asks(game)
        mode = asks.saved_mode(self.ctx.session.cfg) if asks else None
        return asks.mode_name(mode) if mode else ""

    def paint_cards(self) -> None:
        """The game cards with each game's status."""
        cards = []
        for g in self.games:
            rows = self.rows.get(g["id"], [])
            out = sum(1 for r in rows if r["status"] == "out")
            done = sum(1 for r in rows if r["status"] != "new")
            status, tone = (("Not converted", "idle") if not done else
                            (f"{out} out of date", "warn") if out else ("Up to date", "good"))
            sub = f"{len(rows)} plugin{'s' if len(rows) != 1 else ''}" + (" · added mod" if g["mod"] else "")
            sub += "".join(f" · {name}" for name in [self._mode_name(g)] if name)
            cards.append({"key": g["id"], "name": g["name"], "sub": sub, "status": status, "tone": tone})
        self.ctx.ui.games = model(cards)
        self.ctx.ui.game = next((i for i, g in enumerate(self.games) if self.game and g["id"] == self.game["id"]), -1)

    def paint_game(self) -> None:
        """The selected game's header, mode question or plugin list, and the go bar."""
        self.paint_cards()
        ui, g = self.ctx.ui, self.game
        if g is None:
            return
        ui.game_name, ui.game_path = g["name"], g["path"] or "Added mod"
        ui.game_mode = self._mode_name(g)
        asks = self._asks(g)
        ui.ask_mode = asks is not None and not asks.mode_asked(self.ctx.session.cfg)
        if asks is not None:
            ui.mode_options = model(asks.mode_options(self.ctx.session.cfg) if asks is remaster else asks.mode_options())
            ui.throw_options = model(morrowind.throw_options() if asks is morrowind else [])
            ui.creature_options = model(redguard.creature_options(self.ctx.session.cfg) if asks is redguard else [])
            ui.pending_creatures = redguard.creature_index(self.ctx.session.cfg)
            ui.mode_title, ui.mode_blurb, ui.mode_note = asks.ASK_TITLE, asks.ASK_BLURB, asks.ASK_NOTE
            ui.mode_dialog_title, ui.mode_dialog_blurb = asks.DIALOG_TITLE, asks.DIALOG_BLURB
        self._paint_play()
        self.paint_list()
        paint_rail(self.ctx)

    def _add_game(self) -> None:
        """Register another game's Data folder, or remember a Redguard install (folder or install disc)."""
        folder = self.ctx.pick_folder("A game's Data folder, or Redguard's install folder")
        if not folder:
            return
        redguard = "" if scan_plugins(folder) else games.redguard_source(folder)
        if redguard:
            self.ctx.session.save(games.REDGUARD_KEY, redguard)
        else:
            games.add_game(folder)
        self.reload(keep=games.REDGUARD_ID if redguard else None)

    def _remove_game(self) -> None:
        """Ask, then stop listing the selected game: a Data folder is only unlisted, an added mod is removed."""
        game = self.game
        if game is None:
            return
        if game["id"] == games.REDGUARD_ID:
            text = (f"Redguard ({game['path']}) leaves the list. Nothing on disk is deleted, and its converted "
                    "output stays. Add a game with its install folder brings it back.")
            self.ctx.confirm("Remove Redguard", text, "Remove", "Keep",
                             lambda: (self.ctx.session.save(games.REDGUARD_KEY, ""), self.reload()))
            return
        if game["mod"] is None:
            text = (f"{game['name']} ({game['path']}) leaves the list. Nothing on disk is deleted, and its "
                    "converted output stays. Add a game brings it back.")
            self.ctx.confirm("Remove " + game["name"], text, "Remove", "Keep",
                             lambda: (games.remove_game(game["path"]), self.reload()))
            return
        plugins, out_root = mod_names(game["mod"]), self.ctx.session.out_root()
        text = f"The added mod {game['name']}, its imported files and its converted output are deleted."
        self.ctx.confirm("Remove " + game["name"], text, "Remove", "Keep",
                         lambda: self.run.start_task("Removing mods", lambda log: games.remove_mod(plugins, out_root, log),
                                                     lambda _r: self.reload()))

    def current_rows(self) -> list:
        """The selected game's rows."""
        return self.rows.get(self.game["id"], []) if self.game else []

    def _names(self, game_id: str) -> list:
        """A game's plugin names."""
        return [r["name"] for r in self.rows.get(game_id, [])]

    def shown(self) -> list:
        """The rows the filter and search leave."""
        ui = self.ctx.ui
        query, chosen = ui.query.lower(), ui.filter
        return [r for r in self.current_rows() if query in (r["name"] + r["origin"]).lower()
                and self._filter_keeps(chosen, r)]

    def _filter_keeps(self, key: str, row: dict) -> bool:
        """True when filter `key` shows `row`."""
        return {"all": True, "done": row["status"] != "new", "out": row["status"] == "out",
                "new": row["status"] == "new", "arch": row["archive"], "on": row["name"] in self.ticked}[key]

    def _narrow(self, what: str, value: str) -> None:
        """Set the filter or the search text, then show the list it leaves; a chosen filter stays across games."""
        self.filter_chosen = self.filter_chosen or what == "filter"
        setattr(self.ctx.ui, what, value)
        self.paint_list()

    def paint_list(self) -> None:
        """The filtered plugin list, the filter counts and the go bar."""
        self.ctx.ui.plugins = model(self._plugin_row(r) for r in self.shown())
        self.paint_counts()

    def paint_counts(self) -> None:
        """Each filter's count, the header tick, then the go bar."""
        rows = self.current_rows()
        shown = self.shown()
        self.ctx.ui.all_shown_ticked = bool(shown) and all(r["name"] in self.ticked for r in shown)
        counts = {key: sum(self._filter_keeps(key, r) for r in rows) for key, _label in FILTERS}
        self.ctx.ui.filter_labels = model(f"{label} · {counts[key]}" for key, label in FILTERS)
        self.replan()

    def _plugin_row(self, r: dict) -> dict:
        """One PluginRow for the list; a plugin the Morrowind mode never converts is locked and unticked."""
        locked = self._skipped(r)
        return {"name": r["name"], "origin": "Replaced by the compatibility patch in Morroblivion mode" if locked
                else r["origin"],
                "archive": r["archive"], "base": r["base"],
                "parts": r["parts"], "status": STATUS[r["status"]][0], "tone": STATUS[r["status"]][1],
                "checked": r["name"] in self.ticked and not locked, "locked": locked,
                "clearable": r["status"] != "new" and r["mod"] is None}

    def _skipped(self, r: dict) -> bool:
        """True when the saved Morrowind mode never converts row `r`."""
        return bool(self.game and self.game["tes3"]
                    and morrowind.mode_skips(morrowind.saved_mode(self.ctx.session.cfg), r["name"]))

    def _toggle(self, index: int, on: bool) -> None:
        """Tick or untick one shown plugin."""
        row = self.shown()[index]
        (self.ticked.add if on else self.ticked.discard)(row["name"])
        self.ctx.ui.plugins.set_row_data(index, self._plugin_row(row))
        self.paint_counts()

    def _tick_shown(self, on: bool) -> None:
        """Tick or untick every shown plugin."""
        names = {r["name"] for r in self.shown() if not self._skipped(r)}
        self.ticked = self.ticked | names if on else self.ticked - names
        self.paint_list()

    def first_ticked(self) -> str:
        """The first ticked plugin of the selected game, or ""."""
        return next((r["name"] for r in self.current_rows() if r["name"] in self.ticked), "")


    def owed(self) -> dict:
        """{plugin: steps} for every ticked plugin, in the game's order."""
        manual = self.ctx.session.selection.steps
        return {r["name"]: games.steps_for(r, manual)
                for r in self.current_rows() if r["name"] in self.ticked and not self._skipped(r)}

    def auto_steps(self) -> list:
        """The steps the ticked plugins owe, ignoring any manual choice."""
        keys = {k for r in self.current_rows() if r["name"] in self.ticked
                for k in games.steps_for(r)}
        return [k for k, *_ in STEPS if k in keys]

    def listed_steps(self) -> list:
        """The step keys worth listing: those some ticked plugin can run (all of them when nothing is ticked)."""
        rows = [r for r in self.current_rows() if r["name"] in self.ticked]
        return [k for k, *_ in STEPS if not rows or any(k in games.runnable(r) for r in rows)]

    def current_steps(self) -> list:
        """The steps the next run does (manual or automatic)."""
        keys = {k for steps in self.owed().values() for k in steps}
        return [k for k, *_ in STEPS if k in keys]

    def replan(self) -> None:
        """Recompute the go bar, then (on a worker) the ticked plugins' idle steps and the time estimate."""
        self._paint_go()
        self.planned += 1
        ask, workers = self.planned, self.ctx.session.worker_count()
        ticked = sorted(self.ticked)
        self.ctx.work(lambda: self._estimate(ticked, workers), lambda seconds: self._timed(ask, seconds),
                      lambda _exc: None, counted=False)
        paint_rail(self.ctx)

    def _paint_go(self) -> None:
        """The go bar's title, button and second line from what the ticked plugins owe now."""
        ui = self.ctx.ui
        owed = {p: s for p, s in self.owed().items() if s}
        rows = {r["name"]: r for r in self.current_rows()}
        upd = sum(1 for p in owed if rows[p]["status"] != "new")
        new = len(owed) - upd
        verb = f"Convert {new}, update {upd}" if new and upd else f"Convert {new}" if new else f"Update {upd}"
        block = self._blocker()
        ui.go_title = block or (f"{verb} plugin{'s' if len(owed) != 1 else ''}" if owed else "Nothing to do")
        ui.go_label = verb if owed else "Convert"
        ui.go_enabled = bool(owed) and not block
        self._paint_go_sub()

    def _estimate(self, ticked: list, workers: int) -> float:
        """On a worker: learn the ticked plugins' idle steps, then estimate what they owe."""
        games.read_idle(ticked)
        owed = {p: s for p, s in self.owed().items() if s}
        return sum(sum(eta.plugin_estimate(p, ks, workers).values()) for p, ks in owed.items())

    def _timed(self, ask: int, seconds: float) -> None:
        """The estimate for plan `ask` arrived (idle steps now known); shown only if no newer plan replaced it."""
        if ask == self.planned:
            self.plan_seconds = seconds
            self._paint_go()
            paint_rail(self.ctx)

    def _paint_go_sub(self) -> None:
        """The go bar's second line: steps, the time estimate once known, the Morrowind mode."""
        owed = {p: s for p, s in self.owed().items() if s}
        idle = "The ticked plugins are up to date" if self.owed() else "Tick plugins above"
        seconds = self.plan_seconds
        self.ctx.ui.go_sub = " · ".join(x for x in (
            f"{len(self.current_steps())} of {len(self.listed_steps())} steps" if owed else idle,
            f"about {runner.format_elapsed(seconds)}" if owed and seconds else "", self.ctx.ui.game_mode) if x)

    def _blocker(self) -> str:
        """Why the ticked plugins can't be converted right now, or ""."""
        g = self.game
        if g is None or not g["tes3"]:
            return ""
        mode = morrowind.saved_mode(self.ctx.session.cfg)
        if morrowind.needs_patch(mode) and not morrowind.morroblivion_converted():
            return "Convert Morrowind_ob.esm (Oblivion) first"
        if morrowind.needs_morroblivion(mode) and not morrowind.morroblivion_converted():
            return "Export Morrowind_ob.esm first: Morrowind settings, Hybrid"
        return ""

    def rail_state(self) -> tuple:
        """(state, summary) for the rail."""
        if self.game is None:
            return "idle", "Pick a game"
        count = len([n for n in self.owed() if n])
        return ("done" if count else "idle"), f"{self.game['name']} · {count} plugin{'s' if count != 1 else ''}"

    def start(self) -> None:
        """Start converting the ticked plugins, unless nothing is owed, a mod's file has moved, something blocks it
        or a run is going; asks first when they may not fit on the disk or in Windows' path limit."""
        if any(s for s in self.owed().values()) and not self._blocker() and not self.run.busy():
            moved = {source_view.moved_text(r["mod"]["entry"]) for r in self.current_rows()
                     if r["mod"] is not None and self.owed().get(r["name"])} - {""}
            if moved:
                self.ctx.info("A mod's files are gone", " ".join(sorted(moved)))
                return
            whole = any(r["root"] and r["status"] == "new" and r["name"] in self.ticked for r in self.current_rows())
            needs = {p: eta.content(p).get(eta.PATH_CHARS, (0, 0)) for p, steps in self.owed().items() if steps}
            doubts = {"Folder path too long": path_room.too_deep(needs, self.ctx.session.out_root()),
                      "Not much disk space left": disk.too_little(self.ctx.session.out_root(), whole)}
            doubts = {title: text for title, text in doubts.items() if text}
            if doubts:
                self.ctx.confirm(next(iter(doubts)), "\n\n".join(doubts.values()), "Convert anyway", "Cancel", self._convert)
            else:
                self._convert()

    def _convert(self) -> None:
        """Convert the ticked plugins, masters first."""
        self._aim_install()
        owed = {p: s for p, s in self.owed().items() if s}
        rows = {r["name"]: r for r in self.current_rows()}
        masters = {p: mods.plugin_masters(rows[p]["path"]) for p in owed}
        groups = runner.group_plugins(self.ctx.session, games.masters_first(owed, masters), masters)
        self.run.start_conversion(groups, self.game["name"], set(owed) - {r["name"] for r in self.current_rows()
                                                                            if r["status"] != "new"},
                                  self.listed_steps(), set(self.auto_steps()))

    def run_import_for(self, plugin: str) -> None:
        """Re-run only Import for `plugin` (after placing navmesh pins)."""
        if plugin and not self.run.busy():
            self.run.start_conversion(runner.group_plugins(self.ctx.session, {plugin: ["import_"]}), plugin, set())

    def run_finished(self) -> None:
        """A run ended: statuses may have changed."""
        self.reload(keep=self.game["id"] if self.game else None)

    def mark_for_update(self, plugins) -> None:
        """Tick `plugins` and show the game that holds the first of them."""
        self.pending = set(plugins)
        holder = next((g for g in self.games if self.pending & {r["name"] for r in self.rows.get(g["id"], [])}), None)
        if holder is not None:
            self.select(holder)
        self.ctx.go("choose")


    def mesh_folder_label(self) -> str:
        """How many mesh folders the Meshes step converts."""
        chosen = self.ctx.session.selection.mesh_subdirs
        return f"{len(chosen)} folders" if chosen else "All folders"

    def open_mesh_folders(self) -> None:
        """Pick which mesh folders the Meshes step converts."""
        plugin = self.first_ticked()
        names = scan_mesh_subdirs(plugin) if plugin else []
        if not names:
            self.ctx.info("Mesh folders", "Tick a plugin whose meshes have been extracted first.")
            return
        self.ctx.open_pick(MeshFolders(self.ctx.session, names, self))


    def _use_mode(self, index: int) -> None:
        """The first answer to the shown game's question (Morrowind's: the mode and thrown weapons)."""
        if self._asks(self.game) is redguard:
            self._save_models(index, self.ctx.ui.pending_creatures)
            return
        if morrowind.save_throw(self.ctx.session, self.ctx.ui.pending_throw):
            self.reload()
        self._apply_mode(morrowind.MODES[index][0], rebuild=False)

    def _save_models(self, index: int, creatures: int) -> None:
        """Save which models and creatures Redguard gets and show what it now owes."""
        redguard.save_mode(self.ctx.session, index)
        redguard.save_creatures(self.ctx.session, creatures)
        self.reload(keep=games.REDGUARD_ID)
        self.paint_game()

    def _mode_action(self) -> None:
        """The button on a choice: find Oblivion Remastered, or export what Morrowind's hybrid mode needs."""
        if self._asks(self.game) is not remaster:
            self._export_for_hybrid()
            return
        picked = self.ctx.pick_folder("Oblivion Remastered's install folder")
        if not picked:
            return
        if not remaster.save_folder(self.ctx.session, picked):
            self.ctx.ui.dialog = ""
            self.ctx.info("Oblivion Remastered", f"{picked} does not hold Oblivion Remastered. Choose the folder Steam "
                          "installs it in (steamapps\\common\\Oblivion Remastered).")
            return
        self.paint_game()
        self.ctx.ui.mode_choice = remaster.mode_index(remaster.ITEMS_REMASTER)

    def _export_for_hybrid(self) -> None:
        """Find Morrowind_ob.esm (a registered folder, else the user picks it), export it, then use hybrid.

        See: docs/commentary/core_gui.md#one-click-hybrid
        """
        ui, name = self.ctx.ui, morrowind.MORROBLIVION_ESM
        data_dir = morrowind.morroblivion_dir()
        if not data_dir:
            picked = self.ctx.pick_file(f"Find {name} (Oblivion's Data folder)", [(name, name)])
            if not picked:
                return
            data_dir = morrowind.add_morroblivion_dir(picked)
        throw = ui.throw_choice if ui.dialog == "mode" else ui.pending_throw
        ui.dialog = ""
        if morrowind.save_throw(self.ctx.session, throw):
            self.reload()
        hybrid = morrowind.SOURCE_HYBRID
        self.run.start_commands([morrowind.hybrid_export_item(self.ctx.session, data_dir)],
                                f"Export {name} for hybrid mode",
                                {"export": lambda: self._apply_mode(hybrid, rebuild=False)})

    def open_mode_dialog(self) -> None:
        """The change-mode dialog of the shown game."""
        ui, asks = self.ctx.ui, self._asks(self.game)
        ui.mode_choice = asks.mode_index(asks.saved_mode(self.ctx.session.cfg))
        ui.throw_choice = morrowind.throw_index(self.ctx.session.cfg)
        ui.patch_state = ("(already built)" if morrowind.patch_built() else "")
        ui.patch_rebuild = False
        ui.creature_choice = redguard.creature_index(self.ctx.session.cfg)
        self._show_item_groups(remaster.chosen_groups(self.ctx.session.cfg) if asks is remaster else None)
        ui.dialog = "mode"

    def _show_item_groups(self, chosen) -> None:
        """Tick the item groups in `chosen`; None for a game without them."""
        self.item_groups = chosen
        self.ctx.ui.item_groups = model(remaster.group_rows(chosen) if chosen is not None else [])
        self.ctx.ui.item_groups_ok = chosen is None or bool(chosen)

    def _tick_item_group(self, index: int, on: bool) -> None:
        """One item group's box in the change-mode dialog."""
        key = remaster.GROUPS[index][0]
        self._show_item_groups(self.item_groups | {key} if on else self.item_groups - {key})

    def _switch_mode(self) -> None:
        """The change-mode dialog's Save button (Morrowind's: the mode, and the thrown weapons' animations)."""
        ui = self.ctx.ui
        ui.dialog = ""
        if self._asks(self.game) is remaster:
            remaster.save_mode(self.ctx.session, ui.mode_choice, self.item_groups)
            self.reload(keep=self.game["id"])
            self.paint_game()
            return
        if self._asks(self.game) is redguard:
            self._save_models(ui.mode_choice, ui.creature_choice)
            return
        if morrowind.save_throw(self.ctx.session, ui.throw_choice):
            self.reload()
        self._apply_mode(morrowind.MODES[ui.mode_choice][0], rebuild=ui.patch_rebuild)

    def _apply_mode(self, key: str, rebuild: bool) -> None:
        """Save the mode; Morroblivion builds its patch when missing or asked to."""
        from core.morrowind_options import MORROWIND_SOURCE_KEY

        self.ctx.session.save(MORROWIND_SOURCE_KEY, key)
        self.ctx.session.save(morrowind.MODE_ASKED_KEY, True)
        if morrowind.needs_patch(key) and morrowind.morroblivion_converted() and (rebuild or not morrowind.patch_built()):
            self._build_patch()
        self.paint_game()

    def _build_patch(self) -> None:
        """Build the Morroblivion compatibility patch as a run."""
        data_dir = morrowind.patch_data_dir() or (self.game["path"] if self.game else "")
        missing = morrowind.missing_patch_sources(data_dir) if data_dir else ["Morrowind.esm"]
        if missing:
            self.ctx.info("Morroblivion compatibility patch", "Morrowind's Data Files folder is needed to build the "
                          "patch. Missing: " + ", ".join(missing))
            return
        self.run.start_commands(morrowind.patch_items(self.ctx.session, data_dir), "Morroblivion compatibility patch")


    def places(self) -> dict:
        """{plugin name, lowercased: the destinations its games are played in}."""
        found = {}
        for game_id in self.rows:
            for name in self._names(game_id):
                found.setdefault(name.lower(), set()).update(play_in.places(self.ctx.session.cfg, game_id))
        return found

    def _paint_play(self) -> None:
        """The shown game's answer in its header, or the question while it is asked."""
        ui, cfg, game_id = self.ctx.ui, self.ctx.session.cfg, self.game["id"]
        names, enderal = self._names(game_id), bool(self.ctx.screens["dependencies"].enderal)
        ui.play_options = model(play_in.options(names, enderal))
        ui.pending_play = play_in.choice_index(cfg, game_id, names, enderal)
        ui.ask_play = self.changing_play or play_in.must_ask(cfg, game_id, names)
        ui.play_summary = "" if ui.ask_play else play_in.summary(cfg, game_id)

    def _change_play(self) -> None:
        """Ask again where the shown game is played."""
        self.changing_play = True
        self._paint_play()

    def _use_play(self, index: int) -> None:
        """Save where the shown game is played, and have Shared mods and Install & play follow."""
        self.changing_play = False
        play_in.save_choice(self.ctx.session, self.game["id"], index, {g["id"]: self._names(g["id"]) for g in self.games})
        self._aim_install()
        self.ctx.screens["loadorder"].paint()
        self.ctx.screens["install"].places_changed(self.places())
        self.paint_game()

    def _aim_install(self) -> None:
        """Point Install & play at a game the shown one is played in."""
        self.ctx.screens["install"].aim(play_in.places(self.ctx.session.cfg, self.game["id"]))

    def _locate_enderal(self) -> None:
        """Pick Enderal's folder, as Dependencies does, and say so when it is not there."""
        if self.ctx.screens["dependencies"].pick_folder("enderal") and not enderal_data(self.ctx.session.cfg):
            self.ctx.info("Enderal", "That folder does not hold Enderal Special Edition. Choose the folder Steam "
                          "installs it in (steamapps\\common\\Enderal Special Edition).")

    def _add_folder(self) -> None:
        """Ask for a mod folder, then add it."""
        self.add_mod(self.ctx.pick_folder("Add a mod folder"))

    def add_mod(self, path: str) -> None:
        """Read an archive or folder, then ask what to take from it."""
        if not path:
            return
        if self.run.busy():
            self.ctx.info("Busy", "Wait for the current run to finish before adding a mod.")
            return
        self.ctx.ui.busy = True
        self.ctx.ui.status_step = "Reading the mod…"
        self.ctx.work(lambda: mods.inspect_mod(path), self._inspected, self._read_failed)

    def _read_failed(self, exc) -> None:
        """The mod could not be read."""
        self.ctx.ui.busy = False
        self.ctx.ui.status_step = "Ready"
        self.ctx.info("Can't add this mod", str(exc))

    def _inspected(self, got) -> None:
        """Show the add-a-mod dialog."""
        manifest, by_plugin = got
        self.ctx.ui.busy = False
        self.ctx.ui.status_step = "Ready"
        self.import_pick = mods.ImportPick(manifest, by_plugin)
        folders = games.data_folders(self.games)
        here = [g for g in folders if self.game and g["id"] == self.game["id"]]
        target = mods.game_for(self.import_pick.masters(), here + folders)
        game = next((g for g in folders if g["id"] == target), self.game)
        self.import_pick.game = game
        ui = self.ctx.ui
        ui.import_title = "Add " + manifest.path.name
        ui.import_summary = mods.summary(manifest)
        ui.import_target = (f"Adds to {game['name']}" if game else "") + (
            " (it needs " + ", ".join(sorted(self.import_pick.masters())[:3]) + ")" if target else "")
        ui.import_note = self.import_pick.note_text()
        self._paint_import()
        ui.dialog = "import"

    def _paint_import(self) -> None:
        """The add-a-mod dialog's lists and warning."""
        pick, ui = self.import_pick, self.ctx.ui
        ui.import_subs = model(pick_row(n, on) for n, on in pick.subs.items())
        ui.import_plugins = model(pick_row(rel, on) for rel, on in pick.plugin_rows())
        ui.import_warn = pick.problem() or mods.missing_text(mods.missing_masters(pick.by_plugin, pick.chosen_plugins()))

    def _import_sub(self, index: int, on: bool) -> None:
        """Tick or untick one part."""
        self.import_pick.subs[list(self.import_pick.subs)[index]] = on
        self._paint_import()

    def _import_plugin(self, index: int, on: bool) -> None:
        """Tick or untick one plugin."""
        self.import_pick.plugin_state[self.import_pick.plugin_rows()[index][0]] = on
        self._paint_import()

    def _import_all(self, which: str, on: bool) -> None:
        """All or None for the parts or the plugins."""
        pick = self.import_pick
        if which == "subs":
            pick.subs = {n: on for n in pick.subs}
        else:
            pick.plugin_state.update({rel: on for rel, _ in pick.plugin_rows()})
        self._paint_import()

    def _import_go(self) -> None:
        """Add the mod with the ticked parts and plugins."""
        pick = self.import_pick
        if pick.problem():
            return
        self.ctx.ui.dialog = ""
        self.run.start_task(f"Adding {pick.manifest.path.name}", pick.ingest, lambda results: self._added(pick, results))

    def _added(self, pick, results) -> None:
        """Remember which game the mod belongs to, then reread the games."""
        names = sorted(results or {})
        entry = mods.source_registry.get(mods.EXPORT_DIR, names[0]) if names else None
        if entry and pick.game:
            remembered = dict(self.ctx.session.cfg.get(games.MOD_GAMES_KEY) or {})
            remembered[entry.get("group_id")] = pick.game["id"]
            self.ctx.session.save(games.MOD_GAMES_KEY, remembered)
        self.pending = set(names)
        self.ctx.toast(f"Added {', '.join(names) or pick.manifest.path.name}")
        self.ctx.go("choose")
        self.reload(keep=pick.game["id"] if pick.game else None)

    def _manage(self) -> None:
        """The added-mods dialog for this game."""
        game_mods = self.by_game.get(self.game["id"], []) if self.game else []
        if not game_mods:
            self.ctx.info("Added mods", "No mods have been added to this game.")
            return
        self.ctx.open_pick(ManageMods(self, game_mods))

    def _clear(self, index: int) -> None:
        """Ask, then delete one converted Data-folder plugin's files and records; refused while a converted
        plugin of this game still uses it as a master."""
        name, out_root = self.shown()[index]["name"], self.ctx.session.out_root()
        users = self._converted_users(name)
        if users:
            self.ctx.info("Clear " + name, f"{name} is a master of {', '.join(users[:4])}"
                          f"{f' and {len(users) - 4} more' if len(users) > 4 else ''}. Clear those first.")
            return
        found = ", ".join(str(p) for p in games.converted_files(name, out_root)) or "no files are left"
        text = (f"Deletes {name}'s converted files ({found}) and its conversion records, so it reads as not "
                "converted and is no longer reported out of date. The plugin in your game's Data folder and any "
                "copy installed in your mod manager stay.")
        self.ctx.confirm("Clear " + name, text, "Clear", "Keep", lambda: self.run.start_task(
            f"Clearing {name}", lambda log: games.clear_converted(name, out_root, log), lambda _r: self.reload()))

    def _converted_users(self, master: str) -> list:
        """The converted Data-folder plugins of this game that list `master` among their masters."""
        out = []
        for row in self.current_rows():
            if row["status"] == "new" or row["mod"] is not None:
                continue
            masters = mods.plugin_masters(os.path.join(self.game["path"], row["name"]))
            if master.lower() in {m.lower() for m in masters}:
                out.append(row["name"])
        return out

    def _parts(self, index: int) -> None:
        """Change which parts of the plugin's mod are installed."""
        mod = self.shown()[index]["mod"]
        if mod is not None:
            self.change_parts(mod)

    def change_parts(self, mod: dict) -> None:
        """Read a mod's parts on a worker, then show them."""
        self.ctx.work(lambda: mods.parts_of(mod["plugins"][0]),
                      lambda got: self.ctx.open_pick(Parts(self, mod, *got)))


# ---------------------------------------------------------------------------
#  Pickers
# ---------------------------------------------------------------------------

class FoundGames(Pick):
    """First start: which game folders, already listed or found on this PC, to keep. The Settings step comes next."""

    title, ok = "Games found", "Keep these"
    blurb = "Tick the games to convert from. Add a game brings back any you leave out."

    def __init__(self, view, paths):
        """Every folder starts ticked."""
        self.view, self.paths = view, paths
        self.on = set(paths)

    def rows(self) -> list:
        """One row per folder: its install name, then its path."""
        return [pick_row(label_for_directory(p), p in self.on, p) for p in self.paths]

    def toggle(self, index, on) -> None:
        """Tick or untick a folder."""
        (self.on.add if on else self.on.discard)(self.paths[index])

    def set_all(self, on) -> None:
        """All or none."""
        self.on = set(self.paths) if on else set()

    def accept(self, ctx) -> None:
        """List the ticked folders, hide the rest, and go on."""
        ctx.ui.dialog = ""
        games.keep_game_dirs([p for p in self.paths if p in self.on], [p for p in self.paths if p not in self.on])
        self.view.games_asked()
        self.view.reload()

    def cancel(self, ctx) -> None:
        """Close without changing the games, and never ask again."""
        ctx.ui.dialog = ""
        self.view.games_asked()


class MeshFolders(Pick):
    """Which mesh folders the Meshes step converts."""

    title, blurb = "Mesh folders", "Which folders under meshes\\ the Meshes step converts."

    def __init__(self, session, names, owner):
        """Start from the session's choice (all when none)."""
        self.session, self.names, self.owner = session, names, owner
        chosen = session.selection.mesh_subdirs
        self.on = set(chosen) & set(names) if chosen else set(names)

    def rows(self) -> list:
        """One row per folder."""
        return [pick_row(n, n in self.on) for n in self.names]

    def toggle(self, index, on) -> None:
        """Tick or untick a folder."""
        (self.on.add if on else self.on.discard)(self.names[index])

    def set_all(self, on) -> None:
        """All or none."""
        self.on = set(self.names) if on else set()

    def warning(self) -> str:
        """Nothing ticked converts nothing."""
        return "" if self.on else "Tick at least one folder."

    def accept(self, ctx) -> None:
        """Save the choice; all ticked means no filter."""
        if not self.on:
            return
        self.session.selection.mesh_subdirs = [] if self.on == set(self.names) else sorted(self.on)
        ctx.ui.mesh_folders = self.owner.mesh_folder_label()
        ctx.ui.dialog = "advanced"


class ManageMods(Pick):
    """The mods added to one game: remove them, or change their parts."""

    title, blurb, ok, extra = "Added mods", "Tick mods to remove. Their converted output is deleted too.", "Remove", \
        "Change parts"

    def __init__(self, view, game_mods):
        """List the game's mods."""
        self.view, self.mods = view, game_mods
        self.on = set()

    def rows(self) -> list:
        """One row per mod."""
        return [pick_row(m["label"], i in self.on, ", ".join(m["plugins"]) or "assets only")
                for i, m in enumerate(self.mods)]

    def toggle(self, index, on) -> None:
        """Tick or untick a mod."""
        (self.on.add if on else self.on.discard)(index)

    def set_all(self, on) -> None:
        """All or none."""
        self.on = set(range(len(self.mods))) if on else set()

    def accept(self, ctx) -> None:
        """Remove the ticked mods."""
        doomed = [self.mods[i] for i in sorted(self.on)]
        if not doomed:
            return
        ctx.ui.dialog = ""
        plugins = [p for m in doomed for p in mod_names(m)]
        out_root = self.view.ctx.session.out_root()
        self.view.run.start_task("Removing mods", lambda log: games.remove_mod(plugins, out_root, log),
                                 lambda _r: self.view.reload())

    def extra_clicked(self, ctx) -> None:
        """Change the parts of the one ticked mod."""
        if len(self.on) != 1:
            ctx.toast("Tick one mod")
            return
        self.view.change_parts(self.mods[next(iter(self.on))])


class Parts(Pick):
    """Which parts of an added mod are installed; applying adds it again."""

    ok = "Apply"

    def __init__(self, view, mod, every, installed):
        """List the mod's parts."""
        self.view, self.mod, self.every = view, mod, every
        self.on = set(installed)
        self.title = mod["label"] + " parts"
        self.blurb = "Changing parts adds the mod again. Its plugins then show as out of date."

    def rows(self) -> list:
        """One row per part."""
        return [pick_row(n, n in self.on) for n in self.every]

    def toggle(self, index, on) -> None:
        """Tick or untick a part."""
        (self.on.add if on else self.on.discard)(self.every[index])

    def set_all(self, on) -> None:
        """All or none."""
        self.on = set(self.every) if on else set()

    def warning(self) -> str:
        """No parts means nothing to install."""
        return "" if self.on else "Tick at least one part."

    def accept(self, ctx) -> None:
        """Add the mod again with these parts."""
        if not self.on:
            return
        ctx.ui.dialog = ""
        parts = [n for n in self.every if n in self.on]
        self.view.run.start_task(f"Adding {self.mod['label']} again",
                                 lambda log: mods.reimport(self.mod["plugins"][0], parts, log),
                                 lambda _r: self.view.reload())
