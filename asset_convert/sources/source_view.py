"""
One plugin's source assets, read where the game reads them.

A view is an ordered stack of layers, highest priority first:

    loose      the loose files the plugin owns (`loose_assets`), kept by `prepare`
    archives   every entry of the archives it claims, later archives winning
    masters    each master's view, for lookups only (never owned)

Files our own stages write under the plugin's asset root sit above all of
these (`source_files`: a real file wins). Every key is `asset_refs.normalize`d;
a file is found through an index of real names and archive name tables, so no
lookup depends on how the filesystem folds case. Indexes are built once per
run and stored in one file every worker process maps (`shared_index`), so a pool
holds one copy and reads entries by offset.

See: docs/plans/source_view.md
"""

import atexit
import functools
import hashlib
import json
import multiprocessing
import os
import shutil
import tempfile
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from asset_convert.sources import archive, asset_refs, loose_assets, shared_index, source_registry
from asset_convert.sources.bsa_extract import MANIFEST_NAME as EXTRACT_MANIFEST_NAME
from asset_convert.sources.bsa_extract import ASSET_CATEGORIES, get_bsa_files, list_entries
from asset_convert.sources.bsa_extract_morrowind import is_morrowind_bsa
from asset_convert.sources.bsa_extract_worker import corrupt_entries
from asset_convert.sources.output_files import Member, read_member
from core.plugin_masters import masters_from_export_header
from core.spawn_guard import init_once_pool
from core.worker_budget import worker_count
from output_layout import asset_root, record_dir
from tes4_export.tes3_reader import is_tes3

#: The folders directly under an asset root; `misc` holds every other top folder of the source.
CATEGORIES = ASSET_CATEGORIES + ('misc',)

#: Per claimed archive, the entries that do not decompress, kept in a plugin's record folder.
DEFECTS_NAME = '_ARCHIVE_DEFECTS.json'

#: Stored bytes below which an archive is checked in-process rather than by a pool.
_POOL_MIN_BYTES = 16 * 1024 * 1024

#: The owned loose keys `prepare` keeps in a plugin's record folder.
OWNED_NAME = '_LOOSE_OWNED.txt'

#: Env var: 1 builds every view from archives alone, as a vanilla install reads them.
ARCHIVES_ONLY_ENV = 'TES_SOURCE_ARCHIVES_ONLY'


# ---------------------------------------------------------------------------
# Archive entries
# ---------------------------------------------------------------------------

def archive_members(bsa, names=None, under: tuple = ()) -> dict:
    """{key: Member} for every entry of one archive of any generation; each stored name goes into `names`.

    `under` keeps only the keys starting with one of its folders, and that listing is kept while the archive stays as it is.
    """
    if not under:
        return _read_members(bsa, names, ())
    stat = os.stat(bsa)
    members, spelled = _members_under(str(bsa), stat.st_size, stat.st_mtime_ns, under)
    if names is not None:
        names.update(spelled)
    return dict(members)


@functools.lru_cache(maxsize=None)
def _members_under(bsa: str, _size: int, _mtime: int, under: tuple) -> tuple:
    """(members, names) of `archive_members` for one archive of this size and time."""
    names = {}
    return _read_members(bsa, names, under), names


def _read_members(bsa, names, under: tuple) -> dict:
    """`archive_members` read from the archive itself."""
    codec, embedded, entries = list_entries(Path(bsa), under)
    version = 0 if is_morrowind_bsa(bsa) else (105 if codec == 'lz4' else 104)
    members = {}
    for path, size, offset, compressed in entries:
        key = asset_refs.normalize(path)
        if under and not key.startswith(under):
            continue
        members[key] = Member(str(bsa), offset, size, compressed, embedded, version)
        if names is not None:
            names[key] = asset_refs.spell(path)
    return members


