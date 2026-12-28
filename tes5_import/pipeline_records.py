"""Phases 1-4: convert every record and build the group hierarchy.

Split out of `import_main` (see pipeline.py).  Nothing here calls back into
the driver: `run_record_phases` is the only entry point, and it reads and
fills the `ImportState` the driver passes in.

🛑 Phase 1 is a SERIAL loop on purpose.  A thread pool made converters
that emit companion records (ARMA, aimed-MGEF clones) add them in completion
order, so record order shuffled between runs and the ESM stopped being
byte-reproducible.

See: docs/reference/tes5_import_architecture.md#4-invariants
"""

"""
TES5 Import Orchestrator — Reads TES4 exports and writes TES5 ESM/ESP files.

Handles:
- Reading per-type export files from a directory
- Converting each record using tes5_import converters
- Building proper group hierarchies (CELL/WRLD/DIAL)
- FormID remapping (load order adjustment)
- Writing the final binary file

Usage:
    python -m tes5_import export/Oblivion.esm -o output/Oblivion.esm

Navmesh gathering, scheduling and caching live in `navmesh/pool.py`, which the
cache tag hashes directly -- so any edit there republishes the shared navmesh
cache.  See `tools/navmesh/navmesh_cache_hook.py --check`.
"""

import json
import os
import struct
import sys
import time
from collections import defaultdict
from core.spawn_guard import init_once_pool

from .registry import IMPORT_DISPATCH, TYPE_MAP
from .overrides.fragment_edits import merged_quest
from .overrides.nested import (build_nested_overrides)
from .dialogue.quest import compute_quest_priorities, convert_QUST, package_host
from .dialogue.player_voice import write_player_voice_sidecar
from .dialogue.quest_markers import write_marker_sidecar
from .packages.converter import convert_PACK_records, forces_greet, latches_when_done
from .record_types.items import is_engine_form
from .packages.done_latch import create_latch, latch_condition, latch_vmad, rest_vmad, rests_after_greeting
from .packages.hosts import armed_gate, create_armed_faction, write_forced_lists
from core.plugin_masters import is_tes3_export
from .actors.disposition import disposition_faction
from .dialogue.morrowind_sidecar import write_morrowind_sidecar
from .actors.attribute_tables import (write_attribute_tables, write_chargen_table,
                                      write_skill_table, write_stats_table)
from .record_types.bodypart_falloutnv import write_falloutnv_sidecars
from .record_types.destruction import with_destruction
from .record_types.equipment_falloutnv import register_biped_addons
from .record_types.texture_swaps_falloutnv import load_swap_meshes, with_texture_swaps
from .record_types.navm_falloutnv import join_authored_navmeshes
from .record_types.world_falloutnv import is_fallout_source
from .record_types.sound import convert_SOUN, note_attack_loops
from .record_types.npc_markers_morrowind import flush_npc_markers
from .record_types.vendor_chests import flush_vendor_chests
from .record_types.thrown_morrowind import write_thrown_sidecar
from .base.owned_records import (
    WELL_KNOWN_PROPERTIES,
)
from .navmesh.navi import NAVI_SINGLETON_FID, build_navi_record
from .navmesh import geom_cache, pool as navm_pool
from .navmesh.phase import build_navmeshes
from .actors.interior_water import InteriorWater
from .actors.lava_placement import LavaPlanner
from .record_types.region import record_default_water
from asset_convert.sources.skyrim_assets import find_skyrim_data
from .base.locations import build_marker_locations
from .base.master_export import values_of
from .base.obstacles import LEADS_NOWHERE
from .record_types.world import (
    convert_ACHR,
    convert_CELL,
    convert_LAND,
    convert_LTEX,
    convert_REFR,
    convert_WRLD,
    restamp_wrld_mnam,
    set_cell_locations,
    set_teleport_grid,
    set_world_land_extents,
    set_door_navmesh_links,
)
from .base.text_reader import (
    get_float,
    get_formid,
    get_formid_index_offset,
    get_int,
    get_str,
    get_injected_formids,
)
from .base.writer import PluginWriter, pack_group

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from output_layout import asset_cache_chain, assets_for, root_ledger_file
from asset_convert.game_paths import borrowed_roots
from core.plugin_masters import master_dirs
from .record_types import weather_effect
from .record_types.enchanted_items import write_enchanted_sidecar
from .record_types.spellmaking import write_spellmaking_sidecar
from .record_types.weapon_condition import source_game, write_condition_sidecar
from .record_types.land import write_land_sidecar
from .packages.own_copies import own_copy_records
from .packages.continue_in_combat_falloutnv import combat_copy_records




#: Below this many LAND records a process pool costs more than it saves.
_LAND_PARALLEL_MIN = 64

_LAND_CHUNK = 24

WORLD_EXTENT_CACHE = 'world_extents.json'

def _emit_override(st, ov, rec: dict) -> None:
    """Write an override's record and the master outfit it changes; queue its renamed copies."""
    for record_bytes in (ov.record_bytes, st.ctx.build_outfit_companion(rec)):
        if record_bytes:
            st.writer.add_record(record_bytes[:4].decode('ascii', 'replace'),
                                 record_bytes)
            st.converted += 1
    for copy in st.ctx.renamed_copies(rec):
        st.writer.adoption.queue_copy(copy)


#: Record types a later phase converts on its own.
_SEPARATE_TYPES = frozenset({'CELL', 'WRLD', 'DIAL', 'INFO', 'REFR', 'ACHR', 'ACRE', 'LAND',
                             'LTEX', 'SOUN', 'PGRD', 'QUST'})

#: Record types whose converter takes the plugin writer.
_WRITER_TYPES = frozenset({'ARMO', 'CLOT', 'WEAP', 'AMMO', 'NPC_', 'CREA', 'BOOK',
                           'ENCH', 'SPEL', 'SGST', 'ALCH', 'INGR', 'HAIR', 'PROJ', 'IPCT',
                           'IPDS', 'EXPL', 'ADDN', 'MISC', 'MUSC', 'NOTE', 'LVSP'})


def _record_climates(st) -> None:
    """Note every sunless climate, the masters' first, before any record converts."""
    from .record_types.weather import record_sunless_climate, reset_sunless_climates
    reset_sunless_climates()
    for mrec in values_of(getattr(st.ctx, 'master_export', None), 'CLMT'):
        record_sunless_climate(mrec)
    for rec in st.by_type.get('CLMT', []):
        record_sunless_climate(rec)


