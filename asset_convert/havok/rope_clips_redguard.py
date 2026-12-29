"""The player's clips on a Redguard rope, posed on Skyrim's own skeleton.

Hanging, the hands grip the rope one above the other and the knees clamp it; `kick` throws the legs ahead
of a forward swing or lets them trail a backward one, and `lean` turns the whole body about the grip, in line
with the rope. Climbing is hand over hand at the runtime's climbing speed. Taking hold, one hand after the other
comes up before the body and closes; letting go, both open and draw back the same way.
See: docs/commentary/tes4_export_redguard.md#rope-animation
"""

import math
from dataclasses import dataclass

import numpy as np

from asset_convert.havok.clip_retarget import (Skeleton, axis_angle,
                                               mat_to_quat_wxyz)
from asset_convert.havok.kf_decode import BoneTrack, DecodedClip


@dataclass(frozen=True)
class Layout:
    """How a view hangs: the rope's line ahead of the feet, each hand's height, where a climbing hand takes hold,
    and how far the body is moved (forward, up) from its third-person place.

    First person shows only the arms, so its body may stand anywhere: the hands stay in the view and
    the rope clear of the camera."""
    ahead: float
    right: float
    left: float
    top: float
    shift: tuple = (0.0, 0.0)


#: Each view's layout; `ahead` is redguard_rope.cpp's kBodyBehind and kBodyBehindFirst.
THIRD, FIRST = Layout(17.0, 128.0, 115.0, 133.0), Layout(32.0, 130.0, 112.0, 137.0, (9.0, 6.0))
#: The grip's height over the feet, which the body leans about (redguard_rope.cpp kHandHeight).
GRIP_HEIGHT = 120.0
#: redguard_rope.cpp kClimbSpeed.
CLIMB_SPEED = 100.0
FPS = 30.0
HANG_SECONDS, CLIMB_SECONDS = 2.4, 0.7
#: Taking hold (redguard_rope_anim.cpp kGrabSeconds; the body is there after redguard_rope.cpp kSettleSeconds), letting go.
GRAB_SECONDS, RELEASE_SECONDS = 0.45, 0.4
#: When each hand starts for the rope and has it, 0..1 through taking hold; and leaves it and is back, through letting go.
GRAB_HANDS = {'R': (0.0, 0.72), 'L': (0.18, 0.92)}
RELEASE_HANDS = {'R': (0.12, 1.0), 'L': (0.0, 0.85)}
#: A free hand's place: outward, ahead of the feet and up; and the share of its way after which it closes.
FREE_HAND, CLOSES_AT = (15.0, 12.0, 76.0), 0.7
#: Every lean (radians) and kick a clip is made for; the graph blends between them.
LEANS = (-1.4, -0.95, -0.47, 0.0, 0.47, 0.95, 1.4)
KICKS = (-1.0, 0.0, 1.0)

SIDES = {'L': -1.0, 'R': 1.0}
#: Where the rope crosses the palm, along the hand's fingers and out of its palm.
PALM_ALONG, PALM_OUT = 7.2, 3.1
#: The converted rope's radius (its model is 4 wide), and half a finger's thickness.
ROPE_RADIUS, FINGER_RADIUS = 2.0, 0.55
#: How far a finger joint can close, a fingertip's length, and the steps its closing is tried in.
CURL_MOST, FINGERTIP, CURL_STEPS = 1.45, 1.8, 59
#: Where each thumb bone points in the hand (toward the index, the hand's back, the fingers): across the rope.
THUMB = ((0.75, -0.35, 0.35), (0.45, -0.85, 0.25), (0.25, -0.95, 0.20))

#: Ankle (outward, forward of the feet, up), left and right, for a trailing, hanging and thrown-forward kick.
ANKLES = {-1.0: ((3.5, -22.0, 20.0), (5.0, -30.0, 27.0)),
          0.0: ((1.0, 21.5, 14.0), (2.5, 9.5, 17.0)),
          1.0: ((6.0, 44.0, 31.0), (6.0, 37.0, 21.0))}