def claimed_members(data_dir, plugin: str, record_folder, names=None, under: tuple = ()) -> dict:
    """{key: Member} over every archive `plugin` claims in `data_dir`, later archives winning.

    An entry whose payload does not decompress is left out, as extraction
    always left it out (`archive_defects`). `under` is `archive_members`'s.
    """
    bsas = get_bsa_files(data_dir, plugin)
    members = {}
    for bsa in bsas:
        members.update(archive_members(bsa, names, under))
    for key in archive_defects(bsas, record_folder):
        members.pop(key, None)
        if names is not None:
            names.pop(key, None)
    return members


def archive_defects(bsas, record_folder) -> set:
    """The keys of `bsas` entries whose compressed payload does not decompress.

    Checked once per archive and kept in `record_folder`/`DEFECTS_NAME`,
    keyed by the archive's size and modification time.
    See: docs/plans/source_view.md#archive-defects
    """
    if not bsas:
        return set()
    path = Path(record_folder, DEFECTS_NAME)
    kept = json.loads(path.read_text(encoding='utf-8')) if path.is_file() else {}
    rows, bad = {}, set()
    for bsa in bsas:
        st = os.stat(bsa)
        ident = [st.st_size, st.st_mtime_ns]
        row = kept.get(str(bsa))
        if not row or row['ident'] != ident:
            row = {'ident': ident, 'bad': _corrupt_keys(bsa)}
        rows[str(bsa)] = row
        bad.update(row['bad'])
    if rows != kept:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(rows, indent=1), encoding='utf-8')
    return bad


def _corrupt_keys(bsa) -> list:
    """The sorted keys of one archive's compressed entries that do not decompress.

    Checked by a process pool, unless small or this is a pool's own worker.
    """
    codec, embedded, entries = list_entries(Path(bsa))
    packed = sorted((e for e in entries if e[3]), key=lambda e: e[2])
    if sum(e[1] for e in packed) < _POOL_MIN_BYTES or multiprocessing.current_process().daemon:
        found = [corrupt_entries(str(bsa), codec, embedded, packed)]
    else:
        step = len(packed) // (worker_count() * 4) + 1
        runs = [packed[i:i + step] for i in range(0, len(packed), step)]
        with ProcessPoolExecutor(worker_count()) as pool:
            found = list(pool.map(corrupt_entries, *zip(*((str(bsa), codec, embedded, r) for r in runs))))
    return sorted(asset_refs.normalize(name) for run in found for name in run)


def read_source(src) -> bytes:
    """The bytes of one indexed source: a loose path or an archive Member."""
    if isinstance(src, Member):
        return read_member(src)
    return Path(src).read_bytes()


# ---------------------------------------------------------------------------
# The view
# ---------------------------------------------------------------------------

