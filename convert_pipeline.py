"""The conversion pipeline behind `convert.py`: argument handling, the steps, and the run log.

`convert.py` is only the entry point and imports this module in `main()`.
See: docs/commentary/performance.md#thin-entry
"""

import io
import os
import shutil
import subprocess
import sys
import time
import traceback
from pathlib import Path
from types import SimpleNamespace

# Ensure stdout/stderr can handle Unicode on Windows consoles (cp1252 → utf-8)
# Ensure stdout/stderr can handle Unicode on Windows consoles (cp1252 → utf-8)
# and make sure they are line-buffered so output flushes promptly when
# the process is not attached to a TTY (important for GUI piping).
if sys.stdout and hasattr(sys.stdout, "buffer"):
    try:
        # Preferred: reconfigure existing TextIOWrapper (Python 3.7+)
        sys.stdout.reconfigure(encoding="utf-8", errors="replace", line_buffering=True)
    except Exception:
        sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace", line_buffering=True)
if sys.stderr and hasattr(sys.stderr, "buffer"):
    try:
        sys.stderr.reconfigure(encoding="utf-8", errors="replace", line_buffering=True)
    except Exception:
        sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding="utf-8", errors="replace", line_buffering=True)

SCRIPT_DIR = Path(__file__).parent.resolve()  # TESConversion root


from output_layout import (BODY_SLOTS_PATCH, DATA_ROOT, configured_output, finished_dir, forget_summary,
                           paths, plugin_out_root, record_dir, tree_members,
                           write_mod_folder, write_mod_zip)
from papyrus_compile import phase_compile
from tes5_import.base import cell_spans
from tes4_export.tes3_reader import is_tes3
from tes4_export.morroblivion_companion import export_companion
from tes4_export.morrowind_patch import (
    PATCH_NAME, register_source as register_patch_source, stage_pair_scripts)
from tes4_export.morrowind_patch_build import run_patch_export
from core.redguard_options import REDGUARD_NAME, SOURCE_KEY as REDGUARD_SOURCE
from tes4_export.export_redguard import run_redguard_export
from tes4_export.redguard_oblivion import redguard_masters
from tes4_export.redguard_overhaul import apply_models
from tes4_export.redguard_pack import MOD_NAME as REDGUARD_OVERHAUL, add_files, read_record
from tes4_export.redguard_overhaul_plugin import PLUGIN as OVERHAUL_PLUGIN
from core.plugin_masters import (is_redguard_export, binary_master_chain, get_masters_from_binary,
                                 is_master_export, masters_first,
                                 masters_from_export_header, topological_order)
import core.run_log as run_log
from core import gauntlet_option
from core.phase_info import PHASE_INFO
from core.gui.destinations import SKYRIM, by_key, enderal_data
from core.load_order import data_folders, plugin_files
from core.python_cmd import names_args, python_cmd, read_names
from core.skyrim_language import language

from core.release_assets import download_allowed
from core.subprocess_flags import POPEN_FLAGS as _POPEN_FLAGS
from core.process_job import describe_limit
from core.step_child import CHILD_STEPS, child_step, run_in_child
from core.heavy_lock import SUPERVISED_ENV_VAR, hold_heavy_lock
from core.collision_options import TWO_SIDED_ENV_VAR, default_for_plugin
from core.navmesh_options import set_navmesh_pins_dir
from tools.esm.make_master import flag_imported

from source_paths import (get_paths, is_asset_only,
                          load_config, resolve_plugin_path)
from asset_convert.lod.sibling_lod import converted_plugin_files
from asset_convert.sources import hybrid_assets, output_files, source_registry, source_view
from asset_convert.sources.mod_pack import pack_companions, pack_remaster
from asset_convert.sources.source_registry import companion_name
from asset_convert.sources.referenced_sounds import fill_missing_sounds
from asset_convert import video
from asset_convert.collision.mopp_bridge import BridgeUnavailable
from asset_convert.nif.twin_meshes import build_new_twins
from asset_convert.video_redguard import convert_redguard_movies
from asset_convert.remaster import install as remaster_install
from convert_cli import (SCOPED_STEPS, apply_config_overrides, build_parser,
                         selected_steps, unscoped_steps)
import preflight
import version as _version


# ---------------------------------------------------------------------------
#  Source management: --list-mods, --import-mod, --remove-mod
# ---------------------------------------------------------------------------

def _list_sources(export_dir: str) -> int:
    """--list-mods: Data folders, every plugin with several copies, then imported mods.

    See: docs/commentary/asset_convert_mod_ingest.md#same-named-plugins
    """
    _list_directories(export_dir)
    groups = source_registry.groups(export_dir)
    if not groups:
        print("No imported mods. Add one with:\n"
              "  python convert.py --import-mod <archive|folder>")
        return 0
    print(f"Imported mods ({len(groups)}):")
    for _gid, label, plugs in groups:
        first = source_registry.get(export_dir, plugs[0]) if plugs else {}
        total = sum((first or {}).get("counts", {}).values())
        print(f"  {label}" + (f"  ({total} files)" if total else ""))
        for name in plugs:
            print(f"    - {name}{_mod_plugin_note(export_dir, name)}")
    return 0


def _list_directories(export_dir: str) -> None:
    """Each registered Data folder, then each plugin found in more than one of them."""
    dirs = source_registry.directories(export_dir)
    print(f"Data folders ({len(dirs)}):")
    names = set()
    for row in dirs:
        print(f"  {row['label']}: {row['path']}")
        if os.path.isdir(row['path']):
            names.update(n for n in os.listdir(row['path'])
                         if n.lower().endswith((".esm", ".esp", ".esl")))
    shared = [(n, source_registry.copies(export_dir, n))
              for n in sorted(names, key=str.lower)]
    shared = [(n, rows) for n, rows in shared if len(rows) > 1]
    if shared:
        print("Plugins in more than one Data folder "
              "(pass --data-dir to convert a copy):")
    for name, rows in shared:
        print(f"  {name}")
        for path, folder in rows:
            print(f"    {path} -> export/{folder}")
    print()


def _mod_plugin_note(export_dir: str, name: str) -> str:
    """What --list-mods adds after an imported plugin: its kinds, or a missing binary."""
    entry = source_registry.get(export_dir, name) or {}
    if not entry.get("plugin"):
        kinds = ", ".join(k for k in ("meshes", "textures", "sound", "trees")
                          if (entry.get("capabilities") or {}).get(k))
        return "  (no plugin" + (f"; {kinds}" if kinds else "") + ")"
    if source_registry.plugin_binary(export_dir, name):
        return ""
    return "   [binary MISSING]"


def _mod_commands(args, export_dir: str, tes4_data: str) -> int:
    """Handle --import-mod / --remove-mod, then exit.

    Several sources import IN ORDER into one asset tree, later ones winning,
    as a mod manager resolves them. A source may also name an existing export
    tree, which is how the base game joins the stack.
    """
    from asset_convert.sources import mod_ingest

    if args.remove_mod:
        if mod_ingest.remove(args.remove_mod, export_dir):
            print(f"Removed {args.remove_mod}")
            return 0
        print(f"{args.remove_mod!r} is not an imported mod. "
              f"See --list-mods.")
        return 1

    sources = args.import_mod
    if isinstance(sources, str):
        sources = [sources]
    missing_src = [x for x in sources
                   if not os.path.exists(x)
                   and not (Path(export_dir) / x).is_dir()]
    if missing_src:
        for x in missing_src:
            print(f"ERROR: not found: {x}")
        return 1
    if len(sources) > 1 and not args.merge_as:
        print("ERROR: several sources need --as NAME to say which asset tree "
              "they merge into.")
        print("  python convert.py --import-mod A B C --as \"My Overhaul\"")
        return 1

    if len(sources) > 1:
        return _import_ordered(sources, args, export_dir, tes4_data,
                               mod_ingest)
    return _import_single(sources[0], args, export_dir, tes4_data, mod_ingest)


