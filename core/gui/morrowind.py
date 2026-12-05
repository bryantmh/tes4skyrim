"""The Morrowind switches, with no toolkit: the mode every Morrowind plugin converts in, the
Morroblivion compatibility patch that mode needs, whose animations the thrown weapons play, and the
menus every converted game shares.

The export stage reads the mode from `conversion_config.json`. Morroblivion and the hybrid both
need Morrowind_ob.esm converted first; Morroblivion also needs its compatibility patch, built
from the converted Morroblivion and the Morrowind Data Files.
See: docs/commentary/tes4_export_morrowind.md#masters
"""

from asset_convert.havok.thrown_source import (THROW_ANIMS_KEY, THROW_MORROWIND, THROW_NEW_VEGAS,
                                               has_thrown_weapons, new_vegas_archive)
from asset_convert.sources import source_registry
from asset_convert.ui.menu_art import (ICONS_MORROWIND, ICONS_OBLIVION, MENU_ICONS_KEY, MENU_STYLE_KEY,
                                       STYLE_MORROWIND, STYLE_SKYRIM, available, resolve)
from core.chargen_source import CHARGEN_SOURCE_KEY, candidates, chosen_source
from core.python_cmd import python_cmd
from core.gui.config import EXPORT_DIR, REPO_ROOT
from tes4_export.export_morrowind import (MORROWIND_SOURCE_KEY, SOURCE_HYBRID, SOURCE_MORROBLIVION,
                                          SOURCE_VANILLA, morroblivion_exports)
from version import forget_step
from tes4_export.morrowind_patch import PATCH_NAME, PATCH_SOURCES, patch_exists, source_dir, source_paths

#: The modes in the order offered: (key, name, what it converts, what it needs).
MODES = (
    (SOURCE_VANILLA, "Vanilla",
     "Morrowind exactly as authored.",
     "Needs nothing else"),
    (SOURCE_MORROBLIVION, "Morroblivion",
     "Builds a compatibility patch with the records and assets Morroblivion lacks from Morrowind, so any "
     "Morrowind mod can be converted to run on Morroblivion.",
     "Needs Morrowind_ob.esm converted first"),
    (SOURCE_HYBRID, "Hybrid",
     "Morrowind as authored, with a selection of Morroblivion's assets and records added.",
     "Needs Morrowind_ob.esm converted first"),
)
#: The mode the menus mark as recommended.
RECOMMENDED = SOURCE_HYBRID
#: conversion_config.json key: True once the user answered the mode question in this GUI.
MODE_ASKED_KEY = "morrowindModeAsked"

#: Menu look choices: (config value, label, the art it needs or None).
LOOKS = ((STYLE_MORROWIND, "Morrowind", ICONS_MORROWIND), (STYLE_SKYRIM, "Skyrim", None))
#: Menu icon choices: (config value, label, the art it needs).
ICONS = ((ICONS_MORROWIND, "Morrowind", ICONS_MORROWIND), (ICONS_OBLIVION, "Oblivion", ICONS_OBLIVION))
#: Which config key each shared-menu choice is saved under.
MENU_KEYS = {"look": MENU_STYLE_KEY, "icons": MENU_ICONS_KEY, "chargen": CHARGEN_SOURCE_KEY}

# ---------------------------------------------------------------------------
#  The mode
# ---------------------------------------------------------------------------


def saved_mode(cfg: dict):
    """The mode the user chose, or None when they have never been asked."""
    value = str(cfg.get(MORROWIND_SOURCE_KEY, "")).strip().lower()
    return value if value in {m[0] for m in MODES} else None


def mode_asked(cfg: dict) -> bool:
    """True once the mode and thrown-weapon questions were answered here; older answers ask, preselected."""
    return bool(cfg.get(MODE_ASKED_KEY)) and saved_mode(cfg) is not None and saved_throw(cfg) is not None


def mode_index(key) -> int:
    """`key`'s position in MODES (vanilla when unknown)."""
    return next((i for i, m in enumerate(MODES) if m[0] == key), 0)


def mode_name(key) -> str:
    """A mode's display name."""
    return MODES[mode_index(key)][1]


def needs_morroblivion(key) -> bool:
    """True for the modes that need Morrowind_ob.esm converted first."""
    return key in (SOURCE_MORROBLIVION, SOURCE_HYBRID)


def needs_patch(key) -> bool:
    """True for the mode that converts against the compatibility patch."""
    return key == SOURCE_MORROBLIVION


def mode_skips(key, plugin: str) -> bool:
    """True when mode `key` never converts `plugin`: Morroblivion's patch stands in for Morrowind's own masters."""
    return needs_patch(key) and plugin.lower() in {p.lower() for p in PATCH_SOURCES}


def mode_loads(key, plugin: str) -> bool:
    """Whether mode `key` loads `plugin`; the compatibility patch is Morroblivion mode's only."""
    if plugin.lower() == PATCH_NAME.lower():
        return needs_patch(key)
    return not mode_skips(key, plugin)