def _stage_runtime_sidecars(st, export_dir: str) -> None:
    """The runtime DLLs' sidecars: FO3/FNV limbs and guns, Morrowind's tables and thrown weapons,
    a TES4 source's character-sheet tables, and the chargen menus' table."""
    write_falloutnv_sidecars(st.by_type, st.writer, st.output_path, export_dir)
    staged = int(bool(write_thrown_sidecar(st.by_type.get('WEAP', []), os.path.dirname(st.output_path),
                                           os.path.basename(st.output_path), st.writer)))
    staged += write_morrowind_sidecar(
        export_dir, st.output_path, os.path.basename(st.output_path),
        writer=st.writer,
        master_index=getattr(st.ctx, 'master_index', None) if st.ctx else None)
    tes3 = is_tes3_export(export_dir)
    staged += write_marker_sidecar(st.output_path, st.writer.masters)
    staged += write_player_voice_sidecar(export_dir, st.output_path)
    staged += write_condition_sidecar(st.by_type, st.writer, st.output_path, tes3, is_fallout_source(),
                                      getattr(st.ctx, 'master_export', None))
    gmsts = values_of(getattr(st.ctx, 'master_export', None), 'GMST') + st.by_type.get('GMST', [])
    staged += write_land_sidecar(st.by_type, st.output_path, export_dir, st.writer.masters,
                                 source_game(st.by_type, tes3, is_fallout_source(), gmsts)[0])
    staged += write_enchanted_sidecar(st.by_type, st.writer, st.output_path, getattr(st.ctx, 'master_export', None))
    staged += write_spellmaking_sidecar(st.by_type.get('MGEF', []), st.writer, st.output_path, tes3,
                                        is_fallout_source())
    if not tes3 and not is_fallout_source():
        staged += write_attribute_tables(st.by_type, st.writer, st.output_path,
                                         persuasion=bool(disposition_faction()))
    if tes3 or is_fallout_source():
        staged += write_skill_table(st.by_type, st.writer, st.output_path, is_fallout_source(),
                                    getattr(st.ctx, 'master_export', None), export_dir)
    if not is_fallout_source():
        staged += write_chargen_table(st.chargen_plan, st.writer, st.output_path, export_dir)
        staged += write_stats_table(st.by_type, st.writer, st.output_path, export_dir)
    if staged:
        print(f'  Staged {staged} runtime sidecar file(s)')


def _phase1_simple_records(st, export_dir: str, phase_done, skip_types) -> None:
    """Phase 1: convert every flat top-level record type.

    Serial on purpose, and an override reuses the master's bytes.
    See: docs/commentary/tes5_import_pipeline.md#phase-1-is-serial-on-purpose"""
    print("\nConverting records...")
    st.t2 = time.time()
    simple_types = {sig for sig in st.by_type if sig not in st.all_skip
                    and sig not in _SEPARATE_TYPES and sig in IMPORT_DISPATCH}
    st.converted = 0
    st.errors = 0

    work_items = [(sig, TYPE_MAP.get(sig, sig), rec)
                  for sig in sorted(simple_types)
                  for rec in st.by_type[sig]]
    _record_climates(st)
    register_biped_addons(st.by_type, getattr(st.ctx, 'master_export', None))
    load_swap_meshes(st.output_root or os.path.dirname(st.plugin_out_dir))
    record_default_water(st.by_type, getattr(st.ctx, 'master_export', None), st.writer,
                         find_skyrim_data())

    for sig, target_sig, rec in work_items:
        converter = IMPORT_DISPATCH[sig]
        try:
            src_fid = (rec.get('FormID') or '').upper()

            ov = st.ctx.build(rec, sig) if st.ctx else None
            if ov is not None and ov.status != 'reconvert':
                _emit_override(st, ov, rec)
                continue

            with st.writer.converting(src_fid, get_formid(rec, 'FormID')):
                if sig in _WRITER_TYPES:
                    record_bytes = converter(rec, writer=st.writer)
                else:
                    record_bytes = converter(rec)
            if not record_bytes:
                continue
            record_bytes = with_destruction(rec, with_texture_swaps(rec, record_bytes))
            st.writer.add_record(record_bytes[:4].decode('ascii', 'replace'),
                              record_bytes)
            st.converted += 1
        except Exception as e:
            edid = get_str(rec, 'EditorID', '?')
            print(f"  ERROR converting {sig} '{edid}': {e}")
            st.errors += 1
    phase_done(f'simple records ({len(work_items)})')


def _convert_ltex(st, export_dir: str, phase_done, skip_types) -> None:
    """Phase 2: LTEX, creating a TXST companion for each."""
    ltex_records = st.by_type.get('LTEX', [])
    if ltex_records:
        print(f"  Converting {len(ltex_records)} LTEX records (with TXST creation)...")
        for rec in ltex_records:
            try:
                ov = st.ctx.build(rec, 'LTEX') if st.ctx else None
                if ov is not None:
                    if ov.record_bytes:
                        st.writer.add_record('LTEX', ov.record_bytes)
                        st.converted += 1
                    continue
                ltex_bytes, txst_bytes, txst_fid = convert_LTEX(rec, st.writer)
                st.writer.add_record('LTEX', ltex_bytes)
                if txst_bytes:
                    st.writer.add_record('TXST', txst_bytes)
                st.converted += 1
            except Exception as e:
                print(f"  ERROR converting LTEX '{get_str(rec, 'EditorID', '?')}': {e}")
                st.errors += 1


def _convert_wthr(st, export_dir: str) -> None:
    """WTHR, creating its IMGS and its precipitation's visual effect."""
    from .record_types.weather import convert_WTHR
    from .record_types.weather_template import templated_weather
    wthr_records = st.by_type.get('WTHR', [])
    if not wthr_records:
        return
    weather_effect.begin([assets_for(d) / 'meshes' for d in [export_dir] + master_dirs(export_dir)]
                         + borrowed_roots('meshes'))
    print(f"  Converting {len(wthr_records)} WTHR records (with IMGS creation)...")
    for rec in wthr_records:
        try:
            ov = st.ctx.build(rec, 'WTHR') if st.ctx else None
            if ov is not None:
                if ov.record_bytes:
                    st.writer.add_record('WTHR', ov.record_bytes)
                    st.converted += 1
                continue
            wthr_bytes, imgs_list = ((templated_weather(rec), []) if get_str(rec, 'Template')
                                     else convert_WTHR(rec, st.writer))
            for imgs_bytes in imgs_list:
                st.writer.add_record('IMGS', imgs_bytes)
            st.writer.add_record('WTHR', wthr_bytes)
            st.converted += 1
        except Exception as e:
            print(f"  ERROR converting WTHR '{get_str(rec, 'EditorID', '?')}': {e}")
            st.errors += 1


