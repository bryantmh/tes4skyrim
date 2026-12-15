"""Redguard export rules that turn authored data into Skyrim records."""

from tes4_export.export_redguard import adding_light


def test_adding_light_keeps_positive_part_rounded():
    """A warm light keeps its positive channels, rounded to 32, and 2/3 of its range, rounded to 64."""
    assert adding_light((255, 121, -255), 1281) == ((255, 128, 0), 832)


def test_adding_light_clamps_radius():
    """Far-reaching lights stop at 1024; short ones start at 256."""
    assert adding_light((255, 121, -255), 4033)[1] == 1024
    assert adding_light((64, 64, 64), 100)[1] == 256


def test_darkening_light_places_nothing():
    """A light whose channels only subtract has no Skyrim equivalent."""
    assert adding_light((-83, -255, -255), 1878) is None
    assert adding_light((10, -255, -255), 1878) is None
