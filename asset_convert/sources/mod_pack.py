"""Packs the mods that ship assets over a converted game's own: one archive set each, with a plugin to mount it.

Skyrim mounts an archive only for an active plugin of its name. A mod without one gets a dummy: a light plugin with no
records, whose masters put it after the game it covers. See: docs/commentary/asset_convert_bsa.md#shared-mods
"""
from pathlib import Path

from asset_convert.remaster import install as remaster
from asset_convert.sources import hybrid_assets, output_files
from asset_convert.sources.bsa_pack import drop_loose, pack_folder, ships_plugin
from core.redguard_options import REDGUARD_NAME
from output_layout import forget_summary, ledger_file, record_dir
from tes4_export.redguard_pack import MOD_NAME as REDGUARD_OVERHAUL
from tes5_import.base.writer import pack_tes4_header

#: TES4 record flag of a light plugin, which takes no full load order slot.
LIGHT = 0x200


def write_dummy(folder: Path, masters: list) -> Path:
    """Write the light plugin without records that mounts the archives of the mod `folder`; its path."""
    path = folder / f'{folder.name}.esp'
    header = bytearray(pack_tes4_header(masters, description='Loads the archives of the same name', is_esm=False))
    header[8:12] = (int.from_bytes(header[8:12], 'little') | LIGHT).to_bytes(4, 'little')
    path.write_bytes(header)
    return path


def pack_mod(folder, config: dict, masters=None) -> bool:
    """Pack the mod `folder` into archives of its name and delete their loose copies; False when that failed.

    With `masters`, a folder without a plugin gets a dummy; without, it stays loose until it has its own.
    """
    folder = Path(folder)
    if not folder.is_dir():
        return True
    print(f'  {folder.name}:')
    if masters and not ships_plugin(folder, folder.name):
        write_dummy(folder, masters)
    results = pack_folder(folder, folder.name)
    if not results['errors'] and config.get('deleteLooseAfterPack', True):
        files, freed = drop_loose(folder)
        print(f'  Loose copies of packed files deleted: {files} files, {freed / 1_073_741_824:.2f} GB freed')
    forget_summary(folder)
    return not results['errors']


def pack_companions(plugin: str, config: dict, export_dir, out_root) -> bool:
    """Pack the shared mods the stages of `plugin` write beside its own; False when one failed."""
    done = True
    if plugin.lower() == REDGUARD_NAME.lower():
        done = pack_mod(Path(out_root) / REDGUARD_OVERHAUL, config)
    if hybrid_assets.is_hybrid(record_dir(export_dir, plugin)):
        done = pack_mod(Path(out_root) / hybrid_assets.MOD_NAME, config, ['Skyrim.esm']) and done
    return done


def overhaul_of(plugin: str, out_root):
    """The mod in `out_root` whose plugin and models the game draws over those of `plugin`; None without one."""
    folder = Path(out_root) / REDGUARD_OVERHAUL
    return folder if plugin.lower() == REDGUARD_NAME.lower() and ships_plugin(folder, folder.name) else None


def pack_remaster(plugin: str, config: dict, out_root) -> bool:
    """Pack the remastered items mod of `plugin`, if it has one; False when that failed."""
    game = next((name for name in remaster.MOD_NAMES if name.lower() == plugin.lower()), None)
    return game is None or pack_mod(Path(out_root) / remaster.MOD_NAMES[game], config, ['Skyrim.esm', game])


def unpack_mod(folder, leave_out=()) -> None:
    """Make the packed mod `folder` loose again and delete its archives, without the archived copies of the files
    `leave_out`."""
    folder = Path(folder)
    output_files.forget(folder)
    output_files.discard_archived(leave_out)
    output_files.unpack(folder)
    for archive in folder.glob('*.bsa'):
        archive.unlink()
    for name in (output_files.MANIFEST_NAME, output_files.DISCARDED_NAME):
        ledger_file(folder, name).unlink(missing_ok=True)
    output_files.forget(folder)
