"""Read a plugin's source assets by their path under the export asset root, wherever they really are.

Every stage names a source asset by its path under the plugin's export asset
root (`export/<root>/meshes/x.nif`). This module answers such a path the way
`output_files` answers a path under `output/`: a real file there first (a file
an earlier stage wrote, or one still extracted), else the plugin's source view
(`source_view`): its owned loose files and claimed archives, then its masters.

See: docs/plans/source_view.md#source-files
"""

import functools
import hashlib
import io
import os
import re
import shutil
import tempfile
from pathlib import Path

from asset_convert.sources import asset_refs, shared_index, source_view
from asset_convert.sources.output_files import Member, read_head as member_head
from output_layout import REGISTRY_FILENAME, record_dirs_for_assets

#: The top folders with a category folder of their own, which `misc` does not hold.
_CATEGORY_TOPS = frozenset(source_view.CATEGORIES) - {'misc'}

#: A variant folder `<plugin> (<install>)` (see `source_registry.variant_folder`).
_VARIANT = re.compile(r'^(.+\.(?:esm|esp|esl)) \(.*\)$', re.I)


# ---------------------------------------------------------------------------
# Paths to view keys
# ---------------------------------------------------------------------------

def _asset_root_of(parts: list) -> int:
    """The index in `parts` of the asset root folder, or -1.

    The root is the folder whose next part is a category and that holds a
    record dump (`_HEADER.txt`) or sits in a registered export folder.
    """
    for i in range(len(parts) - 2, 0, -1):
        if parts[i + 1].lower() not in source_view.CATEGORIES:
            continue
        root = os.path.join(*parts[:i + 1])
        if (os.path.isfile(os.path.join(root, '_HEADER.txt'))
                or os.path.isfile(os.path.join(os.path.dirname(root), REGISTRY_FILENAME))):
            return i
    return -1


def plugin_of(record_dir) -> str:
    """The plugin whose records are in `record_dir`: its name, or the plugin of a variant folder."""
    name = os.path.basename(os.path.normpath(str(record_dir)))
    match = _VARIANT.match(name)
    return match.group(1) if match else name


@functools.lru_cache(maxsize=None)
def _views_of_root(root: str) -> tuple:
    """The views of every plugin keeping its assets in the asset root `root`, built once per process."""
    export_dir = os.path.dirname(root)
    return tuple(source_view.view_for(export_dir, plugin_of(rec)) for rec in record_dirs_for_assets(root))


@functools.lru_cache(maxsize=None)
def _split_dir(directory: str) -> tuple:
    """(asset root, its index in the parts, the parts) of a folder, cached per folder; root '' outside one."""
    parts = Path(directory).parts
    i = _asset_root_of(list(parts) + ['_'])
    return (os.path.join(*parts[:i + 1]) if i >= 0 else '', i, parts)


def locate(path):
    """(views, key) for a path under an export asset root, or ((), None) outside one."""
    path = os.path.abspath(str(path))
    root, i, parts = _split_dir(os.path.dirname(path))
    if not root:
        return (), None
    return _views_of_root(root), source_view.key_of(list(parts[i + 1:]) + [os.path.basename(path)])


def split_asset_path(path) -> tuple:
    """(the export asset root holding `path`, `path`'s parts below it); ('', []) outside one."""
    path = os.path.abspath(str(path))
    root, i, parts = _split_dir(os.path.dirname(path))
    return (root, list(parts[i + 1:]) + [os.path.basename(path)]) if root else ('', [])


def warm(paths) -> None:
    """Build, in this process, the views behind every path in `paths`, so the workers it starts take them."""
    for path in paths:
        locate(os.path.join(str(path), '_'))


def forget() -> None:
    """Drop every cached root and view, after files under an asset root or its Data folder change."""
    _views_of_root.cache_clear()
    _split_dir.cache_clear()
    source_view.forget()


# ---------------------------------------------------------------------------
# Reading
# ---------------------------------------------------------------------------

def source(path):
    """`path` as a str when it is a real file, else the view's source for it (a path str or a Member); None if absent."""
    if os.path.isfile(path):
        return str(path)
    views, key = locate(path)
    return next((src for view in views if (src := view.source(key)) is not None), None)


