"""The model a converted arrow's projectile flies as.

See: docs/commentary/asset_convert_arrows.md#flight-mesh
"""

from asset_convert.character.arrow_meshes import flight_path, is_quiver_arrow_nif

from ..base.actor_triggers import mesh_is
from .common import get_str, prefix_path

#: Ammo models, lower case, whose source mesh is an Oblivion-format arrow; built by index_arrow_models.
_ARROW_MODELS: set = set()


def index_arrow_models(ammo_records: list, mesh_roots: list) -> int:
    """Record which models of these AMMO records get a flight mesh; returns the count."""
    _ARROW_MODELS.clear()
    models = {get_str(rec, 'Model.MODL').lower() for rec in ammo_records} - {''}
    _ARROW_MODELS.update(model for model in models if mesh_is(is_quiver_arrow_nif, model, mesh_roots))
    return len(_ARROW_MODELS)


def projectile_model(rec: dict) -> str:
    """The output model of an AMMO record's projectile: the arrow alone, else the ammo's own model."""
    model = get_str(rec, 'Model.MODL')
    return prefix_path(flight_path(model) if model.lower() in _ARROW_MODELS else model)
