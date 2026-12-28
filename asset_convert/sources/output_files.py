"""Read converted output whether a file is loose or stored in its folder's archives.

A packed output folder (one holding `bsa_pack`'s manifest) may keep a file only
inside one of its archives (`<stem>.bsa`, `<stem> - Part N.bsa`). Every
call takes an absolute path inside an output folder and looks loose first, then
in that folder's archives, ignoring case. Each archive's directory is read once
per process; `forget` drops a folder after its archives change.
See: docs/commentary/asset_convert_bsa.md#archive-only-output
"""
import glob
import io
import json
import os
import shutil
import struct
import threading
import time
import zlib
from collections import namedtuple
from pathlib import Path

import lz4.frame

from asset_convert.sources import bsa_extract
from asset_convert.sources.bsa_write import compress_bytes, compresses
from asset_convert.texture import texture_prune
from output_layout import ledger_file

# ---------------------------------------------------------------------------
# Names shared with the packer
# ---------------------------------------------------------------------------

#: Per-folder record of what the archives hold; its presence marks a packed folder.
MANIFEST_NAME = '.bsa_pack_manifest.json'
#: Archive paths a step removed since the last pack, one per line; the next pack drops them.
DISCARDED_NAME = '.bsa_pack_discarded.txt'

#: Loose-only: SKSE sees no archived file, nor does BinkOpen. See: docs/reference/tes_runtime_fragments.md#never-packed
LOOSE_ONLY_DIRS = frozenset(['skse', 'video'])

#: Archive flag (v104+): each payload starts with its own path.
_EMBED_NAMES = 0x0100

#: One stored file: the archive, where its payload starts, its stored length, how it is stored.
Member = namedtuple('Member', 'bsa offset size compressed embedded version')

#: The `Member.version` of a zip entry (`archive.zip_members`): `bsa` is the zip, a compressed payload raw deflate.
ZIP_VERSION = -1


def rel_key(rel) -> str:
    """An archive path as stored: lower case, backslash-separated, no leading slash."""
    return str(rel).replace('/', '\\').strip('\\').lower()


def storable(path: str) -> bool:
    """Whether an archive path fits the format: one-byte name lengths and one byte per character."""
    try:
        path.encode('latin-1')
    except UnicodeEncodeError:
        return False
    return len(path) < 255


def pruned(rel: str) -> bool:
    """Whether `texture_prune` keeps this archive path out of the archives."""
    top, _, rest = rel.partition('\\')
    return top == 'textures' and texture_prune.is_excluded(rest.replace('\\', '/'))


def archived(rel: str) -> bool:
    """Whether the pack puts the archive path `rel` in the archives: storable, not pruned, not loose-only."""
    return storable(rel) and not pruned(rel) and rel.split('\\', 1)[0] not in LOOSE_ONLY_DIRS


# ---------------------------------------------------------------------------
# One packed folder
# ---------------------------------------------------------------------------

class _Folder:
    """A packed output folder: its archives' members and the manifest's file signatures."""

    def __init__(self, root: str):
        """Read every archive's directory at `root`, less what `discard` marked, and the manifest's signatures."""
        self.root = root
        self.members = {}
        for name in sorted(os.listdir(root)):
            if name.lower().endswith('.bsa'):
                self.members.update(_read_members(os.path.join(root, name)))
        for rel in discarded(root):
            self.members.pop(rel, None)
        try:
            with open(ledger_file(root, MANIFEST_NAME), encoding='utf-8') as fh:
                self.sigs = json.load(fh).get('files', {})
        except (OSError, ValueError):
            self.sigs = {}
        for rel, write in pending(root).items():
            if write.member is None:
                self.members.pop(rel, None)
            else:
                self.members[rel] = write.member
                self.sigs[rel] = [write.size, write.time]
        self.dirs = set()
        for rel in self.members:
            self.add_dirs(rel)

    def add_dirs(self, rel: str) -> None:
        """Record every folder above archive path `rel`."""
        parts = rel.split('\\')[:-1]
        self.dirs.update('\\'.join(parts[:i]) for i in range(1, len(parts) + 1))


