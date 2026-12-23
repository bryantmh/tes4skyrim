"""The treble Redguard's 11 kHz voice recordings never had: a downloaded pack, mixed into the user's own recordings.

See: docs/commentary/tes4_export_redguard.md#voice-treble
"""

import json
import subprocess
import tempfile
import wave
import zipfile
import zlib
from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
from pathlib import Path

import numpy as np
from scipy.signal import firwin, oaconvolve

from asset_convert.audio.audio_converter import VOICE_SOURCE_NAME, find_ffmpeg
from core.release_assets import download_allowed, pinned_pack, read_pin
from core.subprocess_flags import POPEN_FLAGS
from core.worker_budget import worker_count
from output_layout import DATA_ROOT

from .redguard_script import wav_bytes

#: The pack an export accepts: its release and SHA-256 (written by the pack's build.py).
PACK_PIN = Path(__file__).with_name('redguard_treble.json')
PACK_NAME = 'redguard_treble.zip'
#: The pack's member placing each recording's treble: {tag in hex: [part, first sample, CRC-32 of the recording]}.
INDEX_NAME = 'index.json'
#: The recordings' rate, and how many samples of the restored line each of theirs becomes.
RATE, TIMES = 11025, 4
#: Hz the recording is kept below, as the pack was made; the taps of the filter that keeps it.
CROSSOVER, TAPS = 4900, 801
_KEEP = firwin(TAPS, CROSSOVER, fs=RATE * TIMES) * TIMES


def pack_path() -> Path:
    """Where the pack is kept once downloaded; a pack put there by hand serves offline."""
    return DATA_ROOT / 'redguard_treble' / PACK_NAME


def restored(pcm: bytes, treble: np.ndarray) -> np.ndarray:
    """An 8-bit recording kept below the crossover, plus its treble (which may end
    early): 16-bit at 44.1 kHz, turned down if it would clip."""
    samples = (np.frombuffer(pcm, np.uint8).astype(np.float64) - 128) / 128
    line = np.zeros(len(samples) * TIMES)
    line[::TIMES] = samples
    line = oaconvolve(line, _KEEP, mode='same')
    line[:len(treble)] += treble / 32768
    return np.round(line * 32767 / max(1.0, np.abs(line).max(initial=0))).astype('<i2')


class Treble:
    """The pack, its parts decoded to a temporary folder that goes when this does."""

    def __init__(self, pack: Path, ffmpeg: str):
        """Decode every part of `pack`; RuntimeError when ffmpeg cannot."""
        self._folder = tempfile.TemporaryDirectory(prefix='redguard_treble_')
        self._ffmpeg = ffmpeg
        with zipfile.ZipFile(pack) as members:
            self._index = json.loads(members.read(INDEX_NAME))
            parts = {name: members.read(name) for name in members.namelist() if name != INDEX_NAME}
        with ThreadPoolExecutor(worker_count()) as pool:
            list(pool.map(self._decode, parts, parts.values()))

    def _wav(self, part: str) -> Path:
        """Where a part is decoded to."""
        return Path(self._folder.name, part).with_suffix('.wav')

    def _decode(self, part: str, data: bytes) -> None:
        """Write one part as a 16-bit WAV."""
        done = subprocess.run([self._ffmpeg, '-v', 'error', '-y', '-i', 'pipe:0', '-c:a', 'pcm_s16le', str(self._wav(part))],
                              input=data, capture_output=True, **POPEN_FLAGS)
        if done.returncode:
            raise RuntimeError(f'{part}: {done.stderr.decode(errors="replace").strip()}')

    def wav(self, tag: str, pcm: bytes):
        """The restored line of recording `pcm` as a .wav, or None when the pack's `tag` is not of that recording."""
        part, start, crc = self._index.get(tag.encode('latin1').hex(), (None, 0, None))
        if part is None or crc != zlib.crc32(pcm):
            return None
        with wave.open(str(self._wav(part))) as treble:
            treble.setpos(start)
            samples = np.frombuffer(treble.readframes(len(pcm) * TIMES), '<i2')
        out = BytesIO()
        with wave.open(out, 'wb') as line:
            line.setparams((1, 2, RATE * TIMES, 0, 'NONE', ''))
            line.writeframes(restored(pcm, samples).tobytes())
        return out.getvalue()


def load_treble(config: dict, export: Path):
    """The pinned pack as a Treble, downloaded when absent; None (reason printed) when it cannot be had or read.

    Which one it was is noted in the folder `export`, so the sounds stage remakes lines made with another.
    """
    treble = _open_pack(config)
    export.mkdir(parents=True, exist_ok=True)
    (export / VOICE_SOURCE_NAME).write_text(json.dumps(read_pin(PACK_PIN)['sha256']) if treble else '', 'utf-8')
    return treble


def _open_pack(config: dict):
    """load_treble's Treble or None."""
    path, ffmpeg = pinned_pack(PACK_PIN, pack_path(), 'Voice treble', download_allowed(config)), find_ffmpeg()
    if path and ffmpeg:
        try:
            return Treble(path, ffmpeg)
        except RuntimeError as exc:
            print(f'  Voice treble: could not be decoded ({exc}).')
    print('  Voice treble: the voices keep the sound of their 1998 recordings in this export.')
    return None


def line_wav(rtx: bytes, tag: str, entry, treble) -> bytes:
    """A recorded RTX entry as a .wav, restored when `treble` (a Treble or None) has it; b'' when it has no recording."""
    if treble and (entry.rate, entry.bits) == (RATE, 8) and entry.audio_len:
        better = treble.wav(tag, rtx[entry.audio_at:entry.audio_at + entry.audio_len])
        if better:
            return better
    return wav_bytes(rtx, entry)
