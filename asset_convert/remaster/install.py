"""Whether a game's items and clutter use Oblivion Remastered's models, where that game is installed, and the
tool that unpacks it.

Imports nothing heavy: the window reads this at startup. See: docs/commentary/asset_convert_remaster.md#step
"""
import shutil
import zipfile
from pathlib import Path

from core.release_assets import download_allowed, has_pack, pinned_pack, read_pin
from output_layout import DATA_ROOT, forget_summary
from source_paths import steam_installs

#: conversion_config.json key for the choice, and its values; absent reads as the original models.
ITEMS_KEY = 'itemModels'
ITEMS_ORIGINAL, ITEMS_REMASTER = 'original', 'remaster'
#: conversion_config.json key for the groups of items redrawn, a list of GROUPS' keys; absent means every one.
GROUPS_KEY = 'remasterGroups'
#: The groups in the order offered: (key, name).
GROUPS = (('weapons', 'Weapons'), ('containers', 'Containers'), ('furniture', 'Furniture and tables'), ('plants', 'Plants'),
          ('ingredients', 'Ingredients'), ('alchemy', 'Potions, apparatus and soul gems'), ('clutter', 'Clutter, gems, keys and other items'))
#: conversion_config.json key for the remaster's install folder; absent means the one Steam has.
ROOT_KEY = 'remasterPath'
#: The plugins with the choice, and the loose mod each one's remastered items are written to.
MOD_NAMES = {'Oblivion.esm': 'Oblivion Remastered Items', 'Nehrim.esm': 'Nehrim Remastered Items'}
#: The remaster's folder in a Steam library.
STEAM_FOLDER = 'Oblivion Remastered'
#: Below the install folder: the game's packages, and its copy of the original game's Data folder.
PAKS = Path('OblivionRemastered/Content/Paks')
DATA = Path('OblivionRemastered/Content/Dev/ObvData/Data')
#: The unpacker's official release: its address, SHA-256 and size.
RETOC_PIN = Path(__file__).with_name('retoc.json')
#: Holds the unpacker, and the packages it unpacks while a conversion runs.
WORK = DATA_ROOT / 'remaster'


def index_file(root) -> 'Path | None':
    """The game's main package index below the install folder `root`; None when `root` holds no remaster."""
    return next(iter(sorted((Path(root) / PAKS).glob('OblivionRemastered-*.utoc'))), None)


def install_root(picked) -> 'Path | None':
    """The remaster's install folder that `picked` is, contains or lies in; None when it is none of these."""
    picked = Path(picked)
    near = [picked, picked / 'Content', picked / STEAM_FOLDER, *picked.parents]
    return next((p for p in near if index_file(p) and (p / DATA / 'Oblivion.esm').is_file()), None)


def find_install(config: dict) -> 'Path | None':
    """The install folder the user chose, else the one in a Steam library; None without one."""
    if config.get(ROOT_KEY):
        return install_root(config[ROOT_KEY])
    return next((Path(p) for p in steam_installs() if Path(p).name == STEAM_FOLDER and install_root(p)), None)


def wants_remaster(config: dict) -> bool:
    """Whether the user chose the remaster's item models."""
    return config.get(ITEMS_KEY) == ITEMS_REMASTER


def chosen_groups(config: dict) -> set:
    """The keys of the groups of items that get the remaster's models."""
    known = {key for key, _ in GROUPS}
    return known & set(config[GROUPS_KEY]) if config.get(GROUPS_KEY) is not None else known


def mod_folder(plugin: str, out_root) -> 'Path | None':
    """The folder of `plugin`'s remastered items; None for a plugin without the choice."""
    name = next((mod for name, mod in MOD_NAMES.items() if name.lower() == plugin.lower()), None)
    return Path(out_root) / name if name else None


def has_work(plugin: str, config: dict, out_root) -> bool:
    """Whether the remastered items step does anything for `plugin`: build its mod, or remove one no longer wanted."""
    folder = mod_folder(plugin, out_root)
    return folder is not None and (wants_remaster(config) or folder.is_dir())


def remove_items(folder: Path) -> None:
    """Delete a remastered items mod, which holds only what the step wrote."""
    if folder.is_dir():
        shutil.rmtree(folder)
    forget_summary(folder)


def retoc_ready() -> bool:
    """Whether the unpacker this version wants is already on this computer."""
    return has_pack(RETOC_PIN, WORK / 'retoc.zip') and (WORK / 'retoc.exe').is_file()


def may_download() -> bool:
    """Whether this run may fetch the unpacker: only the environment forbids it."""
    return download_allowed({})


def retoc_megabytes() -> float:
    """The unpacker's download size."""
    return read_pin(RETOC_PIN)['bytes'] / 1e6


def retoc() -> 'Path | None':
    """The unpacker, downloaded the first time; None (reason printed) when it cannot be had.

    It fetches the Oodle library it needs itself, checks it, and keeps it beside its own file.
    """
    if not retoc_ready():
        pack = pinned_pack(RETOC_PIN, WORK / 'retoc.zip', 'retoc (unpacks Oblivion Remastered)', may_download())
        if pack is None:
            return None
        with zipfile.ZipFile(pack) as archive:
            (WORK / 'retoc.exe').write_bytes(archive.read('retoc.exe'))
    return WORK / 'retoc.exe'
