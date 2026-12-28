"""The skeleton boatman's oar, and the bones he moves on; the Meshes step hangs Skyrim's skeleton on them.

His bones stand as Skyrim's skeleton does, at the source's size, and turn as the source's rigid pieces do. His arms are
bent to bring his wrists where the source's are, so his hands stay on the oar whatever their own length.
See: docs/commentary/assets_redguard_visual_overhaul.md#performers
"""
import numpy as np

from forms import body, mix, mottle, ramp, rod
from played import as_quaternions, fitted, frames, motions
from refine import unit
from remodel import Model
from asset_convert.nif.rigged import Rig, product
from tes4_export.redguard_performers import SKELETON, seated

OAK, STAIN, WORN = (.36, .17, .11), (.17, .08, .06), (.52, .30, .20)
#: The source's rigid pieces, by a box round each in its rest pose: low and high corners.
PIECES = {"Pelvis": ((-10, 140, 70), (30, 200, 80)), "Spine": ((-15, 140, 95), (30, 200, 112)), "Spine2": ((-25, 140, 115), (36, 200, 156)),
          "Head": ((-10, 140, 163), (25, 200, 200)), "ArmR": ((42, 140, 140), (76, 200, 160)), "ForeR": ((86, 155, 140), (117, 169, 153)),
          "HandR": ((117, -200, 130), (140, 500, 170)), "ArmL": ((-60.5, 140, 140), (-27, 200, 160)),
          "ForeL": ((-104, 161, 140), (-72, 168, 152)), "HandL": ((-125, 159, 139), (-102, 170, 154))}
#: The source's elbows and wrists in its rest pose, arms straight out.
ELBOWS, WRISTS = {"R": (77, 164, 147), "L": (-62, 164, 147)}, {"R": (114, 164, 147), "L": (-103, 164, 147)}
#: Where the oar passes through the right hand in the rest pose.
HELD = np.array((123.0, 164.0, 147.0))
#: How the oar lies in the rest pose: along +y, its blade ahead of the hand.
BLADE = ((0, 325, 147, 3.4, 3.4, 3.4), (0, 334, 147.6, 5.0, 3.6, 3.6), (0, 350, 149.6, 9.6, 3.4, 3.4), (0, 368, 152.4, 11.5, 2.8, 2.8),
         (0, 390, 152.8, 10.4, 2.3, 2.3), (0, 412, 149.6, 7.6, 1.9, 1.9), (0, 430, 144, 3.8, 1.3, 1.3), (0, 443, 138, .5, .4, .4))


def wood(rows):
    """Dark red wood, stained by water toward the blade and worn pale where the hands go."""
    points = rows[:, :3]
    return mix(mix(OAK, STAIN, .45 + .35 * mottle(points * (1, .12, 1), 9) + .3 * ramp(300, 420, points[:, 1])), WORN,
               .5 * np.exp(-((points[:, 1] - 164) / 45) ** 2))


def oar(_shell):
    """The long oar in the right hand of the skeleton as it stands, its leaf blade curved like a spoon."""
    model, out = Model(), Model()
    shaft = rod(((0, -96, 147), (0, -90, 147), (0, 60, 147), (0, 200, 147.4), (0, 326, 147)), (1.6, 2.1, 2.7, 3.0, 3.3), 12, (1, 60), 26)
    model.add("grain", shaft, wood(shaft))
    model.add("grain", rows := body(BLADE, 34, 20, tile=(1, 60), square=1.6), wood(rows))
    ridge = rod(((0, 322, 150), (0, 350, 152.8), (0, 390, 154.8), (0, 425, 146.6)), (1.8, 1.7, 1.2, .3), 8, (1, 60), 18)
    model.add("grain", ridge, wood(ridge))
    turn, grip = SKELETON.hand_rest("R").T, SKELETON.grip("R")
    for skin, parts in model.rows.items():
        for rows in parts:
            points = (rows[:, :3] + (HELD[0], 0, 0) - HELD) @ turn.T + grip
            out.add(skin, np.column_stack([points, rows[:, 3:6] @ turn.T, rows[:, 6:8]]), rows[:, 8:])
    return out


def halfway(first, second):
    """The quaternions midway between two rows of them."""
    near = np.where((first * second).sum(1, keepdims=True) < 0, -1.0, 1.0)
    return unit(first + near * second)


