"""The Morrowind switches, with no toolkit: the mode every Morrowind plugin converts in, the
Morroblivion compatibility patch that mode needs, whose animations the thrown weapons play, and the
menus every converted game shares.

The export stage reads the mode from `conversion_config.json`. Morroblivion needs Morrowind_ob.esm
converted first, and its compatibility patch, built from the converted Morroblivion and the Morrowind
Data Files; the hybrid needs Morrowind_ob.esm only exported, which choosing it does in one click.
See: docs/commentary/tes4_export_morrowind.md#masters
"""

import os

from asset_convert.havok.thrown_source import (THROW_ANIMS_KEY, THROW_MORROWIND, THROW_NEW_VEGAS,
                                               has_thrown_weapons, new_vegas_archive)
from asset_convert.sources import source_registry
from asset_convert.ui.menu_art import (AUTOMATIC, CHARGEN_MENUS_KEY, CHARGEN_OFF, ICONS_FALLOUT, ICONS_MORROWIND,
                                       ICONS_OBLIVION, ICONS_SKYRIM, ICONS_SKYRIM_BLUE, MENU_ICONS_KEY, MENU_STYLE_KEY,
                                       STYLE_FALLOUT_AMBER, STYLE_FALLOUT_GREEN, STYLE_FALLOUT_WHITE,
                                       STYLE_MORROWIND, STYLE_OBLIVION, STYLE_SKYRIM, buildable, resolve)
from core import gauntlet_option
from core.chargen_source import CHARGEN_SOURCE_KEY, SETS, chosen_set
from core.python_cmd import python_cmd
from convert_cli import PATCH_STEPS
from core.gui.config import EXPORT_DIR, REPO_ROOT, STEPS
from core.plugin_masters import get_masters_from_binary
from core.morrowind_options import MORROWIND_SOURCE_KEY, SOURCE_HYBRID, SOURCE_MORROBLIVION, SOURCE_VANILLA
from tools.release.runtime_files import PLAY_CHOICES, menu_defaults, play_choice
from tes4_export.morroblivion import MORROBLIVION_PREFIX, morroblivion_exports
from version import forget_step
from tes4_export.morrowind_patch import PATCH_NAME, PATCH_SOURCES, patch_exists, source_dir, source_paths

#: The modes in the order offered: (key, name, what it converts, what it needs).
MODES = (
    (SOURCE_VANILLA, "Vanilla",
     "Morrowind exactly as authored.",
     ""),
    (SOURCE_MORROBLIVION, "Morroblivion",
     "Builds a compatibility patch so any Morrowind mod can work with Morroblivion",
     "Needs Morrowind_ob.esm converted first."),
    (SOURCE_HYBRID, "Hybrid",
     "Morrowind as authored, with a selection of Morroblivion's assets and records added.",
     "Needs Morrowind_ob.esm exported first."),
)
#: The plugin whose export hybrid mode borrows Morroblivion's assets from.
MORROBLIVION_ESM = "Morrowind_ob.esm"
#: What has to be done before a mode that borrows from it can be used.
EXPORT_FIRST = f"Export {MORROBLIVION_ESM}"
#: The mode the menus mark as recommended.
RECOMMENDED = SOURCE_HYBRID
#: conversion_config.json key: True once the user answered the mode question in this GUI.
MODE_ASKED_KEY = "morrowindModeAsked"

#: The first-time question, the second one's name, then the menu's name and the notes at the bottom of the two menus.
ASK_TITLE = "How should Morrowind be converted?"
THROW_TITLE = "Thrown weapons"
MENU = "Conversion"
MENU_NOTE = "A change converts every Morrowind plugin again."
THROW_NOTE = "A change converts the creatures and animations of the plugins with thrown weapons again."

#: The name of each menu look, and of each icon set, by config value; the MCM page uses the same names.
LOOKS = {STYLE_MORROWIND: "Morrowind", STYLE_OBLIVION: "Oblivion", STYLE_SKYRIM: "Skyrim",
         STYLE_FALLOUT_GREEN: "Fallout 3 (green)", STYLE_FALLOUT_AMBER: "New Vegas (amber)",
         STYLE_FALLOUT_WHITE: "Fallout (white)", AUTOMATIC: "Automatic"}
