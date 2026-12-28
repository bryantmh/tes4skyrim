"""Where finished, installable artefacts land inside the output directory.

`output/` is a WORKSPACE, not a delivery folder. It holds one working folder per
converted plugin (`output/Oblivion.esm/`), the baked LOD mod
(`output/AutoConvertLOD/`), export caches and manifests — all of it intermediate,
none of it what the user installs. The things they DO install were mixed in at
the same level, so finding the four files that actually ship meant knowing which
of a dozen entries were products and which were scaffolding.

Every mod zip is collected here instead (`<plugin>.zip`, `AutoConvertLOD.zip`,
and the zips Install & play's Manual install makes of any mod folder).

Deliberately its own tiny module: independent producers write here —
convert.py's zip phase, pack_lod and the GUI's Manual install through
`write_mod_zip`; the load-order builders (runtime DLLs, body patch, Oblivion
UI, journal patch) write a mod folder in `output/` through `write_mod_folder`
— and they must not import the whole pipeline to learn one folder name.

The name has a SPACE in it and is user-facing, so it is spelled exactly once,
here. Note for scanners: nothing in here is a converted plugin. `output/` is
scanned for plugin folders by `sibling_lod.converted_plugins` and
`gui.scan_converted`; both now accept EITHER `<folder>/<folder>` or a
`<plugin>.manifest.json` inside the folder, because an imported mod's folder is
named for the MOD rather than for any one plugin. `Finished Mods/` holds zips
and a loose .esp but no manifest, so it still satisfies neither test and is
never mistaken for a converted plugin.
"""

import hashlib
import os
import shutil
import time
import sys
import zipfile
from pathlib import Path

FINISHED_DIR_NAME = "Finished Mods"

#: In a mod folder: the Install list's saved summary of its files; whatever changes the folder deletes it.
SUMMARY_NAME = ".tesract_summary.json"

#: The Skyrim body-slot patch: its plugin, and the zip shipping it with the split skin meshes.
BODY_SLOTS_PATCH = "Body Slots Patch"
#: The new-game game selector's output folder.
GAME_SELECT = "TESGameSelect"

# Marks the export ROOT. Used to tell `export/<mod>/<plugin>/`
# (records nested inside a mod) from a plain `export/<plugin>/`.
REGISTRY_FILENAME = "sources.json"


def finished_dir(out_root) -> Path:
    """`out_root`'s finished-mods folder, created if it does not exist.

    Created on demand rather than up front: a run that packages nothing should
    not leave an empty folder promising deliverables it never made.
    """
    d = Path(out_root) / FINISHED_DIR_NAME
    d.mkdir(parents=True, exist_ok=True)
    return d


# ---------------------------------------------------------------------------
#  Writing a mod zip
# ---------------------------------------------------------------------------

def tree_members(root) -> list:
    """[(archive name, file)] for every file under `root`, relative to it."""
    root = Path(root)
    return [(str(p.relative_to(root)), p)
            for p in sorted(root.rglob("*")) if p.is_file()]


def write_mod_zip(zip_path, members, on_file=None) -> int:
    """Zip `members` -- (archive name, file path or bytes) -- to `zip_path`.

    Written under a temporary name and swapped in, so an interrupted run never
    leaves a truncated archive where the GUI looks for a finished one.
    `on_file(count, archive name)` runs after each member. Returns the count.
    """
    zip_path = Path(zip_path)
    tmp = zip_path.with_name(zip_path.name + ".part")
    count = 0
    try:
        with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as zf:
            for arcname, source in members:
                if isinstance(source, bytes):
                    zf.writestr(arcname, source)
                else:
                    zf.write(source, arcname=arcname)
                count += 1
                if on_file is not None:
                    on_file(count, arcname)
        tmp.replace(zip_path)
    except BaseException:
        tmp.unlink(missing_ok=True)
        raise
    return count


def _fill_folder(folder: Path, members, on_file) -> None:
    """Write each (relative path, file path or bytes) of `members` under `folder`."""
    folder.mkdir(parents=True, exist_ok=True)
    for count, (rel, source) in enumerate(members, 1):
        dest = folder / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(source, bytes):
            dest.write_bytes(source)
        else:
            shutil.copy2(source, dest)
        if on_file is not None:
            on_file(count, str(rel))


