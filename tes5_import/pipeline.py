"""The import orchestrator: read the export, run the phases, write.

Renamed from `import_main` and split three ways (the file was 1,695 code
lines).  This module DRIVES: it sets up the writer and the override context,
runs the phase-0 pre-scans that build every index, then hands an
`ImportState` to `pipeline_records` and `pipeline_finalize`.

The driver calls down and nothing calls up -- neither of the other two
modules imports this one, nor each other.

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

import argparse
import os
import sys
import time
from pathlib import Path

from core.plugin_masters import (master_dir, master_dirs,
                                 masters_from_export_header)
from core.worldspace_names import set_worldspace_plugins
from asset_convert.game_paths import namespace_for, set_borrowed, set_namespace
from asset_convert.sources import hybrid_assets, output_files
from .registry import IMPORT_DISPATCH, RUNTIME_ONLY_TYPES, SKIP_TYPES, SPECIAL_TYPES
from .navmesh.pool import collision_cache_chain
from .base.master_export import records_of, values_of
from .overrides.adoption import MasterAdoption
from .overrides.moved_lines import split_moved_lines
from .overrides.quest_gates import QuestGates
from .overrides.script_rebind import bind_new_properties
from .overrides.nested import (DELETED_FLAG as OVERRIDE_DELETED_FLAG,
                        detect_injected_records, open_masters)
from .record_types import magic_art
from .record_types.crime import plan_crime
from .record_types.npc_markers_morrowind import place_npc_markers, write_idle_table
from .record_types.spell_tomes import create_spell_tomes
from .record_types.sunless_worlds import settle_sunless_worlds
from .record_types.spell_tomes_morrowind import chain_tables
from .record_types.npc_morrowind import load_tes3_tables
from .record_types.weather_morrowind import set_weather_masters, with_weather_masters
from .record_types.repair_service import create_condition_global
from .record_types.world_falloutnv import is_fallout_export
from .base.objectives_falloutnv import create_objective_globals, objective_mirrors
from .base.script_vars import build_script_var_map
from script_convert.commands_falloutnv import set_objective_mirrors
from .actors.combat_approach import create_combat_approach
from .actors.combat_style import create_combat_styles
from .actors.confidence import create_confidence_records
from .actors.leveled_actors import plan_spawned_shells
from .packages.own_copies import plan_own_copies
from .actors.misc_stats import create_misc_stat_globals
from .actors import npc_face_morrowind
from .actors.karma_falloutnv import create_karma_records
from .actors.reputation_falloutnv import create_reputation_records
from .dialogue.quest import edited_stage_props
from .dialogue.radio_falloutnv import build_radio
from .dialogue.radio_lines_falloutnv import radio_topics
from .actors.perks_falloutnv import create_perks
from .actors.radiation_falloutnv import create_radiation_records
from .record_types.addiction_falloutnv import create_addiction_records
from .record_types.weapon_anim_falloutnv import create_anim_keywords
from .actors.water_source_falloutnv import attach_water_sources
from .actors.stat_factions import create_stat_factions
from .actors.special_falloutnv import index_constant_globals
from .record_types.race_copied import build_copied_races
from .record_types.race_presets import build_race_presets
from .record_types.race_falloutnv import build_races
from .record_types.race_parts import write_race_parts
from .record_types.recipe_falloutnv import create_recipe_benches, create_recipes
from .record_types.note_falloutnv import create_note_records
from .actors.brawl import create_brawl_ability
from .actors.disease_contact import load_contact_settings
from .actors.vampirism_morrowind import create_vampirism
from .actors.disposition import create_disposition_factions
from script_convert.constants import FORCE_FLEE_QUEST, FORCE_GREET_QUEST, TOUCH_CAST_QUEST, USE_WEAPON_QUEST
from script_convert.chargen_plan import chargen_menu_plan
from script_convert.converter import ScriptConverter
from script_convert.commands_falloutnv import sign_after_race
from script_convert.context_setup import topic_reveals
from .packages.force_flee import write_force_flee_quest
from .packages.scripted_casts import write_scripted_casts
from .packages.touch_cast_calls import build_touch_cast_slots
from .packages.touch_cast_command import write_touch_cast_quest
from .packages.use_weapon_calls import build_use_weapon_slots
from .packages.use_weapon_command import write_use_weapon_quest
from .packages.actor_wiring import set_stand_still_list
from .packages.keep_current import kept_list
from .packages.stand_still import create_stand_still, mark_standing_creatures
from .packages.held_list import held_list
from .packages.hosts import PackageHosts, forced_lists
from .packages.continue_in_combat_falloutnv import load_continue_in_combat
from .packages.aliases import initially_disabled, keyless_locks, masters_then_own
from script_convert.evp_window import held_picks
from script_convert.cross_ref import hosted_script_type, index_record_details, scan_pack
from script_convert.constants import TALKING_LISTS_PROPERTY
from .dialogue.talker_greetings_falloutnv import attach_talker_scripts, move_parting_greetings
from .dialogue.talking_as_falloutnv import TALKING_LIST
from .dialogue.scripted_greetings import GreetingIndex, plan_scripted_greetings
from .dialogue.talking_lists_falloutnv import build_talking_lists
from .dialogue.template_voices import load_template_voices
from .dialogue.conversation_scenes_falloutnv import plan_conversations
from .dialogue.converter import build_npc_to_vtyp_map
from .dialogue.follow_ups_falloutnv import leading_speakers
from .dialogue.force_greets import dial_index, write_force_greet_quest
from .dialogue.quest_markers import index_quest_markers
from core.plugin_masters import is_redguard_export, is_tes3_export
from .dialogue.speak_as import parting_scenes
from .dialogue.say_topics import (FORCE_GREET_SLOTS, build_force_flee_slots,
                                   build_force_greet_slots)
from .runtime_sidecars import begin_sidecar_run
from .base.voice_types_falloutnv import bind_voice_types
from .base.adopted_records import adopt_master_special_records
from .base.cell_family import set_cell_families
from .base.conditions import set_whole_day_global
from .base.owned_records import (
    WELL_KNOWN_PROPERTIES,
    create_ambient_gmst_overrides,
    create_chargen_menu_records,
    create_day_clock,
    create_destroyed_formlist,
    create_runtime_formlists,
    create_dialogue_open_global,
    create_evil_faction,
    create_talked_to_pc_faction,
    create_fall_damage_spell,
    create_force_combat_factions,
    create_message_menu_records,
    create_missing_globals,
    create_tes4_special_records,
    create_vtyp_records,
)
from .base.equivalents import (VTYP_EDID_BY_FID, morrowind_lockpick_substitutions,
                               set_run_item_substitutions)
from .base.race_factions import build_race_factions
from .base.race_lookup import register_races
from .record_types.world import (
    set_cloud_bank_output,
)
from .dialogue.player_quests import carry_survival, create_load_counter, watch_regions
from .base.text_reader import (
    get_formid,
    get_int,
    group_records_by_type,
    parse_export_directory,
    set_formid_index_offset,
    set_injected_formids,
)
from .base.writer import PluginWriter

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from output_layout import asset_cache_chain, assets_for



from .pipeline_records import run_record_phases
from .pipeline_finalize import run_finalize_phases

#: Record types whose effect slots name an MGEF.
_EFFECT_SIGS = ('SPEL', 'ENCH', 'ALCH', 'INGR', 'SGST')

#: Record types an MGEF Assoc. Item can name; LVLC covers summon indirection.
_ASSOC_ITEM_SIGS = ('CREA', 'NPC_', 'WEAP', 'ARMO', 'CLOT', 'LIGH', 'LVLC')

#: Record types whose conversion reads the package plan, script vars or quest-package set.
_PACKAGE_READERS = ('NPC_', 'CREA', 'QUST', 'PACK', 'DIAL', 'INFO')


def _begin_worldspace_chain(output_path: str, export_dir: str) -> None:
    """Make this plugin and its source masters the run's worldspace renames."""
    set_worldspace_plugins([os.path.basename(output_path),
                            *masters_from_export_header(export_dir)])

class ImportState:
    """Everything one import run shares across its phases.

    Honest about genuinely shared state: the phases mutate `st` in place
    rather than threading twenty parameters through twenty signatures.  Each
    phase function names in its docstring what it fills and what it needs.

    See: docs/reference/tes5_import_architecture.md#4-invariants
    """

    __slots__ = ('all_skip', 'output_path', 'plugin_out_dir', 'num_tes4_masters', 'ctx', 'output_root', 'by_type', 'writer', 'npc_to_vtyp', 'unlock_plan', 'unlock_globals', 'fid_to_edid', 'xref', '_script_vars', 'pack_plan', 'pack_ctx', 'converted', 'errors', 't2', 'sge_quest_fids', 'navm_cache', 'navm_metas', 'base_model_by_fid', 'door_fids', 'chargen_plan')

    def __init__(self, **kw):
        """Every field starts None; the caller supplies the run's inputs."""
        for name in self.__slots__:
            setattr(self, name, None)
        for name, value in kw.items():
            setattr(self, name, value)


def _mgef_records_with_masters(by_type: dict, ctx) -> list:
    """Every MGEF this plugin can reference: its own, plus its masters'.

    A dependent plugin normally defines no magic effects and points its items
    at the master's — so the effect index must include them, exactly as the
    outfit index includes the master's wardrobe.  The plugin's own records are
    appended LAST so an override of a master effect wins.
    """
    own = by_type.get('MGEF', [])
    if not ctx or not getattr(ctx, 'master_export', None):
        return own
    from_master = values_of(ctx.master_export, 'MGEF')
    own_codes = {rec.get('EditorID') for rec in own}
    return [r for r in from_master
            if r.get('EditorID') not in own_codes] + own