ICONS = {ICONS_MORROWIND: "Morrowind", ICONS_OBLIVION: "Oblivion", ICONS_FALLOUT: "Fallout",
         ICONS_SKYRIM: "Skyrim (gray)", ICONS_SKYRIM_BLUE: "Skyrim (blue)",
         AUTOMATIC: "Automatic"}
#: Which config key each shared-menu choice is saved under.
MENU_KEYS = {"look": MENU_STYLE_KEY, "icons": MENU_ICONS_KEY, "signs": CHARGEN_SOURCE_KEY, "ask": CHARGEN_MENUS_KEY,
             "gauntlets": gauntlet_option.CONFIG_KEY, "skyrim_gauntlets": gauntlet_option.SKYRIM_KEY,
             **{name: key for name, (key, _default, _values) in PLAY_CHOICES.items()}}
#: Each gameplay choice's options by config value, in the order shown.
PLAY_OPTIONS = {"wear": {"off": "Off", "converted": "Converted games", "all": "Skyrim too"},
                "cap": {"on": "Yes", "off": "No"}, "markers": {"on": "Yes", "off": "No"}}
#: Whether every game asks a new character for a class and a birthsign: (labels, config values).
ASKS = (["Yes", "No"], ["on", CHARGEN_OFF])
#: Whether gauntlets are worn as a pair or one per hand: (labels, config values).
GAUNTLETS = (["Pairs", "Left and right"], [False, True])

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
    """Whether mode `key` loads `plugin`: the compatibility patch and Morroblivion's own plugins only in
    Morroblivion mode, where they replace Morrowind's masters (no mode chosen yet loads Morroblivion's)."""
    name = plugin.lower()
    if name == PATCH_NAME.lower():
        return needs_patch(key)
    if name.startswith(MORROBLIVION_PREFIX):
        return key is None or needs_patch(key)
    return not mode_skips(key, plugin)


def mode_decides(key, plugin: str) -> bool:
    """Whether mode `key` alone settles if `plugin` loads: Morrowind's masters, Morroblivion's and the patch."""
    name = plugin.lower()
    return key is not None and (name == PATCH_NAME.lower() or name.startswith(MORROBLIVION_PREFIX)
                                or name in {p.lower() for p in PATCH_SOURCES})


def mode_options(_cfg: dict, asking: bool = False) -> list:
    """Each mode as a ModeOpt row. One whose Morroblivion export is missing can still be picked while `asking`, whose
    button exports it (`first_step`); in the menu it has that button itself. Without Morroblivion both offer to locate it.
    """
    converted = morroblivion_converted()
    found = converted or bool(morroblivion_dir())
    rows = []
    for key, name, lines, need in MODES:
        ready = converted or not needs_morroblivion(key) or (found and asking)
        rows.append({"key": key, "name": name, "lines": lines, "ok": ready, "tag": "Recommended" if key == RECOMMENDED else "",
                     "need": "" if ready else need if found else f"{MORROBLIVION_ESM} was not found on this PC",
                     "action": "" if ready else f"{EXPORT_FIRST} and select" if found else f"Locate {MORROBLIVION_ESM}"})
    return rows


def first_step(index: int) -> str:
    """What the first-time question's button does before it selects the mode at `index`, or ""."""
    return EXPORT_FIRST if needs_morroblivion(MODES[index][0]) and not morroblivion_converted() else ""


# ---------------------------------------------------------------------------
#  Thrown weapons' animations
# ---------------------------------------------------------------------------

