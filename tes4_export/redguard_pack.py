"""The visual overhaul's packs: which release files they are, whether they are here, and what they put in the output.

See: docs/commentary/assets_redguard_visual_overhaul.md#choosing
"""
import json
import zlib
from pathlib import Path

from core.release_assets import download_allowed, pinned_pack, read_pin
from output_layout import DATA_ROOT, ledger_file

#: The overhaul's folder in the output root; it ships packed, with a plugin of its own.
MOD_NAME = 'Redguard Visual Overhaul'
#: The packs the overhaul is split into, since a release file must stay under 2 GiB.
PARTS = tuple(f'redguard_overhaul_{letter}' for letter in 'abcd')
#: The pack of every file changed since PARTS were released; its files win, so a change is one small download.
PATCH = 'redguard_overhaul_patch'
#: The packs a conversion takes, the patch last: release, SHA-256 and size of each (written by the overhaul's pack.py).
PACK_PINS = tuple(Path(__file__).with_name(f'{part}.json') for part in (*PARTS, PATCH))
#: The bookkeeping file naming the packs unpacked into the mod's folder and every file it put there.
RECORD = 'overhaul_pack.json'


def part_of(name: str) -> str:
    """The part holding the file `name`: a family's folder stays together, in the same part in every version."""
    return PARTS[zlib.crc32('/'.join(name.split('/')[:3]).encode()) % len(PARTS)]


def pack_path(pin: Path) -> Path:
    """Where the pack `pin` names is kept once downloaded; a pack put there by hand serves offline."""
    return DATA_ROOT / 'redguard_overhaul' / f'{pin.stem}.zip'


def owed_bytes() -> int:
    """How much of the packs is still to be downloaded, told by the files' sizes alone."""
    sizes = {pack_path(pin): read_pin(pin)['bytes'] for pin in PACK_PINS}
    return sum(size for path, size in sizes.items() if not path.is_file() or path.stat().st_size != size)


def pinned() -> list:
    """The SHA-256 of every pack this version pins."""
    return [read_pin(pin)['sha256'] for pin in PACK_PINS]


def may_download() -> bool:
    """Whether this run may fetch the pack: choosing the overhaul asks for it, so only the environment forbids it."""
    return download_allowed({})


def read_record(folder) -> dict:
    """What the packs put in `folder`: {sha256 (of each), files}, empty when none did."""
    path = ledger_file(folder, RECORD)
    return json.loads(path.read_text('utf-8')) if path.is_file() else {'sha256': [], 'files': []}


def is_current(folder) -> bool:
    """Whether `folder` was filled from the packs this version pins."""
    return read_record(folder)['sha256'] == pinned()


def write_record(folder, files) -> None:
    """Record that the pinned packs put `files` (relative paths) in `folder`."""
    path = ledger_file(folder, RECORD)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({'sha256': pinned(), 'files': sorted(files)}, indent=1), 'utf-8')


def add_files(folder, files) -> None:
    """Count `files` (relative paths) among what the packs put in `folder`."""
    record = read_record(folder)
    record['files'] = sorted({*record['files'], *files})
    ledger_file(folder, RECORD).write_text(json.dumps(record, indent=1), 'utf-8')


def fetch_packs(pins=None) -> list:
    """The path of the pack each of `pins` (all of PACK_PINS) names, downloaded where absent; [] when one cannot be had."""
    paths, pins = [], pins or PACK_PINS
    for place, pin in enumerate(pins, 1):
        label = f'Redguard Remastered, part {place} of {len(pins)}'
        paths.append(pinned_pack(pin, pack_path(pin), label, may_download()))
        if paths[-1] is None:
            return []
    return paths
