"""Synthetic ragdoll bodies for Morrowind rigs, which author none.

Morrowind predates Havok, so its skeleton.nif carries no collision at all.
`attach_synthetic_bodies` hangs a capsule body on every bone the creature's
own body mesh SKINS to, written exactly as Oblivion authors one (Havok units,
body frame == the bone's bind world frame), so both consumers -- the hkx
ragdoll and the shipped skeleton.nif -- run their Oblivion path unchanged.

See: docs/commentary/asset_convert_creature.md#morrowind-synthetic-ragdolls
"""

import functools
import os

import numpy as np
from asset_convert.nif.nifcore import NifFormat

from asset_convert.havok.hkx_skeleton import find_skeleton_root
from asset_convert.havok.kf_decode import decode_kf
from asset_convert.havok.ragdoll_bone_words import is_loose_bone
from asset_convert.havok.ragdoll_math import (LIMIT_EPS, OB_TO_GAME,
                                              capsule_inertia, mat_row_to_quat,
                                              quat_to_mat_row)
from asset_convert.sources import source_files

#: Newest NIF version that predates Havok (Morrowind's 4.0.0.2).
_PRE_HAVOK_VERSION = 0x04000002
#: Capsule radius over its length: authored Morroblivion median.
_RADIUS_OF_LENGTH = 0.30
#: Radius band as a fraction of rig extent: authored Morroblivion p10 / p90.
_RADIUS_MIN_OF_RIG = 0.0084
_RADIUS_MAX_OF_RIG = 0.047
#: Source mass per cubic game unit: authored Morroblivion median.
_DENSITY = 0.0066
#: Mass kept per joint away from the root, and heaviest over lightest body: authored Morroblivion medians, 5 rigs.
_MASS_DECAY = 0.76
_MASS_RATIO_MAX = 20.0
#: Total SOURCE mass band: vanilla wolf 29 .. dragon 4852, times OB_TO_GAME.
_MASS_TOTAL_BAND = (29.0 * OB_TO_GAME, 4852.0 * OB_TO_GAME)
#: Joint limits in radians: authored Morroblivion medians over 117 joints.
_JOINT_CONE = 0.262
_JOINT_PLANE = 0.407
_JOINT_TWIST = 0.017
#: Off-axis spread (second over first singular value) below which the clips turn a joint as a hinge.
_HINGE_SPREAD = 0.01
#: Widest hinge half-range, radians.
_HINGE_MAX = np.radians(150.0)
#: Longest chain of bodies that counts as a digit when three or more fan out of one body.
_DIGIT_CHAIN = 2
#: bhkRigidBody fields every authored Morroblivion ragdoll body carries.
_AUTHORED_BODY = (
    ('collision_response', 1), ('process_contact_callback_delay', 65535),
    ('linear_damping', 0.1), ('angular_damping', 0.05), ('friction', 0.3),
    ('restitution', 0.3), ('max_linear_velocity', 250.0),
    ('max_angular_velocity', 31.4159), ('penetration_depth', 0.15),
    ('motion_system', 6), ('deactivator_type', 2),
    ('solver_deactivation', 2), ('quality_type', 2))
#: Layer 8 is OL_BIPED, the layer of every authored creature limb.
_BIPED_LAYER = 8


def _name(node) -> str:
    """A block's name as text."""
    raw = node.name
    return raw.decode('latin-1') if isinstance(raw, bytes) else str(raw)


def _folder_files(folder: str, suffix: str) -> list:
    """The paths of the files in `folder` ending `suffix`, sorted, real or archived."""
    return [os.path.join(folder, name) for name in source_files.listdir(folder)
            if name.lower().endswith(suffix)]


def _skinned_bone_names(skeleton_nif_path: str) -> set:
    """Every bone name a body NIF beside the skeleton skins to."""
    names = set()
    folder = os.path.dirname(skeleton_nif_path)
    for path in _folder_files(folder, '.nif'):
        if os.path.basename(path).lower() == 'skeleton.nif':
            continue
        data = NifFormat.Data()
        with source_files.open_binary(path) as f:
            data.read(f)
        for block in data.blocks:
            if isinstance(block, NifFormat.NiSkinInstance):
                names.update(_name(b) for b in block.bones if b is not None)
    return names