def _import_single(src, args, export_dir: str, tes4_data: str, mod_ingest) -> int:
    """Import one archive or mod folder, then say how to convert it."""
    try:
        manifest = mod_ingest.inspect(src)
        _print_manifest(manifest, mod_ingest)
        results = mod_ingest.ingest(
            src, export_dir,
            plugin_members=args.plugin_member,
            manifest=manifest)
    except mod_ingest.IngestError as exc:
        print(f"ERROR: {exc}")
        return 1
    _warn_missing_masters(_missing_master_exports(results, export_dir, tes4_data))
    first = sorted(results)[0]
    _write_base_plugins(export_dir,
                        source_registry.asset_root_name(export_dir, first),
                        args.base)
    _print_next_step(first, results, mod_ingest)
    return 0


def _print_manifest(manifest, mod_ingest) -> None:
    """What an import found in the archive before it is ingested."""
    print(f"Archive : {manifest.path.name}")
    print(f"Layout  : {mod_ingest.layout_description(manifest.payload_root)}")
    print(f"Contents: {manifest.summary()}")
    if manifest.ambiguous_data:
        print("WARNING: several equally-shallow Data folders "
              f"({', '.join(manifest.ambiguous_data)}); using the first.")
    if manifest.bsas:
        print(f"BSAs    : {len(manifest.bsas)}")
    if manifest.nested:
        print(f"Nested  : {len(manifest.nested)} archive(s)")
    print(f"Plugins : {', '.join(manifest.plugins)}")


def _warn_missing_masters(missing) -> None:
    """Name every master with no export yet; importing before them resolves to nothing."""
    if not missing:
        return
    print()
    print("WARNING: these masters have no export yet:")
    for master, users in sorted(missing.items()):
        print(f"  {master}  (needed by {', '.join(sorted(users))})")
    print("Convert them FIRST, or the import will resolve their records "
          "to nothing:")
    print(f"  python convert.py -f {sorted(missing)[0]}")


def _print_next_step(first, results, mod_ingest) -> None:
    """The command that converts what was just imported; an asset-only mod gets only its asset steps."""
    quoted = f'"{first}"' if ' ' in first else first
    caps = (results[first] or {}).get('capabilities') or {}
    print()
    if caps.get('plugin', True):
        print("Imported. Convert it with:")
        print(f"  python convert.py -f {quoted}")
    else:
        steps = sorted(mod_ingest.available_steps(caps)
                       & {'meshes', 'speedtrees', 'sounds'})
        flags = ' '.join(f'--{s.replace("_", "-")}-only' for s in steps)
        print("Imported (asset-only mod -- no plugin to export or import).")
        print("Convert its assets with:")
        print(f"  python convert.py -f {quoted} {flags}".rstrip())


def _import_ordered(sources, args, export_dir, tes4_data, mod_ingest):
    """Import several sources IN ORDER into one shared asset tree.

    This is the conflict resolution a mod manager does, moved to import time.
    It has to happen here because the conversion's decisions are cross-mod: a
    shape's specular comes from whichever normal map WINS, its parallax from
    whichever diffuse wins.  Convert each mod on its own and it decides against
    textures the player will never see -- measured on the author's own stack,
    a single forgotten folder left 5139 shapes without a height map.

    Plugins are NOT pooled: each still registers under its own name, so the
    same list yields both orderings by projection -- assets from the entries
    that ship assets, plugins from the entries that ship plugins.
    """
    target = args.merge_as
    index = mod_ingest.new_index()
    tgt_dir = Path(export_dir) / target

    if args.fresh and tgt_dir.is_dir():
        n = sum(1 for p in tgt_dir.rglob('*') if p.is_file())
        print(f"--fresh: clearing the previous '{target}' assets ({n} files)")
        for cat in mod_ingest.ASSET_DIRS:
            d = tgt_dir / cat
            if d.is_dir():
                shutil.rmtree(d)
    elif tgt_dir.is_dir():
        print(f"NOTE: '{target}' already exists and sources are layered ON "
              f"TOP of it.\n      Files from an earlier import survive; use "
              f"--fresh to start clean.\n")

    print(f"Merging {len(sources)} source(s) into '{target}', in order:\n")

    results = {}
    for n, src in enumerate(sources, 1):
        print(f"[{n}/{len(sources)}] {src}")
        if not os.path.exists(src) and (Path(export_dir) / src).is_dir():
            # An export tree that already exists: this is the base game
            # joining the stack instead of sitting beside it, so its own
            # meshes are converted against the retextures that will win.
            try:
                mod_ingest.seed_from_export(export_dir, src, target,
                                            index=index)
            except mod_ingest.IngestError as exc:
                print(f"  ERROR: {exc}")
                return 1
            print()
            continue
        try:
            man = mod_ingest.inspect(src)
        except mod_ingest.IngestError as exc:
            print(f"  ERROR: {exc}")
            return 1
        print(f"  {man.summary()}"
              + (f"; plugins: {', '.join(man.plugins)}" if man.plugins
                 else "; no plugin"))
        try:
            # force=True: a merge is an explicit request, and the idempotence
            # cache is keyed per source, so it cannot see that the SHARED tree
            # still needs this source re-applied on top of the others.
            res = mod_ingest.ingest(
                src, export_dir,
                plugin_members=args.plugin_member,
                manifest=man, force=True,
                asset_target=target, index=index)
        except mod_ingest.IngestError as exc:
            print(f"  ERROR: {exc}")
            return 1
        results.update(res)
        print()

    print("=" * 60)
    print(f"Asset index for '{target}'")
    print("=" * 60)
    total = len(index['files'])
    for label, placed in index['per_source'].items():
        won = sum(1 for v in index['files'].values() if v == label)
        share = won * 100.0 / total if total else 0.0
        note = '  <- contributed nothing that survived' if not won else ''
        print(f"  {label:<44} {placed:>6} placed, {won:>6} winning "
              f"({share:5.1f}%){note}")
    print(f"  {'TOTAL':<44} {total:>6} files")

    if index['overwrites']:
        print(f"\n{len(index['overwrites'])} file(s) overwritten by a later "
              f"source:")
        for rel, prev, now in index['overwrites'][:15]:
            print(f"  {rel}\n      {prev}  ->  {now}")
        if len(index['overwrites']) > 15:
            print(f"  ... ({len(index['overwrites']) - 15} more)")

    missing = _missing_master_exports(results, export_dir, tes4_data)
    if missing:
        print("\nWARNING: these masters have no export yet:")
        for master, users in sorted(missing.items()):
            print(f"  {master}  (needed by {', '.join(sorted(users))})")

    quoted = f'"{target}"' if ' ' in target else target
    _write_base_plugins(export_dir, target, args.base)
    print(f"\nMerged. Convert it with:\n  python convert.py -f {quoted}")
    return 0


