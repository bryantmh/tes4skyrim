"""Decode Oblivion .kf animations into uniformly-sampled bone tracks.

Handles both interpolator families found in the TES4 corpus:
  - NiTransformInterpolator + NiTransformData (plain keyframes)
  - NiBSplineCompTransformInterpolator / NiBSplineTransformInterpolator
    (B-spline compressed — the MAJORITY of creature/actor animation data)

The B-spline control points lie off-curve, so the curve is evaluated, mirroring
NifSkope's glcontroller.cpp exactly: degree 3, clamped integer knot vector,
Cox–de Boor recursion, parameter v = (time - start) / (stop - start) * (n_ctrl - degree).

Output is a DecodedClip of per-bone tracks sampled at a fixed fps, ready for
retarget-free HKX writing (the converted skeleton keeps Oblivion bone names).
See: docs/commentary/asset_convert_animation.md#kf-decode
"""

import argparse
import math
import os
from dataclasses import dataclass, field
from typing import Optional

import numpy as np

from asset_convert.nif.nifcore import NifFormat
from asset_convert.sources import source_files

#: NIF "no static value" marker (-FLT_MAX).
SENTINEL = -3.0e38
SPLINE_DEGREE = 3
DEFAULT_FPS = 30.0

#: NiControllerSequence cycle types.
CYCLE_LOOP = 0
CYCLE_REVERSE = 1
CYCLE_CLAMP = 2


# ---------------------------------------------------------------------------
# Decoded clip types
# ---------------------------------------------------------------------------

@dataclass
class BoneTrack:
    """Uniformly sampled local transform channels for one target node; a None channel holds the rest pose."""
    bone: str
    #: (S, 3), S = len(DecodedClip.times).
    translations: Optional[np.ndarray] = None
    #: (S, 4) w,x,y,z unit quaternions.
    rotations: Optional[np.ndarray] = None
    #: (S,).
    scales: Optional[np.ndarray] = None
    #: The controlled block's blend priority: where two sequences drive one node, the higher plays.
    priority: int = 0


@dataclass
class DecodedClip:
    """One NiControllerSequence sampled at a fixed rate, times 0-based."""
    name: str
    duration: float
    cycle_type: int
    frequency: float
    #: (S,) sample times.
    times: np.ndarray = field(default_factory=lambda: np.zeros(0))
    #: [BoneTrack].
    tracks: list = field(default_factory=list)
    #: [(time, str)].
    text_keys: list = field(default_factory=list)
    #: [(bone, reason)].
    skipped_blocks: list = field(default_factory=list)
    #: [(bone, float array of 1.0 shown / 0.0 hidden)]: the raw visibility curves, never bone tracks.
    vis_tracks: list = field(default_factory=list)


# ---------------------------------------------------------------------------
# B-spline evaluation (NifSkope glcontroller.cpp algorithm)
# ---------------------------------------------------------------------------

def knots(n_ctrl: int, degree: int = SPLINE_DEGREE) -> np.ndarray:
    """Clamped integer knot vector: 0 repeated, ramp, end repeated."""
    t = degree + 1
    n = n_ctrl - 1
    u = np.empty(n + t + 1, dtype=np.float64)
    for j in range(n + t + 1):
        if j < t:
            u[j] = 0
        elif j <= n:
            u[j] = j - t + 1
        else:
            u[j] = n - t + 2
    return u


def basis_weights(n_ctrl: int, v: float, u: np.ndarray,
                  degree: int = SPLINE_DEGREE) -> np.ndarray:
    """Cox–de Boor basis weights for all control points at parameter v.

    Bottom-up equivalent of NifSkope's recursive blend(); same zero-division
    guards and the same half-open [u_k, u_k+1) base case. The scalar reference
    that `basis_rows` reproduces bit for bit.
    """
    t = degree + 1
    n = n_ctrl - 1
    b = np.zeros(n + t, dtype=np.float64)
    for k in range(n + t):
        b[k] = 1.0 if (u[k] <= v < u[k + 1]) else 0.0
    for order in range(2, t + 1):
        nb = np.zeros(n + t, dtype=np.float64)
        for k in range(n + t + 1 - order):
            d1 = u[k + order - 1] - u[k]
            d2 = u[k + order] - u[k + 1]
            val = 0.0
            if d1 != 0.0:
                val += (v - u[k]) / d1 * b[k]
            if d2 != 0.0:
                val += (u[k + order] - v) / d2 * b[k + 1]
            nb[k] = val
        b = nb
    return b[:n_ctrl]


