"""A pistol in each hand: clips composed from the one-handed set, whose right arm is mirrored onto the left.

Neither Fallout ships a clip for two guns, so every clip of the pair is made here: the aim, the walks, the draw,
the shot of either gun or of both, and a reload that lowers both guns and brings them back.
See: docs/commentary/asset_convert_falloutnv.md#gun-pair
"""

import numpy as np

from asset_convert.havok.clip_retarget import (Skeleton, compose, mat_to_quat_wxyz, one_hemisphere,
                                               source_locals)
from asset_convert.havok.gun_vocabulary_falloutnv import (ATTACK_ACTIONS, LOOP_ACTION, PAIR_BOTH, PAIR_CLASSES, PAIR_LEFT, PAIR_RIGHT,
                                                          PAIR_SOURCE_CLASS)
from asset_convert.havok.kf_decode import BoneTrack, DecodedClip

#: Reflection across the body's middle plane.
MIRROR = np.diag([-1.0, 1.0, 1.0])
#: The held gun's own side axis (barrel X, up Y, side Z): the left model is not mirrored, so its side flips back.
GUN_SIDE = np.diag([1.0, 1.0, -1.0])
#: The bones a held weapon hangs on, right and left.
HELD_BONES = ('Weapon', 'Shield')
#: The torso, turned halfway to its mirror image so both shoulders face the target.
TORSO = ('NPC Spine [Spn0]', 'NPC Spine1 [Spn1]', 'NPC Spine2 [Spn2]')
#: The clips' sampling step.
FRAME_SECONDS = 1.0 / 30.0
#: The first bone of an arm.
CLAVICLE = 'NPC R Clavicle [RClv]'
#: The shoulder joint an arm swings about.
UPPER_ARM = 'NPC R UpperArm [RUar]'
#: The point the first-person arms mirror about.
LOOK_NODE = 'NPC LookNode [Look]'
#: The shots a pair plays, whatever clip its guns name: one shot, and the held fire of an automatic.
PAIR_ATTACKS = ('attackright', LOOP_ACTION)
#: The class of each pair clip that fires, by the arms that move in it.
FIRING_ARMS = {PAIR_RIGHT: (True, False), PAIR_LEFT: (False, True), PAIR_BOTH: (True, True)}


def left_name(name: str) -> str:
    """The left-hand twin of a right-hand bone name."""
    return HELD_BONES[1] if name == HELD_BONES[0] else name.replace('NPC R ', 'NPC L ').replace('[R', '[L')


def _subtree(skel: Skeleton, root: str) -> list:
    """`root`'s index and every bone's under it, parents first."""
    inside = {skel.index[root]}
    for i, parent in enumerate(skel.parents):
        if parent in inside:
            inside.add(i)
    return sorted(inside)


def arm_pairs(skel: Skeleton) -> list:
    """[(right bone, left bone)] indices of the whole arm, clavicle first."""
    return [(i, skel.index[left_name(skel.names[i])]) for i in _subtree(skel, CLAVICLE)
            if left_name(skel.names[i]) in skel.index]


def straight_ahead(world, held: int) -> np.ndarray:
    """The turn about the vertical that points the barrel of bone `held` straight ahead."""
    x, y = world[held][0, :2]
    c, s = np.array([y, x]) / np.hypot(x, y)
    return np.array([[c, s, 0.0], [-s, c, 0.0], [0.0, 0.0, 1.0]])


def _unit(m) -> np.ndarray:
    """The rotation of a 4x4, its scale taken out."""
    return m[:3, :3] / np.linalg.norm(m[0, :3])


def _bone_mirrors(skel: Skeleton, pairs: list) -> dict:
    """{right bone: 3x3} taking the reflected right bone's axes onto the left bone's, from the rest pose."""
    held = skel.index[HELD_BONES[0]]
    return {r: GUN_SIDE if r == held else _unit(skel.world[left]) @ np.linalg.inv(_unit(skel.world[r]) @ MIRROR)
            for r, left in pairs}


def _halfway(a, b) -> np.ndarray:
    """The rotation midway between two."""
    q = one_hemisphere(np.array([mat_to_quat_wxyz(a), mat_to_quat_wxyz(b)])).sum(axis=0)
    w, x, y, z = q / np.linalg.norm(q)
    col = np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - w * z), 2 * (x * z + w * y)],
                    [2 * (x * y + w * z), 1 - 2 * (x * x + z * z), 2 * (y * z - w * x)],
                    [2 * (x * z - w * y), 2 * (y * z + w * x), 1 - 2 * (x * x + y * y)]])
    return col.T


