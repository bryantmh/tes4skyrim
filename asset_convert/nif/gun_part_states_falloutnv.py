"""FO3/FNV gun parts' other tracks: what an actor clip shows, hides, lights, fades or scrolls on a weapon's `##`
nodes and shapes, as entries of the part's NiControllerSequence.

See: docs/commentary/asset_convert_falloutnv.md#gun-part-states
"""

import struct
from dataclasses import dataclass, replace

import numpy as np

from asset_convert.havok.gun_vocabulary_falloutnv import PART_PREFIX
from asset_convert.havok.kf_decode import SPLINE_DEGREE, eval_bspline
from asset_convert.nif.morphs import add_vis_entry
from asset_convert.nif.nif_flags import TT_SCALE_U, TT_SCALE_V, TT_TRANSLATE_U, TT_TRANSLATE_V
from asset_convert.nif.nifcore import NifFormat
from asset_convert.nif.sequences import (MANAGED_CONTROLLER_FLAGS, MATERIAL_COLOR_EMISSIVE, SHADER_ALPHA_VAR,
                                         SHADER_COLOR_EMISSIVE, TEX_TRANSFORM_VARS, managed)
from asset_convert.nif.uv_transform import axes, base_map, shader_offset
from asset_convert.sources import source_files

#: Emissive-multiple float variable, (lighting, effect). See: docs/commentary/asset_convert_shader.md#ob-enums
_EMISSIVE_MULT_VAR = (11, 0)
#: Source controller type -> the kind of state it drives; a type absent here has no carried counterpart.
_KINDS = {b'NiVisController': 'vis', b'BSMaterialEmittanceMultController': 'mult', b'NiAlphaController': 'alpha',
          b'NiMaterialColorController': 'color', b'NiTextureTransformController': 'uv'}
#: NiTextureTransformController entry id -> texture operation, base-map slot only.
_UV_OPS = {b'0-0-TT_TRANSLATE_U': TT_TRANSLATE_U, b'0-0-TT_TRANSLATE_V': TT_TRANSLATE_V,
           b'0-0-TT_SCALE_U': TT_SCALE_U, b'0-0-TT_SCALE_V': TT_SCALE_V}
#: Texture axis -> its (translate, scale) operations.
_AXIS_OPS = ((TT_TRANSLATE_U, TT_SCALE_U), (TT_TRANSLATE_V, TT_SCALE_V))
#: nif.xml KeyType: linear and quadratic keys.
_LINEAR, _QUADRATIC = 1, 2
#: A compressed control point's full range.
_SHORT_RANGE = 32767.0
#: An interpolator pose at or below this means "read the keys".
_NO_POSE = -1e30
#: kf path -> [PartState], per process.
_STATES = {}


# ---------------------------------------------------------------------------
# One track
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class PartState:
    """One track: `node`'s state of `kind` (a texture operation for a scroll) at `times`, one row of `values` each."""

    node: str
    kind: object
    times: np.ndarray
    values: np.ndarray

    def cut(self, start: float, stop: float):
        """The track from `start` to `stop` seconds, rebased to 0."""
        inside = self.times[(self.times > start) & (self.times < stop)]
        times = np.concatenate([[start], inside, [stop]])
        return replace(self, times=times - start, values=self.at(times))

    def at(self, times) -> np.ndarray:
        """The values at `times`: a visibility holds its last key, anything else runs straight to the next."""
        if self.kind == 'vis':
            last = np.clip(np.searchsorted(self.times, times, side='right') - 1, 0, len(self.times) - 1)
            return self.values[last]
        return np.stack([np.interp(times, self.times, column) for column in self.values.T], axis=1)

    def held(self):
        """The first moment's state, unchanging."""
        return replace(self, values=np.repeat(self.values[:1], len(self.values), axis=0))


# ---------------------------------------------------------------------------
# Reading a clip
# ---------------------------------------------------------------------------


def _row(value) -> list:
    """A key's value as a list of floats."""
    return [value.x, value.y, value.z] if hasattr(value, 'x') else [float(value)]