def basis_rows(n_ctrl: int, v: np.ndarray, u: np.ndarray, degree: int = SPLINE_DEGREE) -> np.ndarray:
    """`basis_weights` for every parameter in `v` at once, (S, n_ctrl), with its arithmetic per element.

    See: docs/commentary/asset_convert_animation.md#kf-decode
    """
    t = degree + 1
    m = n_ctrl - 1 + t
    col = v[:, None]
    b = ((u[:m] <= col) & (col < u[1:m + 1])).astype(np.float64)
    with np.errstate(divide='ignore', invalid='ignore'):
        for order in range(2, t + 1):
            k = m + 1 - order
            d1 = u[order - 1:order - 1 + k] - u[:k]
            d2 = u[order:order + k] - u[1:k + 1]
            val = np.zeros((len(v), k))
            val = np.where(d1 != 0.0, val + (col - u[:k]) / d1 * b[:, :k], val)
            val = np.where(d2 != 0.0, val + (u[order:order + k] - col) / d2 * b[:, 1:k + 1], val)
            nb = np.zeros((len(v), m))
            nb[:, :k] = val
            b = nb
    return b[:, :n_ctrl]


def eval_bspline(ctrl: np.ndarray, v_params: np.ndarray,
                 degree: int = SPLINE_DEGREE) -> np.ndarray:
    """Evaluate a clamped uniform cubic B-spline at each parameter value.

    ctrl: (N, C) control points; v_params in [0, N - degree]; returns (S, C).
    A parameter at or past the end is exactly the last control point (NifSkope's end clamp).
    """
    n_ctrl = ctrl.shape[0]
    if n_ctrl == 1:
        return np.repeat(ctrl, len(v_params), axis=0)
    v_params = np.asarray(v_params, dtype=np.float64)
    rows = basis_rows(n_ctrl, v_params, knots(n_ctrl, degree), degree)
    clamped = v_params >= float(n_ctrl - degree)
    out = np.empty((len(v_params), ctrl.shape[1]), dtype=np.float64)
    for i in range(len(v_params)):
        out[i] = ctrl[-1] if clamped[i] else rows[i].copy() @ ctrl
    return out


# ---------------------------------------------------------------------------
# Interpolator sampling
# ---------------------------------------------------------------------------

def _is_sentinel(*vals) -> bool:
    """True when any value is the 'no static value' marker."""
    return any(v < SENTINEL for v in vals)


def _normalize_quats(q: np.ndarray) -> np.ndarray:
    """Rows scaled to unit length; a zero row stays zero."""
    norm = np.linalg.norm(q, axis=1, keepdims=True)
    norm[norm == 0] = 1.0
    return q / norm


def _hemisphere_align(q: np.ndarray) -> np.ndarray:
    """Flip quaternion signs so consecutive entries stay in one hemisphere."""
    q = q.copy()
    for i in range(1, len(q)):
        if np.dot(q[i], q[i - 1]) < 0:
            q[i] = -q[i]
    return q


def _sample_bspline(interp, times: np.ndarray):
    """Sample a NiBSpline(Comp)TransformInterpolator at the given times.

    Rotations are stored w,x,y,z, blended, then renormalized (a quaternion blend is not
    length-preserving). An absent channel keeps the interpolator's static transform, as
    NifSkope's bsplineinterpolate leaves the value for a 65535 handle.
    """
    start = float(interp.start_time)
    stop = float(interp.stop_time)
    span = stop - start if stop > start else 1.0

    trans = rots = scales = None
    ctrl_t = np.array(list(interp.get_translations()), dtype=np.float64)
    ctrl_r = np.array(list(interp.get_rotations()), dtype=np.float64)
    ctrl_s = np.array(list(interp.get_scales()), dtype=np.float64)

    def params(n_ctrl):
        """Spline parameters of `times` for a curve of `n_ctrl` control points."""
        return (np.clip(times, start, stop) - start) / span * (n_ctrl - SPLINE_DEGREE)

    if len(ctrl_t):
        trans = eval_bspline(ctrl_t, params(len(ctrl_t)))
    if len(ctrl_r):
        rots = _normalize_quats(eval_bspline(_hemisphere_align(ctrl_r), params(len(ctrl_r))))
    if len(ctrl_s):
        scales = eval_bspline(ctrl_s.reshape(-1, 1), params(len(ctrl_s)))[:, 0]

    s_trans, s_rots, s_scales = _sample_transform_data_static(interp, times)
    if trans is None:
        trans = s_trans
    if rots is None:
        rots = s_rots
    if scales is None:
        scales = s_scales
    return trans, rots, scales


