"""Read BSA archives of every generation, say which a plugin claims, and extract them.

A game Data plugin reads its archives in place (`source_view`); extraction
remains for an imported mod's archives (`mod_ingest`), cached by a manifest.
Reads TES4, FO3 and Skyrim LE/SE archives natively; Morrowind's are read by
bsa_extract_morrowind.
"""
import functools
import json
import os
import struct
import zlib
from concurrent.futures import Future, ProcessPoolExecutor
from pathlib import Path
import lz4.frame
from asset_convert.sources.bsa_extract_morrowind import (
    is_morrowind_bsa, read_table as read_morrowind_table)
from asset_convert.sources.bsa_extract_worker import extract_chunk
from core.worker_budget import worker_count

# ---------------------------------------------------------------------------
# Which archives a plugin claims
# ---------------------------------------------------------------------------


#: Extra archive bases per stem, in probe order. See: docs/commentary/asset_convert_mod_ingest.md#update-bsa
_EXTRA_BSA_BASES = {
    "nehrim": ["N", "L"],
    "falloutnv": ["Fallout", "Update"],
    "fallout3": ["Fallout"],
    "arktwend_english": ["Morrowind", "Bloodmoon", "Tribunal"],
    "arktwend 2.0.0 (de)": ["Morrowind", "Bloodmoon", "Tribunal"],
    "ma_rok_eng v0001": ["Morrowind", "Tribunal", "Bloodmoon", "marok"],
    "ma_rok_1.00": ["Morrowind", "Tribunal", "Bloodmoon", "marok"],
}

#: Plugin stem -> bases it alone extracts, last. See: docs/commentary/asset_convert_mod_ingest.md#merged-archives
_MERGED_DLC_BSA_BASES = {
    "oblivion": ["DLCShiveringIsles"],
    "falloutnv": ["TaleOfTwoWastelands"],
}

#: Plugin stems whose archives a plugin of `_MERGED_DLC_BSA_BASES` extracts, so they extract none.
_SUPPRESSED_BSA_BASES = {
    base.lower()
    for bases in _MERGED_DLC_BSA_BASES.values()
    for base in bases
}


def is_suppressed(source_file) -> bool:
    """Whether `source_file`'s archives belong to the plugin they were merged into (`_MERGED_DLC_BSA_BASES`)."""
    return Path(source_file).stem.lower() in _SUPPRESSED_BSA_BASES


#: Archive names probed per base, in read order (`Anchorage - Main`, Nehrim's `Textures1/2`, Oblivion's `Voices1/2`).
_NAMED_SUFFIXES = (" - Main", " - Meshes", " - Meshes2", " - Distant Objects", " - Textures - Compressed",
                   " - Textures", " - Textures1", " - Textures2", " - Sounds", " - Sound", " - Misc", " - Faces",
                   " - Voices", " - Voices1", " - Voices2", " - MenuVoices", "")

#: What may follow a plugin's name in an archive the plugin loads by name.
_ASSOCIATION_SEPARATORS = (" ", "-", "_")


def get_bsa_files(data_path, source_file):
    """Every BSA a source plugin claims, by name, in the game's Data folder.

    Its stem's named archives and every other archive associated with the stem, less those a plugin of the folder
    owns more closely (`_owned`); then the archives of the extra bases it is registered with. A plugin whose
    archives another was merged into gets none.
    See: docs/commentary/asset_convert_mod_ingest.md#bsa-naming-per-game
    See: docs/commentary/asset_convert_mod_ingest.md#archive-association
    """
    if is_suppressed(source_file):
        return []
    data_dir, stem = Path(data_path), Path(source_file).stem
    extra = _EXTRA_BSA_BASES.get(stem.lower(), []) + _MERGED_DLC_BSA_BASES.get(stem.lower(), [])
    own = _named(data_dir, [stem]) + sorted(data_dir / name for name in folder_files(data_dir).values()
                                            if name.lower().endswith(".bsa") and _associates(stem, name))
    found = _owned(data_dir, Path(source_file).name, own) + _named(data_dir, extra)
    return list({str(p).lower(): p for p in found}.values())


def folder_files(folder) -> dict:
    """{lowercased name: name} of the files right in `folder`, listed again only when the folder changes; {} when
    it is not there."""
    try:
        return _listed(str(folder), os.stat(folder).st_mtime_ns)
    except OSError:
        return {}