def _read_members(bsa: str) -> dict:
    """{archive path: Member} for one archive; an unreadable one holds nothing."""
    try:
        with open(bsa, 'rb') as fh:
            version, flags, entries = bsa_extract.read_bsa_directory(fh)
    except (OSError, ValueError, struct.error, IndexError):
        return {}
    embedded = bool(version >= 104 and flags & _EMBED_NAMES)
    return {path.lower(): Member(bsa, offset, size, compressed, embedded, version)
            for path, size, offset, compressed in entries}


#: {normcased directory: _Folder, or None when it is not a packed folder}.
_FOLDERS = {}


def _norm(path) -> str:
    """`path` absolute and normcased, the cache key of a folder."""
    return os.path.normcase(os.path.abspath(str(path)))


def _folder(root: str):
    """The cached `_Folder` at `root`, or None when it holds neither a manifest nor a pending store."""
    key = _norm(root)
    if key not in _FOLDERS:
        packed = ledger_file(root, MANIFEST_NAME).is_file() or os.path.isdir(os.path.join(root, PENDING_DIR))
        _FOLDERS[key] = _Folder(os.path.abspath(root)) if packed else None
    return _FOLDERS[key]


def _locate(path):
    """(packed folder holding `path`, its archive path), or (None, None)."""
    path = os.path.abspath(str(path))
    cur = os.path.dirname(path)
    while True:
        folder = _folder(cur)
        if folder is not None:
            return folder, rel_key(os.path.relpath(path, cur))
        parent = os.path.dirname(cur)
        if parent == cur:
            return None, None
        cur = parent


def forget(root=None) -> None:
    """Drop the cached archives of the folder at `root` (every folder when None)."""
    if root is None:
        _FOLDERS.clear()
    else:
        _FOLDERS.pop(_norm(root), None)


# ---------------------------------------------------------------------------
# Reading
# ---------------------------------------------------------------------------

def read_member(m: Member) -> bytes:
    """The original bytes of one stored file."""
    with open(m.bsa, 'rb') as fh:
        fh.seek(m.offset)
        size = m.size
        if m.embedded:
            skip = fh.read(1)[0]
            fh.seek(skip, 1)
            size -= 1 + skip
        data = fh.read(size)
    if not m.compressed:
        return data
    if m.version == ZIP_VERSION:
        return zlib.decompress(data, -15)
    return lz4.frame.decompress(data[4:]) if m.version >= 105 else zlib.decompress(data[4:])


def read_head(m: Member, size: int) -> bytes:
    """The first `size` original bytes of one stored file, unpacking no more than those where the codec allows."""
    if m.compressed and (m.version == ZIP_VERSION or m.version >= 105):
        return read_member(m)[:size]
    with open(m.bsa, 'rb') as fh:
        fh.seek(m.offset)
        skip = 1 + fh.read(1)[0] if m.embedded else 0
        skip += 4 * m.compressed
        fh.seek(m.offset + skip)
        unpacker, head, left = zlib.decompressobj(), b'', m.size - skip
        if not m.compressed:
            return fh.read(min(left, size))
        while len(head) < size and left > 0 and not unpacker.eof:
            data = fh.read(min(left, size))
            left -= len(data)
            head += unpacker.decompress(data, size - len(head))
    return head


def member(path):
    """The archive Member storing `path`, or None (a loose copy is not consulted)."""
    folder, rel = _locate(path)
    return folder.members.get(rel) if folder is not None else None


def source(path):
    """`path` as a str when loose, its Member when only archived, else None; both picklable."""
    if os.path.isfile(path):
        return str(path)
    return member(path)


