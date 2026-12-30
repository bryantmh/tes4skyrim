"""Remove plugins from a Skyrim SE save, with everything they left in it.

Writes a new save (and copies its .skse co-save beside it); the original is
never touched. Out go the plugin's name, its change records, global variables
and visited worlds, objects created from its records or in its cells, and its
scripts with their running stacks, queues and timers. An object of another
plugin standing in a removed cell goes back to where its plugin put it.
References to removed forms inside other records become None. The co-save loses
LegacyRuntime's lines about the plugin; SKSE drops the rest by itself when the
game next loads and saves.
See: docs/reference/python_tools.md#save-cleaning

Refuses a save whose player stands in a removed plugin, and any save whose
tables do not end where they should.

Usage:
  python -m tools.esm.save_remove_plugin <save.ess>
      lists the save's plugins and how many forms of each it holds
  python -m tools.esm.save_remove_plugin <save.ess> --plugin Foo.esm --out <new.ess>
      `--plugin` may be repeated
"""

import argparse
import os
import re
import struct
import zlib
from collections import Counter

import lz4.block

from tools.esm.save_formid_scan import formid_array, location_table, read_body
from tools.esm.save_papyrus_block import PapyrusBlock, u32
from tools.esm.save_papyrus_dump import PAPYRUS_TYPE, Cursor

#: Global data types: where the player is, and the global variables.
PLAYER_LOCATION, GLOBAL_VARIABLES = 1, 3
#: Change record types of placed references and actors.
REFERENCE_TYPES = (0, 1)
#: Change flags of a reference whose record opens with the cell it is in.
MOVED_FLAGS = 0x0200000E
#: Offsets of the cell and base RefIDs in a created reference's record.
CELL_AT, BASE_AT = 0, 28
#: How the text record of LegacyRuntime's state opens.
STATE_TEXT = b'MWSTATE\t'
#: Bytes of the file location table, its unused fields included.
LOCATION_BYTES = 100


class Save:
    """A save's tables, with RefIDs resolved through its FormID array."""

    def __init__(self, path):
        """Read the save at `path`; ValueError when a table does not end where it should."""
        with open(path, 'rb') as f:
            self.file = f.read()
        self.body, self.shot = read_body(path)
        if not self.shot:
            raise ValueError('only Skyrim SE saves are supported')
        self.ids = formid_array(self.body, self.shot)
        self.table = [x - self.shot for x in location_table(self.body)[:6]]
        self.counts = location_table(self.body)[6:10]
        c = Cursor(self.body, 5)
        self.full = [c.wstring() for _ in range(c.take('<B'))]
        self.light = [c.wstring() for _ in range(c.take('<H'))]
        self.location = self.body[c.pos:c.pos + LOCATION_BYTES]
        self.globals = [self._globals(i, n) for i, n in ((2, 0), (3, 1), (5, 2))]
        self.changes = self._changes()
        c.pos = self.table[0] + 4 + 4 * len(self.ids)
        self.worlds = [c.take('<I') for _ in range(c.take('<I'))]
        self.tail = self.body[c.pos:]
        if c.pos != self.table[1]:
            raise ValueError('the visited worlds do not end where they should')

    def _globals(self, offset, count):
        """[(type, data)] of the table at location field `offset`, up to the next table."""
        pos = self.table[offset]
        end = min(x for x in self.table if x > pos)
        rows = []
        while pos < end:
            kind, length = struct.unpack_from('<II', self.body, pos)
            rows.append((kind, self.body[pos + 8:pos + 8 + length]))
            pos += 8 + length
        if pos != end or not 0 <= len(rows) - self.counts[count] <= 1:
            raise ValueError('a global data table does not end where it should')
        return rows

    def _changes(self):
        """[(FormID, type, flags, unpacked data, raw record)] of the change records."""
        rows, pos = [], self.table[4]
        for _ in range(self.counts[3]):
            flags, kind = struct.unpack_from('<IB', self.body, pos + 3)
            width = 1 << (kind >> 6)
            at = pos + 9 + 2 * width
            length, unpacked = (int.from_bytes(self.body[a:a + width], 'little')
                                for a in (pos + 9, pos + 9 + width))
            data = self.body[at:at + length]
            rows.append((self.form_at(self.body, pos), kind & 63, flags,
                         zlib.decompress(data) if unpacked else data,
                         self.body[pos:at + length]))
            pos = at + length
        if pos != self.table[5]:
            raise ValueError('the change records do not end where they should')
        return rows

    def form(self, refid):
        """The FormID a RefID names."""
        kind, value = refid >> 22, refid & 0x3FFFFF
        if kind:
            return value if kind == 1 else 0xFF000000 | value
        return self.ids[value - 1] if 0 < value <= len(self.ids) else 0

    def form_at(self, data, at):
        """The FormID the RefID at `at` names."""
        return self.form(int.from_bytes(data[at:at + 3], 'big'))

    def write(self, path, body):
        """Write this save's header and picture with `body` to `path`, which must not exist."""
        packed = lz4.block.compress(body, store_size=False)
        with open(path, 'xb') as f:
            f.write(self.file[:self.shot] + u32(len(body)) + u32(len(packed)) + packed)


