"""A FO3/FNV bhkLiquidAction, which corrupts Skyrim's memory, leaves the body; a real constraint stays.

See: docs/commentary/asset_convert_collision.md#liquid-action
"""
from asset_convert.nif import nif_converter
from asset_convert.collision import collision
from asset_convert.nif.nifcore import NifFormat

assert nif_converter


def test_only_the_liquid_action_is_unlinked():
    """A body with a hinge and a liquid action keeps the hinge."""
    body = NifFormat.bhkRigidBodyT()
    hinge = NifFormat.bhkHingeConstraint()
    body.num_constraints = 2
    body.constraints.update_size()
    body.constraints[0] = NifFormat.bhkLiquidAction()
    body.constraints[1] = hinge
    collision._convert_rigid_body(body)
    assert body.num_constraints == 1
    assert list(body.constraints) == [hinge]