def _walk(root) -> list:
    """[(node, parent index, world R row-convention, world t)] pre-order."""
    out = []

    def visit(node, parent, R_p, t_p):
        """Record `node`'s world transform, then recurse into NiNode children."""
        R = _local_rotation(node) @ R_p
        t = np.array([node.translation.x, node.translation.y,
                      node.translation.z], dtype=float) @ R_p + t_p
        index = len(out)
        out.append((node, parent, R, t))
        for child in node.children:
            if isinstance(child, NifFormat.NiNode):
                visit(child, index, R, t)

    visit(root, -1, np.eye(3), np.zeros(3))
    return out


def _body_bones(walked: list, skinned: set) -> set:
    """Indices that get a body: the skinned bones plus their common ancestor.

    The common ancestor is the trunk every limb hangs off; without a body of
    its own the limbs have no shared ragdoll root.  A bone whose name repeats
    gets none: the engine pairs hkx and NIF bodies by NAME and crashes on one
    it cannot find.  Neither does a bone under a non-unit SCALE, whose frame
    the ragdoll reader cannot invert.
    """
    names = [_name(node) for node, _p, _R, _t in walked]
    scaled = []
    for node, parent, _R, _t in walked:
        scaled.append(abs(float(node.scale) - 1.0) > 1e-3
                      or (parent >= 0 and scaled[parent]))
    fleshy = {i for i, name in enumerate(names)
              if name in skinned and names.count(name) == 1 and not scaled[i]}
    flesh = [0] * len(walked)
    for i in range(len(walked) - 1, -1, -1):
        flesh[i] += i in fleshy
        if walked[i][1] >= 0:
            flesh[walked[i][1]] += flesh[i]
    if flesh[0] < 2:
        return set()
    trunk = max(i for i, n in enumerate(flesh) if n == flesh[0])
    return {trunk} | fleshy


def _drop_digits(walked: list, keep: set) -> set:
    """`keep` without digits: where three or more short chains fan out of a limb's end, only the first chain's first body stays.

    Authored rigs give a hand or foot at most one finger or toe body. A
    limb's end is two or more joints from the root, so legs fanning out of a
    trunk stay.
    See: docs/commentary/asset_convert_creature.md#morrowind-synthetic-ragdolls
    """
    kids, up = {}, {}
    for i in sorted(keep):
        parent = walked[i][1]
        while parent >= 0 and parent not in keep:
            parent = walked[parent][1]
        up[i] = parent
        kids.setdefault(parent, []).append(i)

    def chain(i):
        """The bodies of the unbranched chain from `i` down, or None when it branches."""
        out = [i]
        while len(kids.get(out[-1], ())) == 1:
            out.append(kids[out[-1]][0])
        return None if kids.get(out[-1]) else out

    drop = set()
    for parent, members in kids.items():
        chains = [chain(c) for c in members]
        limb_end = parent >= 0 and up[parent] >= 0 and up[up[parent]] >= 0
        if limb_end and len(members) >= 3 and all(c and len(c) <= _DIGIT_CHAIN for c in chains):
            drop.update(i for c in chains for i in c if i != members[0])
    return keep - drop


def _segments(walked: list, keep: set) -> dict:
    """{index: bone-local segment end} toward the mean of its body children."""
    ends = {}
    for i, (node, parent, _R, _t) in enumerate(walked):
        if i in keep and parent in keep:
            ends.setdefault(parent, []).append(
                [node.translation.x, node.translation.y, node.translation.z])
    return {i: np.mean(np.asarray(v, dtype=float), axis=0)
            for i, v in ends.items()}


def _capsule(end, extent: float) -> tuple:
    """(bone-local segment end, radius) of one body's capsule, from its segment toward its body children."""
    r_min, r_max = _RADIUS_MIN_OF_RIG * extent, _RADIUS_MAX_OF_RIG * extent
    length = float(np.linalg.norm(end)) if end is not None else 0.0
    if length < 2.0 * r_min:
        end, length = np.array([0.0, 0.0, 2.0 * r_min]), 2.0 * r_min
    return end, float(np.clip(length * _RADIUS_OF_LENGTH, r_min, r_max))


