"""Sprint clips for FO3/FNV guns, generated from the class' run clip.

FNV has no sprint. A gun's sprint is its run clip with the arms and gun turned down about the shoulder line (the
head kept level) and the spine's swing about its mean pose amplified, in the source rig before the retarget.
See: docs/commentary/asset_convert_falloutnv.md#sprint-clips
"""

import numpy as np

from asset_convert.havok.clip_retarget import (Skeleton, axis_angle, mat_to_quat_wxyz, quat_wxyz_to_mat,
                                               source_locals)
from asset_convert.havok.kf_decode import BoneTrack, DecodedClip

#: Degrees the arms and gun turn down about the shoulder line.
LOWER_DEGREES = 10.0
#: Factor on the spine bones' swing about their mean pose.
SWAY_GAIN = 2.0
#: The bones whose swing is amplified.
SWAY_BONES = ('Bip01 Spine', 'Bip01 Spine1', 'Bip01 Spine2')
#: Factor on the first-person bob: FNV moves the arms against the camera on `Bip01 Translate` alone (~0.5 units).
BOB_GAIN = 4.0
#: The first-person rig's bob bone (absent from the third-person rig).
BOB_BONE = 'Bip01 Translate'
#: The bone both arms hang from, its child that carries the head, and the arms' roots.
SHOULDERS, HEAD = 'Bip01 Neck', 'Bip01 Neck1'
ARMS = ('Bip01 L Clavicle', 'Bip01 R Clavicle')


def _angle_scaled(rot: np.ndarray, gain: float) -> np.ndarray:
    """`rot` (row-convention 3x3) about the same axis with its angle times `gain`."""
    q = mat_to_quat_wxyz(rot)
    q = -q if q[0] < 0 else q
    half = float(np.arccos(np.clip(q[0], -1.0, 1.0)))
    s = np.sin(half)
    if s < 1e-9:
        return np.eye(3)
    return quat_wxyz_to_mat(np.array([np.cos(half * gain), *(q[1:] / s * np.sin(half * gain))]))


def _mean_rotation(rots) -> np.ndarray:
    """The normalized quaternion mean of row-convention rotations."""
    qs = np.array([mat_to_quat_wxyz(r) for r in rots])
    qs *= np.where(qs @ qs[0] < 0, -1.0, 1.0)[:, None]
    m = qs.sum(axis=0)
    return quat_wxyz_to_mat(m / np.linalg.norm(m))


def _amplify_sway(frames: np.ndarray, bone: int) -> None:
    """Scale one bone's local rotation away from its clip mean by SWAY_GAIN, every frame."""
    rots = [frames[f, bone, :3, :3] for f in range(len(frames))]
    mean = _mean_rotation(rots)
    for f, r in enumerate(rots):
        frames[f, bone, :3, :3] = _angle_scaled(r @ mean.T, SWAY_GAIN) @ mean


def _amplify_bob(frames: np.ndarray, bone: int, donor) -> None:
    """Scale one bone's local translation away from its clip mean by BOB_GAIN, every frame; a clip without the bone's
    track first takes the `donor` track's swing about its mean, by phase."""
    t = frames[:, bone, 3, :3]
    mean = t.mean(axis=0)
    if donor is not None:
        d = donor.translations
        t = mean + d[(np.arange(len(t)) * len(d)) // len(t)] - d.mean(axis=0)
    frames[:, bone, 3, :3] = mean + (t - mean) * BOB_GAIN


def _lower_arms(local: np.ndarray, src: Skeleton) -> None:
    """Turn the shoulders' bone down about the line between the clavicles, keeping the head's world transform."""
    world = src.fk(local)
    s, h = src.index[SHOULDERS], src.index[HEAD]
    left, right = (world[src.index[a]][3, :3] for a in ARMS)
    turned = world[s].copy()
    turned[:3, :3] = turned[:3, :3] @ axis_angle(right - left, -np.radians(LOWER_DEGREES))
    local[s] = turned @ np.linalg.inv(world[src.parents[s]])
    local[h] = world[h] @ np.linalg.inv(turned)


def _write_tracks(clip: DecodedClip, src: Skeleton, frames: np.ndarray, bones) -> None:
    """Replace (or add) `bones`' tracks with their per-frame locals."""
    prio = {t.bone: t.priority for t in clip.tracks}
    clip.tracks = [t for t in clip.tracks if t.bone not in bones]
    for b in bones:
        i = src.index[b]
        clip.tracks.append(BoneTrack(
            bone=b, priority=prio.get(b, 0), translations=frames[:, i, 3, :3].copy(),
            rotations=np.array([mat_to_quat_wxyz(m[:3, :3]) for m in frames[:, i]])))


def _bob_donor(clip: DecodedClip, donor):
    """`donor`'s BOB_BONE track when `clip` has none of its own (FNV's two-handed first-person runs), else None."""
    if donor is None or any(t.bone == BOB_BONE for t in clip.tracks):
        return None
    return next((t for t in donor.tracks if t.bone == BOB_BONE and t.translations is not None), None)


def sprint_clip(clip: DecodedClip, src: Skeleton, donor: DecodedClip = None) -> None:
    """Make the run `clip` (source bone names) a sprint, in place: the spine's sway amplified, the gun lowered; a
    run without a first-person bob borrows `donor`'s (another class' run)."""
    frames = np.array([source_locals(clip, src, f) for f in range(len(clip.times))])
    for b in SWAY_BONES:
        _amplify_sway(frames, src.index[b])
    bob = (BOB_BONE,) if BOB_BONE in src.index else ()
    for b in bob:
        _amplify_bob(frames, src.index[b], _bob_donor(clip, donor))
    for local in frames:
        _lower_arms(local, src)
    _write_tracks(clip, src, frames, (*SWAY_BONES, *bob, SHOULDERS, HEAD))
