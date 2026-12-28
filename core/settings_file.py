"""conversion_config.json: the settings of this install, read the same way by the window and by every step.

A setting whose value has the wrong type (a hand edit, a damaged file) reads as never set, so its default applies.
See: docs/commentary/core_gui.md#damaged-files
"""

from core import json_files
from output_layout import DATA_ROOT

#: The settings file of this install.
SETTINGS_FILE = DATA_ROOT / "conversion_config.json"
#: The type each setting must have; one not listed is left to its reader.
TYPES = {
    **dict.fromkeys(("tes4DataPath", "tes5DataPath", "enderalDataPath", "outputDir", "mo2Path",
                     "vortex.staging", "mo2PathEnderal", "vortex.stagingEnderal", "installGame", "navmeshPinsDir",
                     "redguardSource", "remasterPath", "theme", "modManager", "lastGame", "morrowindSource",
                     "redguardModels", "menuStyle", "menuIcons", "chargenSource", "chargenMenus",
                     "morrowindThrowAnims", "sourceEncoding", "twoSidedCollision"), str),
    **dict.fromkeys(("files", "masterPlugins", "neverMasterPlugins", "recentGames"), list),
    "itemModels": (str, dict), "remasterGroups": (list, dict),
    **dict.fromkeys(("modGames", "lodChoice", "playIn"), dict),
}


def usable(settings: dict) -> dict:
    """`settings` without the values whose type is wrong (`TYPES`; a list must hold only text)."""
    return {key: value for key, value in settings.items()
            if key not in TYPES or (isinstance(value, TYPES[key])
                                    and (not isinstance(value, list) or all(isinstance(v, str) for v in value)))}


def load(path=None) -> dict:
    """The settings in `path` (this install's file when None); {} when there are none to read."""
    return usable(json_files.read_object(path or SETTINGS_FILE))