#: Pelvis (forward, up) and the spine's bend (radians, back positive), per kick.
PELVIS = {-1.0: (-5.0, 60.5), 0.0: (-3.0, 60.5), 1.0: (3.0, 61.0)}
ARCH = {-1.0: 0.10, 0.0: 0.02, 1.0: 0.16}
#: Which way the knees point (outward, forward, up), per kick.
KNEES = {-1.0: (0.25, 1.0, -0.3), 0.0: (0.45, 1.0, 0.2), 1.0: (0.2, 0.6, 1.0)}


def _unit(v) -> np.ndarray:
    """`v` at length 1."""
    v = np.asarray(v, dtype=np.float64)
    return v / np.linalg.norm(v)


def _between(table: dict, kick: float) -> np.ndarray:
    """`table`'s value at `kick`, between its -1, 0 and 1 entries."""
    keys = sorted(table)
    values = np.array([table[k] for k in keys], dtype=np.float64)
    flat = values.reshape(len(keys), -1)
    return np.array([np.interp(kick, keys, c) for c in flat.T]).reshape(values.shape[1:])


class Poser:
    """One frame's world pose, built bone by bone on the rest pose of `skel`."""

    def __init__(self, skel: Skeleton, layout: Layout):
        """Start from the rest pose."""
        self.skel, self.layout = skel, layout
        self.names = {n.split(' [')[0].removeprefix('NPC '): i for i, n in enumerate(skel.names)}
        self.rot = {}
        self.pos = {}

    def world(self) -> np.ndarray:
        """World matrices: the set rotations and positions, everything else following its parent."""
        out = np.empty_like(self.skel.local)
        for i, p in enumerate(self.skel.parents):
            out[i] = self.skel.local[i] if p < 0 else self.skel.local[i] @ out[p]
            if i in self.rot:
                out[i][:3, :3] = self.rot[i]
            if i in self.pos:
                out[i][3, :3] = self.pos[i]
        return out

    def at(self, name: str) -> np.ndarray:
        """A bone's world position now."""
        return self.world()[self.names[name]][3, :3]

    def turn(self, name: str, axis, angle: float) -> None:
        """Turn a bone about a world axis, from where its parent leaves it."""
        i = self.names[name]
        self.rot[i] = self.world()[i][:3, :3] @ axis_angle(np.asarray(axis, float), angle)

    def limb(self, upper: str, lower: str, end: str, target, pole, flex: float) -> None:
        """Two-bone IK: `end` at `target`, the joint toward `pole`; `flex` is the side of the upper bone's Y
        the lower one folds to."""
        rest = self.skel.world
        a, b, c = (rest[self.names[n]][3, :3] for n in (upper, lower, end))
        la, lb = np.linalg.norm(b - a), np.linalg.norm(c - b)
        start = self.at(upper)
        reach = np.asarray(target, float) - start
        d = min(np.linalg.norm(reach), (la + lb) * 0.995)
        u = _unit(reach)
        v = _unit(np.asarray(pole, float) - u * np.dot(pole, u))
        along = (la * la - lb * lb + d * d) / (2.0 * d)
        joint = start + u * along + v * math.sqrt(max(la * la - along * along, 0.0))
        z1, z2 = _unit(joint - start), _unit(start + u * d - joint)
        y = _unit(z2 - z1 * np.dot(z2, z1)) * flex
        x = np.cross(y, z1)
        self.rot[self.names[upper]] = np.array([x, y, z1])
        self.rot[self.names[lower]] = np.array([x, np.cross(z2, x), z2])


def _hand_frame(side: float, reach: float) -> np.ndarray:
    """A fist around an upright rope: fingers ahead and up (`reach` 0..1 up), the back of the hand outward."""
    fingers = _unit((-0.10 * side, 0.90, 0.12 + 0.28 * reach))
    back = np.array([side, 0.10, 0.0])
    back = _unit(back - fingers * np.dot(back, fingers))
    return np.array([np.cross(back, fingers), back, fingers])


def _touching_curl(joint, along, axis, rope) -> float:
    """How far a finger bone at `joint`, reaching `along`, turns about `axis` before it touches the upright rope
    through `rope`."""
    for curl in np.linspace(0.0, CURL_MOST, CURL_STEPS):
        a = (joint - rope)[:2]
        d = (along @ axis_angle(axis, curl))[:2]
        near = np.clip(-np.dot(a, d) / max(np.dot(d, d), 1e-9), 0.0, 1.0)
        if curl and np.linalg.norm(a + d * near) < ROPE_RADIUS + FINGER_RADIUS:
            return max(curl - CURL_MOST / (CURL_STEPS - 1), 0.0)
    return CURL_MOST


