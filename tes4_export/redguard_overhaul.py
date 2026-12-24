"""Which models Stros M'Kai is built with: Redguard's own, or the remodels of the visual overhaul.

The overhaul (`assets/redguard/visual_overhaul/`) is downloaded finished, as one pack, and unpacked into a loose mod of
its own that wins over Redguard.bsa. Redguard's Meshes step puts it there, or takes it away for the original models.
See: docs/commentary/assets_redguard_visual_overhaul.md#choosing
"""
import json
import zipfile
from collections import defaultdict
from pathlib import Path, PurePosixPath

from asset_convert.sources.source_view import GENERATED
from core.release_assets import download_allowed, has_pack, pinned_pack, read_pin
from output_layout import DATA_ROOT, asset_root, forget_summary, ledger_file

from .redguard_bodies import write_bodies
from .redguard_swaps import write_swaps

#: conversion_config.json key for the choice; absent until the user makes it, and then no output is touched.
MODELS_KEY = 'redguardModels'
MODELS_VANILLA, MODELS_OVERHAUL = 'vanilla', 'overhaul'
#: The overhaul's folder in the output root; it ships loose, with no plugin.
MOD_NAME = 'Redguard Visual Overhaul'
#: The pack a conversion accepts: its release, SHA-256 and size (written by the overhaul's pack.py).
PACK_PIN = Path(__file__).with_name('redguard_overhaul.json')
#: The bookkeeping file naming the pack unpacked into the mod's folder and every file it put there.
RECORD = 'overhaul_pack.json'
#: The pack's member naming the textures it holds once for several paths: {path: member}.
REPEATS = 'repeats.json'
#: The folder Redguard's models have in the converted meshes.
NAMESPACE = 'redguard'


def pack_path() -> Path:
    """Where the pack is kept once downloaded; a pack put there by hand serves offline."""
    return DATA_ROOT / 'redguard_overhaul' / 'redguard_overhaul.zip'


def pack_ready() -> bool:
    """Whether the pack this version wants is already on this computer."""
    return has_pack(PACK_PIN, pack_path())


def may_download() -> bool:
    """Whether this run may fetch the pack: choosing the overhaul asks for it, so only the environment forbids it."""
    return download_allowed({})


def read_record(folder) -> dict:
    """What a pack put in `folder`: {sha256, files}, empty when none did."""
    path = ledger_file(folder, RECORD)
    return json.loads(path.read_text('utf-8')) if path.is_file() else {'sha256': '', 'files': []}


def is_current(folder) -> bool:
    """Whether `folder` was filled from the pack this version pins."""
    return read_record(folder)['sha256'] == read_pin(PACK_PIN)['sha256']


def write_record(folder, files) -> None:
    """Record that the pinned pack put `files` (relative paths) in `folder`."""
    path = ledger_file(folder, RECORD)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({'sha256': read_pin(PACK_PIN)['sha256'], 'files': sorted(files)}, indent=1), 'utf-8')


def placed(names, models: Path) -> dict:
    """{path in the mod: pack member} for the pack's `names`: each model at every folder of `models` that holds it.

    See: docs/commentary/assets_redguard_visual_overhaul.md#paths
    """
    out, by_model = {}, defaultdict(list)
    for name in names:
        if name.startswith('textures/'):
            out[name] = name
        elif name.startswith('meshes/'):
            by_model[PurePosixPath(name).name.lower()].append(name)
    for model, members in by_model.items():
        for found in models.glob(f'*/{model}'):
            path = f'meshes/{NAMESPACE}/{found.parent.name.lower()}/{model}'
            out[path] = path if path in members else members[0]
    return out


def repeats(archive) -> dict:
    """{path in the mod: pack member} of the textures the pack `archive` holds once for several paths."""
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


def unpack_overhaul(folder: Path, models: Path) -> bool:
    """Make `folder` the pinned pack's files, placed by `models`; False when the pack cannot be had."""
    pack = pinned_pack(PACK_PIN, pack_path(), 'Visual overhaul', may_download())
    if pack is None:
        return False
    with zipfile.ZipFile(pack) as archive:
        wanted = placed(archive.namelist(), models) | repeats(archive)
        record = read_record(folder)
        if (is_current(folder) and set(wanted) <= set(record['files'])
                and all((folder / rel).is_file() for rel in wanted)):
            print(f'  Visual overhaul: {len(wanted)} files are already in place')
            return True
        remove_overhaul(folder)
        for rel, member in wanted.items():
            target = folder / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(archive.read(member))
    write_record(folder, wanted)
    print(f'  Visual overhaul: {len(wanted)} files in {folder}')
    return True


def apply_models(config: dict, export_dir, output_dir) -> bool:
    """Give the output the models `config` chose; False when the overhaul was chosen but its pack cannot be had."""
    choice, folder = config.get(MODELS_KEY), Path(output_dir) / MOD_NAME
    done = True
    write_bodies(Path(output_dir) / 'Redguard.esm')
    if choice == MODELS_OVERHAUL:
        done = unpack_overhaul(folder, Path(asset_root(export_dir, 'Redguard.esm')) / GENERATED / 'meshes')
        if done:
            write_record(folder, {*read_record(folder)['files'], *write_swaps(folder, Path(output_dir) / 'Redguard.esm')})
    elif choice == MODELS_VANILLA and (count := remove_overhaul(folder)):
        print(f"  Redguard's own models: {count} visual overhaul files removed from {folder}")
    forget_summary(folder)
    return done
