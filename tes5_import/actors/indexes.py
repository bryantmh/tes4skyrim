"""Phase 0e2-0f: the per-run indexes every actor and creature pass reads.

Door sounds, sound identity, FO3/FNV template flattening and the generated
creature races all have to be in place before any record is converted, and each
depends on the ones above it: a stub that has not taken its model from TPLT yet
earns no generated race, and a creature with no race gets one by name.

Extracted from import_plugin, which is over the size the code rules allow.

See: docs/commentary/tes5_import_falloutnv_actors.md
"""

from asset_convert.character.ear_cover import EarCover
from asset_convert.game_paths import borrowed_roots
from core.plugin_masters import master_dirs
from output_layout import assets_for

from ..base.bed_cells import open_bed_cells
from ..base.constants import FALLOUT_KEY_LEVEL
from ..base.master_export import values_of
from ..base.actor_triggers import index_actor_triggers
from ..base.obstacles import index_obstacles
from ..base.path_floors import index_path_floors
from ..base.scripted_locks import index_scripted_locks
from .creature_races import build_creature_races
from .starts_dead import index_starts_dead
from ..record_types.actors_falloutnv import flatten_actor_templates
from ..record_types.common import reset_emitted_regions
from ..record_types.items import load_door_model_sounds
from ..record_types.loose_bodies import index_loose_bodies
from ..record_types.sound import (load_soun_identity, reset_sound_descriptors,
                                 reset_soun_identity)
from ..record_types.impact_falloutnv import flatten_blast_areas
from ..record_types.projectile_falloutnv import index_gun_projectiles
from .junk_gun_falloutnv import attach_junk_guns
from ..record_types.weapon_mod_falloutnv import add_modded_weapons
from ..record_types.reference_falloutnv import index_convertible_records
from ..record_types.equipment import load_ear_cover
from ..record_types.race_falloutnv import register_races
from ..packages.aliases import masters_then_own
from ..record_types.world_falloutnv import is_fallout_source, register_fallout_source, register_terminal_locks
from ..record_types.world_morrowind import (persist_script_named_refs, register_held_lights,
                                            register_tes3_locks)
from ..record_types.arrow_flight import index_arrow_models
from ..record_types.moved_twins import register_moved_twins
from ..record_types.script_moved import register_script_moved_statics
from ..registry import IMPORT_DISPATCH, SKIP_TYPES, SPECIAL_TYPES


def _load_door_sounds(by_type: dict, export_dir: str) -> None:
    """Lift door open/close sounds the MESH authors onto SNAM/ANAM."""
    load_door_model_sounds(str(assets_for(export_dir) / 'meshes'), by_type)


def _mesh_roots(export_dir: str) -> list:
    """The mesh trees a model of this plugin may lie in: its own, its masters', then the borrowed ones."""
    return ([str(assets_for(d) / 'meshes') for d in [export_dir] + master_dirs(export_dir)]
            + [str(r) for r in borrowed_roots('meshes')])


def _index_mesh_twins(by_type: dict, export_dir: str, master_export: dict) -> None:
    """Find the activators and arrows that take a mesh twin; their meshes may be a master's."""
    n_triggers = index_actor_triggers(by_type, master_export, _mesh_roots(export_dir))
    if n_triggers:
        print(f'  Mesh twins: {n_triggers} trigger box(es) only an actor sets off or idle trap volume(s)')
    n_arrows = index_arrow_models(by_type.get('AMMO', []), _mesh_roots(export_dir))
    if n_arrows:
        print(f'  Mesh twins: {n_arrows} arrow(s) with a flight mesh')


def _load_sound_identity(by_type: dict, master_export: dict) -> None:
    """Reset the per-run sound state and index every SOUN in scope."""
    reset_sound_descriptors()
    reset_soun_identity()
    load_soun_identity(values_of(master_export, 'SOUN'))
    load_soun_identity(by_type.get('SOUN', []))


def _register_moved_statics(by_type: dict, export_dir: str, writer) -> None:
    """Find the STATs a script moves: a base moved everywhere becomes an MSTT, one moved in places gets a twin."""
    n_moved = register_script_moved_statics(by_type, export_dir)
    if n_moved:
        print(f'  Script-moved statics: {n_moved} STAT base(s) written as MSTT')
    n_twins = register_moved_twins(by_type, export_dir, writer, _mesh_roots(export_dir))
    if n_twins:
        print(f'  Movable twins: {n_twins} placement(s) and activator(s) a script moves')