def _lerp_channel(key_times: np.ndarray, key_vals: np.ndarray,
                  times: np.ndarray) -> np.ndarray:
    """Piecewise-linear sample with constant extrapolation (per component)."""
    out = np.empty((len(times), key_vals.shape[1]), dtype=np.float64)
    for c in range(key_vals.shape[1]):
        out[:, c] = np.interp(times, key_times, key_vals[:, c])
    return out


def _sample_transform_data(interp, times: np.ndarray):
    """Sample a NiTransformInterpolator's NiTransformData at the given times.

    Keys are interpolated linearly (quadratic tangents ignored — negligible at
    30 fps sampling density). Quaternions use lerp+normalize with hemisphere
    alignment. A channel without keys falls back to the interpolator's own transform.
    """
    td = interp.data
    trans = rots = scales = None

    if td is not None:
        rots = sample_key_rotations(td, times)

        if td.translations.num_keys > 0:
            kt = np.array([k.time for k in td.translations.keys], dtype=np.float64)
            kv = np.array([[k.value.x, k.value.y, k.value.z]
                           for k in td.translations.keys], dtype=np.float64)
            good = ~np.any(kv < SENTINEL, axis=1)
            if good.any():
                trans = _lerp_channel(kt[good], kv[good], times)

        if td.scales.num_keys > 0:
            kt = np.array([k.time for k in td.scales.keys], dtype=np.float64)
            kv = np.array([k.value for k in td.scales.keys], dtype=np.float64)
            scales = np.interp(times, kt, kv)

    s_trans, s_rots, s_scales = _sample_transform_data_static(interp, times)
    return (s_trans if trans is None else trans, s_rots if rots is None else rots,
            s_scales if scales is None else scales)


def sample_key_rotations(td, times: np.ndarray):
    """A NiTransformData's rotation keys sampled at `times` (w,x,y,z rows), or None without keys."""
    if td.rotation_type == 4:
        axes = [np.interp(times, [k.time for k in g.keys], [k.value for k in g.keys]) if g.num_keys
                else np.zeros(len(times)) for g in td.xyz_rotations]
        return euler_xyz_to_quat(*axes)
    if td.num_rotation_keys == 0:
        return None
    kt = np.array([k.time for k in td.quaternion_keys], dtype=np.float64)
    kv = np.array([[k.value.w, k.value.x, k.value.y, k.value.z] for k in td.quaternion_keys], dtype=np.float64)
    return _normalize_quats(_lerp_channel(kt, _hemisphere_align(kv), times))


def _static_bspline_pose(interp, times: np.ndarray):
    """B-spline interpolator without basis data (e.g. bowidle.kf) = static."""
    return _sample_transform_data_static(interp, times)


def _sample_transform_data_static(interp, times: np.ndarray):
    """(translations, rotations, scales) held at the interpolator's own transform; None per sentinel channel."""
    trans = rots = scales = None
    tx, ty, tz = (float(interp.translation.x), float(interp.translation.y),
                  float(interp.translation.z))
    if not _is_sentinel(tx, ty, tz):
        trans = np.tile([tx, ty, tz], (len(times), 1))
    qw, qx, qy, qz = (float(interp.rotation.w), float(interp.rotation.x),
                      float(interp.rotation.y), float(interp.rotation.z))
    if not _is_sentinel(qw, qx, qy, qz):
        rots = np.tile([qw, qx, qy, qz], (len(times), 1))
    s = float(interp.scale)
    if not _is_sentinel(s):
        scales = np.full(len(times), s)
    return trans, rots, scales


#: NiPathInterpolator flags (nif.xml PathFlags).
_PATH_OPEN, _PATH_CONSTANT_VELOCITY, _PATH_FOLLOW, _PATH_FLIP = 0x2, 0x10, 0x20, 0x40
#: Points per path segment for the arc-length table of a constant-velocity path.
_PATH_STEPS = 64


