"""
The registered game installs' files, read as one: each install's archives
(Morrowind's format, and the BSA version asked for: Oblivion's 103, Fallout's
104), then its loose files. The menu art and icon sets read through these.

See: docs/commentary/morrowind_runtime.md#menu-styles
"""

import struct
from pathlib import Path

from asset_convert.sources.bsa_extract import BsaHashIndex, bsa_has, bsa_names, read_bsa_entry, tes4_hash
from asset_convert.sources.bsa_extract_morrowind import is_morrowind_bsa, read_entry, read_index

#: Oblivion's archive version, the one read unless another is asked for.
OBLIVION_BSA = 103


def _norm(rel: str) -> str:
    """A stored path's archive form: lower case, backslashes."""
    return rel.replace('/', chr(92)).strip(chr(92)).lower()


class HashedBsa:
    """One Oblivion- or Fallout-format archive, found by the engine's own name hashes: no path is built per file.

    See: docs/commentary/asset_convert_bsa.md#bsa-name-hash
    """

    def __init__(self, path: Path, fh):
        """Index the open archive `fh` at `path`."""
        self.path = path
        self.index = BsaHashIndex(fh)

    def entry(self, rel: str):
        """`rel`'s `(size, offset, compressed, ordinal)`, or None."""
        folder, _, name = rel.rpartition(chr(92))
        return self.index.file(tes4_hash(folder, folder=True), tes4_hash(name))

    def read(self, rel: str):
        """`rel`'s bytes, or None."""
        hit = self.entry(rel)
        if hit is None:
            return None
        with open(self.path, 'rb') as fh:
            return read_bsa_entry(fh, self.index.version, self.index.flags, (rel, *hit[:3]))

    def under(self, folder: str) -> set:
        """Every stored path directly in `folder` (no trailing backslash)."""
        hit = self.index.folders.get(tes4_hash(folder, folder=True))
        if hit is None:
            return set()
        with open(self.path, 'rb') as fh:
            names = bsa_names(fh, self.index.names)
        return {folder + chr(92) + names[i].lower() for i in range(hit[1], hit[1] + hit[2])}


def _hashed(bsa: Path, version: int):
    """`bsa` indexed when it is in BSA `version` (Oblivion's 103, Fallout's 104), else None."""
    try:
        with open(bsa, 'rb') as fh:
            head = fh.read(8)
            if head[:4] != b'BSA\0' or struct.unpack_from('<I', head, 4)[0] != version:
                return None
            fh.seek(0)
            return HashedBsa(bsa, fh)
    except (OSError, ValueError, struct.error):
        return None


class GameFiles:
    """One install's files by stored path: its Morrowind- and Oblivion-format
    archives (the shipped copy wins, as for every vanilla asset; a later archive
    over an earlier), then loose."""

    def __init__(self, data_dir, version: int = OBLIVION_BSA):
        """Indexes every archive in `data_dir` (the Morrowind format, and BSA `version`)."""
        self.root = Path(data_dir)
        self.morrowind = {}
        self.hashed = []
        for bsa in sorted(self.root.glob('*.bsa')):
            if is_morrowind_bsa(bsa):
                for path, (start, size) in read_index(bsa).items():
                    self.morrowind[path] = (bsa, start, size)
                continue
            archive = _hashed(bsa, version)
            if archive:
                self.hashed.insert(0, archive)

    def has(self, rel: str) -> bool:
        """Whether the install ships `rel`."""
        rel = _norm(rel)
        return (rel in self.morrowind or any(a.entry(rel) for a in self.hashed)
                or (self.root / rel).is_file())

    def under(self, folder: str) -> set:
        """Every stored path directly in `folder`, archived or loose."""
        folder = _norm(folder)
        found = {p for p in self.morrowind if p.startswith(folder + chr(92)) and chr(92) not in p[len(folder) + 1:]}
        found = found.union(*(a.under(folder) for a in self.hashed))
        loose = self.root / folder
        if loose.is_dir():
            found |= {folder + chr(92) + f.name.lower() for f in loose.iterdir() if f.is_file()}
        return found

    def read(self, rel: str):
        """`rel`'s bytes, or None."""
        rel = _norm(rel)
        hit = self.morrowind.get(rel)
        if hit is not None:
            return read_entry(*hit)
        for archive in self.hashed:
            data = archive.read(rel)
            if data is not None:
                return data
        loose = self.root / rel
        return loose.read_bytes() if loose.is_file() else None


class FileChain:
    """Several installs read as one: the first that has a file supplies it."""

    def __init__(self, sources: list):
        self.sources = sources

    def __bool__(self) -> bool:
        """Whether any install is in the chain."""
        return bool(self.sources)

    def under(self, folder: str) -> set:
        """Every stored path directly in `folder` in any install."""
        return set().union(*(source.under(folder) for source in self.sources))

    def read(self, rel: str):
        """`rel`'s bytes from the first install holding it, or None."""
        for source in self.sources:
            data = source.read(rel)
            if data is not None:
                return data
        return None


def install_has(data_dir, rel: str) -> bool:
    """Whether the install at `data_dir` ships `rel`, loose or in any archive, without indexing them all.

    See: docs/commentary/asset_convert_bsa.md#bsa-name-hash
    """
    root = Path(data_dir)
    if (root / _norm(rel)).is_file():
        return True
    for bsa in sorted(root.glob('*.bsa')):
        if is_morrowind_bsa(bsa):
            if _norm(rel) in read_index(bsa):
                return True
        elif bsa_has(bsa, _norm(rel)):
            return True
    return False
