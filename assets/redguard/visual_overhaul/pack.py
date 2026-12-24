"""Zip the built overhaul into the pack a Redguard conversion downloads, and pin it.

What is made from Skyrim's own meshes stays out of the zip: each player's conversion makes it.
Writes `redguard_overhaul/redguard_overhaul.zip` and its pin, `tes4_export/redguard_overhaul.json`, taking the next
release name when the pinned one already carries another pack. The push of the commit holding the pin uploads the zip
(`tools/release/release_packs.py`). See: docs/commentary/assets_redguard_visual_overhaul.md#choosing
"""
import hashlib
import json
from pathlib import Path
import sys
import zipfile

SOURCE = Path(__file__).resolve().parent
sys.path[:0] = [str(SOURCE.parents[2]), str(SOURCE)]

from overhaul_build import OUTPUT
from tes4_export.redguard_overhaul import REPEATS, pack_path, write_record
from tes4_export.redguard_swaps import is_swap, write_swaps
from tools.release.release_packs import record_pack

#: Every member's date, so equal files give an equal zip.
ZIP_DATE = (1998, 10, 31, 0, 0, 0)


def held_once(names, files):
    """{path: the member with the same bytes} for every texture but the first of its kind."""
    first, out = {}, {}
    for name, path in zip(names, files):
        if name.startswith("textures/"):
            member = first.setdefault(hashlib.sha256(path.read_bytes()).digest(), name)
            if member != name:
                out[name] = member
    return out


def main():
    """Zip, pin, and record the output folder as this pack's."""
    files = sorted(p for part in ("meshes", "textures") for p in (OUTPUT / part).rglob("*")
                   if p.is_file() and not is_swap(p.relative_to(OUTPUT).as_posix()))
    names = [p.relative_to(OUTPUT).as_posix().lower() for p in files]
    if not any(name.startswith("meshes/") for name in names):
        raise SystemExit(f"{OUTPUT} holds no models: build the families first")
    target = pack_path()
    target.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as pack:
        same = held_once(names, files)
        pack.writestr(zipfile.ZipInfo(REPEATS, ZIP_DATE), json.dumps(same, indent=1), zipfile.ZIP_DEFLATED)
        for name, path in zip(names, files):
            if name not in same:
                pack.writestr(zipfile.ZipInfo(name, ZIP_DATE), path.read_bytes(), zipfile.ZIP_DEFLATED)
    record_pack(target.stem)
    write_record(OUTPUT, {*names, *write_swaps(OUTPUT, OUTPUT.parent / "Redguard.esm")})


if __name__ == "__main__":
    main()
