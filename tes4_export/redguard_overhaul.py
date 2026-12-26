"""Which models Stros M'Kai is built with: Redguard's own, or the remodels of the visual overhaul.

The overhaul (`assets/redguard/visual_overhaul/`) is downloaded finished, in PARTS, and unpacked into a loose mod of
its own that wins over Redguard.bsa. Redguard's Meshes step puts it there, or takes it away for the original models.
See: docs/commentary/assets_redguard_visual_overhaul.md#choosing
"""
import json
import zipfile
import zlib
from collections import defaultdict
from contextlib import ExitStack
from pathlib import Path, PurePosixPath

from asset_convert.nif.trigger_volume import twin_source
from asset_convert.sources.source_view import GENERATED
from core.release_assets import download_allowed, pinned_pack, read_pin
from output_layout import DATA_ROOT, asset_root, forget_summary, ledger_file

from .redguard_bodies import write_bodies
from .redguard_footing import sink_overrides
from .redguard_performers import write_performers
from .redguard_swaps import write_swaps
from .redguard_wardrobe import FOLDER, write_made_for, write_wardrobe

#: conversion_config.json key for the choice; absent until the user makes it, and then no output is touched.
MODELS_KEY = 'redguardModels'
MODELS_VANILLA, MODELS_OVERHAUL = 'vanilla', 'overhaul'
#: The overhaul's folder in the output root; it ships loose, with a plugin of its own.
MOD_NAME = 'Redguard Visual Overhaul'
#: The packs the overhaul is split into, since a release file must stay under 2 GiB.
PARTS = tuple(f'redguard_overhaul_{letter}' for letter in 'abcd')
#: The packs a conversion accepts: the release, SHA-256 and size of each (written by the overhaul's pack.py).
PACK_PINS = tuple(Path(__file__).with_name(f'{part}.json') for part in PARTS)
#: The bookkeeping file naming the packs unpacked into the mod's folder and every file it put there.
RECORD = 'overhaul_pack.json'
#: A pack's member naming the textures held once for several paths: {path: member of any of the packs}.
REPEATS = 'repeats.json'
#: The folder Redguard's models have in the converted meshes.
NAMESPACE = 'redguard'
#: What people wear, the bodies of creatures and the grasses stand in no scene, so the pack's own paths hold.
OWN_PATHS = ('textures/', f'meshes/{NAMESPACE}/worn/', 'meshes/actors/', 'meshes/landscape/')


def part_of(name: str) -> str:
    """The part holding the file `name`: a family's folder stays together, in the same part in every version."""
    return PARTS[zlib.crc32('/'.join(name.split('/')[:3]).encode()) % len(PARTS)]


def pack_path(pin: Path) -> Path:
    """Where the pack `pin` names is kept once downloaded; a pack put there by hand serves offline."""
    return DATA_ROOT / 'redguard_overhaul' / f'{pin.stem}.zip'


def owed_bytes() -> int:
    """How much of the packs is still to be downloaded, told by the files' sizes alone."""
    sizes = {pack_path(pin): read_pin(pin)['bytes'] for pin in PACK_PINS}
    return sum(size for path, size in sizes.items() if not path.is_file() or path.stat().st_size != size)


def pinned() -> list:
    """The SHA-256 of every pack this version pins."""
    return [read_pin(pin)['sha256'] for pin in PACK_PINS]


def may_download() -> bool:
    """Whether this run may fetch the pack: choosing the overhaul asks for it, so only the environment forbids it."""
    return download_allowed({})


def read_record(folder) -> dict:
    """What the packs put in `folder`: {sha256 (of each), files}, empty when none did."""
    path = ledger_file(folder, RECORD)
    return json.loads(path.read_text('utf-8')) if path.is_file() else {'sha256': [], 'files': []}


def is_current(folder) -> bool:
    """Whether `folder` was filled from the packs this version pins."""
    return read_record(folder)['sha256'] == pinned()


def write_record(folder, files) -> None:
    """Record that the pinned packs put `files` (relative paths) in `folder`."""
    path = ledger_file(folder, RECORD)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({'sha256': pinned(), 'files': sorted(files)}, indent=1), 'utf-8')