def _record_master_sndr(st, rec):
    """Map an overridden SOUN to the MASTER's SNDR companion."""
    from .record_types.sound import record_sndr_for_soun
    try:
        for fid in st.ctx.master_manifest.companions(
                (rec.get('FormID') or '').upper()):
            if st.ctx.master_index.record(fid)[:4] == b'SNDR':
                record_sndr_for_soun(get_formid(rec, 'FormID'), fid)
                return
    except Exception:
        pass


def _convert_soun(st, export_dir: str, phase_done, skip_types) -> None:
    """Phase 3: SOUN, creating an SNDR descriptor for each."""
    soun_records = st.by_type.get('SOUN', [])
    note_attack_loops(st.by_type.get('WEAP', []))
    if soun_records:
        print(f"  Converting {len(soun_records)} SOUN records (with SNDR creation)...")
        for rec in soun_records:
            try:
                ov = st.ctx.build(rec, 'SOUN') if st.ctx else None
                if ov is not None:
                    if ov.record_bytes:
                        st.writer.add_record('SOUN', ov.record_bytes)
                        st.converted += 1
                        sndr_ov = st.ctx.build_soun_companion(rec, st.writer)
                        if sndr_ov:
                            st.writer.add_record('SNDR', sndr_ov)
                        _record_master_sndr(st, rec)
                    continue
                soun_bytes, sndr_bytes, sndr_fid = convert_SOUN(rec, st.writer)
                st.writer.add_record('SOUN', soun_bytes)
                if sndr_bytes:
                    st.writer.add_record('SNDR', sndr_bytes)
                st.converted += 1
            except Exception as e:
                print(f"  ERROR converting SOUN '{get_str(rec, 'EditorID', '?')}': {e}")
                st.errors += 1

    compute_quest_priorities(st.by_type)
    st.sge_quest_fids = set()


def _convert_qust(st, export_dir: str, phase_done, skip_types) -> None:
    """Phase 3b: QUST."""
    qust_records = st.by_type.get('QUST', [])
    if qust_records and 'QUST' not in st.all_skip:
        print(f"  Converting {len(qust_records)} QUST records...")
        for rec in qust_records:
            try:
                ov = st.ctx.build(rec, 'QUST') if st.ctx else None
                if ov is not None and ov.status != 'reconvert':
                    if ov.record_bytes:
                        st.writer.add_record('QUST', ov.record_bytes)
                        st.converted += 1
                    continue

                qust_bytes = convert_QUST(rec, fid_to_edid=st.fid_to_edid,
                                          well_known_props=WELL_KNOWN_PROPERTIES,
                                          unlock_plan=st.unlock_plan,
                                          unlock_globals=st.unlock_globals,
                                          pack_plan=st.pack_plan, xref=st.xref,
                                          script_vars=st._script_vars)
                if ov is not None:
                    qust_bytes = merged_quest(qust_bytes, ov.record_bytes)
                st.writer.add_record('QUST', qust_bytes)
                st.converted += 1
            except Exception as e:
                print(f"  ERROR converting QUST '{get_str(rec, 'EditorID', '?')}': {e}")
                st.errors += 1


def _write_package_hosts(st) -> None:
    """Writes the package host quest."""
    if st.pack_plan and st.pack_plan.hosts:
        st.writer.add_record('QUST', package_host(st.pack_plan, st.fid_to_edid))
        print("  Package host written")


def _write_forced_lists(st) -> None:
    """Writes the forced-package FormLists when this plugin owns them."""
    fids, own = st.pack_plan.forced_lists if st.pack_plan else ({}, False)
    if own:
        write_forced_lists(st.writer, fids, st.pack_plan.armed_factions)


def without_marker_doors(by_type: dict) -> dict:
    """`by_type` for the navmesh build: engine-form DOOR bases and those leading nowhere out, their references without
    a teleport.

    A reference counts as a door there by its base or by its XTEL alone.
    See: docs/commentary/tes4_export_redguard.md#sealed-doors
    See: docs/commentary/tes5_import_world.md#nameless-doors
    """
    doors = [r for r in by_type.get('DOOR', []) if not is_engine_form(r) and not r.get(LEADS_NOWHERE)]
    markers = {r.get('FormID') for r in by_type.get('DOOR', [])} - {r.get('FormID') for r in doors}
    refs = [{k: v for k, v in r.items() if not k.startswith('XTEL.')} if r.get('NAME') in markers else r
            for r in by_type.get('REFR', [])]
    return dict(by_type, DOOR=doors, REFR=refs)


def _latch_pack(st, rec: dict) -> None:
    """Gives a package its (VMAD, CTDA) completion gate: armed faction, Once Per Day latch, or greeting rest."""
    fid = get_formid(rec, 'FormID')
    if fid in st.pack_plan.armed:
        faction = st.pack_plan.armed_factions[fid] = create_armed_faction(st.writer, fid)
        st.pack_ctx.done_latches[fid] = armed_gate(faction, hold=forces_greet(rec))
        st.pack_ctx.gate_props[fid] = {'TES4Armed': faction}
    elif latches_when_done(rec, st.pack_ctx):
        latch = create_latch(st.writer, fid)
        st.pack_ctx.done_latches[fid] = (latch_vmad(latch, hold=forces_greet(rec)), latch_condition(latch))
        st.pack_ctx.gate_props[fid] = {'TES4Latch': latch}
    elif rests_after_greeting(rec):
        latch = create_latch(st.writer, fid, 'f', 'TES4GreetRest_')
        st.pack_ctx.done_latches[fid] = (rest_vmad(latch), latch_condition(latch))
        st.pack_ctx.gate_props[fid] = {'TES4Latch': latch}