def _close_finger(pose: Poser, side: str, finger: int, rope, closed: float) -> None:
    """Close a finger round the rope through `rope`, each joint until its bone touches; `closed` 0..1 of that."""
    across = pose.rot[pose.names[f'{side} Hand']][0]
    bones = [pose.names[f'{side} Finger{finger}{j}'] for j in range(3)]
    parent = pose.world()[pose.skel.parents[bones[0]]]
    for i, after in zip(bones, bones[1:] + [None]):
        rest = pose.skel.local[i] @ parent
        reach = np.array([0.0, 0.0, FINGERTIP]) if after is None else pose.skel.local[after][3, :3]
        curl = _touching_curl(rest[3, :3], reach @ rest[:3, :3], across, rope) * closed
        parent = rest.copy()
        parent[:3, :3] = pose.rot[i] = rest[:3, :3] @ axis_angle(across, curl)


def _close_thumb(pose: Poser, side: str, closed: float) -> None:
    """Lay the thumb across the near side of the rope; `closed` 0..1 of the way from rest."""
    hand = pose.rot[pose.names[f'{side} Hand']]
    for joint, aim in enumerate(THUMB):
        i = pose.names[f'{side} Finger0{joint}']
        rest = pose.skel.local[i][:3, :3] @ pose.world()[pose.skel.parents[i]][:3, :3]
        target = _unit(np.array(aim) * (SIDES[side], 1.0, 1.0)) @ hand
        axis = np.cross(rest[2], target)
        angle = math.atan2(np.linalg.norm(axis), np.dot(rest[2], target))
        pose.rot[i] = rest @ axis_angle(_unit(axis), angle * closed)


def _grip(pose: Poser, side: str, height: float, off: float = 0.0) -> None:
    """Close a hand on the rope `height` above the feet; `off` holds it that far back from the rope, opening."""
    palm = np.array([SIDES[side] * off * 0.5, pose.layout.ahead - off, height])
    _hold(pose, side, palm, 1.0 - min(off / 14.0, 1.0) * 0.6)


def _hold(pose: Poser, side: str, palm: np.ndarray, closed: float) -> None:
    """A hand with its palm at `palm`, `closed` 0..1 round an upright rope there."""
    s, height = SIDES[side], palm[2]
    hand = _hand_frame(s, np.clip((height - 104.0) / 28.0, 0.0, 1.0))
    wrist = palm - hand[2] * PALM_ALONG + hand[1] * PALM_OUT
    pose.turn(f'{side} Clavicle', (0.0, s, 0.0), -0.012 * max(height - 100.0, 0.0))
    pose.limb(f'{side} UpperArm', f'{side} Forearm', f'{side} Hand', wrist, (s * 1.0, -0.25, -0.75), 1.0)
    pose.rot[pose.names[f'{side} Hand']] = hand
    for finger in range(1, 5):
        _close_finger(pose, side, finger, palm, closed)
    _close_thumb(pose, side, closed)


def _smooth(t: float) -> float:
    """0..1 eased from rest to rest."""
    t = min(max(t, 0.0), 1.0)
    return t * t * (3.0 - 2.0 * t)


def _reach(pose: Poser, side: str, height: float, way: float) -> None:
    """A hand `way` 0..1 from hanging free to its grip `height` up the rope: in before the body first, then up to it."""
    s, (ahead, up) = SIDES[side], pose.layout.shift
    free = np.array([s * FREE_HAND[0], FREE_HAND[1] + ahead, FREE_HAND[2] + up])
    grip = np.array([0.0, pose.layout.ahead, height])
    inward = 1.0 - (1.0 - way) ** 1.6
    palm = free + (grip - free) * np.array([inward, way, way])
    palm[1] -= 5.0 * math.sin(math.pi * way)
    _hold(pose, side, palm, _smooth((way - CLOSES_AT) / (1.0 - CLOSES_AT)))