def forget_summary(folder) -> None:
    """Drop `folder`'s saved file summary, so the Install list reads the folder again.

    See: docs/commentary/core_gui.md#install-summaries
    """
    ledger_file(folder, SUMMARY_NAME).unlink(missing_ok=True)


def _rename_when_free(source: Path, target: Path, tries: int = 20) -> None:
    """Rename a folder, waiting up to 10 seconds while a virus scan of its new files holds it."""
    for left in reversed(range(tries)):
        try:
            source.rename(target)
            return
        except PermissionError:
            if not left:
                raise
            time.sleep(0.5)


def _swap_files(part: Path, folder: Path) -> None:
    """Make `folder` hold exactly `part`'s files, one by one: for a folder an open File Explorer window keeps from
    being renamed.

    See: docs/commentary/core_gui.md#a-mod-folder-held-open
    """
    new = {path.relative_to(part) for path in part.rglob("*") if path.is_file()}
    for rel in new:
        (folder / rel).parent.mkdir(parents=True, exist_ok=True)
        (part / rel).replace(folder / rel)
    for path in [p for p in folder.rglob("*") if p.is_file() and p.relative_to(folder) not in new]:
        path.unlink()
    shutil.rmtree(part, ignore_errors=True)


def _swap_folder(part: Path, folder: Path, old: Path) -> None:
    """Put `part` in `folder`'s place, whole when Windows lets the old one be renamed."""
    try:
        if folder.exists():
            _rename_when_free(folder, old)
    except PermissionError:
        _swap_files(part, folder)
        return
    _rename_when_free(part, folder)


def write_mod_folder(out_root, name: str, members, on_file=None) -> Path:
    """Write `members` -- (relative path, file path or bytes) -- as the mod folder `out_root/name`, replacing it.

    Built under `<name>.part` and swapped in, so an interrupted run never leaves half a mod. The zip an older
    build made of it in Finished Mods is deleted (Manual install zips the folder). Returns the folder.
    See: docs/commentary/core_gui.md#mod-managers
    """
    folder = plugin_out_root(out_root, name)
    part, old = folder.with_name(f"{name}.part"), folder.with_name(f"{name}.old")
    shutil.rmtree(part, ignore_errors=True)
    shutil.rmtree(old, ignore_errors=True)
    try:
        _fill_folder(part, members, on_file)
        _swap_folder(part, folder, old)
    except BaseException:
        if old.exists() and not folder.exists():
            old.rename(folder)
        shutil.rmtree(part, ignore_errors=True)
        raise
    shutil.rmtree(old, ignore_errors=True)
    (Path(out_root) / FINISHED_DIR_NAME / f"{name}.zip").unlink(missing_ok=True)
    return folder


# --- Shared-folder resolution ----------------------------------------------
# Plugins imported together from one mod archive share ONE asset payload but

def _registry():
    """`source_registry`, or None when it cannot be imported at all."""
    try:
        from asset_convert.sources import source_registry
    except ImportError:
        return None
    return source_registry


def asset_root(export_dir, plugin: str) -> Path:
    """`export/<group-or-plugin>/` — the SHARED meshes/textures/sound/trees."""
    reg = _registry()
    if reg is None or not export_dir:
        return Path(export_dir or '') / plugin
    return reg.asset_root(export_dir, plugin)


def record_dir(export_dir, plugin: str) -> Path:
    """`export/<group>/<plugin>/` — THIS plugin's records and own caches."""
    reg = _registry()
    if reg is None or not export_dir:
        return Path(export_dir or '') / plugin
    return reg.record_dir(export_dir, plugin)


def plugin_out_root(out_root, plugin: str, export_dir=None) -> Path:
    """The folder in `out_root` holding `plugin`'s converted artefacts.

    Mirrors the export side: plugins imported together from one mod archive
    share a single folder named for the mod, so the three converted ESMs of a
    resource pack sit side by side rather than in three trees that each hold a
    private copy of the same meshes.

    `export_dir` is where the source registry lives; without it (or for a
    plugin that is not an imported mod) this is `out_root/<plugin>` exactly as
    it has always been.
    """
    reg = _registry() if export_dir else None
    name = reg.asset_root_name(export_dir, plugin) if reg else plugin
    return Path(out_root) / name


