"""A plugin's edits of a master's quest stages and dialogue scripts, which live in VMAD fragments, not in fields.

See: docs/commentary/tes5_import_override.md#edited-stages-and-lines
"""

import struct

from ..base.text_reader import get_int
from ..base.writer import RECORD_HEADER_SIZE
from .builder import join_subrecords, split_subrecords
from .formid_shift import VmadWalk


def stage_shape(rec: dict) -> list:
    """Each stage of an exported QUST as (its index, whether each of its logs runs a script)."""
    return [(rec.get(f'Stage[{i}].Index'),
             tuple(bool(rec.get(f'Stage[{i}].Log[{j}].ResultScript', '').strip())
                   for j in range(get_int(rec, f'Stage[{i}].LogCount'))))
            for i in range(get_int(rec, 'StageCount'))]


def with_line_script(record: bytes, vmad: bytes) -> bytes:
    """An INFO `record` whose scripts are `vmad`, a packed subrecord (b'': none)."""
    subs = [(sig, p) for sig, p in split_subrecords(record) if sig != b'VMAD']
    if vmad:
        at = next((i + 1 for i, (sig, _p) in enumerate(subs) if sig == b'EDID'), 0)
        subs.insert(at, (b'VMAD', vmad[6:]))
    return join_subrecords(record[:RECORD_HEADER_SIZE], subs)


def _aliases(subs: list) -> tuple:
    """(the subrecords before a quest's aliases, its next alias id, {alias id: its subrecords})."""
    at = next((i for i, (sig, _p) in enumerate(subs) if sig == b'ANAM'), len(subs))
    blocks, current = {}, None
    for sig, payload in subs[at + 1:]:
        if sig in (b'ALST', b'ALLS'):
            current = blocks.setdefault(struct.unpack('<I', payload)[0], [])
        if current is not None:
            current.append((sig, payload))
    return subs[:at], struct.unpack('<I', subs[at][1])[0] if at < len(subs) else 0, blocks


def _forced_ref(block: list):
    """The reference an alias is forced to, or None."""
    return next((payload for sig, payload in block if sig == b'ALFR'), None)


def _joined_vmad(own: bytes, master: bytes, renumbered: dict) -> bytes:
    """`own`'s scripts and fragments with `master`'s alias scripts, then those of the aliases `renumbered` adds."""
    if not own or not master:
        return own or master
    mine, theirs = VmadWalk(own, True), VmadWalk(master, True)
    added = [struct.pack('<Hh', 0, renumbered[alias]) + own[start + 4:end]
             for alias, start, end in mine.alias_scripts if alias in renumbered]
    kept = [master[start:end] for _alias, start, end in theirs.alias_scripts]
    return own[:mine.aliases_at] + struct.pack('<H', len(kept) + len(added)) + b''.join(kept + added)


def merged_quest(own: bytes, master: bytes) -> bytes:
    """The quest converted from the plugin's record, `own`, keeping the aliases of `master`, its record in the master.

    The master's packages, scenes and lines name its aliases by number, so those stay, an alias only `own` has goes
    after them, and `own`'s objective targets follow.
    """
    head, _next, mine = _aliases(split_subrecords(own))
    master_head, following, theirs = _aliases(split_subrecords(master))
    by_ref = {_forced_ref(block): alias for alias, block in theirs.items() if _forced_ref(block)}
    ids, added = {}, {}
    for alias, block in mine.items():
        ids[alias] = by_ref.get(_forced_ref(block), following)
        if ids[alias] == following:
            added[alias], following = following, following + 1
    vmads = [next((p for sig, p in subs if sig == b'VMAD'), b'') for subs in (head, master_head)]
    vmad = _joined_vmad(*vmads, added)
    out = [(sig, p) for sig, p in head if sig != b'VMAD']
    if vmad:
        out.insert(1, (b'VMAD', vmad))
    out = [(sig, struct.pack('<i', ids.get(struct.unpack_from('<i', p)[0], -1)) + p[4:] if sig == b'QSTA' else p)
           for sig, p in out]
    out.append((b'ANAM', struct.pack('<I', following)))
    out += [sub for block in theirs.values() for sub in block]
    for alias, number in added.items():
        out += [(mine[alias][0][0], struct.pack('<I', number)), *mine[alias][1:]]
    return join_subrecords(own[:RECORD_HEADER_SIZE], out)
