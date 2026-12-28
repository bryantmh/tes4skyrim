"""The file Skyrim loads for a Data-relative path: a loose one first, else the archive whose plugin loads last.

See: docs/commentary/asset_convert_bsa.md#load-order-files
"""

import os
import struct
from pathlib import Path

from asset_convert.sources import asset_refs
from asset_convert.sources.source_view import archive_members


def archive_rank(archive: str, ranks: dict) -> int:
    """The load position of the plugin that loads `archive` (`X.bsa` and `X - Anything.bsa` are X's), or -1."""
    stem = os.path.splitext(archive)[0].lower()
    return next((ranks[key] for key in (stem, stem.split(' - ', 1)[0]) if key in ranks), -1)


def loaded_sources(folders, plugins: list, rels) -> dict:
    """{path: the loose file's path or the archive Member the game loads} for the Data-relative `rels` it has.

    `folders`: the game's folders, winner first (`core.load_order.data_folders`), or its Data folder alone.
    `plugins`: the active plugins' file names, in load order. One archive's listing is held at a time.
    See: docs/commentary/asset_convert_bsa.md#load-order-files
    """
    folders = [Path(folder) for folder in (folders if isinstance(folders, (list, tuple)) else [folders])]
    found = {rel: str(folder / rel) for rel in rels for folder in reversed(folders) if (folder / rel).is_file()}
    left = {asset_refs.normalize(rel): rel for rel in rels if rel not in found}
    ranks = {os.path.splitext(name)[0].lower(): i for i, name in enumerate(plugins)}
    archives = {path.name.lower(): path for folder in reversed(folders) for path in folder.glob('*.bsa')}
    for archive in sorted(archives.values(), key=lambda path: (-archive_rank(path.name, ranks), path.name.lower())):
        if not left:
            break
        try:
            members = archive_members(archive)
        except (OSError, ValueError, struct.error):
            continue
        for key in [key for key in left if key in members]:
            found[left.pop(key)] = members[key]
    return found