def _hermite(keys, segment: int, s: np.ndarray):
    """Points and tangents (d/ds) on a path's `segment` (between keys i and i+1) at params `s` in [0, 1]: a
    cubic Hermite through the keys' values with key i's forward and key i+1's backward tangents, as
    NifSkope's quadratic key interpolation."""
    a, b = keys[segment], keys[segment + 1]
    p0 = np.array([a.value.x, a.value.y, a.value.z])
    p1 = np.array([b.value.x, b.value.y, b.value.z])
    t0 = np.array([a.forward.x, a.forward.y, a.forward.z])
    t1 = np.array([b.backward.x, b.backward.y, b.backward.z])
    s = s[:, None]
    point = (p0 * (2 * s**3 - 3 * s**2 + 1) + t0 * (s**3 - 2 * s**2 + s)
             + p1 * (-2 * s**3 + 3 * s**2) + t1 * (s**3 - s**2))
    tangent = (p0 * (6 * s**2 - 6 * s) + t0 * (3 * s**2 - 4 * s + 1)
               + p1 * (-6 * s**2 + 6 * s) + t1 * (3 * s**2 - 2 * s))
    return point, tangent


def _path_fields(interp):
    """(flags, follow axis, path keys, percent keys) of a NiPathInterpolator, under either schema naming."""
    flags = int(getattr(interp, 'flags', getattr(interp, 'unknown_short', 0)))
    axis = int(getattr(interp, 'follow_axis', getattr(interp, 'unknown_short_2', 1)))
    path = getattr(interp, 'path_data', None) or getattr(interp, 'pos_data', None)
    percent = getattr(interp, 'percent_data', None) or getattr(interp, 'float_data', None)
    keys = list(path.data.keys) if path is not None and path.data is not None else []
    pkeys = list(percent.data.keys) if percent is not None and percent.data is not None else []
    return flags, axis, keys, pkeys


def _path_table(keys):
    """(points, tangents, key times) sampled along every segment of a path, shared ends counted once."""
    params = np.linspace(0.0, 1.0, _PATH_STEPS + 1)
    points, tangents, where = [], [], []
    for segment in range(len(keys) - 1):
        point, tangent = _hermite(keys, segment, params)
        points.append(point if not segment else point[1:])
        tangents.append(tangent if not segment else tangent[1:])
        span = keys[segment + 1].time - keys[segment].time
        at = keys[segment].time + params * span
        where.append(at if not segment else at[1:])
    return np.vstack(points), np.vstack(tangents), np.concatenate(where)


def _follow_rotations(ahead: np.ndarray, flags: int, axis: int) -> np.ndarray:
    """Per-sample quaternions turning the node's follow axis along `ahead`, Z kept up; columns are where the
    node's own X, Y, Z axes point."""
    rots = np.zeros((len(ahead), 4))
    for i, direction in enumerate(ahead):
        forward = direction / max(np.linalg.norm(direction), 1e-9) * (-1.0 if flags & _PATH_FLIP else 1.0)
        up = np.array([0.0, 0.0, 1.0])
        side = np.cross(forward, up)
        if np.linalg.norm(side) < 1e-6:
            side = np.array([1.0, 0.0, 0.0])
        side /= np.linalg.norm(side)
        up = np.cross(side, forward)
        cols = {0: (forward, -side, up), 1: (side, forward, up), 2: (side, -up, forward)}[axis]
        rots[i] = _matrix_to_quat(np.stack(cols, axis=1))
    return _hemisphere_align(rots)


