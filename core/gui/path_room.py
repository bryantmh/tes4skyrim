"""Whether a conversion's files fit in Windows' limit on a full path, asked about before the conversion starts.

See: docs/commentary/core_gui.md#path-room
"""

import ctypes
import ntpath
import sys
from pathlib import Path

from core.gui.config import EXPORT_DIR

#: The most characters a full path may have on a PC whose long-path switch is off, as Windows ships it.
WINDOWS_LIMIT = 259
#: The parts of the converted paths that are the same for every plugin; the names in them are added.
ANIMATED = r"meshes\\_behavior\.hkx.xml"
CREATURE = r"meshes\animationsetdata\_projectdata\_project.txt"
BEHAVIOR = r"meshes\actors\\\\behaviors\_behavior.amd64tmp.hkx"
GRAPH = r"SKSE\Plugins\CreatureRuntime\behavior\\actors\character\_1stperson\behaviors\1hm_locomotion.hkx.objects.hkx"
#: Characters in a creature's name when the plugin's own assets do not show it (Morrowind's longest has 19).
CREATURE_NAME = 20


def limited() -> bool:
    """Whether this process is held to `WINDOWS_LIMIT`: Windows' switch is off, or the program does not ask for it."""
    return sys.platform == "win32" and not ctypes.WinDLL("ntdll").RtlAreLongPathsEnabled()


def longest(folder: str, names, masters=()) -> tuple:
    """(characters below the export folder, characters below the output folder) converting a plugin can need.

    `folder` holds the plugin, `names` are its assets' stored paths, `masters` its masters. The second is an upper bound.
    """
    stem = ntpath.splitext(folder)[0]
    game = max(len(ntpath.splitext(name)[0]) for name in masters or [folder])
    creature, out = CREATURE_NAME, [len(GRAPH) + len(stem)]
    for rel in names:
        parts = rel.replace("/", "\\").split("\\")
        name = ntpath.splitext(parts[-1])[0]
        if len(parts) > 3 and [p.lower() for p in parts[:2]] == ["meshes", "creatures"]:
            creature = max(creature, len(parts[2]))
        elif rel.lower().endswith(".nif"):
            out.append(len(ANIMATED) + game + len(rel) - len("meshes\\") - len(".nif") + len(name))
    own = game + len(stem) + creature
    out += [len(CREATURE) + 2 * own, len(BEHAVIOR) + 2 * own]
    return len(folder) + 1 + max(map(len, names), default=0), len(folder) + 1 + max(out)


def too_deep(needs: dict, out_root) -> str:
    """Why some files of a conversion would not fit, or ""; `needs` is {plugin: `longest`'s answer}."""
    if not limited():
        return ""
    roots = (EXPORT_DIR, out_root)
    over = [(len(str(root)) + 1 + need - WINDOWS_LIMIT, plugin, root)
            for plugin, both in needs.items() for root, need in zip(roots, both)]
    extra, plugin, root = max(over, key=lambda item: item[0], default=(0, "", ""))
    if extra <= 0:
        return ""
    inside = Path(root).is_relative_to(Path(EXPORT_DIR).parent)
    fix = r"Move TESRACT to a short folder such as C:\TESRACT" if inside else "Choose a shorter output folder in Dependencies"
    return (f"{'TESRACT' if inside else 'The output folder'} is too many folders deep. Windows allows {WINDOWS_LIMIT} characters "
            f"for a file's full path, and some of {plugin}'s files may need {extra} more, so they would be missing from the "
            f"game. {fix}, then convert.")