def pack_records(st, rec) -> list:
    """Every PACK record `rec` yields: its override or conversion, its own-list copy, their combat copies.

    A master's package this plugin overrides still gets the copy its actors' PKID lists name.
    See: docs/commentary/tes5_import_package.md#own-list-copies
    """
    ov = st.ctx.build(rec, 'PACK') if st.ctx else None
    if ov is not None:
        kept, new = [ov.record_bytes] if ov.record_bytes else [], []
    else:
        _latch_pack(st, rec)
        kept, new = [], convert_PACK_records(rec, st.pack_ctx)
    new += own_copy_records(rec, st.pack_ctx)
    return kept + new + combat_copy_records(new)


def _convert_pack(st, export_dir: str, phase_done, skip_types) -> None:
    """Phase 3b2: PACK, then the phase-3c LCTN pass."""
    packs = st.by_type.get('PACK', [])
    if packs and 'PACK' not in st.all_skip:
        print(f"  Converting {len(packs)} PACK records...")
        for rec in packs:
            try:
                records = pack_records(st, rec)
                for record in records:
                    st.writer.add_record('PACK', record)
                st.converted += bool(records)
            except Exception as e:
                print(f"  ERROR converting PACK "
                      f"'{get_str(rec, 'EditorID', '?')}': {e}")
                st.errors += 1

    phase_done('LTEX/SOUN/QUST/PACK')


def _phases23_records(st, export_dir: str, phase_done,
                      skip_types) -> None:
    """Phases 2-3: LTEX, SOUN, QUST and PACK, then the runtime sidecars (they list converted packages)."""
    _convert_ltex(st, export_dir, phase_done, skip_types)
    _convert_wthr(st, export_dir)
    _convert_soun(st, export_dir, phase_done, skip_types)
    _convert_qust(st, export_dir, phase_done, skip_types)
    _write_package_hosts(st)
    _convert_pack(st, export_dir, phase_done, skip_types)
    _write_forced_lists(st)
    _stage_runtime_sidecars(st, export_dir)



def _phase4a_navmesh(st, export_dir: str, phase_done, skip_types) -> None:
    """Phase 4a: generate navmeshes, then the three ordered post-passes.

    See: docs/commentary/tes5_import_pipeline.md#phase-4-navmesh-post-passes"""
    def _is_own_record(rec) -> bool:
        """True if THIS plugin owns the record, by raw index byte."""
        try:
            return (int(rec.get('FormID', '0'), 16) >> 24) >= st.num_tes4_masters
        except (ValueError, TypeError):
            return False

    _owns_new_world = any(_is_own_record(r) for sig in ('CELL', 'WRLD')
                          for r in st.by_type.get(sig, []))
    if not st.ctx or _owns_new_world:
        set_cell_locations(*build_marker_locations(st.by_type, st.writer))

    set_teleport_grid(*navm_pool.build_teleport_grid(
        st.by_type, st.ctx.master_export if st.ctx else None))
    st.navm_metas = []
    navmesh_input = without_marker_doors(st.by_type)
    st.navm_cache, st.base_model_by_fid, st.door_fids, relinked = build_navmeshes(
        navmesh_input, st.writer, st.ctx, export_dir, os.path.basename(st.output_path))
    if 'PGRD' in navmesh_input:
        st.by_type['PGRD'] = navmesh_input['PGRD']
    print(f"    Navmesh cache: dropped {geom_cache.prune()} builds this run did not use")
    if st.ctx is not None:
        st.ctx.relinked_master_navms = relinked
    join_authored_navmeshes(st.by_type)

    door_xndp = {}
    for _key, (_bytes, _meta) in st.navm_cache.items():
        if _meta:
            door_xndp.update(_meta.get('door_xndp') or {})
    set_door_navmesh_links(door_xndp)
    print(f"  Navmesh door links: {len(door_xndp)} doors bound to a "
          f"navmesh triangle (XNDP)")
    phase_done('navmesh generation')


def run_record_phases(st, export_dir: str, phase_done,
                      skip_types) -> None:
    """Phases 1-4: convert records, then build the cell and world groups."""
    _phase1_simple_records(st, export_dir, phase_done, skip_types)
    _phases23_records(st, export_dir, phase_done, skip_types)
    _phase4a_navmesh(st, export_dir, phase_done, skip_types)
    flush_npc_markers(st.by_type)
    flush_vendor_chests(st.by_type)

    land_cache = _precompute_land(st.by_type, export_dir)
    if st.ctx:
        st.ctx.land_cache = land_cache
        st.ctx.navm_cache = st.navm_cache
        st.ctx.navm_metas = st.navm_metas
    phase_done('LAND conversion')

    world_sigs = ('CELL', 'WRLD', 'REFR', 'ACHR', 'ACRE', 'LAND', 'PGRD')

    ext_by_wrld = defaultdict(list)
    for cell in st.by_type.get('CELL', []):
        wrld_fid = get_formid(cell, 'ParentWRLD')
        if wrld_fid:
            ext_by_wrld[wrld_fid].append(cell)
    extents = _land_extents_by_wrld(ext_by_wrld) if ext_by_wrld else {}
    if st.output_root:
        extents = _merge_world_extents(st.output_root, extents)
    if extents:
        set_world_land_extents(extents)
    move_persistent_refs(st.by_type, getattr(st.ctx, 'master_export', None))

    if st.ctx:
        unattached = build_nested_overrides(
            st.by_type, world_sigs, st.ctx, st.writer, 'CELL/WRLD/REFR')
        phase_done('CELL+WRLD overrides')

        if unattached:
            own = defaultdict(list)
            for sig, rec in unattached:
                own[sig].append(rec)
            print(f"  Building this plugin's OWN cell hierarchy "
                  f"({sum(len(v) for v in own.values())} records: "
                  + ', '.join(f'{len(own[s])} {s}' for s in world_sigs
                              if own.get(s)) + ")")
            _build_groups(st, own, land_cache, phase_done, 'own ')
    else:
        _build_groups(st, st.by_type, land_cache, phase_done, '')
    _build_navi(st)


def _build_groups(st, by_type: dict, land_cache: dict, phase_done, label: str) -> None:
    """The CELL then WRLD groups of `by_type`, sharing one index of each cell's children."""
    children = _children_by_cell(by_type)
    water = InteriorWater(st.by_type, getattr(st.ctx, 'master_export', None), st.writer)
    _build_cell_groups(by_type, st.writer, st.navm_metas, st.base_model_by_fid,
                       st.door_fids, st.navm_cache, land_cache, children, water)
    print(f"    Water planes placed (interior): {water.placed}")
    phase_done(f'{label}CELL groups')
    _build_world_groups(by_type, st.writer, st.navm_metas, st.base_model_by_fid,
                        st.door_fids, st.navm_cache, land_cache, ctx=st.ctx,
                        children=children)
    phase_done(f'{label}WRLD groups')