def _plan_capsules(walked: list, keep: set, extent: float) -> dict:
    """{index: (end, radius)} for the bodies that survive separation.

    Bodies the ragdoll lets collide must not overlap at rest, as no authored
    rig's do: a resting overlap pushes the pair apart for as long as the
    corpse simulates. Each such pair is thinned until it clears; a body that
    would fall below half the rig's minimum radius is dropped instead, and
    its children join the next body up.
    See: docs/commentary/asset_convert_creature.md#morrowind-synthetic-ragdolls
    """
    keep = set(keep)
    while True:
        ends = _segments(walked, keep)
        caps = {i: _capsule(ends.get(i), extent) for i in keep}
        drop = _separate(walked, caps, 0.5 * _RADIUS_MIN_OF_RIG * extent)
        if drop is None:
            return caps
        keep.discard(drop)


def _separate(walked: list, caps: dict, floor: float):
    """Thin overlapping colliding capsules in place; the index to drop when thinning cannot clear one, else None."""
    order = sorted(caps)
    joined = {(i, _joint_parent(walked, set(order[:k]), i))
              for k, i in enumerate(order)}
    segs = {i: (walked[i][3], end @ walked[i][2] + walked[i][3])
            for i, (end, _r) in caps.items()}
    for a, b in ((a, b) for k, a in enumerate(order) for b in order[k + 1:]):
        if (b, a) in joined:
            continue
        reach = _segment_distance(*segs[a], *segs[b])
        if caps[a][1] + caps[b][1] <= reach:
            continue
        scale = 0.95 * reach / (caps[a][1] + caps[b][1])
        if min(caps[a][1], caps[b][1]) * scale < floor:
            droppable = [i for i in (a, b) if i != order[0]]
            return min(droppable, key=lambda i: _volume(*caps[i]))
        caps[a] = (caps[a][0], caps[a][1] * scale)
        caps[b] = (caps[b][0], caps[b][1] * scale)
    return None


def _volume(end, radius: float) -> float:
    """A capsule's volume."""
    return np.pi * radius * radius * (float(np.linalg.norm(end)) + 4.0 * radius / 3.0)


def _segment_distance(p1, q1, p2, q2) -> float:
    """Closest distance between segments p1-q1 and p2-q2."""
    d1, d2, r = q1 - p1, q2 - p2, p1 - p2
    a, e, f, c, b = d1 @ d1, d2 @ d2, d2 @ r, d1 @ r, d1 @ d2
    if a < 1e-12:
        s, t = 0.0, (float(np.clip(f / e, 0.0, 1.0)) if e >= 1e-12 else 0.0)
    elif e < 1e-12:
        s, t = float(np.clip(-c / a, 0.0, 1.0)), 0.0
    else:
        denom = a * e - b * b
        s = float(np.clip((b * f - c * e) / denom, 0.0, 1.0)) if denom > 1e-12 else 0.0
        t = float(np.clip((b * s + f) / e, 0.0, 1.0))
        s = float(np.clip((b * t - c) / a, 0.0, 1.0))
    return float(np.linalg.norm(p1 + d1 * s - p2 - d2 * t))


def capsule_mesh_bodies(data) -> None:
    """Give every body shaped as a triangle mesh the capsule along its longest side: Havok simulates no moving mesh.

    See: docs/commentary/asset_convert_creature.md#mesh-shaped-bodies
    """
    for body in data.blocks:
        mesh = getattr(body, 'shape', None) if isinstance(body, NifFormat.bhkRigidBody) else None
        if not isinstance(mesh, NifFormat.bhkNiTriStripsShape):
            continue
        points = np.array([(v.x, v.y, v.z) for strips in mesh.strips_data if strips is not None
                           for v in strips.vertices]).reshape(-1, 3) / OB_TO_GAME
        if not len(points):
            continue
        low, high = points.min(axis=0), points.max(axis=0)
        half, axis = (high - low) / 2.0, int(np.argmax(high - low))
        shape, span = NifFormat.bhkCapsuleShape(), np.zeros(3)
        shape.material = mesh.material
        shape.radius = shape.radius_1 = shape.radius_2 = float(np.median(np.delete(half, axis)))
        span[axis] = max(half[axis] - shape.radius, 0.05 * shape.radius)
        for point, spot in ((shape.first_point, (low + high) / 2.0 - span),
                            (shape.second_point, (low + high) / 2.0 + span)):
            point.x, point.y, point.z = spot.tolist()
        body.shape = shape


