"""Leveled lists that give one hand of the gauntlets a patch splits, for what makes a single item from a list.

A placed reference takes one item from its list and nothing from a list inside it that gives several, so the list giving
both hands leaves its spot empty.

See: docs/commentary/asset_convert_armor.md#split-leveled-references
"""

import struct

from tes5_import.base.writer import pack_subrecord
from tools.creature.patch_records import merged_id, zstring

#: Byte offset of the item in a list's entry.
_ITEM_AT = 4


def _entries(src) -> list:
    """The merged FormIDs a leveled list's entries name."""
    return [merged_id(struct.unpack_from('<I', sub.data, _ITEM_AT)[0], src.to_merged)
            for sub in src.rec.subrecords if sub.type == 'LVLO']


def leaves(lists: dict, fid: int, seen=()) -> set:
    """Every item the leveled list `fid` can give, through the lists inside it; `lists`: merged FormID -> Source."""
    if fid not in lists:
        return {fid}
    return set().union(*(leaves(lists, entry, (*seen, fid)) for entry in _entries(lists[fid]) if entry not in seen))


class HandLists:
    """One-handed copies of leveled lists, written into a patch on first use."""

    def __init__(self, patch, lists: dict, left: dict, new_id):
        """`left`: split item -> its left hand; `new_id(kind, merged FormID)`: the patch's own id for a new record."""
        self.patch, self.lists, self.left, self.new_id = patch, lists, left, new_id
        self.made = {}

    def of(self, fid: int, right: bool) -> int:
        """The copy of list `fid` giving one hand of each pair, as an id in any record's space of the patch."""
        if (fid, right) not in self.made:
            side = 'Right' if right else 'Left'
            self.made[fid, right] = self.new_id(f'{side.lower()} list', fid)
            self._write(fid, self.made[fid, right], right, side)
        return self.made[fid, right]

    def in_place(self, fid: int) -> None:
        """Make list `fid` itself give the right hand of each pair."""
        self._write(fid, self.lists[fid].rec.form_id, True, '')

    def _write(self, fid: int, form_id: int, right: bool, side: str) -> None:
        """Queue list `fid` as record `form_id`, giving one hand of each pair."""
        src = self.lists[fid]
        self.patch.emit(src, form_id, b''.join(pack_subrecord(sub.type, self._data(src, sub, right, side)) for sub in src.rec.subrecords))

    def _data(self, src, sub, right: bool, side: str) -> bytes:
        """One subrecord: a copy's own name (`side` '' keeps it), and each entry's hand."""
        if sub.type == 'EDID' and side:
            return f'TES4{zstring(sub.data)}{side}'.encode('cp1252') + b'\0'
        if sub.type != 'LVLO':
            return sub.data
        item = merged_id(struct.unpack_from('<I', sub.data, _ITEM_AT)[0], src.to_merged)
        if item in self.lists and leaves(self.lists, item) & self.left.keys():
            hand = self.of(item, right)
        else:
            hand = None if right else self.left.get(item)
        return sub.data[:_ITEM_AT] + struct.pack('<I', hand) + sub.data[_ITEM_AT + 4:] if hand else sub.data
