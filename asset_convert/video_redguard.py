"""Redguard's movies: the Smacker files on its play disc, made into Bink movies.

MENU.INI names each movie by number. Movie 0 opens the game and ships as the
plugin's intro; the scripts' `QueueMovie` plays the others by number.
See: docs/commentary/asset_convert_redguard_movies.md
"""
import hashlib
import json
import re
import struct
import subprocess
import tempfile
from pathlib import Path
from typing import NamedTuple

from asset_convert.audio.audio_converter import find_ffmpeg
from asset_convert.bink_file import Sound, write_bink
from asset_convert.video import intro_file_name
from core.native_ext import load_native
from core.subprocess_flags import POPEN_FLAGS
from output_layout import plugin_out_root, record_dir
from tes4_export.redguard_media import MOVIE_FILE, open_movies, open_redguard

#: Raise when a movie would come out differently: every movie is then made again.
VERSION = 1
#: The encoder's quantizer, 0 (finest) to 15. See: docs/commentary/asset_convert_redguard_movies.md#quality
QUANT = 8
#: The export folder's record of what each shipped movie was made from.
STAMPS = 'redguard_movies.json'
#: Smacker header flags for a picture whose rows are shown two high, and an audio track's "present" and "stereo" flags.
TWO_HIGH, STEREO = 6, 0x50
#: The bytes of a frame's palette, which ffmpeg writes after its pixels.
PALETTE = 1024

_NAME = re.compile(r'^movie_name\[(\d+)\]\s*=\s*(\S+)', re.M)


class SmackerInfo(NamedTuple):
    """What a Smacker header states: picture size, frame count, frame time in 10 us units, audio rate."""

    width: int
    height: int
    frames: int
    tick: int
    rate: int


def movie_names(menu: str) -> dict:
    """{movie number: file name in lower case} from the text of MENU.INI."""
    return {int(number): name.lower() for number, name in _NAME.findall(menu)}


def movie_file_name(plugin: str, number: int) -> str:
    """The shipped name of movie `number`; movie 0 is the intro of `plugin`."""
    return MOVIE_FILE.format(number) if number else intro_file_name(plugin)


def smacker_info(head: bytes) -> SmackerInfo:
    """The facts of a Smacker header; ValueError for a movie unlike Redguard's."""
    magic, width, height, frames, pause, flags = struct.unpack_from('<4sIIIiI', head)
    track = struct.unpack_from('<I', head, 72)[0]
    if magic not in (b'SMK2', b'SMK4') or not flags & TWO_HIGH or track >> 24 & STEREO != STEREO:
        raise ValueError('not a Smacker movie with doubled rows and stereo sound')
    return SmackerInfo(width, height, frames, pause * 100 if pause > 0 else -pause, track & 0xFFFFFF)


def _pictures(ffmpeg: str, source: Path, info: SmackerInfo):
    """Yield the Bink picture of every frame of the Smacker file `source`."""
    native = load_native('_bink_native')
    encoder = native.encoder(info.width, 2 * info.height, QUANT)
    pixels = info.width * info.height
    command = [ffmpeg, '-v', 'error', '-i', str(source), '-an', '-fps_mode', 'passthrough', '-f', 'rawvideo', '-']
    with subprocess.Popen(command, stdout=subprocess.PIPE, **POPEN_FLAGS) as decoder:
        while len(frame := decoder.stdout.read(pixels + PALETTE)) == pixels + PALETTE:
            yield native.encode_frame(encoder, frame[:pixels], frame[pixels:])


def _sound(ffmpeg: str, source: Path, rate: int) -> Sound:
    """The audio track of the Smacker file `source`; ValueError when ffmpeg decodes none."""
    native = load_native('_bink_native')
    decoded = subprocess.run([ffmpeg, '-v', 'error', '-i', str(source), '-vn', '-f', 's16le', '-'],
                             capture_output=True, check=False, **POPEN_FLAGS)
    if not decoded.stdout:
        raise ValueError(f'no sound decoded: {decoded.stderr.decode(errors="replace").strip()[-300:]}')
    return Sound(native.encode_audio(decoded.stdout, rate, 2), native.block_samples(rate), rate, 2)


def convert_movie(ffmpeg: str, data: bytes, target: Path) -> None:
    """Write the Smacker movie `data` to `target` as Bink; ValueError when it does not decode whole.

    The old file is unlinked first: output/ may be hard-linked into a game.
    """
    info = smacker_info(data)
    made = target.with_suffix('.part')
    with tempfile.TemporaryDirectory(prefix='redguard_movie_') as work:
        source = Path(work) / 'movie.smk'
        source.write_bytes(data)
        write_bink(made, (info.width, 2 * info.height), info.frames, (100000, info.tick),
                   _pictures(ffmpeg, source, info), _sound(ffmpeg, source, info.rate))
    target.unlink(missing_ok=True)
    made.rename(target)


def _convert_all(movies: dict, disc, out_dir: Path, plugin: str, stamps_file: Path, stats: dict) -> None:
    """Convert each of `movies` that is not in `out_dir` as its stamp says, counting into `stats`."""
    stamps = json.loads(stamps_file.read_text(encoding='utf-8')) if stamps_file.is_file() else {}
    paths = {name.rsplit('/', 1)[-1]: name for name in disc.names()}
    ffmpeg = find_ffmpeg(need_decoder='smackvid')
    out_dir.mkdir(parents=True, exist_ok=True)
    for number, name in sorted(movies.items()):
        if name not in paths:
            stats['missing'].append(name)
            continue
        data = disc.read(paths[name])
        target = out_dir / movie_file_name(plugin, number)
        stamp = f'{VERSION} {QUANT} {hashlib.sha256(data).hexdigest()}'
        if target.is_file() and stamps.get(target.name) == stamp:
            stats['cached'] += 1
            continue
        convert_movie(ffmpeg, data, target)
        stats['copied'] += 1
        stamps[target.name] = stamp
        stamps_file.write_text(json.dumps(stamps, indent=1), encoding='utf-8')


def convert_redguard_movies(plugin: str, extract_dir: str, output_dir: str, source: str) -> dict:
    """Make every movie MENU.INI names into `output/<plugin>/Video/`; `source` is the config's `redguardSource`.

    Returns the counts `video.report` prints; every movie is missing when no play disc is found.
    """
    with open_redguard(source) as files:
        movies = movie_names(files.read('menu.ini').decode('latin1'))
    stats = {'wanted': len(movies), 'copied': 0, 'cached': 0, 'missing': [], 'not_bink': []}
    disc = open_movies(source)
    if disc is None:
        print(f'[{plugin}]   WARNING: no movies found: put the play disc (disc 2) image beside {source}')
        stats['missing'] = sorted(movies.values())
        return stats
    with disc:
        _convert_all(movies, disc, plugin_out_root(output_dir, plugin, extract_dir) / 'Video', plugin,
                     Path(record_dir(extract_dir, plugin)) / STAMPS, stats)
    return stats