class SourceView:
    """The source files of one plugin, keyed by normalized Data-relative path."""

    def __init__(self, plugin: str, own: dict, masters: list, names=None, replaced=None):
        """`own` is {key: source} the plugin owns, highest layer applied; `masters` their views.

        `names` is {key: the path as its source spells it}, for keys whose case differs;
        `replaced` {key: Member} the archived files a loose one stands in front of.
        """
        self.plugin = plugin
        self.own = own if isinstance(own, shared_index.SharedMapping) else shared_index.ListedDict(own)
        self.masters = masters
        self.names = names or {}
        self.replaced = replaced or {}

    def name(self, key: str) -> str:
        """`key` spelled as its source spells it (an owned key; the key itself when unknown)."""
        return self.names.get(key, key)

    def source(self, key: str):
        """The source of `key`: the plugin's own, else the first master's; None when absent."""
        key = asset_refs.normalize(key)
        if key in self.own:
            return self.own[key]
        return next((src for view in self.masters if (src := view.source(key)) is not None), None)

    def shipped(self, key: str):
        """The source of `key` as the game shipped it: an archived file before a loose replacer; None when absent."""
        key = asset_refs.normalize(key)
        if key in self.own:
            return self.replaced.get(key, self.own[key])
        return next((src for view in self.masters if (src := view.shipped(key)) is not None), None)

    def archived(self, key: str) -> bool:
        """Whether an archive holds `key`, a loose file in front of it or not."""
        return isinstance(self.shipped(key), Member)

    def exists(self, key: str) -> bool:
        """Whether any layer holds `key`."""
        return self.source(key) is not None

    def read_bytes(self, key: str) -> bytes:
        """The bytes of `key`; FileNotFoundError when no layer holds it."""
        src = self.source(key)
        if src is None:
            raise FileNotFoundError(key)
        return read_source(src)

    def owner(self, key: str):
        """The plugin whose layers supply `key`, or None."""
        key = asset_refs.normalize(key)
        if key in self.own:
            return self.plugin
        return next((o for view in self.masters if (o := view.owner(key))), None)

    def iter_owned(self, prefix: str = '', exts=()):
        """The keys this plugin owns under `prefix`, ending in one of `exts` when given, sorted."""
        prefix = asset_refs.normalize(prefix)
        lead = prefix + '\\' if prefix else ''
        return sorted(k for k in shared_index.keys_under(self.own, lead) if not exts or k.endswith(tuple(exts)))

    def materialize(self, key: str, scratch) -> Path:
        """A real file holding `key`: a loose source's own path, else a copy written under `scratch`."""
        src = self.source(key)
        if src is None:
            raise FileNotFoundError(key)
        if not isinstance(src, Member):
            return Path(src)
        dest = Path(scratch, *key.split('\\'))
        if not dest.is_file():
            dest.parent.mkdir(parents=True, exist_ok=True)
            tmp = dest.with_name(f'{dest.name}.{os.getpid()}.tmp')
            tmp.write_bytes(read_member(src))
            os.replace(tmp, dest)
        return dest

    def digest(self, prefix: str = '') -> str:
        """A stamp of what the plugin owns under `prefix`: each key with its source's identity."""
        h = hashlib.sha1()
        for key in self.iter_owned(prefix):
            src = self.own[key]
            if isinstance(src, Member):
                st = os.stat(src.bsa)
                ident = f'{src.bsa}|{st.st_size}|{st.st_mtime_ns}|{src.offset}'
            else:
                st = os.stat(src)
                ident = f'{st.st_size}|{st.st_mtime_ns}'
            h.update(f'{key}\0{ident}\n'.encode('utf-8'))
        return h.hexdigest()


def scratch_dir() -> Path:
    """A per-run folder for `materialize` copies; the caller removes it when the run ends."""
    return Path(tempfile.mkdtemp(prefix='source_view_'))


def key_of(rel_parts) -> str:
    """The Data-relative key of a path's parts under an asset root: `misc` drops away."""
    parts = list(rel_parts)
    if parts and parts[0].lower() == 'misc':
        parts = parts[1:]
    return asset_refs.normalize('\\'.join(parts))


# ---------------------------------------------------------------------------
# Which loose files a plugin owns, computed once and kept
# ---------------------------------------------------------------------------

def _loose_owned(plugin: str, data_dir, export_dir, archives: dict) -> set:
    """The loose keys `plugin` owns in `data_dir`, the texture closure over its meshes included."""
    rec_dir = str(record_dir(export_dir, plugin))
    index = loose_assets.loose_index(data_dir)
    tes3 = is_tes3(os.path.join(str(data_dir), plugin))
    masters = (loose_assets.master_claims(rec_dir, export_dir, tes3)
               if masters_from_export_header(rec_dir) else None)
    refs = loose_assets.plugin_refs(rec_dir, plugin, export_dir)
    owned = loose_assets.owned_keys(plugin, index, archives, masters, tes3, refs)
    free = {k for k in index if k.startswith('textures\\')} - owned - (masters or set())
    if not free:
        return owned
    sources = {**archives, **{k: str(index[k]) for k in owned}}
    meshes = [src for k, src in sorted(sources.items()) if k.endswith('.nif')]
    return owned | _texture_closure(meshes, free, tes3)


#: Meshes below which the texture closure is scanned in-process rather than by a pool.
_POOL_MIN_MESHES = 2000

#: A closure pool worker's (free keys, tes3), set by `_closure_init`.
_CLOSURE = {}


