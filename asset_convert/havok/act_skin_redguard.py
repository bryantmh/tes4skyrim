"""Keeps a posed person clear of the floor, of themselves and of what they hold, by Skyrim's own body mesh.

Redguard's joints lie inside a thinner body than Skyrim's, so a pose copied from them runs through itself. Every frame is
measured on the skin it is drawn with: knees fold no further than flesh lets them, kneeling feet bend until they lie flat, the body stands on its lowest skin, hands
are moved off the legs and the floor, and a prop is moved off the body with the hands that hold it.
See: docs/commentary/tes4_export_redguard.md#act-skin
"""

import numpy as np
from scipy.spatial import cKDTree

from asset_convert.character.body_slots import slot_shapes
from asset_convert.havok.clip_retarget import Skeleton, axis_angle, rotation_between

#: How thick what is worn on the legs is taken to be: trousers, and a skirt gathered over them.
CLOTH, SKIRT = 1.5, 4.0
#: A knee this much higher than its foot's lowest skin, or less, is knelt on; from the second on the foot stands as it is.
KNELT, STANDING = 8.0, 14.0
#: The least angle between a thigh and its calf: folded further, the one is inside the other.
FOLDED = np.radians(38.0)
#: The skin a knee rests on: this near to the joint.
KNEE_ROUND = 9.0
#: The furthest a hand or a prop is moved, and the steps it is tried in.
FURTHEST, STEP = 26.0, 0.5
#: The ways a hand or a prop goes off the body (outward, forward, up); one is kept to through a clip.
WAYS = ((0.0, 1.0, 0.0), (0.0, 0.7, 0.7), (0.0, 0.2, 0.98), (0.93, 0.0, 0.37))
#: The frames before and after one over which a move comes and goes.
EASE = 5
#: Skin nearer than this to a point can have it inside: no part of a body is thicker than twice this.
DEEPEST = 9.5
#: How many points of the skin say whether a point is inside, and every how manieth point of a hand is asked.
ASKED, HAND_STEP = 8, 4
#: What Redguard has this low lies on the floor; from the second height on it does not.
ON_FLOOR, OFF_FLOOR = 5.0, 12.0
#: The middle of a standing leg, and the height above which there is the trunk: which side of the underwear is its lining.
LEG_OUT, CROTCH = 6.5, 62.0
#: The bones whose skin a hand or a prop must stay out of.
TRUNK = ('Pelvis', 'Thigh', 'Calf', 'Spine')


def facing(points: np.ndarray, tris: np.ndarray) -> np.ndarray:
    """Which way each point's skin faces."""
    a, b, c = (points[tris[:, k]] for k in range(3))
    across, out = np.cross(b - a, c - a), np.zeros_like(points)
    for k in range(3):
        np.add.at(out, tris[:, k], across)
    return out / np.maximum(np.linalg.norm(out, axis=1, keepdims=True), 1e-9)


class Skin:
    """Skyrim's body, hands and feet of one sex, moved by a skeleton's world pose."""

    def __init__(self, skel: Skeleton, female: bool):
        """Read the three meshes, their weights spread over `skel`'s bones."""
        self.names = {n.split(' [')[0].removeprefix('NPC '): i for i, n in enumerate(skel.names)}
        self.back = np.linalg.inv(np.array(skel.world))
        points, weights, tris, part = [], [], [], []
        for name in ('body', 'hands', 'feet'):
            for shape in slot_shapes(f'{"female" if female else "male"}{name}_1.nif'):
                at = shape.shape.translation
                spread = np.zeros((len(shape.arrays['verts']), len(skel.names)))
                for column, bone in enumerate(shape.bones):
                    spread[:, self.names[bone.split(' [')[0].removeprefix('NPC ')]] += shape.arrays['weights'][:, column]
                tris.append(np.asarray(shape.tris) + sum(map(len, points)))
                points.append(shape.arrays['verts'] + (at.x, at.y, at.z))
                weights.append(spread / spread.sum(1, keepdims=True))
                part += ['lining' if b'Underwear_' in shape.shape.name else name] * len(spread)
        self.points = np.column_stack([np.vstack(points), np.ones(len(part))])
        self.weights, self.tris, part = np.vstack(weights), np.vstack(tris), np.array(part)
        most = self.weights.argmax(1)
        self.of = {side + name: self._on(most, side + ' ' + bone) for side in 'LR'
                   for name, bone in (('Hand', 'Hand'), ('Leg', 'Thigh'), ('Foot', 'Foot'), ('Toe', 'Toe0'))}
        for side in 'LR':
            self.of[side + 'Leg'] |= self._on(most, side + ' Calf')
            self.of[side + 'Foot'] = self.of[side + 'Foot'] | self.of[side + 'Toe']
            self.of[side + 'Hand'] |= (part == 'hands') & (self.weights[:, self._bones(side + ' ')].sum(1) > 0.5)
        points = self.points[:, :3]
        middle = np.column_stack([np.sign(points[:, 0]) * LEG_OUT * (points[:, 2] < CROTCH), np.zeros(len(points)), points[:, 2]])
        inner = (part == 'lining') & (((points - middle) * facing(points, self.tris)).sum(1) < 0.0)
        self.trunk = np.isin(part, ('body', 'lining')) & self._on(most, *TRUNK) & ~inner

    def _bones(self, *words) -> list:
        """The numbers of the bones whose names hold one of `words`."""
        return [i for name, i in self.names.items() if any(word in name for word in words)]

    def _on(self, most: np.ndarray, *words) -> np.ndarray:
        """Which points hang most on a bone of `words`."""
        return np.isin(most, self._bones(*words))

    def at(self, world: np.ndarray) -> np.ndarray:
        """Where every point is in the pose `world`."""
        moved = np.einsum('ni,bij->nbj', self.points, self.back @ world)
        return np.einsum('nb,nbj->nj', self.weights, moved)[:, :3]