def blend_ragdoll_bodies(data) -> None:
    """Make every collision object of a ragdoll rig a blend one: the engine counts no other as a ragdoll body.

    A rig with no blend object (a ghost and its one body) has no ragdoll and is left alone.
    See: docs/commentary/asset_convert_creature.md#mesh-shaped-bodies
    """
    if not any(isinstance(block, NifFormat.bhkBlendCollisionObject) for block in data.blocks):
        return
    for node in list(data.blocks):
        plain = getattr(node, 'collision_object', None) if isinstance(node, NifFormat.NiNode) else None
        if type(plain) is not NifFormat.bhkCollisionObject or not isinstance(plain.body, NifFormat.bhkRigidBody):
            continue
        blend = NifFormat.bhkBlendCollisionObject()
        blend.target, blend.body, blend.flags = plain.target, plain.body, plain.flags
        blend.unknown_float_1 = blend.unknown_float_2 = 1.0
        node.collision_object = blend
        data.blocks[data.blocks.index(plain)] = blend


def _make_body(node, R, t, end, radius: float):
    """A bhkBlendCollisionObject on `node`, in Oblivion's authored conventions."""
    length = float(np.linalg.norm(end))

    shape = NifFormat.bhkCapsuleShape()
    shape.radius = shape.radius_1 = shape.radius_2 = radius / OB_TO_GAME
    (shape.second_point.x, shape.second_point.y,
     shape.second_point.z) = end / OB_TO_GAME

    body = NifFormat.bhkRigidBody()
    body.shape = shape
    for field, value in _AUTHORED_BODY:
        setattr(body, field, value)
    body.havok_col_filter.layer = _BIPED_LAYER
    body.havok_col_filter_copy.layer = _BIPED_LAYER
    body.mass = _DENSITY * (np.pi * radius * radius * length
                            + (4.0 / 3.0) * np.pi * radius ** 3)
    body.center.x, body.center.y, body.center.z = 0.5 * end / OB_TO_GAME
    (body.rotation.x, body.rotation.y, body.rotation.z,
     body.rotation.w) = mat_row_to_quat(R)
    body.translation.x, body.translation.y, body.translation.z = t / OB_TO_GAME

    collision = NifFormat.bhkBlendCollisionObject()
    collision.flags = 9
    collision.unknown_float_1 = collision.unknown_float_2 = 1.0
    collision.body = body
    collision.target = node
    node.collision_object = collision
    return [collision, body, shape]


def _set_vec(vec, values) -> None:
    """Write three floats into a pyffi vector."""
    vec.x, vec.y, vec.z = (float(v) for v in values)


def _make_joint(child_body, parent_body, child, parent, hinge=None):
    """A constraint on `child_body`, pivoting at the child's joint.

    `child` / `parent` are their `_walk` rows. With `hinge` (child-frame
    axis, half-range) it is a bhkLimitedHingeConstraint, else a
    bhkRagdollConstraint twisting down the child's capsule. Both frames
    coincide at bind, so every window opens symmetrically around the rest pose.
    """
    _node, _p, R_c, t_c = child
    _node, _p, R_p, t_p = parent
    to_parent = R_c @ R_p.T
    if hinge is None:
        con = NifFormat.bhkRagdollConstraint()
        d = con.ragdoll
        seg = child_body.shape.second_point
        twist = _unit([seg.x, seg.y, seg.z])
        for a_side, b_side, axis in (('twist_a', 'twist_b', twist), ('plane_a', 'plane_b', _perpendicular(twist))):
            _set_vec(getattr(d, a_side), axis)
            _set_vec(getattr(d, b_side), axis @ to_parent)
        d.cone_max_angle = _JOINT_CONE
        d.plane_min_angle, d.plane_max_angle = -_JOINT_PLANE, _JOINT_PLANE
        d.twist_min_angle, d.twist_max_angle = -_JOINT_TWIST, _JOINT_TWIST
    else:
        con = NifFormat.bhkLimitedHingeConstraint()
        d = con.limited_hinge
        axle, span = hinge
        perp = _perpendicular(axle)
        _set_vec(d.axle_a, axle)
        _set_vec(d.perp_2_axle_in_a_1, perp)
        _set_vec(d.perp_2_axle_in_a_2, np.cross(axle, perp))
        _set_vec(d.axle_b, axle @ to_parent)
        _set_vec(d.perp_2_axle_in_b_2, np.cross(axle, perp) @ to_parent)
        d.min_angle, d.max_angle = -span, span
    con.num_entities = 2
    con.entities.update_size()
    con.entities[0], con.entities[1] = child_body, parent_body
    con.priority = 1
    _set_vec(d.pivot_b, (t_c - t_p) @ R_p.T / OB_TO_GAME)
    child_body.num_constraints = 1
    child_body.constraints.update_size()
    child_body.constraints[0] = con
    return con