def _sample_path(interp, times: np.ndarray):
    """Sample a NiPathInterpolator (a node moved along a curve: circling birds) at `times`: (translations
    (S, 3), rotations (S, 4) w,x,y,z or None). Percent data says how far along the path each moment is; a
    ConstantVelocity path is walked by arc length, any other by its keys' times. With Follow, the node
    turns its follow axis (0 X, 1 Y, 2 Z; negated with Flip) along the path, Z kept up.
    See: docs/commentary/asset_convert_animation.md#kf-decode"""
    flags, axis, keys, pkeys = _path_fields(interp)
    if len(keys) < 2:
        return None, None
    if pkeys:
        pct = np.interp(times, [k.time for k in pkeys], [k.value for k in pkeys])
    else:
        pct = (times - times[0]) / max(times[-1] - times[0], 1e-9)
    pct = np.clip(pct, 0.0, 1.0) if flags & _PATH_OPEN else np.mod(pct, 1.0)
    points, tangents, where = _path_table(keys)
    if flags & _PATH_CONSTANT_VELOCITY:
        grid = np.concatenate([[0.0], np.cumsum(np.linalg.norm(np.diff(points, axis=0), axis=1))])
        lookup = pct * grid[-1]
    else:
        lookup = where[0] + pct * (where[-1] - where[0])
        grid = where
    trans = np.stack([np.interp(lookup, grid, points[:, c]) for c in range(3)], axis=1)
    if not flags & _PATH_FOLLOW:
        return trans, None
    ahead = np.stack([np.interp(lookup, grid, tangents[:, c]) for c in range(3)], axis=1)
    return trans, _follow_rotations(ahead, flags, axis)


def _matrix_to_quat(m: np.ndarray) -> np.ndarray:
    """A rotation matrix (column vectors) as a quaternion (w, x, y, z)."""
    trace = m[0, 0] + m[1, 1] + m[2, 2]
    if trace > 0:
        s = 2.0 * math.sqrt(trace + 1.0)
        return np.array([0.25 * s, (m[2, 1] - m[1, 2]) / s, (m[0, 2] - m[2, 0]) / s, (m[1, 0] - m[0, 1]) / s])
    i = int(np.argmax([m[0, 0], m[1, 1], m[2, 2]]))
    j, k = (i + 1) % 3, (i + 2) % 3
    s = 2.0 * math.sqrt(max(1.0 + m[i, i] - m[j, j] - m[k, k], 1e-12))
    q = np.zeros(4)
    q[0] = (m[k, j] - m[j, k]) / s
    q[1 + i] = 0.25 * s
    q[1 + j] = (m[j, i] + m[i, j]) / s
    q[1 + k] = (m[k, i] + m[i, k]) / s
    return q


def euler_xyz_to_quat(rx, ry, rz) -> np.ndarray:
    """Vectorized XYZ Euler keys → quaternion (w,x,y,z) as Gamebryo's Euler key interpolation builds it
    (`NiQuaternion::FromAngleAxesXYZ`, FNV decomp `@fnv 0x00a29b10`).

    See: docs/commentary/asset_convert_falloutnv.md#euler-keys
    """
    hx, hy, hz = rx * 0.5, ry * 0.5, rz * 0.5
    cx, sx = np.cos(hx), np.sin(hx)
    cy, sy = np.cos(hy), np.sin(hy)
    cz, sz = np.cos(hz), np.sin(hz)
    w = cx * cy * cz + sx * sy * sz
    x = sx * cy * cz - cx * sy * sz
    y = cx * sy * cz + sx * cy * sz
    z = cx * cy * sz - sx * sy * cz
    return np.stack([w, x, y, z], axis=1)


# ---------------------------------------------------------------------------
# KF parsing
# ---------------------------------------------------------------------------

def _palette_string(palette_block, offset: int) -> Optional[str]:
    """Resolve a byte offset into a NiStringPalette to its string."""
    if palette_block is None or offset in (-1, 0xFFFFFFFF):
        return None
    raw = bytes(palette_block.palette.palette)
    if offset >= len(raw):
        return None
    end = raw.find(b'\x00', offset)
    if end == -1:
        end = len(raw)
    return raw[offset:end].decode('latin-1')


def controlled_block_target(cb) -> Optional[str]:
    """Target node name of a controlled block (palette or direct field)."""
    name = None
    if getattr(cb, 'string_palette', None) is not None:
        name = _palette_string(cb.string_palette, cb.node_name_offset)
    if not name and getattr(cb, 'node_name', None):
        name = bytes(cb.node_name).decode('latin-1').rstrip('\x00')
    if not name and getattr(cb, 'target_name', None):
        name = bytes(cb.target_name).decode('latin-1').rstrip('\x00')
    return name or None


