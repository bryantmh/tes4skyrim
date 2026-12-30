"""Redguard's data files from an install folder, its CD image or the install cabinet.

Every reader asks `RedguardFiles.read('maps/ISLAND.RGM')`; where the bytes live
is settled here. A source path may be the installed game's folder, the install
disc's `.cue`/`.bin` (MODE1/2352, ISO 9660, the game inside `DATA1.CAB`), or a
bare `DATA1.CAB`. Nothing is extracted: cabinet members are inflated on demand.

See: docs/commentary/tes4_export_redguard.md#media
"""

import os
import struct
import zlib

RAW_SECTOR = 2352
SECTOR_DATA = 2048
SECTOR_HEADER = 16
#: Magic of an InstallShield 5 cabinet.
CAB_MAGIC = b'ISc('
#: The file that marks a folder or archive as holding Redguard's data.
MARKER = 'WORLD.INI'
#: The shipped name of movie n (MENU.INI's number), as TMRgState.psc's `PlayMovie` spells it.
MOVIE_FILE = 'Redguard.esm Movie {}.bik'
#: Extension of the game's movies, and those of the disc images searched for them.
MOVIE, DISC_IMAGES = '.smk', ('.bin', '.iso', '.img', '.gog')
#: Extensions of the text sheets that list a disc's tracks.
CUE_SHEETS = ('.cue', '.ins')
#: InstallShield file flag: the member is stored deflated in u16-sized chunks.
CAB_COMPRESSED = 4


def _key(path: str) -> str:
    """A case-insensitive lookup key with forward slashes."""
    return path.replace(chr(92), '/').strip('/').lower()


class RawTrack:
    """Byte access to the 2048-byte user data of a MODE1/2352 track image."""

    def __init__(self, path: str):
        self.fh = open(path, 'rb')

    def read(self, offset: int, size: int) -> bytes:
        """`size` bytes of user data starting at logical `offset`; EOFError when the image ends first."""
        out = bytearray()
        while len(out) < size:
            sector, within = divmod(offset + len(out), SECTOR_DATA)
            self.fh.seek(sector * RAW_SECTOR + SECTOR_HEADER + within)
            chunk = self.fh.read(min(SECTOR_DATA - within, size - len(out)))
            if not chunk:
                raise EOFError(f'{self.fh.name}: image ends before byte {offset + size}')
            out += chunk
        return bytes(out)

    def close(self):
        """Close the image file."""
        self.fh.close()


class PlainFile:
    """Byte access to an ordinary file, the same interface as `RawTrack`."""

    def __init__(self, path: str):
        self.fh = open(path, 'rb')

    def read(self, offset: int, size: int) -> bytes:
        """`size` bytes from `offset`."""
        self.fh.seek(offset)
        return self.fh.read(size)

    def close(self):
        """Close the file."""
        self.fh.close()


def iso_files(track) -> dict:
    """{lower path: (byte offset, size)} of every file on an ISO 9660 volume."""
    pvd = track.read(16 * SECTOR_DATA, SECTOR_DATA)
    if pvd[1:6] != b'CD001':
        raise ValueError('no ISO 9660 volume')
    files = {}
    root_lba, root_size = struct.unpack_from('<I', pvd, 158)[0], struct.unpack_from('<I', pvd, 166)[0]
    _walk_dir(track, root_lba, root_size, '', files)
    return files