class PairComposer:
    """Turns retargeted one-handed clips into the pair's, on one skeleton."""

    def __init__(self, skel: Skeleton, first_person: bool, aim_local=None):
        """`first_person` keeps the torso, whose skin is not drawn, and mirrors the arm about the look node.
        `aim_local`, the one-handed level aim's locals, gives the third-person arms' swing to straight ahead."""
        self.skel, self.first_person = skel, first_person
        self.swing = None if first_person or aim_local is None else straight_ahead(
            skel.fk(aim_local), skel.index[HELD_BONES[0]])
        self.pairs = arm_pairs(skel)
        self.arms = {i for pair in self.pairs for i in pair}
        self.mirrors = _bone_mirrors(skel, self.pairs)
        self.torso = [skel.index[n] for n in TORSO]
        self.torso_mirrors = {i: _unit(skel.world[i]) @ np.linalg.inv(_unit(skel.world[i]) @ MIRROR)
                              for i in self.torso}

    def _face_arm(self, world) -> None:
        """Third person: the right clavicle of `world` turns as the squared torso does, and the arm below swings
        about its shoulder until the barrel points where the body faces."""
        if self.first_person:
            return
        clavicle = self.skel.index[CLAVICLE]
        chest = self.torso[-1]
        now = _unit(world[chest])
        carried = np.linalg.inv(now) @ _halfway(now, self.torso_mirrors[chest] @ now @ MIRROR)
        world[clavicle][:3, :3] = world[clavicle][:3, :3] @ carried
        if self.swing is None:
            return
        arm = _subtree(self.skel, UPPER_ARM)
        shoulder = world[arm[0]][3, :3].copy()
        for i in arm:
            world[i][:3, :3] = world[i][:3, :3] @ self.swing
            world[i][3, :3] = (world[i][3, :3] - shoulder) @ self.swing + shoulder

    def _square_torso(self, world, turn: dict) -> None:
        """Adds each torso bone's rotation halfway to its mirror image to `turn`."""
        for i in self.torso:
            now = _unit(world[i])
            turn[i] = _halfway(now, self.torso_mirrors[i] @ now @ MIRROR)

    def frame(self, local, still_local, moves: tuple) -> np.ndarray:
        """One frame's locals: each arm from `local` where it moves, else from `still_local`."""
        skel, out = self.skel, local.copy()
        posed, still = skel.fk(local), skel.fk(still_local)
        self._face_arm(posed)
        self._face_arm(still)
        turn = {i: _unit(posed[i]) for i, p in enumerate(skel.parents) if p >= 0 and p in self.torso}
        if not self.first_person:
            self._square_torso(posed, turn)
        for right, left in self.pairs:
            turn[right] = _unit((posed if moves[0] else still)[right])
            turn[left] = self.mirrors[right] @ _unit((posed if moves[1] else still)[right]) @ MIRROR
        world = np.empty_like(out)
        middle = 2 * posed[skel.index[LOOK_NODE]][3, 0] if self.first_person else 0.0
        twins, rights = {left: right for right, left in self.pairs}, {right for right, _ in self.pairs}
        for i, parent in enumerate(skel.parents):
            if i in turn:
                place = (still_local if i in rights and not moves[0] else local)[i][3, :3]
                source = posed if moves[1] else still
                if i in twins:
                    place = self._twin_place(i, twins[i], source, world[parent], middle)
                out[i] = compose(place, turn[i] @ np.linalg.inv(_unit(world[parent])))
            world[i] = out[i] if parent < 0 else out[i] @ world[parent]
        return out

    def _twin_place(self, left: int, right: int, source, parent, middle: float) -> np.ndarray:
        """The left bone's local position: its rest, or the reflected right bone's where that one is animated."""
        name = self.skel.names[right]
        if name != HELD_BONES[0] and not (self.first_person and name == CLAVICLE):
            return self.skel.local[left][3, :3]
        if name == HELD_BONES[0]:
            hand = source[self.skel.parents[right]]
            offset = (source[right][3, :3] - hand[3, :3]) @ MIRROR
            return offset @ np.linalg.inv(_unit(parent))
        spot = source[right][3, :3] @ MIRROR + np.array([middle, 0.0, 0.0])
        return (spot - parent[3, :3]) @ np.linalg.inv(parent[:3, :3])

    def pair(self, clip: DecodedClip, moves: tuple = (True, True)) -> DecodedClip:
        """`clip` for a gun in each hand; an arm that does not move holds its first frame."""
        frames = range(len(clip.times))
        still = source_locals(clip, self.skel, 0)
        local = np.array([self.frame(source_locals(clip, self.skel, f), still, moves) for f in frames])
        touched = {self.skel.index[t.bone] for t in clip.tracks if t.bone in self.skel.index} | self.arms | set(
            self.torso)
        moved = {self.skel.index[t.bone] for t in clip.tracks if t.translations is not None
                 and t.bone in self.skel.index}
        moved |= {self.skel.index[n] for n in HELD_BONES}
        if self.first_person:
            moved.add(self.skel.index[left_name(CLAVICLE)])
        tracks = [BoneTrack(bone=self.skel.names[i],
                            rotations=one_hemisphere(np.array([mat_to_quat_wxyz(_unit(m)) for m in local[:, i]])),
                            translations=local[:, i, 3, :3].copy() if i in moved else None)
                  for i in sorted(touched) if self.skel.parents[i] >= 0]
        return DecodedClip(name=clip.name, duration=clip.duration, cycle_type=clip.cycle_type,
                           frequency=clip.frequency, times=clip.times, tracks=tracks,
                           text_keys=list(clip.text_keys), skipped_blocks=list(clip.skipped_blocks))