def _spline_controls(interp) -> np.ndarray:
    """The control points of a compressed float or point curve, (N, C); empty for one without a curve."""
    if isinstance(interp, NifFormat.NiBSplineCompPoint3Interpolator):
        raw = list(interp.unknown_floats)
        handle, width = struct.unpack('<I', struct.pack('<f', raw[3]))[0], 3
        bias, reach = raw[4], raw[5]
    else:
        handle, width, bias, reach = int(interp.offset), 1, interp.bias, interp.multiplier
    if interp.spline_data is None or interp.basis_data is None or handle >= 0xFFFF:
        return np.empty((0, width))
    count = int(interp.basis_data.num_control_points)
    points = list(interp.spline_data.short_control_points)[handle:handle + count * width]
    return np.array(points, dtype=np.float64).reshape(-1, width) / _SHORT_RANGE * reach + bias


def _spline_curve(interp, times: np.ndarray) -> tuple:
    """(times, values) of a compressed curve sampled at the clip's `times`."""
    controls = _spline_controls(interp)
    start, stop = float(interp.start_time), float(interp.stop_time)
    if not len(controls):
        return times[:0], controls
    along = (np.clip(times, start, stop) - start) / max(stop - start, 1e-6)
    return times, eval_bspline(controls, along * (len(controls) - SPLINE_DEGREE))


def _smooth(keys, times: np.ndarray) -> np.ndarray:
    """Quadratic keys sampled at `times`: a cubic Hermite between neighbors, the end keys held outside."""
    at = np.array([k.time for k in keys])
    value = np.array([_row(k.value) for k in keys])
    ahead = np.array([_row(k.forward) for k in keys])
    behind = np.array([_row(k.backward) for k in keys])
    i = np.clip(np.searchsorted(at, times, side='right') - 1, 0, len(keys) - 2)
    s = np.clip((times - at[i]) / np.maximum(at[i + 1] - at[i], 1e-6), 0.0, 1.0)[:, None]
    return (value[i] * (2 * s**3 - 3 * s**2 + 1) + ahead[i] * (s**3 - 2 * s**2 + s)
            + value[i + 1] * (3 * s**2 - 2 * s**3) + behind[i + 1] * (s**3 - s**2))


def _lean(times: np.ndarray, values: np.ndarray) -> tuple:
    """(times, values) without the samples that repeat both neighbors."""
    if len(times) < 3:
        return times, values
    same = np.abs(np.diff(values, axis=0)).max(axis=1) < 1e-5
    keep = np.concatenate([[True], ~(same[:-1] & same[1:]), [True]])
    return times[keep], values[keep]


def _pose(interp) -> list:
    """The constant value of an interpolator without keys as one row, [] when it has none."""
    if isinstance(interp, NifFormat.NiBoolInterpolator):
        return [float(interp.bool_value)] if int(interp.bool_value) in (0, 1) else []
    value = next((getattr(interp, name) for name in ('float_value', 'point_3_value') if hasattr(interp, name)), None)
    row = [] if value is None else _row(value)
    return row if row and row[0] > _NO_POSE else []


def _keyed_curve(interp, times: np.ndarray) -> tuple:
    """(times, values) of a keyed interpolator, or its constant pose; empty when it holds neither."""
    group = getattr(getattr(interp, 'data', None), 'data', None)
    keys = list(group.keys) if group is not None and group.num_keys else []
    if len(keys) > 1 and int(group.interpolation) == _QUADRATIC:
        grid = np.union1d(times, [k.time for k in keys])
        return grid, _smooth(keys, grid)
    if keys:
        return np.array([k.time for k in keys]), np.array([_row(k.value) for k in keys], dtype=np.float64)
    pose = _pose(interp)
    return (times[:1], np.array([pose])) if pose else (times[:0], np.empty((0, 1)))


def _kind_of(cb):
    """The state a controlled block drives, None for a transform or one with no Skyrim counterpart."""
    kind = _KINDS.get(bytes(cb.controller_type))
    if kind == 'uv':
        return _UV_OPS.get(bytes(cb.variable_1))
    return None if kind == 'color' and bytes(cb.variable_1) != b'SELF_ILLUM' else kind


