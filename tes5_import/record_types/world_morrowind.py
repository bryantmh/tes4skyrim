"""Morrowind-specific placed-reference conversion.

TES3 locks the door face the player activates; TES4 and TES5 lock the doorway,
resolving the lock through the teleport pair.  A TES3 pair locked on its
interior face alone is therefore passable inward in Morrowind and sealed in
both directions here.

TES3 simulates no physics, so every placed item holds the pose its author gave
it; each ref ships with Skyrim's Don't Havok Settle flag.

A script reaches a named reference in any cell, so each one a script names
ships persistent.

A held light's model is turned for Skyrim's hand, so its placements turn back,
and each placement holds still until hit or grabbed.

See: docs/commentary/tes5_import_world.md#tes3-exit-only-door-locks
See: docs/commentary/tes5_import_world.md#tes3-dont-havok-settle
See: docs/commentary/tes5_import_world.md#tes3-script-named-refs-persist
"""

import math
from itertools import chain

from asset_convert.character.held_light_morrowind import held_light_models, held_light_rotation
from asset_convert.character.wearable_plan import norm_model_path
from core.plugin_masters import master_dirs, masters_from_export_header
from script_convert.pipeline import build_vmad_object_script
from ..base.master_export import values_of
from ..base.writer import pack_subrecord
from ..dialogue.morrowind_placements import first_placements, script_named_ids
from core.plugin_masters import is_tes3_export
from .common import get_float, get_formid, get_int
from .world_falloutnv import is_fallout_source

#: REFR record flag: the ref is not settled by Havok when its cell loads.
REFR_DONT_HAVOK_SETTLE = 0x20000000

#: Placement record flag: the ref stays in memory while its cell is unloaded.
REFR_PERSISTENT = 0x400

#: How far OpenMW lifts a placed actor before tracing it down onto its floor (World::adjustPosition).
ACTOR_DROP_LIFT = 20.0

#: The record types a placement exports as.
_PLACEMENT_TYPES = ('REFR', 'ACHR', 'ACRE')

#: The base record types of a placed actor.
_ACTOR_BASE_TYPES = ('NPC_', 'CREA')

#: Placed refs whose authored TES3 lock is exit-only; see register_tes3_locks.
_EXIT_ONLY_LOCKS: set = set()

#: True while converting a TES3 source; set once per plugin at import start.
_IS_TES3_SOURCE: list = []

#: Base FormIDs (upper-case hex) whose model is a turned held light; see register_held_lights.
_HELD_LIGHT_BASES: set = set()

#: Static script (extends vanilla defaultDisableHavokOnLoad) holding its ref at the editor pose until hit or grabbed.
HOLD_SCRIPT = 'TES4_HoldOnLoad'


def _scoped(by_type: dict, master_export: dict, sig: str):
    """Every `sig` record in scope: the masters' plus this plugin's own."""
    if master_export:
        own = {get_formid(rec, 'FormID') for rec in by_type.get(sig, [])}
        yield from (rec for rec in values_of(master_export, sig)
                    if get_formid(rec, 'FormID') not in own)
    yield from by_type.get(sig, [])


def _interior_cells(records) -> set:
    """FormIDs of the CELL records flagged interior (DATA bit 0)."""
    return {get_formid(rec, 'FormID') for rec in records
            if get_int(rec, 'DATA.Flags') & 1}


def _teleport_doors(records) -> dict:
    """`{ref FormID: (partner FormID, parent CELL, locked, keyed)}`."""
    out = {}
    for rec in records:
        partner = get_formid(rec, 'XTEL.Door')
        if not partner:
            continue
        out[get_formid(rec, 'FormID')] = (
            partner, get_formid(rec, 'ParentCELL'),
            get_int(rec, 'XLOC.Level', -1) >= 0,
            bool(get_formid(rec, 'XLOC.Key')))
    return out


def register_tes3_locks(by_type: dict, export_dir: str,
                        master_export: dict = None) -> int:
    """Index the exit-only door locks this run must drop; returns the count.

    CLEARS first and fills only for a TES3 source -- the set is module state a
    later plugin in the same run would inherit.  A lock qualifies when its pair
    is locked on ONE face, that face is interior, and it has no key.  Masters'
    refs are indexed too; an unpaired lock is left alone.

    See: docs/commentary/tes5_import_world.md#tes3-exit-only-door-locks
    """
    _EXIT_ONLY_LOCKS.clear()
    _IS_TES3_SOURCE.clear()
    if not is_tes3_export(export_dir):
        return 0
    _IS_TES3_SOURCE.append(True)
    interiors = _interior_cells(_scoped(by_type, master_export, 'CELL'))
    doors = _teleport_doors(_scoped(by_type, master_export, 'REFR'))
    for fid, (partner, cell, locked, keyed) in doors.items():
        if not locked or keyed or cell not in interiors:
            continue
        other = doors.get(partner)
        if other is not None and not other[2]:
            _EXIT_ONLY_LOCKS.add(fid)
    return len(_EXIT_ONLY_LOCKS)


def _scripted_actor_bases(by_type: dict, master_export: dict) -> set:
    """FormIDs of the actor bases, masters' included, with a local script."""
    return {get_formid(rec, 'FormID') for sig in _ACTOR_BASE_TYPES
            for rec in _scoped(by_type, master_export, sig) if get_formid(rec, 'SCRI')}