def owned_source(path):
    """`source(path)` from the plugin's own files alone, never a master's; None when it owns no such file."""
    if os.path.isfile(path):
        return str(path)
    views, key = locate(path)
    return next((view.own[key] for view in views if key in view.own), None)


def shipped(path):
    """The bytes of `path` as its game shipped it, a mod's loose replacer passed over; None if absent.

    See: docs/commentary/asset_convert_facegen.md#shipped-faces
    """
    views, key = locate(path)
    src = next((src for view in views if (src := view.shipped(key)) is not None), None)
    return None if src is None else read_source(src)


def archived(path) -> bool:
    """Whether the game's own archives hold `path`."""
    views, key = locate(path)
    return any(view.archived(key) for view in views)


def exists(path) -> bool:
    """Whether `path` is a real file or a source the plugin's view holds."""
    return source(path) is not None


def read_bytes(path) -> bytes:
    """The bytes of `path`, wherever it really is; FileNotFoundError when nowhere."""
    src = source(path)
    if src is None:
        raise FileNotFoundError(str(path))
    return read_source(src)


def read_source(src) -> bytes:
    """The bytes of one source (a real path or an archive Member, as `source` and `files_under` give them)."""
    return source_view.read_source(src)


def open_binary(path):
    """A readable binary file object for `path`."""
    if os.path.isfile(path):
        return open(path, 'rb')
    return io.BytesIO(read_bytes(path))


def read_head(path, size: int) -> bytes:
    """The first `size` bytes of `path`, wherever it really is; FileNotFoundError when nowhere."""
    src = path if os.path.isfile(path) else source(path)
    if src is None:
        raise FileNotFoundError(str(path))
    if isinstance(src, Member):
        return member_head(src, size)
    with open(src, 'rb') as fh:
        return fh.read(size)


def copy_source(src, dest) -> Path:
    """Copy one source (a real path or an archive Member, as `source` and `files_under` give them) to `dest`."""
    Path(dest).parent.mkdir(parents=True, exist_ok=True)
    if isinstance(src, Member):
        Path(dest).write_bytes(source_view.read_source(src))
    else:
        shutil.copy2(src, dest)
    return Path(dest)


def copy_to(path, dest) -> Path:
    """Copy `path` to the real file `dest`, creating its folder; returns `dest`."""
    src = source(path)
    if src is None:
        raise FileNotFoundError(str(path))
    return copy_source(src, dest)


def _stored_size(src) -> int:
    """Stored bytes of one source (an archived one's packed size); 0 for None."""
    if isinstance(src, Member):
        return src.size
    return os.path.getsize(src) if src else 0


def size(path) -> int:
    """Stored bytes of `path`; 0 when absent."""
    return _stored_size(source(path))


def tree_size(directory) -> int:
    """Stored bytes of every source file under `directory`."""
    return sum(_stored_size(src) for src in files_under(directory).values())


def largest_first(items, key=size) -> list:
    """`items` by `key` (stored size) largest first, ties in order: a pool never ends on its biggest job.

    See: docs/commentary/performance.md#largest-jobs-first
    """
    return sorted(items, key=key, reverse=True)


def ffmpeg_input(path) -> tuple:
    """(ffmpeg `-i` argument, stdin bytes or None): a real file by its path, an archived one as `pipe:0`."""
    src = source(path)
    if src is None:
        raise FileNotFoundError(str(path))
    if isinstance(src, Member):
        return 'pipe:0', source_view.read_source(src)
    return src, None


def real_path(path, scratch):
    """A real file holding `path`, for a subprocess: itself, a loose source, or a copy under `scratch`.

    Each copy gets a folder of its own, so jobs reading one source at once never share a half-written file.
    """
    src = source(path)
    if src is None:
        raise FileNotFoundError(str(path))
    if not isinstance(src, Member):
        return Path(src)
    views, key = locate(path)
    if not views:
        return Path(path)
    os.makedirs(scratch, exist_ok=True)
    return copy_to(path, Path(tempfile.mkdtemp(dir=scratch), *key.split('\\')))


# ---------------------------------------------------------------------------
# Listing
# ---------------------------------------------------------------------------