def _texture_closure(meshes: list, free: set, tes3: bool) -> set:
    """`loose_assets.texture_closure` over the mesh sources `meshes`, read and scanned by a pool when there are many.

    See: docs/commentary/performance.md#small-file-io-runs-on-threads
    """
    if len(meshes) < _POOL_MIN_MESHES or multiprocessing.current_process().daemon:
        return loose_assets.texture_closure((read_source(src) for src in meshes), free, tes3)
    step = len(meshes) // (worker_count() * 4) + 1
    runs = [meshes[i:i + step] for i in range(0, len(meshes), step)]
    with init_once_pool(worker_count(), _closure_init, (free, tes3)) as pool:
        return set().union(*pool.map(_closure_run, runs))


def _closure_init(free: set, tes3: bool) -> None:
    """Keep the closure's free keys and format in this pool worker."""
    _CLOSURE['args'] = (free, tes3)


def _closure_run(meshes: list) -> set:
    """The free keys the meshes at `meshes` name, read in this worker."""
    return loose_assets.texture_closure((read_source(src) for src in meshes), *_CLOSURE['args'])


def archives_only() -> bool:
    """Whether views leave out loose files (`ARCHIVES_ONLY_ENV`)."""
    return os.environ.get(ARCHIVES_ONLY_ENV) == '1'


def loose_overrides(plugin: str, data_dir, export_dir, prefix: str = '') -> tuple:
    """(keys whose loose file replaces an archived one, loose keys no archive holds) the plugin owns under `prefix`."""
    rec_dir = record_dir(export_dir, plugin)
    archived = claimed_members(data_dir, plugin, rec_dir)
    loose = {k for k in read_owned(rec_dir) or () if k.startswith(prefix)}
    return sorted(loose & archived.keys()), sorted(loose - archived.keys())


def write_owned(record_folder, keys) -> None:
    """Keep the owned loose keys as `record_folder`/`OWNED_NAME`; a first export's folder is made here."""
    Path(record_folder).mkdir(parents=True, exist_ok=True)
    Path(record_folder, OWNED_NAME).write_text(''.join(f'{k}\n' for k in sorted(keys)), encoding='utf-8')


def read_owned(record_folder):
    """The owned loose keys `prepare` kept, or None when it has not run."""
    path = Path(record_folder, OWNED_NAME)
    if not path.is_file():
        return None
    return {line for line in path.read_text(encoding='utf-8').splitlines() if line}


def own_sources(plugin: str, data_dir, export_dir, names=None, replaced=None, under: tuple = ()) -> dict:
    """{key: source} the plugin owns in `data_dir`: claimed archives, then its owned loose files over them.

    The loose set is what `prepare` kept; computed and kept here when it has not run.
    Each source's spelling of its key goes into `names`, each archived file a loose one hides into `replaced`, when given.
    `under` lists only those folders once `prepare` has run (before it, everything).
    """
    names = {} if names is None else names
    replaced = {} if replaced is None else replaced
    rec_dir = record_dir(export_dir, plugin)
    loose = read_owned(rec_dir)
    if loose is None:
        under = ()
    own = claimed_members(data_dir, plugin, rec_dir, names, under)
    if archives_only():
        return own
    if loose is None:
        loose = _loose_owned(plugin, data_dir, export_dir, own)
        write_owned(rec_dir, loose)
    if under:
        loose = {key for key in loose if key.startswith(under)}
        index = loose_assets.index_under(data_dir, under) if loose else {}
    else:
        index = loose_assets.loose_index(data_dir)
    for key in loose & index.keys():
        if key in own:
            replaced[key] = own[key]
        own[key] = str(index[key])
        names[key] = asset_refs.spell(os.path.relpath(own[key], str(data_dir)))
    for key in [k for k, name in names.items() if name == k or len(name) != len(k)]:
        del names[key]
    return own


# ---------------------------------------------------------------------------
# An imported mod read in place
# ---------------------------------------------------------------------------

#: Under an imported mod's `_source/`, the archives its zip holds, written out once so they read by offset.
PAYLOAD_ARCHIVES = 'archives'