def _write_base_plugins(export_dir, name, bases):
    """Record which plugins a mod builds on, for the texture fallback.

    An asset-only mod declares no master -- it has no plugin and so no
    `_HEADER.txt` -- but its meshes still reference the base game's textures.
    Without this the converter cannot resolve them: measured on the author's
    parallax mod, 1602 of 3357 referenced texture paths existed ONLY in the
    base export.  See nif_converter.master_texture_roots.
    """
    if not bases:
        return
    from asset_convert.nif.shaders import BASE_PLUGINS_FILE
    d = Path(export_dir) / name / '_source'
    d.mkdir(parents=True, exist_ok=True)
    (d / BASE_PLUGINS_FILE).write_text('\n'.join(bases) + '\n',
                                       encoding='utf-8')
    print(f"  Base: {', '.join(bases)} (textures resolve through these)")


def _missing_master_exports(results, export_dir: str, tes4_data: str) -> dict:
    """{master_name: {plugins needing it}} for masters lacking an export dir.

    Resolved through the registry, never by joining the name onto `export/`:
    an imported mod's plugins live inside their mod's shared folder.

    See: docs/commentary/tes5_import_mod_merge.md#master-export-resolution
    """

    missing = {}
    for name in results:
        binary = source_registry.plugin_binary(export_dir, name)
        if not binary:
            continue
        for master in get_masters_from_binary(str(binary)):
            if os.path.isdir(record_dir(export_dir, master)):
                continue
            missing.setdefault(master, set()).add(name)
    return missing


# ===========================================================================
# Phase 1: Export TES4 RECORDS
# ===========================================================================

def _plugins_to_convert(args, config: dict, tes4_data: str,
                        export_dir: str) -> list:
    """The plugins to convert, masters first.

    Files always come from -f/--files, which is also how the GUI passes the
    selected plugins; `config["files"]` is a legacy fallback only. A mod's
    folder or label is refused when the mod ships plugins.

    See: docs/reference/pipeline.md#-f-takes-the-plugin
    """
    files = ([PATCH_NAME] if args.build_morrowind_patch
             else args.files or config.get("files", []))
    for name in files:
        shipped = source_registry.mod_plugins(export_dir, name)
        if shipped:
            raise SystemExit(
                f'ERROR: "{name}" is a mod, not a plugin. Convert its '
                f'plugin(s) instead: -f {" ".join(shipped)}')
    present = source_registry.present_plugins(export_dir, files)
    for name in files:
        if name not in present:
            print(f"[{name}] Skipped: it was deleted from its mod's folder.")
    ordered = topological_order(
        present, lambda name: resolve_plugin_path(name, tes4_data, export_dir))
    return masters_first(ordered, lambda name: redguard_masters(config, export_dir) if name == REDGUARD_NAME else [])


def _export_records(file_name: str, tes4_data: str, export_dir: str,
                 config: dict):
    """Write the plugin's record dump (TES3, TES4 or the compatibility patch); False on failure."""
    from tes4_export.tes4_reader import read_file
    from tes4_export.export import export_file, export_header, use_source_codec

    if file_name == PATCH_NAME:
        return run_patch_export(export_dir)
    if file_name == REDGUARD_NAME:
        return run_redguard_export(export_dir, config)
    out_dir = str(record_dir(export_dir, file_name))

    # Find the source file -- the Oblivion Data directory, or an imported mod's
    # retained binary under export/<plugin>/_source/.
    source = resolve_plugin_path(file_name, tes4_data, export_dir)
    if not os.path.isfile(source):
        print(f"[{file_name}] ERROR: Source file not found: {source}")
        return False

    if is_tes3(source):
        from tes4_export.export_morrowind import run_export
        return run_export(file_name, source, export_dir, config) and export_companion(export_dir, file_name)

    print(f"[{file_name}] Exporting...")
    t0 = time.time()

    # Header-only scan: format worker processes re-read record data from
    # their own mmap of the source file (see tes4_export.export).
    header, all_records = read_file(source, parse_subs=False)

    t1 = time.time()
    print(f"  Scanned {len(all_records)} records in {t1-t0:.2f}s")

    os.makedirs(out_dir, exist_ok=True)
    use_source_codec(source, all_records)
    export_header(header, out_dir)

    # Export EVERY record in the file. Records carrying a master's load-order
    # index are overrides of that master and belong to this plugin just as much
    # as its new records (a translation plugin is ~100% overrides) — the import
    # remaps them onto the converted master rather than duplicating it.
    # Auto-detect masters from the binary header for override reporting only.
    masters = get_masters_from_binary(source)

    type_filter = None  # Export all types; skip types are handled by import

    export_file(all_records, out_dir, type_filter=type_filter,
                source_path=source, own_index=len(masters))

    t2 = time.time()
    print(f"[{file_name}] Export complete in {t2-t0:.2f}s")

    return True

def phase_export(file_name: str, tes4_data: str, export_dir: str, config: dict) -> bool:
    """Export a plugin: drop its source copies, write its records, then settle its sources.

    The export holds pointers, never a copy of a source file; an unpacked mod's
    folders are its source and stay.
    See: docs/plans/source_view.md#pointers
    """
    from asset_convert.sources.export_sources import clear_sources
    from tes4_export.gauntlet_pairs import split_export

    clear_sources(file_name, export_dir)
    if not _export_records(file_name, tes4_data, export_dir, config):
        return False
    cell_spans.write(str(record_dir(export_dir, file_name)))
    tes3 = file_name not in (PATCH_NAME, REDGUARD_NAME) and _settle(file_name, tes4_data, export_dir)
    if not tes3 and split_export(export_dir, file_name, config.get(gauntlet_option.CONFIG_KEY) is True):
        cell_spans.write(str(record_dir(export_dir, file_name)))
    return True


def _settle(file_name: str, tes4_data: str, export_dir: str) -> bool:
    """Settle the sources of a freshly exported plugin; whether it is a TES3 file."""
    from asset_convert.sources.export_sources import settle_sources

    source = resolve_plugin_path(file_name, tes4_data, export_dir)
    data_dir = None if source_registry.get(export_dir, file_name) else _plugin_data_dir(file_name, tes4_data, export_dir)
    tes3 = os.path.isfile(source) and is_tes3(source)
    settle_sources(file_name, data_dir, export_dir, tes3)
    return tes3


def _plugin_data_dir(file_name: str, tes4_data: str, export_dir: str) -> str:
    """The Data directory holding this plugin, and therefore its archives.

    A plugin from a registered install -- Morrowind, say -- keeps its BSAs
    beside itself, not in the Oblivion Data directory.
    """
    source = resolve_plugin_path(file_name, tes4_data, export_dir)
    if os.path.isfile(source):
        return os.path.dirname(source)
    return tes4_data

def _use_plugin_namespace(file_name: str) -> str:
    """Install `file_name`'s asset namespace for the phase about to run.

    Every phase runs in its own process, and only the ones calling into
    asset_pipeline set this, so the rest wrote the default namespace whatever
    plugin they were handed. The Morroblivion texture map rides along, since
    it rewrites the same texture paths.
    See: docs/commentary/asset_convert_texture.md#per-game-asset-namespace
    """
    from asset_convert.game_paths import namespace_for, set_namespace
    from asset_convert.nif import morroblivion_textures
    rec_dir = record_dir(str(DATA_ROOT / "export"), file_name)
    ns = namespace_for(rec_dir)
    set_namespace(ns)
    morroblivion_textures.activate(rec_dir)
    return ns


# ===========================================================================
# Phase 3: CONVERT MESHES AND TEXTURES
# ===========================================================================

