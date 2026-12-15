"""FormIDs minted from authored keys, for sources that have none (Morrowind, Redguard, the patch).

Hashed, never counted, so allocation order is irrelevant and adding records
never moves existing ids. See: docs/commentary/tes4_export_morrowind.md#masters
"""

import hashlib

#: Derived ids live above Morroblivion's blocks so the two never collide.
DERIVED_BASE = 0x00200000
DERIVED_SPAN = 0x00D00000
#: Rehash attempts before a derived id is declared impossible.
MAX_REHASH = 64


def hashed_formid(payload: str, own_index: int) -> str:
    """The FormID `payload` hashes to in the plugin whose load-order byte is `own_index`."""
    offset = int.from_bytes(hashlib.md5(payload.encode('utf-8')).digest()[:4], 'little')
    return '%08X' % ((own_index << 24) | (DERIVED_BASE + offset % DERIVED_SPAN))


def derive_unique(key: str, own_index: int, taken: set, derived: dict) -> str:
    """A FormID for `key` (case-insensitive) not in `taken`; rehashed with a salt on a clash.

    `derived` remembers keys already minted; both sets are updated. An id
    depends only on its own key and the keys that hashed before it.
    """
    key = key.lower()
    found = derived.get(key)
    if found is not None:
        return found
    for salt in range(MAX_REHASH):
        candidate = hashed_formid(key if salt == 0 else '%s\x00%d' % (key, salt), own_index)
        if candidate not in taken:
            taken.add(candidate)
            derived[key] = candidate
            return candidate
    raise RuntimeError('no free derived FormID for %r' % key)