def _build_assoc_item_index(by_type: dict, ctx=None) -> tuple:
    """(lvlc_first_entry, formid_signature) for MGEF Assoc. Item resolution.

    Skyrim's magic-effect archetypes are typed about what their Assoc. Item may
    be (`wbMGEFAssocItemDecider`): Summon Creature takes an NPC_, Bound Weapon
    a WEAP or ARMO.  Oblivion's MGEF just stores a FormID and says which KIND
    it is in its flags, so the converter has to look the target up to know
    whether it survives the type check.

    Two summon effects in Oblivion point at an LVLC (leveled creature list),
    which converts to an LVLN — a type Summon Creature does NOT accept.  Their
    first list entry stands in so the spell still summons something.

    The masters' records are indexed too: a dependent plugin's effects name
    the master's creatures, not its own.

    Returns ({lvlc out-FormID: first entry out-FormID}, {out-FormID: TES4 sig}).
    """
    sigs = {}
    lvlc_recs = []

    sources = [values_of(getattr(ctx, 'master_export', None), *_ASSOC_ITEM_SIGS)]
    sources.append(r for sig in _ASSOC_ITEM_SIGS for r in by_type.get(sig, []))

    for source in sources:
        for rec in source:
            fid = get_formid(rec, 'FormID')
            if not fid:
                continue
            sig = rec.get('Signature')
            sigs[fid] = sig
            if sig == 'LVLC':
                lvlc_recs.append((fid, rec))

    lvlc_first = {}
    for fid, rec in lvlc_recs:
        best = None
        for i in range(get_int(rec, 'EntryCount')):
            entry = get_formid(rec, f'Entry[{i}].FormID')
            if not entry:
                continue
            level = get_int(rec, f'Entry[{i}].Level', 1)
            if best is None or level < best[0]:
                best = (level, entry)
        if best:
            lvlc_first[fid] = best[1]

    for fid in list(lvlc_first):
        target = lvlc_first[fid]
        for _ in range(len(lvlc_first)):
            if sigs.get(target) != 'LVLC':
                break
            nxt = lvlc_first.get(target)
            if not nxt or nxt == target:
                break
            target = nxt
        lvlc_first[fid] = target if sigs.get(target) != 'LVLC' else 0

    return lvlc_first, sigs


def master_export_dirs(ctx) -> list:
    """The export directory of each TES4 master of `ctx`'s plugin, in header order."""
    export_dir = getattr(ctx, 'export_dir', None)
    return master_dirs(export_dir) if export_dir else []


def _read_export(export_dir: str, ctx, all_skip) -> tuple:
    """(records, records by type) of the plugin's export, each type reported."""
    print(f"Reading exports from: {export_dir}")
    started = time.time()
    all_records = drop_author_deleted_records(
        parse_export_directory(export_dir, exclude=RUNTIME_ONLY_TYPES), ctx)
    by_type = group_records_by_type(all_records, export_dir)
    print(f"  Parsed {len(all_records)} records in {len(by_type)} types "
          f"({time.time() - started:.2f}s)")
    for sig in sorted(by_type):
        status = ("SKIP" if sig in all_skip else "CONVERT"
                  if sig in IMPORT_DISPATCH or sig in SPECIAL_TYPES else "UNKNOWN")
        print(f"  {sig}: {len(by_type[sig])} records [{status}]")
    return all_records, by_type


def _bind_formid_space(all_records: list, by_type: dict, masters: list,
                       num_tes4_masters: int, ctx, writer) -> int:
    """Shift export ids into the TES5 master list and reserve our own; the shift.

    Every master ahead of the header's (Skyrim.esm, inherited ones) moves each
    export index by the same amount.
    """
    num_new_masters = len(masters) - num_tes4_masters
    set_formid_index_offset(num_new_masters)
    max_formid = _reserve_formid_space(all_records, num_tes4_masters,
                                       len(masters), writer)
    _repair_null_land_formids(by_type, num_tes4_masters, max_formid)
    if num_tes4_masters:
        injected = detect_injected_records(
            all_records, ctx.master_export if ctx else {},
            num_tes4_masters, writer)
        set_injected_formids(injected)
        if injected:
            print(f"  Injected records: {len(injected)} moved out of the "
                  f"master's FormID space into ours")
    return num_new_masters


def _register_run_tables(by_type: dict, ctx, writer) -> None:
    """Register the tables record conversion reads: races, cell families,
    adoptable master records, and the lockpicks Skyrim's one Lockpick replaces."""
    master_export = getattr(ctx, 'master_export', None)
    set_run_item_substitutions(morrowind_lockpick_substitutions(
        records_of(master_export, 'MISC')
        + [(rec.get('FormID', '0'), rec) for rec in by_type.get('MISC', ())]))
    master_races = values_of(master_export, 'RACE')
    register_races(master_races + list(by_type.get('RACE', ())))
    if ctx:
        writer.adoption = MasterAdoption(ctx.master_index)
    set_cell_families(by_type, ctx.master_export if ctx else None, writer,
                      getattr(ctx, 'master_index', None))


def _create_fallout_globals(by_type: dict, writer, master_index, master_export) -> None:
    """Karma, radiation and weapon condition, which scripts read as globals, and perks; nothing for another source."""
    fallout = ScriptConverter.fallout_source = is_fallout_export(by_type)
    WELL_KNOWN_PROPERTIES.update(create_karma_records(writer, master_index, by_type, master_export, fallout=fallout))
    WELL_KNOWN_PROPERTIES.update(create_condition_global(writer, master_index, fallout))
    WELL_KNOWN_PROPERTIES.update(create_radiation_records(writer, master_index, by_type, master_export,
                                                          fallout=fallout))
    WELL_KNOWN_PROPERTIES.update(create_addiction_records(writer, master_index, by_type, master_export, fallout))
    WELL_KNOWN_PROPERTIES.update(create_reputation_records(writer, master_index, by_type, master_export))
    create_perks(writer, master_index, by_type, master_export, fallout)
    create_anim_keywords(writer, master_index, fallout)


def _settle_voice_types(support_root: bool, by_type: dict, ctx, writer, export_dir: str) -> None:
    """Write a root plugin's voice types, or bind a dependent one's to its masters'."""
    if support_root:
        create_vtyp_records(writer, export_dir, by_type)
    else:
        bind_voice_types(writer, ctx.master_index, by_type, ctx.master_export)


def _prescan_special_records(by_type: dict, ctx, writer, export_dir: str, _step_done):
    """Create the VTYP/GLOB/FACT support records, or adopt the master's.

    A plugin adopts the FormIDs a master supplies, since re-creating them
    makes duplicates that compete with the originals, and creates them when no
    master in its list does -- a root master, or the Morroblivion patch.

    See: docs/commentary/tes5_import_pipeline.md#phase-0-dependent-skips-support-records
    """
    _step_t = time.time()
    from .record_types.actor_common import (create_origin_faction, reset_origin_faction)
    reset_origin_faction(getattr(ctx, 'master_index', None), own_people=is_redguard_export(export_dir))
    build_race_factions(by_type, ctx, writer)
    support_root = not ctx or not adopt_master_special_records(ctx, master_export_dirs(ctx))
    _settle_voice_types(support_root, by_type, ctx, writer, export_dir)
    _origin_fact = create_origin_faction(writer, support_root, by_type)
    print(f"  Plugin-origin faction: {_origin_fact:08X} (TES4PluginOriginFaction)")
    if support_root:
        create_tes4_special_records(writer)
        create_ambient_gmst_overrides(writer, by_type)
    else:
        create_missing_globals(writer)
    WELL_KNOWN_PROPERTIES.update(create_fall_damage_spell(
        writer, getattr(ctx, 'master_index', None)))
    tes4_source = not is_tes3_export(export_dir) and not is_fallout_export(by_type)
    WELL_KNOWN_PROPERTIES.update(create_confidence_records(
        writer, by_type, getattr(ctx, 'master_export', None),
        getattr(ctx, 'master_index', None), wanted=tes4_source and not is_redguard_export(export_dir)))
    WELL_KNOWN_PROPERTIES.update(create_stat_factions(
        writer, getattr(ctx, 'master_index', None), wanted=tes4_source,
        fallout=is_fallout_export(by_type)))
    index_constant_globals(by_type, getattr(ctx, 'master_export', None))
    _create_fallout_globals(by_type, writer, getattr(ctx, 'master_index', None), getattr(ctx, 'master_export', None))
    WELL_KNOWN_PROPERTIES.update(create_recipe_benches(
        writer, getattr(ctx, 'master_index', None), by_type, getattr(ctx, 'master_export', None)))
    WELL_KNOWN_PROPERTIES.update(create_note_records(
        writer, getattr(ctx, 'master_index', None), by_type, getattr(ctx, 'master_export', None)))
    WELL_KNOWN_PROPERTIES.update(create_disposition_factions(
        writer, getattr(ctx, 'master_index', None),
        wanted=(tes4_source and not is_redguard_export(export_dir)) or is_tes3_export(export_dir),
        tes3=is_tes3_export(export_dir)))
    WELL_KNOWN_PROPERTIES.update(create_brawl_ability(
        writer, getattr(ctx, 'master_index', None), wanted=is_tes3_export(export_dir)))
    WELL_KNOWN_PROPERTIES.update(create_vampirism(writer, by_type, getattr(ctx, 'master_export', None),
                                                  getattr(ctx, 'master_index', None), is_tes3_export(export_dir)))
    load_contact_settings(by_type, getattr(ctx, 'master_export', None))
    if tes4_source:
        mark_standing_creatures(by_type)
        WELL_KNOWN_PROPERTIES.update(create_misc_stat_globals(writer, getattr(ctx, 'master_index', None), by_type))
    create_combat_styles(writer, by_type, getattr(ctx, 'master_export', None),
                         getattr(ctx, 'master_index', None), wanted=tes4_source or is_fallout_export(by_type))
    WELL_KNOWN_PROPERTIES.update(create_combat_approach(writer, getattr(ctx, 'master_index', None)))
    set_stand_still_list(create_stand_still(writer, getattr(ctx, 'master_index', None)))
    WELL_KNOWN_PROPERTIES.update(kept_list(writer), **held_list(
        writer, by_type, getattr(ctx, 'master_index', None), is_fallout_export(by_type)))
    set_whole_day_global(create_day_clock(writer, by_type, ctx))
    _step_done('vtyp/special records')


