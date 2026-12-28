"""The item model switch of Oblivion and Nehrim, with no toolkit: their own, or Oblivion Remastered's.

Each of the two games has its own answer. `ItemModels` has the names `core.gui.morrowind` has for its mode, so the Choose
screen asks for and shows any of the choices the same way.
See: docs/commentary/core_gui.md#item-models
"""
from asset_convert.remaster.install import (GROUPS, GROUPS_KEY, ITEMS_KEY, ITEMS_ORIGINAL, ITEMS_REMASTER, ROOT_KEY, answer,
                                            chosen_groups, find_install, has_work, install_root, may_download, retoc_megabytes,
                                            retoc_ready, wants_remaster, with_answer)
from output_layout import configured_output
from version import forget_step

#: The choices in the order offered: (key, name, what it draws).
MODES = (
    (ITEMS_ORIGINAL, "Original items", "The game's authored models."),
    (ITEMS_REMASTER, "Remastered items", "A selection of models from your Oblivion Remastered install."),
)
#: The step that builds the items, owed again when the choice changes.
STEP = "remaster"
#: The plugins that name a game with the choice, Nehrim's first: its folder may hold Oblivion's.
GAMES = ("Nehrim.esm", "Oblivion.esm")


def game_plugin(plugins) -> str:
    """Which of GAMES a game with these plugins is, or "" for one without the choice."""
    present = {p.lower() for p in plugins}
    return next((name for name in GAMES if name.lower() in present), "")


def step_available(plugin: str, cfg: dict) -> bool:
    """Whether the step does anything for `plugin` as `cfg` stands."""
    return has_work(plugin, cfg, configured_output(cfg.get("outputDir")))


def _remaster_need(root) -> str:
    """What the remaster's models still need, or ""."""
    if root is None:
        return "Oblivion Remastered was not found on this PC"
    if retoc_ready():
        return ""
    if not may_download():
        return "Downloads are off, and the tool that unpacks Oblivion Remastered is not here yet."
    return f"Downloads the tool that unpacks it ({retoc_megabytes():.0f} MB)."


def save_folder(session, picked: str) -> bool:
    """Remember the install folder `picked` is or lies in; False when it holds no Oblivion Remastered."""
    root = install_root(picked)
    if root is None:
        return False
    if root != find_install(session.cfg):
        forget_step(STEP, [name for name in GAMES if wants_remaster(session.cfg, name)])
    session.save(ROOT_KEY, str(root))
    return True


def group_rows(chosen: set) -> list:
    """The groups of items as PickRow rows, those in `chosen` ticked."""
    return [{"name": name, "detail": "", "tag": key, "checked": key in chosen, "enabled": True} for key, name in GROUPS]


class ItemModels:
    """The choice of one game, `plugin` its main file and `name` what the window calls it."""

    #: The menu's name, and the note at its bottom.
    MENU, MENU_NOTE = "Item models", "A change takes about six minutes."

    def __init__(self, plugin: str, name: str):
        """The first-time question names the game."""
        self.plugin, self.ASK_TITLE = plugin, f"Which item models should {name} use?"

    def saved_mode(self, cfg: dict) -> str:
        """The models the user chose; the original ones until then."""
        return ITEMS_REMASTER if wants_remaster(cfg, self.plugin) else ITEMS_ORIGINAL

    def mode_asked(self, cfg: dict) -> bool:
        """True once the user answered for this game, or for both in an older build."""
        return answer(cfg, ITEMS_KEY, self.plugin) in {m[0] for m in MODES}

    def mode_index(self, key) -> int:
        """`key`'s position in MODES."""
        return next((i for i, m in enumerate(MODES) if m[0] == key), 0)

    def first_step(self, _index: int) -> str:
        """Nothing has to be done before a choice: the conversion gets what it needs."""
        return ""

    def mode_options(self, cfg: dict, asking: bool = False) -> list:
        """Each choice as a ModeOpt row; the remaster's has the button that picks its install folder, while `asking`
        only when it was not found."""
        root = find_install(cfg)
        usable = root is not None and (retoc_ready() or may_download())
        button = "Choose folder" if root is None else "" if asking else "Change folder"
        return [{"key": k, "name": n, "lines": lines, "need": _remaster_need(root) if k == ITEMS_REMASTER else "",
                 "ok": usable or k == ITEMS_ORIGINAL, "tag": "", "action": button if k == ITEMS_REMASTER else ""}
                for k, n, lines in MODES]

    def chosen_groups(self, cfg: dict) -> set:
        """The groups of items that get the remaster's models."""
        return chosen_groups(cfg, self.plugin)

    def save_mode(self, session, index: int, groups: set) -> None:
        """Save the choice and the `groups` of items it covers; when what is drawn changes, the game owes the step again."""
        key, before = MODES[index][0], (self.saved_mode(session.cfg), self.chosen_groups(session.cfg))
        session.save(ITEMS_KEY, with_answer(session.cfg, ITEMS_KEY, self.plugin, key))
        if key == ITEMS_REMASTER:
            chosen = [k for k, _ in GROUPS if k in groups]
            session.save(GROUPS_KEY, with_answer(session.cfg, GROUPS_KEY, self.plugin, chosen))
        if (key, self.chosen_groups(session.cfg)) != before:
            forget_step(STEP, [self.plugin])
