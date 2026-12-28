"""The files each runtime mod ships, and whether a packaged folder still matches them.

Kept apart from `package_runtime_dll` so the GUI can check the packaged copies without importing the menu
generators that packaging needs.
"""

from pathlib import Path

from asset_convert.sources import source_registry
from asset_convert.ui.menu_art import ICON_SETS, STYLES, menu_index
from core.runtime_paths import RUNTIME_NAME, SIDECAR_DIR

REPO_ROOT = Path(__file__).resolve().parent.parent.parent

#: The mod every runtime DLL ships in; its old name, so a reinstall replaces the DLLs LegacyRuntime replaced.
MOD_NAME = "TESRuntime"

SRC_DIR = REPO_ROOT / "tes_runtime"

#: Where tes_runtime/build.bat puts every finished DLL.
DIST_DIR = SRC_DIR / "dist"

PLUGINS = Path("SKSE") / "Plugins"

#: The Morrowind dialogue window.
DIALOGUE_MENU = Path("Interface") / "morrowind_dialogue.swf"

#: The Morrowind persuasion and travel window, over either game's dialogue.
PERSUASION_MENU = Path("Interface") / "morrowind_persuasion.swf"

#: What the menus start with until the player picks otherwise; not an .ini, which an install never replaces.
MENU_DEFAULT = Path(SIDECAR_DIR) / "menu_default.txt"

#: Each gameplay choice of the converter's window: its config key, its default, and the ini lines of each value.
PLAY_CHOICES = {
    "wear": ("degradation", "converted", {"off": "[Condition]\nEnabled=0\nSkyrimWeapons=0\n",
                                          "converted": "[Condition]\nEnabled=1\nSkyrimWeapons=0\n",
                                          "all": "[Condition]\nEnabled=1\nSkyrimWeapons=1\n"}),
    "cap": ("skillCap", "on", {"on": "[CharacterSheet]\nSkillCap=1\n", "off": "[CharacterSheet]\nSkillCap=0\n"}),
    "markers": ("questMarkers", "off", {"on": "[QuestMarkers]\nEnabled=1\n", "off": "[QuestMarkers]\nEnabled=0\n"}),
}

#: The looks made of a game's own art, by the game whose install supplies it.
GAME_LOOKS = {"morrowind": "Morrowind.esm", "oblivion": "Oblivion.esm"}

#: The MCM page's script and its source, which ships beside the compiled copy (make_runtime_mcm.py).
MCM_SCRIPT = "LegacyRuntimeMCM"
MCM_SOURCE = SRC_DIR / "mcm" / f"{MCM_SCRIPT}.psc"

CREATURE_RUNTIME = ((DIST_DIR / "CreatureRuntime.dll", PLUGINS / "CreatureRuntime.dll"),)

HAVOK_WORLD_SIZE = (
    (DIST_DIR / "HavokWorldSize.dll", PLUGINS / "HavokWorldSize.dll"),
    (SRC_DIR / "havok_world_size" / "HavokWorldSize.ini",
     PLUGINS / "HavokWorldSize.ini"),
)

#: Mod name -> (required files, optional files), each file a (source, archive path) pair.
MODS = {
    MOD_NAME: (
        ((DIST_DIR / f"{RUNTIME_NAME}.dll", PLUGINS / f"{RUNTIME_NAME}.dll"),
         (DIST_DIR / "ArchiveLoader.dll", PLUGINS / "ArchiveLoader.dll"),
         (SRC_DIR / "legacy" / f"{RUNTIME_NAME}.ini", Path(SIDECAR_DIR) / f"{RUNTIME_NAME}.ini")),
        (*CREATURE_RUNTIME, *HAVOK_WORLD_SIZE, *((MCM_SOURCE.with_name(name), Path("Source") / "Scripts" / name)
           for name in (MCM_SOURCE.name, "LegacyRuntimeSmith.psc"))),
    ),
    "CreatureRuntime": (CREATURE_RUNTIME, ()),
    "HavokWorldSize": (HAVOK_WORLD_SIZE, ()),
}


def variant(arc: Path, style: str, icons: str = "") -> Path:
    """Menu movie `arc` as shipped in look `style`, and in icon set `icons` when it shows icons.

    See: docs/commentary/morrowind_runtime.md#menu-variants
    """
    return arc.with_name("-".join(filter(None, (arc.stem, style, icons))) + arc.suffix)


def game_looks_packaged(folder: Path, export_root) -> bool:
    """Whether the package under `folder` has the look of every game in GAME_LOOKS with a registered install."""
    return all((Path(folder) / variant(DIALOGUE_MENU, look)).is_file() for look, plugin in GAME_LOOKS.items()
               if source_registry.directory_for(export_root, plugin))


def play_choice(name: str, saved) -> str:
    """The value of PLAY_CHOICES' `name` for the config's `saved` one: the default when that is none of them."""
    _key, default, values = PLAY_CHOICES[name]
    return saved if saved in values else default


def menu_defaults(style: str, icons, asks: bool, signs: str, configured) -> str:
    """MENU_DEFAULT's text; `configured(key)` is the config. `Signs` only serves `choices_packaged`."""
    numbers = {"Style": menu_index(STYLES, style), "Icons": menu_index(ICON_SETS, icons), "ClassAndBirthsign": int(asks)}
    text = "[Menus]\n" + "".join(f"{key}={value}\n" for key, value in numbers.items()) + f"Signs={signs}\n"
    return text + "".join(values[play_choice(name, configured(key))] for name, (key, _d, values) in PLAY_CHOICES.items())


def choices_packaged(folder: Path, wanted: str) -> bool:
    """Whether the package under `folder` starts with the choices `wanted` (a `menu_defaults` text)."""
    path = Path(folder) / MENU_DEFAULT
    return path.is_file() and path.read_text("ascii").split() == wanted.split()


def _same_file(a: Path, b: Path) -> bool:
    """Same size and whole-second mtime (packaging copies with `copy2`); False when either is missing."""
    try:
        sa, sb = a.stat(), b.stat()
    except OSError:
        return False
    return sa.st_size == sb.st_size and int(sa.st_mtime) == int(sb.st_mtime)


def packaged_state(folder: Path, mod_name: str = MOD_NAME) -> list:
    """`(archive path, matches)` for every built source of `mod_name`, against its copy under `folder`."""
    required, optional = MODS[mod_name]
    return [(arc.as_posix(), _same_file(src, Path(folder) / arc))
            for src, arc in required + optional if src.is_file()]
