"""Which converted meshes a PLACED FIXTURE record names.

Morrowind's `NC`/`NCC`/`NCO` root extra means "actors do not collide with
this", not "this has no physics": OpenMW still builds the shape and only
downgrades it to `CollisionType_VisualOnly`
(`references/openmw/apps/openmw/mwphysics/physicssystem.cpp:423`). Skyrim has
no such collision class, so honoring the flag means shipping no body at all.
That is right for scenery and wrong for anything carriable, because Morrowind
picks an item up through its REFERENCE while Skyrim picks it up through its
collision -- a bodyless MISC/APPA could never be looted.

So the flag is honored only for the record types that are placed fixtures.
The record type is the authored answer to "is this scenery?"; a mesh no
fixture record names keeps its body whatever extras it carries.
See: docs/commentary/asset_convert_nif.md#morrowind-collision
"""

import os
from pathlib import Path

from asset_convert.character.wearable_plan import BASE, iter_records, norm_model_path
from tes5_import.record_types.script_moved import moved_models, twin_models

#: Records for objects the world places; a carriable LIGH is an item too (clutter_plan) and keeps its body.
FIXTURE_TYPES = ('STAT.txt', 'ACTI.txt', 'LIGH.txt', 'CONT.txt', 'DOOR.txt')

#: Fixture sub-map key inside the wearable plan; norm_model_path never emits it.
FIXTURE_KEY = '*fixture_models*'

#: The fixtures Morrowind animates from an `x<model>.kf` -- OpenMW's `useAnim()` classes.
ANIMATED_TYPES = ('ACTI.txt', 'LIGH.txt', 'CONT.txt', 'DOOR.txt')

#: Animated-fixture sub-map key inside the wearable plan.
ANIMATED_KEY = '*animated_models*'

#: Script-moved-static sub-map key inside the wearable plan.
MOVED_KEY = '*moved_models*'

#: Sub-map key of the meshes that take a movable twin.
SHARED_MOVED_KEY = '*shared_moved_models*'


def fixture_model_ids(export_dir, types=FIXTURE_TYPES, field='FormID') -> dict:
    """Map placed-fixture record `field` (FormID or EditorID) -> mesh-relative NIF path."""
    out = {}
    export_dir = Path(export_dir)
    for type_file in types:
        for rec in iter_records(export_dir / type_file):
            model = rec.get('Model.MODL', '').strip()
            if model:
                out[rec.get(field, '')] = norm_model_path(model)
    return out


def build_fixture_models(export_dir) -> set:
    """Every mesh-relative NIF path a placed-fixture record names."""
    return set(fixture_model_ids(export_dir).values())


def add_plain_forms(plan: dict) -> None:
    """Ask for the plain form of each worn mesh a fixture of `plan` names too, such as a cuirass on show.

    See: docs/commentary/asset_convert_armor.md#a-worn-mesh-on-show
    """
    for model in plan[FIXTURE_KEY] & plan.keys():
        plan[model] |= BASE


def build_animated_models(export_dir) -> set:
    """Every mesh-relative NIF path an ACTI, LIGH, CONT or DOOR record names."""
    return set(fixture_model_ids(export_dir, ANIMATED_TYPES).values())


def build_moved_models(export_dir) -> set:
    """Every mesh-relative NIF path of a STAT base a script moves (written as MSTT by the import).

    See: docs/commentary/asset_convert_collision.md#script-moved-stat-mstt
    """
    return {norm_model_path(model) for model in moved_models(str(export_dir))}


def build_shared_moved_models(export_dir, mesh_roots: list) -> set:
    """Every mesh-relative NIF path whose base takes a movable twin, the mesh in one of `mesh_roots`.

    See: docs/commentary/asset_convert_collision.md#moved-twin
    """
    return {norm_model_path(model) for model in twin_models(str(export_dir), mesh_roots)}


def _fixture_key(plan: dict, src_path, meshes_root):
    """The source NIF's mesh-relative path when a fixture names it, else None."""
    if not plan:
        return None
    try:
        rel = os.path.relpath(str(src_path), str(meshes_root))
    except (ValueError, TypeError):
        return None
    key = norm_model_path(rel)
    return key if key in plan.get(FIXTURE_KEY, ()) else None


_LATCH = [None]


def latch_fixture_model(plan: dict, src_path, meshes_root) -> None:
    """Record the (key, plan) of the NIF about to convert when it is scenery."""
    key = _fixture_key(plan, src_path, meshes_root)
    _LATCH[0] = (key, plan) if key else None


def mesh_is_fixture() -> bool:
    """Whether the NIF being converted is named by a placed-fixture record."""
    return _LATCH[0] is not None


def mesh_uses_anim() -> bool:
    """Whether the NIF being converted is named by a record Morrowind animates."""
    latched = _LATCH[0]
    return latched is not None and latched[0] in latched[1].get(ANIMATED_KEY, ())


def mesh_is_moved() -> bool:
    """Whether the NIF being converted is a STAT base a script moves."""
    latched = _LATCH[0]
    return latched is not None and latched[0] in latched[1].get(MOVED_KEY, ())


def mesh_takes_moved_twin() -> bool:
    """Whether a record names the NIF being converted through its movable twin."""
    latched = _LATCH[0]
    return latched is not None and latched[0] in latched[1].get(SHARED_MOVED_KEY, ())


def latched_fixture():
    """(mesh-relative path, plan) of the fixture being converted, or None."""
    return _LATCH[0]