def _unit(v) -> np.ndarray:
    """`v` as a unit float vector."""
    v = np.asarray(v, dtype=float)
    return v / np.linalg.norm(v)


def _perpendicular(v: np.ndarray) -> np.ndarray:
    """A unit vector perpendicular to unit `v`."""
    return _unit(np.cross(v, np.eye(3)[int(np.argmin(np.abs(v)))]))


def _clip_poses(walked: list, folder: str) -> np.ndarray:
    """(F, nodes, 3, 3) world rotations: the bind pose, then every frame of every .kf in `folder`.

    A node a clip does not animate holds its bind rotation.
    """
    names = {_name(node): i for i, (node, _p, _R, _t) in enumerate(walked)}
    bind = np.stack([_local_rotation(node) for node, _p, _R, _t in walked])
    poses = [np.stack([R for _n, _p, R, _t in walked])[None]]
    for clip in _folder_clips(folder):
        local = np.repeat(bind[None], len(clip.times), axis=0)
        for track in clip.tracks:
            if track.rotations is not None and track.bone in names:
                local[:, names[track.bone]] = quat_to_mat_row(
                    track.rotations[:, [1, 2, 3, 0]])
        world = np.empty_like(local)
        for i, (_node, parent, _R, _t) in enumerate(walked):
            world[:, i] = (local[:, i] if parent < 0 else
                           local[:, i] @ world[:, parent])
        poses.append(world)
    return np.concatenate(poses)


@functools.lru_cache(maxsize=4)
def _folder_clips(folder: str) -> tuple:
    """Every clip of every .kf in `folder`, decoded once per process."""
    return tuple(clip for path in _folder_files(folder, '.kf') for clip in decode_kf(path))


def _local_rotation(node) -> np.ndarray:
    """A node's own rotation, row convention."""
    m = node.rotation
    return np.array([[m.m_11, m.m_12, m.m_13], [m.m_21, m.m_22, m.m_23],
                     [m.m_31, m.m_32, m.m_33]], dtype=float)


def _hinge(poses: np.ndarray, child: int, parent: int):
    """(child-frame axis, half-range) when the clips bend the joint past the cone about one axis only, else None.

    Morrowind animators lock elbows and knees to a single axis; authored
    rigs make exactly those hinges. A joint that barely moves keeps the cone.
    See: docs/commentary/asset_convert_creature.md#morrowind-synthetic-ragdolls
    """
    rel = np.einsum('nij,nkj->nik', poses[:, child], poses[:, parent])
    turn = _rotation_vectors(np.einsum('nij,kj->nik', rel, rel[0]))
    _u, spread, axes = np.linalg.svd(turn, full_matrices=False)
    span = float(np.linalg.norm(turn, axis=1).max()) + LIMIT_EPS
    if span <= _JOINT_CONE or spread[1] > _HINGE_SPREAD * spread[0]:
        return None
    return _unit(axes[0]), min(span, _HINGE_MAX)


