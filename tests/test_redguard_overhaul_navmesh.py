"""The navmesh the visual overhaul's plugin carries over Redguard.esm's."""
import struct
from types import SimpleNamespace

from tes5_import import redguard_overhaul_navmesh as nav
from tes5_import.base.tes5_reader import decompress, subrecords
from tes5_import.base.writer import pack_record, pack_subrecord

#: The place in the file of everything these tests put into the converted Redguard.esm.
PLACE = ((0, b'WRLD'),)


def navmesh(fid: int, mesh: bytes, objects: bytes = b'') -> bytes:
    """A NAVM record of `mesh`, naming `objects` beside it."""
    return pack_record('NAVM', fid, 0, pack_subrecord('NVNM', mesh) + pack_subrecord('ONAM', objects))


def masters(records: dict, cells: dict) -> SimpleNamespace:
    """Converted masters that hold `records` ({FormID: bytes}) and navmeshes by cell."""
    return SimpleNamespace(record=lambda fid: records.get(fid, b''), navms=lambda cell: cells.get(cell, []),
                           group_path=lambda fid: PLACE if fid in records or fid in cells else ())


def test_only_another_mesh_is_a_change():
    """A navmesh that names other objects around the same mesh stays Redguard.esm's; one with another mesh is overridden in place."""
    index = masters({1: navmesh(1, b'same', b'abcd'), 2: navmesh(2, b'old')}, {})
    made = {(10, 0): (navmesh(1, b'same'), {'fid': 1}), (11, 0): (navmesh(2, b'new'), {'fid': 2}), (12, 0): (None, None)}
    out, facts = nav.changed(made, index)
    assert out == [(2, navmesh(2, b'new'), PLACE)] and facts == [{'fid': 2}]


def test_a_cell_without_one_gets_its_navmesh_among_its_temporary_children():
    """Its record goes where a new reference of that cell would."""
    out, _ = nav.changed({(10, 0): (navmesh(5, b'new'), {'fid': 5})}, masters({}, {10: []}))
    assert out[0][2] == (*PLACE, (6, struct.pack('<I', 10)), (9, struct.pack('<I', 10)))


def test_a_door_on_a_changed_navmesh_names_its_new_triangle():
    """Only the door's navmesh link changes, and a door whose link stays is left alone."""
    def door(fid, triangle):
        """A converted door reference that stands on a triangle of navmesh 2."""
        return pack_record('REFR', fid, 0x400, pack_subrecord('NAME', bytes(4)) + pack_subrecord('XNDP', struct.pack('<Ihxx', 2, triangle))
                           + pack_subrecord('DATA', bytes(24)))
    index = masters({2: navmesh(2, b'old'), 20: door(20, 3), 21: door(21, 4)}, {})
    made = {(11, 0): (navmesh(2, b'new'), {'fid': 2, 'door_xndp': {20: (2, 7), 21: (2, 4)}})}
    out, _ = nav.changed(made, index)
    assert [fid for fid, *_ in out] == [2, 20]
    assert subrecords(decompress(out[1][1][24:], 0)) == subrecords(door(20, 7)[24:])


def test_navmeshes_keep_the_ids_they_have():
    """A cell's navmesh takes the id Redguard.esm gave it, and a cell that had none gets one of the plugin's own."""
    numbers = nav.Numbering(SimpleNamespace(derive_formid=lambda kind, key: 99), masters({}, {10: [7]}))
    assert numbers.derive_formid('NAVM', (10, 0)) == 7 and numbers.derive_formid('NAVM', (11, 0)) == 99


def test_the_scenery_joins_the_islands_own_records():
    """Moved land replaces the cell's, stone gets a radius and its references come in, and what is no obstacle stays out."""
    cell = {'FormID': '01000002', 'ParentWRLD': '01000001'}
    redguard = {'WRLD': [{'FormID': '01000001', 'EditorID': 'RGISLAND'}], 'CELL': [cell, {'FormID': '01000009'}],
                'LAND': [{'FormID': '01000003', 'ParentCELL': '01000002', 'VHGT': 'old'}], 'REFR': [{'FormID': '01000008', 'ParentCELL': '01000009', 'NAME': '01000007'}]}
    box = {f'OBND.{axis}{end}': str(value) for axis, value in zip('XYZ', (3, 4, 12)) for end in (1, 2)}
    own = {'PGRD': [{'FormID': '02000003', 'ParentCELL': '01000002'}], 'STAT': [{'FormID': '02000001', **box}], 'LAND': [{'FormID': '01000003', 'ParentCELL': '01000002', 'VHGT': 'new'}],
           'REFR': [{'FormID': f'0200001{i}', 'NAME': base, 'ParentCELL': '01000002'} for i, base in enumerate(('02000001', '02000005'))]}
    made = nav._island(redguard, own)
    assert [rec['VHGT'] for rec in made['LAND']] == ['new'] and made['CELL'] == [cell] and len(made['PGRD']) == 1
    assert [rec['FormID'] for rec in made['REFR']] == ['02000010'] and made['STAT'][0]['Model.MODB'] == '13.0'
