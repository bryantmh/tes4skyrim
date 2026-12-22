"""
Solve the pose Morrowind wearables are converted in, exactly onto Skyrim's rest.

    python -m tools.generators.morrowind_wear_pose

The animation search (`kf_animation_explorer --morrowind`) can only pick poses
Morrowind animates, and leaves the wrist, fingers, hips and knees 3 to 10 units
off Skyrim's. This keeps its shoulders and solves the rest: the trunk, legs and
forearm by putting each joint on Skyrim's and turning the bone onto Skyrim's
direction, the hand and fingers by matching landmarks of the two bare hand
meshes. Writes `generated/wear_pose_morrowind[_female].json`; rebuild the
Morrowind wrap fields (`body_wrap_build --source morrowind`) after it.

See: docs/commentary/asset_convert_armor.md#morrowind-wear-pose
"""

import json

import numpy as np
from scipy.spatial.transform import Rotation

from asset_convert import paths
from asset_convert.character.morrowind_body import body_groups
from asset_convert.character.skin_retarget import SEARCHED_POSE_MORROWIND, SKEL_MORROWIND, SKYRIM, load_skeleton
from asset_convert.character.wrap_mesh import geom_bone_weights, geom_world, iter_skinned_geoms, read_nif
from asset_convert.sources.skyrim_assets import get_body_nif_bytes
from asset_convert.havok.clip_retarget import load_pose_deltas
from tools.generators.kf_animation_explorer import aim_rotation

# ---------------------------------------------------------------------------
# Rig tables
# ---------------------------------------------------------------------------

#: Left bone -> the bone its segment ends at, parents first.
_AIMED = (('Bip01 L Thigh', 'Bip01 L Calf'), ('Bip01 L Calf', 'Bip01 L Foot'), ('Bip01 L Forearm', 'Bip01 L Hand'))

#: The trunk's end joints and the bones between them, which move with it as one.
_TRUNK, _TRUNK_BONES = ('Bip01 Pelvis', 'Bip01 Neck'), ('Bip01 Pelvis', 'Bip01 Spine', 'Bip01 Spine1', 'Bip01 Spine2')

#: Morrowind finger bone -> (Skyrim fingers its mesh covers, first and last curve point it carries).
_FINGERS = {'Finger0': ('0', 0, 3), 'Finger01': ('0', 2, 6), 'Finger1': ('1', 0, 3), 'Finger11': ('1', 3, 6),
            'Finger2': ('234', 0, 3), 'Finger21': ('234', 3, 6)}

#: The four fingers whose knuckles span the palm.
_KNUCKLES = '1234'

#: Fractions of a finger's length its curve is sampled at, and the width of each sample.
_CURVE_AT, _CURVE_WIDTH = np.linspace(0.05, 0.95, 6), 0.09

#: Share of the hand's roll past the forearm the forearm takes, having no twist bone to carry it.
_FOREARM_ROLL = 0.5

#: Direction Morrowind's thumb points along in its T-pose, and the back of its hand.
_THUMB, _HAND_BACK = np.array([-0.8, 0.6, 0.0]), np.array([0.0, 0.0, 1.0])

_MIRROR = np.diag([-1.0, 1.0, 1.0, 1.0])


# ---------------------------------------------------------------------------
# Hand landmarks
# ---------------------------------------------------------------------------

def _surface(data) -> tuple:
    """(skeleton-space vertices, {bone: weight per vertex}) of every skinned shape of `data`."""
    shapes = [(geom_world(block, root)[0], geom_bone_weights(block)) for block, root in iter_skinned_geoms(data)]
    verts = np.vstack([v for v, _w in shapes])
    weights, start = {}, 0
    for v, bones in shapes:
        for bone, (idx, w) in bones.items():
            np.add.at(weights.setdefault(bone, np.zeros(len(verts))), idx + start, w)
        start += len(v)
    return verts, weights


def _curve(points, line) -> np.ndarray:
    """Centre points of a finger at `_CURVE_AT`, by each vertex's arc length along the joint polyline `line`."""
    line = np.asarray(line)
    step = np.diff(line, axis=0)
    length = np.linalg.norm(step, axis=1)
    start = np.concatenate([[0.0], np.cumsum(length)[:-1]])
    along = np.einsum('psk,sk->ps', points[:, None, :] - line[None, :-1], step / length[:, None])
    low, high = np.zeros(len(length)), length.copy()
    low[0], high[-1] = -np.inf, np.inf
    along = np.clip(along, low, high)
    off = np.linalg.norm(points[:, None, :] - line[None, :-1] - along[..., None] * (step / length[:, None]), axis=2)
    pick = np.argmin(off, axis=1)
    arc = start[pick] + along[np.arange(len(points)), pick]
    w = np.exp(-((arc / arc.max() - _CURVE_AT[:, None]) / _CURVE_WIDTH) ** 2)
    return (w @ points) / w.sum(axis=1, keepdims=True)


