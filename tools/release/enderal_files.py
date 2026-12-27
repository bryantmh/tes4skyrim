"""What the Enderal mods read from the player's Enderal install: its records and its Papyrus sources.

See: docs/commentary/enderal.md#install
"""
import os
import zipfile

from core.gui import destinations
from output_layout import DATA_ROOT
from papyrus_compile import compile_standalone

#: The Papyrus sources Enderal ships in its Data folder.
SOURCES_ZIP = 'ScriptsEnderal.zip'
#: Where those sources are unpacked, laid out as a Data folder the compiler step can read.
HEADER_DATA = DATA_ROOT / 'temp' / 'enderal_headers' / 'Data'


def enderal_data(config: dict) -> str:
    """Enderal SE's Data folder, or '' (with a message) when no install holds Forgotten Stories."""
    data = destinations.enderal_data(config)
    if not data:
        print('  ERROR: no Enderal Special Edition install found')
    return data


def _unpack_headers(data: str) -> bool:
    """Unpack Enderal's Papyrus sources once per version of the zip; False when it has none."""
    archive = os.path.join(data, SOURCES_ZIP)
    if not os.path.isfile(archive):
        print(f'  ERROR: {SOURCES_ZIP} not found in {data}')
        return False
    stat = os.stat(archive)
    stamp, state = HEADER_DATA.parent / 'stamp.txt', f'{stat.st_size}:{stat.st_mtime_ns}'
    if stamp.is_file() and stamp.read_text() == state:
        return True
    target = HEADER_DATA / 'Source' / 'Scripts'
    target.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(archive) as z:
        for name in z.namelist():
            if name.lower().endswith('.psc'):
                (target / os.path.basename(name)).write_bytes(z.read(name))
    stamp.write_text(state)
    return True


def compile_scripts(data: str, names, src_dir: str, out_dir: str, headers=()) -> bool:
    """Compile each script of `names` in `src_dir` against Enderal's own sources; True when all built."""
    if not _unpack_headers(data):
        return False
    config = {'tes5DataPath': str(HEADER_DATA)}
    return all([compile_standalone(config, name, src_dir, out_dir, headers) for name in names])