def phase_assets(file_name: str, config: dict, output_dir: str = None,
                 mesh_subdirs=None, two_sided=None, parallax=False,
                 textures_only=False, skip_hair=False):
    """Convert extracted NIF assets and copy textures to output (meshes only).

    `two_sided` tri-states two-sided mesh collision: True/False force it, None
    takes the per-plugin default for `file_name`.  The decision is pinned into
    the environment because collision is built inside multiprocessing mesh
    workers, which inherit the environment but not this call's arguments.
    """
    _use_plugin_namespace(file_name)
    from asset_convert.asset_pipeline import convert_meshes

    extract_dir = str(DATA_ROOT / "export")
    out_dir     = output_dir or str(DATA_ROOT / "output")

    if two_sided is None:
        two_sided = default_for_plugin(file_name)
        origin = "plugin default"
    else:
        origin = "requested"
    os.environ[TWO_SIDED_ENV_VAR] = "1" if two_sided else "0"
    print(f"[{file_name}] Two-sided collision: "
          f"{'on' if two_sided else 'off'} ({origin})")

    print(f"[{file_name}] Converting meshes (NIFs + textures)...")
    stats = convert_meshes(
        source_file=file_name,
        extract_dir=extract_dir,
        output_dir=out_dir,
        mesh_subdirs=mesh_subdirs,
        parallax=parallax,
        textures_only=textures_only,
        skip_hair=skip_hair,
    )
    total = sum(v for v in stats.values() if isinstance(v, int))
    print(f"[{file_name}] Meshes complete ({total} items processed)")
    done = file_name != REDGUARD_NAME or (
        apply_models(config, extract_dir, out_dir) and _import_overhaul(extract_dir, out_dir))

    # Book inventory-art: bake each distinct BOOK model's textures onto the
    # vanilla Skyrim reading rigs (see asset_convert/ui/book_inam.py); the import
    # phase points each BOOK's INAM at meshes\tes4\clutter\books\inv\<base>.nif
    if textures_only:
        print(f"[{file_name}] Textures only: no meshes, no book art "
              f"(PGPatcher patches the meshes in the load order)")
        return done
    if mesh_subdirs:
        return done

    from asset_convert.ui.book_inam import generate_book_inams

    _, tes5_data = get_paths(config)
    print(f"[{file_name}] Generating book inventory-art meshes...")
    bstats = generate_book_inams(
        source_file=file_name,
        extract_dir=extract_dir,
        output_dir=out_dir,
        skyrim_data=tes5_data or None,
    )
    print(f"[{file_name}] Book INAM complete: ok={bstats['ok']} "
          f"note={bstats['note']} skip={bstats['skip']} fail={bstats['fail']}")
    return done

# ===========================================================================
# Phase 4: CONVERT SPEEDTREES
# ===========================================================================

def phase_speedtrees(file_name: str, config: dict, output_dir: str = None):
    """Convert SpeedTree `.spt` files into NIFs (separate step)."""
    _use_plugin_namespace(file_name)
    from asset_convert.asset_pipeline import convert_speedtrees

    extract_dir = str(DATA_ROOT / "export")
    out_dir     = output_dir or str(DATA_ROOT / "output")

    print(f"[{file_name}] Converting SpeedTrees (SPTs)...")
    stats = convert_speedtrees(
        source_file=file_name,
        extract_dir=extract_dir,
        output_dir=out_dir,
    )
    s = stats.get('spt_conversion', {})
    print(f"[{file_name}] SpeedTrees complete: ok={s.get('ok',0)} fail={s.get('fail',0)} skip={s.get('skip',0)}")
    return True

# ===========================================================================
# Phase 5: CONVERT CREATURES
# ===========================================================================

def phase_creatures(file_name: str, tes5_data: str, config: dict,
                    output_dir: str = None, only: list = None):
    """Convert creatures: generated behavior projects (skeleton.hkx,
    animations, behavior graph), skeleton/body NIF conversion, and
    registration in the merged animation singlefiles. `only` names the
    creature folders to rebuild; the rest stay registered as they are.

    Must run BEFORE import: Phase 0f of the importer reads
    export/<name>/creature_projects.json to generate RACE/ARMA/ARMO chains.
    NPC_ humanoids are unaffected (they keep the Skyrim race overrides).
    """
    _use_plugin_namespace(file_name)
    from asset_convert.havok.creature_pipeline import convert_creatures

    export_root = str(DATA_ROOT / "export")
    export_subdir = str(record_dir(export_root, file_name))
    if not os.path.isdir(export_subdir):
        print(f"[{file_name}] No export directory, skipping creatures")
        return False
    out_root = Path(output_dir) if output_dir else DATA_ROOT / "output"
    out_meshes = str(plugin_out_root(out_root, file_name, export_root)
                     / "meshes")

    scope = f" (only {', '.join(only)})" if only else ""
    print(f"[{file_name}] Converting creatures (behavior projects + meshes){scope}...")
    res = convert_creatures(export_subdir, out_meshes, names=only)
    print(f"[{file_name}] Creatures complete "
          f"({len(res['projects'])} projects, {len(res['errors'])} errors)")
    return not res['errors']

# ===========================================================================
# Phase 6: BUILD TES5 PLUGIN
# ===========================================================================

def _install_navmesh_cache(file_name: str, config: dict) -> None:
    """Install the prebuilt navmesh cache (drop-in, else download if allowed); never fatal."""
    try:
        from tools.navmesh.navmesh_cache import auto_install
        auto_install(file_name, allow_download=download_allowed(config))
    except Exception as exc:
        print(f"  Navmesh cache: unavailable ({exc}); generating normally.")


def phase_import(file_name: str, tes4_data: str, tes5_data: str,
                 export_dir: str, config: dict, output_dir: str = None):
    """Import using the Python tes5_import package."""
    _use_plugin_namespace(file_name)
    from tes5_import.pipeline import import_plugin
    from tes5_import.overrides.master_index import MissingMasterOutputError
    from tes5_import.base.artifact_schema import StaleArtifactError

    export_subdir = str(record_dir(export_dir, file_name))
    if not os.path.isdir(export_subdir):
        print(f"[{file_name}] No export directory, skipping import")
        return False

    _install_navmesh_cache(file_name, config)

    out_root = output_dir or str(DATA_ROOT / "output")
    os.makedirs(out_root, exist_ok=True)
    # Every plugin gets its own output folder (output/<plugin>/<plugin>), which
    # is also where the asset/mesh pipeline writes. Create it unconditionally:
    # relying on the folder already existing left plugins with no asset phase
    # (e.g. Translation.esp) written as a bare file in output/, with their
    # voicemap/liptext companions loose in the output root.
    # An imported mod's plugins all land in their mod's folder, so this must
    # agree with where the asset phases write -- otherwise the ESM and its
    # meshes end up in two different mods.
    plugin_dir = str(plugin_out_root(out_root, file_name, export_dir))
    os.makedirs(plugin_dir, exist_ok=True)
    output_path = os.path.join(plugin_dir, file_name)

    source = resolve_plugin_path(file_name, tes4_data, export_dir)
    tes4_masters = get_masters_from_binary(source) if os.path.isfile(source) else masters_from_export_header(export_subdir)
    masters = ['Skyrim.esm'] + tes4_masters

    is_esm = is_master_export(export_subdir)

    print(f"[{file_name}] Importing...")
    print(f"  Masters: {', '.join(masters)}")
    try:
        converted, errors = import_plugin(
            export_dir=export_subdir,
            output_path=output_path,
            masters=masters,
            is_esm=is_esm,
            output_root=out_root,
        )
    except (MissingMasterOutputError, StaleArtifactError) as e:
        print(f"[{file_name}] ERROR: {e}")
        return False

    ok = errors == 0 and _import_companion(file_name, export_dir, out_root)
    ok = ok and (file_name != REDGUARD_NAME or _import_overhaul(export_dir, out_root))
    ok = ok and build_new_twins(file_name, export_dir, out_root)
    built = {name.lower(): str(path) for name, path in converted_plugin_files(Path(out_root)).items()}
    for plugin in (output_path, str(paths(companion_name(file_name), export_dir, out_root).esm)):
        for name in flag_imported(plugin, config, built):
            print(f"  {name} flagged as a master (ESM)")
    return ok