@functools.lru_cache(maxsize=8)
def _listed(folder: str, _changed: int) -> dict:
    """`folder_files` of a folder as it was at its modification time `_changed`."""
    with os.scandir(folder) as entries:
        return {entry.name.lower(): entry.name for entry in entries if entry.is_file()}


def _named(data_dir: Path, bases: list) -> list:
    """The `_NAMED_SUFFIXES` archives of each base that exist in `data_dir`, in probe order."""
    present = folder_files(data_dir)
    return [data_dir / f"{base}{suffix}.bsa" for base in bases for suffix in _NAMED_SUFFIXES
            if f"{base}{suffix}.bsa".lower() in present]


def _associates(stem: str, archive: str) -> bool:
    """Whether the plugin named `stem` loads `archive` by name: `<stem>.bsa`, or `<stem>` and a separator first."""
    low, name = stem.lower(), archive.lower()
    return name == f"{low}.bsa" or (name.startswith(low) and name[len(low):len(low) + 1] in _ASSOCIATION_SEPARATORS)


def _owned(data_dir: Path, plugin: str, archives: list) -> list:
    """`archives` less those another plugin of `data_dir` owns: the longest associated stem wins, an .esm its .esp.

    See: docs/commentary/asset_convert_mod_ingest.md#archive-association
    """
    if not archives:
        return []
    plugins = {name for low, name in folder_files(data_dir).items() if low.endswith((".esm", ".esp"))} | {plugin}

    def owner(archive: str) -> str:
        """The plugin of `data_dir` that owns `archive`."""
        return max((p for p in plugins if _associates(Path(p).stem, archive)),
                   key=lambda p: (len(Path(p).stem), p.lower().endswith(".esm"), p.lower()), default=plugin)
    return [a for a in archives if owner(a.name).lower() == plugin.lower()]


def should_extract_file(filepath):
    """Check if a file from BSA is an asset we want to extract.

    We extract: meshes (.nif), textures (.dds), sounds (.wav, .mp3),
    and misc assets (.kf animations, .tri face data, .egt eye glow).
    We skip: lip files.
    """
    fp = str(filepath).lower()

    # Skip lip files
    if fp.endswith('.lip'):
        return False

    return True


# The top-level asset folders that keep their own name under export/<plugin>/.
# Anything else is filed under misc/ (Oblivion's DistantLOD\, Docs\, ...).
ASSET_CATEGORIES = ('meshes', 'trees', 'textures', 'sound', 'music')


def split_category(filepath):
    """Split an asset path into (category, rest-of-path).

    ONE definition, shared by BSA extraction and mod-archive ingest: a loose
    file and the same file inside a BSA must land in exactly the same place, or
    every stage downstream sees two different trees for the same mod.

    `rest` keeps its original separators; callers split it themselves, because
    BSA paths are always Windows-style backslash regardless of host OS.
    """
    lower = str(filepath).lower().replace('/', '\\')
    for cat in ASSET_CATEGORIES:
        if lower.startswith(cat + '\\'):
            return cat, str(filepath)[len(cat) + 1:]
    return 'misc', str(filepath)


def categorize(filepath):
    """`split_category` as one forward-slash relative path.

    e.g. 'Meshes\\foo\\bar.nif' -> 'meshes/foo/bar.nif'.
    """
    category, rest = split_category(filepath)
    parts = [p for p in rest.replace('\\', '/').split('/') if p]
    return '/'.join([category] + parts)


# ---------------------------------------------------------------------------
# Extraction manifest
# ---------------------------------------------------------------------------

#: Records each extracted BSA's path, size and file count in the folder it filled.
MANIFEST_NAME = '.bsa_extract_manifest.json'


def load_manifest(extract_dir):
    """Load extraction manifest to check what's already been extracted."""
    manifest_path = Path(extract_dir) / MANIFEST_NAME
    if manifest_path.exists():
        with open(manifest_path) as f:
            return json.load(f)
    return {'extracted_bsas': {}}


def save_manifest(extract_dir, manifest):
    """Save extraction manifest."""
    manifest_path = Path(extract_dir) / MANIFEST_NAME
    os.makedirs(extract_dir, exist_ok=True)
    with open(manifest_path, 'w') as f:
        json.dump(manifest, f, indent=2)


# ---------------------------------------------------------------------------
# BSA archive reading
# ---------------------------------------------------------------------------
#: Archive flag: files are compressed unless their size carries `_FILE_COMPRESS`.
_ARCH_COMPRESS = 0x0004