def _read_state(cb, start: float, times: np.ndarray):
    """The PartState of one controlled block, None when it carries none."""
    kind, node = _kind_of(cb), bytes(cb.node_name).decode('latin-1')
    if kind is None or cb.interpolator is None or not node.startswith(PART_PREFIX):
        return None
    spline = type(cb.interpolator).__name__.startswith('NiBSplineComp')
    at, values = _lean(*(_spline_curve if spline else _keyed_curve)(cb.interpolator, times))
    return PartState(node, kind, at - start, values) if len(at) else None


def _read_states(kf: str, times: np.ndarray) -> list:
    """The PartStates of the file's first sequence."""
    data = NifFormat.Data()
    with source_files.open_binary(kf) as f:
        data.read(f)
    seq = next((root for root in data.roots if isinstance(root, NifFormat.NiControllerSequence)), None)
    if seq is None:
        return []
    start = float(seq.start_time)
    states = (_read_state(cb, start, times + start) for cb in seq.controlled_blocks)
    return [state for state in states if state is not None]


def clip_states(kf: str, times: np.ndarray) -> list:
    """Every PartState of a source clip's `##` nodes (cached), curves sampled at the clip's 0-based `times`."""
    if kf not in _STATES:
        raw = source_files.read_bytes(kf)
        _STATES[kf] = _read_states(kf, times) if any(kind in raw for kind in _KINDS) else []
    return _STATES[kf]


# ---------------------------------------------------------------------------
# Writing onto the converted mesh
# ---------------------------------------------------------------------------


def _shader(shape):
    """The Skyrim shader property of a shape, or None."""
    return next((p for p in getattr(shape, 'bs_properties', []) or []
                 if isinstance(p, (NifFormat.BSLightingShaderProperty, NifFormat.BSEffectShaderProperty))), None)


def _chain(block):
    """Every controller on a block."""
    ctrl = block.controller
    while ctrl is not None:
        yield ctrl
        ctrl = ctrl.next_controller


def _controller_kind(ctrl):
    """The state a source controller takes from a clip, None for one with no counterpart."""
    kind = _KINDS.get(type(ctrl).__name__.encode('ascii'))
    if kind == 'uv':
        return ctrl.operation if ctrl.texture_slot == 0 else None
    return None if kind == 'color' and int(ctrl.target_color) != MATERIAL_COLOR_EMISSIVE else kind


def source_parts(src_path: str) -> dict:
    """{name: (kinds of state it takes from a clip, its base-map TexDesc)} of the source mesh's `##` nodes and shapes.

    A track drives only what the mesh authors a controller of its type for (`NiControllerSequence::StoreTargets`,
    @fnv 0x00a32c70). See: docs/commentary/asset_convert_falloutnv.md#gun-part-states
    """
    data = NifFormat.Data()
    with source_files.open_binary(src_path) as f:
        data.read(f)
    out = {}
    for block in (b for root in data.roots for b in root.tree() if isinstance(b, NifFormat.NiAVObject)):
        name = bytes(block.name).decode('latin-1')
        if name.startswith(PART_PREFIX):
            owners = [block, *(prop for prop in block.properties if prop is not None)]
            out.setdefault(name, ({_controller_kind(c) for owner in owners for c in _chain(owner)} - {None},
                                  base_map(block.properties)))
    return out


def part_targets(root, parts: dict, states: list) -> dict:
    """{name: (block, its shader, its source base map)} for the mesh's nodes and shapes `states` name."""
    named, found = {s.node for s in states}, {}
    for block in root.tree():
        name = bytes(getattr(block, 'name', b'') or b'').decode('latin-1')
        if name in named and isinstance(block, NifFormat.NiAVObject):
            found.setdefault(name, (block, _shader(block), parts[name][1]))
    return found


def _uv_curves(states: list, desc) -> list:
    """[(operation, times, values)] of one shape's Skyrim scale and offset curves from its animated operations."""
    by_op = {s.kind: s for s in states}
    out = []
    for (move, size), (scale, translate, center, is_max) in zip(_AXIS_OPS, axes(desc)):
        moving = [by_op[op] for op in (move, size) if op in by_op]
        if not moving:
            continue
        times = np.unique(np.concatenate([s.times for s in moving]))
        scales = by_op[size].at(times) if size in by_op else np.full((len(times), 1), scale)
        shifts = by_op[move].at(times) if move in by_op else np.full((len(times), 1), translate)
        out += [(size, times, scales), (move, times, shader_offset(scales, shifts, center, is_max))]
    return out


