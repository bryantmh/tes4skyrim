"""Models that move by themselves: a skin over a few bones, and one looping motion Skyrim's shared graph plays from load.

See: docs/commentary/assets_redguard_visual_overhaul.md#creatures
"""
from dataclasses import dataclass
from types import SimpleNamespace

import numpy as np

from asset_convert.havok.hkx_animobject import VANILLA_AUTOPLAY_BGED
from asset_convert.havok.kf_decode import BoneTrack
from asset_convert.nif.gun_parts_falloutnv import part_sequence
from asset_convert.nif.morphs import object_palette
from asset_convert.nif.nif_flags import BSX_FLAGS_ANIMATED
from asset_convert.nif.render_shapes import collision_blocks, nif_bytes, points_of
from asset_convert.nif.sequences import (AUTOLOOP_SEQUENCE, AUTOPLAY_SEQUENCE, CYCLE_CLAMP, CYCLE_LOOP,
                                         transform_manager)
from asset_convert.nif.sse_nif import NifFormat, read_nif

#: Redguard's animation frames a second.
FRAME_RATE = 12.14
#: The smallest share of a bone a point keeps.
LEAST_WEIGHT = .02
#: The collision block that names no other block, so its bytes survive any change of the block order.
SHAPE_BLOCK = b"bhkCompressedMeshShapeData"


@dataclass
class Rig:
    """Bones with their `pivots` in the model's space and `parents` ('' for the model), and one motion.

    `weigh(points)` gives (points, bones) shares; `turns` holds each moving bone's (frames, 4) w, x, y, z quaternions,
    relative to its parent, at `times` in seconds.
    """

    pivots: dict
    parents: dict
    weigh: object
    turns: dict
    times: np.ndarray


def quaternion(axis, degrees):
    """(n, 4) quaternions turning by `degrees` about `axis`."""
    half = np.radians(np.atleast_1d(degrees)) / 2
    way = np.asarray(axis, float) / np.linalg.norm(axis)
    return np.column_stack([np.cos(half), np.sin(half)[:, None] * way])


def chain_turns(centers):
    """[(frames, 4) quaternions] turning each link of a chain from its first frame's direction, relative to the last link.

    `centers` is (frames, joints, 3).
    """
    ways = np.diff(centers, axis=1)
    ways /= np.linalg.norm(ways, axis=2, keepdims=True)
    out, before = [], np.tile((1.0, 0, 0, 0), (len(ways), 1))
    for link in range(ways.shape[1]):
        own = np.array([between(ways[0, link], way) for way in ways[:, link]])
        out.append(product(before * (1, -1, -1, -1), own))
        before = own
    return out


def between(first, second):
    """The quaternion turning unit vector `first` onto `second` the short way."""
    turn = np.r_[1 + first @ second, np.cross(first, second)]
    return turn / np.linalg.norm(turn)


def product(a, b):
    """The (n, 4) quaternion products a b."""
    aw, av, bw, bv = a[:, :1], a[:, 1:], b[:, :1], b[:, 1:]
    return np.column_stack([aw * bw - (av * bv).sum(1, keepdims=True), aw * bv + bw * av + np.cross(av, bv)])


def rig_geometry(raw, shapes, rig):
    """The NIF `raw` drawn with `shapes` on the bones of `rig`, moving from load; its collision shape is kept."""
    data = read_nif(raw)
    root = data.roots[0]
    animate(root, hang(root, shapes, rig), rig)
    replacement = nif_bytes(data)
    kept = [[block for block in collision_blocks(nif) if block[0] == SHAPE_BLOCK] for nif in (raw, replacement)]
    if not kept[0] or kept[0] != kept[1]:
        raise ValueError("Source collision changed during NIF serialization")
    return replacement


def hang(root, shapes, rig):
    """Give `root` the bones of `rig` and the `shapes` skinned to them for its children; {name: bone node}."""
    bones = bone_nodes(rig)
    for shape in shapes:
        bind(shape, root, bones, rig)
    root.set_children([node for name, node in bones.items() if not rig.parents[name]] + list(shapes))
    return bones


