"""Per-cell navmesh index: open ONE cell without materializing the plugin.

A cell's REFR, PGRD and LAND records are read straight from the export, through
the byte ranges the Export step indexes (`cell_spans`); nothing is copied. The
small whole-plugin tables (carving bases, doors, CELL records) are parsed from
their own files on first use.

Each plugin answers only for what it OWNS, and a lookup walks the master chain
(TR_Mainland -> Morrowind_ob -> Oblivion) until a plugin answers. The child's
own record wins; nothing is duplicated.

See: docs/commentary/tes5_import_navmesh.md#cellview-cell-index
"""

import os

from asset_convert.game_paths import current_namespace, namespace_for, set_namespace
from core.plugin_masters import master_dir, masters_from_export_header
from tes5_import.base import cell_spans
from tes5_import.base.obstacles import index_obstacles
from tes5_import.base.text_reader import (get_formid, get_str, group_records_by_type,
                                          parse_export_directory)
from tes5_import.navmesh.pool import build_base_model_index, model_key

#: Every base type the import's `build_base_model_index` may carve with, plus the scripts that make one an obstacle.
BASE_PARSE = {'STAT', 'CONT', 'FURN', 'ACTI', 'TREE', 'FLOR', 'SCPT'}

#: The whole-plugin types a store parses for its shared tables.
_SHARED_TYPES = BASE_PARSE | {'CELL', 'DOOR'}


def carving_bases(by_type):
    """The import's base-model table: obstacles indexed first, so they carve nothing.

    See: docs/commentary/tes5_import_navmesh.md#scripted-blockers-are-obstacles
    """
    index_obstacles(by_type, None)
    return build_base_model_index(by_type)


def door_model_map(by_type):
    """Return a MAP of DOOR FormID -> model key, never a bare set.

    Keyed by the FULL FormID, as `pool.build_base_model_index` keys the
    pipeline's. A bare set makes _collect_doors take its legacy
    membership-only path, which skips panel centering and the per-model
    threshold axis and width.

    See: docs/commentary/tes5_import_navmesh.md#base-ids-carry-their-plugin-index
    """
    out = {}
    for d in by_type.get('DOOR', []):
        f = get_formid(d, 'FormID')
        m = get_str(d, 'Model.MODL') or get_str(d, 'MODL')
        if f and m:
            out[f] = model_key(m)
    return out


def _shared_tables(export):
    """(base_model, door_fids, cells) parsed from `export`'s own files, in its asset namespace."""
    previous = current_namespace()
    set_namespace(namespace_for(export))
    try:
        by_type = group_records_by_type(parse_export_directory(export, type_filter=_SHARED_TYPES))
        return carving_bases(by_type), door_model_map(by_type), by_type.get('CELL', [])
    finally:
        set_namespace(previous)


class _Store(object):
    """One plugin's own records, read through its cell ranges."""

    def __init__(self, export):
        """Open `export`'s cell ranges; the shared tables load on first use."""
        self.export = export
        self.spans = cell_spans.load(export)
        self._shared = None

    def shared(self):
        """(base_model, door_fids, cells) of this plugin alone."""
        if self._shared is None:
            self._shared = _shared_tables(self.export)
        return self._shared

    def _owns(self, fid):
        """True when one of this plugin's per-cell files holds records of `fid`."""
        return any(fid in self.spans.get(sig, {}) for sig in cell_spans.CELL_TYPES)

    def of_cell(self, fid):
        """`(refrs, pgrd, land)` for one cell, or None when not ours."""
        if not self._owns(fid):
            return None
        got = {sig: cell_spans.cell_records(self.export, self.spans, sig, fid)
               for sig in cell_spans.CELL_TYPES}
        return (got['REFR'], got['PGRD'][-1] if got['PGRD'] else None,
                got['LAND'][-1] if got['LAND'] else None)

    def iter_cells(self):
        """Yield `(fid, refrs, pgrd, land)` for every cell we own, parsing each file once."""
        by_type = group_records_by_type(parse_export_directory(
            self.export, type_filter=set(cell_spans.CELL_TYPES)))
        refr, pgrd, land = {}, {}, {}
        for r in by_type.get('REFR', []):
            refr.setdefault((r.get('ParentCELL') or '').upper(), []).append(r)
        for table, sig in ((pgrd, 'PGRD'), (land, 'LAND')):
            for r in by_type.get(sig, []):
                table[(r.get('ParentCELL') or '').upper()] = r
        for fid in set(refr) | set(pgrd) | set(land):
            yield fid, refr.get(fid, []), pgrd.get(fid), land.get(fid)

    def pathgrid_fids(self):
        """Our cell FormIDs that have a pathgrid."""
        return set(self.spans.get('PGRD', {}))


def _dir_key(path):
    """A directory path normalized for comparison."""
    return os.path.normcase(os.path.normpath(path))


def index_map(child, master):
    """`{index byte in master's export: index byte in child's}`.

    Each plugin numbers FormIDs by its OWN master list, so one record is
    010C084C in Morrowind_ob.esm and 000C084C in TR_Mainland.esm.  A byte the
    child cannot address (a master it does not declare) is absent.

    See: docs/commentary/tes5_import_navmesh.md#cellview-master-numbering
    """
    slots = {_dir_key(master_dir(child, n)): i
             for i, n in enumerate(masters_from_export_header(child))}
    names = masters_from_export_header(master)
    out = {}
    for i, d in enumerate([master_dir(child, n) for n in names] + [master]):
        if _dir_key(d) in slots:
            out[i] = slots[_dir_key(d)]
    return out


