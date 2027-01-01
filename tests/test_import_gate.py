"""The import gate fails on a planted fault and stays quiet on a known one."""
import struct

from tools.engine_compare.compare import cannot_compare
from tools.validate.import_gate import findings, new_findings


def _record(sig: bytes, fid: int, body: bytes = b'') -> bytes:
    """One plugin record."""
    return sig + struct.pack('<IIIIHH', len(body), 0, fid, 0, 44, 0) + body


def _plugin(tmp_path, *ids) -> str:
    """A plugin of one miscellaneous item per id, laid out as the output folder is; returns that folder."""
    items = b''.join(_record(b'MISC', fid) for fid in ids)
    group = b'GRUP' + struct.pack('<I', 24 + len(items)) + b'MISC' + bytes(12) + items
    header = b'HEDR' + struct.pack('<HfII', 12, 1.71, len(ids) + 1, 0x900)
    folder = tmp_path / 'Test.esp'
    folder.mkdir()
    (folder / 'Test.esp').write_bytes(_record(b'TES4', 0, header) + group)
    return str(tmp_path)


def test_a_planted_duplicate_id_is_new(tmp_path):
    """Two records under one id fail against an empty baseline."""
    assert new_findings(findings('Test.esp', _plugin(tmp_path, 0x800, 0x801, 0x800)), {}) == {
        'load duplicate-formid': (0, 1)}


def test_a_clean_plugin_has_nothing_new(tmp_path):
    """Distinct ids raise nothing."""
    assert not findings('Test.esp', _plugin(tmp_path, 0x800, 0x801))


def test_a_missing_plugin_is_a_failure(tmp_path):
    """An audit that could not read the plugin never counts as clean."""
    assert 'load DID NOT RUN' in findings('Test.esp', str(tmp_path))


def test_only_growth_is_new():
    """A known fault is quiet at its count or below, and new above it."""
    assert not new_findings({'load a': 2}, {'load a': 3})
    assert new_findings({'load a': 4}, {'load a': 3}) == {'load a': (3, 4)}


def test_a_plugin_without_an_engine_here_is_left_out(tmp_path):
    """The dialogue comparison skips add-ons and games it has no engine for, and says why."""
    for text in ('Source=TES3', 'Master[0]=Oblivion.esm'):
        (tmp_path / '_HEADER.txt').write_text(text + '\n', encoding='utf-8')
        assert cannot_compare(tmp_path)