def _controlled_block_ctrl_type(cb) -> Optional[str]:
    """Controller class name of a controlled block (palette or direct field).

    Needed to tell a NiVisController's NiBoolInterpolator (node visibility --
    which we convert to a bone-scale collapse, see _decode_sequence) apart
    from the other bool channels in the same sequence (particle-emitter
    EmitterActive, bhkBlendController enables), which have no bone meaning.
    """
    name = None
    if getattr(cb, 'string_palette', None) is not None:
        name = _palette_string(cb.string_palette,
                               getattr(cb, 'controller_type_offset', -1))
    if not name and getattr(cb, 'controller_type', None):
        name = bytes(cb.controller_type).decode('latin-1').rstrip('\x00')
    return name or None


#: NiBoolInterpolator.bool_value meaning "no authored value".
_NO_BOOL_VALUE = 2


def _sample_vis_bool(interp, times: np.ndarray):
    """Sample a NiVisController's NiBoolInterpolator over `times`.

    Returns a float array of 1.0 (shown) / 0.0 (hidden), or None if the
    channel carries no keys.  NiBoolData visibility keys are STEP keys
    (nif.xml type 5): each sample takes the last key at or before it (the first key before any).
    """
    data = getattr(interp, 'data', None)
    kg = getattr(data, 'data', None) if data is not None else None
    n = int(getattr(kg, 'num_keys', 0) or 0) if kg is not None else 0
    if not n:
        bv = getattr(interp, 'bool_value', None)
        if bv is None or int(bv) == _NO_BOOL_VALUE:
            return None
        return np.full(len(times), 1.0 if int(bv) else 0.0)
    kt = np.array([float(k.time) for k in kg.keys], dtype=np.float64)
    kv = np.array([1.0 if int(k.value) else 0.0 for k in kg.keys],
                  dtype=np.float64)
    order = np.argsort(kt, kind='stable')
    kt, kv = kt[order], kv[order]
    idx = np.searchsorted(kt, times, side='right') - 1
    np.clip(idx, 0, len(kv) - 1, out=idx)
    return kv[idx]


def decode_kf(kf_path: str, fps: float = DEFAULT_FPS) -> list:
    """Every NiControllerSequence in a .kf file as a DecodedClip (Oblivion creature KFs have exactly one).

    NiVisController channels land in `clip.vis_tracks` (the authored show/hide curve per node), never
    as animation tracks: a Havok clip carries bone transforms only.
    See: docs/commentary/asset_convert_animation.md#kf-decode
    """
    data = NifFormat.Data()
    with source_files.open_binary(kf_path) as f:
        data.read(f)
    return [_decode_sequence(root, fps) for root in data.roots
            if isinstance(root, NifFormat.NiControllerSequence)]


def decode_sequences(data, fps: float = DEFAULT_FPS) -> list:
    """A DecodedClip per NiControllerSequence of read NIF data (KF roots or embedded)."""
    return [_decode_sequence(block, fps) for block in data.blocks
            if isinstance(block, NifFormat.NiControllerSequence)]


def _decode_sequence(seq, fps: float) -> DecodedClip:
    """One sequence as a DecodedClip sampled at `fps`, its last sample exactly on the clip end, times 0-based."""
    start = float(seq.start_time)
    stop = float(seq.stop_time)
    duration = max(stop - start, 0.0)

    n_samples = max(int(round(duration * fps)), 1) + 1
    times = start + np.arange(n_samples, dtype=np.float64) / fps
    times[-1] = stop

    clip = DecodedClip(
        name=bytes(seq.name).decode('latin-1').rstrip('\x00'),
        duration=duration,
        cycle_type=int(seq.cycle_type),
        frequency=float(seq.frequency),
        times=times - start,
    )

    if seq.text_keys is not None:
        for tk in seq.text_keys.text_keys:
            clip.text_keys.append((float(tk.time) - start,
                                   bytes(tk.value).decode('latin-1')))

    for cb in seq.controlled_blocks:
        _decode_block(clip, cb, times)
    return clip


