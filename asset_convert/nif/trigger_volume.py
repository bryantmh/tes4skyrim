"""Mesh twins on another collision layer: trigger boxes only actors touch, trap volumes nothing touches.

See: docs/commentary/asset_convert_collision.md#actor-trigger-twin
See: docs/commentary/asset_convert_collision.md#idle-trap-twin
"""

import io
import os

from asset_convert.nif.nifcore import NifFormat

#: Source and Skyrim layer that touches everything that moves, spells and arrows included.
LAYER_TRIGGER = 12

#: Skyrim's layer for its own trigger boxes: it touches character controllers, never a spell or an arrow.
LAYER_ACTOR_ZONE = 22

#: Root string extra of a Morrowind-format mesh whose twin stops the living alone, neither corpses nor arrows.
LIVING_ONLY_EXTRA = 'rglivingonly'

#: The trap and cloud-trap layers, the same in both games: an actor's contact makes a trap entry in the engine.
TRAP_LAYERS = frozenset({14, 16})

#: Skyrim's layer that touches nothing.
LAYER_NONCOLLIDABLE = 15

_ACTOR_SUFFIX = '_actorzone'

_IDLE_SUFFIX = '_idletrap'

_EDITOR_MARKER = b'editormarker'


def _suffixed(path: str, suffix: str) -> str:
    stem, ext = os.path.splitext(path)
    return stem + suffix + ext


def twin_path(path: str) -> str:
    """The path of a trigger volume's actor-only twin."""
    return _suffixed(path, _ACTOR_SUFFIX)


def idle_trap_path(path: str) -> str:
    """The path of the twin whose trap volumes touch nothing."""
    return _suffixed(path, _IDLE_SUFFIX)


def twin_source(path: str) -> str:
    """The path of the mesh a twin's `path` was made from; any other path as it is."""
    stem, ext = os.path.splitext(path)
    return stem.removesuffix(_ACTOR_SUFFIX).removesuffix(_IDLE_SUFFIX) + ext


def _phantoms(data) -> list:
    return [b for b in data.blocks if isinstance(b, NifFormat.bhkSimpleShapePhantom)]


def _trap_phantoms(data) -> list:
    return [p for p in _phantoms(data) if int(p.havok_col_filter.layer) in TRAP_LAYERS]


def is_trigger_volume(data) -> bool:
    """True when the mesh draws nothing in game, holds no rigid body and every phantom is on the trigger layer."""
    phantoms = _phantoms(data)
    if not phantoms or any(int(p.havok_col_filter.layer) != LAYER_TRIGGER for p in phantoms):
        return False
    return not any(isinstance(b, NifFormat.bhkRigidBody)
                   or isinstance(b, NifFormat.NiGeometry) and not bytes(b.name).lower().startswith(_EDITOR_MARKER)
                   for b in data.blocks)


def _nif_passes(test, blob: bytes) -> bool:
    """`test` of a NIF's parsed bytes; False without a phantom."""
    if b'bhkSimpleShapePhantom' not in blob:
        return False
    data = NifFormat.Data()
    data.read(io.BytesIO(blob))
    return bool(test(data))


def is_trigger_volume_nif(blob: bytes) -> bool:
    """`is_trigger_volume` for a NIF's bytes."""
    return _nif_passes(is_trigger_volume, blob)


def stops_the_living_nif(blob: bytes) -> bool:
    """True when the source NIF asks for a twin that stops the living alone."""
    return LIVING_ONLY_EXTRA.encode() in blob


def has_trap_volume_nif(blob: bytes) -> bool:
    """True when the NIF holds a phantom on a trap layer."""
    return _nif_passes(_trap_phantoms, blob)


def _write_on_layer(data, phantoms: list, layer: int, path: str) -> None:
    """Write `data` to `path` with `phantoms` (or bodies) on `layer`; `data` is left as it was."""
    authored = [int(p.havok_col_filter.layer) for p in phantoms]
    for phantom in phantoms:
        phantom.havok_col_filter.layer = layer
    with open(path, 'wb') as f:
        data.write(f)
    for phantom, own in zip(phantoms, authored):
        phantom.havok_col_filter.layer = own


def write_actor_twin(data, dst_path: str) -> bool:
    """Write a converted trigger volume's twin on the actor-zone layer beside `dst_path`."""
    if not is_trigger_volume(data):
        return False
    _write_on_layer(data, _phantoms(data), LAYER_ACTOR_ZONE, twin_path(dst_path))
    return True


def write_living_only_twin(data, dst_path: str) -> None:
    """Write a converted mesh's twin with its bodies on the actor-zone layer; the navmesh reads the mesh itself."""
    bodies = [b for root in data.roots for b in root.tree() if isinstance(b, NifFormat.bhkRigidBody)]
    _write_on_layer(data, bodies, LAYER_ACTOR_ZONE, twin_path(dst_path))


def write_idle_trap_twin(data, dst_path: str) -> bool:
    """Write a converted mesh's twin with its trap volumes on the non-colliding layer beside `dst_path`."""
    phantoms = _trap_phantoms(data)
    if not phantoms:
        return False
    _write_on_layer(data, phantoms, LAYER_NONCOLLIDABLE, idle_trap_path(dst_path))
    return True
