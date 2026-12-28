"""Synthetic Morrowind ragdolls: digit trimming, hinge detection, mass falloff.

See: docs/commentary/asset_convert_creature.md#morrowind-synthetic-ragdolls
"""

from types import SimpleNamespace

import numpy as np


from asset_convert.havok import hkx_ragdoll_morrowind as rig
from asset_convert.havok.hkx_ragdoll import body_offset
from asset_convert.nif.nifcore import NifFormat


def _tree(parents):
    """`_walk`-shaped rows for a bone tree given each bone's parent index."""
    return [(None, p, np.eye(3), np.zeros(3)) for p in parents]


def _turn(axis, angle):
    """Row-convention rotation by `angle` about unit `axis`."""
    x, y, z = axis
    c, s = np.cos(angle), np.sin(angle)
    k = np.array([[0, -z, y], [z, 0, -x], [-y, x, 0]])
    return (np.eye(3) + s * k + (1 - c) * k @ k).T


def test_fan_of_short_chains_keeps_only_the_first_digit():
    """A hand with three two-bone fingers keeps one finger body; the rest of the fan goes."""
    walked = _tree([-1, 0, 1, 2, 2, 2, 3, 4])
    assert rig._drop_digits(walked, set(range(8))) == {0, 1, 2, 3}


def test_legs_fanning_out_of_a_trunk_are_not_digits():
    """A spider's three two-bone legs hang off its trunk, not off a limb's end, and keep their bodies."""
    spider = _tree([-1, 0, 0, 0, 1, 2, 3])
    assert rig._drop_digits(spider, set(range(7))) == set(range(7))
    leg_roots = _tree([-1, 0, 1, 1, 1, 0])
    assert rig._drop_digits(leg_roots, set(range(6))) == set(range(6))


def test_two_branches_or_long_chains_are_not_digits():
    """Two wings, or three tentacles of three bodies each, all keep their bodies."""
    wings = _tree([-1, 0, 0])
    assert rig._drop_digits(wings, {0, 1, 2}) == {0, 1, 2}
    tentacles = _tree([-1, 0, 0, 0, 1, 2, 3, 4, 5, 6])
    assert rig._drop_digits(tentacles, set(range(10))) == set(range(10))


def _poses(turns):
    """(F, 2, 3, 3) world rotations: a fixed parent and a child turned by each rotation."""
    return np.stack([np.stack([np.eye(3), t]) for t in [np.eye(3), *turns]])


def test_single_axis_bend_past_the_cone_is_a_hinge():
    """A knee turned only about z becomes a hinge on z, open the widest bend either way."""
    z = np.array([0.0, 0.0, 1.0])
    axis, span = rig._hinge(_poses([_turn(z, a) for a in np.radians([20, 60, 95])]), 1, 0)
    assert abs(abs(axis @ z) - 1.0) < 1e-6
    assert abs(span - np.radians(95)) < 0.02


def test_two_axis_or_small_motion_stays_a_ragdoll_joint():
    """A joint the clips swing two ways, or barely move, keeps the ragdoll cone."""
    x, z = np.eye(3)[0], np.eye(3)[2]
    swing = [_turn(z, np.radians(60)), _turn(x, np.radians(40))]
    assert rig._hinge(_poses(swing), 1, 0) is None
    assert rig._hinge(_poses([_turn(z, np.radians(5))]), 1, 0) is None


def _body(mass):
    """A stand-in rigid body with a capsule shape."""
    shape = SimpleNamespace(radius=1.0, second_point=SimpleNamespace(x=0.0, y=0.0, z=4.0))
    return SimpleNamespace(mass=mass, shape=shape, inertia=SimpleNamespace())


def test_mass_falls_off_down_the_joint_tree_within_the_ratio_cap():
    """Volume total is kept; shares shrink per joint and the lightest keeps 1/20 of the heaviest."""
    depths = list(range(16))
    bodies = [_body(100.0) for _ in depths]
    rig._normalize_mass(bodies, depths)
    masses = [b.mass for b in bodies]
    assert abs(sum(masses) - 1600.0) < 1e-6
    assert all(a >= b for a, b in zip(masses, masses[1:]))
    assert abs(masses[1] / masses[0] - rig._MASS_DECAY) < 1e-9
    assert abs(max(masses) / min(masses) - rig._MASS_RATIO_MAX) < 1e-9


def test_only_a_t_body_is_offset_from_its_bone():
    """A plain body's leftover transform is ignored; a bhkRigidBodyT's is its offset, in game units."""
    for kind, offset in ((NifFormat.bhkRigidBody, [0.0, 0.0, 0.0]), (NifFormat.bhkRigidBodyT, [0.0, 0.0, 14.0])):
        body = kind()
        body.translation.z, body.rotation.w = 2.0, 1.0
        rotation, moved = body_offset(body)
        assert np.allclose(rotation, np.eye(3)) and np.allclose(moved, offset)


def test_mesh_shaped_body_becomes_a_capsule():
    """A triangle-mesh body reads as the capsule along its longest side, in Oblivion's Havok units."""
    data, body, strips = NifFormat.Data(), NifFormat.bhkRigidBody(), NifFormat.NiTriStripsData()
    strips.num_vertices, strips.has_vertices = 2, True
    strips.vertices.update_size()
    strips.vertices[1].x, strips.vertices[1].y, strips.vertices[1].z = 70.0, 14.0, 14.0
    body.shape = NifFormat.bhkNiTriStripsShape()
    body.shape.num_strips_data = 1
    body.shape.strips_data.update_size()
    body.shape.strips_data[0] = strips
    data.blocks = [body]
    rig.capsule_mesh_bodies(data)
    assert isinstance(body.shape, NifFormat.bhkCapsuleShape)
    assert np.allclose([body.shape.radius, body.shape.first_point.x, body.shape.second_point.x], [1.0, 1.0, 9.0])


def test_plain_collision_becomes_blend_only_on_a_ragdoll_rig():
    """One plain collision object among blend ones is promoted; a lone one (a ghost's) is not."""
    for others, expected in ((1, NifFormat.bhkBlendCollisionObject), (0, NifFormat.bhkCollisionObject)):
        data, node = NifFormat.Data(), NifFormat.NiNode()
        node.collision_object = NifFormat.bhkCollisionObject()
        node.collision_object.body = body = NifFormat.bhkRigidBody()
        data.blocks = [node, node.collision_object, body] + [NifFormat.bhkBlendCollisionObject()] * others
        rig.blend_ragdoll_bodies(data)
        assert type(node.collision_object) is expected and node.collision_object.body is body
