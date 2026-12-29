"""Cyrus's own recordings of the lines the player picks: one file each, and which response each belongs to.

See: docs/commentary/tes_runtime_player_voice.md
"""

import json
import wave
from io import BytesIO
from pathlib import Path

from asset_convert.audio.audio_converter import PLAYER_VOICE

from .redguard_script import tag_string

#: The export's list of them, which the import turns into LegacyRuntime's sidecar.
LINES_NAME = 'player_lines.json'


def recording_name(tag: str) -> str:
    """A recording's file name: its tag in hex, for a tag has any character and its case counts."""
    return tag.encode('latin1').hex()


def _milliseconds(recording: bytes) -> int:
    """How long a .wav lasts."""
    with wave.open(BytesIO(recording)) as clip:
        return round(1000 * clip.getnframes() / clip.getframerate())


def write_player_voice(library, voice_root: Path, out_dir: Path, said: list, remarks: dict) -> int:
    """The recording of each `(INFO FormID, Cyrus's line tag)` of `said` and of his `remarks` (redguard_remarks), and
    LINES_NAME in `out_dir`; how many responses."""
    entries, folder = library.rtx_entries(), voice_root / PLAYER_VOICE / 'm'
    lengths, lines = {}, {}
    folder.mkdir(parents=True, exist_ok=True)

    def recorded(tag: str) -> str:
        """The name of the tag's file, written on its first use."""
        name = recording_name(tag)
        if name not in lengths:
            recording = library.recording(tag)
            (folder / f'{name}.wav').write_bytes(recording)
            lengths[name] = _milliseconds(recording)
        return name

    for fid, code in said:
        tag = tag_string(code)
        if tag in entries and entries[tag].audio_len:
            lines[fid[-6:].lower()] = recorded(tag)
    spoken = {part: {key: [recorded(tag) for tag in tags] for key, tags in remarks[part].items()}
              for part in ('items', 'shown', 'taunts')}
    spoken['openers'] = {person: {'files': [recorded(tag) for tag in said_to], 'texts': [*said_to.values()]}
                         for person, said_to in remarks['openers'].items()}
    Path(out_dir, LINES_NAME).write_text(json.dumps({**remarks, **spoken, 'lengths': lengths, 'lines': lines}, indent=1),
                                         encoding='utf-8')
    return len(lines)