def is_payload_asset(rel: str) -> bool:
    """Whether a mod payload's file at `rel` is an asset (not a plugin, an archive or a lip file)."""
    ext = os.path.splitext(rel)[1].lower()
    return ext not in ('.esp', '.esm', '.bsa', '.lip', '.zip', '.7z', '.rar')


def moved_text(entry) -> str:
    """What to tell the user when the zip or folder an added mod (`entry`) is read from is gone, or ""."""
    original = Path((entry or {}).get('archive_original') or '')
    if not entry or not entry.get('in_place') or original.exists():
        return ''
    return (f'{original.name} has moved or was deleted, and the mod is read from it. Put it back in '
            f'{original.parent}, or add the mod again from where it is now.')


def _container_files(original: Path) -> dict:
    """{forward-slash path: source} of every file in a mod folder (loose paths) or zip (Members)."""
    if not original.is_dir():
        return archive.zip_members(original) or {}
    return {Path(root, name).relative_to(original).as_posix(): os.path.join(root, name)
            for root, _dirs, files in os.walk(original) for name in files}


def payload_files(original, roots) -> dict:
    """{payload path: source} of a mod folder or zip, its payload `roots` applied in order (later wins)."""
    files = _container_files(Path(original))
    out = {}
    for root in roots or ['']:
        lead = f'{root}/'.lower() if root else ''
        out.update({rel[len(lead):]: src for rel, src in files.items() if rel.lower().startswith(lead)})
    return out


def payload_sources(entry: dict, source_dir, names=None) -> dict:
    """{key: source} of an imported mod read in place: its archives' entries, then its loose files over them.

    `entry` is its registry entry (`archive_original`, `payload_root`); an archive
    inside a zip is read from its copy under `source_dir`/`PAYLOAD_ARCHIVES`.
    Raises FileNotFoundError saying what to do when the mod's file has moved.
    See: docs/commentary/asset_convert_mod_ingest.md#read-in-place
    """
    names = {} if names is None else names
    moved = moved_text(entry)
    if moved:
        raise FileNotFoundError(moved)
    files = payload_files(entry['archive_original'], entry.get('payload_root'))
    bsas = [src if isinstance(src, str) else os.path.join(str(source_dir), PAYLOAD_ARCHIVES, *rel.split('/'))
            for rel, src in sorted(files.items(), key=lambda kv: kv[0].lower()) if rel.lower().endswith('.bsa')]
    own = {}
    for bsa in bsas:
        own.update(archive_members(bsa, names))
    for key in archive_defects(bsas, source_dir):
        own.pop(key, None)
        names.pop(key, None)
    for rel, src in files.items():
        if is_payload_asset(rel):
            key = asset_refs.normalize(rel)
            own[key], names[key] = src, asset_refs.spell(rel)
    for key in [k for k, name in names.items() if name == k or len(name) != len(k)]:
        del names[key]
    return own


# ---------------------------------------------------------------------------
# Pointers and generated files
# ---------------------------------------------------------------------------

#: In a plugin's record folder: `<path as spelled>\t<real file>\t<entry in that archive, or blank>` per line.
ALIASES_NAME = '_ALIASES.txt'

#: Under an asset root: what a step generated, at its asset path, served above every source.
GENERATED = '_generated'


def add_aliases(record_folder, rows: dict) -> None:
    """Point each spelled asset path in `rows` at its (real file, archive entry or '') in `record_folder`'s aliases.

    See: docs/plans/source_view.md#pointers
    """
    path = Path(record_folder, ALIASES_NAME)
    if not rows:
        return
    kept = {}
    if path.is_file():
        for line in path.read_text(encoding='utf-8').splitlines():
            spelled, target, entry = line.split('\t')
            kept[asset_refs.normalize(spelled)] = (spelled, target, entry)
    for spelled, (target, entry) in rows.items():
        kept[asset_refs.normalize(spelled)] = (spelled, str(target), entry)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(''.join('\t'.join(row) + '\n' for _k, row in sorted(kept.items())), encoding='utf-8')


