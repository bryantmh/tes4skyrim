"""The source side of the Export step: the export holds no copy of a source file, and ownership is settled from the fresh records.

See: docs/plans/source_view.md#pointers
"""

import os
from pathlib import Path

from asset_convert.audio.morrowind_voice import find_sound_dir
from asset_convert.game_paths import find_nocase
from asset_convert.sources import bsa_extract, source_files, source_registry, source_view
from asset_convert.sources.bsa_extract_morrowind_sounds import stage_voices
from asset_convert.sources.morrowind_assets import clear_vanilla_copies
from asset_convert.sources.skyrim_assets import drop_legacy_cache
from output_layout import asset_root, record_dir


def unpacked(export_dir, plugin: str) -> bool:
    """Whether `plugin` is a mod unpacked into its export folder, whose folders are then its only copy."""
    entry = source_registry.get(export_dir, plugin)
    return bool(entry) and not entry.get('in_place')


def clear_sources(plugin: str, export_dir) -> None:
    """Before an export: drop the plugin's pointers and its source copies (not an unpacked mod's folders)."""
    Path(record_dir(export_dir, plugin), source_view.ALIASES_NAME).unlink(missing_ok=True)
    if not unpacked(export_dir, plugin):
        source_view.clear_copies(asset_root(export_dir, plugin))
    clear_vanilla_copies(export_dir, plugin)
    drop_legacy_cache(export_dir)
    source_files.forget()


def _sound_dir(export_dir, plugin: str, data_dir):
    """The loose `Sound` folder a Morrowind-format plugin's voices are read from: its own, else the registered one."""
    if data_dir:
        return Path(data_dir) / 'Sound'
    entry = source_registry.get(export_dir, plugin) or {}
    if entry.get('in_place') and Path(entry['archive_original']).is_dir():
        base = os.path.join(entry['archive_original'], *(entry.get('payload_root') or [''])[-1:])
        own = find_nocase(base, 'Sound', kind=os.path.isdir)
        if own and find_nocase(own, 'Vo', kind=os.path.isdir):
            return Path(own)
    return find_sound_dir(export_dir)


def settle_sources(plugin: str, data_dir, export_dir, tes3: bool) -> dict:
    """After an export: settle the loose files `plugin` owns in `data_dir`, and point at its Morrowind voices; counts.

    A plugin whose archives were merged into another is skipped; a mod has no Data folder to settle.
    """
    if bsa_extract.is_suppressed(plugin):
        print(f"Skipping {plugin}'s sources: its archives belong to the plugin they were merged into")
        return {'suppressed': True}
    stats = source_view.settle(plugin, data_dir, export_dir) if data_dir else {}
    sound_dir = _sound_dir(export_dir, plugin, data_dir) if tes3 else None
    if sound_dir:
        stats['voices'] = stage_voices(export_dir, plugin, sound_dir)
        print(f"Morrowind bark and Say recordings pointed at: {stats['voices']}")
    source_files.forget()
    return stats
