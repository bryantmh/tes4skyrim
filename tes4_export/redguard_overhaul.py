"""Which models Stros M'Kai is built with: Redguard's own, or the remodels of the visual overhaul.

The overhaul (`assets/redguard/visual_overhaul/`) is downloaded finished, in PARTS and a PATCH, and unpacked into a mod of its
own, whose archives win over Redguard.bsa. Redguard's Meshes step puts it there, or takes it away for the original models.
See: docs/commentary/assets_redguard_visual_overhaul.md#choosing
"""
import json
import zipfile
from collections import defaultdict
from contextlib import ExitStack
from pathlib import Path, PurePosixPath

from asset_convert.character.first_person import FIRST_PERSON_PREFIX
from asset_convert.nif.trigger_volume import twin_source
from asset_convert.sources import output_files
from asset_convert.sources.mod_pack import unpack_mod
from asset_convert.sources.source_view import GENERATED
from core.redguard_options import MODELS_KEY, MODELS_OVERHAUL, MODELS_VANILLA, REDGUARD_NAME
from output_layout import asset_root, forget_summary, ledger_file

from .redguard_bodies import write_bodies
from .redguard_footing import sink_overrides
from .redguard_gremlin import write_skeleton
from .redguard_lighting import write_lit_candles
from .redguard_pack import MOD_NAME, RECORD, add_files, fetch_packs, is_current, read_record, write_record
from .redguard_performers import write_performers
from .redguard_swaps import write_swaps
from .redguard_wardrobe import FOLDER, write_made_for, write_wardrobe

#: A pack's member naming the textures held once for several paths: {path: member of any of the packs}.
REPEATS = 'repeats.json'
#: The patch's member listing the files of the other packs that are no longer part of the overhaul.
REMOVED = 'removed.json'
#: The folder Redguard's models have in the converted meshes.
NAMESPACE = 'redguard'
#: What people wear, creatures' bodies, the grasses and the added scenery are in no scene, so the pack's own paths hold.
OWN_PATHS = ('textures/', f'meshes/{NAMESPACE}/worn/', f'meshes/{NAMESPACE}/scenery/', 'meshes/actors/', 'meshes/landscape/')


def placed(names, models: Path) -> dict:
    """{path in the mod: pack member} for the pack's `names`: each model at every folder of `models` that holds it, or what it is
    a twin or the first-person copy of.

    See: docs/commentary/assets_redguard_visual_overhaul.md#paths
    """
    out, by_model = {}, defaultdict(list)
    for name in names:
        if name.startswith(OWN_PATHS):
            out[name] = name
        elif name.startswith('meshes/'):
            by_model[PurePosixPath(name).name.lower()].append(name)
    for model, members in by_model.items():
        for found in models.glob(f'*/{twin_source(model).removeprefix(FIRST_PERSON_PREFIX.lower())}'):
            path = f'meshes/{NAMESPACE}/{found.parent.name.lower()}/{model}'
            out[path] = path if path in members else members[0]
    return out


def repeats(archive) -> dict:
    """{path in the mod: pack member} of the textures held once for several paths that the pack `archive` lists."""
    return json.loads(archive.read(REPEATS)) if REPEATS in archive.namelist() else {}


def contents(archives, models: Path) -> tuple:
    """({path in the mod: pack member}, {pack member: its archive}) of the open packs; a later pack's file wins.

    See: docs/commentary/assets_redguard_visual_overhaul.md#patch
    """
    held = {name: archive for archive in archives for name in archive.namelist()}
    gone = set(json.loads(held[REMOVED].read(REMOVED))) if REMOVED in held else set()
    listed = {path: member for archive in archives for path, member in repeats(archive).items() if path not in gone}
    return listed | placed([name for name in held if name not in gone], models), held


def remove_overhaul(folder: Path) -> int:
    """Delete the files a pack put in `folder`, and the folders that empties; how many files went."""
    listed = read_record(folder)['files']
    files = [folder / rel for rel in listed]
    gone = [path for path in files if output_files.exists(path)]
    unpack_mod(folder, files)
    for path in files:
        path.unlink(missing_ok=True)
    parents = {up for path in files for up in path.parents if up == folder or folder in up.parents}
    for up in sorted(parents, key=lambda p: -len(p.parts)):
        if up.is_dir() and not any(up.iterdir()):
            up.rmdir()
    ledger_file(folder, RECORD).unlink(missing_ok=True)
    return len(gone)


def unpack_overhaul(folder: Path, models: Path) -> bool:
    """Make `folder` the pinned packs' files, placed by `models`; False when they cannot be had."""
    paths = fetch_packs()
    if not paths:
        return False
    with ExitStack() as opened:
        archives = [opened.enter_context(zipfile.ZipFile(path)) for path in paths]
        wanted, held = contents(archives, models)
        record = read_record(folder)
        if (is_current(folder) and set(wanted) <= set(record['files'])
                and all(output_files.exists(folder / rel) for rel in wanted)):
            print(f'  Redguard Remastered: {len(wanted)} files are already in place')
            return True
        remove_overhaul(folder)
        for rel, member in wanted.items():
            target = folder / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(held[member].read(member))
    write_record(folder, wanted)
    print(f'  Redguard Remastered: {len(wanted)} files in {folder}')
    return True


def apply_models(config: dict, export_dir, output_dir) -> bool:
    """Give the output the models `config` chose; False when the overhaul was chosen but its pack cannot be had."""
    choice, folder = config.get(MODELS_KEY), Path(output_dir) / MOD_NAME
    done = True
    write_bodies(Path(output_dir) / 'Redguard.esm')
    write_skeleton(Path(output_dir) / 'Redguard.esm')
    write_lit_candles(Path(output_dir) / 'Redguard.esm')
    write_performers(Path(output_dir) / 'Redguard.esm')
    write_made_for(Path(output_dir) / 'Redguard.esm' / 'meshes' / FOLDER, None)
    if choice == MODELS_OVERHAUL:
        assets = Path(asset_root(export_dir, REDGUARD_NAME)) / GENERATED
        done = unpack_overhaul(folder, assets / 'meshes')
        if done:
            output_files.unpack(folder / 'meshes')
            sink_overrides(folder, assets)
            add_files(folder, [*write_wardrobe(folder), *write_swaps(folder, Path(output_dir) / 'Redguard.esm'), *write_performers(folder),
                               *write_lit_candles(folder)])
    elif choice == MODELS_VANILLA and (count := remove_overhaul(folder)):
        print(f"  Redguard's own models: {count} Redguard Remastered files removed from {folder}")
    forget_summary(folder)
    return done