def alias_sources(record_folder, names, under: tuple = ()) -> dict:
    """{key: source} of `record_folder`'s aliases (`under` those folders) whose target exists; each archive is indexed once."""
    path = Path(record_folder, ALIASES_NAME)
    own, archives = {}, {}
    for line in path.read_text(encoding='utf-8').splitlines() if path.is_file() else ():
        spelled, target, entry = line.split('\t')
        if under and not asset_refs.normalize(spelled).startswith(under):
            continue
        if entry and target not in archives:
            archives[target] = archive_members(target) if os.path.isfile(target) else {}
        src = archives[target].get(entry) if entry else (target if os.path.isfile(target) else None)
        if src is not None:
            key = asset_refs.normalize(spelled)
            own[key], names[key] = src, spelled
    return own


def generated_sources(asset_dir, names, under: tuple = ()) -> dict:
    """{key: real file} of everything steps wrote under `asset_dir`/`GENERATED` (its folders `under` alone, when given)."""
    base, own = Path(asset_dir, GENERATED), {}
    starts = [Path(base, top, lead.strip('\\')) for top in ('', 'misc') for lead in under] or [base]
    for root, _dirs, files in (row for start in starts for row in os.walk(start)):
        lead = Path(root).relative_to(base).parts
        for name in files:
            parts = lead + (name,)
            parts = parts[1:] if parts[0].lower() == 'misc' else parts
            key = asset_refs.normalize('\\'.join(parts))
            own[key], names[key] = os.path.join(root, name), '\\'.join(parts)
    return own


def clear_copies(asset_dir) -> None:
    """Delete `asset_dir`'s source category folders and an older build's extraction bookkeeping.

    The export holds no copy of a source file; an unpacked mod's folders are its source and are never passed here.
    See: docs/plans/source_view.md#pointers
    """
    for name in CATEGORIES:
        shutil.rmtree(Path(asset_dir, name), ignore_errors=True)
    for name in (EXTRACT_MANIFEST_NAME, loose_assets.COPIES_NAME):
        Path(asset_dir, name).unlink(missing_ok=True)


#: Under the export root: the virtual asset root serving the registered Morrowind install's archived files.
VANILLA_ROOT = 'morrowind_assets'


def vanilla_sources(export_dir, names) -> dict:
    """{key: Member} of every archived file of the Morrowind install, later archives (by name) winning.

    See: docs/commentary/tes4_export_morrowind.md#vanilla-assets
    """
    data_dir = source_registry.directory_for(export_dir, 'Morrowind.esm')
    own = {}
    for name in sorted(os.listdir(data_dir)) if data_dir else ():
        path = os.path.join(data_dir, name)
        if name.lower().endswith('.bsa') and is_morrowind_bsa(path):
            own.update(archive_members(path, names))
    return own


def _imported_entry(export_dir, name: str):
    """The registry entry of an imported mod read in place, by plugin or by its folder; None otherwise."""
    entry = source_registry.get(export_dir, name)
    if entry is None:
        entry = next((source_registry.get(export_dir, p) for p in source_registry.mod_plugins(export_dir, name)), None)
    return entry if entry and entry.get('in_place') else None


# ---------------------------------------------------------------------------
# The view of each plugin
# ---------------------------------------------------------------------------

_VIEWS = {}

#: The snapshots this process has already taken.
_TAKEN = set()

#: The snapshots this process wrote; one still mapped by a worker is removed later.
_WRITTEN = []

#: Names the file holding the views a parent process built, so the workers it spawns load them.
SNAPSHOT_ENV = 'TES_SOURCE_VIEWS'


def forget() -> None:
    """Drop every view and loose index this process built, and the snapshot it wrote."""
    _VIEWS.clear()
    _TAKEN.clear()
    loose_assets.forget()
    if os.environ.get(SNAPSHOT_ENV) in _WRITTEN:
        del os.environ[SNAPSHOT_ENV]
    _remove_snapshots()


def _view_key(export_dir, plugin: str) -> tuple:
    """The cache key of one plugin's view."""
    return os.path.normcase(os.path.abspath(str(export_dir))), plugin.lower(), archives_only()


