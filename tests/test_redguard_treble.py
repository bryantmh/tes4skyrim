"""Redguard's restored voices: the recording kept, the treble added, and what happens when the pack does not match."""

import hashlib
import io
import json
import shutil
import subprocess
import wave
import zipfile
import zlib

import numpy as np
import pytest

from core import release_assets
from tes4_export import redguard_treble
from tes4_export.redguard_script import RtxEntry

SECONDS = 1


def _ogg(samples):
    """Samples at 44.1 kHz as Ogg Vorbis."""
    return subprocess.run(['ffmpeg', '-v', 'error', '-f', 's16le', '-ar', '44100', '-ac', '1', '-i', '-', '-c:a',
                           'libvorbis', '-q:a', '5', '-f', 'ogg', '-'], capture_output=True, check=True,
                          input=np.round(samples * 32767).astype('<i2').tobytes()).stdout


def _tone(hz, rate, level):
    """A sine of `SECONDS`."""
    return level * np.sin(2 * np.pi * hz * np.arange(rate * SECONDS) / rate)


def _pcm(samples):
    """Samples in 1 as unsigned 8-bit."""
    return (np.round(samples * 128) + 128).astype(np.uint8).tobytes()


def _level(samples, hz):
    """The level of one frequency in a line at 44.1 kHz."""
    middle = samples[4410:-4410] / 32768
    return 2 * abs(np.mean(middle * np.exp(-2j * np.pi * hz * (np.arange(len(middle)) + 4410) / 44100)))


def test_the_recording_stays_in_place_under_the_treble():
    """A 1 kHz recording keeps its level and phase; the pack's 8 kHz is added; nothing appears at the mirror of 1 kHz."""
    treble = np.round(_tone(8000, 44100, 0.1) * 32768)
    line = redguard_treble.restored(_pcm(_tone(1000, 11025, 0.5)), treble)
    assert len(line) == 44100
    assert _level(line, 1000) == pytest.approx(0.5, abs=0.01) and _level(line, 8000) == pytest.approx(0.1, abs=0.005)
    assert _level(line, 10025) < 0.002
    inside = slice(4410, -4410)
    assert np.abs(line / 32768 - treble / 32768 - _tone(1000, 44100, 0.5))[inside].max() < 0.02


def test_a_line_that_would_clip_is_turned_down():
    """A sum over full scale is scaled to it, not cut."""
    line = redguard_treble.restored(_pcm(_tone(1000, 11025, 0.9)), np.round(_tone(8000, 44100, 0.5) * 32768))
    assert np.abs(line).max() == 32767 and _level(line, 8000) / _level(line, 1000) == pytest.approx(0.5 / 0.9, abs=0.02)


@pytest.mark.skipif(not shutil.which('ffmpeg'), reason='encoding the test pack needs a full ffmpeg')
def test_the_pack_serves_only_the_recording_it_was_made_for(tmp_path):
    """The second line of a part comes back whole and in place; another recording under its tag is left as it was."""
    pcm = _pcm(_tone(1000, 11025, 0.5))
    treble = np.concatenate([_tone(6000, 44100, 0.2), _tone(8000, 44100, 0.1)])
    with zipfile.ZipFile(tmp_path / 'pack.zip', 'w') as pack:
        pack.writestr(redguard_treble.INDEX_NAME, json.dumps({b'ab1c'.hex(): ['00.ogg', 44100, zlib.crc32(pcm)]}))
        pack.writestr('00.ogg', _ogg(treble))
    served = redguard_treble.Treble(tmp_path / 'pack.zip', redguard_treble.find_ffmpeg())
    entry = RtxEntry('HELLO.', 11025, 8, 0, len(pcm))
    with wave.open(io.BytesIO(redguard_treble.line_wav(pcm, 'ab1c', entry, served))) as line:
        assert (line.getframerate(), line.getsampwidth(), line.getnframes()) == (44100, 2, 44100)
        samples = np.frombuffer(line.readframes(44100), '<i2')
    assert _level(samples, 8000) == pytest.approx(0.1, abs=0.01) and _level(samples, 6000) < 0.01
    plain = redguard_treble.wav_bytes(pcm, entry)
    assert redguard_treble.line_wav(pcm, 'zz9z', entry, served) == plain
    assert redguard_treble.line_wav(pcm[:-1] + b'\x00', 'ab1c', entry, served) != plain
    assert redguard_treble.line_wav(pcm[:-1] + b'\x00', 'ab1c', entry, served)[24:28] == plain[24:28]
    assert redguard_treble.line_wav(pcm, 'ab1c', entry, None) == plain


@pytest.mark.skipif(not shutil.which('ffmpeg'), reason='encoding the test pack needs a full ffmpeg')
def test_an_export_downloads_the_pack_once_and_does_without_it_offline(tmp_path, monkeypatch, capsys):
    """The pinned pack is fetched from its release and kept; off, unreachable or wrong, the voices stay as recorded."""
    pcm, store = _pcm(_tone(1000, 11025, 0.5)), tmp_path / 'github.zip'
    with zipfile.ZipFile(store, 'w') as pack:
        pack.writestr(redguard_treble.INDEX_NAME, json.dumps({b'ab1c'.hex(): ['00.ogg', 0, zlib.crc32(pcm)]}))
        pack.writestr('00.ogg', _ogg(_tone(8000, 44100, 0.1)))
    pin, kept, asked = tmp_path / 'pin.json', tmp_path / 'data' / redguard_treble.PACK_NAME, []
    pin.write_text(json.dumps({'release': 'treble-7', 'sha256': hashlib.sha256(store.read_bytes()).hexdigest()}))
    monkeypatch.setattr(redguard_treble, 'PACK_PIN', pin)
    monkeypatch.setattr(redguard_treble, 'pack_path', lambda: kept)
    monkeypatch.delenv(release_assets.NO_DOWNLOAD_ENV_VAR, raising=False)

    def fetch(works):
        """A download that copies the store, or fails."""
        def download(url, dest, label, **_):
            asked.append(url)
            return bool(works and shutil.copy(store, dest))
        return download

    monkeypatch.setattr(release_assets, 'download', fetch(False))
    assert redguard_treble.load_treble({}, tmp_path) is None and 'recordings in this export' in capsys.readouterr().out
    noted = tmp_path / redguard_treble.VOICE_SOURCE_NAME
    assert noted.read_text() == ''
    assert redguard_treble.load_treble({release_assets.DOWNLOAD_CONFIG_KEY: False}, tmp_path) is None and len(asked) == 1
    monkeypatch.setattr(release_assets, 'download', fetch(True))
    assert redguard_treble.load_treble({}, tmp_path).wav('ab1c', pcm) and redguard_treble.load_treble({}, tmp_path).wav('ab1c', pcm)
    assert hashlib.sha256(store.read_bytes()).hexdigest() in noted.read_text()
    assert len(asked) == 2 and asked[1].endswith(f'/releases/download/treble-7/{redguard_treble.PACK_NAME}')