#: Archive flag (v104+): each file's data starts with its own bstring path.
_ARCH_EMBED_NAME = 0x0100

#: File size bit that INVERTS the archive's compression default for that file.
_FILE_COMPRESS = 0x40000000

#: Bits the TES4 BSA hash sets in its low word for these extensions.
_EXT_HASH_BITS = {'.kf': 0x80, '.nif': 0x8000, '.dds': 0x8080, '.wav': 0x80000000}


def read_bsa_directory(fh, under: tuple = ()):
    """Parse the directory of an open TES4/FO3/Skyrim LE/SE BSA (v103/104/105).

    Returns (version, archive_flags, [(path, size, offset, compressed)]), of the
    folders `under` alone (lowercase, each ending in a backslash) when given.
    Folder records are 24 bytes in v105 (64-bit offset) and 16 before it; file
    records are 16 in every version (xEdit wbBSArchive.pas).
    """
    head = fh.read(36)
    if head[:4] != b'BSA\x00':
        raise ValueError(f'Not a BSA file: {fh.name}')
    version, dir_offset, flags, folder_count, _, _, names_len, _ = struct.unpack_from('<8I', head, 4)
    fh.seek(dir_offset)
    record_size = 24 if version >= 105 else 16
    counts = [struct.unpack_from('<I', fh.read(record_size), 8)[0] for _ in range(folder_count)]
    records = []
    for count in counts:
        folder = fh.read(fh.read(1)[0]).rstrip(b'\x00').decode('latin-1')
        table = fh.read(16 * count)
        if under and not (folder.lower().replace('/', '\\') + '\\').startswith(under):
            records += [None] * count
            continue
        records += [(folder, size, offset) for size, offset in struct.iter_unpack('<8xII', table)]
    if under and not any(records):
        return version, flags, []
    names = fh.read(names_len).decode('latin-1').split('\x00')
    default = bool(flags & _ARCH_COMPRESS)
    return version, flags, [
        ('\\'.join(filter(None, (folder, name))), size & ~_FILE_COMPRESS, offset,
         default ^ bool(size & _FILE_COMPRESS))
        for (folder, size, offset), name in ((r, n) for r, n in zip(records, names) if r)]


class BsaHashIndex:
    """An open TES4/FO3/Skyrim BSA's directory, found by the engine's name hashes: only the folder table is read
    up front, and a folder's file records are unpacked the first time a file in it is asked for.

    `version`, `flags`, `folders` (`{folder hash: (records at, first file ordinal, file count)}`) and `names`
    (`(offset, length)` of the file-name block, for `bsa_names`).
    See: docs/commentary/asset_convert_bsa.md#bsa-name-hash
    """

    def __init__(self, fh):
        """Read the header, the folder table and the raw file-record block of `fh`."""
        head = fh.read(36)
        if head[:4] != b'BSA\x00':
            raise ValueError(f'Not a BSA file: {fh.name}')
        self.version, dir_offset, self.flags, folder_count, file_count, _, names_len, _ = \
            struct.unpack_from('<8I', head, 4)
        fh.seek(dir_offset)
        record_size = 24 if self.version >= 105 else 16
        table = fh.read(record_size * folder_count)
        self.block = fh.read(file_count * 16 + folder_count * 256)
        self.folders, self.loaded, at, ordinal = {}, {}, 0, 0
        for i in range(folder_count):
            folder_hash, count = struct.unpack_from('<QI', table, i * record_size)
            at += 1 + self.block[at]
            self.folders[folder_hash] = (at, ordinal, count)
            at += 16 * count
            ordinal += count
        self.names = (dir_offset + record_size * folder_count + at, names_len)

    def file(self, folder_hash: int, file_hash: int):
        """`(size, offset, compressed, ordinal)` of one file, or None."""
        records = self.loaded.get(folder_hash)
        if records is None:
            hit = self.folders.get(folder_hash)
            if hit is None:
                return None
            at, ordinal, count = hit
            default = bool(self.flags & _ARCH_COMPRESS)
            records = {h: (size & ~_FILE_COMPRESS, offset, default ^ bool(size & _FILE_COMPRESS), ordinal + j)
                       for j, (h, size, offset) in enumerate(struct.iter_unpack('<QII', self.block[at:at + 16 * count]))}
            self.loaded[folder_hash] = records
        return records.get(file_hash)


