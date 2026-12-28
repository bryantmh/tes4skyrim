"""What the user's Skyrim loads: the plugin list, and the folders its files come from.

With Mod Organizer 2 the game's own Data folder and plugins.txt know nothing of the mods, so its profile answers.
See: docs/commentary/core_gui.md#mod-managers
"""

import os
from pathlib import Path

from core import settings_file
from core.gui.destinations import SKYRIM
from core.mo2 import find_mo2
from core.user_files import read_lines

#: Plugin file endings.
PLUGIN_ENDINGS = (".esm", ".esp", ".esl")


def managing_mo2(game=SKYRIM):
    """The MO2 instance the user's settings install `game`'s mods with, when its profile lists mods; else None."""
    settings = settings_file.load()
    if (settings.get("modManager") or "mo2") != "mo2":
        return None
    mo2 = find_mo2(settings.get(game.mo2_key, ""), game.instances)
    return mo2 if mo2 and (mo2.profile_dir() / "modlist.txt").is_file() else None


def plugins_txt(game=SKYRIM) -> list:
    """[(plugin, whether it is active)] in load order, from the MO2 profile's plugins.txt, else `game`'s own."""
    mo2 = managing_mo2(game)
    path = mo2.profile_dir() / "plugins.txt" if mo2 else None
    if path is None or not path.is_file():
        path = Path(os.environ.get("LOCALAPPDATA", "")) / game.profile / "plugins.txt"
    rows = {}
    for line in map(str.strip, read_lines(path)):
        name = line.lstrip("*").strip()
        if name and not line.startswith("#"):
            rows.setdefault(name, line.startswith("*"))
    return list(rows.items())


def _same(a, b) -> bool:
    """Whether two paths name one folder."""
    return os.path.normcase(os.path.realpath(a)) == os.path.normcase(os.path.realpath(b))


def data_folders(data_dir, game=SKYRIM) -> list:
    """The folders `game`, whose Data is `data_dir`, reads, winner first: MO2's mods when it runs it, then Data."""
    mo2 = managing_mo2(game)
    layered = mo2 is not None and mo2.data_dir() and _same(mo2.data_dir(), data_dir)
    return [*(mo2.folders() if layered else ()), Path(data_dir)]


def plugin_files(folders: list) -> dict:
    """{lowercased name: path} of every plugin in `folders` (winner first)."""
    found = {}
    for folder in folders:
        with os.scandir(folder) as entries:
            for entry in entries:
                if entry.name.lower().endswith(PLUGIN_ENDINGS) and entry.is_file():
                    found.setdefault(entry.name.lower(), entry.path)
    return found
