"""Pack the treble made for Redguard's voice recordings into what a Redguard conversion downloads, and pin it.

    python assets/redguard/voice_treble/build.py [<redguard-voice folder>] --source <Redguard .cue or folder>

redguard-voice (a sister project of this repo) makes one FLAC a recording with scripts/full.py. This joins them into
Ogg Vorbis parts with an index, writes `redguard_treble/redguard_treble.zip` and its pin,
`tes4_export/redguard_treble.json`. See: docs/commentary/tes4_export_redguard.md#voice-treble
"""
import argparse
import json
import subprocess
import sys
import tempfile
import zipfile
import zlib
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO))

from core.heavy_lock import hold_heavy_lock
from core.subprocess_flags import POPEN_FLAGS
from core.worker_budget import worker_count
from tes4_export.redguard_media import open_redguard
from tes4_export.redguard_script import load_rtx
from tes4_export.redguard_treble import INDEX_NAME, RATE, TIMES, pack_path
from tools.release.release_packs import record_pack

#: Recordings in a part, and the Vorbis quality of the parts.
PART, QUALITY = 150, 2
#: Every member's date, so equal files give an equal zip.
ZIP_DATE = (1998, 10, 31, 0, 0, 0)


def ffmpeg(*args, data=None) -> bytes:
    """ffmpeg's output for `args`; an encoder is needed, so the one on PATH and not the converter's."""
    return subprocess.run(['ffmpeg', '-v', 'error', '-y', *map(str, args)], input=data, capture_output=True, check=True,
                          **POPEN_FLAGS).stdout


def recordings(source: str) -> list:
    """(tag, PCM) of every recording the treble is made for, by tag."""
    with open_redguard(source) as files:
        rtx = files.read('english.rtx')
    return [(tag, rtx[e.audio_at:e.audio_at + e.audio_len]) for tag, e in sorted(load_rtx(rtx).items())
            if e.audio_len and (e.rate, e.bits) == (RATE, 8)]


def make_part(number: int, lines: list, made: Path, folder: Path) -> dict:
    """Write one part's Ogg; its index entries. A line whose FLAC is not as long as its recording is an error."""
    name, sound, index = f'{number:02d}.ogg', b'', {}
    for tag, pcm in lines:
        key = tag.encode('latin1').hex()
        samples = ffmpeg('-i', made / f'{key}.flac', '-f', 's16le', '-')
        if len(samples) != 2 * TIMES * len(pcm):
            raise SystemExit(f'{tag}: {len(samples) // 2} samples of treble for a recording of {len(pcm)}')
        index[key] = [name, len(sound) // 2, zlib.crc32(pcm)]
        sound += samples
    ffmpeg('-f', 's16le', '-ar', RATE * TIMES, '-ac', 1, '-i', '-', '-c:a', 'libvorbis', '-q:a', QUALITY, '-fflags',
           '+bitexact', '-flags:a', '+bitexact', '-serial_offset', number, folder / name, data=sound)
    return index


def main() -> None:
    """Make the parts, the zip and the pin."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('voice_tool', nargs='?', type=Path, default=REPO.parent / 'redguard-voice')
    parser.add_argument('--source', required=True)
    args = parser.parse_args()
    hold_heavy_lock('Redguard voice treble')
    made = args.voice_tool / 'work' / 'full'
    lines = recordings(args.source)
    ready = [(tag, pcm) for tag, pcm in lines if (made / f'{tag.encode("latin1").hex()}.flac').is_file()]
    parts = [ready[i:i + PART] for i in range(0, len(ready), PART)]
    target = pack_path()
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as folder, zipfile.ZipFile(target, 'w', zipfile.ZIP_STORED) as pack:
        with ThreadPoolExecutor(worker_count()) as pool:
            indexes = list(pool.map(lambda job: make_part(*job, made, Path(folder)), enumerate(parts)))
        whole = {key: place for index in indexes for key, place in index.items()}
        pack.writestr(zipfile.ZipInfo(INDEX_NAME, ZIP_DATE), json.dumps(whole), zipfile.ZIP_DEFLATED)
        for path in sorted(Path(folder).glob('*.ogg')):
            pack.writestr(zipfile.ZipInfo(path.name, ZIP_DATE), path.read_bytes())
    record_pack(target.stem)
    print(f'{len(ready)} of {len(lines)} recordings have treble')


if __name__ == '__main__':
    main()