def bsa_names(fh, names: tuple) -> list:
    """Every file name of an open BSA, in ordinal order, from its name block `(offset, length)`."""
    fh.seek(names[0])
    return fh.read(names[1]).decode('latin-1').split('\x00')


def read_bsa_folders(fh) -> list:
    """The folder names of an open TES4/FO3/Skyrim LE/SE BSA, skipping every file record and name.

    See: docs/commentary/core_gui.md#idle-steps
    """
    head = fh.read(36)
    if head[:4] != b'BSA\x00':
        raise ValueError(f'Not a BSA file: {fh.name}')
    version, dir_offset, _flags, folder_count = struct.unpack_from('<4I', head, 4)
    fh.seek(dir_offset)
    record_size = 24 if version >= 105 else 16
    table = fh.read(record_size * folder_count)
    counts = [struct.unpack_from('<I', table, i * record_size + 8)[0] for i in range(folder_count)]
    folders = []
    for count in counts:
        folders.append(fh.read(fh.read(1)[0]).rstrip(b'\x00').decode('latin-1').lower())
        fh.seek(16 * count, 1)
    return folders


def tes4_hash(name: str, folder: bool = False) -> int:
    """The TES4-family BSA hash of a file or (`folder`) folder name, lower case with backslashes, as stored.

    A folder is hashed whole: `textures\\faces\\oblivion.esm` has no extension.
    See: docs/commentary/asset_convert_bsa.md#bsa-name-hash
    """
    stem, dot, ext = (name, '', '') if folder or '.' not in name else name.rpartition('.')
    ext = dot + ext
    low = (ord(stem[-1]) if stem else 0) | ((ord(stem[-2]) << 8) if len(stem) > 2 else 0)
    low |= (len(stem) << 16) | ((ord(stem[0]) << 24) if stem else 0)
    low |= _EXT_HASH_BITS.get(ext, 0)
    high = 0
    for ch in stem[1:-2]:
        high = (high * 0x1003F + ord(ch)) & 0xFFFFFFFF
    tail = 0
    for ch in ext:
        tail = (tail * 0x1003F + ord(ch)) & 0xFFFFFFFF
    return (((high + tail) & 0xFFFFFFFF) << 32) | (low & 0xFFFFFFFF)


def bsa_has(bsa_path, rel: str) -> bool:
    """Whether the TES4-family BSA at `bsa_path` stores `rel`, found by hash and confirmed by name.

    Reads the folder table and one folder's file records, not the whole directory.
    See: docs/commentary/asset_convert_bsa.md#bsa-name-hash
    """
    folder, _, file = rel.lower().replace('/', chr(92)).rpartition(chr(92))
    with open(bsa_path, 'rb') as fh:
        head = fh.read(36)
        if head[:4] != b'BSA\x00':
            return False
        version, dir_offset, _flags, folder_count, _, _, names_len, _ = struct.unpack_from('<8I', head, 4)
        record_size = 24 if version >= 105 else 16
        fh.seek(dir_offset)
        table = fh.read(folder_count * record_size)
        folders = [struct.unpack_from('<QI', table, i * record_size) for i in range(folder_count)]
        want = tes4_hash(folder, folder=True)
        at = next((i for i, (h, _c) in enumerate(folders) if h == want), None)
        if at is None:
            return False
        before = 0
        for _h, count in folders[:at]:
            fh.seek(fh.read(1)[0] + count * 16, 1)
            before += count
        if fh.read(fh.read(1)[0]).rstrip(b'\x00').decode('latin-1').lower() != folder:
            return False
        hashes = [struct.unpack('<Q8x', fh.read(16))[0] for _ in range(folders[at][1])]
        if tes4_hash(file) not in hashes:
            return False
        for h, count in folders[at + 1:]:
            fh.seek(fh.read(1)[0] + count * 16, 1)
        names = fh.read(names_len).decode('latin-1').split('\x00')
        return names[before + hashes.index(tes4_hash(file))].lower() == file


def iter_bsa(bsa_path, wanted=None):
    """Yield (path, bytes) for every entry, or those whose lowercase path is in `wanted`.

    Reads v103/104 (zlib) and v105 (LZ4 frame) archives; an entry whose
    compressed payload is corrupt is skipped.
    """
    with open(bsa_path, 'rb') as fh:
        version, flags, entries = read_bsa_directory(fh)
        for path, size, offset, compressed in entries:
            if wanted is not None and path.lower() not in wanted:
                continue
            data = read_bsa_entry(fh, version, flags, (path, size, offset, compressed))
            if data is not None:
                yield path, data


