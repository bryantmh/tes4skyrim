"""The pose a dead person of Redguard lies in, as the ragdoll pose Skyrim keeps with a placed corpse.

redguard_poses.json's `bodies` name, for each body's model, the vertices round every joint; `skeleton` is the rest pose of
Skyrim's human skeleton. A pose is one row for each ragdoll bone: its place and angles from its parent.
See: docs/commentary/tes4_export_redguard.md#corpse-poses
"""
import json
from pathlib import Path

import numpy as np

from .redguard_scene import to_skyrim_dir, transform

TABLE = json.loads((Path(__file__).parent / 'redguard_poses.json').read_text(encoding='utf-8'))
#: The ragdoll's bones in the order Skyrim stores them, each after its parent.
BONES = ('COM', 'LThigh', 'LCalf', 'LFoot', 'RThigh', 'RCalf', 'RFoot', 'Spine', 'Spine1', 'Spine2', 'Neck', 'Head',
         'RUpperArm', 'RForearm', 'RHand', 'LUpperArm', 'LForearm', 'LHand')
#: How far along from the hips' own turn to the shoulders' each bone of the trunk is turned.
TRUNK = {'COM': 0.0, 'Spine': .34, 'Spine1': .67, 'Spine2': 1.0}
UP, FORWARD = np.array((0.0, 0.0, 1.0)), np.array((0.0, 1.0, 0.0))


def unit(v):
    """`v` one long."""
    return v / np.linalg.norm(v)


def frame(along, beside):
    """The rotation whose third column runs `along` and whose second leans toward `beside`."""
    z = unit(along)
    y = unit(beside - (beside @ z) * z)
    return np.column_stack([np.cross(y, z), y, z])


def carried(turn, was, now):
    """`turn` turned the shortest way further, so that it carries the direction `was` to `now`."""
    a, b = unit(turn @ was), unit(now)
    axis, cos = np.cross(a, b), a @ b
    if cos < -.9999:
        axis = unit(np.cross(a, UP if abs(a[2]) < .9 else FORWARD))
        return (2 * np.outer(axis, axis) - np.eye(3)) @ turn
    skew = np.array(((0, -axis[2], axis[1]), (axis[2], 0, -axis[0]), (-axis[1], axis[0], 0)))
    return (np.eye(3) + skew + skew @ skew / (1 + cos)) @ turn


def rest_pose():
    """{bone: (parent, its place from the parent, its rotation from the parent, its rotation, its place)} at rest."""
    out = {}
    for name, (parent, place, rotation) in TABLE['skeleton'].items():
        place, rotation = np.array(place), np.array(rotation)
        turn, at = out[parent][3:] if parent else (np.eye(3), np.zeros(3))
        out[name] = (parent, place, rotation, turn @ rotation, at + turn @ place)
    return out


def joints(model, rotation, marks: dict) -> dict:
    """{joint: its place round the model's origin}, each the middle of its vertices, as the body lies in the world."""
    points = np.array([to_skyrim_dir(transform(v, rotation)) for v in model.vertices])
    return {name: points[spots].mean(0) for name, spots in marks.items()}


def limb(turns, rest, at, side: str, trunk) -> None:
    """Add to `turns` how one side's arm and leg are turned from rest, from the joints `at`.

    A leg faces where its knee points; the toes count only as far as it is straight (a kneeling foot points back)."""
    hip, ankle, toes = (at[side + name] for name in ('Hip', 'Ankle', 'Toes'))
    knee = at.get(side + 'Knee', (hip + ankle) / 2)
    was = {name: rest[side + name][4] for name in ('Thigh', 'Calf', 'Foot', 'Toe', 'UpperArm', 'Forearm', 'Hand', 'Finger')}
    thigh, calf = unit(knee - hip), unit(ankle - knee)
    ahead = max(thigh @ calf, 0.0) * unit(toes - ankle) + 3 * (thigh - calf)
    turns[side + 'Thigh'] = frame(knee - hip, ahead) @ frame(was['Calf'] - was['Thigh'], FORWARD).T
    turns[side + 'Calf'] = carried(turns[side + 'Thigh'], was['Foot'] - was['Calf'], ankle - knee)
    turns[side + 'Foot'] = carried(turns[side + 'Calf'], was['Toe'] - was['Foot'], toes - ankle)
    shoulder, elbow, wrist, tips = (at[side + name] for name in ('Shoulder', 'Elbow', 'Wrist', 'Tips'))
    turns[side + 'UpperArm'] = carried(trunk, was['Forearm'] - was['UpperArm'], elbow - shoulder)
    if np.linalg.norm(np.cross(unit(elbow - shoulder), unit(wrist - elbow))) > .25:
        turns[side + 'UpperArm'] = (frame(elbow - shoulder, wrist - elbow)
                                    @ frame(was['Forearm'] - was['UpperArm'], was['Hand'] - was['Forearm']).T)
    turns[side + 'Forearm'] = carried(turns[side + 'UpperArm'], was['Hand'] - was['Forearm'], wrist - elbow)
    turns[side + 'Hand'] = carried(turns[side + 'Forearm'], was['Finger'] - was['Hand'], tips - wrist)


def turned(rest, at: dict) -> dict:
    """{bone: how far it is turned from rest, in the world} for a body with its joints `at`."""
    spine, waist = at['Neck'] - (at['LHip'] + at['RHip']) / 2, unit(at['RHip'] - at['LHip'])
    chest = unit(at['RShoulder'] - at['LShoulder'])
    turns = {name: frame(spine, waist * (1 - share) + chest * share) @ frame(UP, np.array((1.0, 0.0, 0.0))).T
             for name, share in TRUNK.items()}
    face = at['Face'] - at['Head']
    turns['Head'] = frame(at['Crown'] - at['Neck'], face) @ frame(UP, FORWARD).T
    turns['Neck'] = frame(at['Crown'] - at['Neck'], unit(face) + turns['Spine2'] @ FORWARD) @ frame(UP, FORWARD).T
    for side in 'LR':
        limb(turns, rest, at, side, turns['Spine2'])
    return turns


def angles(m) -> tuple:
    """The angles about x, y and z by which Skyrim stores the rotation `m`."""
    return tuple(-a for a in (np.arctan2(-m[1, 2], m[2, 2]), np.arcsin(np.clip(m[0, 2], -1, 1)), np.arctan2(-m[0, 1], m[0, 0])))


def corpse_pose(model, rotation, body: str):
    """(the 18 rows (x, y, z, three angles), {bone: its place round the model's origin}) of a dead body; None without marks."""
    marks = TABLE['bodies'].get(body)
    if marks is None:
        return None
    at, rest = joints(model, rotation, marks), rest_pose()
    turns, world, rows, places = turned(rest, at), {}, [], {}
    for name, (parent, place, own, whole, _) in rest.items():
        if name in turns:
            world[name] = turns[name] @ whole
        else:
            world[name] = world[parent] @ own if parent in world else whole
        places[name] = places[parent] + world[parent] @ place if parent in places else place
        if name == 'COM':
            places[name] = (at['LHip'] + at['RHip']) / 2
        if name in BONES:
            up = world[parent] if name != 'COM' else np.eye(3)
            rows.append((*(place if name != 'COM' else np.zeros(3)), *angles(up.T @ world[name])))
    return rows, places
