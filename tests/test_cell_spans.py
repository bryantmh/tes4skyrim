"""The Export step's cell index: one cell's records read from their byte ranges alone."""

import os

from tes5_import.base import cell_spans


def _rec(fid, cell, extra=''):
    """One export record block placed in `cell`."""
    return (f'---RECORD_BEGIN---\nSignature=REFR\nFormID={fid}\nParentCELL={cell}\n{extra}'
            '---RECORD_END---\n\n')


def _export(tmp_path, refrs):
    """An export folder whose REFR.txt holds `refrs` (fid, cell) in order."""
    (tmp_path / 'REFR.txt').write_text(''.join(_rec(f, c) for f, c in refrs), encoding='utf-8')
    return str(tmp_path)


def test_a_cell_reads_only_its_own_records(tmp_path):
    """A cell split into two runs reads both, and nothing of its neighbors."""
    export = _export(tmp_path, [('01', '000000AA'), ('02', '000000AA'), ('03', '000000BB'),
                                ('04', '000000AA')])
    spans = cell_spans.write(export)
    assert len(spans['REFR']['000000AA']) == 2
    got = cell_spans.cell_records(export, spans, 'REFR', '000000AA')
    assert [r['FormID'] for r in got] == ['01', '02', '04']
    assert [r['FormID'] for r in cell_spans.cell_records(export, spans, 'REFR', '000000BB')] == ['03']


def test_a_changed_export_is_indexed_again_on_read(tmp_path):
    """A rewritten record file no longer matches the stored stamp, so `load` rebuilds."""
    export = _export(tmp_path, [('01', '000000AA')])
    cell_spans.write(export)
    _export(tmp_path, [('01', '000000AA'), ('02', '000000CC')])
    os.utime(tmp_path / 'REFR.txt', ns=(1, 1))
    assert set(cell_spans.load(export)['REFR']) == {'000000AA', '000000CC'}


def test_writing_the_index_drops_the_old_whole_plugin_copies(tmp_path):
    """The copies older tools kept beside the export are deleted."""
    export = _export(tmp_path, [('01', '000000AA')])
    for name in cell_spans.LEGACY_COPIES:
        (tmp_path / name).write_bytes(b'old')
    cell_spans.write(export)
    assert not any((tmp_path / name).exists() for name in cell_spans.LEGACY_COPIES)