def _view_entries(directory):
    """(view, key, where the key's part under `directory` starts) for each key a view holds under it.

    Lower views come first, so a caller that overwrites keeps the highest. The
    `misc` folder holds every top folder without a category of its own, so it
    leaves the category folders out.
    """
    views, key = locate(os.path.join(str(directory), '_'))
    if not views:
        return
    prefix = key.rpartition('\\')[0]
    lead = prefix + '\\' if prefix else ''
    misc = not prefix and os.path.basename(os.path.normpath(str(directory))).lower() == 'misc'
    for view in reversed(views):
        for k in shared_index.keys_under(view.own, lead):
            if not (misc and k.split('\\', 1)[0] in _CATEGORY_TOPS):
                yield view, k, len(lead)


def files_under(directory, suffix: str = '') -> dict:
    """{path relative to `directory`, with backslashes, as its source spells it: source} for every file under it.

    Real files win over the view's, a name matched case-insensitively; `suffix`
    filters by lowercase ending.
    """
    found = {k[lead:]: (view.name(k)[lead:], view.own[k])
             for view, k, lead in _view_entries(directory) if k.endswith(suffix)}
    base = str(directory)
    for root, _dirs, files in os.walk(base):
        for name in files:
            full = os.path.join(root, name)
            rel = asset_refs.spell(os.path.relpath(full, base))
            if rel.lower().endswith(suffix):
                found[rel.lower()] = (rel, full)
    return dict(found.values())


def own_files(asset_dir, folders: tuple) -> dict:
    """{folder: {lowercase path below it: source}} of every file under each of `folders` (forward-slash) of `asset_dir`.

    What `files_under` lists for each, read without building the plugins' views.
    See: docs/plans/source_view.md#listing-a-few-folders
    """
    leads = {folder: folder.replace('/', '\\') + '\\' for folder in folders}
    root = _split_dir(os.path.abspath(os.path.join(str(asset_dir), folders[0])))[0]
    owned = {}
    for rec in record_dirs_for_assets(root) if root else ():
        owned |= source_view.owned_under(os.path.dirname(root), plugin_of(rec), tuple(leads.values()))
    found = {folder: {k[len(lead):]: src for k, src in owned.items() if k.startswith(lead)} for folder, lead in leads.items()}
    for folder, names in found.items():
        base = os.path.join(str(asset_dir), folder)
        for path, _dirs, files in os.walk(base):
            below = os.path.relpath(path, base) if path != base else ''
            names.update((asset_refs.normalize(os.path.join(below, name)), os.path.join(path, name)) for name in files)
    return found


def relative_paths(directory, suffix: str = '') -> list:
    """`files_under` as sorted relative `Path`s, in the case their sources spell them."""
    return sorted(Path(*rel.split('\\')) for rel in files_under(directory, suffix))


def is_dir(path) -> bool:
    """Whether `path` is a real folder or a folder of the plugin's view."""
    return os.path.isdir(path) or any(True for _entry in _view_entries(path))


def listdir(directory) -> list:
    """The names directly in `directory`, real or in the view, sorted; folders included, as their source spells them."""
    names = set(os.listdir(directory)) if os.path.isdir(directory) else set()
    real = {n.lower() for n in names}
    for view, k, lead in _view_entries(directory):
        head = view.name(k)[lead:].split('\\', 1)[0]
        if head.lower() not in real:
            real.add(head.lower())
            names.add(head)
    return sorted(names)


def signature(path):
    """A stable identity of `path`'s current source for caches and stamps: (size, mtime_ns, where); None if absent."""
    src = source(path)
    if src is None:
        return None
    if isinstance(src, Member):
        st = os.stat(src.bsa)
        return (src.size, st.st_mtime_ns, f'{src.bsa}@{src.offset}')
    st = os.stat(src)
    return (st.st_size, st.st_mtime_ns, str(src))


def digest(directory, suffix: str = '') -> str:
    """A hash of every file under `directory` (real or in the view) and its source's signature."""
    h = hashlib.sha1()
    for rel, src in sorted(files_under(directory, suffix).items()):
        if isinstance(src, Member):
            sig = (src.size, os.stat(src.bsa).st_mtime_ns, src.offset)
        else:
            st = os.stat(src)
            sig = (st.st_size, st.st_mtime_ns)
        h.update(f'{rel}|{sig}\n'.encode('utf-8'))
    return h.hexdigest()