class Plan:
    """Which plugins of a save go, and where the others' FormIDs move."""

    def __init__(self, save, names):
        """Plan the removal of the plugins `names`; ValueError when the save has no such plugin."""
        names = {n.lower() for n in names}
        missing = names - {n.lower() for n in save.full + save.light}
        if missing:
            raise ValueError(f'not in this save: {", ".join(sorted(missing))}')
        self.full = [n for n in save.full if n.lower() not in names]
        self.light = [n for n in save.light if n.lower() not in names]
        self.index = {(False, 0xFF): 0xFF}
        for light, old, new in ((False, save.full, self.full), (True, save.light, self.light)):
            self.index.update({(light, old.index(n)): i for i, n in enumerate(new)})

    def moved(self, form):
        """`form` at its plugin's new index; 0 when the plugin goes."""
        index = self.index.get(owner(form))
        if index is None:
            return 0
        if form >> 24 == 0xFE:
            return 0xFE000000 | index << 12 | form & 0xFFF
        return index << 24 | form & 0xFFFFFF

    def is_gone(self, form):
        """Whether `form` belongs to a plugin that goes."""
        return owner(form) not in self.index


def owner(form):
    """The (is light, index) of the plugin a FormID belongs to."""
    if form >> 24 == 0xFE:
        return True, form >> 12 & 0xFFF
    return False, form >> 24


def in_removed(save, change, plan):
    """Whether `change` is a reference in a removed cell, or created from a removed base."""
    form, kind, flags, data, _raw = change
    created = form >> 24 == 0xFF
    if kind not in REFERENCE_TYPES or not (created or flags & MOVED_FLAGS):
        return False
    return any(plan.is_gone(save.form_at(data, at))
               for at in ((CELL_AT, BASE_AT) if created else (CELL_AT,)))


def global_variables(save, data, plan):
    """The global variable table without those of removed plugins."""
    size = data[0] & 3
    width = 1 << size
    count = int.from_bytes(data[:width], 'little') >> 2
    if width + 7 * count != len(data):
        raise ValueError('the global variables do not fill their table')
    rows = [data[i:i + 7] for i in range(width, len(data), 7)]
    left = [r for r in rows if not plan.is_gone(save.form_at(r, 0))]
    return (len(left) << 2 | size).to_bytes(width, 'little') + b''.join(left)


def clean_globals(save, plan, dropped, counts, unlisted):
    """The three global data tables without what the plan removes; fills `counts` and `unlisted`."""
    def cleaned(kind, data):
        """One global data entry's new bytes."""
        if kind == PLAYER_LOCATION and any(plan.is_gone(save.form_at(data, at)) for at in (4, 15)):
            raise ValueError('the player stands in a plugin you want removed')
        if kind == GLOBAL_VARIABLES:
            new = global_variables(save, data, plan)
            counts['global variables'] = (len(data) - len(new)) // 7
            return new
        if kind == PAPYRUS_TYPE:
            block = PapyrusBlock(data)
            counts.update(block.remove(lambda r: plan.is_gone(save.form(r)) or save.form(r) in dropped))
            unlisted.extend(block.unlisted_types())
            return block.build()
        return data

    rows = [[(kind, cleaned(kind, data)) for kind, data in t] for t in save.globals]
    return [b''.join(u32(k) + u32(len(d)) + d for k, d in t) for t in rows]


