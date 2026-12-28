"""Meshes of ours that Skyrim's people wear: shapes hung on the bones of Skyrim's own bodies.

Everything is modeled where Skyrim's body meshes hang, with the ground at 0; the files hold it as Skyrim's do, measured
from the head's bone. See: docs/commentary/assets_redguard_visual_overhaul.md#worn
"""
from dataclasses import replace
from functools import lru_cache

import numpy as np

from asset_convert.character.prn_skin import upgrade_skin_instances
from asset_convert.nif.render_shapes import nif_bytes, points_of, shapes_of
from asset_convert.nif.rigged import Rig, bind, hang
from asset_convert.nif.sse_nif import read_nif
from asset_convert.sources.skyrim_assets import get_asset_bytes

#: How high the head's bone, from which Skyrim's body meshes are measured, stands above the ground.
HEAD_HIGH = 120.3436
BODIES = "meshes/actors/character/character assets/"
#: Skyrim's bodies the bones' resting places are read from, by sex.
RESTS = {False: ("malebody_1", "malehands_1", "malefeet_1", "malehead"), True: ("femalebody_1", "femalehands_1", "femalefeet_1", "femalehead")}
TORSO = 32
#: The least share of a point a bone keeps, and how many bones may hold one point.
LEAST, HOLDS = .02, 4


@lru_cache(None)
def resting(female=False):
    """{bone name: (place with the ground at 0, axes as rows)} of Skyrim's skeleton in the pose its bodies are made in."""
    out = {}
    for name in RESTS[female]:
        for shape in shapes_of(read_nif(get_asset_bytes(f"{BODIES}{name}.nif"))):
            for bone, held in zip(shape.skin_instance.bones, shape.skin_instance.data.bone_list):
                moved = held.skin_transform
                axes = np.array(moved.rotation.as_list()).T
                place = -np.array(moved.translation.as_list()) @ axes
                out.setdefault(bone.name.decode("latin1"), (place + (0, 0, HEAD_HIGH), axes))
    return out


def best(shares):
    """(points, bones) `shares` with only the HOLDS strongest of each point, adding up to 1."""
    shares = np.where(shares < np.sort(shares, axis=1)[:, -min(HOLDS, shares.shape[1])][:, None], 0, shares)
    shares = np.where(shares < LEAST * shares.sum(1, keepdims=True), 0, shares)
    return shares / shares.sum(1, keepdims=True)


def worn_nif(parts, slot=TORSO, female=False):
    """The NIF of `parts`, (shape, weigh) pairs worn on the biped `slot`; `weigh(points)` gives {bone name: share per point}."""
    rests, down = resting(female), np.array((0, 0, HEAD_HIGH))
    names = sorted({bone for shape, weigh in parts for bone in weigh(points_of(shape))})
    data = read_nif(get_asset_bytes(f"{BODIES}malehead.nif"))
    root = data.roots[0]
    root.name = b"Scene Root"
    rig = Rig({name: rests[name][0] - down for name in names}, dict.fromkeys(names, ""), None, rests={name: rests[name][1] for name in names})
    bones = hang(root, [], rig)
    for shape, weigh in parts:
        for point in shape.data.vertices:
            point.z -= HEAD_HIGH
        shape.data.update_center_radius()
        bind(shape, root, bones, replace(rig, weigh=lambda points, weigh=weigh: listed(weigh(points + down), names)))
    root.set_children([*bones.values(), *(shape for shape, _ in parts)])
    upgrade_skin_instances(data)
    for shape, _ in parts:
        for part in shape.skin_instance.partitions:
            part.body_part = slot
    return nif_bytes(data)


def loose_nif(shape):
    """The NIF of one `shape` that hangs on nothing."""
    data = read_nif(get_asset_bytes(f"{BODIES}malehead.nif"))
    data.roots[0].set_children([shape])
    return nif_bytes(data)


def listed(shares, names):
    """The {bone: share} of points as an array with a column for every one of `names`."""
    count = max(np.size(share) for share in shares.values())
    return best(np.column_stack([np.broadcast_to(shares.get(name, 0.0), count) for name in names]))


def nearest_shares(points, segments, sharp=4.0):
    """{bone: share} by how near each point lies to the bones' `segments`, {bone: (start, end, thickness)}."""
    out = {}
    for bone, (start, end, thick) in segments.items():
        a, b = np.asarray(start, float), np.asarray(end, float)
        t = np.clip((points - a) @ (b - a) / max((b - a) @ (b - a), 1e-9), 0, 1)
        gap = np.linalg.norm(points - a - t[:, None] * (b - a), axis=1) / thick
        out[bone] = 1 / np.maximum(gap, .15) ** sharp
    return out


def arm_shares(points, fingers=True):
    """{bone: share} along both arms, and their fingers, by the nearest bones."""
    segments, spots = {}, {name: place for name, (place, _) in resting().items()}
    for side in "LR":
        upper, fore, twist, hand = (f"NPC {side} {part} [{side}{short}]" for part, short in (("UpperArm", "Uar"), ("Forearm", "Lar"), ("ForearmTwist1", "Lt1"), ("Hand", "Hnd")))
        segments |= {bone: (spots[bone], spots[after], 1.0) for bone, after in ((upper, fore), (fore, twist), (twist, hand))}
        if not fingers:
            continue
        segments[hand] = (spots[hand], .35 * spots[hand] + .65 * spots[f"NPC {side} Finger20 [{side}F20]"], 1.5)
        for finger in range(5):
            names = [f"NPC {side} Finger{finger}{k} [{side}F{finger}{k}]" for k in range(3)]
            chain = [spots[name] for name in names]
            segments |= {name: (*ends, .7) for name, ends in zip(names, zip(chain, [*chain[1:], 2 * chain[2] - chain[1]]))}
    shares = nearest_shares(points, segments, 6.0)
    whole = sum(shares.values())
    return {bone: share / whole for bone, share in shares.items()}
