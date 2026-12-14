"""Where each cell's records sit in an export's per-type files.

One row per run of records that share a `ParentCELL`: the type, the cell, and
the byte range. A tool opens one cell by parsing only its ranges instead of the
whole file. The Export step writes it; each indexed file's size and mtime are
stored with it, so a reader rebuilds a stale or missing index itself.
See: docs/commentary/tes5_import_navmesh.md#cellview-cell-index
"""

import mmap
import os

from tes5_import.base.text_reader import DELIM_BEGIN, parse_file_range

#: The index file, beside the record files it describes.
NAME = '_CELL_SPANS.tsv'

#: The per-cell record types indexed.
CELL_TYPES = ('REFR', 'PGRD', 'LAND')

#: Whole-plugin copies of these records that older builds' tools kept; writing the index deletes them.
LEGACY_COPIES = ('cell_index.sqlite', 'navmesh_index.pkl', 'audit_index3.pkl')

_PARENT = b'\nParentCELL='
_BEGIN_LINE = b'\n' + DELIM_BEGIN


def _scan(buf) -> list:
    """`(cell, start, end)` for each run of consecutive records of one cell in `buf`."""
    runs, cur, start = [], None, 0
    pos = buf.find(_PARENT)
    while pos >= 0:
        eol = buf.find(b'\n', pos + 1)
        eol = len(buf) if eol < 0 else eol
        cell = buf[pos + len(_PARENT):eol].strip().decode('ascii', 'replace').upper()
        if cell != cur:
            begin = buf.rfind(_BEGIN_LINE, 0, pos) + 1
            if cur is not None:
                runs.append((cur, start, begin))
            cur, start = cell, begin
        pos = buf.find(_PARENT, eol)
    if cur is not None:
        runs.append((cur, start, len(buf)))
    return runs


def _runs(path) -> list:
    """`_scan` over the file at `path`; [] for an empty file."""
    with open(path, 'rb') as fh:
        try:
            mm = mmap.mmap(fh.fileno(), 0, access=mmap.ACCESS_READ)
        except ValueError:
            return []
        with mm:
            return _scan(mm)


def _stamp(path) -> str:
    """`path`'s size and modification time, the index's freshness key for it."""
    st = os.stat(path)
    return f'{st.st_size}:{st.st_mtime_ns}'


def _files(export_dir) -> dict:
    """{type: path} of the indexed record files `export_dir` holds."""
    out = {}
    for sig in CELL_TYPES:
        path = os.path.join(export_dir, sig + '.txt')
        if os.path.isfile(path):
            out[sig] = path
    return out


def write(export_dir) -> dict:
    """Index `export_dir`'s per-cell record files, dropping `LEGACY_COPIES`; returns {type: {cell: [(start, end)]}}."""
    for name in LEGACY_COPIES:
        if os.path.isfile(os.path.join(export_dir, name)):
            os.remove(os.path.join(export_dir, name))
    spans, lines = {}, []
    for sig, path in _files(export_dir).items():
        lines.append(f'#{sig}\t{_stamp(path)}')
        for cell, start, end in _runs(path):
            lines.append(f'{sig}\t{cell}\t{start}\t{end}')
            spans.setdefault(sig, {}).setdefault(cell, []).append((start, end))
    target = os.path.join(export_dir, NAME)
    with open(target + '.tmp', 'w', encoding='ascii', newline='\n') as fh:
        fh.write('\n'.join(lines) + '\n')
    os.replace(target + '.tmp', target)
    return spans


def _read(export_dir):
    """The stored index as (stamps, spans), or None when there is none."""
    path = os.path.join(export_dir, NAME)
    if not os.path.isfile(path):
        return None
    stamps, spans = {}, {}
    with open(path, encoding='ascii') as fh:
        for line in fh:
            parts = line.rstrip('\n').split('\t')
            if parts[0].startswith('#'):
                stamps[parts[0][1:]] = parts[1]
            elif len(parts) == 4:
                spans.setdefault(parts[0], {}).setdefault(parts[1], []).append(
                    (int(parts[2]), int(parts[3])))
    return stamps, spans


def load(export_dir) -> dict:
    """{type: {cell: [(start, end)]}} for `export_dir`, rebuilt when missing or stale."""
    stored = _read(export_dir)
    files = _files(export_dir)
    if stored is None or stored[0] != {sig: _stamp(p) for sig, p in files.items()}:
        return write(export_dir)
    return stored[1]


def cell_records(export_dir, spans: dict, sig: str, cell: str) -> list:
    """The `sig` records of `cell` (upper-case FormID hex), parsed from its ranges alone."""
    path = os.path.join(export_dir, sig + '.txt')
    out = []
    for start, end in spans.get(sig, {}).get(cell, ()):
        out += [r for r in parse_file_range((path, start, end))
                if (r.get('ParentCELL') or '').upper() == cell]
    return out
