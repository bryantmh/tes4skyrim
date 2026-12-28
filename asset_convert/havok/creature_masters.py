"""A creature folder that only adds to its master's: Old World Blues' cyberdog is a rig and nine gun clips beside New Vegas's dog.

The game reads both plugins' files as one folder. Such a folder has no idle clip of its own, so no project can be
built from it alone; the files it lacks are aliased in from its masters, and it converts as the whole animal.

See: docs/commentary/asset_convert_creature.md#folders-that-add-to-a-masters
"""

from asset_convert.havok.behavior_clips import classify_clips
from asset_convert.sources import shared_index, source_files
from asset_convert.sources.output_files import Member
from asset_convert.sources.source_view import add_aliases


def _master_files(view, lead: str) -> dict:
    """{key: source} of every file `view`'s masters hold under `lead`, the later master winning; no rig among them."""
    found = {}
    for master in view.masters:
        found.update(_master_files(master, lead))
        found.update({key: master.own[key] for key in shared_index.keys_under(master.own, lead)})
    return {key: src for key, src in found.items() if not key[len(lead):].startswith('skeleton')}


def _missing_files(folder: str) -> dict:
    """The alias rows of what `folder` lacks of its masters' folder; {} when it has an idle clip or no master has it."""
    views, key = source_files.locate(f'{folder}/_')
    lead = key[:-1] if key else ''
    rows = {name: src for view in views for name, src in _master_files(view, lead).items() if name not in view.own}
    if not rows or classify_clips(folder).get('idle'):
        return {}
    return {name: (src.bsa, name) if isinstance(src, Member) else (src, '') for name, src in rows.items()}


def complete_from_masters(export_dir: str, dirs, log) -> None:
    """Alias into the plugin's sources the master's files each folder of `dirs` [(folder, name)] cannot convert without."""
    for folder, name in dirs:
        rows = _missing_files(folder)
        if rows:
            add_aliases(export_dir, rows)
            source_files.forget()
            log(f"  {name}: {len(rows)} files of the master's folder complete it")