def _build_navi(st) -> None:
    """The NAVI record over every navmesh the groups registered, when there are any."""
    if st.navm_metas:
        n_edge = sum(len(m.get('edge_link_fids') or ()) for m in st.navm_metas)
        n_door = sum(len(m.get('door_refs') or ()) for m in st.navm_metas)
        from .navmesh.navi import read_master_nvpp
        master_nvpp = read_master_nvpp(find_skyrim_data())
        navi_bytes = build_navi_record(NAVI_SINGLETON_FID, st.navm_metas,
                                       master_nvpp=master_nvpp)
        if navi_bytes:
            st.writer.add_raw_group('NAVI', navi_bytes)
        print(f"  Built NAVI: {len(st.navm_metas)} navmeshes registered "
              f"({n_edge} edge links, {n_door} door links, "
              f"NVPP {'vanilla' if master_nvpp else 'EMPTY - no SSE install'})")



def _is_persistent(rec) -> bool:
    """True if the record carries the TES4 Persistent record flag."""
    return bool(get_int(rec, 'RecordFlags') & 0x400)


def _index_by_parent_cell(records) -> dict:
    """Group records into {parent CELL FormID: [record, ...]}."""
    by_cell = defaultdict(list)
    for rec in records:
        by_cell[get_formid(rec, 'ParentCELL')].append(rec)
    return by_cell


def _children_by_cell(by_type: dict) -> tuple:
    """(REFR, ACHR+ACRE, LAND, PGRD) of `by_type`, each grouped by parent CELL."""
    return (_index_by_parent_cell(by_type.get('REFR', [])),
            _index_by_parent_cell(by_type.get('ACHR', []) + by_type.get('ACRE', [])),
            _index_by_parent_cell(by_type.get('LAND', [])),
            _index_by_parent_cell(by_type.get('PGRD', [])))


def _pack_cell_children(cell_fid, refr_by_cell, achr_by_cell,
                        leading=(), trailing=(), placed=()):
    """Pack one cell's children as (group 6 payload, records converted).

    Persistent REFR/ACHR go in a type-8 group after the generated ones in
    `placed`, everything else in a type-9 group.  The type-9 order is fixed and load-bearing: `leading` (LAND) comes
    first, then the non-persistent refs, then `trailing` (lava, navmeshes).

    See: docs/commentary/tes5_import_pipeline.md#cell-world-group-builders
    """
    converted = 0
    children_parts = []
    persistent = list(placed)
    for refr_rec in refr_by_cell.get(cell_fid, []):
        if _is_persistent(refr_rec):
            persistent.append(convert_REFR(refr_rec))
            converted += 1
    for achr_rec in achr_by_cell.get(cell_fid, []):
        if _is_persistent(achr_rec):
            persistent.append(convert_ACHR(achr_rec))
            converted += 1
    if persistent:
        children_parts.append(pack_group(
            8, struct.pack('<I', cell_fid), b''.join(persistent)))

    temporary = list(leading)
    converted += len(temporary)
    for refr_rec in refr_by_cell.get(cell_fid, []):
        if not _is_persistent(refr_rec):
            temporary.append(convert_REFR(refr_rec))
            converted += 1
    for achr_rec in achr_by_cell.get(cell_fid, []):
        if not _is_persistent(achr_rec):
            temporary.append(convert_ACHR(achr_rec))
            converted += 1
    temporary.extend(trailing)
    converted += len(trailing)
    if temporary:
        children_parts.append(pack_group(
            9, struct.pack('<I', cell_fid), b''.join(temporary)))

    if not children_parts:
        return b'', converted
    return (pack_group(6, struct.pack('<I', cell_fid),
                       b''.join(children_parts)), converted)


def _cell_temporaries(cell_rec, cell_fid, lava, land_cache, land_by_cell,
                      pgrd_by_cell, navm_cache, navm_metas):
    """One cell's non-ref temporary content as (leading, trailing).

    LAND leads the type-9 group; lava and the PGRD-derived navmeshes trail the
    refs.  Both halves are returned already converted, so the caller never
    needs the order rules.

    See: docs/commentary/tes5_import_pipeline.md#phase-4-navmesh-post-passes
    """
    leading = [_land_bytes(land_cache, land_rec)
               for land_rec in land_by_cell.get(cell_fid, [])]
    trailing = []
    lava_refr = lava.refr_for(cell_rec)
    if lava_refr:
        trailing.append(lava_refr)
    for pgrd_rec in pgrd_by_cell.get(cell_fid, []):
        navm_bytes, meta = navm_cache.get(
            (cell_fid, get_formid(pgrd_rec, 'FormID')), (None, None))
        if not navm_bytes:
            continue
        trailing.append(navm_bytes)
        navm_metas.append(meta)
        for xb, xm in meta.get('extra_navms', ()):
            trailing.append(xb)
            navm_metas.append(xm)
    return leading, trailing