def phase_faces(file_name: str, export_dir: str, output_dir: str = None) -> bool:
    """Bake the faces of the plugin an import just wrote, once that import's memory is given back.

    See: docs/commentary/asset_convert_facegen.md#face-memory
    """
    from asset_convert.character import faces
    _use_plugin_namespace(file_name)
    out_root = output_dir or str(DATA_ROOT / "output")
    faces.run(str(record_dir(export_dir, file_name)), paths(file_name, export_dir, out_root).esm, export_dir, out_root)
    return True


def _import_overhaul(export_dir: str, out_root: str) -> bool:
    """Import the visual overhaul's plugin into its mod, where that and the converted Redguard.esm are in the output.

    See: docs/commentary/assets_redguard_visual_overhaul.md#overhaul-plugin
    """
    from tes5_import.redguard_overhaul_import import import_overhaul
    folder, redguard = Path(out_root) / REDGUARD_OVERHAUL, paths(REDGUARD_NAME, export_dir, out_root).esm
    records = record_dir(export_dir, REDGUARD_NAME) / OVERHAUL_PLUGIN
    if not read_record(folder)['files'] or not redguard.is_file():
        return True
    if not (records / '_HEADER.txt').is_file():
        print(f"[{OVERHAUL_PLUGIN}] ERROR: {REDGUARD_NAME} was exported by an older version; export it again")
        return False
    print(f"[{OVERHAUL_PLUGIN}] Importing...")
    import_overhaul(records, redguard, folder / OVERHAUL_PLUGIN, out_root)
    add_files(folder, [OVERHAUL_PLUGIN])
    return True


def _import_companion(file_name: str, export_dir: str, out_root: str) -> bool:
    """Import `file_name`'s hybrid companion beside it, or delete a stale converted one.

    See: docs/commentary/tes4_export_morrowind.md#hybrid-companion
    """
    from tes5_import.companion_import import import_companion
    from tes5_import.overrides.master_index import MissingMasterOutputError
    companion = paths(companion_name(file_name), export_dir, out_root)
    if not (companion.records / '_HEADER.txt').is_file():
        companion.esm.unlink(missing_ok=True)
        return True
    print(f"[{companion.plugin}] Importing...")
    try:
        errors = import_companion(str(companion.records), str(companion.esm), out_root)
    except MissingMasterOutputError as e:
        print(f"[{companion.plugin}] ERROR: {e}")
        return False
    return errors == 0

# ===========================================================================
# Phase 7: CONVERT SOUNDS
# ===========================================================================

def phase_sounds(file_name: str, config: dict, output_dir: str = None,
                 tes4_data: str = None):
    """Convert extracted sound files from BSA to XWM format in output.

    Music and the videos the plugin's scripts play ride this stage too.
    """
    _use_plugin_namespace(file_name)
    from asset_convert.asset_pipeline import convert_sounds

    extract_dir = str(DATA_ROOT / "export")
    out_dir     = output_dir or str(DATA_ROOT / "output")

    filled = fill_missing_sounds(file_name, _plugin_data_dir(file_name, tes4_data, extract_dir), extract_dir)
    print(f"[{file_name}] {filled} referenced sound(s) taken from other archives")
    print(f"[{file_name}] Converting sounds to XWM...")
    stats = convert_sounds(
        source_file=file_name,
        extract_dir=extract_dir,
        output_dir=out_dir,
    )
    converted = stats.get('converted', 0)
    copied    = stats.get('copied', 0)
    failed    = stats.get('failed', 0)
    print(f"[{file_name}] Sounds complete "
          f"({converted} converted to XWM, {copied} copied, {failed} failed)")

    # Music rides the sound phase: same encoders (ffmpeg + xWMAEncode), so a
    # single --sounds-only rebuilds both.  It writes music_tracks.json, which
    # the importer reads to build MUST/MUSC, so it must run before --import-only
    # for the records to name real files.
    from asset_convert.audio.music_convert import convert_music
    print(f"[{file_name}] Converting music to xWMA...")
    mstats = convert_music(
        source_file=file_name,
        extract_dir=extract_dir,
        output_dir=out_dir,
    )
    print(f"[{file_name}] Music complete "
          f"({mstats.get('converted', 0)} converted, "
          f"{mstats.get('cached', 0)} cached, "
          f"{mstats.get('failed', 0)} failed, "
          f"{mstats.get('tracks', 0)} tracks)")
    if is_redguard_export(str(record_dir(extract_dir, file_name))):
        video.report(file_name, convert_redguard_movies(file_name, extract_dir, out_dir, config.get(REDGUARD_SOURCE)))
    else:
        video.report(file_name, video.convert_videos(
            file_name, extract_dir, out_dir,
            _plugin_data_dir(file_name, tes4_data, extract_dir)))
    return True


# ===========================================================================
# Phase 8: CONVERT SCRIPTS
# ===========================================================================

def phase_scripts(file_name: str, config: dict, output_dir: str = None):
    """Convert TES4 scripts to Papyrus .psc source files."""
    _use_plugin_namespace(file_name)
    from script_convert.pipeline import convert_all_scripts
    from tes5_import.base.artifact_schema import StaleArtifactError

    export_root = str(DATA_ROOT / "export")
    export_subdir = str(record_dir(export_root, file_name))
    if not os.path.isdir(export_subdir):
        print(f"[{file_name}] No export directory, skipping scripts")
        return False

    out_root = Path(output_dir) if output_dir else DATA_ROOT / "output"
    if file_name == PATCH_NAME:
        staged = stage_pair_scripts(export_root, out_root)
        print(f"[{file_name}] Staged {staged} split-pair child script(s)")
        return True
    script_dir = (plugin_out_root(out_root, file_name, export_root)
                  / "scripts" / "source")

    print(f"[{file_name}] Converting scripts to Papyrus...")
    try:
        stats = convert_all_scripts(export_subdir, str(script_dir))
    except StaleArtifactError as e:
        # Scripts read music_tracks.json to bind StreamMusic properties; a
        # stale one is actionable, so print the instruction rather than a
        # traceback (same contract as phase_import).
        print(f"[{file_name}] ERROR: {e}")
        return False
    errs = stats['scpt_err'] + stats['info_err'] + stats['qust_err']
    return errs == 0



# ===========================================================================
# Phase 10: PATCH SKYRIM (BODY SLOTS)
# ===========================================================================