class Around:
    """The skin of a posed trunk and legs, to ask how far points are outside it."""

    def __init__(self, skin: Skin, points: np.ndarray):
        """Take the trunk's points and which way each faces."""
        self.points, self.normals = points[skin.trunk], facing(points, skin.tris)[skin.trunk]
        self.tree = cKDTree(self.points)

    def outside(self, points: np.ndarray) -> float:
        """How far the deepest of `points` is outside the skin (inside: below 0)."""
        away, nearest = self.tree.query(points, k=ASKED)
        out = np.median(((points[:, None] - self.points[nearest]) * self.normals[nearest]).sum(2), axis=1)
        return float(np.where((out < 0.0) & (away[:, 0] < DEEPEST), -away[:, 0], away[:, 0]).min())

    def distance(self, points: np.ndarray, way: np.ndarray, gap: float) -> float:
        """How far `points` go along `way` to be `gap` outside the skin."""
        return next((far for far in np.arange(0.0, FURTHEST, STEP) if self.outside(points + way * far) >= gap), FURTHEST)


def eased(values, loop: bool) -> np.ndarray:
    """`values` by frame, never less than they were, coming and going over EASE frames."""
    mode, window = 'wrap' if loop and len(values) > EASE else 'edge', np.lib.stride_tricks.sliding_window_view
    most = window(np.pad(np.asarray(values, float), EASE, mode=mode), 2 * EASE + 1).max(1)
    return window(np.pad(most, EASE, mode=mode), 2 * EASE + 1).mean(1)


def moves_off(arounds: list, clouds: list, out: float, gap: float, loop: bool) -> np.ndarray:
    """By frame, the move that takes the points `clouds` off the body, along the one way that is shortest for the clip."""
    if all(around.outside(cloud) >= gap for around, cloud in zip(arounds, clouds)):
        return np.zeros((len(clouds), 3))
    ways = [np.array(way) * (out, 1.0, 1.0) for way in WAYS]
    rows = [eased([around.distance(cloud, way, gap) for around, cloud in zip(arounds, clouds)], loop) for way in ways]
    best = min(range(len(ways)), key=lambda i: (rows[i].max(), i))
    return rows[best][:, None] * ways[best]


def on_floor(height: float) -> float:
    """How far (0 to 1) a thing Redguard has at `height` lies on the floor."""
    return float(np.clip((OFF_FLOOR - height) / (OFF_FLOOR - ON_FLOOR), 0.0, 1.0))


def open_knees(pose) -> None:
    """Turn a thigh folded too far onto its calf away from it: the hips come up, the calf lies as it lay."""
    world = pose.world()
    for side in 'LR':
        hip, knee, ankle = (world[pose.names[f'{side} {bone}']][3, :3] for bone in ('Thigh', 'Calf', 'Foot'))
        thigh, calf = hip - knee, ankle - knee
        angle = np.arccos(np.clip(thigh @ calf / (np.linalg.norm(thigh) * np.linalg.norm(calf)), -1.0, 1.0))
        if angle < FOLDED:
            i = pose.names[f'{side} Thigh']
            pose.rot[i] = world[i][:3, :3] @ axis_angle(np.cross(calf, thigh), FOLDED - angle)


