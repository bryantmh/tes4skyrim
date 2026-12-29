"""A creature without packages stands where it is."""

from tes5_import.packages.stand_still import STANDING_CREATURE, mark_standing_creatures


def test_only_a_creature_without_packages_stands():
    """One with packages of its own keeps them and the master package."""
    waits, walks = {}, {"AIPackageCount": "1", "AIPackage[0]": "00012345"}
    mark_standing_creatures({"CREA": [waits, walks]})
    assert STANDING_CREATURE in waits
    assert STANDING_CREATURE not in walks
