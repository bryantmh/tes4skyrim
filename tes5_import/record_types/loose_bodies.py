"""Placed pieces that fall once a script enables them: Skyrim loads a dynamic body asleep, Oblivion awake.

See: docs/commentary/asset_convert_collision.md#a-loose-body-enabled-in-the-air
"""

from script_convert.pipeline import build_vmad_object_script

from ..base.mesh_bounds import get_mesh_physics_flags
from ..base.writer import pack_subrecord
from ..overrides.ref_state import INITIALLY_DISABLED
from .common import get_int, get_str, prefix_path
from .world_falloutnv import is_fallout_source

#: The static script that starts the piece falling when it loads.
FALL_SCRIPT = 'TES4_LooseBody'

#: The `physics_flags_from_data` bit of a mesh with a free simulated body.
_SIMULATED = 1

#: {base FormID (upper-case hex): lowercase mesh key} of every activator and static with a model.
_MODELS = {}


def index_loose_bodies(by_type: dict, master_export: dict = None) -> int:
    """Index a TES4 source's activator and static models; returns how many disabled placements carry a loose body."""
    _MODELS.clear()
    if is_fallout_source():
        return 0
    masters = [r for r in (master_export or {}).values() if r.get('Signature') in ('ACTI', 'STAT')]
    for rec in masters + by_type.get('ACTI', []) + by_type.get('STAT', []):
        model = get_str(rec, 'Model.MODL')
        if model:
            _MODELS[get_str(rec, 'FormID').upper()] = prefix_path(model).lower().replace(chr(92), '/')
    return sum(map(_falls, by_type.get('REFR', [])))


def _falls(rec: dict) -> bool:
    """Whether a REFR starts disabled and its mesh holds a free simulated body."""
    key = _MODELS.get(get_str(rec, 'NAME').upper()) if get_int(rec, 'RecordFlags') & INITIALLY_DISABLED else None
    return bool(key and get_mesh_physics_flags(key) & _SIMULATED)


def loose_body_vmad(rec: dict) -> bytes:
    """VMAD starting a loose piece's fall when the game enables it; b'' for any other placement."""
    return pack_subrecord('VMAD', build_vmad_object_script(FALL_SCRIPT)) if _falls(rec) else b''
