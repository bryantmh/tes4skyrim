"""The item model switch of Oblivion and Nehrim, with no toolkit: their own, or Oblivion Remastered's.

Its names match `core.gui.morrowind`'s, so the Choose screen shows any of the choices the same way. Unlike the others it
is never asked before a conversion: the original models are the default, and Change offers the remaster's.
See: docs/commentary/core_gui.md#item-models
"""
from asset_convert.remaster.install import (GROUPS, GROUPS_KEY, ITEMS_KEY, ITEMS_ORIGINAL, ITEMS_REMASTER, MOD_NAMES,
                                            ROOT_KEY, chosen_groups, find_install, has_work, install_root, may_download, retoc_megabytes, retoc_ready,
                                            wants_remaster)
from output_layout import configured_output
from version import forget_step

#: The choices in the order offered: (key, name, what it draws).
MODES = (
    (ITEMS_ORIGINAL, "Original items", "Items, weapons, furniture and clutter keep the game's own models."),
    (ITEMS_REMASTER, "Remastered items",
     "The groups ticked below use the models of your own Oblivion Remastered. "
     "Any it has no fitting model for, and any that move or burn, stay the game's own. Adds one more mod to install."),
)
#: The words of the dialog, and of the question the other games ask first.
DIALOG_TITLE = ASK_TITLE = "Item models"
DIALOG_BLURB = ASK_BLURB = "For Oblivion and Nehrim. Changing this only builds the items again, about six minutes a game."
ASK_NOTE = ""
#: The step that builds the items, owed again when the choice changes.
STEP = "remaster"


def is_offered(plugins) -> bool:
    """Whether a game with these plugins has the choice."""
    return bool({p.lower() for p in plugins} & {name.lower() for name in MOD_NAMES})


def step_available(plugin: str, cfg: dict) -> bool:
    """Whether the step does anything for `plugin` as `cfg` stands."""
    return has_work(plugin, cfg, configured_output(cfg.get("outputDir")))


def saved_mode(cfg: dict) -> str:
    """The models the user chose; the original ones until then."""
    return ITEMS_REMASTER if wants_remaster(cfg) else ITEMS_ORIGINAL


def mode_asked(_cfg: dict) -> bool:
    """Always: the original models need no answer."""
    return True


def mode_index(key) -> int:
    """`key`'s position in MODES."""
    return next((i for i, m in enumerate(MODES) if m[0] == key), 0)


def mode_name(key) -> str:
    """A choice's display name."""
    return MODES[mode_index(key)][1]


def _remaster_need(root) -> str:
    """What the remaster's models need, or where they were found."""
    if root is None:
        return "Oblivion Remastered was not found. Choose its install folder."
    if not retoc_ready() and not may_download():
        return "Downloads are off, and the tool that unpacks Oblivion Remastered is not here yet."
    tool = "" if retoc_ready() else f". Downloads the tool that unpacks it ({retoc_megabytes():.0f} MB)"
    return f"Found in {root}{tool}"


def mode_options(cfg: dict) -> list:
    """Each choice as a ModeOpt row; the remaster's has the button that picks its install folder."""
    root = find_install(cfg)
    usable = root is not None and (retoc_ready() or may_download())
    return [{"key": k, "name": n, "lines": lines, "need": _remaster_need(root) if k == ITEMS_REMASTER else "Needs nothing else",
             "ok": usable or k == ITEMS_ORIGINAL, "tag": "",
             "action": ("Change folder" if root else "Choose folder") if k == ITEMS_REMASTER else ""} for k, n, lines in MODES]


def save_folder(session, picked: str) -> bool:
    """Remember the install folder `picked` is or lies in; False when it holds no Oblivion Remastered."""
    root = install_root(picked)
    if root is None:
        return False
    if root != find_install(session.cfg) and wants_remaster(session.cfg):
        forget_step(STEP, MOD_NAMES)
    session.save(ROOT_KEY, str(root))
    return True


def group_rows(chosen: set) -> list:
    """The groups of items as PickRow rows, those in `chosen` ticked."""
    return [{"name": name, "detail": "", "tag": key, "checked": key in chosen, "enabled": True} for key, name in GROUPS]


def save_mode(session, index: int, groups: set) -> None:
    """Save the choice and the `groups` of items it covers; when what is drawn changes, every game that has it owes the
    step again."""
    key, before = MODES[index][0], (saved_mode(session.cfg), chosen_groups(session.cfg))
    session.save(ITEMS_KEY, key)
    if key == ITEMS_REMASTER:
        session.save(GROUPS_KEY, [k for k, _ in GROUPS if k in groups])
    if (key, chosen_groups(session.cfg)) != before:
        forget_step(STEP, MOD_NAMES)
