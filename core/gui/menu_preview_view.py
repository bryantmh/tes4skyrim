"""The menu preview dialog: every shared-menu screen in any look and icon set, before converting.

Each look and icon pair is built once per window, in this process (`menu_preview_screens`); the
dialog then flips between its screens and redraws the shown one as the pointer moves over it, lit
and tooltipped as in game. "Use these" saves the pair as the Setup choices.
See: docs/commentary/core_gui.md#menu-preview
"""

import numpy as np
import slint

from asset_convert.ui.menu_art import menu_art
from core.gui.config import EXPORT_DIR
from tools.generators.menu_preview_screens import LABELS, screens


def build(style: str, icons) -> list:
    """Every preview screen in `style` with `icons`."""
    return screens(menu_art(str(EXPORT_DIR), style, icons), str(EXPORT_DIR))


class MenuPreview:
    """The dialog's state: the look, icons and screen picked in it, and the pairs built so far."""

    def __init__(self, ctx, setup):
        """Wire the dialog to `ctx`'s window; `setup` is the Setup screen, whose choices it reads and saves."""
        self.ctx, self.setup = ctx, setup
        self.built = {}
        self.pick = {"look": 0, "icons": 0, "screen": 0}
        self.shown = None
        ui = ctx.ui
        ui.preview_screens = slint.ListModel(list(LABELS))
        ui.open_menu_preview = self.open
        ui.preview_pick = self.choose
        ui.preview_use = self.use
        ui.preview_hover = self.hover

    def _values(self, name: str) -> list:
        """The config values behind the Setup list `name`."""
        return self.setup.menus.get(name, ([], 0, []))[2]

    def open(self) -> None:
        """Show the dialog on the Setup screen's current choices."""
        ui = self.ctx.ui
        self.pick.update(look=ui.look, icons=ui.icons)
        ui.preview_look, ui.preview_icons, ui.preview_screen = ui.look, ui.icons, self.pick["screen"]
        ui.dialog = "menu-preview"
        self._show()

    def choose(self, name: str, index: int) -> None:
        """A pick in the dialog changed: show that screen, building the pair first if it is new."""
        self.pick[name] = index
        setattr(self.ctx.ui, f"preview_{name}", index)
        self._show()

    def _pair(self) -> tuple:
        """The (look, icons) config values picked."""
        looks, icons = self._values("look"), self._values("icons")
        return (looks[self.pick["look"]] if looks else None, icons[self.pick["icons"]] if icons else None)

    def _show(self) -> None:
        """Put the picked screen up, from the built pair or once it is built."""
        pair = self._pair()
        if pair[0] is None:
            return
        if pair in self.built:
            self._paint(None)
            return
        self.ctx.ui.preview_busy = True
        self.ctx.work(lambda: build(*pair), lambda shots: self._built(pair, shots), self._failed)

    def _built(self, pair: tuple, shots: list) -> None:
        """A pair finished building: keep it and show it if it is still the one picked."""
        self.built[pair] = shots
        if pair == self._pair():
            self._paint(None)

    def _failed(self, exc) -> None:
        """Building failed: say why in the dialog."""
        self.ctx.ui.preview_busy = False
        self.ctx.ui.preview_error = f"The preview could not be drawn: {exc}"

    def _screen(self):
        """The picked screen of the picked pair, or None before it is built."""
        shots = self.built.get(self._pair())
        return shots[self.pick["screen"]] if shots else None

    def _paint(self, point) -> None:
        """Show the picked screen with the pointer at `point` (stage pixels; None: away)."""
        screen = self._screen()
        if screen is None:
            return
        self.shown = (screen, screen.key(point))
        ui = self.ctx.ui
        ui.preview_image = slint.Image.load_from_array(np.asarray(screen.frame(point).convert("RGBA")))
        ui.preview_busy, ui.preview_error = False, ""

    def hover(self, fx: float, fy: float) -> None:
        """The pointer moved to (`fx`, `fy`) of the drawn image: redraw if what it is over changed."""
        screen = self._screen()
        if screen is None:
            return
        left, top, right, bottom = screen.crop
        point = None if fx < 0 or fy < 0 else (left + fx * (right - left), top + fy * (bottom - top))
        if self.shown != (screen, screen.key(point)):
            self._paint(point)

    def use(self) -> None:
        """Save the picked look and icons as the Setup choices and close."""
        self.setup.choose_menu("look", self.pick["look"])
        self.setup.choose_menu("icons", self.pick["icons"])
        self.ctx.ui.dialog = ""