def _build_cell_groups(by_type: dict, writer: PluginWriter,
                       navm_metas: list = None, base_model_by_fid: dict = None,
                       door_fids: set = None, navm_cache: dict = None,
                       land_cache: dict = None, children: tuple = None, water=None):
    """Build CELL group hierarchy (interior cells only — exterior in WRLD).

    `children` is `_children_by_cell(by_type)` when the caller already has it;
    `water` (an `InteriorWater`) adds each wet cell's plane.
    """
    if navm_metas is None:
        navm_metas = []
    if base_model_by_fid is None:
        base_model_by_fid = {}
    if navm_cache is None:
        navm_cache = {}
    lava = LavaPlanner(by_type, writer)
    cells = by_type.get('CELL', [])
    refr_by_cell, achr_by_cell, land_by_cell, pgrd_by_cell = (
        children or _children_by_cell(by_type))

    interior_cells = [c for c in cells if not get_formid(c, 'ParentWRLD')]

    if not interior_cells:
        return

    print(f"  Building CELL hierarchy ({len(interior_cells)} interior cells)...")

    blocks = defaultdict(lambda: defaultdict(list))
    for cell in interior_cells:
        object_id = get_formid(cell, 'FormID') & 0xFFFFFF
        block_num = object_id % 10
        sub_block_num = (object_id // 10) % 10
        blocks[block_num][sub_block_num].append(cell)

    all_cell_parts = []
    converted = 0

    for block_num in sorted(blocks.keys()):
        block_parts = []
        for sub_block_num in sorted(blocks[block_num].keys()):
            sub_block_parts = []
            for cell_rec in blocks[block_num][sub_block_num]:
                cell_fid = get_formid(cell_rec, 'FormID')
                try:
                    cell_bytes = convert_CELL(cell_rec)
                    sub_block_parts.append(cell_bytes)

                    leading, trailing = _cell_temporaries(
                        cell_rec, cell_fid, lava, land_cache, land_by_cell,
                        pgrd_by_cell, navm_cache, navm_metas)
                    child_bytes, n = _pack_cell_children(
                        cell_fid, refr_by_cell, achr_by_cell,
                        leading, trailing,
                        water.refrs_for(cell_rec, refr_by_cell.get(cell_fid, [])) if water else ())
                    converted += n
                    if child_bytes:
                        sub_block_parts.append(child_bytes)

                    converted += 1
                except Exception as e:
                    print(f"  ERROR building CELL group for {get_str(cell_rec, 'EditorID', '?')}: {e}")

            if sub_block_parts:
                block_parts.append(pack_group(3, struct.pack('<i', sub_block_num), b''.join(sub_block_parts)))
        if block_parts:
            all_cell_parts.append(pack_group(2, struct.pack('<i', block_num), b''.join(block_parts)))

    if lava.placed:
        lava.emit_stat()

    if all_cell_parts:
        writer.add_raw_group('CELL', b''.join(all_cell_parts))

    print(f"    Interior cells: {len(interior_cells)}, children: {converted}")
    if lava.placed:
        print(f"    Lava surfaces placed (interior): {lava.placed}")


def _anchor_worldspaces(worlds, cells, ctx) -> dict:
    """ParentWRLD (output space) -> the WRLD bytes anchoring it, or b''.

    Worldspaces THIS plugin defines are built from its own WRLD records; only
    the rest need the master's as an anchor.  The master's bytes carry the
    master's narrow map rectangle, and the LAST plugin to override a WRLD
    wins, so the MNAM is re-stamped or one verbatim anchor would undo every
    other plugin's widened map.

    See: docs/commentary/tes5_import_pipeline.md#cell-world-group-builders
    """
    anchor_wrld = {}
    if not cells or ctx is None:
        return anchor_wrld
    master_index = getattr(ctx, 'master_index', None)
    emitted = getattr(ctx, 'emitted_wrld', None) or {}
    own_wrld = {get_formid(w, 'FormID') for w in worlds}
    wanted = {get_formid(c, 'ParentWRLD') for c in cells} - own_wrld
    wanted.discard(0)
    already_anchored = getattr(ctx, 'anchored_wrld', None) or set()
    for out_fid in sorted(wanted):
        if out_fid in emitted or out_fid in already_anchored:
            anchor_wrld[out_fid] = b''
            continue
        rec = master_index.record(out_fid) if master_index else b''
        if rec and rec[:4] == b'WRLD':
            anchor_wrld[out_fid] = restamp_wrld_mnam(rec, out_fid)
        else:
            n = sum(1 for c in cells
                    if get_formid(c, 'ParentWRLD') == out_fid)
            print(f"  WARNING: {n} new exterior cells name worldspace "
                  f"{out_fid:08X}, which has no converted master record "
                  f"— they cannot be placed and are SKIPPED")
    return anchor_wrld


def _rehome_misplaced_refs(indexes, cell_grid, grid_cell,
                           grid_cell_raw) -> int:
    """Move each ref to the cell its POSITION falls in.  Returns the count.

    `ParentCELL` is kept in sync as a raw TES4-space string: `get_formid`
    remaps on every read, so storing an already-remapped int would double-
    remap, and downstream code reads the field directly.

    See: docs/commentary/tes5_import_pipeline.md#cell-world-group-builders
    """
    rehomed = 0
    for by_cell in indexes:
        for cell_fid in list(by_cell):
            grid = cell_grid.get(cell_fid)
            if grid is None:
                continue
            wrld_fid, cx, cy = grid
            kept = []
            for rec in by_cell[cell_fid]:
                target = None
                if get_str(rec, 'PosX'):
                    gx = int(get_float(rec, 'PosX') // 4096.0)
                    gy = int(get_float(rec, 'PosY') // 4096.0)
                    if (gx, gy) != (cx, cy):
                        target = grid_cell.get((wrld_fid, gx, gy))
                if target and target != cell_fid:
                    rec['ParentCELL'] = grid_cell_raw[(wrld_fid, gx, gy)]
                    by_cell[target].append(rec)
                    rehomed += 1
                    continue
                kept.append(rec)
            by_cell[cell_fid] = kept
    return rehomed


def _pack_exterior_blocks(exterior_cells, ctx):
    """Pack a worldspace's exterior cells into type-4/5 block groups.

    Blocks are floor(grid / 32) and sub-blocks floor(grid / 8), each labelled
    `<hh>` as (y, x); cells sort by (Y, X) within a sub-block.  Returns
    (list of type-4 group payloads, records converted).

    See: docs/commentary/tes5_import_pipeline.md#cell-world-group-builders
    """
    converted = 0
    ext_blocks = defaultdict(lambda: defaultdict(list))
    for cell in exterior_cells:
        grid_x = get_int(cell, 'XCLC.X')
        grid_y = get_int(cell, 'XCLC.Y')
        block_label = struct.pack('<hh', grid_y // 32, grid_x // 32)
        sub_label = struct.pack('<hh', grid_y // 8, grid_x // 8)
        ext_blocks[block_label][sub_label].append(cell)

    out = []
    for block_label in sorted(ext_blocks.keys(), key=navm_pool.grid_sort_key):
        block_parts = []
        for sub_label in sorted(ext_blocks[block_label].keys(),
                                key=navm_pool.grid_sort_key):
            sub_parts = []
            for cell_rec in sorted(
                    ext_blocks[block_label][sub_label],
                    key=lambda c: (get_int(c, 'XCLC.Y'), get_int(c, 'XCLC.X'))):
                converted += _pack_exterior_cell(cell_rec, sub_parts, ctx)
            if sub_parts:
                block_parts.append(pack_group(5, sub_label, b''.join(sub_parts)))
        if block_parts:
            out.append(pack_group(4, block_label, b''.join(block_parts)))
    return out, converted


def _pack_exterior_cell(cell_rec, sub_parts, ctx) -> int:
    """Append one exterior CELL and its children to `sub_parts`.

    Returns the number of records converted.

    See: docs/commentary/tes5_import_pipeline.md#cell-world-group-builders
    """
    cell_fid = get_formid(cell_rec, 'FormID')
    sub_parts.append(convert_CELL(cell_rec))
    leading, trailing = _cell_temporaries(
        cell_rec, cell_fid, ctx['lava'], ctx['land_cache'],
        ctx['land_by_cell'], ctx['pgrd_by_cell'], ctx['navm_cache'],
        ctx['navm_metas'])
    child_bytes, converted = _pack_cell_children(
        cell_fid, ctx['refr_by_cell'], ctx['achr_by_cell'],
        leading, trailing)
    if child_bytes:
        sub_parts.append(child_bytes)
    return converted + 1


def move_persistent_refs(by_type: dict, master_export) -> int:
    """Re-parent each exterior cell's persistent refs onto its world's one
    persistent cell (this plugin's, else a master's), where Skyrim.esm and both
    DLCs keep every one; returns the count.  Runs once the navmeshes are built.
    See: docs/commentary/tes5_import_world.md#exterior-persistent-refs-live-in-the-persistent-cell
    """
    pcells, world_of = defaultdict(dict), {}
    for cell in values_of(master_export, 'CELL') + by_type.get('CELL', []):
        wrld = get_formid(cell, 'ParentWRLD')
        if wrld and _is_persistent(cell):
            pcells[wrld][get_formid(cell, 'FormID')] = cell.get('FormID')
        elif wrld:
            world_of[get_formid(cell, 'FormID')] = wrld
    moved = 0
    for rec in by_type.get('REFR', []) + by_type.get('ACHR', []) + by_type.get('ACRE', []):
        target = pcells.get(world_of.get(get_formid(rec, 'ParentCELL')), {})
        if _is_persistent(rec) and len(target) == 1:
            rec['ParentCELL'] = next(iter(target.values()))
            moved += 1
    return moved


def _build_one_world(wrld_fid, wrld_rec, anchor_wrld, ctx):
    """Build one worldspace's records as (list of payloads, converted).

    The WRLD record leads, followed by its type-1 children group holding the
    persistent cells and the exterior block tree.

    See: docs/commentary/tes5_import_pipeline.md#cell-world-group-builders
    """
    converted = 0
    wrld_bytes = (convert_WRLD(wrld_rec) if wrld_rec is not None
                  else anchor_wrld[wrld_fid])
    wrld_children = []

    persistent_cells = []
    exterior_cells = []
    for cell in ctx['ext_cells_by_wrld'].get(wrld_fid, []):
        if _is_persistent(cell):
            persistent_cells.append(cell)
        else:
            navm_pool.ensure_cell_grid(cell)
            exterior_cells.append(cell)

    for persistent_cell in persistent_cells:
        pcell_fid = get_formid(persistent_cell, 'FormID')
        wrld_children.append(convert_CELL(persistent_cell))
        pcell_bytes, n = _pack_cell_children(
            pcell_fid, ctx['refr_by_cell'], ctx['achr_by_cell'])
        converted += n
        if pcell_bytes:
            wrld_children.append(pcell_bytes)

    if exterior_cells:
        blocks, n = _pack_exterior_blocks(exterior_cells, ctx)
        converted += n
        wrld_children.extend(blocks)

    parts = []
    if wrld_bytes:
        parts.append(wrld_bytes)
    if wrld_children:
        label_fid = (wrld_fid if wrld_rec is not None
                     else (struct.unpack_from('<I', wrld_bytes, 12)[0]
                           if wrld_bytes else wrld_fid))
        parts.append(pack_group(1, struct.pack('<I', label_fid),
                                b''.join(wrld_children)))
    return parts, converted + 1


def _build_world_groups(by_type: dict, writer: PluginWriter,
                        navm_metas: list = None, base_model_by_fid: dict = None,
                        door_fids: set = None, navm_cache: dict = None,
                        land_cache: dict = None, ctx=None, children: tuple = None):
    """Build WRLD group hierarchy (worldspaces + exterior cells).

    `children` is `_children_by_cell(by_type)` when the caller already has it;
    misplaced refs are re-homed inside it.
    """
    if navm_metas is None:
        navm_metas = []
    if base_model_by_fid is None:
        base_model_by_fid = {}
    if door_fids is None:
        door_fids = set()
    if navm_cache is None:
        navm_cache = {}
    lava = LavaPlanner(by_type, writer)
    worlds = by_type.get('WRLD', [])
    cells = by_type.get('CELL', [])

    anchor_wrld = _anchor_worldspaces(worlds, cells, ctx)

    if not worlds and not anchor_wrld:
        return

    ext_cells_by_wrld = defaultdict(list)
    for cell in cells:
        wrld_fid = get_formid(cell, 'ParentWRLD')
        if wrld_fid:
            ext_cells_by_wrld[wrld_fid].append(cell)

    set_world_land_extents(_land_extents_by_wrld(ext_cells_by_wrld))

    refr_by_cell, achr_by_cell, land_by_cell, pgrd_by_cell = (
        children or _children_by_cell(by_type))

    grid_cell = {}       # (wrld, gx, gy) -> output-space cell FormID
    grid_cell_raw = {}   # (wrld, gx, gy) -> cell's raw (TES4-space) FormID string
    cell_grid = {}       # output-space cell FormID -> (wrld, gx, gy)
    for cell in cells:
        if get_int(cell, 'RecordFlags') & 0x400:
            continue
        if not get_str(cell, 'XCLC.X'):
            continue
        key = (get_formid(cell, 'ParentWRLD'),
               get_int(cell, 'XCLC.X'), get_int(cell, 'XCLC.Y'))
        fid = get_formid(cell, 'FormID')
        grid_cell.setdefault(key, fid)
        grid_cell_raw.setdefault(key, cell.get('FormID'))
        cell_grid[fid] = key
    rehomed = _rehome_misplaced_refs(
        (refr_by_cell, achr_by_cell), cell_grid, grid_cell, grid_cell_raw)
    if rehomed:
        print(f"  Re-homed {rehomed} misplaced exterior refs to their position's cell")

    if anchor_wrld and worlds:
        print(f"  Building WRLD hierarchy ({len(worlds)} own worldspace(s) "
              f"+ {len(anchor_wrld)} MASTER-owned worldspace(s) anchored "
              f"for this plugin's own cells)...")
    elif anchor_wrld:
        print(f"  Building WRLD hierarchy ({len(anchor_wrld)} MASTER-owned "
              f"worldspace(s) anchored for this plugin's own cells)...")
    else:
        print(f"  Building WRLD hierarchy ({len(worlds)} worldspaces)...")
    converted = 0
    all_wrld_parts = []

    _wrld_jobs = [(get_formid(w, 'FormID'), w) for w in worlds]
    _wrld_jobs += [(fid, None) for fid in anchor_wrld]

    ctx = {
        'lava': lava, 'land_cache': land_cache,
        'land_by_cell': land_by_cell, 'pgrd_by_cell': pgrd_by_cell,
        'navm_cache': navm_cache, 'navm_metas': navm_metas,
        'refr_by_cell': refr_by_cell, 'achr_by_cell': achr_by_cell,
        'ext_cells_by_wrld': ext_cells_by_wrld,
    }
    for wrld_fid, wrld_rec in sorted(_wrld_jobs, key=lambda j: j[0]):
        try:
            parts, n = _build_one_world(
                wrld_fid, wrld_rec, anchor_wrld, ctx)
            all_wrld_parts.extend(parts)
            converted += n
        except Exception as e:
            name = (get_str(wrld_rec, 'EditorID', '?')
                    if wrld_rec is not None
                    else f'master-anchored {wrld_fid:08X}')
            print(f"  ERROR building WRLD group for {name}: {e}")

    if all_wrld_parts:
        writer.add_raw_group('WRLD', b''.join(all_wrld_parts))

    if lava.placed:
        lava.emit_stat()

    print(f"    Worldspaces: {len(_wrld_jobs)}, children: {converted}")
    if lava.placed:
        print(f"    Lava surfaces placed (exterior): {lava.placed}")


def _land_extents_by_wrld(ext_cells_by_wrld: dict) -> dict:
    """Per-worldspace (min_x, min_y, max_x, max_y) over this plugin's LANDs.

        See: docs/commentary/tes5_import_navmesh.md#world-map-camera-clamp-mnams
        """
    extents = {}
    for wrld_fid, cells in ext_cells_by_wrld.items():
        xs = []
        ys = []
        for cell in cells:
            if get_int(cell, 'RecordFlags') & 0x400:      # persistent
                continue
            if not get_str(cell, 'XCLC.X'):
                continue
            xs.append(get_int(cell, 'XCLC.X'))
            ys.append(get_int(cell, 'XCLC.Y'))
        if not xs:
            continue
        extents[wrld_fid] = (min(xs) * 4096.0, min(ys) * 4096.0,
                             (max(xs) + 1) * 4096.0, (max(ys) + 1) * 4096.0)
    return extents


def _merge_world_extents(output_root: str, measured: dict) -> dict:
    """Fold this run's LAND extents into the shared on-disk registry.

        See: docs/commentary/tes5_import_navmesh.md#world-map-camera-clamp-mnams
        """
    path = root_ledger_file(output_root, WORLD_EXTENT_CACHE)
    stored = {}
    try:
        with open(path, encoding='utf-8') as fh:
            stored = {int(k): tuple(v) for k, v in json.load(fh).items()}
    except (OSError, ValueError, TypeError):
        stored = {}

    merged = dict(stored)
    for fid, rect in measured.items():
        old = merged.get(fid)
        if old is None:
            merged[fid] = tuple(rect)
        else:
            merged[fid] = (min(old[0], rect[0]), min(old[1], rect[1]),
                           max(old[2], rect[2]), max(old[3], rect[3]))

    if merged != stored:
        try:
            os.makedirs(output_root, exist_ok=True)
            with open(path, 'w', encoding='utf-8') as fh:
                json.dump({str(k): list(v) for k, v in sorted(merged.items())},
                          fh, indent=1)
        except OSError:
            pass
    return merged


def _precompute_land(by_type: dict, export_dir: str) -> dict:
    """Convert every LAND up front, in a pool.  Returns {fid: bytes}.

        See: docs/commentary/tes5_import_pipeline.md#phase-4-navmesh-post-passes
        """
    lands = by_type.get('LAND', [])
    if len(lands) < _LAND_PARALLEL_MIN:
        return None

    from .base import convert_worker
    from .base.locations import WORLD_NAMES
    from .record_types import items as items_mod
    from .record_types import world as world_mod
    from .record_types import world_morrowind as world_mw

    initargs = (
        get_formid_index_offset(),
        dict(world_mod._CELL_LOCATION),
        dict(world_mod._GRID_LOCATION),
        dict(world_mod._WORLD_LOCATION),
        dict(WORLD_NAMES),
        dict(items_mod._BASE_ORIGIN_SHIFT),
        asset_cache_chain(export_dir, 'mesh_bounds_cache.json'),
        get_injected_formids(),
        dict(world_mod._DOOR_NAVMESH_LINK),
        set(world_mod._WORLD_GRID_CELLS),
        dict(world_mod._DOOR_PLACEMENT),
        world_mw.tes3_lock_state(),
    )

    chunks = [[('LAND', rec) for rec in lands[i:i + _LAND_CHUNK]]
              for i in range(0, len(lands), _LAND_CHUNK)]
    workers = navm_pool.navm_worker_count(len(chunks))
    print(f"  Converting {len(lands)} LAND records across {workers} processes...")
    t0 = time.time()

    cache: dict = {}
    with init_once_pool(workers, convert_worker.init_worker, initargs) as ex:
        for results in ex.map(convert_worker.convert_chunk, chunks):
            for (kind, fid), ok, payload in results:
                cache[fid] = (ok, payload)
    print(f"    LAND conversion: {len(lands)} records in {time.time() - t0:.2f}s")
    return cache




def _land_bytes(land_cache: dict, land_rec: dict) -> bytes:
    """Converted bytes for a LAND record, from the precompute cache if present.

    Failed precomputes re-raise here so the builders' existing per-cell error
    handling reports them exactly as the serial path would.
    """
    if land_cache is not None:
        entry = land_cache.pop(get_formid(land_rec, 'FormID'), None)
        if entry is not None:
            ok, payload = entry
            if not ok:
                raise RuntimeError(payload)
            return payload
    return convert_LAND(land_rec)