def _decode_block(clip: DecodedClip, cb, times: np.ndarray) -> None:
    """Add one controlled block to `clip`: a bone track, a visibility curve, or a skipped-block note."""
    bone = controlled_block_target(cb)
    interp = cb.interpolator if bone else None
    if not bone or interp is None:
        clip.skipped_blocks.append((bone or '?', 'no interpolator' if bone else 'unresolvable target name'))
        return
    if isinstance(interp, NifFormat.NiBoolInterpolator) and _controlled_block_ctrl_type(cb) == 'NiVisController':
        _decode_vis(clip, bone, interp, times)
        return
    channels = _transform_channels(interp, times)
    if channels is None:
        clip.skipped_blocks.append((bone, type(interp).__name__))
        return
    trans, rots, scales = channels
    if trans is None and rots is None and scales is None:
        clip.skipped_blocks.append((bone, 'all channels empty (rest pose)'))
        return
    clip.tracks.append(BoneTrack(bone=bone, translations=trans, rotations=rots, scales=scales,
                                 priority=getattr(cb, 'priority', 0)))


def _transform_channels(interp, times: np.ndarray):
    """(translations, rotations, scales) a transform interpolator samples to, or None for any other kind.

    Float and bool channels (blend controllers, morph weights, alpha, emitters) have no Havok clip channel.
    A path interpolator (circling birds) gives place and, with Follow, heading.
    """
    if isinstance(interp, NifFormat.NiBSplineTransformInterpolator):
        if interp.basis_data is None or interp.spline_data is None:
            return _static_bspline_pose(interp, times)
        return _sample_bspline(interp, times)
    if isinstance(interp, NifFormat.NiTransformInterpolator):
        return _sample_transform_data(interp, times)
    if isinstance(interp, NifFormat.NiPathInterpolator):
        return (*_sample_path(interp, times), None)
    return None


def _decode_vis(clip: DecodedClip, bone: str, interp, times: np.ndarray) -> None:
    """Keep a NiVisController's show/hide curve in `clip.vis_tracks`, never as a bone track.

    Oblivion's ghost and wraith deaths hide their attachments and reveal AttachmentsShrink; a hidden node
    hides its subtree as a zero scale would. A curve with no keys or one value is a note only.
    """
    vis = _sample_vis_bool(interp, times)
    if vis is None:
        clip.skipped_blocks.append((bone, 'NiVisController (no keys)'))
    elif float(vis.min()) == float(vis.max()):
        clip.skipped_blocks.append((bone, 'NiVisController (constant)'))
    else:
        clip.vis_tracks.append((bone, vis))
        clip.skipped_blocks.append((bone, 'NiVisController'))


# ---------------------------------------------------------------------------
# Root motion
# ---------------------------------------------------------------------------

#: Accum-bone spans below these are no motion: game units, radians of yaw.
MIN_ROOT_DISPLACEMENT, MIN_ROOT_ROTATION = 0.5, 0.02

#: Accum roots that become bone 0: engine-owned, so their tracks play as identity.
ACCUM_ROOT_BONES = ('Bip01', 'Bip02')


def _trans_span(tr) -> float:
    """Extent of a track's translation box, 0 without translations."""
    if tr.translations is None:
        return 0.0
    return float(np.linalg.norm(
        tr.translations.max(axis=0) - tr.translations.min(axis=0)))


def _rot_span(tr) -> float:
    """Largest angle between a track's first and any later orientation."""
    if tr.rotations is None:
        return 0.0
    dots = np.clip(np.abs(tr.rotations @ tr.rotations[0]), -1.0, 1.0)
    return float((2 * np.arccos(dots)).max())


def split_root_motion(clip: DecodedClip,
                      accum_bones=('Bip01 NonAccum', 'Bip01',
                                   'Bip02 NonAccum', 'Bip02',
                                   'Root Bone NonAccum',
                                   'Root Bone')) -> Optional[dict]:
    """Extract root motion from the accum bone in place; AUTHORED spellings.

    Only accum-root tracks are candidates; a NonAccum track (pose: sway,
    lunge, height) is one only when the clip has no accum-root track at all.
    Returns {'bone', 'times', 'translations', 'rotations'} RELATIVE to the
    first sample of the candidate that moves most, or None when none moves.
    The winner is flattened to its authored FIRST sample.
    See: docs/commentary/asset_convert_falloutnv.md#accum-root-identity
    See: docs/commentary/asset_convert_creature.md#root-bone-rename
    """
    tracks = [tr for tr in clip.tracks if tr.bone in accum_bones]
    candidates = [tr for tr in tracks if not tr.bone.endswith(' NonAccum')] or tracks
    if not candidates:
        return None
    best = max(candidates, key=lambda tr: _trans_span(tr) + _rot_span(tr) * 50.0)
    has_trans = _trans_span(best) >= MIN_ROOT_DISPLACEMENT
    has_rot = _rot_span(best) >= MIN_ROOT_ROTATION

    n = len(clip.times)
    motion = None
    if has_trans or has_rot:
        motion = {'bone': best.bone, 'times': clip.times.copy(),
                  'translations': None, 'rotations': None}
    if has_trans:
        motion['translations'] = best.translations - best.translations[0]
        best.translations = np.tile(best.translations[0], (n, 1))
    if has_rot:
        q0 = best.rotations[0]
        conj = np.array([q0[0], -q0[1], -q0[2], -q0[3]])
        motion['rotations'] = np.array(
            [_quat_mul(conj, q) for q in best.rotations])
        best.rotations = np.tile(q0, (n, 1))
    reset_accum_roots(clip)
    return motion