def _rotation_vectors(D: np.ndarray) -> np.ndarray:
    """(N, 3) axis * angle of (N, 3, 3) rotations."""
    angle = np.arccos(np.clip((np.trace(D, axis1=1, axis2=2) - 1.0) / 2.0, -1.0, 1.0))
    axis = np.stack([D[:, 1, 2] - D[:, 2, 1], D[:, 2, 0] - D[:, 0, 2],
                     D[:, 0, 1] - D[:, 1, 0]], axis=1)
    return axis / np.maximum(np.linalg.norm(axis, axis=1, keepdims=True), 1e-12) * angle[:, None]


def _joint_parent(walked: list, body_of: dict, index: int) -> int:
    """The body `index` joins to, or -1 for the trunk.

    Authored rigs join an arm to the SPINE even where the clavicle hangs off
    the neck, so a living creature's arms stay on its animation while only
    the neck/head/tail chain hangs loose.  A body outside such a chain
    therefore skips ancestors inside one.
    """
    def loose(i):
        """Whether bone `i` is a loose-while-alive chain link."""
        return is_loose_bone(_name(walked[i][0]))

    parent, fallback = walked[index][1], -1
    while parent >= 0:
        if parent in body_of:
            if loose(index) or not loose(parent):
                return parent
            fallback = parent if fallback < 0 else fallback
        parent = walked[parent][1]
    return fallback


def attach_synthetic_bodies(data, skeleton_nif_path: str) -> int:
    """Give a pre-Havok rig its ragdoll bodies; returns the count attached.

    A no-op on any NIF newer than Morrowind's, on a rig that already carries
    collision, and on one whose folder holds no skinned body mesh.
    """
    if not 0 < getattr(data, 'version', 0) <= _PRE_HAVOK_VERSION:
        return 0
    try:
        walked = _walk(find_skeleton_root(data))
    except ValueError:
        return 0
    if any(getattr(n, 'collision_object', None) is not None
           for n, _p, _R, _t in walked):
        return 0
    keep = _body_bones(walked, _skinned_bone_names(skeleton_nif_path))
    if not keep:
        return 0
    keep = _drop_digits(walked, keep)

    worlds = np.asarray([walked[i][3] for i in keep])
    extent = max(1.0, float(np.linalg.norm(worlds.max(0) - worlds.min(0))))
    caps = _plan_capsules(walked, keep, extent)
    poses = _clip_poses(walked, os.path.dirname(skeleton_nif_path))
    body_of, depth = {}, {}
    for i in sorted(caps):
        node, _parent, R, t = walked[i]
        blocks = _make_body(node, R, t, *caps[i])
        parent = _joint_parent(walked, body_of, i)
        body_of[i] = blocks[1]
        depth[i] = depth[parent] + 1 if parent >= 0 else 0
        if parent >= 0:
            blocks.append(_make_joint(blocks[1], body_of[parent], walked[i],
                                      walked[parent], _hinge(poses, i, parent)))
        data.blocks.extend(blocks)
    _normalize_mass(list(body_of.values()), [depth[i] for i in body_of])
    return len(body_of)


def _normalize_mass(bodies: list, depths: list) -> None:
    """Spread the creature's mass down its joint tree, then set inertia.

    The total is the capsules' volume clamped into the vanilla band: volume
    follows authoring scale cubed and these rigs are authored at scales
    spanning 400x. Each body's share falls off per joint from the root, as
    authored rigs' do, and the lightest keeps a solvable fraction of the heaviest.
    See: docs/commentary/asset_convert_creature.md#morrowind-synthetic-ragdolls
    """
    total = float(np.clip(sum(float(b.mass) for b in bodies), *_MASS_TOTAL_BAND))
    share = _MASS_DECAY ** np.asarray(depths, dtype=float)
    share = np.maximum(share, share.max() / _MASS_RATIO_MAX)
    for body, mass in zip(bodies, total * share / share.sum()):
        body.mass = float(mass)
        shape = body.shape
        end = (shape.second_point.x, shape.second_point.y,
               shape.second_point.z)
        (body.inertia.m_11, body.inertia.m_22,
         body.inertia.m_33) = capsule_inertia(
            (shape.radius, (0.0, 0.0, 0.0), end), body.mass)
