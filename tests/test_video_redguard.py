"""Redguard's movies: finding them, naming them, and a Bink file an independent decoder reads back.

See: docs/commentary/asset_convert_redguard_movies.md
"""
import re
import struct
import subprocess
import types
from pathlib import Path

import numpy as np
import pytest

from asset_convert import video_redguard
from asset_convert.audio.audio_converter import find_ffmpeg
from asset_convert.bink_file import Sound, write_bink
from core.native_ext import load_native
from core.subprocess_flags import POPEN_FLAGS
from tes4_export.redguard_dialogue import Conversation, route_segments
from tes4_export.redguard_media import RAW_SECTOR, SECTOR_DATA, SECTOR_HEADER, open_movies

STATE = Path(__file__).resolve().parent.parent / 'tes4_export' / 'redguard_engine' / 'TMRgState.psc'
WIDTH, HEIGHT, RATE = 64, 48, 22050


def _entry(name: bytes, sector: int, size: int, flags: int = 0) -> bytes:
    """One ISO 9660 directory record."""
    length = 33 + len(name) + (1 - len(name) % 2)
    record = bytearray(length)
    record[0], record[25], record[32] = length, flags, len(name)
    struct.pack_into('<I', record, 2, sector)
    struct.pack_into('<I', record, 10, size)
    record[33:33 + len(name)] = name
    return bytes(record)


def _disc(path: Path, name: bytes, data: bytes, raw: bool) -> None:
    """A disc image holding one small file, as raw 2352-byte sectors or plain ones."""
    volume = bytearray(b'\1CD001\1'.ljust(SECTOR_DATA, b'\0'))
    volume[156:156 + 34] = _entry(b'\0', 17, SECTOR_DATA, 2)
    sectors = [bytes(SECTOR_DATA)] * 16 + [bytes(volume), _entry(name + b';1', 18, len(data)), data]
    sectors = [s.ljust(SECTOR_DATA, b'\0') for s in sectors]
    if raw:
        sectors = [bytes(SECTOR_HEADER) + s + bytes(RAW_SECTOR - SECTOR_HEADER - SECTOR_DATA) for s in sectors]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b''.join(sectors))


@pytest.mark.parametrize('place, raw', [('both/play.bin', True), ('both/play.iso', False), ('disc2/play.bin', True)])
def test_the_play_disc_is_found_near_the_install_disc(tmp_path, place, raw):
    """In the same folder or one beside it; the install disc and a music track hold no movie."""
    _disc(tmp_path / 'both' / 'install.bin', b'DATA1.CAB', b'cab', True)
    (tmp_path / 'both' / 'music (Track 2).bin').write_bytes(bytes(100000))
    source = str(tmp_path / 'both' / 'install.cue')
    assert open_movies(source) is None
    _disc(tmp_path / place, b'INTRO.SMK', b'movie', raw)
    with open_movies(source) as disc:
        assert disc.read('intro.smk') == b'movie'


def test_an_install_folder_may_hold_the_movies(tmp_path):
    """A copy with its movies in `anims` needs no disc."""
    (tmp_path / 'anims').mkdir()
    (tmp_path / 'WORLD.INI').write_bytes(b'')
    (tmp_path / 'anims' / 'INTRO.SMK').write_bytes(b'movie')
    with open_movies(str(tmp_path)) as files:
        assert files.read('anims/intro.smk') == b'movie'


def test_movies_ship_under_the_name_the_scripts_play():
    """MENU.INI's numbers, and `PlayMovie`'s spelling of the file."""
    menu = '; movie_name[]\t\tfilename\r\nmovie_name[0] = INTRO.SMK\r\nmovie_keys[0] = 1\r\nmovie_name[10] = B_RUINS2.SMK\r\n'
    assert video_redguard.movie_names(menu) == {0: 'intro.smk', 10: 'b_ruins2.smk'}
    head, tail = re.search(r'PlayBink\("([^"]+)" \+ n \+ "([^"]+)"', STATE.read_text(encoding='utf-8')).groups()
    assert video_redguard.movie_file_name('Redguard.esm', 10) == f'{head}10{tail}'
    assert video_redguard.movie_file_name('Redguard.esm', 0) == 'Redguard.esm Intro.bik'


