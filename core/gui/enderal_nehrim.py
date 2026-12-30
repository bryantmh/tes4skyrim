"""Nehrim by Enderal's leveling, with its painted map: the files that install into Enderal with the converted Nehrim, as part of its mod.

They need Enderal's records, so Skyrim's share of the mod leaves them out. An install builds them when they are
missing or out of date; there is nothing to choose. See: docs/commentary/enderal.md#progression
"""

import hashlib
import subprocess
from dataclasses import replace

from core.gui.config import REPO_ROOT
from core.gui.destinations import ENDERAL
from core.gui.install_mods import NEHRIM_IN_ENDERAL, Mod
from core.python_cmd import python_cmd
from core.subprocess_flags import POPEN_FLAGS
from output_layout import ledger_file

#: The converted plugin the files are for, and the plugin among them.
PLUGIN, PROGRESSION = "Nehrim.esm", "NehrimEnderalProgression.esp"
#: Raise when tools/release/make_enderal_nehrim_esp.py writes something else from the same inputs.
VERSION = 2
#: The ledger file naming what the files were built from.
STAMP_NAME = "enderal_nehrim.txt"


def for_game(mod: Mod, game) -> Mod:
    """`mod`, with Nehrim's leveling files and a zip of its own when it is the converted Nehrim going into Enderal."""
    if game is not ENDERAL or mod.name != PLUGIN:
        return mod
    return replace(mod, extra=mod.folder.with_name(NEHRIM_IN_ENDERAL), zip=mod.zip.with_name(f"{mod.name} ({game.label}).zip"))


def _inputs(mod: Mod) -> str:
    """A fingerprint of what the files are built from: their sources, the converted Nehrim.esm and its LOD's grid."""
    made = hashlib.sha1(str(VERSION).encode())
    for path in sorted((REPO_ROOT / "EnderalNehrim").rglob("*.psc")):
        made.update(path.read_bytes())
    grid = mod.folder.with_name("AutoConvertLOD") / "LODSettings" / "NehrimWorldspace.lod"
    made.update(grid.read_bytes() if grid.is_file() else b"")
    stat = (mod.folder / PLUGIN).stat()
    return f"{made.hexdigest()}:{stat.st_size}:{stat.st_mtime_ns}"


def stale(mod: Mod) -> bool:
    """Whether `mod` installs with leveling files that are missing or out of date."""
    if mod.extra is None:
        return False
    stamp = ledger_file(mod.extra, STAMP_NAME)
    return not ((mod.extra / PROGRESSION).is_file() and stamp.is_file() and stamp.read_text(encoding="utf-8") == _inputs(mod))


def refresh(mod: Mod, log) -> None:
    """Build the leveling files `mod` installs with when they are stale; raises when that fails."""
    if not stale(mod):
        return
    log("Building Nehrim's leveling for Enderal")
    inputs, stamp = _inputs(mod), ledger_file(mod.extra, STAMP_NAME)
    done = subprocess.run(python_cmd(REPO_ROOT / "tools" / "release" / "make_enderal_nehrim_esp.py", "--outdir", mod.extra,
                                     "--nehrim-esm", mod.folder / PLUGIN),
                          cwd=REPO_ROOT, capture_output=True, encoding="utf-8", errors="replace", **POPEN_FLAGS)
    for line in (done.stdout + done.stderr).splitlines():
        log(line)
    if done.returncode:
        raise RuntimeError("Nehrim's leveling for Enderal could not be built: see the log.")
    stamp.parent.mkdir(parents=True, exist_ok=True)
    stamp.write_text(inputs, encoding="utf-8")
