"""The converter's own package template roots: their package-data conditions name inputs the engine can read.

See: docs/commentary/tes5_import_package.md#sit-in-a-seat-in-another-cell
"""
import struct

import pytest

from tes5_import.packages.ambush_near import ambush_root_record
from tes5_import.packages.escort_when_near import escort_root_record, lead_root_record
from tes5_import.packages.greet_once import greet_once_root_record, greet_then_wait_root_record
from tes5_import.packages.sit_at import SEAT_UNAM, sit_at_root_record
from tes5_import.packages.stand_at import MARKER_UNAM, REPEAT_WHEN_COMPLETE, stand_at_root_record, stands_at_its_place

_TREE = (b'Procedure', b'Sequence', b'Stacked', b'Simultaneous', b'Random')
_REFERENCE_FUNCS = {1, 0x027F}


def _subrecords(record: bytes):
    """(type, payload) pairs of a packed record."""
    out, at, body = [], 0, record[24:]
    while at < len(body):
        size = struct.unpack_from('<H', body, at + 4)[0]
        out.append((body[at:at + 4], body[at + 6:at + 6 + size]))
        at += 6 + size
    return out


def _input_types_by_unam(subs):
    """{editor index: ANAM type} of the record's data inputs (the UNAM run right after them)."""
    types = []
    for sig, data in subs:
        if sig == b'ANAM':
            if data.rstrip(b'\0') in _TREE:
                break
            types.append(data.rstrip(b'\0'))
    first = next(i for i, (sig, _d) in enumerate(subs) if sig == b'UNAM')
    unams = [subs[first + k][1][0] for k in range(len(types))]
    return dict(zip(unams, types))


def _packdata_reference_params(subs):
    """Reference inputs of every package-data GetDistance / GetWithinDistance condition: its first parameter,
    and the input it runs on when Run On = Package Data."""
    out = []
    for sig, data in subs:
        if sig == b'CTDA' and data[0] & 0x08:
            _op, _v, func, _pad, p1, _p2, run_on, _ref, p3 = struct.unpack('<B3xfHHIIIIi', data[:32])
            if func in _REFERENCE_FUNCS:
                out += [p1, p3] if run_on == 6 else [p1]
    return out


def _step_conditions(subs, name):
    """Condition functions of the procedure `name`: the CTDAs since the step before it, after its own ANAM."""
    end = next(i for i, (sig, data) in enumerate(subs) if sig == b'PNAM' and data.rstrip(b'\0') == name)
    start = max(i for i, (sig, _) in enumerate(subs[:end]) if sig == b'ANAM')
    return [struct.unpack_from('<H', data, 8)[0] for sig, data in subs[start:end] if sig == b'CTDA']


@pytest.mark.parametrize('build, third', [(greet_once_root_record, b'Sandbox'), (greet_then_wait_root_record, b'Wait')])
def test_the_greeting_roots_greet_once_and_never_test_detection(build, third):
    """One ForceGreet procedure, no GetDetected (45) condition, every input it names exists; one root then waits."""
    subs = _subrecords(build(0x01000AC4))
    assert [d.rstrip(b'\0') for s, d in subs if s == b'PNAM' and d.endswith(b'\0') and d[:1].isalpha()][2] == third
    ends = [subs[i + 1][1][0] for i, (s, d) in enumerate(subs) if s == b'PNAM' and d in (b'ForceGreet\0', b'Wait\0')]
    assert ends[-1] == 1 and sum(ends) == 1
    functions = [struct.unpack_from('<H', data, 8)[0] for sig, data in subs if sig == b'CTDA']
    greets = [data for sig, data in subs if sig == b'PNAM' and data == b'ForceGreet\0']
    named = {data[0] for sig, data in subs if sig == b'PKC2'} - {0xFF}
    assert len(greets) == 1 and 45 not in functions
    assert _step_conditions(subs, b'ForceGreet').count(325) == 1
    assert named <= set(_input_types_by_unam(subs))


