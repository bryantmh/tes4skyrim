"""Zip the built overhaul into the packs a Redguard conversion downloads, and pin them.

What is made from Skyrim's own meshes stays out: each player's conversion makes it. Writes `redguard_overhaul/<part>.zip`
and its pin, `tes4_export/<part>.json`, for each of PARTS, taking the next release name when the pinned one already
carries another pack. The push of the commit holding the pins uploads the zips
(`tools/release/release_packs.py`). See: docs/commentary/assets_redguard_visual_overhaul.md#choosing
"""
import hashlib
import json
from pathlib import Path
import sys
import zipfile

SOURCE = Path(__file__).resolve().parent
sys.path[:0] = [str(SOURCE.parents[2]), str(SOURCE)]

from asset_convert.sources import output_files
from overhaul_build import OUTPUT
from tes4_export.redguard_lighting import is_lit_candle, write_lit_candles
from tes4_export.redguard_overhaul import REPEATS
from tes4_export.redguard_pack import PACK_PINS, pack_path, part_of, write_record
from tes4_export.redguard_performers import GRAPH_FOLDER, PERFORMERS, without_borrowed, write_performers
from tes4_export.redguard_swaps import is_swap, write_swaps
from tes4_export.redguard_wardrobe import FOLDER as WORN, as_packed
from tools.release.release_packs import record_pack

#: Every member's date, so equal files give an equal zip.
ZIP_DATE = (1998, 10, 31, 0, 0, 0)
#: The licenses the packs carry, by the name each has there.
LICENSES = {"licenses/ProcThreeTree.txt": SOURCE / "grass" / "LICENSE.txt"}


def held_once(names, files):
    """{path: the member with the same bytes} for every texture but the first of its kind."""
    first, out = {}, {}
    for name, path in zip(names, files):
        if name.startswith("textures/"):
            member = first.setdefault(hashlib.sha256(output_files.read_source(path)).digest(), name)
            if member != name:
                out[name] = member
    return out


def member(name, raw):
    """The bytes of the file `name` as the pack holds them, None for one that stays out of it."""
    if name.startswith(f"meshes/{WORN}/") and name.endswith(".nif"):
        return as_packed(name, raw)
    return without_borrowed(raw) if Path(name).stem in PERFORMERS else raw


def write_part(pin, files, same):
    """Zip the part `pin` names: its share of `files` ({name: path}), and of the paths `same` lists as repeats."""
    target, part = pack_path(pin), pin.stem
    target.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as pack:
        own = {name: held for name, held in same.items() if part_of(name) == part}
        members = [(REPEATS, json.dumps(own, indent=1))]
        members += [(name, path.read_bytes()) for name, path in LICENSES.items()]
        for name, raw in members:
            pack.writestr(zipfile.ZipInfo(name, ZIP_DATE), raw, zipfile.ZIP_DEFLATED)
        for name, path in files.items():
            raw = None if name in same or part_of(name) != part else member(name, output_files.read_source(path))
            if raw is not None:
                pack.writestr(zipfile.ZipInfo(name, ZIP_DATE), raw, zipfile.ZIP_DEFLATED)


def main():
    """Zip, pin, and record the output folder as these packs'."""
    output_files.unpack(OUTPUT / "meshes")
    held = {f"{part}/{rel}".replace(chr(92), "/"): source for part in ("meshes", "textures")
            for rel, source in output_files.files_under(OUTPUT / part).items()}
    names = sorted((n for n in held if GRAPH_FOLDER.lower() not in n and not is_swap(n) and not is_lit_candle(n)), key=lambda n: n.split("/"))
    files = [held[name] for name in names]
    if not any(name.startswith("meshes/") for name in names):
        raise SystemExit(f"{OUTPUT} holds no models: build the families first")
    same = held_once(names, files)
    for pin in PACK_PINS:
        write_part(pin, dict(zip(names, files)), same)
        record_pack(pin.stem)
    write_record(OUTPUT, {*names, *write_swaps(OUTPUT, OUTPUT.parent / "Redguard.esm"), *write_performers(OUTPUT),
                          *write_lit_candles(OUTPUT)})


if __name__ == "__main__":
    main()
