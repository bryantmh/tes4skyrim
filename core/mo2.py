"""Mod Organizer 2 on this PC: which instance manages a game, and its mods, profile and game folder.

See: docs/commentary/core_gui.md#mod-managers
"""

import os
from pathlib import Path

from core.user_files import qt_value, read_ini, read_lines

try:
    import winreg
except ImportError:
    winreg = None

#: MO2's program and settings file names.
EXE, INI = "ModOrganizer.exe", "ModOrganizer.ini"
#: What MO2 calls the games the converted mods run on, in the order an instance is chosen for them.
GAMES = ("skyrim special edition", "skyrim vr")
#: SKSE's program, and the title MO2 gives it when the instance's list of programs lacks it.
SKSE_EXE, SKSE_TITLE = "skse64_loader.exe", "SKSE"
#: Where MO2 records the global instance it last opened.
_INSTANCE_KEY = r"Software\Mod Organizer Team\Mod Organizer"

# ---------------------------------------------------------------------------
#  One instance
# ---------------------------------------------------------------------------


class Mo2:
    """One MO2 instance: where its mods and profile are, and how to start it."""

    def __init__(self, instance_dir, exe):
        """Read the instance's ini."""
        self.dir = Path(instance_dir)
        self.exe = Path(exe) if exe else None
        ini = read_ini(self.dir / INI)
        general, settings = ini.get("general", {}), ini.get("settings", {})
        self.game = qt_value(general.get("gamename", ""))
        self.game_dir = qt_value(general.get("gamepath", ""))
        self.profile = qt_value(general.get("selected_profile", "")) or "Default"
        base = Path(qt_value(settings.get("base_directory", "")) or self.dir)
        self.mods = self._dir(settings.get("mod_directory"), base, "mods")
        self.profiles = self._dir(settings.get("profiles_directory"), base, "profiles")
        self.overwrite = self._dir(settings.get("overwrite_directory"), base, "overwrite")
        self.portable = (self.dir / EXE).is_file()
        self.programs = ini.get("customexecutables", {})

    @staticmethod
    def _dir(raw, base: Path, default: str) -> Path:
        """A folder setting with %BASE_DIR% expanded, or base/default."""
        value = qt_value(raw).replace("%BASE_DIR%", str(base))
        return Path(value) if value else base / default

    def describe(self) -> str:
        """Where this instance is and which profile it uses."""
        return f'{self.dir} · profile "{self.profile}"'

    def skse_title(self) -> str:
        """The title this instance starts SKSE under (MO2 names it per game)."""
        found = [key for key, raw in self.programs.items()
                 if key.endswith("binary") and qt_value(raw).lower().endswith(SKSE_EXE)]
        titles = [qt_value(self.programs.get(key[:-len("binary")] + "title", "")) for key in found]
        return next(filter(None, titles), SKSE_TITLE)

    def profile_dir(self) -> Path:
        """The selected profile's folder."""
        return self.profiles / self.profile

    def data_dir(self) -> str:
        """The Data folder of the game this instance starts, or "" when it is not there."""
        data = os.path.join(self.game_dir, "Data") if self.game_dir else ""
        return data if data and os.path.isdir(data) else ""

    def folders(self) -> list:
        """The folders laid over Data, winner first: Overwrite, then the profile's switched-on mods."""
        names = [line[1:].strip() for line in read_lines(self.profile_dir() / "modlist.txt") if line.startswith("+")]
        return [folder for folder in (self.overwrite, *(self.mods / name for name in names)) if folder.is_dir()]

# ---------------------------------------------------------------------------
#  Finding the instance
# ---------------------------------------------------------------------------


def _user_value(key_path: str, name: str) -> str:
    """One text value of the user's registry, or ""."""
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key_path) as key:
            return str(winreg.QueryValueEx(key, name)[0])
    except (OSError, AttributeError):
        return ""


def nxm_handler() -> str:
    """The program registered for Nexus download links (MO2's nxmhandler or Vortex), or ""."""
    command = _user_value(r"Software\Classes\nxm\shell\open\command", "")
    parts = command.split('"')
    return parts[1] if command.startswith('"') and len(parts) > 1 else command.split(" ")[0]


def _registered_exe() -> str:
    """ModOrganizer.exe beside the nxm handler MO2 registers, or ""."""
    handler = nxm_handler()
    candidate = Path(handler).with_name(EXE) if handler else None
    return str(candidate) if candidate and candidate.is_file() else ""


def _instance_rank(mo2: Mo2, current: str, games: tuple) -> tuple:
    """Sorts a PC's instances: by the order of `games`, and the one MO2 last opened before the others."""
    game = next((i for i, name in enumerate(games) if name in mo2.game.lower()), len(games))
    return game, mo2.dir.name.lower() != current.lower(), mo2.dir.name.lower()


def find_mo2(saved: str = "", games: tuple = GAMES):
    """The MO2 instance managing one of `games` (Skyrim's names), or None.

    `saved` is a folder the user picked: an instance's own folder is used as it is, an MO2 install's names the
    program. Otherwise the program comes from MO2's nxm handler, and the instance from its folder (a portable one)
    or %LOCALAPPDATA%/ModOrganizer.
    """
    registered = _registered_exe()
    exe = str(Path(saved) / EXE) if saved and (Path(saved) / EXE).is_file() else registered
    if saved and (Path(saved) / INI).is_file():
        return Mo2(saved, exe)
    found = [Mo2(Path(exe).parent, exe)] if exe and Path(exe).with_name(INI).is_file() else []
    root = Path(os.environ.get("LOCALAPPDATA", "")) / "ModOrganizer"
    found += [Mo2(ini.parent, exe) for ini in (root.glob("*/" + INI) if root.is_dir() else ())]
    current = _user_value(_INSTANCE_KEY, "CurrentInstance")
    ranked = sorted((_instance_rank(mo2, current, games), i) for i, mo2 in enumerate(found))
    return found[ranked[0][1]] if ranked and ranked[0][0][0] < len(games) else None
