"""A weather's authored precipitation model as Skyrim's camera-attached visual effect.

Oblivion draws a weather's `Model.MODL` particle NIF around the camera. Skyrim
draws precipitation two ways: a shader particle system (WTHR MNAM, an SPGD) and
a visual effect (WTHR NNAM, an RFCT whose ARTO rides the camera). A model of
mesh particles (rain streaks) keeps the vanilla SPGD standing in for it; any
other model becomes the weather's visual effect.

See: docs/commentary/tes5_import_weather.md#precipitation-models
"""

import ntpath
import os
import struct

from asset_convert.game_paths import find_nocase
from asset_convert.sources import source_files
from ..base.text_reader import get_str
from ..base.writer import pack_obnd, pack_record, pack_string_subrecord, pack_subrecord
from .common import prefix_path

#: RFCT DATA flags every vanilla camera-attached weather effect writes: Attach to Camera | Inherit Rotation.
CAMERA_FLAGS = 0x06
#: ARTO DNAM art type vanilla's FXCameraAttach art objects write (Magic Hit Effect).
ART_TYPE = 1
#: The NIF block type of mesh particles, which Skyrim's shader precipitation stands in for.
MESH_PARTICLES = b'NiMeshParticleSystem'
#: OBND vanilla's FXCameraAttach art objects write: the whole int16 range.
CAMERA_BOUNDS = (-32768, -32768, -32768, 32767, 32767, 32767)

_state = {'roots': ()}
#: {model, lower case: whether its source NIF is mesh particles, None when no root holds it}.
_kinds: dict = {}
#: {model, lower case: RFCT FormID} of the effects this plugin has written.
_written: dict = {}


def begin(mesh_roots) -> None:
    """Start a plugin: the source mesh trees (its own, its masters', its borrowed owners') models are read from."""
    _state['roots'] = tuple(str(r) for r in mesh_roots)
    _kinds.clear()
    _written.clear()


def _mesh_particles(model: str):
    """Whether `model`'s source NIF is mesh particles; None when no source tree holds it."""
    key = model.lower()
    if key not in _kinds:
        rel = model.replace('/', chr(92))
        path = next((p for p in (find_nocase(r, rel, kind=source_files.exists)
                                 for r in _state['roots']) if p), None)
        _kinds[key] = MESH_PARTICLES in source_files.read_bytes(path) if path else None
    return _kinds[key]


def shader_precipitation(rec: dict) -> bool:
    """Whether the weather's precipitation is Skyrim's shader (an SPGD): no model, an unread one, or mesh particles."""
    model = get_str(rec, 'Model.MODL')
    return not model or _mesh_particles(model) is not False


def visual_effect(rec: dict, writer) -> int:
    """The RFCT carrying the weather's model on the camera, written once per model; 0 when it has none."""
    model = get_str(rec, 'Model.MODL')
    if writer is None or shader_precipitation(rec):
        return 0
    key = model.lower()
    if key not in _written:
        art, effect = writer.derive_formid('WTHR_ARTO', key), writer.derive_formid('WTHR_RFCT', key)
        stem = f'TES4{os.path.splitext(ntpath.basename(model))[0]}Precipitation{effect & 0xFFFFFF:06X}'
        writer.add_record('ARTO', pack_record('ARTO', art, 0, (
            pack_string_subrecord('EDID', stem + 'Art') + pack_obnd(*CAMERA_BOUNDS)
            + pack_string_subrecord('MODL', prefix_path(model))
            + pack_subrecord('DNAM', struct.pack('<I', ART_TYPE)))))
        writer.add_record('RFCT', pack_record('RFCT', effect, 0, (
            pack_string_subrecord('EDID', stem + 'Effect')
            + pack_subrecord('DATA', struct.pack('<3I', art, 0, CAMERA_FLAGS)))))
        _written[key] = effect
    return _written[key]
