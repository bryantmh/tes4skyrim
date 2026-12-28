"""Step 1, Settings: the look and icons of the converted games' shared menus, and how the games start out.

A pick saves at once. The preview draws the picked screen in the picked look and icons, in this process
(`menu_preview_screens`), and redraws it as the pointer moves over it, lit and tooltipped as in game.
See: docs/commentary/core_gui.md#menus
"""

import numpy as np
import slint

from asset_convert.sources import source_registry
from asset_convert.ui.menu_art import AUTOMATIC, forget_installs, menu_art
from core.chargen_source import sign_comparison
from core.gui import games, morrowind
from core.gui.config import EXPORT_DIR
from core.gui.window import model, paint_rail
from tools.generators.menu_preview_screens import LABELS, screen
from tools.generators.sheet_doll import vault_boy
from tools.generators.sheet_wave import wave_art

#: Said under the preview while Automatic is picked for (the look, the icons).
AUTOMATIC_NOTES = {(True, True): "Automatic: each game's menus use its own look and icons. Shown here with Skyrim's.",
                   (True, False): "Automatic look: each game's menus use its own look. Shown here in Skyrim's.",
                   (False, True): "Automatic icons: each game's menus use its own icons. Shown here with Skyrim's."}
#: Each menu choice's window properties: its index, and its labels.
SHOWN = {"look": ("look", "look_options"), "icons": ("icons", "icon_options")}
#: The preview screen shown first: the one menu every game uses.
FIRST_SCREEN = "Character sheet"
#: The choices under the preview, in order: name, title, detail and extra button.
ROWS = (("ask", "Pick a class and birthsign", "Every game asks a new character, Skyrim too", ""),
        ("signs", "Birthsigns", "Whose signs every game offers", "Compare"),
        ("wear", "Equipment degradation", "Weapons and armor wear out and need repairs", ""),
        ("cap", "Skill cap", "A skill stops at its attribute, as with Morrowind's trainers", ""),
        ("markers", "Quest markers in Morrowind and Redguard", "They never had any", ""),
        ("gauntlets", "Gauntlets in Oblivion and Nehrim", "A change runs Export, Import, Meshes and Scripts again", ""),
        ("skyrim_gauntlets", "Gauntlets in Skyrim and Enderal", "Split by the Body patch, which is then no longer a light (ESL) plugin", ""))
#: The screen that shows what a choice leaves out of date, and its reread.
REREAD = {"gauntlets": ("choose", "reload"), "skyrim_gauntlets": ("loadorder", "refresh")}


def installs() -> list:
    """The registered game folders, whose art decides which looks and icons there are."""
    return [row["path"] for row in source_registry.directories(str(EXPORT_DIR))]


