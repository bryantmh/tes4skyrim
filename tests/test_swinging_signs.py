"""Swinging signs. See docs/commentary/asset_convert_collision.md#swinging-sign-layout."""
from types import SimpleNamespace

import pytest

from asset_convert.collision.collision import move_simulated_bodies_to_clutter
from asset_convert.collision.collision_constraints import hand_joints_to_moving_body
from asset_convert.nif.nifcore import NifFormat


def _body(mass, motion=3, layer=2):
    """Create a body with both Havok filter copies populated."""
    body = NifFormat.bhkRigidBody()
    body.mass = mass
    body.motion_system = motion
    body.havok_col_filter.layer = layer
    body.havok_col_filter_copy.layer = layer
    return body


@pytest.mark.parametrize('mass, motion, layer, expected', [
    (5, 3, 2, 4),  # simulated sign board
    (0, 7, 2, 2),  # fixed anchor
    (5, 4, 2, 2),  # animated by keyframes
    (5, 3, 5, 5),  # unrelated layer
])
def test_board_filters(mass, motion, layer, expected):
    """Only a simulated body on ANIMSTATIC should move to CLUTTER."""
    body = _body(mass, motion, layer)
    move_simulated_bodies_to_clutter(SimpleNamespace(blocks=[body]))
    assert int(body.havok_col_filter.layer) == expected
    assert int(body.havok_col_filter_copy.layer) == expected


def _attach(owner, other, joint):
    """Attach a joint in Oblivion's owner-first order."""
    joint.num_entities = 2
    joint.entities.update_size()
    joint.entities[0], joint.entities[1] = owner, other
    owner.num_constraints += 1
    owner.constraints.update_size()
    owner.constraints[owner.num_constraints - 1] = joint
    return joint


def test_sign_hinge_keeps_physical_limits_and_existing_joints():
    """Changing owners reverses the hinge exactly once and preserves unrelated joints."""
    anchor, board, chain = _body(0), _body(5), _body(1)
    hinge = _attach(anchor, board, NifFormat.bhkLimitedHingeConstraint())
    fixed = _attach(anchor, board, NifFormat.bhkStiffSpringConstraint())
    existing = _attach(board, chain, NifFormat.bhkHingeConstraint())
    joint = hinge.limited_hinge
    joint.pivot_a.x, joint.pivot_b.x = 3, 7
    joint.min_angle, joint.max_angle = -0.25, 0.5
    data = SimpleNamespace(blocks=[anchor, board, chain, hinge, fixed, existing])

    assert hand_joints_to_moving_body(data) == 1
    assert list(anchor.constraints) == [fixed]
    assert list(board.constraints) == [existing, hinge]
    assert list(hinge.entities) == [board, anchor]
    assert (joint.pivot_a.x, joint.pivot_b.x) == (7, 3)
    assert (joint.min_angle, joint.max_angle) == (-0.5, 0.25)
    assert hand_joints_to_moving_body(data) == 0
