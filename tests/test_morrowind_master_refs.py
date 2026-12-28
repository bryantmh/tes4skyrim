"""A Morrowind plugin's edits and deletions of its masters' placements land on the converted ones."""

import struct
from types import SimpleNamespace

import pytest

from tes4_export.morrowind_cell import parse_cell
from tes4_export.morrowind_master_refs import MasterPlacements
from tes4_export.tes3_reader import read_file

_ROCK = '01000123'


def _sub(name: str, data: bytes) -> bytes:
    """One TES3 subrecord."""
    return name.encode() + struct.pack('<I', len(data)) + data


def _record(name: str, *subs) -> bytes:
    """One TES3 record."""
    body = b''.join(subs)
    return name.encode() + struct.pack('<III', len(body), 0, 0) + body


def _placed(number: int, z: float, deleted: bool = False, x: float = 10.0) -> bytes:
    """One placement of the rock."""
    return (_sub('FRMR', struct.pack('<I', number)) + _sub('NAME', b'rock\0')
            + (_sub('DELE', bytes(4)) if deleted else b'') + _sub('DATA', struct.pack('<6f', x, 20.0, z, 0, 0, 0)))


def _plugin(path, masters, *refs, deleted: bool = False) -> str:
    """A TES3 file with one exterior cell holding `refs`."""
    header = _sub('HEDR', struct.pack('<fI', 1.3, 0) + bytes(292))
    for master in masters:
        header += _sub('MAST', master.encode() + b'\0') + _sub('DATA', bytes(8))
    cell = [_sub('NAME', b'\0'), _sub('DATA', struct.pack('<Iii', 0, 0, 0))]
    cell += [_sub('DELE', bytes(4))] if deleted else []
    path.write_bytes(_record('TES3', header) + _record('CELL', *cell, *refs))
    return str(path)


def _cell(path: str):
    """The one CELL record of a file."""
    return next(rec for rec in read_file(path)[1] if rec.type == 'CELL')


@pytest.fixture
def edited(tmp_path):
    """A master with two rocks over one another, converted, and a plugin that deletes the upper and moves the lower."""
    _plugin(tmp_path / 'Base.esm', [], _placed(1, 0.0), _placed(2, 50.0))
    plugin = _plugin(tmp_path / 'Mod.esp', ['Base.esm'], _placed(0x01000002, 0.0, deleted=True),
                     _placed(0x01000001, 0.0, x=99.0), _placed(3, 5.0))
    export = tmp_path / 'export'
    export.mkdir()
    blocks = [['---RECORD_BEGIN---', f'FormID=0000000{number}', 'NAME=00000123', 'ParentCELL=00000900',
               'RecordFlags=1024', 'PosX=10.0', 'PosY=20.0', f'PosZ={z}', '---RECORD_END---']
              for number, z in ((7, 4.0), (8, 54.0))]
    (export / 'REFR.txt').write_text('\n'.join(line for block in blocks for line in block), encoding='utf-8')
    ctx = SimpleNamespace(export_root=str(tmp_path), master_dirs=[(str(export), {0: 1})],
                          resolve=lambda record_id: _ROCK)
    return MasterPlacements(ctx, plugin), parse_cell(_cell(plugin)).refs


def test_a_deleted_placement_leaves_its_cell(tmp_path):
    """Only a DELE before the first placement deletes the cell."""
    assert not _cell(_plugin(tmp_path / 'A.esp', [], _placed(1, 0.0, deleted=True), _placed(2, 0.0))).deleted
    assert _cell(_plugin(tmp_path / 'B.esp', [], deleted=True)).deleted


def test_a_deletion_names_the_converted_placement(edited):
    """The master's rock nearest that height is deleted, in its own cell, with its flags kept."""
    masters, refs = edited
    assert masters.deletions(refs) == [('REFR', '01000008', ['RecordFlags=1056', 'ParentCELL=01000900'])]


def test_an_edit_takes_the_masters_formid_once(edited):
    """A moved rock is found where the master had it; the plugin's own rock is nobody's."""
    masters, (_gone, moved, own) = edited
    assert masters.take(moved).form_id == '01000007'
    assert masters.take(own) is None
    assert masters.missing == 0
