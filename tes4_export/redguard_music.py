"""Redguard's music: the CD-audio tracks of its play disc, each place's track, and the Skyrim music it alternates with.

WORLD.INI's `world_redbook[map]` gives every scene one track; no script changes it. Outdoors, in shops and in houses the
track takes turns with fitting Skyrim pieces and silences; scenes with a mood of their own keep Redguard's track alone.
See: docs/commentary/tes4_export_redguard.md#music
"""

import os
import re
import subprocess
import wave
from pathlib import Path
from typing import NamedTuple

from asset_convert.audio.audio_converter import find_ffmpeg
from core.subprocess_flags import POPEN_FLAGS

from .redguard_media import RAW_SECTOR, play_disc_sheet

#: CD audio: sectors a second, samples a second.
SECTORS, RATE = 75, 44100
#: Where a track goes under the asset root; the importer makes no type of its own for this folder.
TRACK_FILE = 'music/Named/Track {}.wav'
#: Skyrim's 30 and 15 (night only) seconds of silence, as its own exploration music spaces its pieces.
PAUSE, NIGHT_PAUSE = 'Skyrim:000C7027', 'Skyrim:00000EA4'
#: Skyrim's pieces by hour (day, night), one pair after each turn of Redguard's track; each plays only at its hour.
OUTDOORS = (('0006D543', '0006D545'), ('0008FC1A', '000899AF'), ('00100F2E', '0002482F'), ('0010D9F7', '000D7B40'))
TOWN = (('0002C3CB', '0006D545'), ('0002C3CC', '000899AF'), ('0002C3CD', '0002482F'), ('001071D4', '000D7B40'))
#: Skyrim's inn music, which has no hour.
INN = (('000622AA',), ('00017032',), ('000BCF52',), ('00017033',))
#: {track: Skyrim pieces that take turns with it}; a track not named here plays alone.
COMPANY = {2: OUTDOORS, 3: INN, 4: TOWN}
#: Scenes that keep their track alone whatever it is: Clavicus Vile's realm.
ALONE = frozenset({'VILE'})


class CdTrack(NamedTuple):
    """An audio track of a cue sheet: its image, that image's kind, and its first and end sector (None: the last)."""

    path: str
    kind: str
    start: int
    end: int | None


def _sector(stamp: str) -> int:
    """A cue sheet's `mm:ss:ff` as a sector number."""
    minutes, seconds, frames = (int(part) for part in stamp.split(':'))
    return (minutes * 60 + seconds) * SECTORS + frames


def _sheet_indexes(sheet: str):
    """Yield (image path, its kind, track number, whether it is audio, index number, sector) for each INDEX line."""
    path, kind, number, audio = '', '', 0, False
    for line in Path(sheet).read_text(encoding='latin1').splitlines():
        words = line.split()
        if words[:1] == ['FILE']:
            path, kind = os.path.join(os.path.dirname(sheet), line.split('"')[1]), words[-1]
        elif words[:1] == ['TRACK']:
            number, audio = int(words[1]), words[2] == 'AUDIO'
        elif words[:1] == ['INDEX']:
            yield path, kind, number, audio, int(words[1]), _sector(words[2])


def cd_tracks(sheet: str) -> dict:
    """{number: CdTrack} of the audio tracks in the cue sheet at `sheet`, each from its INDEX 01 to the next track."""
    found = {}
    for path, kind, number, audio, index, sector in _sheet_indexes(sheet):
        before = found.get(number - 1)
        if before and before.path == path and before.end is None:
            found[number - 1] = before._replace(end=sector)
        if audio and index == 1:
            found[number] = CdTrack(path, kind, sector, None)
    return found


def track_pcm(track: CdTrack) -> bytes:
    """The track's 16-bit stereo samples; one stored as an audio file is decoded."""
    if track.kind != 'BINARY':
        return subprocess.run([find_ffmpeg(), '-v', 'error', '-i', track.path, '-f', 's16le', '-ac', '2', '-ar', str(RATE),
                               '-'], capture_output=True, check=True, **POPEN_FLAGS).stdout
    with open(track.path, 'rb') as image:
        image.seek(track.start * RAW_SECTOR)
        return image.read() if track.end is None else image.read((track.end - track.start) * RAW_SECTOR)


def _write_track(target: Path, pcm: bytes) -> None:
    """Write samples as the WAV `target`."""
    target.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(target), 'wb') as out:
        out.setnchannels(2)
        out.setsampwidth(2)
        out.setframerate(RATE)
        out.writeframes(pcm)


def rotation(track: int, alone: bool) -> list:
    """What a place with `track` plays, in order: its own file, and unless `alone` its Skyrim company between pauses."""
    own = TRACK_FILE.format(track)
    turns = [] if alone else COMPANY.get(track, ())
    return [form for pieces in turns
            for form in (own, PAUSE, *(f'Skyrim:{p}' for p in pieces), PAUSE, NIGHT_PAUSE)] or [own]


class PlaceMusic:
    """The music types of one export, made as scenes ask for them."""

    def __init__(self, run, source: str, assets: Path):
        """Write the play disc's tracks near `source` under `assets`; with no play disc every place stays silent."""
        self.run, self.types = run, {}
        sheet = play_disc_sheet(source)
        self.tracks = cd_tracks(sheet) if sheet else {}
        if not self.tracks:
            print(f'  WARNING: no music: put the play disc (disc 2), with its .cue sheet, beside {source}')
        for number, track in self.tracks.items():
            _write_track(assets / TRACK_FILE.format(number), track_pcm(track))

    def for_scene(self, scene: str, settings: dict) -> str | None:
        """The MUSC FormID of `scene`'s WORLD.INI track; None when it names none or the disc lacks it."""
        number = int(re.sub(r'\D', '', settings.get('redbook', '')) or 0)
        if number not in self.tracks:
            return None
        key = (number, scene in ALONE or number not in COMPANY)
        if key not in self.types:
            name = f'RGMusicTrack{number}' + ('Alone' if scene in ALONE else '')
            self.types[key] = self.run.form_id(f'musc:{name}')
            self.run.out['MUSC'].append((self.types[key], [f'EditorID={name}'] + [
                f'Track[{i}]={value}' for i, value in enumerate(rotation(*key))]))
        return self.types[key]
