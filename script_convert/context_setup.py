"""Per-plugin setup for script conversion: output directory, caches and plans.

The phases `pipeline.build_script_context` runs before it hands work to the
converter pool.  Each is a pure function of the export/output directories or
of the parsed record tables, so a subset rebuild and the full stage share them.

See: docs/commentary/script_convert.md#script-output-dir
"""

import os
import shutil

from asset_convert.collision.collision_extract import bounds_cache_is_current
from asset_convert.sources import output_files
from core.plugin_masters import master_chain, master_dir, masters_from_export_header
from output_layout import assets_for
from script_convert.cross_ref import CrossRefGraph
from script_convert.static_scripts import STATIC_DIR, static_script_files
from script_convert.ownership import drop_owners, read_owned, sibling_owned
from tes5_import.base.mesh_bounds import load_mesh_bounds
from tes5_import.base.text_reader import parse_export_file
from tes5_import.dialogue.converter import service_menu_kind

#: The export subfolder of Papyrus sources an exporter wrote ready-made (Redguard's), shipped as written.
EXPORT_PAPYRUS = 'papyrus'


def prepare_output_dir(output_dir: str, owner: str, departed=()) -> set:
    """Clear `owner`'s previous scripts; returns the names other plugins here own.

    A folder no other plugin shares is wiped whole, .psc tree and sibling .pex.
    In a shared one only the files on `owner`'s own list go, plus those only
    a `departed` owner claimed. Archived copies are marked for the next pack
    to drop (`output_files.discard_archived`).
    See: docs/commentary/script_convert.md#wipe-output-dir
    """
    orphaned = drop_owners(output_dir, departed)
    shared = sibling_owned(output_dir, owner)
    pex_dir = os.path.dirname(output_dir)
    if not shared:
        if os.path.isdir(output_dir):
            shutil.rmtree(output_dir, onexc=_keep_held_dir)
        stale = {n[:-4] for n in output_files.files_under(pex_dir, '.pex') if '\\' not in n}
        stale |= {n[:-4] for n in output_files.files_under(output_dir, '.psc')}
    else:
        stale = (read_owned(output_dir, owner) | orphaned) - shared
    for name in stale:
        _remove_quietly(os.path.join(output_dir, name + '.psc'))
        _remove_quietly(os.path.join(pex_dir, name + '.pex'))
    output_files.discard_archived([os.path.join(folder, name + ext) for name in stale
                                   for folder, ext in ((output_dir, '.psc'), (pex_dir, '.pex'))])
    os.makedirs(output_dir, exist_ok=True)
    return shared


def _keep_held_dir(func, path: str, exc: BaseException) -> None:
    """rmtree hook: keep an emptied dir another process holds; else raise.

    See: docs/commentary/script_convert.md#wipe-output-dir
    """
    if func is not os.rmdir or not isinstance(exc, PermissionError):
        raise exc


def _remove_quietly(path: str) -> None:
    """Remove a file, tolerating one that vanished or is locked."""
    try:
        os.remove(path)
    except OSError:
        pass


def load_bounds_cache(export_dir: str) -> str:
    """Load the mesh-bounds cache and return its path, warning when stale.

    See: docs/commentary/script_convert.md#bounds-cache-schema
    """
    cache = str(assets_for(export_dir) / 'mesh_bounds_cache.json')
    if not bounds_cache_is_current(cache):
        print("  WARNING: mesh bounds cache is missing or predates the current "
              "schema.\n"
              "           Breakaway/trap havok releases will NOT be emitted "
              "(planks and traps\n"
              "           will hang instead of falling).  Run the import or "
              "meshes step to\n"
              f"           rebuild it: {cache}")
    load_mesh_bounds(cache, quiet=True)
    return cache


def deploy_static_scripts(export_dir: str, output_dir: str,
                          shared: frozenset = frozenset()) -> list:
    """Copy the static scripts for a masterless plugin; purge them for a dependent.

    Returns the script names copied. A copy another plugin in this folder owns
    (`shared`) is never purged.
    See: docs/commentary/script_convert.md#static-scripts-ownership
    """
    names = static_script_files()
    if not masters_from_export_header(export_dir):
        for name in names:
            shutil.copy2(os.path.join(STATIC_DIR, name),
                         os.path.join(output_dir, name))
        return [name[:-4] for name in names]
    print('  Static scripts: skipped (owned by this plugin\'s master)')
    for name in (n for n in names if n[:-4] not in shared):
        for stale in (os.path.join(output_dir, name),
                      os.path.join(os.path.dirname(output_dir),
                                   name[:-4] + '.pex')):
            if os.path.isfile(stale):
                os.remove(stale)
                print(f'    removed stale master-owned copy: {stale}')
    return []