def read_bsa_entry(fh, version: int, flags: int, entry: tuple):
    """One directory `entry` (path, size, offset, compressed) of the open archive `fh`, unpacked; None when
    its payload is corrupt."""
    _path, size, offset, compressed = entry
    fh.seek(offset)
    if version >= 104 and flags & _ARCH_EMBED_NAME:
        name_len = fh.read(1)[0]
        fh.seek(name_len, 1)
        size -= 1 + name_len
    data = fh.read(size)
    decompress = lz4.frame.decompress if version >= 105 else zlib.decompress
    try:
        return decompress(data[4:]) if compressed else data
    except (zlib.error, RuntimeError):
        return None


def read_bsa_files(bsa_path, wanted_names):
    """{lowercase path: bytes} for the named entries (any case or slashes) found."""
    wanted = {w.lower().replace('/', '\\') for w in wanted_names}
    return {path.lower(): data for path, data in iter_bsa(bsa_path, wanted)}


def read_install_files(data_dir, plugins: list, wanted) -> dict:
    """{lowercase backslashed path: bytes} of each wanted file: loose under `data_dir` first, then each plugin's archives."""
    wanted = {w.lower().replace('/', '\\') for w in wanted}
    found = {}
    for rel in wanted:
        loose = Path(data_dir) / rel.replace('\\', '/')
        if loose.is_file():
            found[rel] = loose.read_bytes()
    for plugin in plugins:
        for bsa in get_bsa_files(data_dir, plugin):
            missing = wanted - set(found)
            if not missing:
                return found
            found.update(read_bsa_files(bsa, missing))
    return found


#: Stored bytes in one pool task, and the entry count that closes one early.
_CHUNK_BYTES = 24 * 1024 * 1024
_CHUNK_FILES = 1500

#: Below this many stored bytes in a run, extracting in-process beats starting a pool.
_POOL_MIN_BYTES = 16 * 1024 * 1024


def list_entries(bsa_path, under: tuple = ()):
    """(codec, embedded names, [(path, size, offset, compressed)]) for a BSA of any generation.

    `under` lets the reader skip every other folder (`read_bsa_directory`); a Morrowind table is always whole.
    """
    if is_morrowind_bsa(bsa_path):
        table = read_morrowind_table(bsa_path)
        return 'zlib', False, [(name, size, start, False) for name, start, size in table]
    with open(bsa_path, 'rb') as fh:
        version, flags, entries = read_bsa_directory(fh, under)
    return ('lz4' if version >= 105 else 'zlib',
            bool(version >= 104 and flags & _ARCH_EMBED_NAME), entries)


def out_path(base_dir, filepath) -> str:
    """Where an archive path lands under `base_dir`, one real component per backslash-separated part."""
    category, rest = split_category(filepath)
    return str(Path(base_dir, category, *rest.replace('/', '\\').split('\\')))


def _plan_archive(bsa_path, base_dir, manifest, force):
    """A job for one archive, or a finished stats dict when it is cached or unreadable.

    A job carries `entries` [(out_path, size, offset, compressed)] to write and
    counts the lip files it skips.
    """
    bsa_key, bsa_size = bsa_path.name, bsa_path.stat().st_size
    prev = manifest['extracted_bsas'].get(bsa_key)
    if (not force and prev and prev.get('size') == bsa_size
            and prev.get('path', str(bsa_path)) == str(bsa_path)):
        print(f"  Skipping {bsa_key} (already extracted, {prev['file_count']} files)")
        return {'total_files': 0, 'extracted': 0, 'skipped_cached': True, 'skipped': 0, 'errors': 0}
    print(f"  Extracting {bsa_key} ({bsa_size / 1024 / 1024:.1f} MB)...")
    stats = {'total_files': 0, 'extracted': 0, 'skipped': 0, 'errors': 0, 'skipped_cached': False}
    try:
        codec, embedded, listed = list_entries(bsa_path)
    except Exception as e:
        print(f"    ERROR opening BSA {bsa_key}: {e}")
        return stats
    wanted = [e for e in listed if should_extract_file(e[0])]
    stats.update(total_files=len(listed), skipped=len(listed) - len(wanted))
    entries = [(out_path(base_dir, path), size, offset, comp)
               for path, size, offset, comp in sorted(wanted, key=lambda e: e[2])]
    return {'stats': stats, 'path': bsa_path, 'size': bsa_size, 'codec': codec,
            'embedded': embedded, 'entries': entries, 'shadowed': 0}


