"""Clips of Redguard's people at what they do, posed on Skyrim's skeleton from the joints of Redguard's own frames.

The export's act_clips.json holds, frame by frame, where every joint and the prop in hand were. Each limb is turned as
theirs was, the body stands on its feet where theirs stood, and the prop is carried by the bone Skyrim's animated
objects hang from. act_skin_redguard keeps the body, the prop and the floor out of each other. One who `rides` sits in the
first prop, legs and all, where Redguard's body sat: nothing of it is moved off the machine but the hands, which lie on it.
See: docs/commentary/tes4_export_redguard.md#act-clips
"""

import math

import numpy as np

from asset_convert.havok.act_skin_redguard import (CLOTH, SKIRT, Skin, bend_feet, clear_hands, lower_hands, lowest, open_knees,
                                                    prop_moves, reach)
from asset_convert.havok.clip_retarget import Skeleton
from asset_convert.havok.kf_decode import DecodedClip
from asset_convert.havok.rope_clips_redguard import FPS, Layout, Poser, world_clip
from tes4_export.redguard_poses import rest_pose, turned, unit

#: How far along the hand the palm is, and how far the fingers' joints close at ease and round a prop.
PALM_ALONG, AT_EASE, GRIPPED = 6.0, 0.22, 0.95
#: How far over the points of Redguard's thin hands a palm of Skyrim's lies.
PALM_LIFT = np.array((0.0, 0.0, 2.5))
#: A prop's middle nearer to a hand than the first is carried by it; farther than the second it lies where Redguard's lay.
CARRIED, LYING = 24.0, 34.0
#: How much of its hem's sideways spread a skirt's knee is given: Skyrim's cloth tears over knees set wide.
HEM_SPREAD = 0.35
#: A leg as straight as it is seen to get, to one quite straight.
STRAIGHTEST = 1.01
#: Seconds a clip of one frame lasts.
STILL_SECONDS = 1.0


def _bent(hip, ankle, toward, length: float) -> np.ndarray:
    """The knee between `hip` and `ankle`, for a thigh and a calf of `length`, on the side of `toward`."""
    across = ankle - hip
    half = min(np.linalg.norm(across) / 2, length * 0.995)
    along = unit(across)
    out = toward - hip - ((toward - hip) @ along) * along
    return hip + along * half + unit(out) * math.sqrt(length * length - half * half)


def leg_length(clips: dict) -> float:
    """Half of the farthest any ankle is from its hip in a person's clips: the length of a thigh."""
    return max(math.dist(frame['joints'][side + 'Hip'], frame['joints'][side + 'Ankle'])
               for spec in clips.values() for frame in spec['frames'] for side in 'LR') / 2 * STRAIGHTEST


def _knees(at: dict, length: float) -> dict:
    """`at` with the knees a skirt hides, from its hem, for a thigh and a calf of `length`."""
    if 'RKnee' in at:
        return at
    out = dict(at)
    for side in 'LR':
        hip, ankle = at[side + 'Hip'], at[side + 'Ankle']
        ahead = (at[side + 'Toes'] - ankle) * (1, 1, 0) + at[side + 'Hem'] - (hip + ankle) / 2
        ahead = ahead * (HEM_SPREAD, 1.0, 1.0)
        out[side + 'Knee'] = _bent(hip, ankle, (hip + ankle) / 2 + ahead, length)
    return out


def between(frames: list, seconds: float, fps: float, loop: bool) -> dict:
    """The joints and props `seconds` into the clip, on the way from one of Redguard's frames to the next."""
    at = seconds * fps
    first = min(int(at), len(frames) - 1)
    after = (first + 1) % len(frames) if loop else min(first + 1, len(frames) - 1)
    share = at - int(at) if first == int(at) else 0.0
    a, b = frames[first], frames[after]
    mixed = lambda p, q: np.array(p) * (1 - share) + np.array(q) * share
    out = {'joints': {name: mixed(place, b['joints'][name]) for name, place in a['joints'].items()}}
    out['props'] = []
    for (place, turn), (place_after, turn_after) in zip(a.get('props', ()), b.get('props', ())):
        u, _, vt = np.linalg.svd(mixed(turn, turn_after))
        out['props'].append((mixed(place, place_after), u @ vt))
    return out


def _curl(pose: Poser, side: str, angle: float) -> None:
    """Close the fingers of a hand, each joint by `angle`."""
    for finger in range(1, 5):
        for joint in range(3):
            across = pose.world()[pose.names[f'{side} Hand']][0, :3]
            pose.turn(f'{side} Finger{finger}{joint}', across, angle)


def _grounded(pose: Poser, skin: Skin, at: dict) -> None:
    """Move the body so that its ankles stand over Redguard's and its lowest skin is on the floor."""
    world, names = pose.world(), pose.names
    feet = sum(world[names[f'{s} Foot']][3, :3] for s in 'LR') / 2
    over = (at['LAnkle'] + at['RAnkle']) / 2 - feet
    pose.pos[names['COM']] = world[names['COM']][3, :3] + (over[0], over[1], -lowest(pose, skin))


def _carried(pose: Poser, at: dict, prop: tuple) -> tuple:
    """(where the prop goes, {side: how far (0 to 1) that hand carries it}, {side: where that hand would have it}).

    It goes by the hand that carries it, or where Redguard's lies."""
    middle, world, palms = prop[0], pose.world(), {}
    for side in 'LR':
        hand = world[pose.names[f'{side} Hand']]
        theirs = (at[side + 'Wrist'] + at[side + 'Tips']) / 2
        palms[side] = (np.linalg.norm(middle - theirs), hand[3, :3] + hand[2, :3] * PALM_ALONG + middle - theirs)
    near = {side: float(np.clip((LYING - away) / (LYING - CARRIED), 0.0, 1.0)) for side, (away, _) in palms.items()}
    free = 1.0 - max(near.values())
    held = sum(near[side] * place for side, (_, place) in palms.items()) / (sum(near.values()) or 1.0)
    return middle * free + held * (1.0 - free), near, {side: place for side, (_, place) in palms.items()}