class MenusView:
    """The Settings screen: its choices, and the preview screens drawn so far."""

    def __init__(self, ctx):
        """Wire the screen; `refresh` reads the choices. `due`: the first start still has to show this step."""
        self.ctx = ctx
        self.choices = {name: ([], 0, []) for name in (*SHOWN, *(row[0] for row in ROWS))}
        self.read_from = None
        self.built = {}
        self.at = LABELS.index(FIRST_SCREEN)
        self.painted = None
        self.due = not ctx.session.cfg.get(games.GAMES_ASKED_KEY)
        ui = ctx.ui
        ui.preview_screens = model(LABELS)
        ui.preview_screen = self.at
        ui.set_menu = self.choose
        ui.preview_pick = self._pick_screen
        ui.preview_hover = self._hover
        ui.preview_press = self._press
        ui.compare_signs = self._compare

    def refresh(self) -> None:
        """Read the choices on a worker: the registered installs decide which looks and icons there are."""
        def _read():
            """The installs and the choices they allow."""
            forget_installs()
            vault_boy.cache_clear()
            wave_art.cache_clear()
            return installs(), morrowind.menu_choices(self.ctx.session.cfg)

        self.ctx.work(_read, lambda got: self._loaded(*got))

    def games_changed(self) -> None:
        """The games were read: read the choices again when a game folder was added or removed since."""
        if self.read_from is not None and installs() != self.read_from:
            self.refresh()

    def _loaded(self, read_from: list, choices: dict) -> None:
        """Show the choices, and the preview when the screen is open."""
        self.read_from, self.choices, self.built = read_from, choices, {}
        for name, (index, labels) in SHOWN.items():
            setattr(self.ctx.ui, labels, model(choices[name][0]))
            setattr(self.ctx.ui, index, choices[name][1])
        self._rows()
        paint_rail(self.ctx)
        if self.ctx.ui.view == "menus":
            self._show()

    def shown(self) -> None:
        """The screen was opened: draw the preview."""
        self.due = False
        self._show()
        paint_rail(self.ctx)

    def rail_state(self) -> tuple:
        """(state, summary) for the rail: the look."""
        labels, index, _values = self.choices["look"]
        return ("idle" if self.due else "done"), labels[index] if labels else ""

    def choose(self, name: str, index: int) -> None:
        """Save one choice and draw the preview in it."""
        labels, _old, values = self.choices[name]
        if not 0 <= index < len(values):
            return
        self.ctx.session.save(morrowind.MENU_KEYS[name], values[index])
        self.choices[name] = (labels, index, values)
        if name in SHOWN:
            setattr(self.ctx.ui, SHOWN[name][0], index)
        else:
            self._rows()
        if name in REREAD:
            view, reread = REREAD[name]
            getattr(self.ctx.screens[view], reread)()
        self._show()
        paint_rail(self.ctx)

    def _rows(self) -> None:
        """Fill the choices under the preview."""
        self.ctx.ui.choice_rows = model(
            {"key": name, "title": title, "detail": detail, "action": action, "options": model(self.choices[name][0]),
             "current": self.choices[name][1]} for name, title, detail, action in ROWS)

    def _pick_screen(self, index: int) -> None:
        """Another screen was picked."""
        self.at = self.ctx.ui.preview_screen = index
        self._show()

    def _value(self, name: str):
        """The config value of choice `name`, or None before it is read."""
        _labels, index, values = self.choices[name]
        return values[index] if values else None

    def _key(self) -> tuple:
        """What the picked screen depends on: the look, the icons, the screen, and the signs for theirs."""
        return (self._value("look"), self._value("icons"), self.at,
                self._value("signs") if LABELS[self.at] == "Birthsign" else "")

    def _show(self) -> None:
        """Put the picked screen up, now or once it is built."""
        look, icons, at, signs = key = self._key()
        if look is None:
            return
        self.ctx.ui.preview_note = AUTOMATIC_NOTES.get((look == AUTOMATIC, icons == AUTOMATIC), "")
        if key in self.built:
            self._paint(None)
            return
        self.ctx.ui.preview_busy = True
        root, kept = str(EXPORT_DIR), self.built
        self.ctx.work(lambda: screen(menu_art(root, look, icons), root, at, signs),
                      lambda made: self._keep(kept, key, made), self._failed, counted=False)

    def _keep(self, kept: dict, key: tuple, made) -> None:
        """A screen finished building: keep it with those of its time, and show it if it is still the one picked."""
        kept[key] = made
        if key == self._key():
            self._paint(None)

    def _failed(self, exc) -> None:
        """Building failed: say why in the preview."""
        self.ctx.ui.preview_busy = False
        self.ctx.ui.preview_error = f"The preview could not be drawn: {exc}"

    def _paint(self, point) -> None:
        """Show the picked screen with the pointer at `point` (stage pixels; None: away)."""
        made, ui = self.built.get(self._key()), self.ctx.ui
        if made is None:
            return
        self.painted = (made, made.key(point))
        ui.preview_image = slint.Image.load_from_array(np.asarray(made.frame(point).convert("RGBA")))
        ui.preview_busy, ui.preview_error = False, ""

    def _point(self, fx: float, fy: float):
        """(`fx`, `fy`) of the drawn image in stage pixels; None when away or nothing is drawn."""
        made = self.built.get(self._key())
        if made is None or fx < 0 or fy < 0:
            return None
        left, top, right, bottom = made.crop
        return left + fx * (right - left), top + fy * (bottom - top)

    def _hover(self, fx: float, fy: float) -> None:
        """The pointer moved over the image: redraw if what it is over changed."""
        made, point = self.built.get(self._key()), self._point(fx, fy)
        if made is not None and self.painted != (made, made.key(point)):
            self._paint(point)

    def _press(self, fx: float, fy: float) -> None:
        """A click on the image: the sheet's tabs open their page."""
        made, point = self.built.get(self._key()), self._point(fx, fy)
        if made is not None and made.press(point):
            self._paint(point)

    def _compare(self) -> None:
        """Open the table of every sign's effects in both sets."""
        self.ctx.ui.sign_rows = model({"name": name, "oblivion": sets["oblivion"], "morrowind": sets["morrowind"]}
                                      for name, sets in sign_comparison())
        self.ctx.ui.dialog = "signs"