def phase_modify_body_meshes(tes5_data: str = None, plugins: list = None,
                             output_dir: str = None, split_gauntlets: bool = False, game=SKYRIM):
    """Write the body-slot patch over `plugins` of `game`, whose Data is `tes5_data`, as the mod folder `game.body_patch`.

    It holds the patch plugin and the split skin meshes that plugin names. `plugins` (the GUI passes the whole load
    order) defaults to the game's masters; one the game cannot load is skipped with a warning. `split_gauntlets`
    also makes their gauntlets a left and a right item.
    See: docs/commentary/asset_convert_armor.md#body-slot-layout
    """
    if not tes5_data:
        print(f"WARNING: {game.label} data path not found - body-slot patch not generated")
        return True
    folders = data_folders(tes5_data, game)
    installed, plugin_paths = plugin_files(folders), []
    for name in read_names(plugins or list(game.masters)):
        if name.lower() in installed:
            plugin_paths.append(installed[name.lower()])
        else:
            print(f"WARNING: {name} not found - skipping")
    if not plugin_paths:
        print("WARNING: none of the selected plugins were found - body-slot patch not generated")
        return True
    out_root = Path(output_dir) if output_dir else DATA_ROOT / "output"
    stage = out_root / f"_{game.body_patch}"
    shutil.rmtree(stage, ignore_errors=True)
    lists = out_root / f"_{game.body_patch} lists"
    ret = subprocess.run(
        python_cmd(SCRIPT_DIR / "tools" / "creature" / "patch_body_slots.py",
                   *names_args(plugin_paths, lists / "plugins.txt"), "-o", stage / f"{BODY_SLOTS_PATCH}.esp",
                   "--data-folders", *names_args([str(folder) for folder in folders], lists / "folders.txt"),
                   "--meshes-root", stage / "meshes", "--language", language(game.profile, game.ini),
                   *(["--split-gauntlets"] if split_gauntlets else [])),
        cwd=str(SCRIPT_DIR), capture_output=True, text=True, **_POPEN_FLAGS)
    shutil.rmtree(lists, ignore_errors=True)
    print(ret.stdout + ret.stderr, end="")
    if ret.returncode == 0:
        write_mod_folder(out_root, game.body_patch, tree_members(stage))
    shutil.rmtree(stage, ignore_errors=True)
    return ret.returncode == 0


# ===========================================================================
# Phase 11: PACK BSA ARCHIVES
# ===========================================================================

def phase_pack(file_name: str, config: dict, output_dir: str = None):
    """Pack converted output assets into Skyrim SE BSA archives, then delete their loose copies; so too the shared
    mods the plugin's stages write to (`pack_companions`).

    Blacklisted textures are left out of the archives, and their loose copies
    are deleted with the rest. `"deleteLooseAfterPack": false` (or `--keep-loose`) keeps every
    loose copy. See: docs/commentary/asset_convert_bsa.md#archive-only-output
    """
    from asset_convert.sources.bsa_pack import pack_bsas

    out_dir = output_dir or str(DATA_ROOT / "output")
    print(f"[{file_name}] Packing BSAs...")
    results = pack_bsas(source_file=file_name, output_dir=out_dir,
                        export_root=str(DATA_ROOT / "export"))
    packed, kept = len(results['packed']), len(results['kept'])
    errors = len(results['errors'])
    print(f"[{file_name}] BSA pack complete: {packed} written, {kept} unchanged, "
          f"{len(results['skipped'])} skipped, {errors} errors")
    if errors == 0 and config.get("deleteLooseAfterPack", True):
        from asset_convert.sources.bsa_pack import delete_packed_loose
        files, freed = delete_packed_loose(file_name, out_dir, str(DATA_ROOT / "export"))
        print(f"[{file_name}] Loose copies of packed files deleted: {files} files, "
              f"{freed / 1_073_741_824:.2f} GB freed")
    return pack_companions(file_name, config, DATA_ROOT / "export", out_dir) and errors == 0


# ===========================================================================
# REMASTERED ITEMS
# ===========================================================================

def phase_remaster(file_name: str, config: dict, output_dir: str = None):
    """Build the plugin's remastered items mod, or remove it when the original models are chosen.

    See: docs/commentary/asset_convert_remaster.md#step
    """
    from asset_convert.remaster.item_models import convert_items

    out_dir = output_dir or str(DATA_ROOT / "output")
    return (convert_items(file_name, config, str(DATA_ROOT / "export"), out_dir)
            and pack_remaster(file_name, config, out_dir))


# ===========================================================================
# Phase 12: PACK ZIP ARCHIVES
# ===========================================================================

def phase_pack_zip(file_name: str, config: dict, output_dir: str = None):
    """Zip the converted plugin (.esm/.esl/.esp), .bsa and loose-only files.

    The zip lands in output_dir/"Finished Mods"/ — with every other installable
    artefact — and is named "<file_name>.zip". `bsa_pack.LOOSE_ONLY_DIRS` are
    kept loose in the archive, at their paths relative to the mod root.
    See: docs/reference/tes_runtime_fragments.md#never-packed
    """
    from asset_convert.sources.bsa_pack import LOOSE_ONLY_DIRS, drop_deleted_plugins

    out_root = Path(output_dir) if output_dir else DATA_ROOT / "output"
    src_root = plugin_out_root(out_root, file_name,
                               str(DATA_ROOT / "export"))
    if not src_root.is_dir():
        print(f"[{file_name}] Source not found: {src_root}, skipping zip pack")
        return False

    def _loose_files():
        """Every file under a directory the BSA never packs, kept loose.

        Matched against the tree's OWN casing, so the arcname keeps the case
        a case-sensitive extractor needs.
        """
        for d in sorted(src_root.iterdir()):
            if d.is_dir() and d.name.lower() in LOOSE_ONLY_DIRS:
                for src in sorted(d.rglob("*")):
                    if src.is_file():
                        yield src

    # ONE mod in, ONE mod out: the folder holds every plugin of an imported
    # mod, so the zip is named for the MOD. Naming it after whichever plugin
    # happened to be the -f argument produced three identical archives under
    # three different names for a three-plugin pack.
    zip_path = finished_dir(out_root) / f"{src_root.name}.zip"
    drop_deleted_plugins(src_root, DATA_ROOT / "export")

    members = [(src.name, src)
               for ext in ("*.esm", "*.esl", "*.esp", "*.bsa")
               for src in sorted(src_root.glob(ext))]
    members += [(str(src.relative_to(src_root)), src)
                for src in _loose_files()]
    if not members:
        zip_path.unlink(missing_ok=True)
        print(f"[{file_name}] No plugin/BSA files found, skipping zip pack")
        return False

    packed = write_mod_zip(zip_path, members)
    print(f"[{file_name}] Zip pack complete -> {zip_path} ({packed} files)")
    return True


# ===========================================================================
# Main
# ===========================================================================

def _make_folders(*folders) -> str:
    """Create the folders a run writes to; why one cannot be made and what to do, or ""."""
    for folder in map(Path, folders):
        try:
            folder.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            in_way = next((p for p in (folder, *folder.parents) if p.is_file()), None)
            if in_way:
                return f"{in_way} is a file, but a folder of that name is needed. Move or rename the file."
            return (f"Can't create the folder {folder} ({exc.strerror}). Check that its drive is connected, "
                    "or choose another output folder in Setup.")
    return ""