def _prescan_npc_voice_map(by_type: dict, ctx, writer, num_new_masters: int, _step_done):
    """Build and register {NPC FormID -> VTYP FormID}; returns the map.

    Also voices FO3/FNV talking activators with their talking-as lists, and
    scans speak-as topics and builds their voiced TACT+REFR
    stand-ins.  The MASTERS' races and actors are fed in: a dependent
    plugin's actors overwhelmingly use them, and without them voice
    routing resolves to a folder that does not exist.

    See: docs/commentary/tes5_import_pipeline.md#phase-0-voice-map-reads-masters
    """
    _vtyp_by_type = by_type
    _master_races = values_of(getattr(ctx, 'master_export', None), 'RACE')
    if _master_races:
        _vtyp_by_type = by_type.copy()
        _vtyp_by_type['RACE'] = _master_races + by_type.get('RACE', [])
    npc_to_vtyp = build_npc_to_vtyp_map(_vtyp_by_type, num_new_masters,
                                        ctx.master_export if ctx else None, getattr(ctx, 'master_index', None))
    from .record_types.actor_common import set_npc_voice_map
    set_npc_voice_map(npc_to_vtyp)
    print(f"  Actors with their template's voice: {load_template_voices(by_type.get('NPC_', []), getattr(ctx, 'master_index', None))}")
    talking_lists = build_talking_lists(by_type, writer, npc_to_vtyp)
    if talking_lists:
        WELL_KNOWN_PROPERTIES[TALKING_LISTS_PROPERTY] = talking_lists
    print(f"  Talking activators speaking as actors: {len(TALKING_LIST)} actor list(s)")

    from .dialogue.speak_as import build_speaker_activators, reset as _spk_reset
    _spk_reset()
    WELL_KNOWN_PROPERTIES.update(build_radio(by_type, writer, ctx))

    from .dialogue.speak_as import scan_speak_as_topics
    from .base.conditions import set_speak_as_topics
    from .dialogue.converter import engine_topics
    _speak_as = scan_speak_as_topics(by_type) - engine_topics(by_type)
    _talkers = move_parting_greetings(by_type, getattr(ctx, 'master_export', None), writer)
    set_speak_as_topics(_speak_as | radio_topics() | {topic & 0xFFFFFF for _tact, _edid, topic in _talkers})
    print(f"  Speak-as topics: {len(_speak_as)} (spoken by a non-actor)")

    _n_spk = build_speaker_activators(by_type, writer, npc_to_vtyp, _talkers)
    from .dialogue.speak_as import export_scene_map, scene_property_name
    for (_em, _vo, _to), _fid in export_scene_map().items():
        WELL_KNOWN_PROPERTIES[scene_property_name(_em, _vo, _to)] = _fid
    print(f"  Speaker activators: {_n_spk} TACT+REFR pairs, "
          f"{len(export_scene_map())} speak-as scenes")
    from .dialogue.reset_interior import build_reset_movers
    _movers = build_reset_movers(by_type, writer, num_new_masters)
    WELL_KNOWN_PROPERTIES.update(_movers)
    print(f"  ResetInterior mover lists: {len(_movers)}")
    _step_done('npc voice map')
    return npc_to_vtyp


def _prescan_unlock_plan(by_type: dict, ctx, writer, num_tes4_masters: int,
                         _step_done):
    """Plan the AddTopic unlock gates, then split the moved lines; returns (plan, globals, ScriptConverter).

    Gated topics get one GLOB each plus `GetGlobalValue` conditions,
    which revealer INFO/stage fragments set.  Created before the QUST
    pass so quest VMADs can bind them as properties.

    See: docs/commentary/tes5_import_pipeline.md#reserved-ids-and-preflight
    """
    from .dialogue.unlocks import build_unlock_plan, create_unlock_globals
    unlock_plan = build_unlock_plan(by_type, num_tes4_masters)
    unlock_globals = create_unlock_globals(writer, unlock_plan)
    if ctx:
        ctx.moved = split_moved_lines(by_type, ctx, writer, unlock_plan)

    from script_convert.converter import ScriptConverter as _SC
    _SC.topic_reveals = topic_reveals(by_type, unlock_plan)
    WELL_KNOWN_PROPERTIES.update(unlock_globals)

    print(f"  AddTopic unlocks: {len(unlock_globals)} gated topics, "
          f"{len(unlock_plan['info_reveals'])} revealer INFOs, "
          f"{len(unlock_plan['stage_reveals'])} revealer quest stages")
    _step_done('addtopic unlock plan')
    return (unlock_plan, unlock_globals, _SC)


def _prescan_force_greets(by_type: dict, ctx, writer, _SC) -> None:
    """Mint the StartConversation force-greet, ForceFlee and UseWeapon quests and share their alias pools.

    Before any script VMAD, so the converted call's Quest property binds.
    """
    slots = build_force_greet_slots(by_type)
    FORCE_GREET_SLOTS.clear()
    FORCE_GREET_SLOTS.update(slots)
    _SC.force_greet_slots = slots
    quest_fid = write_force_greet_quest(
        writer, slots, dial_index(by_type, ctx.master_export if ctx else None), leading_speakers(by_type))
    if quest_fid:
        WELL_KNOWN_PROPERTIES[FORCE_GREET_QUEST] = quest_fid
    print(f"  StartConversation force greets: {len(slots)} topics, "
          f"{sum(n for _f, n in slots.values())} alias slots")
    flee_slots = build_force_flee_slots(by_type)
    _SC.force_flee_slots = flee_slots
    flee_fid = write_force_flee_quest(writer, flee_slots, by_type,
                                      getattr(ctx, 'master_index', None))
    if flee_fid:
        WELL_KNOWN_PROPERTIES[FORCE_FLEE_QUEST] = flee_fid
    print(f"  ForceFlee pools: {len(flee_slots)} destinations, "
          f"{sum(n for _f, n in flee_slots.values())} alias slots")
    weapon_slots = build_use_weapon_slots(by_type)
    _SC.use_weapon_slots = weapon_slots
    weapon_fid = write_use_weapon_quest(writer, weapon_slots, by_type, ctx.master_export if ctx else None)
    if weapon_fid:
        WELL_KNOWN_PROPERTIES[USE_WEAPON_QUEST] = weapon_fid
    _prescan_touch_casts(by_type, ctx, writer, _SC)


def _prescan_touch_casts(by_type: dict, ctx, writer, _SC) -> None:
    """Mint the pool that walks an actor up to the target of its scripted touch cast."""
    masters = ctx.master_export if ctx else None
    every = lambda *sigs: [r for s in sigs for r in values_of(masters, s) + by_type.get(s, [])]
    _SC.touch_cast_slots = build_touch_cast_slots(by_type, every('SPEL'), every('ACHR', 'ACRE'))
    fid = write_touch_cast_quest(writer, _SC.touch_cast_slots, by_type, getattr(ctx, 'master_index', None))
    if fid:
        WELL_KNOWN_PROPERTIES[TOUCH_CAST_QUEST] = fid
        print(f"  Scripted touch casts: {len(_SC.touch_cast_slots)} walk to their target")


def _prescan_menu_records(by_type: dict, writer, _SC, _step_done, export_dir: str,
                          ctx=None) -> dict:
    """Create the button-menu and chargen-menu MESG records, and the ForceCombat
    factions and destroyed-refs list unless `ctx`'s masters supply them;
    returns the chargen plan.

    Chargen pages live at FIXED ids in the reserved FormID gap because
    the page/button block must be contiguous and ordered.  Chargen
    identity conditions are routed through the menus' choice globals.

    See: docs/commentary/tes5_import_pipeline.md#phase-0-chargen-menu-ids
    """
    from script_convert.message_menus import build_message_plan
    message_plan = build_message_plan(by_type.get('SCPT', []),
                                      by_type.get('MESG', []))
    message_mesgs = create_message_menu_records(writer, message_plan)
    _SC.message_menus = message_plan
    WELL_KNOWN_PROPERTIES.update(message_mesgs)
    print(f"  Button menus: {len(message_mesgs)} MESG records for "
          f"{len(message_plan)} scripts")
    _step_done('button menu MESGs')

    chargen_plan = _chargen_menu_records(writer, _SC, export_dir, by_type)
    master_index = getattr(ctx, 'master_index', None)
    WELL_KNOWN_PROPERTIES.update(create_force_combat_factions(writer, master_index))
    WELL_KNOWN_PROPERTIES.update(create_destroyed_formlist(writer, master_index))
    WELL_KNOWN_PROPERTIES.update(create_runtime_formlists(writer, master_index))
    WELL_KNOWN_PROPERTIES.update(create_dialogue_open_global(writer, master_index))
    if not is_tes3_export(export_dir):
        WELL_KNOWN_PROPERTIES.update(create_talked_to_pc_faction(writer, master_index))
        if not is_fallout_export(by_type):
            WELL_KNOWN_PROPERTIES.update(create_evil_faction(writer, master_index))
    carry_survival(writer, master_index, by_type, getattr(ctx, 'master_export', None))
    if is_fallout_export(by_type):
        WELL_KNOWN_PROPERTIES.update(create_load_counter(writer, master_index, by_type))
        WELL_KNOWN_PROPERTIES.update(watch_regions(writer, master_index, by_type, getattr(ctx, 'master_export', None)))
    _step_done('chargen menu MESGs')
    return chargen_plan