def _fill_keys(group, times, values, store) -> None:
    """Linear keys at `times`, each written by `store(key, row)`."""
    group.interpolation, group.num_keys = _LINEAR, len(times)
    group.keys.update_size()
    for key, time, row in zip(group.keys, times, values):
        key.time = float(time)
        store(key, row)


def _float_curve(times, values):
    """A NiFloatInterpolator over linear keys."""
    def store(key, row):
        """One value on one key."""
        key.value = float(row[0])
    interp = NifFormat.NiFloatInterpolator()
    interp.float_value, interp.data = float(values[0][0]), NifFormat.NiFloatData()
    _fill_keys(interp.data.data, times, values, store)
    return interp


def _color_curve(times, values):
    """A NiPoint3Interpolator over linear keys, no channel below 0."""
    def store(key, row):
        """One color on one key."""
        key.value.x, key.value.y, key.value.z = (max(float(v), 0.0) for v in row)
    interp = NifFormat.NiPoint3Interpolator()
    interp.data = NifFormat.NiPosData()
    _fill_keys(interp.data.data, times, values, store)
    return interp


def _shader_controller(shader, color: bool, variable: int):
    """The shader's one controller of `variable`, which every sequence shares, made when absent."""
    owner = 'Effect' if isinstance(shader, NifFormat.BSEffectShaderProperty) else 'Lighting'
    cls = getattr(NifFormat, f'BS{owner}ShaderProperty{"Color" if color else "Float"}Controller')
    field = 'type_of_controlled_color' if color else 'type_of_controlled_variable'
    ctrl = shader.controller
    while ctrl is not None:
        if isinstance(ctrl, cls) and int(getattr(ctrl, field)) == variable:
            return ctrl
        ctrl = ctrl.next_controller
    ctrl = managed(cls(), shader, MANAGED_CONTROLLER_FLAGS)
    setattr(ctrl, field, variable)
    ctrl.next_controller, shader.controller = shader.controller, ctrl
    return ctrl


def _add_shader_entry(seq, name: str, shader, variables: tuple, interp) -> None:
    """Appends the entry that drives a shader's variable, `variables` naming it as (lighting, effect)."""
    effect = isinstance(shader, NifFormat.BSEffectShaderProperty)
    ctrl = _shader_controller(shader, isinstance(interp, NifFormat.NiPoint3Interpolator), variables[effect])
    seq.num_controlled_blocks += 1
    seq.controlled_blocks.update_size()
    cb = seq.controlled_blocks[seq.num_controlled_blocks - 1]
    cb.node_name, cb.priority = name.encode('latin-1'), 0
    cb.property_type = b'BSEffectShaderProperty' if effect else b'BSLightingShaderProperty'
    cb.controller_type = type(ctrl).__name__.encode('ascii')
    cb.variable_1 = str(variables[effect]).encode('ascii')
    cb.interpolator, cb.controller = interp, ctrl


def _add_shader_states(seq, name: str, shader, desc, states: list) -> None:
    """Appends one shape's glow, fade and scroll entries."""
    for op, times, values in _uv_curves(states, desc):
        _add_shader_entry(seq, name, shader, TEX_TRANSFORM_VARS[op], _float_curve(times, values))
    for state in states:
        if state.kind == 'color':
            _add_shader_entry(seq, name, shader, SHADER_COLOR_EMISSIVE, _color_curve(state.times, state.values))
        elif state.kind in ('mult', 'alpha'):
            variables = _EMISSIVE_MULT_VAR if state.kind == 'mult' else SHADER_ALPHA_VAR
            _add_shader_entry(seq, name, shader, variables, _float_curve(state.times, state.values))


def add_states(seq, states: list, targets: dict) -> None:
    """Appends the entries of one sequence's states to it."""
    for name, (block, shader, desc) in targets.items():
        own = [s for s in states if s.node == name]
        for state in own:
            if state.kind == 'vis':
                shown = state.values[:, 0] > 0.5
                add_vis_entry(seq, block, bool(shown[0]), state.times[1:][shown[1:] != shown[:-1]].tolist())
        if own and shader is not None:
            _add_shader_states(seq, name, shader, desc, own)
