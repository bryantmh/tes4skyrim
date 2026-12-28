"""A "Can't Wait" cell with a bed can still be slept in.

See: docs/commentary/tes5_import_world.md#cant-wait-cells-with-a-bed
"""
from tes5_import.base.bed_cells import CANT_WAIT_FLAG, open_bed_cells

BED = {'FormID': '001D3CDC', 'MNAM.Flags': '2147483649'}
CHAIR = {'FormID': '00000AAA', 'MNAM.Flags': '1'}


def cell(fid, flags=CANT_WAIT_FLAG | 0x400):
    """A CELL export record."""
    return {'FormID': fid, 'RecordFlags': str(flags)}


def ref(base, parent):
    """A REFR export record of `base` in cell `parent`."""
    return {'FormID': '00000BBB', 'NAME': base, 'ParentCELL': parent}


def test_only_a_cell_with_a_bed_loses_the_flag():
    """The bed's cell keeps its other flags; a cell with a chair keeps Can't Wait."""
    ship, hall = cell('001D3E7A'), cell('001D3E52')
    by_type = {'CELL': [ship, hall], 'FURN': [BED, CHAIR],
               'REFR': [ref('001d3cdc', '001D3E7A'), ref('00000AAA', '001D3E52')]}
    assert open_bed_cells(by_type, {}) == 1
    assert (ship['RecordFlags'], hall['RecordFlags']) == (str(0x400), str(CANT_WAIT_FLAG | 0x400))


def test_the_bed_and_its_reference_may_be_the_masters():
    """An overridden cell whose bed only the master places is opened too."""
    ship = cell('001D3E7A')
    master = {'001D3CDC': {'Signature': 'FURN', **BED},
              '00000BBB': {'Signature': 'REFR', **ref('001D3CDC', '001D3E7A')}}
    assert open_bed_cells({'CELL': [ship]}, master) == 1
