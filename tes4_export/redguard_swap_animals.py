"""Skyrim's slaughterfish and firefly as Redguard's scenery: taken off their skeletons, reshaped, and moving by themselves.

`ANIMALS` gives each `animal` of redguard_swaps.json its (shapes, rig): the first turns Skyrim's file into shapes in its
bind pose, the second gives the shapes, once set in place, their bones and loop.
See: docs/commentary/assets_redguard_visual_overhaul.md#creatures
"""
import numpy as np

from asset_convert.nif.render_shapes import bake, points_of, set_points
from asset_convert.nif.rigged import Rig, quaternion
from asset_convert.nif.sse_nif import NifFormat, read_nif

#: The slaughterfish's drawn parts: all but its teeth.
FISH_PARTS = ('BodyReset', 'EyeRReset', 'EyeLReset')
#: Its lower jaw's bone, the hinge (forward, up) and the turn that shuts it.
JAW, HINGE, SHUT = 'SlaughterfishJaw', (23.0, 7.5), 17.0
#: Where the snout begins, how long it stays, and how much wider and taller its tip is made.
SNOUT, KEPT, BROADER = 23.0, .34, (2.1, .45)
#: The snout's own length, and the height its tip is worked about.
SNOUT_LENGTH, SNOUT_HEIGHT = 19.0, 9.5
#: The eyes, the source's largest feature: how much larger, and how far out of the broadened head.
EYES, EYE_SIZE, EYE_OUT = 'Eye', 1.35, .55
#: Joints of the swaying tail as shares of the length from the tail's end, and how far each swings (degrees).
JOINTS, SWING = (.62, .40, .20), (5.0, 9.0, 14.0)
#: Seconds and steps of one sway of the tail and of one wing beat, and the beat's reach in degrees.
SWAY, BEAT, STEPS, WING = 2.4, .12, 24, 38.0


def unskinned(raw: bytes, wanted=None) -> list:
    """(shape, {bone: share per point}) of a skinned file's parts named in `wanted`, off their skeleton in its bind pose."""
    out = []
    for shape in read_nif(raw).blocks:
        if not isinstance(shape, NifFormat.NiTriShape) or wanted and shape.name.decode('latin1') not in wanted:
            continue
        skin = shape.skin_instance
        shares = {}
        for node, bound in zip(skin.bones, skin.data.bone_list):
            shares[node.name.decode('latin1')] = held = np.zeros(shape.data.num_vertices)
            for weight in bound.vertex_weights:
                held[weight.index] = weight.weight
        own = skin.data.skin_transform
        back = np.linalg.inv(np.array(own.rotation.as_list()) * own.scale)
        shape.skin_instance = shape.controller = None
        shape.bs_properties[0].shader_flags_1.slsf_1_skinned = 0
        bake(shape, back.T, -np.array(own.translation.as_list()) @ back)
        out.append((shape, shares))
    return out


def fish(raw: bytes) -> list:
    """A blunt fish: the mouth shut, the long jaws drawn into the head and broadened, large eyes, no teeth."""
    shapes = []
    for shape, shares in unskinned(raw, FISH_PARTS):
        points = points_of(shape)
        if shape.name.decode('latin1').startswith(EYES):
            middle = points.mean(0)
            points = blunted(middle[None], np.zeros(1)) + (points - middle) * EYE_SIZE + (EYE_OUT * np.sign(middle[0]), 0, 0)
        else:
            points = blunted(points, shares[JAW])
        set_points(shape, points)
        shape.update_tangent_space(as_extra=False)
        shapes.append(shape)
    return shapes


def blunted(points, jaw):
    """The slaughterfish's `points` with the mouth shut (`jaw`: each one's share of the lower jaw) and the snout short."""
    points = points.copy()
    turn = np.radians(SHUT) * jaw
    ahead, up = points[:, 1] - HINGE[0], points[:, 2] - HINGE[1]
    points[:, 1] = HINGE[0] + ahead * np.cos(turn) - up * np.sin(turn)
    points[:, 2] = HINGE[1] + ahead * np.sin(turn) + up * np.cos(turn)
    beyond = np.clip(points[:, 1] - SNOUT, 0, None)
    share = np.clip(beyond / SNOUT_LENGTH, 0, 1)
    round_off = np.sqrt(np.clip(1 - share ** 3, 0.12, 1))
    points[:, 0] *= (1 + BROADER[0] * share) * round_off
    points[:, 2] = SNOUT_HEIGHT + (points[:, 2] - SNOUT_HEIGHT) * (1 + BROADER[1] * share) * round_off
    points[:, 1] -= beyond * (1 - KEPT)
    return points


def fish_rig(shapes: list) -> Rig:
    """The body still, and a tail of three joints swaying behind it, each a little after the last."""
    points = np.vstack([points_of(s) for s in shapes])
    low, high = points.min(0), points.max(0)
    along = [low[1] + share * (high[1] - low[1]) for share in JOINTS]
    names = ['Body', *(f'Tail{k}' for k in range(1, len(JOINTS) + 1))]
    middle = ((low[0] + high[0]) / 2, 0.0, (low[2] + high[2]) / 2)
    pivots = dict(zip(names, [(middle[0], y, middle[2]) for y in (high[1], *along)]))
    times = np.linspace(0, SWAY, STEPS + 1)
    turns = {name: quaternion((0, 0, 1), reach * np.sin(2 * np.pi * times / SWAY - .8 * k))
             for k, (name, reach) in enumerate(zip(names[1:], SWING))}

    def weigh(spots):
        """Each point shared between the joints before and behind it."""
        past = np.array([np.clip((y - spots[:, 1]) / (.12 * (high[1] - low[1])) + .5, 0, 1) for y in along])
        reached = np.vstack([np.ones(len(spots)), past, np.zeros(len(spots))])
        return (reached[:-1] - reached[1:]).T

    return Rig(pivots, dict(zip(names, ['', *names])), weigh, turns, times)


def firefly(raw: bytes) -> list:
    """The firefly with its glow."""
    return [shape for shape, _ in unskinned(raw)]


def firefly_rig(shapes: list) -> Rig:
    """The body still and two beating wings, the shape of few faces that trails behind."""
    wings = points_of(shapes[1])
    middle = (wings[:, 0].min() + wings[:, 0].max()) / 2
    root = wings[wings[:, 1].argmax()]
    pivots = {'Body': (middle, *root[1:]), 'WingR': (middle, *root[1:]), 'WingL': (middle, *root[1:])}
    times = np.linspace(0, BEAT, STEPS // 3 + 1)
    beat = WING * np.cos(2 * np.pi * times / BEAT)
    turns = {'WingR': quaternion((-1, .5, 0), beat), 'WingL': quaternion((-1, -.5, 0), beat)}
    near = {tuple(p) for p in wings.round(3).tolist()}

    def weigh(spots):
        """The wing shape's points on the wing of their side, all others on the body."""
        wing = np.array([tuple(p) in near for p in spots.round(3).tolist()])
        return np.column_stack([~wing, wing & (spots[:, 0] > middle), wing & (spots[:, 0] <= middle)]).astype(float)

    return Rig(pivots, dict.fromkeys(pivots, ''), weigh, turns, times)


#: {`animal` of the table: (shapes of Skyrim's file, rig of the shapes set in place)}.
ANIMALS = {'fish': (fish, fish_rig), 'firefly': (firefly, firefly_rig)}