def add_files(folder, files) -> None:
    """Count `files` (relative paths) among what the packs put in `folder`."""
    record = read_record(folder)
    record['files'] = sorted({*record['files'], *files})
    ledger_file(folder, RECORD).write_text(json.dumps(record, indent=1), 'utf-8')


def placed(names, models: Path) -> dict:
    """{path in the mod: pack member} for the pack's `names`: each model at every folder of `models` that holds it, or what it is a twin of.

    See: docs/commentary/assets_redguard_visual_overhaul.md#paths
    """
    out, by_model = {}, defaultdict(list)
    for name in names:
        if name.startswith(OWN_PATHS):
            out[name] = name
        elif name.startswith('meshes/'):
            by_model[PurePosixPath(name).name.lower()].append(name)
    for model, members in by_model.items():
        for found in models.glob(f'*/{twin_source(model)}'):
            path = f'meshes/{NAMESPACE}/{found.parent.name.lower()}/{model}'
            out[path] = path if path in members else members[0]
    return out


def repeats(archive) -> dict:
    """{path in the mod: pack member} of the textures held once for several paths that the pack `archive` lists."""
    return json.loads(archive.read(REPEATS)) if REPEATS in archive.namelist() else {}


def remove_overhaul(folder: Path) -> int:
    """Delete the files a pack put in `folder`, and the folders that empties; how many files went."""
    files = [folder / rel for rel in read_record(folder)['files']]
    gone = [path for path in files if path.is_file()]
    for path in gone:
        path.unlink()
    parents = {up for path in files for up in path.parents if up == folder or folder in up.parents}
    for up in sorted(parents, key=lambda p: -len(p.parts)):
        if up.is_dir() and not any(up.iterdir()):
            up.rmdir()
    ledger_file(folder, RECORD).unlink(missing_ok=True)
    return len(gone)


def fetch_packs() -> list:
    """The path of every pinned pack, downloaded where absent; [] when one cannot be had."""
    paths = []
    for place, pin in enumerate(PACK_PINS, 1):
        label = f'Visual overhaul, part {place} of {len(PACK_PINS)}'
        paths.append(pinned_pack(pin, pack_path(pin), label, may_download()))
        if paths[-1] is None:
            return []
    return paths


def unpack_overhaul(folder: Path, models: Path) -> bool:
    """Make `folder` the pinned packs' files, placed by `models`; False when they cannot be had."""
    paths = fetch_packs()
    if not paths:
        return False
    with ExitStack() as opened:
        archives = [opened.enter_context(zipfile.ZipFile(path)) for path in paths]
        held = {name: archive for archive in archives for name in archive.namelist()}
        wanted = placed(held, models)
        for archive in archives:
            wanted |= repeats(archive)
        record = read_record(folder)
        if (is_current(folder) and set(wanted) <= set(record['files'])
                and all((folder / rel).is_file() for rel in wanted)):
            print(f'  Visual overhaul: {len(wanted)} files are already in place')
            return True
        remove_overhaul(folder)
        for rel, member in wanted.items():
            target = folder / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(held[member].read(member))
    write_record(folder, wanted)
    print(f'  Visual overhaul: {len(wanted)} files in {folder}')
    return True


def apply_models(config: dict, export_dir, output_dir) -> bool:
    """Give the output the models `config` chose; False when the overhaul was chosen but its pack cannot be had."""
    choice, folder = config.get(MODELS_KEY), Path(output_dir) / MOD_NAME
    done = True
    write_bodies(Path(output_dir) / 'Redguard.esm')
    write_made_for(Path(output_dir) / 'Redguard.esm' / 'meshes' / FOLDER, None)
    if choice == MODELS_OVERHAUL:
        assets = Path(asset_root(export_dir, 'Redguard.esm')) / GENERATED
        done = unpack_overhaul(folder, assets / 'meshes')
        if done:
            sink_overrides(folder, assets)
            add_files(folder, [*write_wardrobe(folder), *write_swaps(folder, Path(output_dir) / 'Redguard.esm'), *write_performers(folder)])
    elif choice == MODELS_VANILLA and (count := remove_overhaul(folder)):
        print(f"  Redguard's own models: {count} visual overhaul files removed from {folder}")
    forget_summary(folder)
    return done