def _chargen_menu_records(writer, _SC, export_dir: str, by_type: dict) -> dict:
    """The chargen plan (script_convert.chargen_plan), its MESG pages and
    globals (a Fallout source's request global too), and the conditions
    routed through its choice globals.

    A TES3 source asks for no menu from Papyrus, so it writes no birthsign
    pages: they would come first and move its class pages' fixed ids.
    See: docs/commentary/morrowind_runtime.md#chargen-menus
    """
    chargen_plan = chargen_menu_plan(export_dir)
    mesg_plan = {key: menu for key, menu in chargen_plan.items()
                 if not (key == 'birthsign' and is_tes3_export(export_dir))}
    _SC.chargen_menus = {**mesg_plan, **sign_after_race(by_type)}
    chargen_mesgs = create_chargen_menu_records(writer, mesg_plan, request=is_fallout_export(by_type))
    if chargen_mesgs:
        WELL_KNOWN_PROPERTIES.update(chargen_mesgs)
        print(f"  Chargen menus: {len(chargen_mesgs)} MESG pages+globals "
              f"(fixed ids from {writer.chargen_fid_base:08X})")
    from .base.conditions import set_chargen_choice
    set_chargen_choice({})
    for func_idx, key in ((224, 'birthsign'), (129, 'class')):
        menu = mesg_plan.get(key)
        if menu and menu['choice_global'] in chargen_mesgs:
            set_chargen_choice(
                {func_idx: (chargen_mesgs[menu['choice_global']],
                            menu['fid_to_index'])}, merge=True)
    return chargen_plan


def _prescan_fid_to_edid(all_records: list, ctx, _step_done):
    """Build {FormID -> EditorID} for VMAD property resolution.

    Masters FIRST, then this plugin's own records, so an overridden
    record reports the overriding EditorID.  A master's record is keyed
    on its `master_export` KEY, never on `rec['FormID']`.

    See: docs/commentary/tes5_import_pipeline.md#phase-0-master-key-not-formid
    """
    fid_to_edid = {}
    _edid_sources = [ctx.master_export.items()] if (
        ctx and getattr(ctx, 'master_export', None)) else []
    _edid_sources.append((r.get('FormID', ''), r) for r in all_records)
    for fid_str, rec in [p for src in _edid_sources for p in src]:
        edid_str = rec.get('EditorID', '')
        if fid_str and edid_str:
            try:
                fid_to_edid[int(fid_str, 16)] = edid_str
            except ValueError:
                pass
    print(f"  Built FormID->EditorID map: {len(fid_to_edid)} entries")
    _step_done('fid->edid map')
    return fid_to_edid


def _index_xref_record(xref, fid_str: str, rec: dict, rekey) -> None:
    """Index one record into the CrossRefGraph: ids, type, SCPT, packages.

    `rekey` corrects a master record's id FIELDS (SCRI, NAME, AIPackage) the
    same way its outer key was corrected, so every chain the graph stores is
    keyed in THIS plugin's index space.

    See: docs/commentary/tes5_import_pipeline.md#phase-0-xref-mirrors-cli-scan
    """
    edid_str = rec.get('EditorID', '')
    sig = rec.get('Signature', '')
    try:
        own_key = int(fid_str, 16)
        own_raw = int(rec.get('FormID', '') or fid_str, 16)
    except (ValueError, TypeError):
        own_key = own_raw = None
    if edid_str:
        edid_low = edid_str.lower()
        xref.edid_to_formid[edid_low] = fid_str
        xref.formid_to_edid[fid_str] = edid_str
        if sig == 'QUST':
            xref.quest_edids.add(edid_low)
    xref.record_type[fid_str] = sig
    index_record_details(vars(xref), sig, fid_str, edid_str, rec,
                         lambda v: rekey(v, own_raw, own_key))
    if sig == 'SCPT':
        _index_xref_script(xref, fid_str, rec, edid_str)
    scri = rekey(rec.get('SCRI', ''), own_raw, own_key)
    if scri:
        xref.record_scri[fid_str] = scri
    if sig in ('NPC_', 'CREA'):
        xref.npc_formids.add(fid_str)
        packs = _xref_actor_packages(rec, rekey, own_raw, own_key)
        if packs:
            xref.actor_packages[fid_str] = packs
    if sig == 'PACK':
        scan_pack(rec, fid_str, edid_str, vars(xref))
    if sig == 'CELL':
        _index_xref_cell(xref, fid_str, rec,
                         rekey(rec.get('ParentWRLD', ''), own_raw, own_key))
    if sig in ('ACHR', 'ACRE', 'REFR'):
        name_fid = rekey(rec.get('NAME', ''), own_raw, own_key)
        if name_fid:
            xref.record_base[fid_str] = name_fid


def _xclc(rec: dict, key: str):
    """One XCLC grid coordinate as an int, or None when absent."""
    try:
        return int(rec.get(key))
    except (TypeError, ValueError):
        return None


def _index_xref_cell(xref, fid_str: str, rec: dict, wrld: str) -> None:
    """Record a CELL's interior flag, worldspace and grid square.

    Without this `split_cell_family` sees no geometry and calls every member of
    a GetInCell family interior, so an exterior is bound as a Cell property --
    which cannot bind -- and no WorldSpace property is emitted at all.

    See: docs/commentary/script_convert.md#worldspace-property-rename
    """
    flags = rec.get('DATA.Flags')
    if flags is None:
        return
    try:
        is_interior = bool(int(str(flags).split()[0], 0) & 1)
    except ValueError:
        return
    xref.cell_geom[fid_str] = (is_interior, wrld or '',
                               _xclc(rec, 'XCLC.X'), _xclc(rec, 'XCLC.Y'))


def _index_xref_script(xref, fid_str: str, rec: dict, edid_str: str) -> None:
    """Record a SCPT's EditorID and SCHR type for get_extends_class binding."""
    if edid_str:
        xref.script_formid_to_edid[fid_str] = edid_str
    schr_type = rec.get('SCHR.Type')
    if schr_type is not None:
        try:
            xref.script_formid_to_type[fid_str] = hosted_script_type(
                int(schr_type), rec.get('SCTX', ''))
        except ValueError:
            pass


def _xref_actor_packages(rec: dict, rekey, own_raw, own_key) -> list:
    """An actor's AIPackage list, re-keyed; backs `GetCurrentAIPackage`.

    See: docs/commentary/tes5_import_pipeline.md#phase-0-xref-mirrors-cli-scan
    """
    packs = []
    i = 0
    while True:
        p = rec.get(f'AIPackage[{i}]', '')
        if not p:
            break
        packs.append(rekey(p, own_raw, own_key))
        i += 1
    return packs


def _prescan_cross_ref_graph(all_records: list, ctx, export_dir: str, _step_done):
    """Build the CrossRefGraph for script property type detection.

    Hand-built rather than loaded, so it must mirror what the CLI scan
    collects or the converter takes a different branch than it did when
    the .psc was written.  Master ids AND their id fields are re-keyed.

    See: docs/commentary/tes5_import_pipeline.md#phase-0-xref-mirrors-cli-scan
    """
    from script_convert.cross_ref import CrossRefGraph
    xref = CrossRefGraph()
    _xref_sources = [ctx.master_export.items()] if (
        ctx and getattr(ctx, 'master_export', None)) else []
    _xref_sources.append((r.get('FormID', ''), r) for r in all_records)
    def _rekey_ref(ref_hex, own_raw, own_key):
        """Apply the same index-byte correction the record's own key carries."""
        if not ref_hex or own_raw is None:
            return ref_hex
        try:
            ref = int(ref_hex, 16)
        except (ValueError, TypeError):
            return ref_hex
        shift = ((own_key >> 24) & 0xFF) - ((own_raw >> 24) & 0xFF)
        if not shift:
            return ref_hex
        return '%08X' % ((((ref >> 24) & 0xFF) + shift) << 24 | (ref & 0xFFFFFF))

    for fid_str, rec in [p for src in _xref_sources for p in src]:
        if not fid_str:
            continue
        _index_xref_record(xref, fid_str, rec, _rekey_ref)
    xref.build_script_indexes(export_dir)
    print(f"  Built CrossRefGraph: {len(xref.edid_to_formid)} entries, "
          f"{len(xref.quest_edids)} quests, {len(xref.script_formid_to_edid)} scripts")
    _step_done('cross-ref graph')
    return xref


def _attach_pack_xref(st, by_type: dict, ctx) -> None:
    """Give the package context the cross-ref graph and the packages written Must Complete, the overrides its variables."""
    if ctx:
        ctx.script_vars = st._script_vars
        ctx.gates = QuestGates(by_type, ctx.master_export, st._script_vars)
    if st.pack_ctx:
        st.pack_ctx.xref = st.xref
        st.pack_ctx.held_picks = _held_picks(by_type, ctx, st.xref)


def _held_picks(by_type: dict, ctx, xref) -> set:
    """Low-24 PACK FormIDs an evp picks just before its block flips a variable they test, masters included.

    See: docs/commentary/script_convert.md#evp-picks-before-the-script-goes-on
    """
    masters = getattr(ctx, 'master_export', None)
    held = held_picks(list(masters_then_own(by_type, masters, 'PACK')),
                      list(masters_then_own(by_type, masters, 'SCPT')), xref)
    print(f"  Packages an evp picks before a flip (Must Complete): {len(held)}")
    return held


def _prescan_script_plans(by_type: dict, ctx, xref, fid_to_edid: dict,
                          export_dir: str, _step_done):
    """Plan object + quest script VMADs; returns the master export or None.

    Each scriptable record gets a VMAD naming its compiled Papyrus
    script plus FormID bindings.  The MASTERS' SCPTs are indexed: a
    SCRI that misses the index drops the record's VMAD entirely.
    A Morrowind source plans none: the Morrowind runtime runs its scripts.

    See: docs/commentary/tes5_import_pipeline.md#phase-0-master-key-not-formid
    See: docs/commentary/tes5_import_pipeline.md#phase-0-tes3-no-papyrus-scripts
    """
    _scpt_master_export = ctx.master_export if ctx else None
    planned, masters = by_type, _scpt_master_export
    if is_tes3_export(export_dir):
        planned, masters = {}, None
    from .base.object_scripts import build_object_script_plan, build_quest_script_plan, edited_script_props
    n_obj_scripts = build_object_script_plan(planned, xref, fid_to_edid, masters)
    print(f"  Object scripts: attached {n_obj_scripts} SCPT scripts to records via VMAD")
    n_qust_scripts = build_quest_script_plan(planned, xref, fid_to_edid, masters)
    print(f"  Quest scripts: planned {n_qust_scripts} SCRI attachments for QUST VMADs")
    edited = {**edited_script_props(planned, masters),
              **edited_stage_props(planned, masters, fid_to_edid, WELL_KNOWN_PROPERTIES, xref)}
    if edited and ctx.master_index is not None:
        bind_new_properties(ctx, edited)
    _step_done('object/quest script plans')
    return _scpt_master_export


