"""A master's placements a Morrowind plugin moves, edits or deletes, as overrides of the converted ones.

See: docs/commentary/tes4_export_morrowind.md#edited-master-placements
"""

import os
from typing import NamedTuple

from source_paths import resolve_plugin_path

from .morroblivion_pairs import placements
from .morrowind_ids import remap_form_id, scan_records
from .tes3_reader import read_masters

#: The export files a placement may be in.
_PLACED = ('REFR', 'ACHR', 'ACRE')
#: TES4 record header flags.
DELETED, PERSISTENT = 0x20, 0x400
#: Export lines the scan of a master's placements keeps.
_KEYS = {'FormID', 'NAME', 'ParentCELL', 'RecordFlags', 'PosX', 'PosY', 'PosZ'}


class Placed(NamedTuple):
    """One converted master placement: its height, record type, FormID, cell and header flags."""

    height: float
    signature: str
    form_id: str
    parent: str
    flags: int


def _spot(base: str, pos) -> tuple:
    """The key one object at one place is found under; the height is left out, as Morroblivion shifts some."""
    return base, round(float(pos[0]), 1), round(float(pos[1]), 1)


class MasterPlacements:
    """Finds the converted placement behind a (master file, reference number)."""

    def __init__(self, ctx, source_path: str):
        """Reads the masters only when `source_path` restates one of their placements."""
        self.missing = 0
        self._ctx = ctx
        self._masters = [m.lower() for m in read_masters(source_path)]
        self._converted, self._originals = {}, {}
        own = os.path.basename(source_path).lower()
        if any(key[0] != own for _cell, _ref, key in placements(source_path)):
            self._read_originals(source_path)
            for path, remap in ctx.master_dirs:
                self._read_converted(path, remap)

    def _read_originals(self, source_path: str) -> None:
        """The object and place each master last gave every placement."""
        for master in read_masters(source_path):
            path = resolve_plugin_path(master, os.path.dirname(source_path), self._ctx.export_root)
            if os.path.isfile(path):
                self._originals.update((key, (ref.record_id, ref.pos)) for _cell, ref, key in placements(path)
                                       if not ref.deleted)

    def _read_converted(self, export_dir: str, remap: dict) -> None:
        """File one converted master's placements under their object and place; a later master's restating wins."""
        for signature in _PLACED:
            path = os.path.join(export_dir, f'{signature}.txt')
            for fields in scan_records(path, _KEYS) if os.path.isfile(path) else ():
                if 'PosZ' not in fields:
                    continue
                form_id, base, parent = (remap_form_id(fields.get(k, ''), remap)
                                         for k in ('FormID', 'NAME', 'ParentCELL'))
                placed = Placed(float(fields['PosZ']), signature, form_id, parent, int(fields.get('RecordFlags') or 0))
                spot = _spot(base, (fields['PosX'], fields['PosY']))
                self._converted.setdefault(spot, {})[form_id] = placed

    def take(self, ref):
        """The converted placement `ref` restates, given out once; None for the plugin's own or an unconverted one."""
        owner = ref.ref_num >> 24
        if not 0 < owner <= len(self._masters):
            return None
        original = self._originals.get((self._masters[owner - 1], ref.ref_num & 0xFFFFFF))
        base = original and self._ctx.resolve(original[0])
        found = self._converted.get(_spot(base, original[1])) if base else None
        if not found:
            self.missing += 1
            return None
        best = min(found.values(), key=lambda placed: abs(placed.height - original[1][2]))
        return found.pop(best.form_id)

    def deletions(self, refs) -> list:
        """(signature, FormID, lines) deleting the converted placement of each deleted one among `refs`."""
        taken = [self.take(ref) for ref in refs if ref.deleted]
        return [(placed.signature, placed.form_id,
                 [f'RecordFlags={placed.flags | DELETED}', f'ParentCELL={placed.parent}'])
                for placed in taken if placed]