def _hold(poses: list, skin: Skin, shown: list, solid: np.ndarray, bone: str, loop: bool) -> None:
    """Put the prop's bone where Redguard's prop was, off the body and the floor, and the hands that carry it on it."""
    props = [moment['props'][0] for moment in shown]
    turns = [turn.T for _, turn in props]
    carried = [_carried(pose, moment['joints'], moment['props'][0]) for pose, moment in zip(poses, shown)]
    lows = [(solid @ turn + place)[:, 2].min() for turn, (place, _) in zip(turns, props)]
    moves = prop_moves(poses, skin, [solid @ turn + place for turn, (place, _, _) in zip(turns, carried)], lows, CLOTH, loop)
    for pose, turn, move, (place, near, palms) in zip(poses, turns, moves, carried):
        pose.pos[pose.names[bone]], pose.rot[pose.names[bone]] = place + move, turn
        for side, share in near.items():
            reach(pose, side, (place + move - palms[side]) * share)


def _turned(skel: Skeleton, joints: dict, grip: str) -> Poser:
    """One moment's body, every limb turned as Redguard's, the hands `grip` names closed."""
    pose = Poser(skel, Layout(0.0, 0.0, 0.0, 0.0))
    named = {name: name if len(name) < 3 or name[0] not in 'LR' else f'{name[0]} {name[1:]}' for name in rest_pose()}
    for name, turn in turned(rest_pose(), joints).items():
        bone = pose.names[named[name] if named[name] in pose.names else f'{named[name]}0']
        pose.rot[bone] = skel.world[bone][:3, :3] @ turn.T
    for side in 'LR':
        _curl(pose, side, GRIPPED if side in grip else AT_EASE)
    return pose


def _posed(skin: Skin, skel: Skeleton, joints: dict, grip: str) -> Poser:
    """One moment's body, as Redguard's, on the floor."""
    pose = _turned(skel, joints, grip)
    open_knees(pose)
    bend_feet(pose, skin)
    _grounded(pose, skin, joints)
    lower_hands(pose, skin, {side: joints[side + 'Tips'][2] for side in 'LR'})
    return pose


def _riding(skel: Skeleton, moment: dict, bones: list) -> Poser:
    """One moment's rider, hips and palms where Redguard's are, and the machine's parts on their `bones`."""
    joints = moment['joints']
    pose = _turned(skel, joints, '')
    world, names = pose.world(), pose.names
    hips = sum(world[names[f'{side} Thigh']][3, :3] for side in 'LR') / 2
    pose.pos[names['COM']] = world[names['COM']][3, :3] + (joints['LHip'] + joints['RHip']) / 2 - hips
    for side in 'LR':
        hand = pose.world()[names[f'{side} Hand']]
        reach(pose, side, (joints[side + 'Wrist'] + joints[side + 'Tips']) / 2 + PALM_LIFT - hand[3, :3] - hand[2, :3] * PALM_ALONG)
    for bone, (place, turn) in zip(bones, moment['props']):
        pose.pos[names[bone]], pose.rot[names[bone]] = place, turn.T
    return pose


def act_frames(skin: Skin, skel: Skeleton, shown: list, spec: dict, leg: float, held: dict) -> list:
    """The world pose of every moment `shown` of a clip of the person `held`, whose props have the points `solid`."""
    bones = list(held['props'].values())
    if held['rides']:
        return [_riding(skel, moment, bones).world() for moment in shown]
    loop, cloth = bool(spec.get('loop')), SKIRT if 'RHem' in shown[0]['joints'] else CLOTH
    shown = [{**moment, 'joints': _knees(moment['joints'], leg)} for moment in shown]
    poses = [_posed(skin, skel, moment['joints'], spec.get('grip', '')) for moment in shown]
    clear_hands(poses, skin, cloth, loop)
    if bones:
        _hold(poses, skin, shown, np.array(held['solid'][0]), bones[0], loop)
        clear_hands(poses, skin, 0.0, loop)
    return [pose.world() for pose in poses]


def act_moments(spec: dict, fps: float) -> tuple:
    """(a clip's length in seconds, the joints and props at each of its frames; a loop's last, its first again, left out)."""
    frames, loop = spec['frames'], bool(spec.get('loop'))
    seconds = STILL_SECONDS if len(frames) == 1 else (len(frames) if loop else len(frames) - 1) / fps
    count = max(int(round(seconds * FPS)), 1)
    if len(frames) == 1:
        return seconds, [between(frames, 0.0, 0.0, loop)]
    return seconds, [between(frames, f * seconds / count, fps, loop) for f in range(count + (not loop))]


def act_clip(skin: Skin, skel: Skeleton, name: str, spec: dict, fps: float, leg: float, held: dict) -> DecodedClip:
    """One clip `spec` ({'frames', 'loop', 'grip'}) of the person `held` of the export, at its pace, on the body `skin`."""
    seconds, shown = act_moments(spec, fps)
    poses = act_frames(skin, skel, shown, spec, leg, held)
    if len(poses) == 1:
        poses = poses * (int(round(seconds * FPS)) + 1)
    elif spec.get('loop'):
        poses = poses + poses[:1]
    return world_clip(skel, name, seconds, poses)
