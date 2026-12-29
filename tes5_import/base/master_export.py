"""
The masters' export records, indexed by signature ONCE per run.

`load_master_export` returns a `MasterExport`; every phase that wants the
masters' records of some types asks `records_of` instead of walking the whole
export again.
"""

import heapq
from array import array

from .text_reader import raw_fid


class MasterExport(dict):
    """`load_master_export`'s records by re-keyed FormID; `of` answers by signature
    from one index of positions, keys and references to the records.

    See: docs/commentary/performance.md#master-signature-index
    """

    def __init__(self, *args):
        """A dict of the records; the signature index is built on first use."""
        super().__init__(*args)
        self._by_sig = None
        #: {index byte in a master's own FormIDs: this plugin's}, per master.
        self.remaps = []
        self._tops = {}

    def of(self, sigs) -> list:
        """`(key, record)` of every signature in `sigs`, in the export's own order."""
        if self._by_sig is None:
            self._by_sig = {}
            for pos, (key, rec) in enumerate(self.items()):
                positions, keys, records = self._by_sig.setdefault(rec.get('Signature'), (array('I'), [], []))
                positions.append(pos)
                keys.append(key)
                records.append(rec)
        groups = [self._by_sig[sig] for sig in set(sigs) if sig in self._by_sig]
        if len(groups) == 1:
            return list(zip(*groups[0][1:]))
        merged = heapq.merge(*(zip(*group) for group in groups))
        return [(key, rec) for _pos, key, rec in merged]


    def linked(self, key: str, rec: dict, field: str) -> tuple:
        """The FormIDs, as this plugin numbers them, that `field` of the masters' record `rec` may name.

        One, unless masters that number their own masters differently both have a record `key`.
        """
        link = raw_fid(rec, field)
        index = int(key[:2], 16), raw_fid(rec, 'FormID') >> 24, link >> 24
        if index not in self._tops:
            here, own, top = index
            found = {remap[top] for remap in self.remaps if remap.get(own) == here and top in remap}
            self._tops[index] = tuple(sorted(found)) if self.remaps else (top,)
        return tuple(top << 24 | link & 0xFFFFFF for top in self._tops[index])


def indexed(master_export) -> MasterExport:
    """`master_export` (a `MasterExport`, a plain dict, or None) as a `MasterExport`."""
    return master_export if isinstance(master_export, MasterExport) else MasterExport(master_export or {})


def records_of(master_export, *sigs) -> list:
    """`(key, record)` of `sigs` in `master_export` (a `MasterExport`, a plain dict, or None)."""
    return indexed(master_export).of(sigs) if master_export else []


def with_masters(by_type: dict, master_export, sig: str) -> dict:
    """{FormID: record} of the masters' `sig` records and the plugin's own, which win."""
    return {**{key: {**rec, 'FormID': key} for key, rec in records_of(master_export, sig)},
            **{rec['FormID']: rec for rec in by_type.get(sig, ())}}


def values_of(master_export, *sigs) -> list:
    """The records of `sigs` in `master_export`, as `records_of` orders them."""
    return [rec for _key, rec in records_of(master_export, *sigs)]