def _walk_dir(track, lba: int, size: int, prefix: str, files: dict):
    """Add one directory's files (recursively) to `files`."""
    data = track.read(lba * SECTOR_DATA, size)
    at = 0
    while at < len(data):
        length = data[at]
        if length == 0:
            at = (at // SECTOR_DATA + 1) * SECTOR_DATA
            continue
        extent, extent_size = struct.unpack_from('<I', data, at + 2)[0], struct.unpack_from('<I', data, at + 10)[0]
        name_len = data[at + 32]
        name = data[at + 33:at + 33 + name_len].decode('latin1').split(';')[0].rstrip('.')
        is_dir = data[at + 25] & 2
        at += length
        if name_len == 1 and name in ('\0', '\1'):
            continue
        path = f'{prefix}/{name}' if prefix else name
        if is_dir:
            _walk_dir(track, extent, extent_size, path, files)
        else:
            files[_key(path)] = (extent * SECTOR_DATA, extent_size)


class Cabinet:
    """An InstallShield 5 cabinet read in place from `source` at byte `base`."""

    def __init__(self, source, base: int = 0):
        """Read the cabinet's member table; ValueError when it is not a cabinet."""
        self.source, self.base = source, base
        head = source.read(base, 20)
        if head[:4] != CAB_MAGIC:
            raise ValueError('not an InstallShield cabinet')
        descriptor_at = struct.unpack_from('<I', head, 12)[0]
        table_at, table_size = struct.unpack_from('<I4xI', source.read(base + descriptor_at + 0x0c, 12))
        self.members = _cab_members(source.read(base + descriptor_at, table_at + table_size))

    def read(self, member: tuple) -> bytes:
        """One member's expanded bytes."""
        flags, expanded, compressed, offset = member
        if not flags & CAB_COMPRESSED:
            return self.source.read(self.base + offset, expanded)
        packed = self.source.read(self.base + offset, compressed)
        out = bytearray()
        at = 0
        while at < len(packed) and len(out) < expanded:
            chunk = struct.unpack_from('<H', packed, at)[0]
            out += zlib.decompressobj(-15).decompress(packed[at + 2:at + 2 + chunk])
            at += 2 + chunk
        return bytes(out)


def _cab_members(table: bytes) -> dict:
    """{lower path: (flags, expanded, compressed, data offset)} from a cabinet descriptor."""
    file_table, dir_count, file_count = (struct.unpack_from('<I', table, 0x0c + k)[0] for k in (0, 16, 28))
    offsets = struct.unpack_from(f'<{dir_count + file_count}I', table, file_table)
    names = [_cstr(table, file_table + offsets[i]) for i in range(dir_count)]
    members = {}
    for i in range(file_count):
        q = file_table + offsets[dir_count + i]
        name_at, dir_index, flags = struct.unpack_from('<IIH', table, q)
        expanded, compressed = struct.unpack_from('<II', table, q + 10)
        data_at = struct.unpack_from('<I', table, q + 18 + 0x14)[0]
        folder = names[dir_index] if dir_index < len(names) else ''
        members[_key(f'{folder}/{_cstr(table, file_table + name_at)}')] = (flags, expanded, compressed, data_at)
    return members


def _cstr(data: bytes, at: int) -> str:
    """A NUL-terminated cp1252 string."""
    return data[at:data.index(b'\0', at)].decode('latin1')


class RedguardFiles:
    """Redguard's files by path, whatever holds them. Use `open_redguard`."""

    def __init__(self, label: str, lookup: dict, reader, closers=()):
        self.label, self._lookup, self._reader, self._closers = label, lookup, reader, closers

    def names(self) -> list:
        """Every file path (lower case, forward slashes)."""
        return sorted(self._lookup)

    def exists(self, path: str) -> bool:
        """True when the source holds `path` (any case)."""
        return _key(path) in self._lookup

    def read(self, path: str) -> bytes:
        """The bytes of `path`; KeyError when absent."""
        return self._reader(self._lookup[_key(path)])

    def close(self):
        """Release open image or cabinet files."""
        for close in self._closers:
            close()

    def __enter__(self):
        """Use in a `with` block, which closes the source at its end."""
        return self

    def __exit__(self, *_exc):
        """Close the source."""
        self.close()


def open_redguard(path: str) -> RedguardFiles:
    """Redguard's files from a folder, a `.cue`/`.bin` install disc or a `DATA1.CAB`."""
    if os.path.isdir(path):
        return _from_folder(path)
    if path.lower().endswith('.cue'):
        path = _cue_data_track(path)
    if path.lower().endswith('.cab'):
        plain = PlainFile(path)
        cab = Cabinet(plain)
        return RedguardFiles(path, cab.members, cab.read, (plain.close,))
    return _from_disc(path)


def _game_folders(root: str) -> tuple:
    """Where an install at `root` may keep its files: there, or in its Redguard subfolder."""
    return root, os.path.join(root, 'Redguard'), os.path.join(root, 'Redguard', 'Redguard')


def _from_folder(root: str) -> RedguardFiles:
    """An installed copy: the folder holding WORLD.INI, or its Redguard subfolder."""
    for candidate in _game_folders(root):
        if os.path.isfile(os.path.join(candidate, MARKER)):
            lookup = {}
            for folder, _, names in os.walk(candidate):
                for name in names:
                    full = os.path.join(folder, name)
                    lookup[_key(os.path.relpath(full, candidate))] = full
            return RedguardFiles(candidate, lookup, _read_whole)
    raise FileNotFoundError(f'{root}: no {MARKER}, not a Redguard install')


def _read_whole(path: str) -> bytes:
    """A whole loose file."""
    with open(path, 'rb') as fh:
        return fh.read()


def _from_disc(bin_path: str) -> RedguardFiles:
    """The install disc: DATA1.CAB inside the image's ISO 9660 volume."""
    track = RawTrack(bin_path)
    files = iso_files(track)
    if 'data1.cab' not in files:
        track.close()
        raise FileNotFoundError(f'{bin_path}: no DATA1.CAB, not the Redguard install disc')
    cab = Cabinet(track, files['data1.cab'][0])
    return RedguardFiles(bin_path, cab.members, cab.read, (track.close,))


def movie_images(source: str):
    """Yield the disc images that may hold the movies: in the source's folder, its game folder, those beside it and the one above."""
    home = os.path.abspath(source if os.path.isdir(source) else os.path.dirname(source))
    parent = os.path.dirname(home)
    beside = [os.path.join(parent, name) for name in sorted(os.listdir(parent))]
    for folder in [home, *_game_folders(home)[1:], *(f for f in beside if os.path.isdir(f) and f != home), parent]:
        try:
            names = sorted(os.listdir(folder))
        except OSError:
            continue
        yield from (os.path.join(folder, n) for n in names if n.lower().endswith(DISC_IMAGES))


def _open_volume(path: str):
    """The ISO 9660 volume in the image `path` as (track, files), raw or plain sectors; None when it holds none."""
    for reader in (RawTrack, PlainFile):
        track = reader(path)
        try:
            return track, iso_files(track)
        except (ValueError, EOFError, struct.error, IndexError):
            track.close()
    return None


def _play_disc(source: str):
    """(image path, track, files) of the disc image near `source` that holds the movies, or None."""
    for image in movie_images(source):
        volume = _open_volume(image)
        if volume is None:
            continue
        track, files = volume
        if any(name.endswith(MOVIE) for name in files):
            return image, track, files
        track.close()
    return None


def play_disc_sheet(source: str) -> str | None:
    """The cue sheet, beside the play disc's image, that names that image; None without one."""
    found = _play_disc(source)
    if found is None:
        return None
    image, track, _ = found
    track.close()
    folder, name = os.path.split(image)
    for sheet in sorted(os.listdir(folder)):
        if sheet.lower().endswith(CUE_SHEETS):
            path = os.path.join(folder, sheet)
            with open(path, encoding='latin1') as fh:
                if f'"{name}"'.lower() in fh.read().lower():
                    return path
    return None


def open_movies(source: str) -> RedguardFiles | None:
    """The files that include Redguard's movies: the install folder's own, or a disc image near `source`; else None.

    See: docs/commentary/asset_convert_redguard_movies.md#where-they-are
    """
    if os.path.isdir(source):
        files = _from_folder(source)
        if any(name.endswith(MOVIE) for name in files.names()):
            return files
    found = _play_disc(source)
    if found is None:
        return None
    image, track, files = found
    return RedguardFiles(image, files, lambda where: track.read(*where), (track.close,))


def _cue_data_track(cue_path: str) -> str:
    """The first MODE1 track's image file named in a cue sheet."""
    current = None
    with open(cue_path, encoding='latin1') as fh:
        for line in fh:
            words = line.strip().split('"')
            if line.strip().upper().startswith('FILE') and len(words) >= 2:
                current = os.path.join(os.path.dirname(cue_path), words[1])
            elif 'MODE1' in line.upper() and current:
                return current
    raise FileNotFoundError(f'{cue_path}: no MODE1 data track')