def plugin_esm(out_root, plugin: str, export_dir=None) -> Path:
    """The converted plugin file itself: `output/<group-or-plugin>/<plugin>`.

    `out_root / plugin / plugin` was the idiom in a dozen places. It is wrong
    for an imported mod, whose plugins share one folder named for the MOD, and
    every copy of it had to be found and fixed by hand. Call this instead.
    """
    return plugin_out_root(out_root, plugin, export_dir) / plugin


def master_record_dir(export_dir, master: str) -> Path:
    """Where MASTER `master`'s exported records live.

    Identical to `record_dir`, named for the calling context: master lookups
    are where joining a name onto `export/` silently returns a path that does
    not exist, the importer then diffs overrides against nothing, and the
    plugin converts wrong with only a warning. Always resolve a master here.
    """
    return record_dir(export_dir, master)


# ---------------------------------------------------------------------------
#  One handle per plugin
# ---------------------------------------------------------------------------

#: Where the code and its bundled data are: this checkout, or TESRACT.exe's folder.
REPO_ROOT = Path(__file__).resolve().parent
#: Set by the first TESRACT.exe process so every process it starts writes to the same folder.
DATA_ROOT_ENV = "TESRACT_DATA_ROOT"
#: Beside the compiled app's TESRACT.exe: the folder it writes to, relative to the exe's (".." in a release).
DATA_ROOT_FILE = "data_root.txt"


def _data_root() -> Path:
    """Where TESRACT writes (export/, output/, logs/, the config): from source this checkout; compiled,
    the folder DATA_ROOT_FILE beside TESRACT.exe names (else the exe's own folder).

    See: docs/commentary/core_gui.md#folder-build
    """
    inherited = os.environ.get(DATA_ROOT_ENV)
    if inherited:
        return Path(inherited)
    compiled = "__compiled__" in globals()
    root = Path(sys.executable).resolve().parent if compiled else REPO_ROOT
    marker = root / DATA_ROOT_FILE
    if compiled and marker.is_file():
        root = (root / marker.read_text(encoding="utf-8").strip()).resolve()
    os.environ[DATA_ROOT_ENV] = str(root)
    return root


#: Where TESRACT writes; equal to REPO_ROOT when run from source.
DATA_ROOT = _data_root()
DEFAULT_EXPORT = DATA_ROOT / "export"
DEFAULT_OUTPUT = DATA_ROOT / "output"
#: The export root holding every output folder's bookkeeping (`ledger_dir`); tests point it elsewhere.
LEDGER_EXPORT = DEFAULT_EXPORT
#: Under `export/<output folder name>/`: that output folder's build bookkeeping.
LEDGER = "_output"
#: After a converted plugin's name: its override manifest, kept in the ledger.
MANIFEST_SUFFIX = ".manifest.json"
#: After a converted plugin's name: the importer's voice filename map, kept in the ledger.
VOICEMAP_SUFFIX = ".voicemap.txt"
#: After a converted plugin's name: the importer's lip transcripts, kept in the ledger.
LIPTEXT_SUFFIX = ".liptext.txt"
#: After a converted plugin's name: the songs that are radio lines' voice files, kept in the ledger.
RADIOSONGS_SUFFIX = ".radiosongs.txt"
#: The voice type of every radio line, whichever folder Fallout kept its recording in.
RADIO_VOICE = "TES4RadioVoice"
#: Ledger file: source INFO -> name of the ambient conversation copy of its recordings.
VOICECOPIES_SUFFIX = ".voicecopies.txt"
#: The music stage's track list for the importer and the script stage, kept in the ledger.
MUSIC_MANIFEST = "music_tracks.json"


def configured_output(saved) -> Path:
    """The output root a saved `outputDir` names; a relative one is in this install.

    See: docs/reference/pipeline.md#the-config-file-is-per-install
    """
    return DATA_ROOT / saved if saved else DEFAULT_OUTPUT


def output_setting(out_root) -> str:
    """`out_root` as the config saves it: relative when inside this install, else in full.

    A relative path follows the install when the config is copied into a new one.
    See: docs/reference/pipeline.md#the-config-file-is-per-install
    """
    path = configured_output(out_root)
    try:
        return str(path.resolve().relative_to(REPO_ROOT))
    except ValueError:
        return str(path)