def bone_nodes(rig):
    """{name: NiNode}, each hung below its parent."""
    nodes = {}
    for name, pivot in rig.pivots.items():
        node = nodes[name] = NifFormat.NiNode()
        node.name, node.flags, node.scale = name.encode(), 14, 1.0
        node.rotation.set_identity()
        parent = rig.parents[name]
        place = np.subtract(pivot, rig.pivots[parent] if parent else 0.0)
        node.translation.x, node.translation.y, node.translation.z = map(float, place)
        if parent:
            nodes[parent].add_child(node)
    return nodes


def bind(shape, root, bones, rig):
    """Skin `shape` to `bones` by the rig's shares, with the partition Skyrim renders from."""
    points = points_of(shape)
    shares = np.asarray(rig.weigh(points), float)
    shares[shares < LEAST_WEIGHT] = 0
    shares /= shares.sum(1, keepdims=True)
    skin, bound = NifFormat.NiSkinInstance(), NifFormat.NiSkinData()
    skin.skeleton_root, skin.data, skin.num_bones = root, bound, len(bones)
    skin.bones.update_size()
    bound.skin_transform.rotation.set_identity()
    bound.skin_transform.scale, bound.has_vertex_weights, bound.num_bones = 1.0, 1, len(bones)
    bound.bone_list.update_size()
    for i, (name, node) in enumerate(bones.items()):
        skin.bones[i], part = node, bound.bone_list[i]
        moved = part.skin_transform
        moved.rotation.set_identity()
        moved.scale = 1.0
        moved.translation.x, moved.translation.y, moved.translation.z = (-float(v) for v in rig.pivots[name])
        held = np.flatnonzero(shares[:, i])
        part.num_vertices = len(held)
        enclose(part, points[held] - np.asarray(rig.pivots[name], float))
        part.vertex_weights.update_size()
        for entry, index in zip(part.vertex_weights, held.tolist()):
            entry.index, entry.weight = index, float(shares[index, i])
    shape.skin_instance = skin
    shape.update_skin_partition(maxbonesperpartition=60, maxbonespervertex=4)
    if skin.skin_partition is None:
        skin.skin_partition, bound.skin_partition = bound.skin_partition, None
    shape.bs_properties[0].shader_flags_1.slsf_1_skinned = 1


def enclose(part, points):
    """Give a bone the sphere around the `points` it holds, in its own space: the engine sizes a skin by these."""
    if not len(points):
        return
    middle = (points.min(0) + points.max(0)) / 2
    part.bounding_sphere_offset.x, part.bounding_sphere_offset.y, part.bounding_sphere_offset.z = map(float, middle)
    part.bounding_sphere_radius = float(np.linalg.norm(points - middle, axis=1).max())


def animate(root, bones, rig):
    """Give `root` the motion as the AutoPlay and AutoLoop sequences of Skyrim's own self-playing graph."""
    moving = [bones[name] for name in rig.turns]
    manager, controller = transform_manager(root, object_palette([root, *bones.values()]), moving)
    clip = SimpleNamespace(duration=float(rig.times[-1]), times=np.asarray(rig.times, float))
    tracks = [BoneTrack(bone=name, rotations=signed(turns),
                        translations=np.tile(bones[name].translation.as_list(), (len(turns), 1)))
              for name, turns in rig.turns.items()]
    kinds = ((AUTOPLAY_SEQUENCE, CYCLE_CLAMP), (AUTOLOOP_SEQUENCE, CYCLE_LOOP))
    manager.num_controller_sequences = len(kinds)
    manager.controller_sequences.update_size()
    for i, (name, cycle) in enumerate(kinds):
        manager.controller_sequences[i] = part_sequence(name, clip, tracks, root, manager, controller, cycle)
    graph = NifFormat.BSBehaviorGraphExtraData()
    graph.name, graph.behaviour_graph_file = b"BGED", VANILLA_AUTOPLAY_BGED.encode()
    graph.controls_base_skeleton = 0
    root.add_extra_data(graph)
    for extra in root.get_extra_datas():
        if isinstance(extra, NifFormat.BSXFlags):
            extra.integer_data = BSX_FLAGS_ANIMATED


def signed(turns):
    """`turns` with each quaternion on the same side as the one before, so none turns the long way."""
    out = np.array(turns, float)
    for i in range(1, len(out)):
        out[i] *= 1.0 if out[i] @ out[i - 1] >= 0 else -1.0
    return out