def _prescan_effect_families(by_type: dict, ctx, writer, export_dir: str) -> None:
    """Index every MGEF and settle its family keyword, visuals and sunless worlds, before any script plan binds one.

    See: docs/commentary/tes5_import_magic.md#effect-families
    See: docs/commentary/tes5_import_magic.md#sunless-worlds
    """
    from .record_types.magic import code_to_fid, register_mgef_formids, settle_family_keywords

    register_mgef_formids(_mgef_records_with_masters(by_type, ctx),
                          getattr(ctx, 'master_index', None), by_type.get('MGEF', []))
    n_fam = settle_family_keywords(by_type.get('MGEF', []), writer,
                                   getattr(ctx, 'master_index', None))
    magic_art.begin(writer, assets_for(export_dir) / 'meshes', by_type.get('SOUN', []),
                    getattr(ctx, 'master_index', None), by_type.get('MGEF', []))
    n_shown = magic_art.write_script_visuals(by_type.get('MGEF', []), code_to_fid)
    print(f"  Magic effect families: {n_fam} keywords written, {n_shown} visuals for scripts")
    n_sunless = settle_sunless_worlds(by_type, writer, getattr(ctx, 'master_index', None))
    print(f"  Sun Damage: {n_sunless} worldspaces where it does nothing")


def _prescan_item_ui(st, export_dir: str) -> None:
    """Item type and icon keywords for SkyUI, and a Fallout plugin's Pip-Boy icon movie.

    See: docs/commentary/asset_convert_ui_item_icons.md#keywords
    """
    from .record_types import item_ui_keywords as ui

    plugin = os.path.basename(st.output_path)
    frames = ui.icon_frames(st.by_type, export_dir, plugin, st.writer.masters)
    n = ui.prepare(st.by_type, st.writer, getattr(st.ctx, 'master_index', None), plugin, frames)
    movie = ui.write_icon_movie(frames, plugin, st.plugin_out_dir)
    print(f"  Item UI keywords: {n}" + (f"; icon movie -> {movie}" if movie else ''))


def _prescan_magic_effects(by_type: dict, ctx, writer, xref, fid_to_edid: dict,
                           _scpt_master_export, _step_done, export_dir):
    """Register MGEF ids and art, the AssocItem index, AV/script variants and ENCH.

    All of these must exist before any SPEL/ENCH/ALCH/INGR/SGST record
    converts.  A dependent plugin usually defines no MGEF at all, so the
    effect table comes from the MASTER's export; the art reads this plugin's
    own source meshes and sounds.

    See: docs/commentary/tes5_import_pipeline.md#phase-0-magic-effect-prerequisites
    """
    from .record_types.magic import set_assoc_item_index
    from .record_types.magic_morrowind import is_morrowind_effect, register_effect_perks
    from .record_types.magic_variants import build_av_variants, build_seff_variants, index_conjured_weapons
    from .record_types.spellmaking import spellmaking_stats
    from .base.object_scripts import build_magic_effect_script_plan

    _mgefs = _mgef_records_with_masters(by_type, ctx)
    set_assoc_item_index(*_build_assoc_item_index(by_type, ctx))
    if any(is_morrowind_effect(r) for r in _mgefs):
        n_perks = register_effect_perks(writer, getattr(ctx, 'master_index', None))
        print(f"  Morrowind effect perks and faction: {n_perks} written")

    _effect_recs = [r for sig in _EFFECT_SIGS
                    for r in by_type.get(sig, [])]
    _masters = getattr(ctx, 'master_export', None)
    n_bound = index_conjured_weapons(_mgefs, values_of(_masters, *_EFFECT_SIGS) + _effect_recs,
                                     {get_formid(r, 'FormID'): r for r in masters_then_own(by_type, _masters, 'WEAP')})
    n_av = build_av_variants(_mgefs, _effect_recs, writer, spellmaking_stats(by_type.get('MGEF', [])))
    n_mescript = build_magic_effect_script_plan(by_type, xref, fid_to_edid,
                                                _scpt_master_export)
    n_seff = build_seff_variants(_mgefs, _effect_recs, writer,
                                 {f'{k:08X}': v for k, v in fid_to_edid.items()})
    from .record_types.equipment import set_ench_index
    _enchs = (values_of(getattr(ctx, 'master_export', None), 'ENCH')
              + list(by_type.get('ENCH', [])))
    set_ench_index(_enchs)

    print(f"  Magic effects: {len(_mgefs)} MGEF + {n_av} per-actor-value "
          f"variants + {n_seff} script variants ({n_mescript} effect scripts); {n_bound} conjured weapons; "
          f"{len(_enchs)} ENCH indexed for enchanted-book scrolls")
    _step_done('magic effect plans')


def _prescan_vendor_trainer(by_type: dict, ctx, writer, export_dir: str,
                            plugin: str, own_index: int, _step_done):
    """Create the vendor factions, the trainer faction + CLAS clones, and the spell tomes.

    The TES3 chain's tables are read only when this plugin has actors: they
    answer nothing but its own merchants' and trainers' offers.
    """
    from .record_types.actor_common import create_service_records
    has_actors = by_type.get('NPC_') or by_type.get('CREA')
    tes3_tables = chain_tables(export_dir, plugin) if has_actors else None
    load_tes3_tables(tes3_tables)
    create_service_records(by_type, writer, ctx, export_dir, tes3_tables, own_index)
    create_spell_tomes(by_type, writer, ctx, export_dir, tes3_tables)
    _step_done('vendor/trainer records')


def rescan_mesh_caches(export_dir, mesh_dir: str, force: bool = False, assets_dir=None) -> bool:
    """Rebuild one export's bounds+collision caches if stale or behind the mesh stage.

    True when either cache was rewritten.  A stale cache (older entry schema)
    or `force` rescans in full; a current one still takes the entries a later
    mesh run left as fragments (a scoped `--mesh-subdirs` rebuild), or the
    script stage keeps reading old physics flags.

    See: docs/commentary/tes5_import_pipeline.md#phase-0-stale-bounds-cache
    """
    from asset_convert.collision.collision_extract import (
        fold_mesh_entries, scan_mesh_data, bounds_cache_is_current,
        collision_cache_is_current)
    from asset_convert.collision.mesh_scan_fragments import (clear_fragments,
                                                             merge_fragments)
    assets_dir = Path(assets_dir) if assets_dir else assets_for(export_dir)
    cache_path = str(assets_dir / 'mesh_bounds_cache.json')
    col_path = str(assets_dir / 'collision_cache.bin')
    if not output_files.is_dir(mesh_dir):
        return False
    seed_b, seed_c = merge_fragments(assets_dir)
    current = (not force and bounds_cache_is_current(cache_path)
               and collision_cache_is_current(col_path))
    if current and not (seed_b or seed_c):
        return False
    if current:
        print(f"  Mesh bounds/collision: folding "
              f"{len(set(seed_b) | set(seed_c))} rebuilt meshes into the caches")
        fold_mesh_entries(mesh_dir, col_path, cache_path, seed_b, seed_c)
    else:
        print(f"  Mesh bounds/collision cache missing or stale, "
              f"scanning {mesh_dir}...")
        scan_mesh_data(mesh_dir, col_path, cache_path,
                       seed_bounds=seed_b, seed_collision=seed_c)
    clear_fragments(assets_dir)
    return True


def _refresh_master_mesh_caches(export_dir: str, out_root: str) -> None:
    """Rescan every MASTER whose bounds/collision cache is stale.

    A cache-format bump strands each master not re-run since: the chain loads
    masters-first and skips a reject per-path, so the plugin navmeshes with
    only the meshes it ships itself and master-owned statics carve nothing.

    See: docs/commentary/tes5_import_pipeline.md#stale-master-asset-caches
    """
    from output_layout import paths as plugin_paths
    for name in masters_from_export_header(export_dir):
        mdir = master_dir(export_dir, name)
        if os.path.isdir(mdir):
            rescan_mesh_caches(
                mdir, os.path.join(str(plugin_paths(name, out_root=out_root).out), 'meshes'))


def _refresh_hybrid_caches(export_dir: str, out_root: str) -> None:
    """Rescan the shared Morroblivion Hybrid Assets caches when this plugin's chain borrows from it.

    See: docs/commentary/tes4_export_morrowind.md#hybrid-shared-assets
    """
    if hybrid_assets.chain_dirs(export_dir):
        rescan_mesh_caches(export_dir, str(Path(out_root) / hybrid_assets.MOD_NAME / 'meshes'),
                           assets_dir=hybrid_assets.cache_dir(export_dir))


def _prescan_mesh_caches(export_dir: str, plugin_out_dir: str, _step_done):
    """Load the mesh-bounds and collision caches, scanning them if stale.

    The MASTERS' caches are refreshed FIRST: the chain loads masters-first and
    a stale entry is skipped rather than fatal.

    See: docs/commentary/tes5_import_pipeline.md#stale-master-asset-caches
    """
    from .base.mesh_bounds import load_mesh_bounds
    from asset_convert.collision.collision_extract import (
        load_collision, door_axis_cache_is_current, scan_door_axes)
    axis_path = str(assets_for(export_dir) / 'door_panel_axis_cache.json')
    _refresh_master_mesh_caches(export_dir, os.path.dirname(plugin_out_dir))
    _refresh_hybrid_caches(export_dir, os.path.dirname(plugin_out_dir))
    rescan_mesh_caches(export_dir, os.path.join(plugin_out_dir, 'meshes'))
    if not door_axis_cache_is_current(axis_path, export_dir):
        print("  Door threshold cache missing or stale, measuring door "
              "panels...")
        scan_door_axes(export_dir, axis_path)
    load_mesh_bounds(asset_cache_chain(export_dir,
                                       'mesh_bounds_cache.json'))
    load_collision(collision_cache_chain(export_dir))
    _step_done('mesh bounds + collision caches')