def test_the_ambush_root_measures_from_its_place():
    """The target's distance is taken from the Place input, not the actor (who stops at the radius's edge)."""
    subs = _subrecords(ambush_root_record(0x01000ABF))
    gate = next(data for sig, data in subs if sig == b'CTDA')
    run_on, p3 = struct.unpack_from('<I', gate, 20)[0], struct.unpack_from('<i', gate, 28)[0]
    assert run_on == 6 and _input_types_by_unam(subs)[p3] == b'SingleRef'


@pytest.mark.parametrize('record', [
    sit_at_root_record(0x01000ABC), escort_root_record(0x01000ABD), ambush_root_record(0x01000ABF),
    lead_root_record(0x01000ABE), stand_at_root_record(0x01000AC5),
], ids=['sit', 'escort', 'ambush', 'lead', 'stand'])
def test_a_reference_condition_reads_a_single_ref_input(record):
    """A TargetSelector there faulted the engine on load (SkyrimSE+0x4a0a5f)."""
    subs = _subrecords(record)
    types = _input_types_by_unam(subs)
    params = _packdata_reference_params(subs)
    assert params
    assert all(types.get(p) == b'SingleRef' for p in params), (params, types)


def test_the_sit_root_gates_find_on_its_seat_input():
    """Vanilla Sit's tree with one condition, on Find, reading the Seat input."""
    subs = _subrecords(sit_at_root_record(0x01000ABC))
    assert _packdata_reference_params(subs) == [SEAT_UNAM]
    find = next(i for i, (sig, data) in enumerate(subs) if sig == b'PNAM' and data.rstrip(b'\0') == b'Find')
    assert subs[find - 1][0] == b'CTDA'
    assert [d.rstrip(b'\0') for s, d in subs if s == b'ANAM' and d.rstrip(b'\0') in _TREE].count(b'Stacked') == 0


def test_the_sit_root_travels_to_its_sit_location_first():
    """The first procedure is a Travel to the Sit Location (Porim stood ~460 away with Find beside Travel)."""
    subs = _subrecords(sit_at_root_record(0x01000ABC))
    first = next(i for i, (sig, data) in enumerate(subs) if sig == b'PNAM')
    assert subs[first][1].rstrip(b'\0') == b'Travel'
    assert subs[first + 2][1][0] == 0


def test_the_stand_root_holds_at_its_marker_and_travels_back_to_it():
    """HoldPosition runs within 20 units of the marker, a SingleRef input; else Travel, which has no condition."""
    subs = _subrecords(stand_at_root_record(0x01000AC5))
    steps = [d.rstrip(b'\0') for s, d in subs if s == b'PNAM' and d[:1].isalpha()]
    assert steps == [b'HoldPosition', b'Travel']
    assert _packdata_reference_params(subs) == [MARKER_UNAM]
    assert [struct.unpack('<II', d) for s, d in subs if s == b'PRCB'] == [(2, REPEAT_WHEN_COMPLETE)]
    assert _step_conditions(subs, b'HoldPosition') == [1] and not _step_conditions(subs, b'Travel')
    named = {data[0] for sig, data in subs if sig == b'PKC2'}
    assert named <= set(_input_types_by_unam(subs))


@pytest.mark.parametrize('kind, place, radius, stands', [
    ('0', '0021FB53', '0', True), ('3', '00000000', '50', True), ('2', '00000000', '0', True),
    ('0', '0021FB53', '60', False), ('1', '0019EF01', '0', False), ('0', '00000000', '0', False)])
def test_a_wander_under_60_with_a_place_stands(kind, place, radius, stands):
    """Oblivion.exe 0x63866D: radius < 60 stands at the place; a whole cell is wandered at any radius."""
    rec = {'PKDT.Type': '5', 'PLDT.Type': kind, 'PLDT.Location': place, 'PLDT.Radius': radius}
    assert stands_at_its_place(rec) is stands