def _run_pipeline():
    """Parse the command line, then run each selected step over every plugin."""
    args = build_parser().parse_args()
    set_navmesh_pins_dir(args.navmesh_pins)
    config = load_config(args.config)
    apply_config_overrides(args, config)
    tes4_data, tes5_data = get_paths(config)
    tes4_data = args.data_dir or tes4_data
    source_registry.select_directory(tes4_data)
    output_dir = args.output_dir or str(configured_output(config.get("outputDir")))
    export_dir = str(DATA_ROOT / "export")
    blocked = _make_folders(export_dir, output_dir)
    if blocked:
        print(f"ERROR: {blocked}")
        return 1

    refusal = (register_patch_source(export_dir, args.build_morrowind_patch)
               if args.build_morrowind_patch else '')
    if refusal:
        print(f"ERROR: {refusal}")
        return 1
    if args.list_mods:
        return _list_sources(export_dir)
    if args.import_mod or args.remove_mod:
        return _mod_commands(args, export_dir, tes4_data)

    _print_run_banner(tes4_data, tes5_data, output_dir)
    order = _plugins_to_convert(args, config, tes4_data, export_dir)
    if not order and not args.modify_body_meshes:
        print("No files to process.")
        return 0
    _announce(order, export_dir)
    run = SimpleNamespace(args=args, config=config, tes4_data=tes4_data,
                          tes5_data=tes5_data, export_dir=export_dir,
                          output_dir=output_dir)
    return _run_selected(order, run)


def _run_selected(order, run) -> int:
    """Run this process's work and return its exit code: a step child's one step, else every selected step.

    See: docs/commentary/performance.md#import-in-a-child
    """
    child = child_step()
    if child:
        return 0 if _run_phase(_phase_runners(run)[child[0]], child[1],
                               run.export_dir if child[0] in SOURCE_STEPS else None) else 1
    steps = selected_steps(run.args)
    missing = _refused(run.args, steps)
    if missing is not None:
        return missing
    step_ok, success = _run_steps(steps, order, run)
    return _report(step_ok, success)


def _refused(args, steps) -> int | None:
    """The exit code refusing this run, or None: `--only` on a step that
    cannot narrow, then whatever `_preflight` finds missing."""
    unscoped = unscoped_steps(args, steps)
    if unscoped:
        print(f"ERROR: --only scopes only {', '.join(sorted(SCOPED_STEPS))}; "
              f"these steps would rebuild everything: {', '.join(unscoped)}")
        return 2
    return _preflight(steps)


def _announce(order, export_dir) -> None:
    """Pin each plugin's home Data folder, then name the plugins and where each is read from.

    See: docs/commentary/asset_convert_mod_ingest.md#same-named-plugins
    """
    for fn in order:
        source_registry.claim_home(export_dir, fn)
    source_registry.select_shared_directory(export_dir, order)
    if _owned_by_a_parent_run():
        return
    print(f"  Files: {', '.join(order) if order else '(none needed)'}")
    for fn in order:
        here = source_registry.directory_for(export_dir, fn)
        if here:
            print(f"    {fn}: {here} -> export/"
                  f"{source_registry.asset_root_name(export_dir, fn)}")
    print()


def _preflight(steps):
    """RC_MISSING_DEP after reporting the first step whose tool is missing, else None.

    Every step is checked before any runs: a missing tool does not fail loudly
    on its own (Sounds without ffmpeg ships a mute plugin).
    """
    warning = preflight.python_version_warning()
    if warning:
        print(preflight.format_python_warning(warning))
    failed = preflight.check_phases(steps)
    if failed is None:
        return None
    phase, missing = failed
    print(preflight.format_report(phase, missing, steps[steps.index(phase) + 1:]))
    return preflight.RC_MISSING_DEP


def _phase_runners(run) -> dict:
    """step -> callable(plugin) -> ok, bound to this run's paths and options."""
    a, cfg, out = run.args, run.config, run.output_dir
    return {
        'export': lambda fn: phase_export(fn, run.tes4_data, run.export_dir, cfg),
        'meshes': lambda fn: phase_assets(
            fn, cfg, output_dir=out, mesh_subdirs=a.mesh_subdirs,
            two_sided=a.two_sided_collision, parallax=a.parallax,
            textures_only=a.textures_only, skip_hair=a.skip_hair),
        'speedtrees': lambda fn: phase_speedtrees(fn, cfg, output_dir=out),
        'creatures': lambda fn: phase_creatures(fn, run.tes5_data, cfg,
                                                output_dir=out,
                                                only=run.args.only),
        'import': lambda fn: phase_import(fn, run.tes4_data, run.tes5_data,
                                          run.export_dir, cfg, output_dir=out),
        'sounds': lambda fn: phase_sounds(fn, cfg, output_dir=out,
                                          tes4_data=run.tes4_data),
        'scripts': lambda fn: (phase_scripts(fn, cfg, output_dir=out)
                               and phase_compile(fn, cfg, output_dir=out)),
        'lod': lambda _fn: _create_lod(out),
        'skyrim_patch': lambda _fn: phase_modify_body_meshes(
            run.tes5_data if a.patch_game == SKYRIM.key else enderal_data(cfg), plugins=a.patch_plugins,
            output_dir=out, split_gauntlets=cfg.get(gauntlet_option.SKYRIM_KEY) is True,
            game=by_key(a.patch_game)),
        'pack_bsa': lambda fn: phase_pack(fn, cfg, output_dir=out),
        'remaster': lambda fn: phase_remaster(fn, cfg, output_dir=out),
        'pack_zip': lambda fn: phase_pack_zip(fn, cfg, output_dir=out),
    }


def _phase_targets(scope, order, asset_only) -> list:
    """The plugins one step runs over; a global step runs once under the shared key."""
    if scope == 'global':
        return [_version.GLOBAL_PLUGIN_KEY]
    if scope == 'plugin':
        return [fn for fn in order if fn not in asset_only]
    return list(order)


def _work(steps, order, run) -> dict:
    """What this run will do, as the heavy-job queue compares it (`heavy_lock.covers`).

    See: docs/commentary/performance.md#one-heavy-job-at-a-time
    """
    a = run.args
    masters = binary_master_chain(order, lambda name: resolve_plugin_path(
        name, run.tes4_data, run.export_dir))
    return {'plugins': list(order), 'steps': list(steps), 'masters': masters,
            'scope': {'only': a.only, 'mesh_subdirs': a.mesh_subdirs},
            'same': [run.output_dir, run.tes4_data, a.config, a.textures_only,
                     a.parallax, a.skip_hair, a.two_sided_collision,
                     a.patch_plugins, a.patch_game, a.item_models, a.remaster_dir, a.remaster_groups]}


def _forget_summaries(order, run) -> None:
    """Drop the Install list's saved file summary of each folder the run changes: every plugin's own, and the
    shared Morroblivion Hybrid Assets mod when a hybrid plugin runs."""
    out_root = Path(run.output_dir) if run.output_dir else DATA_ROOT / "output"
    for fn in order:
        forget_summary(plugin_out_root(out_root, fn, run.export_dir))
    if any(hybrid_assets.is_hybrid(record_dir(run.export_dir, fn)) for fn in order):
        forget_summary(out_root / hybrid_assets.MOD_NAME)