def _torso(pose: Poser, pelvis, arch: float, sway: float, look: float) -> None:
    """The pelvis at (forward, up), the spine bent back by `arch` and swaying, the head lifted by `look`."""
    ahead, up = pose.layout.shift
    pose.pos[pose.names['COM']] = np.array([sway * 0.8, pelvis[0] + ahead, pelvis[1] + up])
    for bone in ('Spine', 'Spine1', 'Spine2'):
        pose.turn(bone, (1.0, 0.0, 0.0), arch)
    pose.turn('Neck', (1.0, 0.0, 0.0), look * 0.4 - arch)
    pose.turn('Head', (1.0, 0.0, 0.0), look * 0.6 - arch)


def _legs(pose: Poser, ankles, knees) -> None:
    """Ankles at (outward, forward, up) left and right, toes pointed down."""
    for side, ankle in zip('LR', ankles):
        s = SIDES[side]
        ahead, up = pose.layout.shift
        pose.limb(f'{side} Thigh', f'{side} Calf', f'{side} Foot', (ankle[0] * s, ankle[1] + ahead, ankle[2] + up),
                  (knees[0] * s, knees[1], knees[2]), -1.0)
        pose.turn(f'{side} Foot', (1.0, 0.0, 0.0), -0.55)


def _hang_body(kick: float, a: float) -> tuple:
    """(pelvis, arch, ankles, knees) of a hold at `kick`, at the angle `a` of its slow sway."""
    pelvis = _between(PELVIS, kick) + (0.8 * math.sin(a), 0.7 * math.sin(a + 0.6))
    ankles = _between(ANKLES, kick)
    ankles[:, 1] += 1.4 * math.sin(a - 0.9)
    ankles[:, 2] += 0.7 * math.sin(a + 0.6)
    return pelvis, float(_between(ARCH, kick)) + 0.012 * math.sin(a), ankles, _between(KNEES, kick)


def _free_body(skel: Skeleton) -> tuple:
    """(pelvis, arch, ankles, knees) of a body off the rope: the skeleton's own stand, a little bent at the knee."""
    at = {n.split(' [')[0].removeprefix('NPC '): skel.world[i][3, :3] for i, n in enumerate(skel.names)}
    ankles = np.array([(abs(at[f'{s} Foot'][0]), at[f'{s} Foot'][1], at[f'{s} Foot'][2]) for s in 'LR'])
    return at['COM'][1:3] - (0.0, 1.5), 0.0, ankles, np.array([0.1, 1.0, 0.0])


def catch_frame(skel: Skeleton, layout: Layout, hands: dict, phase: float, going: bool) -> np.ndarray:
    """World pose `phase` 0..1 through taking hold, or with `going` letting go; `hands` times each hand's way."""
    pose = Poser(skel, layout)
    on = 1.0 - _smooth(phase) if going else _smooth(phase)
    pelvis, arch, ankles, knees = (f + (h - f) * on for f, h in zip(_free_body(skel), _hang_body(0.0, 0.0)))
    _torso(pose, pelvis, arch, 0.0, 0.18 * on)
    _legs(pose, ankles, knees)
    for side, height in (('R', layout.right), ('L', layout.left)):
        start, end = hands[side]
        way = _smooth((phase - start) / (end - start))
        _reach(pose, side, height, 1.0 - way if going else way)
    return pose.world()


def hang_frame(skel: Skeleton, layout: Layout, kick: float, phase: float) -> np.ndarray:
    """World pose of a still hold at `kick`, `phase` 0..1 through its slow sway."""
    a = 2.0 * math.pi * phase
    pose = Poser(skel, layout)
    pelvis, arch, ankles, knees = _hang_body(kick, a)
    _torso(pose, pelvis, arch, math.sin(a), 0.18)
    _legs(pose, ankles, knees)
    _grip(pose, 'R', layout.right)
    _grip(pose, 'L', layout.left)
    return pose.world()


def _hand_height(top: float, t: float) -> tuple:
    """(height, off the rope) of a climbing hand `t` 0..1 through its cycle: held from `top` as the body rises, then
    reaching up again."""
    held = 0.56
    drop = CLIMB_SPEED * CLIMB_SECONDS * held
    if t < held:
        return top - drop * t / held, 0.0
    u = (t - held) / (1.0 - held)
    return top - drop * (0.5 + 0.5 * math.cos(math.pi * u)), 9.0 * math.sin(math.pi * u)


