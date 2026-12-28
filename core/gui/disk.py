"""Free disk space: asked about before a conversion that may not fit, named after a run that filled the disk.

See: docs/commentary/core_gui.md#disk-space
"""

import shutil
from pathlib import Path

from output_layout import DATA_ROOT

GB = 1024 ** 3
#: GB a whole game's converted files and its export need; Oblivion, the largest, was measured at 12.5 and 3.6.
GAME_NEEDS = (15, 5)
#: GB any other conversion needs, for its converted files and its export.
MOD_NEEDS = (2, 1)
#: A failed run with less than this free, in GB, failed because the disk is full.
FULL = 0.5


def free_gb(path) -> float:
    """GB free on the drive `path` is (or will be) on; infinite when Windows does not say."""
    probe = Path(path)
    while not probe.exists() and probe.parent != probe:
        probe = probe.parent
    try:
        return shutil.disk_usage(probe).free / GB
    except OSError:
        return float("inf")


def too_little(out_root, whole_game: bool) -> str:
    """Why the conversion may not fit, for the question before it starts, or ""; both needs add up on one drive."""
    out_need, export_need = GAME_NEEDS if whole_game else MOD_NEEDS
    same = Path(out_root).resolve().drive.lower() == Path(DATA_ROOT).resolve().drive.lower()
    needs = [(out_root, out_need + export_need)] if same else [(out_root, out_need), (DATA_ROOT, export_need)]
    for folder, need in needs:
        free = free_gb(folder)
        if free < need:
            return (f"Only {free:.1f} GB is free for {folder}, and {'a whole game' if whole_game else 'this'} can need "
                    f"{need} GB. Free some space first, or choose another output folder in Dependencies.")
    return ""


def full_text(out_root) -> str:
    """The line that explains a failed run when a drive it writes to is full, or ""."""
    full = next((folder for folder in (out_root, DATA_ROOT) if free_gb(folder) < FULL), None)
    return f"  The disk is full ({full}). Free some space, then convert again; finished steps are kept." if full else ""
