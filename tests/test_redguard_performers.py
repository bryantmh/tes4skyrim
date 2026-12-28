"""Redguard's animation groups and the props and people of ours that move by them: no game files needed."""
import struct

import numpy as np

from asset_convert.nif.nifcore import NifFormat
from asset_convert.nif.rigged import set_matrix
from tes4_export.redguard_creatures import own_lines, wear_lines
from tes4_export.redguard_groups import BACK, COUNT, END, SHOW, groups, idle_name, played, push_name
from tes4_export.redguard_performers import is_borrowed
from tes4_export.redguard_soup import ACTOR_PREFIX, ACTOR_SIZE


def test_a_group_goes_back_as_often_as_asked():
    """COUNT sets the rounds a BACK step goes; a pushed count wins over the group's own."""
    steps = [(SHOW, 1), (COUNT, 2), (SHOW, 5), (SHOW, 6), (BACK, 2), (SHOW, 9), (END, 0), (SHOW, 99)]
    assert played(steps) == (1, 5, 6, 5, 6, 9)
    assert played(steps, 3) == (1, 5, 6, 5, 6, 5, 6, 9)


def test_clip_names_tell_a_count_from_a_way_of_stopping():
    """The second argument 0 to 2 is how a pushed group stops; any other is how often it goes round."""
    assert (push_name(157, 13), push_name(157, 1), idle_name(12)) == ('Push157x13', 'Push157', 'Idle12')


def test_groups_are_read_by_the_actors_name():
    """Each group's three-byte steps split into what (low four bits) and value."""
    def group(number, steps):
        """One group's bytes."""
        body = b''.join((what | value << 4).to_bytes(3, 'little') for what, value in steps)
        return struct.pack('<5H', 8 + len(body), number, 0, 0, len(steps)) + body

    record = bytearray(ACTOR_SIZE)
    record[4:11] = b'SERPENT'
    struct.pack_into('<i', record, 49, 4)
    rahd = bytearray(ACTOR_PREFIX)
    struct.pack_into('<i', rahd, 0, 1)
    lists = b'\0' * 4 + group(3, [(SHOW, 700), (END, 0)]) + group(4, [(SHOW, 2)]) + b'\0' * 10
    head = bytes(rahd + record)
    sections = {'RAHD': (0, len(head)), 'RAGR': (len(head), len(lists))}
    assert groups(head + lists, sections, 'SERPENT') == {3: [(SHOW, 700), (END, 0)], 4: [(SHOW, 2)]}
    assert groups(head + lists, sections, 'NOBODY') == {}


def test_only_skyrims_shapes_are_borrowed():
    """The shapes a pack must not hold are told by their name."""
    shape = NifFormat.NiTriShape()
    shape.name = b'Skyrim:Bones'
    assert is_borrowed(shape)
    shape.name = b'oar'
    assert not is_borrowed(shape)


def test_a_worn_mesh_replaces_the_outfit():
    """A person or creature with `wear` names the mesh, race and slots; one without gets no such keys."""
    wear = {'model': 'redguard/worn/x.nif', 'race': 'Skyrim:013742', 'slots': 4}
    lines = wear_lines({'wear': wear})
    assert 'Wear.Race=Skyrim:013742' in lines and 'Wear[0].Slots=4' in lines and 'Wear.With=' in lines
    assert wear_lines({'outfit': '0009EF83'}) == []
    assert own_lines({'wear': wear, 'still': True}) == ['StandsStill=1', *lines]


def test_a_bones_axes_are_written_row_by_row():
    """`set_matrix` fills the NIF's matrix so that reading it back gives the same rows."""
    matrix = NifFormat.Matrix33()
    rows = np.arange(9, dtype=float).reshape(3, 3)
    set_matrix(matrix, rows)
    assert np.allclose(matrix.as_list(), rows)
