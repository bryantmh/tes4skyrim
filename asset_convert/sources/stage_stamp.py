"""Skip a mod's shared asset work when nothing it reads has changed since it last finished.

Each output folder keeps one stamp per stage in `STAMP_NAME`: the stage's options, a digest of each source
asset tree (names, sizes, times), and a content hash of every record dump and converter source file the
finished run used. A stage whose stamp still matches is done, whichever plugin or run asks for it again.
See: docs/commentary/asset_convert_stage_stamps.md#what-a-stamp-covers
"""
import hashlib
import json
import os
import sys
from pathlib import Path

from version import SCRIPT_DIR, current_version

#: The stamps of one output folder, by stage; converter-only, so never packed or installed.
STAMP_NAME = '.stage_stamps.json'
#: Path parts that mark a loaded module as a third-party package, not converter code.
_FOREIGN_PARTS = frozenset({'.venv', 'site-packages'})
#: Converter files a stamp hashes: Python sources, native extensions and the native harness executables.
_CODE_SUFFIXES = ('.py', '.pyd', '.exe', '.dll')
#: Bytes read per hash step.
_CHUNK = 1 << 20


# ---------------------------------------------------------------------------
# Signatures
# ---------------------------------------------------------------------------

def _key(path) -> str:
    """`path` as a stamp key: absolute, normalized, case-folded as the platform folds it."""
    return os.path.normcase(os.path.abspath(str(path)))


def _sha1(path: str) -> str:
    """The SHA-1 of the file at `path`."""
    h = hashlib.sha1()
    with open(path, 'rb') as fh:
        for chunk in iter(lambda: fh.read(_CHUNK), b''):
            h.update(chunk)
    return h.hexdigest()


def _file_row(path: str, old):
    """[size, mtime_ns, sha1] of `path`, reusing `old`'s hash when size and time match; None when missing."""
    try:
        st = os.stat(path)
    except OSError:
        return None
    if old and old[0] == st.st_size and old[1] == st.st_mtime_ns:
        return old
    return [st.st_size, st.st_mtime_ns, _sha1(path)]


def tree_digest(root) -> str:
    """A digest of every file name, size and time under `root`; 'absent' when it is not a folder."""
    root = str(root)
    if not os.path.isdir(root):
        return 'absent'
    h = hashlib.sha1()
    for folder, dirs, files in os.walk(root):
        dirs.sort()
        rel = os.path.relpath(folder, root).lower()
        for name in sorted(files):
            st = os.stat(os.path.join(folder, name))
            h.update(f'{rel}|{name.lower()}|{st.st_size}|{st.st_mtime_ns}\n'.encode('utf-8', 'surrogatepass'))
    return h.hexdigest()


def code_files() -> list:
    """Every converter source file in a folder this process has loaded a module from, plus `native/dist`."""
    root = _key(SCRIPT_DIR)
    folders = {_key(SCRIPT_DIR / 'native' / 'dist')}
    for module in list(sys.modules.values()):
        path = getattr(module, '__file__', None)
        if not path:
            continue
        folder = _key(os.path.dirname(path))
        if folder.startswith(root) and not _FOREIGN_PARTS & set(Path(folder).parts):
            folders.add(folder)
    return sorted(os.path.join(d, n) for d in folders if os.path.isdir(d)
                  for n in os.listdir(d) if n.lower().endswith(_CODE_SUFFIXES))


def digest(value) -> str:
    """A short digest of a large, deterministic `value` (sorted rows), for a stamp's options."""
    return hashlib.sha1(repr(value).encode('utf-8', 'surrogatepass')).hexdigest()


def _canon(options: dict):
    """`options` as JSON reads it back, so tuples and lists compare equal."""
    return json.loads(json.dumps(options, sort_keys=True))


# ---------------------------------------------------------------------------
# The stamp file
# ---------------------------------------------------------------------------

def _read(out_dir) -> dict:
    """{stage: stamp} of `out_dir`; {} when it has none or it is unreadable."""
    try:
        got = json.loads(Path(out_dir, STAMP_NAME).read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return {}
    return got if isinstance(got, dict) else {}


def _write(out_dir, stamps: dict) -> None:
    """Replace `out_dir`'s stamps with `stamps`."""
    Path(out_dir).mkdir(parents=True, exist_ok=True)
    tmp = Path(out_dir, STAMP_NAME + '.tmp')
    tmp.write_text(json.dumps(stamps, indent=1, sort_keys=True), encoding='utf-8')
    os.replace(tmp, Path(out_dir, STAMP_NAME))


def _rows(paths, old: dict):
    """{key: row} for `paths`, reusing `old` rows whose size and time match; None when one is missing."""
    rows = {}
    for path in paths:
        key = _key(path)
        row = _file_row(key, old.get(key))
        if row is None:
            return None
        rows[key] = row
    return rows


def _same_files(stored: dict, paths) -> dict:
    """Fresh rows for `paths` when their contents equal `stored`'s; None otherwise."""
    if stored is None or set(stored) != {_key(p) for p in paths}:
        return None
    rows = _rows(paths, stored)
    if rows is None or any(rows[k][2] != stored[k][2] for k in rows):
        return None
    return rows


def is_current(out_dir, stage: str, options: dict, trees, files) -> bool:
    """Whether `stage`'s last finished run into `out_dir` read exactly these inputs, with this code.

    `trees` are source folders compared by name, size and time; `files` are compared by content.
    """
    stamps = _read(out_dir)
    stamp = stamps.get(stage)
    if not isinstance(stamp, dict) or stamp.get('version') != current_version():
        return False
    if stamp.get('options') != _canon(options):
        return False
    if stamp.get('trees') != {_key(t): tree_digest(t) for t in trees}:
        return False
    rows = _same_files(stamp.get('files'), files)
    code = _same_files(stamp.get('code'), list(stamp.get('code') or ()))
    if rows is None or code is None:
        return False
    if rows != stamp['files'] or code != stamp['code']:
        stamp.update(files=rows, code=code)
        _write(out_dir, stamps)
    return True


def record(out_dir, stage: str, options: dict, trees, files) -> None:
    """Stamp `stage` as finished into `out_dir` from these inputs and this process's converter code."""
    stamps = _read(out_dir)
    old = stamps.get(stage) if isinstance(stamps.get(stage), dict) else {}
    rows = _rows(files, old.get('files') or {})
    code = _rows(code_files(), old.get('code') or {})
    if rows is None or code is None:
        stamps.pop(stage, None)
    else:
        stamps[stage] = {'version': current_version(), 'options': _canon(options),
                         'trees': {_key(t): tree_digest(t) for t in trees}, 'files': rows, 'code': code}
    _write(out_dir, stamps)


def forget(out_dir, stage: str) -> None:
    """Drop `stage`'s stamp, so a run that stops partway never reads as finished."""
    stamps = _read(out_dir)
    if stamps.pop(stage, None) is not None:
        _write(out_dir, stamps)