def _split_fingers(points) -> dict:
    """Middle, ring and little finger of the vertices Morrowind weights to its one `Finger2` chain, split
    at the two widest gaps across their outer half."""
    outer = np.sort(points[points[:, 0] < np.percentile(points[:, 0], 45)][:, 1])
    widest = np.argsort(np.diff(outer))[-2:]
    low, high = np.sort((outer[widest] + outer[widest + 1]) / 2)
    y = points[:, 1]
    return {'4': points[y < low], '3': points[(y >= low) & (y < high)], '2': points[y >= high]}


def morrowind_fingers(gender: str) -> dict:
    """{Skyrim finger digit: curve} of the reference race's bare left hand."""
    (_name, factory), = body_groups(gender)['hands']
    verts, weights = _surface(factory())
    left = verts[:, 0] < 0

    def on(bone):
        """The left vertices mostly on a finger bone and its tip."""
        return verts[left & (weights['Bip01 L ' + bone] + weights[f'Bip01 L {bone}1'] > 0.5)]

    out = {}
    for digit, points in {'0': on('Finger0'), '1': on('Finger1'), **_split_fingers(on('Finger2'))}.items():
        reach = points @ (_THUMB if digit == '0' else np.array([-1.0, 0.0, 0.0]))
        ends = [points[reach < np.percentile(reach, 12)].mean(axis=0),
                points[reach > np.percentile(reach, 92)].mean(axis=0)]
        out[digit] = _curve(points, ends)
    return out


def skyrim_fingers(gender: str, skel: dict) -> dict:
    """{finger digit: curve} of Skyrim's bare left hand; the thumb without its palm joint, which Morrowind's lacks."""
    verts, weights = _surface(read_nif(get_body_nif_bytes(f'{gender}hands_0.nif')))
    out = {}
    for digit in '01234':
        bones = [f'NPC L Finger{digit}{j} [LF{digit}{j}]' for j in range(digit == '0', 3)]
        joints = [skel[b][3, :3] for b in bones]
        points = verts[sum(weights[b] for b in bones) > 0.5]
        reach = (points - joints[-1]) @ (joints[-1] - joints[-2])
        out[digit] = _curve(points, joints + [points[reach > np.percentile(reach, 90)].mean(axis=0)])
    return out


def _backed(curve, back) -> np.ndarray:
    """Each curve point moved one unit toward the back of the hand, square to the finger: what fixes its roll."""
    along = np.gradient(curve, axis=0)
    along /= np.linalg.norm(along, axis=1, keepdims=True)
    out = back - (along @ back)[:, None] * along
    return curve + out / np.linalg.norm(out, axis=1, keepdims=True)


def _rigid(points, onto) -> np.ndarray:
    """Row-vector 4x4 taking `points` onto `onto`, least squares."""
    a, b = points.mean(axis=0), onto.mean(axis=0)
    u, _s, vt = np.linalg.svd((points - a).T @ (onto - b))
    out = np.eye(4)
    out[:3, :3] = u @ np.diag([1.0, 1.0, np.sign(np.linalg.det(u @ vt))]) @ vt
    out[3, :3] = b - a @ out[:3, :3]
    return out


def solve_hand(gender: str, src: dict, dst: dict) -> dict:
    """{left hand and finger bone: delta} matching the bare hands: the palm by wrist and knuckles, each
    finger bone by the stretch of curve it carries."""
    here, there = morrowind_fingers(gender), skyrim_fingers(gender, dst)
    wrists = [src['Bip01 L Hand'][3, :3], dst['NPC L Hand [LHnd]'][3, :3]]
    knuckles = np.array([there[d][0] for d in _KNUCKLES])
    back = np.cross(knuckles[0] - knuckles[3], knuckles.mean(axis=0) - wrists[1])
    curl = np.mean([there[d][-1] for d in _KNUCKLES], axis=0) - knuckles.mean(axis=0)
    back *= -np.sign(curl @ back) / np.linalg.norm(back)
    palms = []
    for wrist, fingers, up in zip(wrists, (here, there), (_HAND_BACK, back)):
        spine = _backed(np.array([wrist, fingers['1'][0]]), up)
        palms.append(np.vstack([[wrist, wrist], [fingers[d][0] for d in _KNUCKLES], spine]))
    out = {'Bip01 L Hand': _rigid(*palms)}
    thumb_back = _HAND_BACK @ out['Bip01 L Hand'][:3, :3]
    for bone, (digits, lo, hi) in _FINGERS.items():
        up = thumb_back if digits == '0' else back
        pairs = [(here[d][lo:hi], _backed(here[d], _HAND_BACK)[lo:hi], there[d][lo:hi], _backed(there[d], up)[lo:hi])
                 for d in digits]
        out['Bip01 L ' + bone] = _rigid(np.vstack([p for a, b, _c, _d in pairs for p in (a, b)]),
                                        np.vstack([p for _a, _b, c, d in pairs for p in (c, d)]))
    return out