def reset_accum_roots(clip: DecodedClip) -> None:
    """Play the engine-owned accum roots (ACCUM_ROOT_BONES, bone 0) as identity, in place."""
    n = len(clip.times)
    for tr in clip.tracks:
        if tr.bone not in ACCUM_ROOT_BONES:
            continue
        if tr.translations is not None:
            tr.translations = np.zeros((n, 3))
        if tr.rotations is not None:
            tr.rotations = np.tile((1.0, 0.0, 0.0, 0.0), (n, 1))


def _quat_mul(a, b):
    """Hamilton product of quaternions in (w,x,y,z) order."""
    aw, ax, ay, az = a
    bw, bx, by, bz = b
    return np.array([
        aw * bw - ax * bx - ay * by - az * bz,
        aw * bx + ax * bw + ay * bz - az * by,
        aw * by - ax * bz + ay * bw + az * bx,
        aw * bz + ax * by - ay * bx + az * bw,
    ])


# ---------------------------------------------------------------------------
# CLI: summarize decoded clips (validation aid)
# ---------------------------------------------------------------------------

def _track_summary(tr) -> str:
    """One track's channel ranges as text."""
    parts = []
    if tr.translations is not None:
        lo = tr.translations.min(axis=0)
        hi = tr.translations.max(axis=0)
        parts.append(f"T[{lo[0]:.1f},{lo[1]:.1f},{lo[2]:.1f}.."
                     f"{hi[0]:.1f},{hi[1]:.1f},{hi[2]:.1f}]")
    if tr.rotations is not None:
        nrm = np.linalg.norm(tr.rotations, axis=1)
        parts.append(f"R(norm {nrm.min():.4f}..{nrm.max():.4f})")
    if tr.scales is not None:
        parts.append(f"S({tr.scales.min():.3f}..{tr.scales.max():.3f})")
    return ' '.join(parts)


def _summarize(path: str, fps: float):
    """Print each decoded clip of `path`: its header, text keys, track ranges and skipped blocks."""
    for clip in decode_kf(path, fps):
        print(f"=== {os.path.basename(path)}: '{clip.name}' "
              f"dur={clip.duration:.3f}s cycle={clip.cycle_type} "
              f"samples={len(clip.times)} tracks={len(clip.tracks)} "
              f"skipped={len(clip.skipped_blocks)}")
        for t, s in clip.text_keys:
            print(f"  key {t:7.3f}  {s!r}")
        for tr in clip.tracks:
            print(f"  {tr.bone:32s} {_track_summary(tr)}")
        for bone, why in clip.skipped_blocks:
            print(f"  [skip] {bone}: {why}")


def main():
    """Summarize the .kf files (or directories of them) named on the command line."""
    ap = argparse.ArgumentParser(description='Decode Oblivion .kf files '
                                 '(incl. B-spline compressed) to sampled tracks')
    ap.add_argument('paths', nargs='+', help='.kf file(s) or directory')
    ap.add_argument('--fps', type=float, default=DEFAULT_FPS)
    ap.add_argument('--max', type=int, default=10, help='max files from a dir')
    args = ap.parse_args()
    files = []
    for p in args.paths:
        if os.path.isdir(p):
            for rootdir, _dirs, names in os.walk(p):
                files.extend(os.path.join(rootdir, n) for n in names
                             if n.lower().endswith('.kf'))
        else:
            files.append(p)
    for f in files[:args.max]:
        _summarize(f, args.fps)


if __name__ == '__main__':
    main()
