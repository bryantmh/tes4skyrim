"""Sound files a plugin's SOUN records name that its own archives lack, pointed at in the Data folder's other archives.

The game reads a sound path from every archive it loaded, so a plugin may name
a file another archive holds (TTW's FalloutNV.esm plays its hacking sounds from
`Fallout3 - Sound.bsa`). Only missing files are filled; the plugin's own
copies always win.

See: docs/commentary/asset_convert_bsa.md#referenced-sounds
"""

import os
from pathlib import Path

from asset_convert.sources import asset_refs, source_files
from asset_convert.sources.bsa_extract import get_bsa_files, read_bsa_directory
from asset_convert.sources.source_view import add_aliases
from output_layout import asset_root, record_dir
from tes5_import.base.text_reader import get_str, parse_export_file

#: Archive extension the TES4-family games load.
_BSA = '.bsa'


def missing_sounds(sound_dir: Path, filenames) -> set:
    """The SOUN FNAMs, as lowercase `sound\\` archive paths, with nothing under `sound_dir`.

    A FNAM without an extension names a folder of variants; it counts as
    missing when that folder is absent or empty.
    """
    missing = set()
    for name in filenames:
        rel = name.replace('/', '\\').strip('\\')
        path = sound_dir.joinpath(*rel.split('\\'))
        if os.path.splitext(rel)[1]:
            present = source_files.exists(path)
        else:
            present = source_files.is_dir(path) and bool(source_files.listdir(path))
        if rel and not present:
            missing.add('sound\\' + rel.lower())
    return missing


def _wanted(path: str, missing: set) -> bool:
    """Whether an archive entry is a missing file or sits directly in a missing folder."""
    return path in missing or path.rpartition('\\')[0] in missing


def archive_matches(bsa: Path, missing: set) -> set:
    """The lowercase entry paths of `bsa` that fill a missing sound; empty for a non-TES4-family archive."""
    with open(bsa, 'rb') as fh:
        try:
            entries = read_bsa_directory(fh)[2]
        except ValueError:
            return set()
    return {p.lower() for p, *_ in entries if _wanted(p.lower(), missing)}


def other_archives(data_path: str, source_file: str) -> list:
    """Every archive in the Data folder that is not one of the plugin's own, in name order."""
    own = {str(p).lower() for p in get_bsa_files(data_path, source_file)}
    return sorted((p for p in Path(data_path).iterdir()
                   if p.suffix.lower() == _BSA and str(p).lower() not in own), key=lambda p: p.name.lower())


def fill_missing_sounds(source_file: str, data_path: str, extract_dir: str) -> int:
    """Point the plugin's referenced-but-missing sounds at other archives, first archive winning; the count."""
    if not data_path or not os.path.isdir(data_path):
        return 0
    soun = Path(record_dir(extract_dir, source_file)) / 'SOUN.txt'
    if not soun.is_file():
        return 0
    base = asset_root(extract_dir, source_file)
    missing = missing_sounds(base / 'sound', {get_str(r, 'FNAM.Filename') for r in parse_export_file(str(soun))} - {''})
    rows = {}
    for bsa in other_archives(data_path, source_file) if missing else ():
        for path in sorted(archive_matches(bsa, missing) - set(rows)):
            rows[path] = (str(bsa), asset_refs.normalize(path))
            print(f'  referenced sound from {bsa.name}: {path}')
    add_aliases(record_dir(extract_dir, source_file), rows)
    source_files.forget()
    return len(rows)
