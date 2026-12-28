"""Ship the videos a plugin's scripts play, and its game's intro, into output/<plugin>/Video/.

Skyrim SE's bink2w64.dll plays Bink 1 (`BIK`) and Bink 2 (`KB2`) files, so a
video is copied byte for byte. Two kinds are taken: names a `PlayBink` in this
plugin's own scripts asks for, minus any its masters ask for (the master ships
those), and the intro the source engine itself plays on New Game. A name found
in no source folder is reported, never invented.
See: docs/commentary/tesgameselect.md#intro-movies
"""

from __future__ import annotations

import re
from pathlib import Path

from asset_convert.sources import source_files
from core.plugin_masters import export_root, master_chain, master_export_dir, masters_from_export_header
from output_layout import asset_root, plugin_out_root, record_dir

#: The export files that hold script text: scripts, dialogue and quest result scripts, FO3/FNV package and terminal ones.
SCRIPT_TYPES = ('SCPT', 'INFO', 'QUST', 'MWIN', 'PACK', 'TERM')

#: `PlayBink "file.bik" ...` or `PlayBink file`; result scripts carry `\r\n` as text.
_PLAYBINK = re.compile(r'playbink\s+(?:"([^"\r\n]+)"|([^\s"\\]+))', re.I)

#: A script renaming the TES4 engine's New Game movie, as Morroblivion's start does.
_SET_INTRO = re.compile(r'"SOblivionIntro:General\|([^"|]+)"', re.I)

#: The TES4 engine's own New Game movie, the exe's default for `sOblivionIntro`.
OBLIVION_INTRO = 'OblivionIntro.bik'

#: Per game ini beside the Data folder: the key naming its New Game movie, and the exe's default without that key.
INTRO_SETTINGS = (('morrowind.ini', 'New Game', 'mw_intro.bik'),
                  ('oblivion_default.ini', 'sOblivionIntro', OBLIVION_INTRO),
                  ('oblivion.ini', 'sOblivionIntro', OBLIVION_INTRO),
                  ('fallout_default.ini', 'sIntroMovie', ''))

#: New Vegas ships Fallout 3's `sIntroMovie` but never reads it: its opening quest plays `FNVIntro.bik`.
SCRIPTED_INTRO_EXE = 'falloutnv.exe'

#: The header magics bink2w64.dll accepts: Bink 1 and Bink 2.
BINK_MAGICS = (b'BIK', b'KB2')


def _script_texts(rec_dir):
    """Yield the text of each export file in `rec_dir` that holds scripts."""
    for rtype in SCRIPT_TYPES:
        path = Path(rec_dir) / f'{rtype}.txt'
        if path.is_file():
            yield path.read_text(encoding='utf-8', errors='replace')


def played_videos(rec_dir) -> dict:
    """`{lowercased name: name as written}` for every `PlayBink` in `rec_dir`."""
    found = {}
    for text in _script_texts(rec_dir):
        for quoted, bare in _PLAYBINK.findall(text):
            name = (quoted or bare).strip()
            found.setdefault(name.lower(), name)
    return found


def _masters_videos(rec_dir) -> set:
    """Lowercased names any master of `rec_dir`, transitively, plays."""
    root = export_root(rec_dir)
    names = set()
    for master in master_chain(rec_dir):
        names.update(played_videos(master_export_dir(root, master)))
    return names


def intro_file_name(plugin: str) -> str:
    """The shipped name of `plugin`'s intro, as TESGameSelect's `PlayIntro` spells it."""
    return f'{plugin} Intro.bik'


def _game_intro(data_dir) -> str:
    """The New Game movie the ini of the game owning `data_dir` names, '' when its engine plays none."""
    root = Path(data_dir).parent
    files = {p.name.lower(): p for p in root.iterdir()} if root.is_dir() else {}
    if SCRIPTED_INTRO_EXE in files:
        return ''
    for ini, key, default in INTRO_SETTINGS:
        if ini in files:
            text = files[ini].read_text(encoding='cp1252', errors='replace')
            named = re.search(rf'^[ \t]*{key}[ \t]*=([^\r\n]*)', text, re.I | re.M)
            return named.group(1).strip() if named else default
    return ''


def intro_video(rec_dir, data_dir) -> str:
    """The New Game movie of the game this plugin begins, '' when it begins none.

    A masterless plugin is its game's own; one with masters begins a game only
    when its scripts give the engine another intro.
    """
    if not masters_from_export_header(str(rec_dir)):
        return _game_intro(data_dir) if data_dir else ''
    names = [n for text in _script_texts(rec_dir) for n in _SET_INTRO.findall(text)]
    return next((n for n in names if n.lower() != OBLIVION_INTRO.lower()), '')


def _listing(folder: Path) -> dict:
    """`{lowercased file name: path}` for one folder, empty when it is absent."""
    if not source_files.is_dir(folder):
        return {}
    return {n.lower(): folder / n for n in source_files.listdir(folder)
            if source_files.exists(folder / n)}


def _is_bink(path: Path) -> bool:
    """Whether the file starts with a Bink 1 or Bink 2 header."""
    with source_files.open_binary(path) as fh:
        return fh.read(3) in BINK_MAGICS


def _copy(src: Path, dst: Path) -> bool:
    """Copy unless an equal-sized copy is there; True when it wrote.

    The old file is unlinked first: output/ may be hard-linked into a game.
    """
    if dst.is_file() and dst.stat().st_size == source_files.signature(src)[0]:
        return False
    dst.parent.mkdir(parents=True, exist_ok=True)
    if dst.exists():
        dst.unlink()
    source_files.copy_to(src, dst)
    return True


def convert_videos(source_file, extract_dir, output_dir, data_dir=None) -> dict:
    """Copy each video this plugin plays, and its game's intro, into output/<plugin>/Video/.

    Looks in the plugin's Data folder's `Video/` first (loose wins, as in the
    engine), then in the export tree's `misc/video/` (mod archives and BSAs).
    Returns counts plus the names found nowhere.
    """
    rec_dir = record_dir(extract_dir, source_file)
    wanted = played_videos(rec_dir)
    for name in _masters_videos(rec_dir):
        wanted.pop(name, None)
    shipped = [(name, '') for _, name in sorted(wanted.items())]
    intro = intro_video(rec_dir, data_dir)
    if intro:
        shipped.append((intro, intro_file_name(source_file)))
    sources = _listing(asset_root(extract_dir, source_file) / 'misc' / 'video')
    if data_dir:
        sources.update(_listing(Path(data_dir) / 'Video'))
    stats = {'wanted': len(shipped), 'copied': 0, 'cached': 0,
             'missing': [], 'not_bink': []}
    out_dir = plugin_out_root(output_dir, source_file, extract_dir) / 'Video'
    for name, renamed in shipped:
        src = sources.get(name.lower())
        if src is None:
            stats['missing'].append(name)
        elif not _is_bink(src):
            stats['not_bink'].append(name)
        else:
            stats['copied' if _copy(src, out_dir / (renamed or src.name)) else 'cached'] += 1
    return stats


def report(file_name: str, stats: dict) -> None:
    """Print one summary line, and each name that could not ship."""
    print(f"[{file_name}] Videos: {stats['wanted']} played by its scripts or on New Game, "
          f"{stats['copied']} copied, {stats['cached']} already in place")
    for name in stats['missing']:
        print(f"[{file_name}]   WARNING: video '{name}' is in no source folder")
    for name in stats['not_bink']:
        print(f"[{file_name}]   WARNING: video '{name}' is not a Bink file")