def clean(save, plan):
    """(new save body, {what: how many went}, script classes named only by a variable)."""
    counts, unlisted = Counter(), []
    left, dropped = [], set()
    for change in save.changes:
        if plan.is_gone(change[0]):
            counts['change records'] += 1
        elif in_removed(save, change, plan):
            counts['objects in its cells or made from its records'] += 1
            dropped |= {change[0]} if change[0] >> 24 == 0xFF else set()
        else:
            left.append(change[4])
    early, late, papyrus = clean_globals(save, plan, dropped, counts, unlisted)
    worlds = [plan.moved(w) for w in save.worlds if not plan.is_gone(w)]
    counts['visited worlds'] = len(save.worlds) - len(worlds)
    ids = [plan.moved(i) for i in save.ids]
    counts['form ids'] = sum(map(plan.is_gone, save.ids))
    lists = [u32(len(x)) + struct.pack(f'<{len(x)}I', *x) for x in (ids, worlds)]
    return assemble(save, plan, len(left),
                    (early, late, b''.join(left), papyrus, b''.join(lists))), counts, unlisted


def clean_cosave(data, names):
    """Co-save `data` without the lines LegacyRuntime keeps about forms of the plugins `names`."""
    ours = re.compile(rb'\t(?:' + b'|'.join(re.escape(n.encode()) for n in names) + rb')\|', re.I)
    out, pos = [data[:20]], 20
    for _ in range(struct.unpack_from('<I', data, 16)[0]):
        mark, chunks = data[pos:pos + 4], []
        count, length = struct.unpack_from('<2I', data, pos + 4)
        at, pos = pos + 12, pos + 12 + length
        for _ in range(count):
            head, size = data[at:at + 8], struct.unpack_from('<I', data, at + 8)[0]
            text = data[at + 12:at + 12 + size]
            at += 12 + size
            if text.startswith(STATE_TEXT):
                text = b'\n'.join(x for x in text.split(b'\n') if not ours.search(x))
            chunks.append(head + u32(len(text)) + text)
        body = b''.join(chunks)
        out.append(mark + u32(count) + u32(len(body)) + body)
    return b''.join(out) + data[pos:]


def assemble(save, plan, changes, parts):
    """A save body from its parts (in file order), with a new location table."""
    def names(plugins):
        """The u16-length names of `plugins`."""
        packed = [n.encode('utf-8') for n in plugins]
        return b''.join(struct.pack('<H', len(n)) + n for n in packed)
    info = (bytes([len(plan.full)]) + names(plan.full)
            + struct.pack('<H', len(plan.light)) + names(plan.light))
    head = save.body[:1] + u32(len(info)) + info
    at, starts = save.shot + len(head) + LOCATION_BYTES, []
    for part in parts:
        starts.append(at)
        at += len(part)
    early, late, records, papyrus, ids = starts
    location = struct.pack('<10I', ids, at, early, late, records, papyrus,
                           *save.counts[:3], changes)
    return b''.join((head, location, save.location[len(location):], *parts, save.tail))


def show(save):
    """Print the save's plugins and how many forms of each it holds."""
    held = Counter(map(owner, save.ids))
    for light, plugins in ((False, save.full), (True, save.light)):
        for i, name in enumerate(plugins):
            print(f'{"FE" if light else "  "}{i:03X} {held[light, i]:7,}  {name}')


def main():
    """Command-line entry point."""
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('save', help='.ess file')
    ap.add_argument('--plugin', action='append', default=[], help='plugin to remove, by file name')
    ap.add_argument('--out', help='the new .ess; must not exist yet')
    args = ap.parse_args()
    save = Save(args.save)
    if not args.plugin:
        show(save)
        return
    if not args.out:
        ap.error('--plugin needs --out')
    body, counts, unlisted = clean(save, Plan(save, args.plugin))
    save.write(args.out, body)
    cosave = os.path.splitext(args.save)[0] + '.skse'
    if os.path.exists(cosave):
        with open(cosave, 'rb') as f:
            cleaned = clean_cosave(f.read(), args.plugin)
        with open(os.path.splitext(args.out)[0] + '.skse', 'wb') as f:
            f.write(cleaned)
    for what, count in counts.items():
        if count:
            print(f'{count:8,}  {what}')
    if unlisted:
        print('Installed mods must still supply these script classes, or the game refuses the save: '
              + ', '.join(unlisted))
    print(f'wrote {args.out}')


if __name__ == '__main__':
    main()
