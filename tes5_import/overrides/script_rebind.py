"""The properties a plugin's edit of a master's script adds, bound on the master's records that run it.

See: docs/commentary/tes5_import_override.md#an-edited-scripts-new-properties
"""

import struct

from script_convert.pipeline import object_property

from ..base.writer import RECORD_HEADER_SIZE
from .builder import join_subrecords, split_subrecords
from .formid_shift import VmadWalk

#: Top groups whose records nest; the pass that writes a group's overrides adds the bound ones.
_NESTED_TOPS = {b'CELL', b'WRLD', b'DIAL'}


def _own_base(record: bytes, subs: list) -> int:
    """The base form of a packed record: a placed reference's NAME, else the record itself."""
    if record[:4] in (b'REFR', b'ACHR'):
        return struct.unpack('<I', next(p for s, p in subs if s == b'NAME'))[0]
    return struct.unpack_from('<I', record, 12)[0]


def _bound_vmad(vmad: bytes, quest: bool, props: dict, base: int) -> bytes:
    """`vmad` with each script's missing `props` ({lowercase script: {name: FormID}}) appended to its entry."""
    for name, count_at, held, end in reversed(VmadWalk(vmad, quest).scripts):
        new = [(p, fid or base) for p, fid in props.get(name.lower(), {}).items() if p.lower() not in held]
        if new:
            count = struct.unpack_from('<H', vmad, count_at)[0] + len(new)
            vmad = (vmad[:count_at] + struct.pack('<H', count) + vmad[count_at + 2:end]
                    + b''.join(object_property(p, fid) for p, fid in new) + vmad[end:])
    return vmad


class ScriptRebind:
    """The masters' records that run a script this plugin edits, with its new properties bound."""

    def __init__(self, master_index, props: dict):
        """Find and bind them; `props` is {script name: {property: FormID}}, 0 standing for the record's own base."""
        self.index = master_index
        self.props = {name.lower(): p for name, p in props.items() if p}
        found = ((fid, self.bound(master_index.record(fid))) for fid in master_index.script_holders(set(self.props)))
        self.records = {fid: record for fid, record in found if record}
        master_index.rebound = self.records

    def bound(self, record: bytes) -> bytes:
        """`record` with the missing properties bound, or b'' when it misses none."""
        subs = split_subrecords(record)
        done = [(sig, _bound_vmad(p, record[:4] == b'QUST', self.props, _own_base(record, subs))
                 if sig == b'VMAD' else p) for sig, p in subs]
        return join_subrecords(record[:RECORD_HEADER_SIZE], done) if done != subs else b''

    def nested(self, sigs: tuple, written: set) -> list:
        """[(FormID, record, GRUP path)] of the bound records in the groups of `sigs` that `written` lacks."""
        paths = ((fid, self.index.group_path(fid)) for fid in self.records if fid not in written)
        return [(fid, self.records[fid], path) for fid, path in paths
                if path[0][1] in _NESTED_TOPS and path[0][1].decode('ascii') in sigs]

    def add_top_records(self, writer) -> int:
        """Bind the records outside those groups: in the override `writer` already holds, else as a new one."""
        left = {fid: rec for fid, rec in self.records.items() if self.index.group_path(fid)[0][1] not in _NESTED_TOPS}

        def bind(blob: bytes) -> bytes:
            """An override already written, with the properties it still misses."""
            return self.bound(blob) or blob if left.pop(struct.unpack_from('<I', blob, 12)[0], None) else blob

        for sig in sorted({rec[:4].decode('ascii') for rec in left.values()}):
            writer.patch_records(sig, bind)
        for _fid, rec in sorted(left.items()):
            writer.add_record(rec[:4].decode('ascii'), rec)
        return len(left)


def bind_new_properties(ctx, props: dict) -> None:
    """Bind on `ctx`'s master records what `props` ({edited script: {property: FormID}}) adds to them."""
    ctx.rebind = ScriptRebind(ctx.master_index, props)
    print(f"  Edited master scripts: {len(props)}; {len(ctx.rebind.records)} master records get their new properties")