class PluginPaths:
    """Every path belonging to one plugin. Read attributes, never build paths.

    Cheap to construct: each attribute resolves on access and the registry
    behind it is cached, so holding one of these is not holding a snapshot.
    """

    __slots__ = ("plugin", "export_root", "out_root")

    def __init__(self, plugin: str, export_root=None, out_root=None):
        self.plugin = plugin
        self.export_root = Path(export_root
                                if export_root is not None else DEFAULT_EXPORT)
        self.out_root = Path(out_root
                             if out_root is not None else DEFAULT_OUTPUT)

    @property
    def records(self) -> Path:
        """`export/<group>/<plugin>/` — this plugin's .txt dump and caches."""
        return record_dir(self.export_root, self.plugin)

    @property
    def assets(self) -> Path:
        """`export/<group>/` — meshes/textures/sound/trees, shared by the mod."""
        return asset_root(self.export_root, self.plugin)

    @property
    def source(self) -> Path:
        """`export/<group>/_source/` — plugin binaries and retained archive."""
        return self.assets / "_source"

    @property
    def out(self) -> Path:
        """`output/<group>/` — where converted artefacts land."""
        return plugin_out_root(self.out_root, self.plugin, self.export_root)

    @property
    def esm(self) -> Path:
        """`output/<group>/<plugin>` — the converted plugin file itself."""
        return self.out / self.plugin

    def master(self, master: str) -> "PluginPaths":
        """The same handle for one of this plugin's MASTERS.

        Masters are where the plain join hurt most: a master that IS converted
        resolved to a path that does not exist, the importer diffed every
        override against nothing, and the only symptom was a warning.
        """
        return PluginPaths(master, self.export_root, self.out_root)

    def __repr__(self):
        return f"PluginPaths({self.plugin!r})"


def paths(plugin: str, export_root=None, out_root=None) -> PluginPaths:
    """The path handle for `plugin`. The one entry point worth memorising."""
    return PluginPaths(plugin, export_root, out_root)


def record_dirs_for_assets(asset_dir) -> list:
    """The RECORD folders whose plugins keep their assets in `asset_dir`.

    The inverse of `asset_root`: a registered mod folder answers the record dir
    of each plugin whose `asset_root` it is and that was exported, in name
    order; any other folder (a flat plugin, a record dir) answers itself. The
    folder above a nested mod's `meshes/` holds no `STAT.txt` of its own.
    See: docs/commentary/asset_convert_nif.md#flame-stats-from-the-masters
    """
    d = Path(os.path.normpath(str(asset_dir)))
    reg = _registry()
    out = []
    if reg is not None and (d.parent / REGISTRY_FILENAME).is_file():
        for name in reg.plugins(d.parent):
            if not _same_dir(reg.asset_root(d.parent, name), d):
                continue
            rec = Path(reg.record_dir(d.parent, name))
            if rec.is_dir():
                out.append(rec)
    return out or [d]


def _same_dir(a, b) -> bool:
    """True when `a` and `b` name one folder (normalised, platform case rule)."""
    def norm(p):
        """`p` absolute, normalised and case-folded as the platform folds it."""
        return os.path.normcase(os.path.abspath(str(p)))
    return norm(a) == norm(b)


def ledger_dir(out_folder) -> Path:
    """Where output folder `out_folder`'s build bookkeeping lives: `export/<its name>/<_ledger_tag>/`.

    See: docs/plans/source_view.md#ledger
    """
    folder = Path(os.path.abspath(str(out_folder)))
    return Path(LEDGER_EXPORT, folder.name, _ledger_tag(folder.parent))


def _ledger_tag(out_root) -> str:
    """`_output` for the default output root, else `_output_<id of the root>`."""
    if _same_dir(out_root, DEFAULT_OUTPUT):
        return LEDGER
    return f"{LEDGER}_{hashlib.sha1(os.path.normcase(os.path.abspath(str(out_root))).encode()).hexdigest()[:8]}"


def ledger_file(out_folder, name: str) -> Path:
    """The bookkeeping file `name` of output folder `out_folder`; an older build's copy in the folder moves there."""
    return _moved_in(Path(out_folder, name), ledger_dir(out_folder) / name)