def read_source(src) -> bytes:
    """The bytes of a `source` result."""
    if isinstance(src, Member):
        return read_member(src)
    with open(src, 'rb') as fh:
        return fh.read()


def exists(path) -> bool:
    """Whether `path` is a loose file or stored in its folder's archives."""
    return os.path.isfile(path) or member(path) is not None


def is_dir(path) -> bool:
    """Whether `path` is a loose folder or a folder inside its folder's archives."""
    if os.path.isdir(path):
        return True
    folder, rel = _locate(os.path.join(str(path), '_'))
    return folder is not None and rel.rpartition('\\')[0] in folder.dirs


def read_bytes(path) -> bytes:
    """The bytes of `path`, loose or archived; FileNotFoundError when neither."""
    src = source(path)
    if src is None:
        raise FileNotFoundError(str(path))
    return read_source(src)


def open_binary(path):
    """A readable binary file object for `path`, loose or archived."""
    if os.path.isfile(path):
        return open(path, 'rb')
    return io.BytesIO(read_bytes(path))


def signature(path):
    """[size, mtime_ns] of `path`: the loose file's, else the one the last pack recorded; None if absent."""
    if os.path.isfile(path):
        st = os.stat(path)
        return [st.st_size, st.st_mtime_ns]
    folder, rel = _locate(path)
    if folder is None or rel not in folder.members:
        return None
    return folder.sigs.get(rel)


def copy_to(path, dest) -> None:
    """Copy `path` (loose or archived) to the real file `dest`, creating its folder."""
    Path(dest).parent.mkdir(parents=True, exist_ok=True)
    if os.path.isfile(path):
        shutil.copy2(path, dest)
        return
    with open(dest, 'wb') as fh:
        fh.write(read_bytes(path))


def mirror_archived(directory, dest, suffix: str = '') -> int:
    """Make `dest` hold exactly the files under `directory` that only its archives store; returns how many.

    Each copy keeps the size and mtime the pack recorded, so one already
    matching is not rewritten; anything else in `dest` is removed.
    """
    dest = Path(dest)
    wanted = _archived_only(directory, suffix)
    if dest.is_dir():
        for old in [p for p in dest.rglob('*') if p.is_file()]:
            if rel_key(old.relative_to(dest)) not in wanted:
                old.unlink()
    for rel, m in wanted.items():
        _restore(os.path.join(str(directory), rel), m, dest.joinpath(*rel.split('\\')))
    return len(wanted)


def unpack(directory, suffix: str = '') -> int:
    """Write every file under `directory` that only its archives store back to its loose path; returns how many.

    Each keeps the size and mtime the pack recorded, so the next pack reuses it
    unchanged and drops the loose copy again. For tools that read a folder loose.
    """
    wanted = _archived_only(directory, suffix)
    for rel, m in wanted.items():
        path = os.path.join(str(directory), *rel.split('\\'))
        _restore(path, m, path)
    return len(wanted)


def _archived_only(directory, suffix: str) -> dict:
    """{path relative to `directory`: Member} for each file under it with no loose copy."""
    return {rel: m for rel, m in files_under(directory, suffix).items() if isinstance(m, Member)}


def _restore(path, m: Member, dest) -> None:
    """Write archived `path` to `dest` with the pack's recorded size and mtime, unless `dest` already matches."""
    sig = signature(path) or [m.size, 0]
    if os.path.isfile(dest) and [os.stat(dest).st_size, os.stat(dest).st_mtime_ns] == sig:
        return
    Path(dest).parent.mkdir(parents=True, exist_ok=True)
    with open(dest, 'wb') as fh:
        fh.write(read_member(m))
    os.utime(dest, ns=(sig[1], sig[1]))


# ---------------------------------------------------------------------------
# Listing and removing
# ---------------------------------------------------------------------------

