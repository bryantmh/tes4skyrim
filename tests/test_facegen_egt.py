"""The .egt reader and the RACE FaceGen export lines.

See: docs/commentary/asset_convert_facegen.md#egt-facegen-texture-basis
"""

import struct
from types import SimpleNamespace

import pytest

from asset_convert.character import facegen_egt
from tes4_export.record_types import actors


def _egt(modes) -> bytes:
    """A 1x1 .egt of (scale, r, g, b) modes."""
    head = b'FREGT003' + struct.pack('<5I', 1, 1, len(modes), 0, 81)
    return head.ljust(64, b'\0') + b''.join(struct.pack('<f3b', *m) for m in modes)


def test_each_mode_is_scaled_by_the_files_own_factor(tmp_path):
    """The float before a mode's planes multiplies them."""
    path = tmp_path / 'head.egt'
    path.write_bytes(_egt([(0.5, 10, -20, 30), (2.0, 1, 2, 3)]))
    assert facegen_egt.load_egt_mode_means(path) == [(5.0, -10.0, 15.0), (2.0, 4.0, 6.0)]


def test_only_the_modes_the_engine_applies_are_read(tmp_path):
    """Modes past the engine's 30 change nothing in game."""
    path = tmp_path / 'long.egt'
    path.write_bytes(_egt([(1.0, 1, 1, 1)] * 50))
    assert len(facegen_egt.load_egt_mode_means(path)) == 30


def test_a_truncated_file_reads_as_none(tmp_path):
    """Half an .egt gives no modes rather than wrong ones."""
    path = tmp_path / 'cut.egt'
    path.write_bytes(_egt([(1.0, 1, 1, 1)] * 4)[:-3])
    assert facegen_egt.load_egt_mode_means(path) is None


@pytest.mark.parametrize('faces, keys', [(1, ['FGGS']), (2, ['FGGS', 'Female.FGGS'])])
def test_a_race_exports_every_mean_face_it_holds(faces, keys):
    """Oblivion's race has one face, Fallout's a male then a female one."""
    rec = SimpleNamespace(subrecords=[SimpleNamespace(type='FGGS', data=bytes([i + 1])) for i in range(faces)])
    lines = []
    actors._emit_race_facegen(lines, rec)
    assert lines == [f'{key}=0{i + 1}' for i, key in enumerate(keys)]