def turned(quaternions, vector):
    """`vector` turned by each of the (frames, 4) quaternions."""
    w, axis = quaternions[:, :1], quaternions[:, 1:]
    vector = np.broadcast_to(vector, axis.shape)
    return vector + 2 * np.cross(axis, np.cross(axis, vector) + w * vector)


def turning(first, second):
    """The quaternions of the shortest turns of (frames, 3) unit vectors onto others."""
    return unit(np.column_stack([1 + (first * second).sum(1), np.cross(first, second)]))


def elbow(shoulder, wrist, toward, upper, fore):
    """Where an arm of two lengths bends to reach `wrist`, on the side of `toward`, and the wrist it reaches."""
    span = wrist - shoulder
    far = np.linalg.norm(span, axis=1, keepdims=True)
    way, far = span / far, np.minimum(far, .995 * (upper + fore))
    along = (far ** 2 + upper ** 2 - fore ** 2) / (2 * far)
    side = toward - shoulder
    side = unit(side - (side * way).sum(1, keepdims=True) * way)
    return shoulder + along * way + np.sqrt(np.maximum(upper ** 2 - along ** 2, 0)) * side, shoulder + far * way


def boatman_rig():
    """Skyrim's upper skeleton at the source's size, posed by the source's frames."""
    every = frames("ISLAND", "BMANA001")
    rest = every[0]
    pieces = {name: np.flatnonzero(((rest >= low) & (rest <= high)).all(1)) for name, (low, high) in PIECES.items()}
    joints, parents = SKELETON.joints, SKELETON.parents

    def pose(shown):
        """The turns of the bones and the shifts of the pelvis in the frames `shown`."""
        fits = {name: fitted(rest[held], every[shown][:, held]) for name, held in pieces.items()}
        moved = {name: lambda point, fit=fit: fit[0] @ np.asarray(point, float) + fit[1] for name, fit in fits.items()}
        own = {name: as_quaternions(fits[name][0]) for name in ("Pelvis", "Spine", "Spine2", "Head")}
        own["Spine1"], own["Neck"] = halfway(own["Spine"], own["Spine2"]), halfway(own["Spine2"], own["Head"])
        place = {"Pelvis": moved["Pelvis"](joints["Pelvis"])}
        for side in "RL":
            own[f"Clav{side}"] = own["Spine2"]
        for name in ("Spine", "Spine1", "Spine2", "Neck", "Head", "ClavR", "ClavL", "ArmR", "ArmL"):
            place[name] = place[parents[name]] + turned(own[parents[name]], joints[name] - joints[parents[name]])
        shift = arm("R", own, place, fits, moved, 0.0)
        arm("L", own, place, fits, moved, shift)
        turns = {name: product(own[parents[name]] * (1, -1, -1, -1), own[name]) if parents[name] else own[name] for name in joints}
        return turns, {"Pelvis": place["Pelvis"] - joints["Pelvis"]}

    def arm(side, own, place, fits, moved, shift):
        """Bend one arm to its wrist, moved by `shift`; how far the hand ends from the source's."""
        names = [f"{part}{side}" for part in ("Arm", "Fore", "Hand")]
        upper, fore = (joints[b] - joints[a] for a, b in zip(names, names[1:]))
        grip = SKELETON.grip(side) - joints[names[2]]
        hand = product(as_quaternions(fits[names[2]][0]), as_quaternions(SKELETON.hand_rest(side)[None]))
        target = moved[names[2]](HELD if side == "R" else HELD * (-1, 1, 1) + (12, 0, 0)) + shift - turned(hand, grip)
        bend, reached = elbow(place[names[0]], target, moved[names[0]](ELBOWS[side]), np.linalg.norm(upper), np.linalg.norm(fore))
        for name, bone, start, end in ((names[0], upper, place[names[0]], bend), (names[1], fore, bend, reached)):
            turn = as_quaternions(fits[name][0] @ SKELETON.arm_rest(name))
            own[name] = product(turning(unit(turned(turn, bone)), unit(end - start)), turn)
        own[names[2]] = hand
        return reached - target

    return Rig(joints, parents, lambda points: seated(points, "HandR"), clips=motions("ISLAND", "BOATMAN", pose))


BOATMAN_RIG = boatman_rig()