def mode_options() -> list:
    """Each mode as a ModeOpt row; a mode is usable once what it needs is converted."""
    converted = morroblivion_converted()
    return [{"key": k, "name": n, "lines": lines, "need": need, "ok": converted or not needs_morroblivion(k),
             "tag": "Recommended" if k == RECOMMENDED else ""} for k, n, lines, need in MODES]


# ---------------------------------------------------------------------------
#  Thrown weapons' animations
# ---------------------------------------------------------------------------

#: The thrown-weapon choices in the order offered: (config value, name, what it plays).
THROWS = (
    (THROW_NEW_VEGAS, "New Vegas",
     "Darts, throwing stars and throwing knives use New Vegas's throwing-knife animations, in first and "
     "third person, standing, moving and sneaking."),
    (THROW_MORROWIND, "Morrowind",
     "Darts, throwing stars and throwing knives use Morrowind's own throw."),
)
#: The step that converts the thrown weapons' animations, owed again when the choice changes.
THROW_STEP = "creatures"


def saved_throw(cfg: dict):
    """The thrown-weapon choice the user made, or None when they have never been asked."""
    value = str(cfg.get(THROW_ANIMS_KEY, "")).strip().lower()
    return value if value in {t[0] for t in THROWS} else None


def throw_index(cfg: dict) -> int:
    """The choice's position in THROWS; unanswered, New Vegas when installed, else Morrowind."""
    key = saved_throw(cfg) or (THROW_NEW_VEGAS if new_vegas_archive(str(EXPORT_DIR)) else THROW_MORROWIND)
    return [t[0] for t in THROWS].index(key)


def throw_options() -> list:
    """Each thrown-weapon choice as a ModeOpt row; New Vegas's is usable once a New Vegas install is added."""
    found = new_vegas_archive(str(EXPORT_DIR)) is not None
    need = {THROW_NEW_VEGAS: ("Uses your Fallout: New Vegas install" if found else
                              "Needs Fallout: New Vegas installed and added as a game"),
            THROW_MORROWIND: "Needs nothing else"}
    return [{"key": k, "name": n, "lines": lines, "need": need[k], "ok": found or k != THROW_NEW_VEGAS,
             "tag": "Recommended" if k == THROW_NEW_VEGAS and found else ""} for k, n, lines in THROWS]


def save_throw(session, index: int) -> int:
    """Save the choice; when it changed, converted plugins with thrown weapons owe their creatures step
    again. How many do."""
    key = THROWS[index][0]
    if saved_throw(session.cfg) == key:
        return 0
    session.save(THROW_ANIMS_KEY, key)
    plugins = [p for p in source_registry.plugins(str(EXPORT_DIR))
               if has_thrown_weapons(str(source_registry.record_dir(str(EXPORT_DIR), p)))]
    return forget_step(THROW_STEP, plugins)


def morroblivion_converted() -> bool:
    """True when Morrowind_ob.esm has been converted."""
    return bool(morroblivion_exports(EXPORT_DIR))


def patch_built() -> bool:
    """True when the Morroblivion compatibility patch exists."""
    return patch_exists(str(EXPORT_DIR))


def patch_data_dir() -> str:
    """The registered Morrowind Data Files folder holding the patch's sources, or ""."""
    known = source_dir(str(EXPORT_DIR))
    return known if known and not source_paths(known, PATCH_SOURCES)[1] else ""


def missing_patch_sources(data_dir: str) -> list:
    """The Morrowind masters `data_dir` lacks for building the patch."""
    return source_paths(data_dir, PATCH_SOURCES)[1]


def patch_cmd(session, data_dir: str) -> list:
    """The command that builds the compatibility patch."""
    return python_cmd(REPO_ROOT / "convert.py", "--build-morrowind-patch", data_dir,
                      "--output-dir", session.out_root())


# ---------------------------------------------------------------------------
#  Shared menus
# ---------------------------------------------------------------------------

def menu_choices(cfg: dict) -> dict:
    """{"look"|"icons"|"chargen": (labels, current index, config values)}.

    A look or icon set whose art no registered install has is left out; classes and birthsigns
    list the converted games that have them.
    """
    have = available(EXPORT_DIR)
    built = resolve(EXPORT_DIR, cfg.get(MENU_STYLE_KEY), cfg.get(MENU_ICONS_KEY))
    out = {}
    for name, table, current in (("look", LOOKS, built[0]), ("icons", ICONS, built[1])):
        usable = [(value, label) for value, label, needs in table if needs is None or have[needs]]
        values = [v for v, _l in usable]
        out[name] = ([label for _v, label in usable], values.index(current) if current in values else 0, values)
    names = candidates(EXPORT_DIR)
    pick = chosen_source(EXPORT_DIR, names, cfg.get(CHARGEN_SOURCE_KEY))
    out["chargen"] = (names, names.index(pick) if pick in names else 0, names)
    return out