#: The thrown-weapon choices in the order offered: (config value, name, what it plays).
THROWS = (
    (THROW_NEW_VEGAS, "New Vegas", "New Vegas's throwing-knife animations."),
    (THROW_MORROWIND, "Morrowind", "Morrowind's authored animations."),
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
    need = {THROW_NEW_VEGAS: "" if found else "Needs Fallout: New Vegas installed and added as a game.",
            THROW_MORROWIND: ""}
    return [{"key": k, "name": n, "lines": lines, "need": need[k], "ok": found or k != THROW_NEW_VEGAS,
             "tag": "Recommended" if k == THROW_NEW_VEGAS and found else "", "action": ""} for k, n, lines in THROWS]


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
    """True when Morrowind_ob.esm has been exported."""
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


def patch_items(session, data_dir: str) -> list:
    """`RunView.start_commands`' items for building the compatibility patch: its steps, in its one command."""
    cmd = python_cmd(REPO_ROOT / "convert.py", "--build-morrowind-patch", data_dir, "--output-dir", session.out_root())
    return [(label.split(". ", 1)[-1], cmd, key, [PATCH_NAME]) for key, _flag, label, *_r in STEPS
            if key.rstrip("_") in PATCH_STEPS]


def morroblivion_dir() -> str:
    """The registered Data folder holding Morrowind_ob.esm (the Oblivion install's, usually), or ""."""
    return source_registry.directory_for(str(EXPORT_DIR), MORROBLIVION_ESM) or ""


def add_morroblivion_dir(picked: str) -> str:
    """Register the Data folder of the Morrowind_ob.esm the user picked; that folder."""
    folder = os.path.dirname(picked)
    source_registry.add_directory(str(EXPORT_DIR), folder)
    return folder


def export_item(session, data_dir: str) -> tuple:
    """`RunView.start_commands`' item exporting Morrowind_ob.esm from `data_dir`, with its masters that have no export
    yet: all that hybrid mode and the compatibility patch read. See: docs/commentary/tes4_export_morrowind.md#hybrid-mode"""
    masters = [m for m in get_masters_from_binary(os.path.join(data_dir, MORROBLIVION_ESM))
               if not source_registry.record_dir(str(EXPORT_DIR), m).is_dir()]
    cmd = python_cmd(REPO_ROOT / "convert.py", "-f", *masters, MORROBLIVION_ESM, "--export-only",
                     "--data-dir", data_dir, "--output-dir", session.out_root())
    return EXPORT_FIRST, cmd, "export", [*masters, MORROBLIVION_ESM]


# ---------------------------------------------------------------------------
#  Shared menus
# ---------------------------------------------------------------------------

def menu_choices(cfg: dict) -> dict:
    """{a name of MENU_KEYS: (labels, current index, config values)}.

    A look or icon set whose art no registered install has is left out; with several there is Automatic too, first.
    """
    styles, sets = buildable(EXPORT_DIR)
    look, icons = resolve(EXPORT_DIR, cfg.get(MENU_STYLE_KEY), cfg.get(MENU_ICONS_KEY))
    out = {}
    for name, labels, values, current in (("look", LOOKS, styles, look), ("icons", ICONS, sets, icons)):
        values = [AUTOMATIC, *values] if len(values) > 1 else list(values)
        out[name] = ([labels[v] for v in values], values.index(current) if current in values else 0, values)
    signs = list(SETS)
    out["signs"] = ([name.capitalize() for name in signs], signs.index(chosen_set(cfg.get(CHARGEN_SOURCE_KEY))), signs)
    out["ask"] = (ASKS[0], int(cfg.get(CHARGEN_MENUS_KEY) == CHARGEN_OFF), ASKS[1])
    for name in ("gauntlets", "skyrim_gauntlets"):
        out[name] = (GAUNTLETS[0], int(cfg.get(MENU_KEYS[name]) is True), GAUNTLETS[1])
    for name, options in PLAY_OPTIONS.items():
        values = list(options)
        out[name] = (list(options.values()), values.index(play_choice(name, cfg.get(MENU_KEYS[name]))), values)
    return out


def wanted_defaults(cfg: dict) -> str:
    """The menu choices a package made now would start with (`runtime_files.menu_defaults`)."""
    look, icons = resolve(EXPORT_DIR, cfg.get(MENU_STYLE_KEY), cfg.get(MENU_ICONS_KEY))
    return menu_defaults(look, icons, cfg.get(CHARGEN_MENUS_KEY) != CHARGEN_OFF, chosen_set(cfg.get(CHARGEN_SOURCE_KEY)),
                         cfg.get)