def _prescan_furniture_and_actors(by_type: dict, ctx, writer, export_dir: str, _step_done, st):
    """Load furniture seat lists, objective text, quest marker targets and the actor indexes.

    FURN MNAM/FNPR must index the converted NIF's clustered seat
    positions, and re-origined furniture REFRs need z compensation.

    See: docs/commentary/tes5_import_pipeline.md#phase-0-stale-bounds-cache
    """
    from .record_types.items import load_furniture_models
    load_furniture_models(str(assets_for(export_dir) / 'meshes'), by_type, ctx,
                          record_dir=export_dir)
    _step_done('furniture seats')

    from .dialogue.objective_text import load_objective_text
    load_objective_text()
    _step_done('objective text')

    from .actors.indexes import build_actor_indexes
    index_quest_markers(by_type, writer, export_dir, os.path.basename(st.output_path),
                        getattr(ctx, 'master_export', None))
    build_actor_indexes(by_type, writer, export_dir, ctx, _step_done, os.path.dirname(st.plugin_out_dir))


def _prescan_forced_lists(ctx, writer) -> tuple:
    """The forced-package FormLists, registered before any script binds."""
    lists = forced_lists(writer, getattr(ctx, 'master_index', None))
    WELL_KNOWN_PROPERTIES.update(lists[0])
    return lists


def _hosted_plan(plan, by_type: dict, ctx, writer, lists: tuple):
    """`plan` with its forced-package `lists`, and host quests when the plugin has no masters.

    See: docs/commentary/tes5_import_package.md#package-hosts
    """
    plan.forced_lists = lists
    plan.starts_disabled = initially_disabled(by_type, ctx.master_export if ctx else None)
    plan.keyless_locks = keyless_locks(by_type, ctx.master_export if ctx else None)
    if not ctx:
        plan.hosts = PackageHosts(writer, {get_formid(r, 'FormID'): r for r in by_type.get('QUST', [])})
    return plan


def _prescan_package_plan(by_type: dict, ctx, writer, fid_to_edid: dict, _step_done, lists: tuple):
    """Build the package plan around the forced-package `lists`; returns (plan, context, script var map).

    The MASTERS' packages, quests, actors and placements are indexed --
    an unresolved one silently drops the actor to its standing Sandbox
    schedule.  Hunt chains derive their ids from authored ids only.  A plugin
    exporting none of `_PACKAGE_READERS` gets (None, None, {}).

    See: docs/commentary/tes5_import_pipeline.md#phase-0-hunt-chains-and-script-packages
    """
    if not any(by_type.get(sig) for sig in _PACKAGE_READERS):
        return (None, None, {})
    from .packages.aliases import (PackagePlan, build_scriptvar_owner_map,
                               build_assigned_var_names,
                               build_script_assigned_packages)
    from .dialogue.quest import set_assigned_var_names
    from .packages.actor_wiring import load_package_types
    _master_export = ctx.master_export if ctx else None
    load_package_types(by_type, _master_export)

    _script_vars = build_script_var_map(by_type, _master_export)
    set_assigned_var_names(
        build_assigned_var_names(by_type, _master_export))
    _sv_owner = build_scriptvar_owner_map(by_type, fid_to_edid, _master_export)
    pack_plan = _hosted_plan(PackagePlan(), by_type, ctx, writer, lists)
    _script_assigned = build_script_assigned_packages(by_type, fid_to_edid,
                                                      _master_export)
    print(f"  Script-forced packages (AddScriptPackage) bound to an alias: "
          f"{len(_script_assigned)}")
    pack_plan.build(by_type,
                    {get_formid(r, 'FormID') for r in by_type.get('QUST', [])},
                    _sv_owner, _master_export, _script_assigned)
    print(f"  Package plan: {pack_plan.summary()}")

    from .packages.converter import PackContext, hunt_chain_targets
    from .packages.indexes import build_pack_indexes
    pack_ctx = PackContext(plan=pack_plan, script_vars=_script_vars,
                           **build_pack_indexes(by_type, _master_export))

    _chains = {}
    for _rec in by_type.get('PACK', []):
        _src = get_formid(_rec, 'FormID')
        _refs = hunt_chain_targets(_rec, pack_ctx, _src)
        if _refs:
            _chains[_src] = [
                (writer.derive_formid('PACK', (_rec.get('FormID', ''),
                                               f'{_ref:08X}')), _ref)
                for _ref in _refs]
    pack_ctx.hunt_chains = _chains
    pack_plan.expand_packages({k: [c for c, _ in v]
                               for k, v in _chains.items()})
    from .packages.actor_wiring import set_package_chains
    set_package_chains({k: [c for c, _ in v] for k, v in _chains.items()})
    if _chains:
        print(f"  Hunt chains: {len(_chains)} Find-at-actor-base packages -> "
              f"{sum(len(v) for v in _chains.values())} Follow links")
    plan_own_copies(by_type, writer, pack_plan.owner_quest.keys())
    print(f"  Conversation scenes planned: {plan_conversations(by_type, writer, pack_plan)}")
    _step_done('package plan')
    return (pack_plan, pack_ctx, _script_vars)


def _prescan_leveled_actors(by_type: dict, ctx, writer, _step_done):
    """Register leveled creature bases and build their ACHR shell NPCs.

    Every LVLC reachable from here is indexed -- this plugin's and its
    masters' -- because a dependent plugin can place a master's
    leveled creature.

    See: docs/commentary/tes5_import_pipeline.md#phase-0-ordering-constraints
    """
    from .actors.leveled_actors import build_leveled_actor_shells, register_from
    n_bases = register_from(by_type,
                            ctx.master_export if ctx is not None else None)
    n_lvl_achr = build_leveled_actor_shells(by_type, writer)
    print(f"  Leveled creature placements: {n_lvl_achr} REFR -> ACHR "
          f"via generated shell NPCs ({n_bases} LVLC bases known)")
    _step_done('leveled actor shells')


def _prescan_outfits_hair_skin(by_type: dict, ctx, export_dir: str, writer):
    """Load the item/outfit index, faction reactions, the hair plan, skin tones.

    Master exports are indexed throughout: a dependent plugin's actors
    wear their MASTER's hair and use their MASTER's races, so a
    plugin-only scan would leave every one of them on the fallback.

    See: docs/commentary/tes5_import_pipeline.md#phase-0-hair-and-skin-index-masters
    """
    from .actors.outfits import load_item_index
    load_item_index(by_type, ctx.master_export if ctx else None)

    from .record_types.actor_common import load_faction_player_reactions
    load_faction_player_reactions(by_type, ctx.master_export if ctx else None)

    try:
        from .actors import hair_variants
        from .record_types.npc import emit_master_hair_variants
        plan = hair_variants.load(getattr(ctx, 'export_dir', None) or export_dir)
        n_extra = emit_master_hair_variants(
            writer, ctx.master_export if ctx else None)
        print(f"  Hair variants: {sum(len(e['variants']) for e in plan.values())} "
              f"planned across {len(plan)} hair records, {n_extra} added to "
              f"masters' hairs")
    except Exception as _hair_exc:
        print(f"  WARNING: hair variant plan unavailable: {_hair_exc}")

    try:
        from .actors.npc_face_mapper import load_race_skin_tones, RACE_SKIN_RGB
        _skin_dirs = [getattr(ctx, 'export_dir', None) or export_dir]
        if ctx:
            _skin_dirs.extend(master_export_dirs(ctx))
        _skin_by_type = by_type.copy()
        _m_races = values_of(getattr(ctx, 'master_export', None), 'RACE')
        if _m_races:
            _skin_by_type['RACE'] = _m_races + (by_type.get('RACE') or [])
        _skin_by_type['NPC_'] = [*values_of(getattr(ctx, 'master_export', None), 'NPC_'), *(by_type.get('NPC_') or [])]
        load_race_skin_tones(_skin_by_type, _skin_dirs)
        print(f"  Race skin tones: {len(RACE_SKIN_RGB)} races resolved "
              f"from authored textures")
    except Exception as _skin_exc:
        print(f"  WARNING: race skin tone index unavailable: {_skin_exc}")
    n_worn = write_race_parts(getattr(ctx, 'export_dir', None) or export_dir, writer)
    if n_worn:
        print(f"  Race beards: {n_worn} head part(s) for races that wear one")
    n_races = build_races(by_type, writer)
    if n_races:
        print(f"  Fallout races: {n_races} written as races of their own")
    build_copied_races(by_type, writer)
    build_race_presets(by_type, writer)
    write_scripted_casts(by_type, writer)
    _measure_morrowind_heads(by_type, ctx, export_dir)


def _measure_morrowind_heads(by_type: dict, ctx, export_dir: str) -> None:
    """Measure the head and hair parts this plugin's Morrowind NPCs wear.

    See: docs/commentary/tes5_import_actors.md#morrowind-faces
    """
    npcs = [r for r in by_type.get('NPC_', []) if npc_face_morrowind.is_morrowind_face(r)]
    if not npcs:
        return
    dirs = [getattr(ctx, 'export_dir', None) or export_dir]
    if ctx:
        dirs.extend(master_export_dirs(ctx))
    started = time.time()
    n = npc_face_morrowind.load(npcs, dirs)
    print(f"  Morrowind faces: {n} head and hair parts measured for {len(npcs)} NPCs "
          f"in {time.time() - started:.1f}s")


