"""The songs of Fallout's radio, each the voice file of the line that plays it.

See: docs/commentary/tes5_import_radio_falloutnv.md#songs
"""

from pathlib import Path

from asset_convert.game_paths import find_nocase
from asset_convert.sources import source_files
from core.plugin_masters import master_dirs
from output_layout import RADIOSONGS_SUFFIX, ledger_file


def mono_twin(song: Path) -> Path:
    """`<song>_mono` beside the song, in any format; the song itself without one."""
    twins = (song.with_name(f'{song.stem}_mono{ext}') for ext in ('.ogg', '.mp3', '.wav'))
    return next((twin for twin in twins if source_files.exists(twin)), song)


def _song_file(folders: list, song: str):
    """The file `song` names under one of the `folders`, the first of its files when it names a folder; None without."""
    for root in folders:
        file = find_nocase(root, 'sound', song, kind=source_files.exists)
        if file:
            return Path(file)
        folder = find_nocase(root, 'sound', song, kind=source_files.is_dir)
        if folder:
            return Path(folder) / source_files.listdir(folder)[0]
    return None


def radio_songs(source_dir: Path, dest_dir: Path, plugin: str) -> list:
    """[(song, the voice file it becomes)] of `plugin`, from the importer's list; [] without one.

    Beside each stands `<line>_mono`, what a radio in the world plays: Fallout's louder mono twin of the song, or the
    song itself where it has none. A song the source does not have is named and left out.
    """
    listing = ledger_file(dest_dir, plugin + RADIOSONGS_SUFFIX)
    if not listing.is_file():
        return []
    rows = [row.split('=', 1) for row in listing.read_text(encoding='utf-8').splitlines() if row]
    sources = [source_dir, *master_dirs(source_dir)]
    folder, out, missing = dest_dir / 'sound' / 'Voice' / plugin, [], []
    for name, song in rows:
        src = _song_file(sources, song)
        if src:
            voice, stem = name.split('/', 1)
            out += [(src, folder / voice / f'{stem.lower()}.xwm'),
                    (mono_twin(src), folder / voice / f'{stem.lower()}_mono.xwm')]
        else:
            missing.append(song)
    print(f'  Radio songs: {len(out) // 2}' + (f'; not in the source: {sorted(set(missing))}' if missing else ''))
    return out