def files_under(directory, suffix: str = '') -> dict:
    """{path relative to `directory`, lowercase with backslashes: `source`} for every file under it.

    Loose files win over archived ones; `suffix` filters by lowercase ending.
    """
    out = {}
    folder, rel = _locate(os.path.join(str(directory), '_'))
    if folder is not None:
        prefix = rel.rpartition('\\')[0]
        lead = prefix + '\\' if prefix else ''
        for key, m in folder.members.items():
            if key.startswith(lead) and key.endswith(suffix):
                out[key[len(lead):]] = m
    base = str(directory)
    for root, _dirs, files in os.walk(base):
        for name in files:
            full = os.path.join(root, name)
            key = rel_key(os.path.relpath(full, base))
            if key.endswith(suffix):
                out[key] = full
    return out


def discard(path) -> bool:
    """Remove `path` loose and, when archived or pending, mark it for the next pack to drop; True if anything
    went."""
    gone = os.path.isfile(path)
    if gone:
        os.remove(path)
    root = _pending_root(path)
    if root is not None and member(path) is not None:
        _remove_pending(root, path)
        return True
    return discard_archived([path]) > 0 or gone


def discard_archived(paths) -> int:
    """Mark each path's archived copy for the next pack to drop, leaving loose copies alone; returns how many."""
    marks = {}
    for path in paths:
        folder, rel = _locate(path)
        if folder is not None and rel in folder.members:
            del folder.members[rel]
            marks.setdefault(folder.root, []).append(rel)
    for root, rels in marks.items():
        path = ledger_file(root, DISCARDED_NAME)
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, 'a', encoding='utf-8') as fh:
            fh.write(''.join(rel + '\n' for rel in rels))
    return sum(len(rels) for rels in marks.values())


def discarded(root) -> set:
    """The archive paths `discard` marked in the folder at `root`."""
    try:
        with open(ledger_file(root, DISCARDED_NAME), encoding='utf-8') as fh:
            return {line.strip() for line in fh if line.strip()}
    except OSError:
        return set()


# ---------------------------------------------------------------------------
# Pending payloads: files written straight for the next pack
# ---------------------------------------------------------------------------

#: Folder of an output folder where stages append the stored payloads of the next pack.
PENDING_DIR = '_bsa_pending'
#: Env var: the output folders (os.pathsep-separated) whose archived files are written to PENDING_DIR.
PENDING_ENV = 'TES_PACK_PENDING'
#: The `compressed` field of an index line that removes its path.
_REMOVED = 'x'

#: One pending write: its Member (None when it removes the path), raw size and time in ns.
Pending = namedtuple('Pending', 'member size time')


class _Store:
    """This process's chunk and index in one folder's pending store; appends are thread-safe."""

    def __init__(self, root: str):
        """Open a new chunk and index named for this process."""
        folder = os.path.join(root, PENDING_DIR)
        os.makedirs(folder, exist_ok=True)
        stem = os.path.join(folder, f'{os.getpid()}-{time.time_ns()}')
        self.chunk = stem + '.bin'
        self._data = open(self.chunk, 'ab')
        self._index = open(stem + '.idx', 'a', encoding='utf-8')
        self._lock = threading.Lock()

    def add(self, rel: str, data: bytes) -> Member:
        """Append `data` for archive path `rel`, stored as the pack stores it; its Member."""
        compressed = compresses(rel)
        payload = compress_bytes(data) if compressed else data
        with self._lock:
            offset = self._data.tell()
            self._data.write(payload)
            self._data.flush()
            self._line(rel, int(compressed), offset, len(payload), len(data))
        return Member(self.chunk, offset, len(payload), compressed, False, 105)

    def remove(self, rel: str) -> None:
        """Record that archive path `rel` is gone."""
        with self._lock:
            self._line(rel, _REMOVED, 0, 0, 0)

    def close(self) -> None:
        """Close the chunk and the index."""
        self._data.close()
        self._index.close()

    def _line(self, rel: str, compressed, offset: int, length: int, size: int) -> None:
        """Write and flush one index line; the caller holds the lock."""
        self._index.write(f'{rel}\t{compressed}\t{offset}\t{length}\t{size}\t{time.time_ns()}\n')
        self._index.flush()