def bend_feet(pose, skin: Skin) -> None:
    """Lay the feet of a kneeling leg flat: the toes come up until the knee is no higher than the foot."""
    for side in 'LR':
        world = pose.world()
        points = skin.at(world)
        ankle, toe, knee = (world[pose.names[f'{side} {bone}']][3, :3] for bone in ('Foot', 'Toe0', 'Calf'))
        round_knee = skin.of[side + 'Leg'] & (np.linalg.norm(points - knee, axis=1) < KNEE_ROUND)
        floor, foot = points[round_knee][:, 2].min(), points[skin.of[side + 'Foot']]
        gap = floor - foot[:, 2].min()
        if gap <= 0.0 or gap >= STANDING:
            continue
        wanted = foot[:, 2].min() + gap * min((STANDING - gap) / (STANDING - KNELT), 1.0)
        along = toe - ankle
        across = np.cross(along, (0.0, 0.0, 1.0))
        turns = [axis_angle(across, angle) for angle in np.radians(np.arange(0.0, 76.0, 2.0))]
        lows = [((foot - ankle) @ turn)[:, 2].min() + ankle[2] for turn in turns]
        best = next((i for i, low in enumerate(lows) if low >= wanted), int(np.argmax(lows)))
        for bone in ('Foot', 'Toe0'):
            i = pose.names[f'{side} {bone}']
            pose.rot[i] = world[i][:3, :3] @ turns[best]


def lowest(pose, skin: Skin) -> float:
    """The height of the lowest skin, the hands' left out: they are moved up on their own."""
    points = skin.at(pose.world())
    return float(points[~(skin.of['LHand'] | skin.of['RHand'])][:, 2].min())


def reach(pose, side: str, move: np.ndarray) -> None:
    """Move a hand by `move`, as it is turned, the elbow keeping to its side."""
    if not move.any():
        return
    world = pose.world()
    upper, lower, hand = (pose.names[f'{side} {bone}'] for bone in ('UpperArm', 'Forearm', 'Hand'))
    a, b, c = (world[i][3, :3] for i in (upper, lower, hand))
    first, second, way = np.linalg.norm(b - a), np.linalg.norm(c - b), c + move - a
    far = min(np.linalg.norm(way), (first + second) * 0.995)
    way = way / np.linalg.norm(way)
    out = (b - a) - ((b - a) @ way) * way
    along = (first ** 2 - second ** 2 + far ** 2) / (2 * far)
    elbow = a + way * along + out / np.linalg.norm(out) * np.sqrt(max(first ** 2 - along ** 2, 0.0))
    fixed = world[hand][:3, :3]
    pose.rot[upper] = world[upper][:3, :3] @ rotation_between(b - a, elbow - a, out)
    pose.rot[lower] = world[lower][:3, :3] @ rotation_between(c - b, a + way * far - elbow, out)
    pose.rot[hand] = fixed


def lower_hands(pose, skin: Skin, heights: dict) -> None:
    """Put each hand down to the floor as far as Redguard's is (`heights`, by side)."""
    for side in 'LR':
        low = skin.at(pose.world())[skin.of[side + 'Hand']][:, 2].min()
        reach(pose, side, np.array((0.0, 0.0, -low * on_floor(heights[side]))))


def clear_hands(poses: list, skin: Skin, gap: float, loop: bool) -> None:
    """Move the hands of a clip's `poses` off the legs, and up from the floor."""
    for side, out in (('L', -1.0), ('R', 1.0)):
        shown = [skin.at(pose.world()) for pose in poses]
        hands = [points[skin.of[side + 'Hand']] for points in shown]
        moves = moves_off([Around(skin, points) for points in shown], [hand[::HAND_STEP] for hand in hands], out, gap, loop)
        for pose, hand, move in zip(poses, hands, moves):
            reach(pose, side, move + (0.0, 0.0, max(-(hand + move)[:, 2].min(), 0.0)))


def prop_moves(poses: list, skin: Skin, props: list, heights: list, gap: float, loop: bool) -> np.ndarray:
    """By frame, the move that takes the prop's points `props` off the body, and to the floor as far as Redguard's is.

    `heights` is how high the lowest of Redguard's prop was."""
    down = np.array([(0.0, 0.0, -prop[:, 2].min() * on_floor(height)) for prop, height in zip(props, heights)])
    props = [prop + step for prop, step in zip(props, down)]
    out = 1.0 if np.mean([prop[:, 0].mean() for prop in props]) > 0 else -1.0
    moves = moves_off([Around(skin, skin.at(pose.world())) for pose in poses], props, out, gap, loop)
    up = [(0.0, 0.0, max(-(prop + move)[:, 2].min(), 0.0)) for prop, move in zip(props, moves)]
    return down + moves + np.array(up)