def shift_fid(fid, imap):
    """`fid` moved into the child's numbering by `index_map`, or None."""
    got = imap.get(fid >> 24)
    return None if got is None else (got << 24) | (fid & 0xFFFFFF)


def _rebased_refr(refr, imap):
    """A copy of `refr` whose base NAME uses the child's numbering ('' if unaddressable)."""
    try:
        new = shift_fid(int(refr.get('NAME') or '', 16), imap)
    except ValueError:
        return refr
    return dict(refr, NAME='%08X' % new if new is not None else '')


def _rebased_table(table, imap, out):
    """Merge a master's FormID-keyed table into `out`, keys rebased; `out` wins."""
    for k, v in table.items():
        new = shift_fid(k, imap)
        if new is not None:
            out.setdefault(new, v)


def master_dirs(export):
    """Every master export dir `export` depends on, nearest first.

    Recursive: TR_Mainland -> Morrowind_ob -> Oblivion. A master with no
    export on disk is skipped rather than failing the open.
    """
    out = []
    for name in masters_from_export_header(export):
        d = master_dir(export, name)
        if not os.path.isdir(d) or d in out:
            continue
        out.append(d)
        for deeper in master_dirs(d):
            if deeper not in out:
                out.append(deeper)
    return out


class CellIndex(object):
    """One plugin's index plus its masters', queried as a chain.

    The plugin's own answer wins; a miss falls through to each master in load
    order.  Masters are opened lazily, so a cell the plugin owns outright
    never touches them.

    See: docs/commentary/tes5_import_navmesh.md#cellview-cell-index
    """

    def __init__(self, export):
        """Open `export`, recording (not yet opening) its masters."""
        self._own = _Store(export)
        self._master_dirs = [d for d in master_dirs(export)
                             if os.path.isfile(os.path.join(d, 'CELL.txt'))]
        self._masters = None
        self._maps = [index_map(export, d) for d in self._master_dirs]
        self._shared = None

    def _open_masters(self):
        """`(store, index_map)` per master, opened on first need, nearest first."""
        if self._masters is None:
            self._masters = [_Store(d) for d in self._master_dirs]
        return list(zip(self._masters, self._maps))

    def _merged(self):
        """Base models, door bases and CELL records across the chain.

        Built on FIRST USE, not at open: a caller that only wants one cell's
        geometry never needs it.  Base and door ids are rebased into THIS
        plugin's numbering, the numbering its REFRs name them by.

        See: docs/commentary/tes5_import_navmesh.md#cellview-master-numbering
        """
        if self._shared is None:
            own_base, own_doors, own_cells = self._own.shared()
            base, doors, cells = dict(own_base), dict(own_doors), list(own_cells)
            seen = {(c.get('FormID') or '').upper() for c in cells}
            for store, imap in self._open_masters():
                m_base, m_doors, m_cells = store.shared()
                _rebased_table(m_base, imap, base)
                _rebased_table(m_doors, imap, doors)
                for rec in m_cells:
                    fid = (rec.get('FormID') or '').upper()
                    if fid not in seen:
                        seen.add(fid)
                        cells.append(rec)
            self._shared = (base, doors, cells)
        return self._shared

    @property
    def base_model(self):
        """Base FormID -> model key, this plugin's own winning."""
        return self._merged()[0]

    @property
    def door_fids(self):
        """DOOR base FormIDs across the chain."""
        return self._merged()[1]

    @property
    def cells(self):
        """Every CELL record in the chain, this plugin's own winning."""
        return self._merged()[2]

    def of_cell(self, fid):
        """`(refrs, pgrd, land)` for one cell, ours or a master's (bases rebased)."""
        fid = fid.upper()
        got = self._own.of_cell(fid)
        if got is not None:
            return got
        for store, imap in self._open_masters():
            got = store.of_cell(fid)
            if got is not None:
                refrs, pgrd, land = got
                return [_rebased_refr(r, imap) for r in refrs], pgrd, land
        return [], None, None

    def iter_cells(self):
        """Yield `(fid, refrs, pgrd, land)` across the whole chain, ours first."""
        seen = set()
        for fid, refrs, pgrd, land in self._own.iter_cells():
            seen.add(fid)
            yield fid, refrs, pgrd, land
        for store, imap in self._open_masters():
            for fid, refrs, pgrd, land in store.iter_cells():
                if fid not in seen:
                    seen.add(fid)
                    yield (fid, [_rebased_refr(r, imap) for r in refrs],
                           pgrd, land)

    def pathgrid_fids(self):
        """Cell FormIDs that have a pathgrid, across the chain, from the cell ranges."""
        out = set(self._own.pathgrid_fids())
        for store, _imap in self._open_masters():
            out |= store.pathgrid_fids()
        return out

    def tables(self):
        """Every table, as the monolithic pickle held them.

        See: docs/commentary/tes5_import_navmesh.md#cellview-cell-index
        """
        refr, pgrd, land = {}, {}, {}
        for fid, r, p, ld in self.iter_cells():
            if r:
                refr[fid] = r
            if p is not None:
                pgrd[fid] = p
            if ld is not None:
                land[fid] = ld
        return (self.base_model, refr, pgrd, land, self.door_fids, self.cells)