def _register_source_rules(by_type: dict, export_dir: str, master_export: dict, writer) -> None:
    """Record the source game and its per-run rules: Fallout races, TES3 locks, named refs, held
    lights, script-moved statics."""
    register_fallout_source(by_type)
    flatten_blast_areas(by_type)
    n_terminals = register_terminal_locks(masters_then_own(by_type, master_export, 'TERM'))
    if n_terminals:
        print(f'  FO3/FNV terminals: {n_terminals} locked base(s) lock their placements')
    register_races(by_type, master_export)
    load_ear_cover(EarCover(export_dir, _mesh_roots(export_dir)))
    n_locks = register_tes3_locks(by_type, export_dir, master_export)
    if n_locks:
        print(f'  TES3 door locks: {n_locks} exit-only lock(s) dropped')
    n_named = persist_script_named_refs(by_type, export_dir, master_export)
    if n_named:
        print(f'  TES3 script-named refs: {n_named} placement(s) made persistent')
    n_held = register_held_lights(by_type, export_dir, master_export)
    if n_held:
        print(f'  TES3 held lights: {n_held} base(s) whose placements turn back from the hand pose')
    n_loose = index_loose_bodies(by_type, master_export)
    if n_loose:
        print(f'  Loose bodies: {n_loose} disabled placement(s) fall once enabled')
    _register_moved_statics(by_type, export_dir, writer)


def _index_guns(by_type: dict, writer, master_export: dict) -> int:
    """The projectile index of the ammo, how many; and the hoppers of the guns that throw junk."""
    count = index_gun_projectiles(by_type, master_export)
    attach_junk_guns(by_type, writer)
    return count


def build_actor_indexes(by_type: dict, writer, export_dir: str, ctx,
                        step_done, out_root: str = None) -> None:
    """Populate every actor and creature index, in dependency order; `out_root` holds the converted outputs."""
    master_export = ctx.master_export if ctx else None

    _load_door_sounds(by_type, export_dir)
    step_done('door mesh sounds')
    _index_mesh_twins(by_type, export_dir, master_export)

    _load_sound_identity(by_type, master_export)
    reset_emitted_regions(ctx)
    _register_source_rules(by_type, export_dir, master_export, writer)
    modded = add_modded_weapons(writer, by_type, master_export)
    if modded:
        print(f'  FNV weapon mods: {modded} modded guns')
    index_convertible_records(by_type, IMPORT_DISPATCH.keys() | SPECIAL_TYPES, SKIP_TYPES, master_export)
    n_ammo = _index_guns(by_type, writer, master_export)
    if n_ammo:
        print(f'  FO3/FNV gun projectiles: {n_ammo} ammo type(s) indexed')

    n_tplt = flatten_actor_templates(by_type, master_export)
    if n_tplt:
        print(f'  FO3/FNV actor templates: {n_tplt} stub(s) took their '
              f'model, name or AI data from TPLT')

    n_dead = index_starts_dead(by_type, master_export)
    if n_dead:
        print(f'  Starts Dead: {n_dead} placed corpse(s) with a 0 health pool')
    n_beds = open_bed_cells(by_type, master_export)
    if n_beds:
        print(f'  Bed cells: {n_beds} no-wait cell(s) with a bed can be slept in')
    n_obstacles = index_obstacles(by_type, master_export)
    if n_obstacles:
        print(f'  Navmesh obstacles: {n_obstacles} script(s) only ever disable their own object')
    n_floors = index_path_floors(by_type, _mesh_roots(export_dir))
    if n_floors:
        print(f'  Path floors: {n_floors} path-toggling base(s) carry people and cut no navmesh')
    n_locked = index_scripted_locks(by_type, master_export, FALLOUT_KEY_LEVEL if is_fallout_source() else 0)
    if n_locked:
        print(f'  Scripted locks: {n_locked} door(s) a script locks stay passable to the AI')

    build_creature_races(by_type, writer, export_dir, master_export, out_root)
    step_done('creature races')