_STORES: 'dict[str, _Store]' = {}
_STORES_LOCK = threading.Lock()


def _store(root: str) -> _Store:
    """This process's store in the folder at `root`."""
    key = _norm(root)
    with _STORES_LOCK:
        if key not in _STORES:
            _STORES[key] = _Store(root)
        return _STORES[key]


def _pending_root(path):
    """The straight-packed output folder holding `path`, or None."""
    roots = os.environ.get(PENDING_ENV)
    if not roots:
        return None
    full = _norm(path)
    for root in roots.split(os.pathsep):
        if root and full.startswith(_norm(root) + os.sep):
            return os.path.abspath(root)
    return None


def write_output(path, data: bytes) -> None:
    """Write the output file `path`: into its folder's pending store when the folder packs straight and the
    archives hold it, else loose. A loose copy of a pending file is removed.

    See: docs/commentary/asset_convert_bsa.md#straight-to-archive
    """
    root = _pending_root(path)
    rel = rel_key(os.path.relpath(path, root)) if root else ''
    if not rel or not archived(rel):
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        with open(path, 'wb') as fh:
            fh.write(data)
        return
    m = _store(root).add(rel, data)
    try:
        os.remove(path)
    except FileNotFoundError:
        pass
    _note(root, rel, m)


def _remove_pending(root: str, path) -> None:
    """Record `path` as removed in the pending store of the folder at `root`."""
    rel = rel_key(os.path.relpath(path, root))
    _store(root).remove(rel)
    _note(root, rel, None)


def _note(root: str, rel: str, m) -> None:
    """Show this process's own pending write in its cached view of the folder."""
    key = _norm(root)
    folder = _FOLDERS.get(key)
    if folder is None:
        _FOLDERS.pop(key, None)
        return
    if m is None:
        folder.members.pop(rel, None)
    else:
        folder.members[rel] = m
        folder.add_dirs(rel)


def _index_lines(idx: str):
    """Yield (archive path, Pending) per complete line of one index file."""
    chunk = idx[:-4] + '.bin'
    with open(idx, encoding='utf-8') as fh:
        for line in fh:
            fields = line.rstrip('\n').split('\t')
            if len(fields) != 6:
                continue
            rel, compressed, offset, length, size, stamp = fields
            m = None if compressed == _REMOVED else Member(chunk, int(offset), int(length),
                                                            compressed == '1', False, 105)
            yield rel, Pending(m, int(size), int(stamp))


def pending(root) -> 'dict[str, Pending]':
    """{archive path: the latest Pending write} across every process's index in the folder at `root`."""
    latest = {}
    for idx in glob.glob(os.path.join(str(root), PENDING_DIR, '*.idx')):
        for rel, write in _index_lines(idx):
            if rel not in latest or latest[rel].time <= write.time:
                latest[rel] = write
    return latest


def close_pending() -> None:
    """Close this process's pending files; later writes open new ones."""
    with _STORES_LOCK:
        for store in _STORES.values():
            store.close()
        _STORES.clear()


def drop_pending(root) -> None:
    """Delete the pending store of the folder at `root`, after a pack has taken it in."""
    close_pending()
    shutil.rmtree(os.path.join(str(root), PENDING_DIR), ignore_errors=True)
    forget(root)


def unpack_pending(root) -> int:
    """Write every pending file of the folder at `root` to its loose path, then delete the store; how many."""
    writes = {rel: w for rel, w in pending(root).items() if w.member is not None}
    for rel, w in writes.items():
        dest = os.path.join(str(root), *rel.split('\\'))
        Path(dest).parent.mkdir(parents=True, exist_ok=True)
        with open(dest, 'wb') as fh:
            fh.write(read_member(w.member))
    drop_pending(root)
    return len(writes)
