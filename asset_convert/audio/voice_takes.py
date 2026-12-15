"""Which recording of a voice line Oblivion plays when several source files become one Skyrim file.

The engine names a line's recording `<quest EditorID>_<topic EditorID>_<INFO FormID>_<response>` under the
speaker's own race folder. Source data also carries takes under an older topic name, and the same line in other
race folders, all of which map to one converted file. A take ranks first from the voice type's own folder, then
named as the engine names the line, then by source path, so the choice never depends on run order.

See: docs/commentary/asset_convert_audio.md#voice-takes
"""

from pathlib import Path

from asset_convert.audio.voice_races import iter_records, master_race_dirs


def authored_prefixes(export_dir) -> dict:
    """{INFO FormID low 24 bits: '<quest>_<topic>' lowercased}: the name the engine builds for the line's
    recordings, from the INFO's quest and topic (the plugin's masters' records included)."""
    export_dir = Path(export_dir)
    dirs = master_race_dirs(export_dir) + [export_dir]
    edids = {r['FormID']: r.get('EditorID', '') for d in dirs for sig in ('DIAL', 'QUST')
             for r in iter_records(d / f'{sig}.txt') if 'FormID' in r}
    prefixes = {}
    for d in dirs:
        for r in iter_records(d / 'INFO.txt'):
            quest, topic = edids.get(r.get('QSTI.Quest', '')), edids.get(r.get('ParentDIAL', ''))
            if quest and topic and 'FormID' in r:
                prefixes[int(r['FormID'], 16) & 0xFFFFFF] = f'{quest}_{topic}'.lower()
    return prefixes


def take_rank(own_folder: bool, prefix: str, fid24: int, authored: dict, src) -> tuple:
    """Sort key of one take for a destination; the lowest wins (see the module docstring)."""
    return (not own_folder, authored.get(fid24) not in (None, prefix.lower()), str(src).lower())
