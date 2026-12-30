"""Zip what changed in the built overhaul into the patch a Redguard conversion downloads, and pin it.

Writes `redguard_overhaul/redguard_overhaul_patch.zip`, every file that differs from the released PARTS, and its pin.
`--whole` makes PARTS anew and empties the patch: everyone then downloads all of it again. What is made from Skyrim's
own meshes stays out: each player's conversion makes it. The push of the commit holding the pins uploads the zips
(`tools/release/release_packs.py`). See: docs/commentary/assets_redguard_visual_overhaul.md#patch
"""
import argparse
import hashlib
import json
from pathlib import Path
import sys
import zipfile
import zlib

SOURCE = Path(__file__).resolve().parent
sys.path[:0] = [str(SOURCE.parents[2]), str(SOURCE)]

from asset_convert.sources import output_files
from core.heavy_lock import hold_heavy_lock
from core.worker_budget import io_map
from overhaul_build import OUTPUT
from tes4_export.redguard_groups import PERFORMERS
from tes4_export.redguard_lighting import is_lit_candle, write_lit_candles
from tes4_export.redguard_overhaul import REMOVED, REPEATS, repeats
from tes4_export.redguard_pack import PACK_PINS, PATCH, fetch_packs, pack_path, part_of, write_record
from tes4_export.redguard_performers import GRAPH_FOLDER, without_borrowed, write_performers
from tes4_export.redguard_swaps import is_swap, write_swaps
from tes4_export.redguard_wardrobe import FOLDER as WORN, as_packed
from tools.release.release_packs import record_pack

#: Every member's date, so equal files give an equal zip.
ZIP_DATE = (1998, 10, 31, 0, 0, 0)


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
    return without_borrowed(raw) if Path(name).stem.upper() in PERFORMERS else raw


def write_part(pin, files, same):
    """Zip the part `pin` names: its share of `files` ({name: path}), and of the paths `same` lists as repeats."""
    target, part = pack_path(pin), pin.stem
    target.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as pack:
        own = {name: held for name, held in same.items() if part_of(name) == part}
        pack.writestr(zipfile.ZipInfo(REPEATS, ZIP_DATE), json.dumps(own, indent=1), zipfile.ZIP_DEFLATED)
        for name, path in files.items():
            raw = None if name in same or part_of(name) != part else member(name, output_files.read_source(path))
            if raw is not None:
                pack.writestr(zipfile.ZipInfo(name, ZIP_DATE), raw, zipfile.ZIP_DEFLATED)


def write_whole(files):
    """Zip `files` ({name: path}) into the parts anew, and pin them."""
    same = held_once(files, files.values())
    for pin in PACK_PINS[:-1]:
        write_part(pin, files, same)
        record_pack(pin.stem)


def released(paths):
    """{name: (its member, that member's CRC-32 and size)} of every file the packs at `paths` give."""
    out, listed = {}, {}
    for path in paths:
        with zipfile.ZipFile(path) as pack:
            listed |= repeats(pack)
            out |= {i.filename: (i.filename, i.CRC, i.file_size) for i in pack.infolist() if i.filename != REPEATS}
    return out | {name: out[held] for name, held in listed.items()}


def changes(files, old):
    """{name: bytes} of the `files` ({name: path}) that the packs giving `old` lack or hold otherwise.

    A path that repeats a changed texture is among them, since its member would now give the new one.
    """
    def differing(name):
        """The bytes of the file `name` when they are new, else None."""
        raw = member(name, output_files.read_source(files[name]))
        return None if raw is None or old.get(name, ())[1:] == (zlib.crc32(raw), len(raw)) else raw

    out = {name: raw for name, raw in zip(files, io_map(differing, files)) if raw is not None}
    beside = [name for name, (held, *_) in old.items() if held in out and name in files and name not in out]
    return out | {name: member(name, output_files.read_source(files[name])) for name in beside}


def write_patch(files):
    """Zip and pin the `changes` of `files` since the parts, and the names of the parts' files that are gone."""
    paths = fetch_packs(PACK_PINS[:-1])
    if not paths:
        raise SystemExit("The released packs are needed to tell what changed")
    old = released(paths)
    changed, gone = changes(files, old), sorted(set(old) - set(files))
    with zipfile.ZipFile(pack_path(PACK_PINS[-1]), "w", zipfile.ZIP_DEFLATED) as pack:
        for name, raw in sorted({REMOVED: json.dumps(gone), **changed}.items()):
            pack.writestr(zipfile.ZipInfo(name, ZIP_DATE), raw, zipfile.ZIP_DEFLATED)
    print(f"{len(changed)} changed files, {len(gone)} gone", *sorted(changed), *gone, sep="\n  ")
    record_pack(PATCH)


def main():
    """Zip, pin, and record the output folder as these packs'."""
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--whole", action="store_true", help="make the parts anew; everyone downloads all of them again")
    args = ap.parse_args()
    hold_heavy_lock("Redguard pack")
    output_files.unpack(OUTPUT / "meshes")
    held = {f"{part}/{rel}".replace(chr(92), "/"): source for part in ("meshes", "textures")
            for rel, source in output_files.files_under(OUTPUT / part).items()}
    names = sorted((n for n in held if GRAPH_FOLDER.lower() not in n and not is_swap(n) and not is_lit_candle(n)), key=lambda n: n.split("/"))
    files = {name: held[name] for name in names}
    if not any(name.startswith("meshes/") for name in names):
        raise SystemExit(f"{OUTPUT} holds no models: build the families first")
    if args.whole:
        write_whole(files)
    write_patch(files)
    write_record(OUTPUT, {*names, *write_swaps(OUTPUT, OUTPUT.parent / "Redguard.esm"), *write_performers(OUTPUT),
                          *write_lit_candles(OUTPUT)})


if __name__ == "__main__":
    main()