def _apply_dobj_battle_override(battle, writer) -> None:
    """Override the master's DOBJ for our Battle music and the lockpick slots.

    The engine reaches combat music and the lockpicking minigame ONLY through
    these default objects, so a Battle MUSC nothing points at never plays and a
    converted lockpick nothing names is inert clutter.  LKPK/SKLK keep the
    master's own forms, which the item substitutions already redirect
    references to.  Every other entry is copied unchanged -- the same
    full-array override each official DLC ships.

    See: docs/commentary/tes5_import_pipeline.md#phase-0c-dobj-btms
    """
    try:
        from .base.equivalents import (
            build_DOBJ_override, DOBJ_BATTLE_MUSIC_TAG, DOBJ_ITEM_TAGS)
        from asset_convert.sources.skyrim_assets import find_skyrim_data
        _sk = find_skyrim_data()
        _esm = os.path.join(_sk, 'Skyrim.esm') if _sk else None
        if not (_esm and os.path.isfile(_esm)):
            print('  WARNING: Skyrim.esm not found; combat music '
                  'stays vanilla.')
            return
        _tags = dict(DOBJ_ITEM_TAGS)
        if battle:
            _tags[DOBJ_BATTLE_MUSIC_TAG] = battle
        _dobj = build_DOBJ_override(_tags, _esm)
        if _dobj:
            writer.add_record('DOBJ', _dobj[1])
            print('  Music: combat music bound to the converted Battle track')
            print('  Items: lockpick/skeleton key bound to the vanilla forms')
        else:
            print('  WARNING: master DOBJ has no overridable entry; '
                  'combat music stays vanilla.')
    except Exception as _de:
        print(f'  WARNING: DOBJ override failed: {_de}')


def _prescan_music_records(by_type: dict, writer, export_dir: str, plugin_out_dir: str, output_path: str):
    """Emit MUSC/MUST records and the DOBJ BTMS override.

    Must precede Phase 1: convert_REGN reads the enum->MUSC table for
    RDMO, and CELL/WRLD later read it for XCMO/ZNAM.  Combat music is
    reachable ONLY through DOBJ's BTMS default object.

    See: docs/commentary/tes5_import_pipeline.md#phase-0c-dobj-btms
    """
    try:
        from .record_types.music import (battle_music,
                                         build_music_records,
                                         load_music_manifest,
                                         master_music_types,
                                         write_battle_sidecar)
        from .record_types.common import (register_music_types,
                                          register_world_music)
        from .base.text_reader import get_formid as _gf, get_int as _gi
        register_world_music({
            _gf(_w, 'FormID'): _gi(_w, 'SNAM.Music', None)
            for _w in by_type.get('WRLD', [])
            if _gi(_w, 'SNAM.Music', None) is not None})
        _music_manifest = load_music_manifest(
            plugin_out_dir,
            export_dir=os.path.dirname(os.path.normpath(export_dir)),
            plugin=os.path.basename(output_path))
        _by_enum = master_music_types(writer)
        _own_battle = None
        if _music_manifest.get('tracks'):
            _plugin_name = _music_manifest.get('plugin') or os.path.basename(
                os.path.normpath(plugin_out_dir))
            _music = build_music_records(_music_manifest, writer, _plugin_name)
            for _fid, _b in _music['must']:
                writer.add_record('MUST', _b)
            for _fid, _b in _music['musc']:
                writer.add_record('MUSC', _b)
            _by_enum.update(_music['by_enum'])
            _own_battle = _music.get('battle')
            if _own_battle:
                _apply_dobj_battle_override(_own_battle, writer)
            print(f"  Music: {len(_music['must'])} MUST + "
                  f"{len(_music['musc'])} MUSC records "
                  f"({len(_music['by_enum'])} enum categories)")
        register_music_types(_by_enum)
        _battle = battle_music(_own_battle, writer)
        if _battle:
            write_battle_sidecar(_battle, writer, output_path)
    except Exception as e:
        print(f"  ERROR building music records: {e}")


def drop_author_deleted_records(all_records: list, ctx) -> list:
    """`all_records` without the plugin's OWN records the author deleted.

    There is nothing to remove for one of those, so converting it would emit a
    live record the author had thrown away -- and the export carries it as an
    empty stub, so it converts to a contentless REFR with no NAME.  An
    OVERRIDE is kept: a deleted override is meaningful and becomes a proper
    deletion stub.

    See: docs/commentary/tes5_import_pipeline.md#phase-0-ordering-constraints
    """
    if not all_records:
        return all_records
    keep = []
    dropped_deleted = 0
    for rec in all_records:
        if (int(rec.get('RecordFlags') or 0) & OVERRIDE_DELETED_FLAG
                and (ctx is None or ctx.master_record(rec) is None)):
            dropped_deleted += 1
            continue
        keep.append(rec)
    if not dropped_deleted:
        return all_records
    print(f"  Dropped {dropped_deleted} record(s) the author deleted "
          f"and that this plugin itself defines")
    return keep


def _reserve_formid_space(all_records: list, num_tes4_masters: int,
                          file_index: int, writer) -> int:
    """Reserve every authored id plus the chargen/conversation gaps.

    Derived ids are hashed across the plugin's whole id space, so an id a real
    record already owns must be blocked before anything calls `derive_formid`
    or a companion can land on top of one.  Only the plugin's OWN records
    constrain the next object id -- an override's low bytes belong to the
    master's id space.  Returns the highest own object id seen.

    See: docs/commentary/tes5_import_pipeline.md#reserved-ids-and-preflight
    """
    max_formid = 0
    for rec in all_records:
        fid_raw = int(rec.get('FormID', '0'), 16)
        if (fid_raw >> 24) & 0xFF != num_tes4_masters:
            continue
        low = fid_raw & 0x00FFFFFF
        if low > max_formid:
            max_formid = low
    writer.next_object_id = (file_index << 24) | (max_formid + 0x1000)
    writer.chargen_fid_base = (file_index << 24) | (max_formid + 0x800)
    reserved = set()
    for rec in all_records:
        fid_raw = int(rec.get('FormID', '0'), 16)
        if (fid_raw >> 24) & 0xFF == num_tes4_masters:
            reserved.add((file_index << 24) | (fid_raw & 0x00FFFFFF))
    reserved.update((file_index << 24) | (max_formid + 0x800 + k)
                    for k in range(0x800))
    from .dialogue.converter import CONV_FAKE_FID_BASE, CONV_FAKE_FID_COUNT
    reserved.update((file_index << 24) | (CONV_FAKE_FID_BASE + k)
                    for k in range(CONV_FAKE_FID_COUNT))
    writer.reserve_source_ids(reserved)
    return max_formid


def _open_import_run(masters, skip_types, output_path: str,
                     export_dir: str) -> tuple:
    """Resolve the run's masters, skip set, namespace and output paths.

    A per-plugin output dir is named after the plugin (`output/Oblivion.esm/`
    is a FOLDER), so given the folder we write `<folder>/<folder-name>` inside
    it.  Stale stage artifacts fail here, not fifteen pre-scans in.

    Returns (masters, all_skip, output_path, plugin_out_dir).

    See: docs/commentary/tes5_import_pipeline.md#reserved-ids-and-preflight
    See: docs/commentary/asset_convert_texture.md#per-game-asset-namespace
    """
    set_namespace(namespace_for(export_dir))
    set_borrowed(export_dir)
    if masters is None:
        masters = ['Skyrim.esm']
    all_skip = SKIP_TYPES | (skip_types or set())
    if os.path.isdir(output_path):
        output_path = os.path.join(
            output_path, os.path.basename(os.path.normpath(output_path)))
    begin_sidecar_run(output_path)
    plugin_out_dir = os.path.dirname(output_path)
    from .base.artifact_schema import preflight_artifacts
    preflight_artifacts(export_dir)
    set_cloud_bank_output(plugin_out_dir)
    _begin_worldspace_chain(output_path, export_dir)
    return masters, all_skip, output_path, plugin_out_dir


def _new_plugin_writer(masters: list, is_esm: bool, export_dir: str):
    """A fresh PluginWriter, with the per-plugin registries reset.

    `book_models` holds every distinct BOOK model in the plugin so
    `convert_BOOK` resolves inventory-art basenames through the same
    collision-aware map the asset side uses: two BOOK models can share a leaf
    filename across directories, and only the whole-plugin view can tell which
    one keeps the bare name.  `book_roots` are the asset trees a BOOK model's
    source mesh may live in: this plugin's, then its masters'.

    See: docs/commentary/tes5_import_pipeline.md#phase-0-ordering-constraints
    """
    WELL_KNOWN_PROPERTIES.clear()
    from .base.equivalents import VOICE_TYPE_MAP
    VOICE_TYPE_MAP.clear()
    VTYP_EDID_BY_FID.clear()
    writer = PluginWriter(masters=masters, is_esm=is_esm,
                          description="Converted from TES4 by tes4_export")
    writer.export_dir = export_dir
    writer.book_roots = [str(assets_for(d)) for d in
                         [export_dir] + master_export_dirs(writer)]
    from .record_types.sound import set_sound_source_dir
    set_sound_source_dir(str(assets_for(export_dir)))
    try:
        from asset_convert.ui.book_inam import distinct_book_models
        writer.book_models = distinct_book_models(export_dir)
    except Exception as exc:
        print(f"  [book INAM] model list unavailable ({exc}); using leaf names")
        writer.book_models = []
    return writer


def _attach_fallout_scripts(by_type: dict, ctx) -> None:
    """The shared scripts a Fallout plugin's water sources and talking activators carry beside their own."""
    if is_fallout_export(by_type):
        attach_water_sources(by_type, getattr(ctx, 'master_export', None))
        attach_talker_scripts(by_type, parting_scenes())