def root_ledger_file(out_root, name: str) -> Path:
    """The bookkeeping file `name` of the output root itself (`export/_output/<name>`); an older copy moves there."""
    return _moved_in(Path(out_root, name), Path(LEDGER_EXPORT, _ledger_tag(out_root), name))


def _moved_in(old: Path, path: Path) -> Path:
    """`path`, after moving an older build's copy `old` there (or deleting it when `path` exists)."""
    if old.is_file():
        path.parent.mkdir(parents=True, exist_ok=True)
        if path.is_file():
            old.unlink()
        else:
            shutil.move(str(old), str(path))
    return path


def plugin_ledger_file(plugin_output_path, suffix: str) -> Path:
    """The bookkeeping file `<plugin><suffix>` of the converted plugin at `plugin_output_path`."""
    folder, name = os.path.split(str(plugin_output_path))
    return ledger_file(folder, name + suffix)


def ledger_files(out_folder, suffix: str) -> list:
    """Every bookkeeping file of `out_folder` whose name ends in `suffix`; older builds' copies move first."""
    for old in Path(out_folder).glob("*" + suffix):
        ledger_file(out_folder, old.name)
    folder = ledger_dir(out_folder)
    return sorted(folder.glob("*" + suffix)) if folder.is_dir() else []


def asset_cache_chain(export_subdir, filename: str) -> tuple:
    """Every copy of asset cache `filename` this plugin needs, MASTERS FIRST.

    A child plugin caches only the assets it ships, so the masters' copies
    come first and the plugin's own last, letting an override win a shared
    key; a hybrid chain reads the shared mod's copy before all. The imports
    are local: `core.plugin_masters` and `hybrid_assets` import this module.
    See: docs/commentary/tes5_import_navmesh.md#master-owned-cells
    """
    from asset_convert.sources.hybrid_assets import cache_chain
    from core.plugin_masters import master_dir, masters_from_export_header
    chain = cache_chain(export_subdir, filename)
    for name in masters_from_export_header(str(export_subdir)):
        path = str(assets_for(master_dir(export_subdir, name)) / filename)
        if path not in chain:
            chain.append(path)
    own = str(assets_for(export_subdir) / filename)
    if own not in chain:
        chain.append(own)
    if os.environ.get(VANILLA_ASSETS_ENV) == '1':
        chain = [vanilla_copy(p) for p in chain]
    return tuple(chain)


#: Env var: 1 reads each asset cache's `VANILLA_DIR` copy where one exists (the published navmesh cache).
VANILLA_ASSETS_ENV = 'TES_VANILLA_ASSETS'

#: The folder beside an asset tree's caches holding them as a vanilla install builds them.
VANILLA_DIR = '_vanilla'


def vanilla_copy(path) -> str:
    """`path`'s copy under `VANILLA_DIR` beside it when that exists, else `path`.

    See: docs/commentary/tes5_import_navmesh.md#published-cache-is-vanilla
    """
    copy = os.path.join(os.path.dirname(str(path)), VANILLA_DIR, os.path.basename(str(path)))
    return copy if os.path.exists(copy) else str(path)


def assets_for(export_subdir) -> Path:
    """The SHARED asset tree that `export_subdir`'s records belong to.

    Most of the pipeline is handed a plugin's RECORD directory (the folder of
    .txt dumps) and then reaches sideways for assets: `export_dir / 'meshes'`,
    `export_dir / 'collision_cache.bin'`, `export_dir / 'sound' / 'voice'`.
    That worked only while records and assets shared one folder. For an
    imported mod the records are one level deeper than the assets, so those
    joins point at a folder that does not exist and the lookup silently
    answers "nothing" -- no mesh bounds, no collision, no voice.

    Given `export/<Mod>/<plugin>/` this returns `export/<Mod>/`; given a
    plain `export/<plugin>/` it returns it unchanged. Pass a record dir and
    read assets from the result.
    """
    d = Path(export_subdir)
    parent = d.parent
    # `<root>/<mod>/<plugin>` is the only nested shape: the grandparent is the
    # export root, marked by the registry file sitting in it.
    if (parent.parent / REGISTRY_FILENAME).is_file() and not (
            d / REGISTRY_FILENAME).is_file():
        if (parent / REGISTRY_FILENAME).is_file():
            return d          # d is directly under the root: not nested
        return parent
    return d