def _drop_shadowed(jobs) -> None:
    """Remove every entry a later entry (this archive's or a later one's) overwrites on disk.

    Serial extraction let the last writer win; dropping the earlier ones makes
    the parallel result the same whatever order the workers run in.
    """
    seen = set()
    for job in reversed(jobs):
        kept = []
        for entry in reversed(job['entries']):
            key = entry[0].lower()
            if key in seen:
                job['shadowed'] += 1
            else:
                seen.add(key)
                kept.append(entry)
        job['entries'] = kept[::-1]


def _chunks(entries):
    """`entries` cut into runs of about `_CHUNK_BYTES` stored bytes, in order."""
    run, weight = [], 0
    for entry in entries:
        run.append(entry)
        weight += entry[1]
        if weight >= _CHUNK_BYTES or len(run) >= _CHUNK_FILES:
            yield run
            run, weight = [], 0
    if run:
        yield run


def _submit(pool, job, chunk):
    """Run one chunk on the pool, or in-process (a finished future) when there is none."""
    args = (str(job['path']), job['codec'], job['embedded'], chunk)
    if pool is not None:
        return pool.submit(extract_chunk, *args)
    done = Future()
    done.set_result(extract_chunk(*args))
    return done


def _finish_archive(job, futures, base_dir, manifest) -> dict:
    """Collect an archive's chunk results, record it in the manifest and return its stats."""
    stats, shown = job['stats'], 0
    for future in futures:
        extracted, corrupt, errors, messages = future.result()
        stats['extracted'] += extracted
        stats['errors'] += errors
        stats['total_files'] -= corrupt
        for message in messages[:max(0, 10 - shown)]:
            print(f"    ERROR writing {message}")
        shown += len(messages)
    stats['extracted'] += job['shadowed']
    manifest['extracted_bsas'][job['path'].name] = {
        'path': str(job['path']), 'size': job['size'],
        'file_count': stats['extracted'], 'total_in_bsa': stats['total_files']}
    save_manifest(base_dir, manifest)
    print(f"    Extracted {stats['extracted']} files, "
          f"skipped {stats['skipped']}, errors {stats['errors']}")
    return stats


def extract_archives(bsa_paths, extract_dir, force=False, source_name=None) -> list:
    """Extract several archives into `extract_dir/<source_name>/`; one stats dict per archive, in order.

    Every archive's files are decompressed and written by a process pool, each
    worker reading its own byte ranges; later archives still win a path clash.
    Stats: total_files, extracted, skipped, errors, skipped_cached.
    See: docs/commentary/asset_convert_bsa.md#parallel-extraction
    """
    base_dir = Path(extract_dir, source_name or '')
    manifest = load_manifest(base_dir)
    plans = [_plan_archive(Path(b), base_dir, manifest, force) for b in bsa_paths]
    jobs = [p for p in plans if 'entries' in p]
    _drop_shadowed(jobs)
    stored = sum(e[1] for job in jobs for e in job['entries'])
    pool = ProcessPoolExecutor(worker_count()) if stored >= _POOL_MIN_BYTES else None
    try:
        pending = {id(job): [_submit(pool, job, c) for c in _chunks(job['entries'])] for job in jobs}
        return [_finish_archive(p, pending[id(p)], base_dir, manifest) if 'entries' in p else p
                for p in plans]
    finally:
        if pool is not None:
            pool.shutdown()


def extract_bsa(bsa_path, extract_dir, force=False, source_name=None):
    """Extract one BSA; `extract_archives` for a single archive. Returns its stats dict."""
    return extract_archives([bsa_path], extract_dir, force, source_name)[0]


# ---------------------------------------------------------------------------
# Asset utilities
# ---------------------------------------------------------------------------

def get_asset_category(asset_path: str) -> str:
    """Return the top-level category ('meshes', 'textures', 'sound', etc.)
    for a BSA-relative asset path.  Case-insensitive."""
    parts = asset_path.replace('\\', '/').split('/')
    return parts[0].lower() if parts else ''

