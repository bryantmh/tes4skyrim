"""Recordings a plugin ships for its masters' lines: an English patch brings English voices for the lines it translates.

The game looks a line up under the plugin that defines it, so such recordings are in the master's own voice folder.
Only the lines the plugin itself overrides are its to bring; every other file there is the master's.

See: docs/commentary/asset_convert_audio.md#master-voices
"""

from pathlib import Path

from asset_convert.audio.voice_races import iter_records
from core.plugin_masters import masters_from_export_header


def _responses(info: dict):
    """(response number, words) of each response of an exported INFO."""
    for i in range(int(info.get('ResponseCount') or 0)):
        yield int(info.get(f'Response[{i}].ResponseNumber') or i + 1), info.get(f'Response[{i}].ResponseText') or ''


def overridden_lines(records) -> dict:
    """{master plugin: {(INFO low 24 bits, response): the words}} for each master line the export `records` overrides."""
    masters = masters_from_export_header(str(records))
    lines = {}
    for info in iter_records(Path(records) / 'INFO.txt') if masters else ():
        form = int(info.get('FormID') or '0', 16)
        if form >> 24 < len(masters):
            said = lines.setdefault(masters[form >> 24], {})
            said.update({(form & 0xFFFFFF, number): text for number, text in _responses(info)})
    return lines