def deploy_export_papyrus(export_dir: str, output_dir: str) -> list:
    """Copy the Papyrus sources an export wrote ready-made (its `papyrus` folder); the script names copied.

    See: docs/commentary/script_convert.md#export-papyrus
    """
    folder = os.path.join(export_dir, EXPORT_PAPYRUS)
    names = sorted(n for n in os.listdir(folder) if n.lower().endswith('.psc')) if os.path.isdir(folder) else []
    for script in names:
        shutil.copy2(os.path.join(folder, script), os.path.join(output_dir, script))
    if names:
        print(f'  Ready-made Papyrus from the export: {len(names)} scripts')
    return [script[:-4] for script in names]


def build_xref(export_dir: str) -> CrossRefGraph:
    """The cross-reference graph, with the cross-script ref-as-int analysis."""
    print('  Building cross-reference graph...')
    xref = CrossRefGraph()
    xref.load_from_export(export_dir)
    print(f'    {len(xref.formid_to_edid)} FormID->EditorID mappings')
    print(f'    {len(xref.script_formid_to_edid)} scripts, '
          f'{len(xref.quest_edids)} quests')
    scpt_path = os.path.join(export_dir, 'SCPT.txt')
    if os.path.exists(scpt_path):
        xref.build_script_indexes(scpt_path)
        if xref.ref_as_int:
            print(f'    {len(xref.ref_as_int)} ref variables detected as '
                  f'integer-only (cross-script)')
    return xref


def load_records(export_dir: str, sigs: tuple) -> dict:
    """signature -> parsed records; a missing export file is an empty list."""
    out = {}
    for sig in sigs:
        path = os.path.join(export_dir, f'{sig}.txt')
        out[sig] = parse_export_file(path) if os.path.exists(path) else []
    return out


def load_chain_records(export_dir: str, sig: str) -> list:
    """The `sig` records of `export_dir`'s masters, deepest first, then its own."""
    dirs = [master_dir(export_dir, name) for name in master_chain(export_dir)] + [export_dir]
    out = []
    for d in dirs:
        path = os.path.join(d, f'{sig}.txt')
        if os.path.isfile(path):
            out.extend(parse_export_file(path))
    return out


def service_menu_topics(by_type: dict) -> dict:
    """DIAL FormID -> service menu name, for the service-typed menu topics."""
    return {rec.get('FormID', ''): service_menu_kind(rec)
            for rec in by_type.get('DIAL', []) if service_menu_kind(rec)}


def topic_reveals(by_type: dict, unlock_plan: dict) -> dict:
    """DIAL EditorID and unlock global (both lower) -> (unlock global or '',
    display name), so a script `AddTopic X` and a reveal fragment open the same
    gate and name the same topic.

    See: docs/commentary/morrowind_runtime.md#tes4-addtopic-teaches-tes3-topics
    """
    out = {}
    for d in by_type.get('DIAL', []):
        edid = (d.get('EditorID') or '').lower()
        fid = d.get('FormID', '')
        if not edid or not fid:
            continue
        gate = unlock_plan['gated'].get(int(fid, 16) & 0xFFFFFF, '')
        out[edid] = (gate, (d.get('FULL') or '').strip())
        if gate:
            out[gate.lower()] = out[edid]
    return out


def add_topic_call(reveals: dict, key: str) -> str:
    """`TES4Polyfill.AddTopic(gate, "name")` for a topic EditorID or unlock
    global in `topic_reveals`; '' when it has neither a gate nor a name.

    See: docs/commentary/morrowind_runtime.md#tes4-addtopic-teaches-tes3-topics
    """
    gate, name = reveals.get(key.lower(), ('', ''))
    if not gate and not name:
        return ''
    text = name.replace('\\', '\\\\').replace('"', '\\"')
    return f'TES4Polyfill.AddTopic({gate or "None"}, "{text}")'


def quest_edids_by_fid(by_type: dict) -> dict:
    """QUST low-24 FormID -> EditorID."""
    return {int(r['FormID'], 16) & 0xFFFFFF: (r.get('EditorID') or '')
            for r in by_type.get('QUST', []) if r.get('FormID')}