def climb_frame(skel: Skeleton, layout: Layout, phase: float) -> np.ndarray:
    """World pose climbing up, `phase` 0..1 through one pull of each hand."""
    a = 2.0 * math.pi * phase
    pose = Poser(skel, layout)
    _torso(pose, (-3.0, 60.5 + 1.5 * math.cos(2.0 * a)), 0.0, 2.5 * math.sin(a), 0.35)
    pose.turn('Spine2', (0.0, 1.0, 0.0), 0.10 * math.sin(a))
    pull = 0.5 + 0.5 * math.sin(2.0 * a)
    _legs(pose, ((1.0, 21.5, 12.0 + 13.0 * pull), (2.5, 9.5, 15.0 + 13.0 * pull)), (0.5, 1.0, 0.2))
    for side, offset in (('R', 0.0), ('L', 0.5)):
        _grip(pose, side, *_hand_height(layout.top, (phase + offset) % 1.0))
    return pose.world()


def leaned(world: np.ndarray, skel: Skeleton, layout: Layout, lean: float) -> np.ndarray:
    """`world` with every bone under COM turned `lean` about the grip, in line with the rope."""
    pivot = np.array([0.0, layout.ahead, GRIP_HEIGHT])
    turn = np.eye(4)
    turn[:3, :3] = axis_angle(np.array([1.0, 0.0, 0.0]), lean)
    turn[3, :3] = pivot - pivot @ turn[:3, :3]
    out, body = world.copy(), {next(i for i, n in enumerate(skel.names) if n.startswith('NPC COM'))}
    for i, parent in enumerate(skel.parents):
        if parent in body:
            body.add(i)
    for i in body:
        out[i] = world[i] @ turn
    return out


def clip(skel: Skeleton, layout: Layout, name: str, seconds: float, frame, lean: float, loop: bool = True) -> DecodedClip:
    """A clip of `frame(skel, layout, phase)` leaned by `lean`, as bone tracks; a loop ends as it began."""
    count = int(round(seconds * FPS))
    return world_clip(skel, name, seconds, [leaned(frame(skel, layout, (f % count if loop else f) / count), skel, layout, lean)
                                            for f in range(count + 1)])


def world_clip(skel: Skeleton, name: str, seconds: float, worlds: list) -> DecodedClip:
    """A clip of the world poses `worlds`, evenly spaced over `seconds`, as bone tracks."""
    locals_ = []
    for world in worlds:
        locals_.append([w if p < 0 else w @ np.linalg.inv(world[p]) for w, p in zip(world, skel.parents)])
    local = np.array(locals_)
    tracks = []
    for i, bone in enumerate(skel.names):
        quats = np.array([mat_to_quat_wxyz(m[:3, :3] / np.linalg.norm(m[0, :3])) for m in local[:, i]])
        for f in range(1, len(quats)):
            if np.dot(quats[f], quats[f - 1]) < 0.0:
                quats[f] = -quats[f]
        tracks.append(BoneTrack(bone, local[:, i, 3, :3], quats))
    return DecodedClip(name, seconds, 0, 1.0, np.arange(len(worlds)) * seconds / (len(worlds) - 1), tracks)


def rope_clips(skel: Skeleton, layout: Layout) -> list:
    """Every rope clip on `skel`: hanging per kick and lean, the others per lean."""
    out = []
    for i, lean in enumerate(LEANS):
        for k, kick in enumerate(KICKS):
            out.append(clip(skel, layout, f'hang{k}_{i}', HANG_SECONDS,
                            lambda s, v, p, kick=kick: hang_frame(s, v, kick, p), lean))
        out.append(clip(skel, layout, f'up_{i}', CLIMB_SECONDS, climb_frame, lean))
        out.append(clip(skel, layout, f'down_{i}', CLIMB_SECONDS,
                        lambda s, v, p: climb_frame(s, v, (1.0 - p) % 1.0), lean))
        out.append(clip(skel, layout, f'grab_{i}', GRAB_SECONDS,
                        lambda s, v, p: catch_frame(s, v, GRAB_HANDS, p, False), lean, loop=False))
        out.append(clip(skel, layout, f'release_{i}', RELEASE_SECONDS,
                        lambda s, v, p: catch_frame(s, v, RELEASE_HANDS, p, True), lean, loop=False))
    return out