def persist_script_named_refs(by_type: dict, export_dir: str, master_export: dict = None) -> int:
    """Flag Persistent each placement a script can act on: the one each id this plugin's scripts name
    resolves to (the refs table's, `first_placements`), and every actor whose base has a local script;
    returns how many changed.

    OpenMW reaches a named reference in any cell; Skyrim keeps only a persistent one in memory while its
    cell is unloaded, and frees a disabled non-persistent actor under its own pending disable.
    See: docs/commentary/tes5_import_world.md#tes3-script-named-refs-persist
    """
    if not is_tes3_export(export_dir):
        return 0
    own = len(masters_from_export_header(export_dir))
    named = first_placements(export_dir, own, script_named_ids(export_dir))
    targets = {ref.upper() for ref in named.values()}
    scripted = _scripted_actor_bases(by_type, master_export)
    changed = 0
    for sig in _PLACEMENT_TYPES:
        for rec in by_type.get(sig, []):
            flags = get_int(rec, 'RecordFlags')
            hit = rec.get('FormID', '').upper() in targets or get_formid(rec, 'NAME') in scripted
            if hit and not flags & REFR_PERSISTENT:
                rec['RecordFlags'] = str(flags | REFR_PERSISTENT)
                changed += 1
    return changed


def register_held_lights(by_type: dict, export_dir: str, master_export: dict = None) -> int:
    """Index the bases whose model is a Morrowind held light, turned for the hand; returns the count.

    CLEARS first; the models come from every TES3 export in scope, this one
    and its masters, and a base of any type naming one qualifies.
    See: docs/commentary/asset_convert_armor.md#morrowind-held-lights
    """
    _HELD_LIGHT_BASES.clear()
    if not is_tes3_export(export_dir):
        return 0
    models = held_light_models(export_dir).union(*map(held_light_models, master_dirs(export_dir)))
    own = ((rec.get('FormID', ''), rec) for recs in by_type.values() for rec in recs)
    for fid, rec in chain((master_export or {}).items(), own):
        if fid and norm_model_path(rec.get('Model.MODL', '')) in models:
            _HELD_LIGHT_BASES.add(fid.upper())
    return len(_HELD_LIGHT_BASES)


def placement_angles(rec: dict) -> tuple:
    """A placement's (RotX, RotY, RotZ); a held-light base's turned back so the world sees Morrowind's pose.

    The model carries `held_light_rotation` R, so the placement becomes M @ R.
    The import is deferred: navmesh.world imports record_types.world, which imports this module.
    See: docs/commentary/asset_convert_armor.md#morrowind-held-lights
    """
    angles = tuple(get_float(rec, axis) for axis in ('RotX', 'RotY', 'RotZ'))
    if (rec.get('NAME', '') or '').upper() not in _HELD_LIGHT_BASES:
        return angles
    from ..navmesh.world import rot_matrix
    p = (rot_matrix(*angles) @ held_light_rotation()).T
    if abs(p[2, 0]) < 1.0 - 1e-9:
        return (math.atan2(p[2, 1], p[2, 2]), math.asin(-p[2, 0]), math.atan2(p[1, 0], p[0, 0]))
    return 0.0, math.asin(-max(-1.0, min(1.0, p[2, 0]))), math.atan2(-p[0, 1], p[1, 1])


def held_light_vmad(rec: dict) -> bytes:
    """VMAD holding a held light's placement where its author hung it until hit or grabbed; b'' otherwise.

    See: docs/commentary/asset_convert_armor.md#morrowind-held-lights
    """
    if (rec.get('NAME', '') or '').upper() not in _HELD_LIGHT_BASES:
        return b''
    return pack_subrecord('VMAD', build_vmad_object_script(HOLD_SCRIPT, value_props={'havokOnZKey': ('bool', True)}))


def tes3_lock_state() -> tuple:
    """`(is_tes3, exit-only FormIDs, held-light bases)` for replay into a pool worker."""
    return bool(_IS_TES3_SOURCE), frozenset(_EXIT_ONLY_LOCKS), frozenset(_HELD_LIGHT_BASES)


def set_tes3_lock_state(state: tuple) -> None:
    """Replay `tes3_lock_state` in a child; without it no worker drops a lock or turns a light."""
    is_tes3, locks, *held = state or (False, ())
    _IS_TES3_SOURCE.clear()
    if is_tes3:
        _IS_TES3_SOURCE.append(True)
    _EXIT_ONLY_LOCKS.clear()
    _EXIT_ONLY_LOCKS.update(locks)
    _HELD_LIGHT_BASES.clear()
    _HELD_LIGHT_BASES.update(*held)


def is_tes3_source() -> bool:
    """True when this run's source plugin is Morrowind."""
    return bool(_IS_TES3_SOURCE)


def resting_refr_flags(flags: int) -> int:
    """REFR record `flags`, plus Don't Havok Settle for a game whose items rest as placed: Morrowind, FO3 and FNV.

    See: docs/commentary/tes5_import_world.md#tes3-dont-havok-settle
    """
    return flags | REFR_DONT_HAVOK_SETTLE if is_tes3_source() or is_fallout_source() else flags


def actor_placement_z(z: float) -> float:
    """A placed actor's Z: a Morrowind source's lifted so it drops onto its floor."""
    return z + ACTOR_DROP_LIFT if is_tes3_source() else z


def lock_is_exit_only(rec: dict) -> bool:
    """Whether this REFR's authored lock seals only the way out of a cell."""
    return get_formid(rec, 'FormID') in _EXIT_ONLY_LOCKS