def _frames(count: int) -> tuple:
    """Paletted test frames (a moving square on noise and flat areas) and their palette."""
    noise = np.random.default_rng(1).integers(0, 40, (HEIGHT // 2, WIDTH), np.uint8)
    noise[:, WIDTH // 2:] = 90
    frames = []
    for i in range(count):
        frame = noise.copy()
        frame[8:16, 2 * i:2 * i + 12] = 200
        frames.append(frame)
    palette = np.repeat(np.arange(256, dtype=np.uint8)[:, None], 4, axis=1)
    return frames, palette


def test_ffmpeg_reads_the_encoded_movie_back(tmp_path):
    """Every picture and the sound come back close to what went in."""
    ffmpeg = find_ffmpeg('ffmpeg.exe', need_decoder='binkvideo') or find_ffmpeg('/usr/bin/ffmpeg', need_decoder='binkvideo')
    if ffmpeg is None:
        pytest.skip('no ffmpeg with a Bink decoder on PATH')
    native = load_native('_bink_native')
    frames, palette = _frames(20)
    encoder = native.encoder(WIDTH, HEIGHT, 2)
    pictures = [native.encode_frame(encoder, f.tobytes(), palette.tobytes()) for f in frames]
    seconds = np.arange(2 * RATE) / RATE
    tone = np.repeat((8000 * np.sin(2 * np.pi * 440 * seconds)).astype(np.int16), 2)
    sound = Sound(native.encode_audio(tone.tobytes(), RATE, 2), native.block_samples(RATE), RATE, 2)
    movie = tmp_path / 'movie.bik'
    assert write_bink(movie, (WIDTH, HEIGHT), len(frames), (15, 1), pictures, sound) == movie.stat().st_size

    def decoded(*options):
        """ffmpeg's raw output for the movie."""
        return subprocess.run([ffmpeg, '-v', 'error', '-xerror', '-i', str(movie), *options, '-'],
                              capture_output=True, check=True, **POPEN_FLAGS).stdout

    seen = np.frombuffer(decoded('-f', 'rawvideo', '-pix_fmt', 'yuv420p'), np.uint8).reshape(len(frames), -1)
    for frame, picture in zip(frames, seen):
        wanted = 16 + frame.repeat(2, 0) * (219 / 255)
        assert np.sqrt(np.mean((picture[:WIDTH * HEIGHT].reshape(HEIGHT, WIDTH) - wanted) ** 2)) < 3
    heard = np.frombuffer(decoded('-f', 's16le'), np.int16)
    size = min(len(heard), len(tone))
    assert size > RATE
    assert np.sqrt(np.mean((heard[:size].astype(float) - tone[:size]) ** 2)) < 600


def test_a_movie_with_missing_pictures_is_refused(tmp_path):
    """A decoder that stops early must not leave a short movie behind."""
    with pytest.raises(ValueError, match='1 pictures, not the 2'):
        write_bink(tmp_path / 'short.bik', (16, 16), 2, (15, 1), [b'\0' * 8], None)


def test_a_response_plays_the_movie_its_talk_queues():
    """Saban's last answer moves the player to the palace and plays movie 3, skippable, after the move."""
    dialogue = types.SimpleNamespace(places=set(), items={})
    talker = types.SimpleNamespace(d=dialogue, locals=None)
    segments = route_segments([('npc', 5), ('movie', 3), ('load', 30, 0, 0)])
    lines = Conversation.result_script(talker, segments[0][2]).split('\r\n')
    assert lines == ['player.MoveTo RGPlace30_0', 'PlayBink "Redguard.esm Movie 3.bik" 1']
