"""A parsed record held compactly: one key layout shared by every record with the same keys, plus its values.

See: docs/commentary/performance.md#shared-layout-records
"""
from collections.abc import MutableMapping

#: Signatures parsed into SharedRecord: placed references, a million records in a few hundred layouts.
SHARED_LAYOUT_TYPES = frozenset({'REFR', 'ACHR', 'ACRE'})


class _Layout(dict):
    """{key: value index} for one key order; `keys_order` is that order as a tuple."""
    __slots__ = ('keys_order',)


_LAYOUTS: 'dict[tuple, _Layout]' = {}


def _layout(keys: tuple) -> _Layout:
    """The one _Layout for `keys`, made on first use."""
    layout = _LAYOUTS.get(keys)
    if layout is None:
        layout = _LAYOUTS[keys] = _Layout((k, i) for i, k in enumerate(keys))
        layout.keys_order = keys
    return layout


def _restore(keys: tuple, values: list) -> 'SharedRecord':
    """Unpickle a SharedRecord into this process's layout table."""
    rec = SharedRecord.__new__(SharedRecord)
    rec._index = _layout(keys)
    rec._vals = values
    return rec


class SharedRecord(MutableMapping):
    """A record mapping that reads, iterates, compares and changes like the dict it was made from."""
    __slots__ = ('_index', '_vals')

    def __init__(self, record: dict):
        """Hold `record`'s keys as a shared layout and its values in order."""
        self._index = _layout(tuple(record))
        self._vals = list(record.values())

    def __getitem__(self, key):
        """The value of `key`; KeyError when absent."""
        return self._vals[self._index[key]]

    def get(self, key, default=None):
        """The value of `key`, else `default`."""
        i = self._index.get(key)
        return default if i is None else self._vals[i]

    def __contains__(self, key) -> bool:
        """Whether the record has `key`."""
        return key in self._index

    def __setitem__(self, key, value) -> None:
        """Set `key`; a new key goes last, as in a dict."""
        i = self._index.get(key)
        if i is None:
            self._index = _layout(self._index.keys_order + (key,))
            self._vals.append(value)
        else:
            self._vals[i] = value

    def __delitem__(self, key) -> None:
        """Remove `key`, keeping the other keys' order."""
        i = self._index[key]
        order = self._index.keys_order
        self._index = _layout(order[:i] + order[i + 1:])
        del self._vals[i]

    def __iter__(self):
        """The keys, in insertion order."""
        return iter(self._index.keys_order)

    def __len__(self) -> int:
        """The key count."""
        return len(self._vals)

    def keys(self):
        """The keys, in insertion order."""
        return self._index.keys()

    def copy(self) -> 'SharedRecord':
        """A shallow copy."""
        return _restore(self._index.keys_order, list(self._vals))

    def __reduce__(self):
        """Pickle as (layout keys, values); records of one layout share the keys tuple."""
        return _restore, (self._index.keys_order, self._vals)

    def __repr__(self) -> str:
        """As the dict it stands for."""
        return f'SharedRecord({dict(self.items())!r})'


def matching_values(records, wanted):
    """Yield each record's values, in order, of the fields whose name `wanted` accepts.

    A name is asked about once, and so is a shared layout: a million references take one lookup each.
    """
    names, spots = {}, {}
    for rec in records:
        if isinstance(rec, SharedRecord):
            at = spots.get(id(rec._index))
            if at is None:
                at = spots[id(rec._index)] = [i for i, key in enumerate(rec._index.keys_order) if wanted(key)]
            for i in at:
                yield rec._vals[i]
            continue
        for key, value in rec.items():
            hit = names.get(key)
            if hit is None:
                hit = names[key] = bool(wanted(key))
            if hit:
                yield value