def _remove_snapshots() -> None:
    """Delete the snapshots this process wrote, but the one workers are given and any a live worker still maps."""
    for path in [p for p in _WRITTEN if p != os.environ.get(SNAPSHOT_ENV)]:
        try:
            os.remove(path)
        except PermissionError:
            continue
        except FileNotFoundError:
            pass
        _WRITTEN.remove(path)


def _write_snapshot() -> None:
    """Keep every view built so far where spawned workers find it (`SNAPSHOT_ENV`)."""
    handle, path = tempfile.mkstemp(prefix=f'tes_source_views_{os.getpid()}_', suffix='.idx')
    os.close(handle)
    if not _WRITTEN:
        atexit.register(forget)
    _WRITTEN.append(path)
    shared_index.write(path, _VIEWS)
    os.environ[SNAPSHOT_ENV] = path
    _remove_snapshots()


def _load_snapshot(key) -> bool:
    """Take the parent's views, once per process; whether `key` is now held."""
    path = os.environ.get(SNAPSHOT_ENV)
    if not path or path in _TAKEN or path in _WRITTEN or not path.endswith('.idx') or not os.path.isfile(path):
        return False
    _TAKEN.add(path)
    for k, view in shared_index.read(path, SourceView).items():
        _VIEWS.setdefault(k, view)
    return key in _VIEWS


def _own_layers(export_dir, plugin: str, names: dict, replaced: dict, under: tuple = ()) -> dict:
    """{key: source} of everything `plugin` owns, highest layer applied; the other arguments as `own_sources`."""
    data_dir = source_registry.directory_for(export_dir, plugin)
    entry = None if data_dir else _imported_entry(export_dir, plugin)
    if data_dir:
        own = own_sources(plugin, data_dir, export_dir, names, replaced, under)
    elif plugin == VANILLA_ROOT:
        own = vanilla_sources(export_dir, names)
    else:
        own = payload_sources(entry, source_registry.source_dir(export_dir, plugin), names) if entry else {}
    own.update(alias_sources(record_dir(export_dir, plugin), names, under))
    own.update(generated_sources(asset_root(export_dir, plugin), names, under))
    return own


def owned_under(export_dir, plugin: str, under: tuple) -> dict:
    """{key: source} of what `plugin` owns under the folders `under`, without building its view.

    See: docs/plans/source_view.md#listing-a-few-folders
    """
    return {key: src for key, src in _own_layers(export_dir, plugin, {}, {}, under).items() if key.startswith(under)}


def view_for(export_dir, plugin: str) -> SourceView:
    """The view of `plugin`, built once per run (a worker takes its parent's); masters nest in header order."""
    key = _view_key(export_dir, plugin)
    if key not in _VIEWS and not _load_snapshot(key):
        names, replaced = {}, {}
        own = _own_layers(export_dir, plugin, names, replaced)
        masters = [view_for(export_dir, m)
                   for m in masters_from_export_header(str(record_dir(export_dir, plugin)))]
        _VIEWS[key] = SourceView(plugin, own, masters, names, replaced)
        if multiprocessing.parent_process() is None:
            _write_snapshot()
    return _VIEWS[key]


# ---------------------------------------------------------------------------
# Settling what a plugin owns
# ---------------------------------------------------------------------------

def settle(plugin: str, data_dir, export_dir) -> dict:
    """Compute and keep which loose files `plugin` owns in `data_dir`, from its fresh export; counts.

    See: docs/plans/source_view.md#phases
    """
    archives = claimed_members(data_dir, plugin, record_dir(export_dir, plugin))
    loose = _loose_owned(plugin, data_dir, export_dir, archives)
    write_owned(record_dir(export_dir, plugin), loose)
    _VIEWS.pop(_view_key(export_dir, plugin), None)
    stats = {'archived': len(archives), 'loose': len(loose), 'overrides': len(loose & set(archives))}
    print(f"Sources of {plugin}: {stats['archived']} archived files, {stats['loose']} loose files "
          f"({stats['overrides']} override an archived one)")
    return stats
