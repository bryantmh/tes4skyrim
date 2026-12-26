"""The lines the conversion adds (the town guards' on crime, Dreekius's on rent, Krisandra's and Urik's on trade, four greetings) and their voices: those Redguard
recorded, the rest a downloaded pack in the speakers' own voices.

See: docs/commentary/tes4_export_redguard.md#guard-voices
"""

import hashlib
import json
import wave
import zipfile
from io import BytesIO
from pathlib import Path

import numpy as np

from asset_convert.audio.audio_converter import VOICE_SOURCE_NAME
from core.release_assets import download_allowed, pinned_pack
from output_layout import DATA_ROOT

#: The lines: key, topic, text, the RTX tag of one Redguard recorded, and the seconds of it left out (`without`).
LINES = Path(__file__).with_name('redguard_crime_lines.json')
#: The innkeeper's lines, all generated: key and text.
INN_LINES = Path(__file__).with_name('redguard_inn_lines.json')
#: The silversmith's and the fence's lines, all generated: key and text.
SHOP_LINES = Path(__file__).with_name('redguard_shop_lines.json')
#: The hideout pirates' greetings, all generated: key, who and text.
GREETING_LINES = Path(__file__).with_name('redguard_greeting_lines.json')
#: The pack an export accepts: its release and SHA-256 (written by the pack's build.py).
PACK_PIN = Path(__file__).with_name('redguard_voices.json')
PACK_NAME = 'redguard_voices.zip'
#: The pack's member naming the words each voice file says.
PLAN_NAME = 'lines.json'
#: The pause (s) in place of a stretch left out, and the fades (s) around it.
PAUSE, FADE = 0.18, 0.02


def pack_path() -> Path:
    """Where the pack is kept once downloaded; a pack put there by hand serves offline."""
    return DATA_ROOT / 'redguard_voices' / PACK_NAME


def crime_lines() -> list:
    """The guards' crime lines."""
    return json.loads(LINES.read_text('utf-8'))


def inn_lines() -> list:
    """The innkeeper's lines on renting a room."""
    return json.loads(INN_LINES.read_text('utf-8'))


def shop_lines() -> list:
    """The silversmith's and the fence's lines on trading."""
    return json.loads(SHOP_LINES.read_text('utf-8'))


def greeting_lines() -> list:
    """The hideout pirates' greetings."""
    return json.loads(GREETING_LINES.read_text('utf-8'))


def added_lines() -> list:
    """Every line the conversion adds."""
    return crime_lines() + inn_lines() + shop_lines() + greeting_lines()


def without(recording: bytes, start: float, stop: float) -> bytes:
    """A mono .wav with the seconds `start` to `stop` replaced by a short pause."""
    with wave.open(BytesIO(recording)) as clip:
        kind, pcm = clip.getparams(), clip.readframes(clip.getnframes())
    dtype, silence = ('<i2', 0) if kind.sampwidth == 2 else ('u1', 128)
    sound = np.frombuffer(pcm, dtype).astype(float) - silence
    head, tail = sound[:int(start * kind.framerate)], sound[int(stop * kind.framerate):]
    ramp = np.linspace(0, 1, int(FADE * kind.framerate))
    head[-len(ramp):] *= ramp[::-1]
    tail[:len(ramp)] *= ramp
    out = BytesIO()
    with wave.open(out, 'wb') as clip:
        clip.setparams(kind)
        joined = np.concatenate([head, np.zeros(int(PAUSE * kind.framerate)), tail]) + silence
        clip.writeframes(np.round(joined).astype(dtype).tobytes())
    return out.getvalue()


def recorded_voices(library) -> dict:
    """{line key: .wav bytes} of the lines Redguard recorded."""
    voices = {}
    for line in crime_lines():
        if 'recorded' in line:
            recording = library.recording(line['recorded'])
            voices[line['key']] = without(recording, *line['without']) if 'without' in line else recording
    return voices


def line_voices(library, config: dict, export: Path) -> dict:
    """{line key: .wav bytes} of every line with a voice that says its present words."""
    voices = {**recorded_voices(library), **_pack_voices(config)}
    note_voices(voices, export)
    return voices


def note_voices(voices: dict, export: Path) -> None:
    """Add the hash of `voices` to the voice note in the folder `export`, so that changed ones are converted again."""
    digest = hashlib.sha256(b''.join(key.encode() + voices[key] for key in sorted(voices))).hexdigest()
    with (export / VOICE_SOURCE_NAME).open('a', encoding='utf-8') as note:
        note.write(f' {digest}')


def _pack_voices(config: dict) -> dict:
    """{line key: .wav bytes} of the pack's lines; {} (reason printed) without it."""
    voices = pack_lines(PACK_PIN, pack_path(), 'Guard voices', config, {line['key']: line['text'] for line in added_lines()})
    if not voices:
        print('  Added voices: the guards speak of crime, Dreekius of rent, Krisandra and Urik of trade and four pirates greet, in subtitles only in this export.')
    return voices


def pack_lines(pin: Path, path: Path, label: str, config: dict, texts: dict) -> dict:
    """{key: .wav bytes} of the pinned pack's lines that say their present words, `texts`; {} without the pack."""
    found = pinned_pack(pin, path, label, download_allowed(config))
    if found is None:
        return {}
    with zipfile.ZipFile(found) as pack:
        said = json.loads(pack.read(PLAN_NAME))
        return {key: pack.read(f'{key}.wav') for key, text in texts.items() if said.get(key, '').lower() == text.lower()}