def _in_hand(clip: DecodedClip, lowering: bool) -> slice:
    """The frames of a put-away or draw clip while the gun hangs on the hand: up to its `prn:` key, or after it."""
    moves = [t for t, key in clip.text_keys if key.strip().lower().startswith('prn:')]
    if not moves:
        return slice(None)
    frame = int(np.searchsorted(clip.times, moves[0]))
    return slice(None, max(1, frame)) if lowering else slice(min(frame + 1, len(clip.times) - 1), None)


def lower_and_raise(lower: DecodedClip, lift: DecodedClip, seconds: float) -> DecodedClip:
    """`lower`, a wait at its end, then `lift`, each while the gun is in the hand: `seconds` long, or as long as
    the two take."""
    step = FRAME_SECONDS
    down, up = _in_hand(lower, True), _in_hand(lift, False)
    wait = max(0, int(round(seconds / step)) - len(lower.times[down]) - len(lift.times[up]))
    raised = {t.bone: t for t in lift.tracks}
    tracks = []
    for t in lower.tracks:
        joined = {}
        for channel in ('rotations', 'translations'):
            first, last = getattr(t, channel), getattr(raised.get(t.bone, t), channel)
            joined[channel] = None if first is None or last is None else np.concatenate(
                [first[down], np.repeat(first[down][-1:], wait, axis=0), last[up]])
        joined['rotations'] = one_hemisphere(joined['rotations'])
        tracks.append(BoneTrack(bone=t.bone, **joined))
    times = np.arange(len(tracks[0].rotations)) * step
    return DecodedClip(name=lower.name, duration=float(times[-1]), cycle_type=lower.cycle_type, frequency=1.0,
                       times=times, tracks=tracks)


def single_stem(stem: str) -> str:
    """The one-handed stem a pair clip is made from, whose gun parts it moves; any other stem as it is."""
    for cls in PAIR_CLASSES:
        stem = stem.replace(cls, PAIR_SOURCE_CLASS, 1)
    return stem


def pair_stems(plan: list, classify) -> list:
    """The pair's plan entries, from the one-handed entries of `plan`: (stem, kf, fills, pose, layer).

    A shot comes three times (right gun, left gun, both); everything else once, with both arms alike. The reload
    is the first one-handed reload's length and sounds over the draw clips. Iron sights are left out: two guns
    have no one line of sight.
    See: docs/commentary/asset_convert_falloutnv.md#gun-pair
    """
    by_stem = {p[0]: p for p in plan}
    level = by_stem.get(f'{PAIR_SOURCE_CLASS}aim')
    aim = level and (level[1], level[2], level[4])
    out, reload_done = [], set()
    for stem, kf, fills, pose, layer in plan:
        c = classify(stem)
        if not c or c['cls'] != PAIR_SOURCE_CLASS or c['iron'] or c['action'] == 'jam':
            continue
        if c['action'] in ATTACK_ACTIONS and c['action'] not in PAIR_ATTACKS:
            continue
        classes = PAIR_CLASSES if c['action'] in PAIR_ATTACKS else (PAIR_RIGHT,)
        extra = {'moves': (True, True), 'aim': aim}
        if c['action'] == 'reload':
            draws = [by_stem.get(f'{c["prefix"]}{PAIR_SOURCE_CLASS}{a}') or by_stem.get(f'{PAIR_SOURCE_CLASS}{a}')
                     for a in ('unequip', 'equip')]
            if c['prefix'] in reload_done or c['start'] or None in draws:
                continue
            reload_done.add(c['prefix'])
            extra['draws'] = [(d[1], d[2], d[4]) for d in draws]
            stem = f'{c["prefix"]}{PAIR_SOURCE_CLASS}reloada'
        for cls in classes:
            moves = FIRING_ARMS[cls] if c['action'] in PAIR_ATTACKS else (True, True)
            out.append((stem.replace(PAIR_SOURCE_CLASS, cls, 1), kf, fills, pose,
                        {**(layer or {}), 'pair': {**extra, 'moves': moves}}))
    return out