def _run_prescans(st: ImportState, all_records: list, num_new_masters: int,
                  export_dir: str, _step_done) -> None:
    """Phase 0: every pre-scan, in order, filling `st` with what records read.

    See: docs/commentary/tes5_import_pipeline.md#phase-0-ordering-constraints
    """
    by_type, ctx, writer = st.by_type, st.ctx, st.writer
    _register_run_tables(by_type, ctx, writer)
    _prescan_special_records(by_type, ctx, writer, export_dir, _step_done)
    if is_fallout_export(by_type):
        create_objective_globals(writer, by_type)
        set_objective_mirrors(objective_mirrors(by_type))
    st.npc_to_vtyp = _prescan_npc_voice_map(by_type, ctx, writer,
                                            num_new_masters, _step_done)
    st.unlock_plan, st.unlock_globals, _SC = _prescan_unlock_plan(
        by_type, ctx, writer, st.num_tes4_masters, _step_done)
    _prescan_force_greets(by_type, ctx, writer, _SC)
    st.chargen_plan = _prescan_menu_records(by_type, writer, _SC, _step_done, export_dir, ctx)
    st.fid_to_edid = _prescan_fid_to_edid(all_records, ctx, _step_done)
    st.xref = _prescan_cross_ref_graph(all_records, ctx, export_dir, _step_done)
    st.xref.greetings = GreetingIndex(by_type)
    WELL_KNOWN_PROPERTIES.update(plan_scripted_greetings(writer, by_type, st.xref,
                                                         getattr(ctx, 'master_index', None)))
    _prescan_effect_families(by_type, ctx, writer, export_dir)
    _prescan_item_ui(st, export_dir)
    plan_crime(by_type, ctx, writer, export_dir, st.plugin_out_dir,
               st.output_path, st.output_root)
    place_npc_markers(by_type, writer, st.num_tes4_masters)
    write_idle_table(st.output_path)
    lists = _prescan_forced_lists(ctx, writer) if any(by_type.get(sig) for sig in _PACKAGE_READERS) else ({}, False)
    print(f"  Packages that continue during combat: " + str(load_continue_in_combat(
        writer, masters_then_own(by_type, getattr(ctx, 'master_export', None), 'PACK'),
        frozenset(get_formid(r, 'FormID') for r in by_type.get('PACK', [])), getattr(ctx, 'master_index', None))))
    plan_spawned_shells(by_type, writer)
    _scpt_master_export = _prescan_script_plans(by_type, ctx, st.xref,
                                                st.fid_to_edid, export_dir,
                                                _step_done)
    _attach_fallout_scripts(by_type, ctx)
    _prescan_magic_effects(by_type, ctx, writer, st.xref, st.fid_to_edid,
                           _scpt_master_export, _step_done, export_dir)
    _prescan_vendor_trainer(by_type, ctx, writer, export_dir,
                            os.path.basename(st.output_path), st.num_tes4_masters, _step_done)
    _prescan_mesh_caches(export_dir, st.plugin_out_dir, _step_done)
    create_recipes(writer, by_type, getattr(ctx, 'master_export', None))
    _prescan_furniture_and_actors(by_type, ctx, writer, export_dir, _step_done, st)
    st.pack_plan, st.pack_ctx, st._script_vars = _prescan_package_plan(
        by_type, ctx, writer, st.fid_to_edid, _step_done, lists)
    _attach_pack_xref(st, by_type, ctx)
    _prescan_leveled_actors(by_type, ctx, writer, _step_done)
    _prescan_outfits_hair_skin(by_type, ctx, export_dir, writer)


def import_plugin(export_dir: str, output_path: str, masters: list = None,
                  is_esm: bool = True, skip_types: set = None,
                  output_root: str = None):
    """
    Main import entry point. Reads exports and writes a TES5 plugin.

    `output_root` holds the converted masters at <root>/<Master>/<Master>.  It
    is required when the plugin has TES4 masters — its overrides are merged
    against them — and defaults to the parent of this plugin's output folder.

    See: docs/commentary/tes5_import_pipeline.md#phase-0-ordering-constraints
    """
    masters, all_skip, output_path, plugin_out_dir = _open_import_run(
        masters, skip_types, output_path, export_dir)

    _phase_t = time.time()

    def _phase_done(label: str):
        nonlocal _phase_t
        now = time.time()
        print(f"  Phase: {label} ({now - _phase_t:.1f}s)")
        _phase_t = now

    _step_t = time.time()

    def _step_done(label: str):
        nonlocal _step_t
        now = time.time()
        if now - _step_t >= 1.0:
            print(f"    Phase: {label} ({now - _step_t:.1f}s)")
        _step_t = now

    if output_root is None and masters_from_export_header(export_dir):
        output_root = os.path.dirname(plugin_out_dir) or '.'
    masters, num_tes4_masters, ctx = open_masters(
        export_dir, with_weather_masters(masters, export_dir), output_root)
    set_weather_masters(masters)
    all_records, by_type = _read_export(export_dir, ctx, all_skip)
    _phase_done('parse export text')

    writer = _new_plugin_writer(masters, is_esm, export_dir)
    num_new_masters = _bind_formid_space(all_records, by_type, masters,
                                         num_tes4_masters, ctx, writer)

    st = ImportState(all_skip=all_skip, output_path=output_path,
                     plugin_out_dir=plugin_out_dir,
                     num_tes4_masters=num_tes4_masters, ctx=ctx,
                     output_root=output_root, by_type=by_type, writer=writer)
    _run_prescans(st, all_records, num_new_masters, export_dir, _step_done)
    _phase_done('pre-scans')

    _prescan_music_records(by_type, writer, export_dir,
                           plugin_out_dir, output_path)
    run_record_phases(st, export_dir, _phase_done, skip_types)
    return run_finalize_phases(st, export_dir, _phase_done, is_esm)


def main():
    parser = argparse.ArgumentParser(
        description="TES5 Import — Convert TES4 exports to Skyrim SE plugin"
    )
    parser.add_argument("export_dir", help="Directory containing per-type export .txt files")
    parser.add_argument("-o", "--output", required=True, help="Output .esm/.esp path")
    parser.add_argument("-m", "--masters", nargs="+", default=["Skyrim.esm"],
                        help="Master files (default: Skyrim.esm)")
    parser.add_argument("--esp", action="store_true", help="Create ESP instead of ESM")
    parser.add_argument("--skip", nargs="+", default=[],
                        help="Additional record types to skip")

    args = parser.parse_args()

    if not os.path.isdir(args.export_dir):
        print(f"Error: Export directory not found: {args.export_dir}", file=sys.stderr)
        sys.exit(1)

    import_plugin(
        export_dir=args.export_dir,
        output_path=args.output,
        masters=args.masters,
        is_esm=not args.esp,
        skip_types=set(args.skip),
    )


def _repair_null_land_formids(by_type: dict, own_index: int,
                              max_formid: int) -> None:
    """Give a LAND with FormID 00000000 an id of its own, in place.

    Not a defensive check — real plugins ship them. ElsweyrAnequina.esp has 7
    LAND records whose FormID is literally 0x00000000 (verified by reading the
    ORIGINAL Oblivion .esp, so this is the mod's own data and not an export
    defect); Oblivion.esm and Tamriel.esp have none. Oblivion tolerated it
    because it reaches a cell's landscape through the cell's children group
    rather than by id.

    We cannot. The conversion caches converted land as {FormID: bytes} and
    pops by that key, so every null-id LAND collapses onto key 0: the first
    cell to ask consumes the single entry and the other six get nothing.

    THE ID MUST BE UNIQUE ACROSS THE WHOLE PLUGIN, NOT JUST ACROSS LAND.
    Skyrim's form table is keyed by FormID alone with no per-signature
    namespace, so an id that is free among landscapes but taken by some other
    record is still a duplicate. The previous attempt reused the parent CELL's
    own id verbatim (a cell owns at most one LAND, so it looked unique) and
    shipped 7 LAND records whose FormID equalled their CELL's — measured in the
    built output, `0201C2A8` was both the cell at (-7,-32) and its landscape.
    Only one form per id survives loading, the CELL won, and the landscape
    never became a form at all: terrain blank and missing in-game while the
    cell's placed references — which have ids of their own — still rendered.
    An even earlier attempt OR'd in 0x0F000000 to dodge collisions, which put
    the records at load-order index 0x10 where no plugin exists, so the engine
    could not resolve them either.

    The ids come from the RESERVED GAP above the plugin's highest real FormID,
    which `import_plugin` opens as `max_formid + 0x1000` and nothing else ever
    occupies: real records stop at or below max_formid, companions start above
    the gap. Taking them from the TOP of that gap downward keeps them clear of
    both ends.

    These ids are assigned POSITIONALLY (a counter walking down the gap in
    export order), which is the one place the converter still keys an id on
    something other than authored data: inserting a null-id LAND would
    renumber the ones after it. Hashing the parent CELL instead would fix that
    but MOVES ALL 7 EXISTING IDS in ElsweyrAnequina.esp, so it is deliberately
    NOT done — the drift costs more than the fragility. Do not "fix" this
    without deciding to renumber.
    """
    lands = by_type.get('LAND') or []
    nulls = [r for r in lands
             if not (r.get('FormID') or '').strip().strip('0')]
    if not nulls:
        return

    taken = set()
    for recs in by_type.values():
        for rec in recs:
            try:
                fid = int((rec.get('FormID') or '0').strip(), 16)
            except ValueError:
                continue
            if (fid >> 24) & 0xFF == own_index:
                taken.add(fid & 0xFFFFFF)

    index = (own_index & 0xFF) << 24
    # Top of the reserved gap, walking down. 0x1000 wide, and a plugin has at
    nxt = max_formid + 0xFFF
    floor = max_formid + 1
    fixed = 0
    for rec in nulls:
        if not (rec.get('ParentCELL') or '').strip().strip('0'):
            continue
        while nxt in taken and nxt >= floor:
            nxt -= 1
        if nxt < floor:
            print(f"  WARNING: ran out of reserved FormIDs for null-id LAND; "
                  f"{len(nulls) - fixed} record(s) left unrepaired")
            break
        taken.add(nxt)
        rec['FormID'] = '%08X' % (index | nxt)
        nxt -= 1
        fixed += 1
    if fixed:
        print(f"  Repaired {fixed} LAND record(s) shipped with a null FormID "
              f"(reserved ids above {max_formid:06X})")
