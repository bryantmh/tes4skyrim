"""Trigger volumes: meshes that are nothing but a trigger phantom, and their twin only actors touch.

See: docs/commentary/asset_convert_collision.md#actor-trigger-twin
"""

import io
import os

from asset_convert.nif.nifcore import NifFormat

#: Source and Skyrim layer that touches everything that moves, spells and arrows included.
LAYER_TRIGGER = 12

#: Skyrim's layer for its own trigger boxes: it touches character controllers, never a spell or an arrow.
LAYER_ACTOR_ZONE = 22

_TWIN_SUFFIX = '_actorzone'

_EDITOR_MARKER = b'editormarker'


def twin_path(path: str) -> str:
    """The path of a trigger volume's actor-only twin."""
    stem, ext = os.path.splitext(path)
    return stem + _TWIN_SUFFIX + ext


def _phantoms(data) -> list:
    return [b for b in data.blocks if isinstance(b, NifFormat.bhkSimpleShapePhantom)]


def is_trigger_volume(data) -> bool:
    """True when the mesh draws nothing in game, holds no rigid body and every phantom is on the trigger layer."""
    phantoms = _phantoms(data)
    if not phantoms or any(int(p.havok_col_filter.layer) != LAYER_TRIGGER for p in phantoms):
        return False
    return not any(isinstance(b, NifFormat.bhkRigidBody)
                   or isinstance(b, NifFormat.NiGeometry) and not bytes(b.name).lower().startswith(_EDITOR_MARKER)
                   for b in data.blocks)


def is_trigger_volume_nif(blob: bytes) -> bool:
    """`is_trigger_volume` for a NIF's bytes."""
    if b'bhkSimpleShapePhantom' not in blob:
        return False
    data = NifFormat.Data()
    data.read(io.BytesIO(blob))
    return is_trigger_volume(data)


def write_actor_twin(data, dst_path: str) -> bool:
    """Write a converted trigger volume's twin on the actor-zone layer beside `dst_path`; `data` is left as it was."""
    if not is_trigger_volume(data):
        return False
    phantoms = _phantoms(data)
    for phantom in phantoms:
        phantom.havok_col_filter.layer = LAYER_ACTOR_ZONE
    with open(twin_path(dst_path), 'wb') as f:
        data.write(f)
    for phantom in phantoms:
        phantom.havok_col_filter.layer = LAYER_TRIGGER
    return True
