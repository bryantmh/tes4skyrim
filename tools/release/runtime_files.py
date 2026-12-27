"""The files each runtime mod ships, and whether a packaged folder still matches them.

Kept apart from `package_runtime_dll` so the GUI can check the packaged copies without importing the menu
generators that packaging needs.
"""

from pathlib import Path

from asset_convert.sources import source_registry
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
