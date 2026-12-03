"""Synthetic Morrowind ragdolls: digit trimming, hinge detection, mass falloff.

See: docs/commentary/asset_convert_creature.md#morrowind-synthetic-ragdolls
"""

from types import SimpleNamespace

import numpy as np

from asset_convert.nif.pyffi_monkey_patch import apply_patches
apply_patches()

from asset_convert.havok import hkx_ragdoll_morrowind as rig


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
