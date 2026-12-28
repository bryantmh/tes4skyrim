"""Source views in one file that every worker process maps, so a pool holds one copy of the index between them.

A view's three mappings ({key: a path str or an archive `Member`}) are each stored
as arrays: the UTF-8 keys end to end, where each ends, their sorted order, and per
entry a box, an offset and a size. A box is what the entries of one archive share;
box 0 is a string kept in the file itself. A lookup is a binary search in the map.
Entries keep the order they were stored in.

See: docs/commentary/performance.md#shared-source-index
"""

import mmap
import pickle
import struct
from array import array
from bisect import bisect_left
from collections.abc import Mapping

from asset_convert.sources.output_files import Member

#: The footer: where the pickled table of views starts.
_FOOTER = struct.Struct('<Q')

#: (name, array type) of a stored mapping's sections, in file order.
_SECTIONS = (('text', 'B'), ('ends', 'I'), ('order', 'I'), ('boxes', 'I'), ('offsets', 'Q'), ('sizes', 'Q'))


# ---------------------------------------------------------------------------
# Writing
# ---------------------------------------------------------------------------

def _encoded(text: str) -> bytes:
    """`text` as the file stores it."""
    return text.encode('utf-8', 'surrogatepass')


def _sections(mapping) -> tuple:
    """(boxes, {section name: its bytes or array}) of one {key: str or Member} mapping."""
    keys, text, strings = [_encoded(k) for k in mapping], bytearray(), bytearray()
    ends, boxes, offsets, sizes, seen = array('I'), array('I'), array('Q'), array('Q'), {}
    for key in keys:
        text += key
        ends.append(len(text))
    for value in mapping.values():
        if isinstance(value, Member):
            shared = (value.bsa, value.compressed, value.embedded, value.version)
            boxes.append(seen.setdefault(shared, len(seen) + 1))
            offsets.append(value.offset)
            sizes.append(value.size)
            continue
        stored = _encoded(value)
        boxes.append(0)
        offsets.append(len(text) + len(strings))
        sizes.append(len(stored))
        strings += stored
    order = array('I', sorted(range(len(keys)), key=keys.__getitem__))
    parts = (text + strings, ends, order, boxes, offsets, sizes)
    return [None, *seen], dict(zip((name for name, _kind in _SECTIONS), parts))


def _write_mapping(fh, mapping) -> tuple:
    """Write one mapping; (boxes, [(start, end) of each section])."""
    boxes, parts = _sections(mapping)
    spans = []
    for name, _kind in _SECTIONS:
        fh.write(b'\0' * (-fh.tell() % 8))
        start = fh.tell()
        fh.write(memoryview(parts[name]).cast('B') if parts[name] else b'')
        spans.append((start, fh.tell()))
    return boxes, spans


def write(path, views: dict) -> None:
    """Store `views`, {cache key: SourceView}, with every master they reach, in the file at `path`."""
    rows, index = [], {}
    with open(path, 'wb') as fh:
        def store(view) -> int:
            """The row of `view`, stored after its masters."""
            if id(view) not in index:
                masters = [store(m) for m in view.masters]
                index[id(view)] = len(rows)
                rows.append((view.plugin, masters, [_write_mapping(fh, m) for m in (view.own, view.names, view.replaced)]))
            return index[id(view)]

        keys = {key: store(view) for key, view in views.items()}
        table = fh.tell()
        pickle.dump((keys, rows), fh, protocol=pickle.HIGHEST_PROTOCOL)
        fh.write(_FOOTER.pack(table))


# ---------------------------------------------------------------------------
# Reading
# ---------------------------------------------------------------------------

class SharedMapping(Mapping):
    """One stored {key: str or Member} mapping, read from the mapped file."""

    def __init__(self, view: memoryview, boxes: list, spans: list):
        """Over the mapped file `view`, at the `boxes` and `spans` that `_write_mapping` gave."""
        self.boxes = boxes
        parts = [view[a:b].cast(kind) if b > a else array(kind) for (a, b), (_name, kind) in zip(spans, _SECTIONS)]
        self.text, self.ends, self.order, self.box, self.offsets, self.sizes = parts

    def __len__(self) -> int:
        """How many entries are stored."""
        return len(self.ends)

    def _key(self, i: int) -> bytes:
        """The stored bytes of entry `i`'s key."""
        return bytes(self.text[self.ends[i - 1] if i else 0:self.ends[i]])

    def __iter__(self):
        """Each key, in stored order."""
        return (str(self._key(i), 'utf-8', 'surrogatepass') for i in range(len(self)))

    def _rank(self, key: bytes) -> int:
        """How many stored keys sort before `key`."""
        low, high = 0, len(self)
        while low < high:
            middle = (low + high) // 2
            if self._key(self.order[middle]) < key:
                low = middle + 1
            else:
                high = middle
        return low

    def __getitem__(self, key: str):
        """The path or Member stored for `key`; KeyError when absent."""
        wanted = _encoded(key)
        rank = self._rank(wanted)
        if rank == len(self) or self._key(self.order[rank]) != wanted:
            raise KeyError(key)
        i = self.order[rank]
        offset, size, box = self.offsets[i], self.sizes[i], self.box[i]
        if not box:
            return str(bytes(self.text[offset:offset + size]), 'utf-8', 'surrogatepass')
        bsa, compressed, embedded, version = self.boxes[box]
        return Member(bsa, offset, size, compressed, embedded, version)

    def under(self, lead: str) -> list:
        """The keys starting with `lead`, in stored order."""
        start = _encoded(lead)
        if not start:
            return list(self)
        first, last = self._rank(start), self._rank(start + b'\xff')
        return [str(self._key(i), 'utf-8', 'surrogatepass') for i in sorted(self.order[first:last])]


def read(path, make_view) -> dict:
    """{cache key: view} stored at `path`, each made by `make_view(plugin, own, masters, names, replaced)`."""
    with open(path, 'rb') as fh:
        view = memoryview(mmap.mmap(fh.fileno(), 0, access=mmap.ACCESS_READ))
    keys, rows = pickle.loads(view[_FOOTER.unpack(view[-_FOOTER.size:])[0]:])
    views = []
    for plugin, masters, stored in rows:
        own, names, replaced = (SharedMapping(view, *mapping) for mapping in stored)
        views.append(make_view(plugin, own, [views[m] for m in masters], names, replaced))
    return {key: views[row] for key, row in keys.items()}


class ListedDict(dict):
    """A {key: source} dict that lists a folder from its sorted keys, sorted at the first listing.

    See: docs/commentary/performance.md#listing-a-source-folder
    """

    _listing = ((), ())

    def under(self, lead: str) -> list:
        """The keys starting with `lead`, in the dict's order."""
        if not lead:
            return list(self)
        keys, order = self._listing
        if len(keys) != len(self):
            keys = list(self)
            order = sorted(range(len(keys)), key=keys.__getitem__)
            self._listing = keys, order
        found, at = [], bisect_left(order, lead, key=keys.__getitem__)
        while at < len(order) and keys[order[at]].startswith(lead):
            found.append(order[at])
            at += 1
        return [keys[i] for i in sorted(found)]


def keys_under(mapping, lead: str) -> list:
    """The keys of `mapping`, any mapping, starting with `lead`, in its order; a view's own files list fastest."""
    return (mapping if hasattr(mapping, 'under') else ListedDict(mapping)).under(lead)
