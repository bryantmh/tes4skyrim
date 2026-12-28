"""The menus under a game's name on Choose: where it is played, how it converts, whose models and creatures it gets.

Each is a button naming the answer; its menu saves a pick at once. A game's first-time question shows the same
options as cards, and one button selects them all.
See: docs/commentary/core_gui.md#choice-menus
"""

from core.gui import games, morrowind, play_in, redguard, remaster
from core.gui.window import model
from core.morrowind_options import MORROWIND_SOURCE_KEY, SOURCE_MORROBLIVION

#: The menus' keys: where it is played, how it converts, and the second question of Morrowind and of Redguard.
PLAY, MODE, THROW, CREATURES = "play", "mode", "throw", "creatures"


class ChoiceMenus:
    """The shown game's menus, and its first-time question."""

    def __init__(self, view, run):
        """Wire the menus of `view` (the Choose screen); `run` runs what an answer needs."""
        self.view, self.run, self.ctx = view, run, view.ctx
        self.open = ""
        self.stale = False
        self.picked = {}
        ui = self.ctx.ui
        ui.open_choice, ui.close_choice, ui.pick_choice = self._open, self.close, self._pick
        ui.choice_group, ui.choice_rebuild = self._tick_group, self._rebuild_patch
        ui.choice_action = self._action
        ui.ask_pick, ui.ask_act, ui.ask_answer = self._ask_pick, self._ask_act, self._answer

    def asks(self, game):
        """What asks how `game` converts (Morrowind's mode, Redguard's models, Oblivion's and Nehrim's item models), or
        None for the others."""
        if not game:
            return None
        if game["id"] == games.REDGUARD_ID:
            return redguard
        if game["tes3"]:
            return morrowind
        plugin = remaster.game_plugin(self.view.names(game["id"]))
        return remaster.ItemModels(plugin, game["name"]) if plugin else None

    def _menus(self, game: dict, asking: bool = False) -> dict:
        """{menu key: (label, options, the current one's index, note)} for `game`, in the order shown."""
        cfg = self.ctx.session.cfg
        out = {PLAY: ("Play in", play_in.options(self.view.names(game["id"]), self.view.enderal()),
                      play_in.saved_index(cfg, game["id"]), play_in.MENU_NOTE)}
        asks = self.asks(game)
        if asks is None:
            return out
        out[MODE] = (asks.MENU, asks.mode_options(cfg, asking), asks.mode_index(asks.saved_mode(cfg)), asks.MENU_NOTE)
        if asks is morrowind:
            out[THROW] = (morrowind.THROW_TITLE, morrowind.throw_options(), morrowind.throw_index(cfg), morrowind.THROW_NOTE)
        elif asks is redguard:
            out[CREATURES] = (redguard.CREATURES_TITLE, redguard.creature_options(cfg), redguard.creature_index(cfg),
                              redguard.CREATURE_NOTE)
        return out

    def paint(self, game: dict) -> None:
        """The first-time question of `game` while something in it is unanswered, and its row of menus.

        Where it is played is a menu only when Enderal was found.
        """
        ui, cfg, asks = self.ctx.ui, self.ctx.session.cfg, self.asks(game)
        self._paint_question(game)
        menus = self._menus(game)
        if not self.view.enderal():
            del menus[PLAY]
        groups = asks.chosen_groups(cfg) if self._items(asks) else ()
        some = self._items(asks) and asks.saved_mode(cfg) == remaster.ITEMS_REMASTER and len(groups) < len(remaster.GROUPS)
        ui.choices = model(
            {"key": key, "label": label,
             "value": options[at]["name"] + (f", {len(groups)} of {len(remaster.GROUPS)} groups" if some and key == MODE else "")}
            for key, (label, options, at, _note) in menus.items())
        if self.open in menus:
            self._paint_open(menus[self.open])

    @staticmethod
    def _items(asks) -> bool:
        """Whether `asks` is a game's item models."""
        return isinstance(asks, remaster.ItemModels)

    def _asked(self, game: dict) -> list:
        """The keys of what `game` still has to be asked, one page of cards."""
        cfg, asks = self.ctx.session.cfg, self.asks(game)
        out = [PLAY] if play_in.must_ask(cfg, game["id"], self.view.names(game["id"])) else []
        if asks is not None and not asks.mode_asked(cfg):
            out += [MODE] + [THROW] * (asks is morrowind) + [CREATURES] * (asks is redguard)
        return out

    def _current(self, key: str, game: dict, options: list, saved: int) -> int:
        """The card outlined: the one clicked, else the saved answer, else the recommended one where it can be used."""
        clicked, asks, cfg = self.picked.get(key), self.asks(game), self.ctx.session.cfg
        if clicked is not None and options[clicked]["ok"]:
            return clicked
        if key == PLAY:
            return play_in.choice_index(cfg, game["id"], self.view.names(game["id"]), self.view.enderal())
        if key == MODE and asks.saved_mode(cfg) is None:
            saved = next((i for i, row in enumerate(options) if row["tag"]), 0)
        return saved if options[saved]["ok"] else next(i for i, row in enumerate(options) if row["ok"])

    def _question(self, game: dict) -> dict:
        """{key: (label, options, the outlined card's index)} of what `game` is asked now."""
        menus = self._menus(game, asking=True)
        return {key: (menus[key][0], menus[key][1], self._current(key, game, *menus[key][1:3])) for key in self._asked(game)}

    def _paint_question(self, game: dict) -> None:
        """The question's title, its rows of cards, and its button, which names what has to be done first."""
        ui, asks, parts = self.ctx.ui, self.asks(game), self._question(game)
        ui.asking = bool(parts)
        if not parts:
            return
        ui.ask_title = play_in.ASK_TITLE if PLAY in parts else asks.ASK_TITLE
        ui.ask_parts = model({"key": key, "label": label if i else "", "options": model(options), "current": at}
                             for i, (key, (label, options, at)) in enumerate(parts.items()))
        first = asks.first_step(parts[MODE][2]) if MODE in parts else ""
        ui.ask_button = f"{first} and select" if first else "Select"

    def _ask_pick(self, key: str, index: int) -> None:
        """A card was clicked."""
        self.picked[key] = index
        self._paint_question(self.view.game)

    def _ask_act(self, key: str, index: int) -> None:
        """The button on a card that cannot be picked yet: find what it needs, then outline it."""
        if key == PLAY:
            self.view.locate_enderal()
        elif self._items(self.asks(self.view.game)):
            self._find_remaster()
        else:
            self._find_morroblivion()
        self._ask_pick(key, index)

    def _answer(self) -> None:
        """Select the outlined cards, after the download or the export they need."""
        game, asks = self.view.game, self.asks(self.view.game)
        picks = {key: at for key, (_label, _options, at) in self._question(game).items()}
        first = asks.first_step(picks[MODE]) if MODE in picks else ""
        if first and self.run.busy():
            self.ctx.toast("Wait for the current run to finish")
        elif first and asks is redguard:
            self.run.start_shown_task("Downloading Redguard Remastered", redguard.fetch, lambda _r: self._save(game, picks),
                                      size=redguard.owed_bytes)
        elif first:
            self._export_for(morrowind.MODES[picks[MODE]][0], picks[THROW])
        else:
            self._save(game, picks)

    def _save(self, game: dict, picks: dict) -> None:
        """Save the answers `picks` ({key: index}) of `game`."""
        session, asks = self.ctx.session, self.asks(game)
        self.picked = {}
        if MODE in picks and asks is morrowind:
            if morrowind.save_throw(session, picks[THROW]):
                self.view.reload()
            self._apply_mode(morrowind.MODES[picks[MODE]][0])
            return
        if MODE in picks and asks is redguard:
            redguard.save_mode(session, picks[MODE])
            redguard.save_creatures(session, picks[CREATURES])
        elif MODE in picks:
            asks.save_mode(session, picks[MODE], asks.chosen_groups(session.cfg))
        if PLAY in picks:
            self.view.use_play(picks[PLAY])
        if MODE in picks:
            self.view.reload(keep=game["id"])
        self.view.paint_game()

    def _paint_open(self, menu: tuple) -> None:
        """The open menu: its options, and under the picked one what belongs to it alone."""
        ui, cfg, asks = self.ctx.ui, self.ctx.session.cfg, self.asks(self.view.game)
        _label, options, at, note = menu
        ui.choice_options, ui.choice_current, ui.choice_note = model(options), at, note
        key = options[at]["key"] if self.open == MODE else ""
        ui.choice_groups = model(remaster.group_rows(asks.chosen_groups(cfg)) if key == remaster.ITEMS_REMASTER else [])
        ui.choice_patch = key == SOURCE_MORROBLIVION and morrowind.patch_built()

    def _open(self, key: str) -> None:
        """Open one menu."""
        self.open = key
        self.paint(self.view.game)
        self.ctx.ui.choice_open = key

    def close(self) -> None:
        """Close the open menu; item models changed in it are read back now."""
        self.open = self.ctx.ui.choice_open = ""
        if self.stale:
            self.stale = False
            self.view.reload(keep=self.view.game["id"])

    def _pick(self, index: int) -> None:
        """Save a pick and close the menu; the remaster's models leave it open for their groups."""
        key, session, asks = self.open, self.ctx.session, self.asks(self.view.game)
        same = index == self.ctx.ui.choice_current
        if key == MODE and self._items(asks) and not same:
            self._save_items(index, asks.chosen_groups(session.cfg))
            return
        self.close()
        if same:
            return
        if key == PLAY:
            self.view.use_play(index)
        elif key == THROW:
            morrowind.save_throw(session, index)
            self.view.reload()
        elif key == CREATURES:
            redguard.save_creatures(session, index)
            self.view.reload(keep=games.REDGUARD_ID)
        elif asks is redguard:
            redguard.save_mode(session, index)
            self.view.reload(keep=games.REDGUARD_ID)
        else:
            self._apply_mode(morrowind.MODES[index][0])

    def _save_items(self, index: int, groups: set) -> None:
        """Save whose item models are used and for which groups; the original ones close the menu."""
        self.asks(self.view.game).save_mode(self.ctx.session, index, groups)
        self.stale = True
        if remaster.MODES[index][0] == remaster.ITEMS_REMASTER:
            self.view.paint_game()
        else:
            self.close()

    def _tick_group(self, index: int, on: bool) -> None:
        """One item group's box; the last ticked one stays."""
        asks, key = self.asks(self.view.game), remaster.GROUPS[index][0]
        chosen = asks.chosen_groups(self.ctx.session.cfg)
        groups = chosen | {key} if on else chosen - {key}
        if groups:
            self._save_items(asks.mode_index(remaster.ITEMS_REMASTER), groups)

    def _action(self, index: int) -> None:
        """The button on the option at `index` of the open menu: find what it needs, or export for a Morrowind mode."""
        asks = self.asks(self.view.game)
        if self.open == PLAY:
            self.view.locate_enderal()
        elif self._items(asks):
            if self._find_remaster() and asks.mode_options(self.ctx.session.cfg)[index]["ok"]:
                self._save_items(index, asks.chosen_groups(self.ctx.session.cfg))
            else:
                self.view.paint_game()
        elif morrowind.morroblivion_dir():
            self.close()
            self._export_for(morrowind.MODES[index][0])
        else:
            self._find_morroblivion()
            self.view.paint_game()

    def _find_remaster(self) -> bool:
        """Pick Oblivion Remastered's folder; False (said why) when it is not one."""
        picked = self.ctx.pick_folder("Oblivion Remastered's install folder")
        if not picked:
            return False
        if remaster.save_folder(self.ctx.session, picked):
            return True
        self.close()
        self.ctx.info("Oblivion Remastered", f"{picked} does not hold Oblivion Remastered. Choose the folder Steam "
                      "installs it in (steamapps\\common\\Oblivion Remastered).")
        return False

    def _find_morroblivion(self) -> None:
        """Pick Morrowind_ob.esm and register its Data folder."""
        name = morrowind.MORROBLIVION_ESM
        picked = self.ctx.pick_file(f"Find {name} (Oblivion's Data folder)", [(name, name)])
        if picked:
            morrowind.add_morroblivion_dir(picked)

    def _export_for(self, mode: str, throw=None) -> None:
        """Export Morrowind_ob.esm, and build the compatibility patch when `mode` needs one, then use `mode` (with the
        thrown weapons' choice at `throw`, when it was asked too).

        See: docs/commentary/core_gui.md#one-click-hybrid
        """
        session, steps = self.ctx.session, []
        if morrowind.needs_patch(mode) and not morrowind.patch_built():
            steps = self._patch_steps()
            if not steps:
                return
        if throw is not None:
            morrowind.save_throw(session, throw)
        self.run.start_commands([morrowind.export_item(session, morrowind.morroblivion_dir()), *steps],
                                morrowind.EXPORT_FIRST, {"export": lambda: self._apply_mode(mode)})

    def _apply_mode(self, key: str) -> None:
        """Save Morrowind's mode; Morroblivion builds its patch when missing."""
        self.ctx.session.save(MORROWIND_SOURCE_KEY, key)
        self.ctx.session.save(morrowind.MODE_ASKED_KEY, True)
        if morrowind.needs_patch(key) and morrowind.morroblivion_converted() and not morrowind.patch_built():
            self._build_patch()
        self.view.paint_game()

    def _rebuild_patch(self) -> None:
        """Build the compatibility patch again, from the menu's Morroblivion option."""
        self.close()
        self._build_patch()

    def _patch_steps(self) -> list:
        """The run items that build the compatibility patch; none (said why) without Morrowind's own masters."""
        game = self.view.game
        data_dir = morrowind.patch_data_dir() or (game["path"] if game else "")
        missing = morrowind.missing_patch_sources(data_dir) if data_dir else ["Morrowind.esm"]
        if missing:
            self.ctx.info("Morroblivion compatibility patch", "Morrowind's Data Files folder is needed to build the "
                          "patch. Missing: " + ", ".join(missing))
            return []
        return morrowind.patch_items(self.ctx.session, data_dir)

    def _build_patch(self) -> None:
        """Build the Morroblivion compatibility patch as a run."""
        steps = self._patch_steps()
        if steps:
            self.run.start_commands(steps, "Morroblivion compatibility patch")