# ---------------------------------------------------------------------------
# Limbs and trunk
# ---------------------------------------------------------------------------

def _pinned(rotation, joint, goal) -> np.ndarray:
    """The delta turning by `rotation` and carrying the rest `joint` onto `goal`."""
    out = np.eye(4)
    out[:3, :3], out[3, :3] = rotation, goal - joint @ rotation
    return out


def _aimed(start, joints, goals) -> np.ndarray:
    """The delta putting a segment's `joints` (head, end) along `goals`, turned the least from rotation `start`."""
    turn = aim_rotation(((joints[1] - joints[0]) @ start)[None], (goals[1] - goals[0])[None])
    return _pinned(start @ turn, joints[0], goals[0])


def _roll(rotation, axis) -> float:
    """Radians `rotation` (row-vector) turns about unit `axis`, in -pi..pi."""
    q = Rotation.from_matrix(rotation.T).as_quat()
    return float(np.angle(np.exp(2j * np.arctan2(q[:3] @ axis, q[3]))))


def solve(gender: str, src: dict, dst: dict, searched: dict) -> dict:
    """{bone: delta} of the wear pose: `searched`'s shoulders, everything else on Skyrim's joints."""
    joint = {b: m[3, :3] for b, m in src.items()}
    goal = {b: dst[sk][3, :3] for b, sk in SKYRIM.bone_map(src).items() if b in src and sk in dst}
    out = {**searched, **solve_hand(gender, src, dst)}
    trunk = _aimed(np.eye(3), [joint[b] for b in _TRUNK], [goal[b] for b in _TRUNK])
    out.update(dict.fromkeys(_TRUNK_BONES, trunk))
    out['Bip01 Neck'] = out['Bip01 Head'] = _pinned(np.eye(3), joint['Bip01 Neck'], goal['Bip01 Neck'])
    for bone, end in _AIMED:
        out[bone] = _aimed(searched[bone][:3, :3], (joint[bone], joint[end]), (goal[bone], goal[end]))
    foot, forearm, hand = 'Bip01 L Foot', 'Bip01 L Forearm', 'Bip01 L Hand'
    out[foot] = _pinned(searched[foot][:3, :3], joint[foot], goal[foot])
    axis = goal[hand] - goal[forearm]
    axis /= np.linalg.norm(axis)
    turn = out[forearm][:3, :3]
    roll = Rotation.from_rotvec(_FOREARM_ROLL * _roll(turn.T @ out[hand][:3, :3], axis) * axis).as_matrix().T
    out[forearm] = _pinned(turn @ roll, joint[forearm], goal[forearm])
    for bone in [b for b in out if ' L ' in b and b.replace(' L ', ' R ') in src]:
        out[bone.replace(' L ', ' R ')] = _MIRROR @ out[bone] @ _MIRROR
    return out


def main() -> None:
    """Write both genders' wear pose from the searched pose caches."""
    for female, gender in ((False, 'male'), (True, 'female')):
        src, dst = load_skeleton(SKEL_MORROWIND[female]), load_skeleton(SKYRIM.skeletons[female])
        pose = solve(gender, src, dst, load_pose_deltas(SEARCHED_POSE_MORROWIND[female]))
        path = paths.GENERATED / f"wear_pose_morrowind{'_female' if female else ''}.json"
        with open(path, 'w', encoding='utf-8') as fh:
            json.dump({'info': f'solved from {SEARCHED_POSE_MORROWIND[female].name}',
                       'delta_matrices': {b: m.flatten().tolist() for b, m in sorted(pose.items())}}, fh, indent=2)
        print(f'{path.name}: {len(pose)} bones')


if __name__ == '__main__':
    main()