def _run_steps(steps, order, run) -> tuple:
    """Run each step over its plugins: ({record key: {plugin: ok}}, all succeeded),
    once any other heavy job on the machine has finished.

    A filtered mesh run converts only some subfolders, so it never certifies
    the Meshes step as rebuilt at this version.
    """
    _forget_summaries(order, run)
    hold_heavy_lock(" ".join(["convert.py"] + sys.argv[1:]),
                    _work(steps, order, run))
    _forget_summaries(order, run)
    asset_only = {fn for fn in order if is_asset_only(fn, run.export_dir)}
    if asset_only:
        print(f"  Asset-only (no plugin): {', '.join(sorted(asset_only))}")
        print("    -> skipping Export/Import/Scripts/Creatures for these")
        print()
    _write_straight(steps, order, asset_only, run)
    runners = _phase_runners(run)
    step_ok, success = {}, True
    for step in steps:
        title, key, scope = PHASE_INFO[step]
        targets = _phase_targets(scope, order, asset_only)
        if step == 'remaster':
            targets = [fn for fn in targets if remaster_install.has_work(fn, run.config, run.output_dir)]
        if key in _version.GROUP_STEPS:
            targets = _version.first_of_each_mod(targets)
        if not targets:
            continue
        print("=" * 54 + f"\n  {title}\n" + "=" * 54)
        for fn in targets:
            ok = (run_in_child(step, fn) if step in CHILD_STEPS else
                  _run_phase(runners[step], fn, run.export_dir if step in SOURCE_STEPS else None))
            if ok and step == 'import':
                ok = _run_phase(lambda name: phase_faces(name, run.export_dir, run.output_dir), fn, run.export_dir)
            success = success and ok
            if not (step == 'meshes' and run.args.mesh_subdirs):
                step_ok.setdefault(key, {})[fn] = ok
                _record_version(key, fn, ok, run.tes4_data)
        print()
    return step_ok, success


def _write_straight(steps, order, asset_only, run) -> None:
    """Name each plugin's output folder in `output_files.PENDING_ENV` when this run ends by packing and
    deleting the loose copies, so its stages write archived files straight for the pack.

    See: docs/commentary/asset_convert_bsa.md#straight-to-archive
    """
    if 'pack_bsa' not in steps or not run.config.get("deleteLooseAfterPack", True):
        os.environ.pop(output_files.PENDING_ENV, None)
        return
    out_root = Path(run.output_dir) if run.output_dir else DATA_ROOT / "output"
    roots = [str(plugin_out_root(out_root, fn, run.export_dir)) for fn in order if fn not in asset_only]
    os.environ[output_files.PENDING_ENV] = os.pathsep.join(roots)


#: Steps that read a plugin's source assets, so its view is built before they start workers.
SOURCE_STEPS = frozenset({'meshes', 'speedtrees', 'creatures', 'import', 'sounds'})


def _run_phase(runner, fn, export_dir=None) -> bool:
    """Run one step for one plugin; an exception fails that step, printed, instead of ending the run.

    With `export_dir`, the plugin's source view is built first, here, so the
    step's worker processes take it instead of each building it.
    See: docs/plans/source_view.md#source-files
    """
    output_files.forget()
    try:
        if export_dir:
            source_view.view_for(export_dir, fn)
        return bool(runner(fn))
    except Exception:
        traceback.print_exc()
        return False


def _create_lod(output_dir) -> bool:
    """Bake LOD ONCE for the whole load order into AutoConvertLOD, never per plugin.

    Tiles sit on a fixed grid keyed by worldspace and coordinate, so `-f`
    cannot narrow the bake to one plugin.
    """
    cmd = python_cmd(SCRIPT_DIR / "tools" / "release" / "create_lod.py")
    if output_dir:
        cmd += ["--output-dir", str(output_dir)]
    return subprocess.call(cmd, **_POPEN_FLAGS) == 0


def _record_version(step_key, fn, ok, tes4_data) -> None:
    """Stamp the version on a step the moment it completes; bookkeeping never fails a run."""
    if not ok:
        return
    try:
        _version.record_step_run(step_key, fn, data_path=tes4_data)
    except Exception as exc:
        print(f"Note: could not record conversion state ({exc}).")


def _report(step_ok, success) -> int:
    """Print the verdict, restating each failed step beside it; the exit code."""
    if success:
        if not _owned_by_a_parent_run():
            print("Pipeline complete.")
        return 0
    failed = [(step_key, fn)
              for step_key, per_file in step_ok.items()
              for fn, ok in per_file.items() if not ok]
    print()
    print("-" * 54)
    if failed:
        print(f"  ERROR SUMMARY ({len(failed)} failed step"
              f"{'' if len(failed) == 1 else 's'}):")
        for step_key, fn in failed:
            where = "all plugins" if fn == _version.GLOBAL_PLUGIN_KEY else fn
            print(f"    - {step_key}: FAILED for {where}")
    else:
        print("  ERROR SUMMARY: a stage reported failure; see the stage "
              "output above for details.")
    print("-" * 54)
    print("Pipeline completed with errors.")
    return 1


def _owned_by_a_parent_run() -> bool:
    """Whether a run owner (the GUI) launched us as one step of its run."""
    return bool(os.environ.get(run_log.RUN_LOG_ENV_VAR))


def _print_run_banner(tes4_data, tes5_data, output_dir) -> None:
    """Print the run's identity and settings.

    A GUI run is one process per step, so the settings -- which cannot change
    between steps -- print only for the process that owns the whole run.
    """
    if _owned_by_a_parent_run():
        return
    print("=" * 54)
    print("  TES4 -> TES5 Conversion Pipeline")
    print("=" * 54)
    print(f"  Oblivion data : {tes4_data or '(not found)'}")
    print(f"  Skyrim SE data: {tes5_data or '(not found)'}")
    print(f"  Output dir    : {output_dir}")
    print(f"  {describe_limit()}")
    print()


def main():
    """Own the run log for a standalone CLI run, then run the pipeline.

    Only a run's OWNER opens a log.  When the GUI launched us it has already
    opened one for the whole run (several convert.py invocations, one per step)
    and set TESCONV_RUN_LOG, so `start_cli_run` returns None here and we
    neither prune nor write -- otherwise a 7-step run would leave seven logs
    holding one step each.  The heavy lock's supervised child likewise leaves
    the log to the holder, which prints its output.
    """
    try:
        config = load_config(_config_path_from_argv())
    except Exception:
        config = {}
    header = {
        "Version": _version_string(),
        "Command": " ".join(["convert.py"] + sys.argv[1:]),
    }
    log = (None if _is_informational_argv() or os.environ.get(SUPERVISED_ENV_VAR)
           else run_log.start_cli_run(DATA_ROOT / "logs", config, header))
    code = 1
    try:
        code = _run_pipeline()
        return code
    except BridgeUnavailable as exc:
        print(f"\nERROR: {exc}\nPipeline stopped.")
        return code
    except SystemExit as exc:
        # argparse exits this way for --help and for a bad flag.  Record the
        # REAL status rather than the "unset" 1, which read as a failed run.
        code = exc.code if isinstance(exc.code, int) else 0
        raise
    finally:
        run_log.finish_cli_run(log, f"EXIT: {code}")


#: Flags that print and exit; logging one would evict a real run's log.
_INFORMATIONAL_FLAGS = {"-h", "--help", "--list-mods"}


def _is_informational_argv() -> bool:
    """Whether argv only asks for information, so no run log is opened."""
    return any(a in _INFORMATIONAL_FLAGS for a in sys.argv[1:])


def _config_path_from_argv() -> str | None:
    """Read --config out of argv before argparse runs.

    The run log is opened BEFORE _run_pipeline so the header, and any failure
    inside argument parsing, are captured -- but the config that carries
    `logRunsKept` is only located by --config. Scanning argv is the cheapest
    way to honour it without splitting the parser in two.
    """
    argv = sys.argv[1:]
    for i, arg in enumerate(argv):
        if arg == "--config" and i + 1 < len(argv):
            return argv[i + 1]
        if arg.startswith("--config="):
            return arg.split("=", 1)[1]
    return None


def _version_string() -> str:
    try:
        import version as _v
        return _v.current_version()
    except Exception:
        return ""
