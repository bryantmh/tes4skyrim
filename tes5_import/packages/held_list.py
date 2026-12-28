"""TES4HeldPackages: the packages that hold their actor in Skyrim and that a script's `evp` ends in the source game.

See: docs/commentary/tes5_import_package.md#an-evp-ends-a-continue-if-pc-near-hold
"""
import struct

from ..base.owned_records import WELL_KNOWN_PROPERTIES
from ..base.text_reader import get_int
from ..base.tes5_reader import subrecords
from ..base.writer import pack_formid_subrecord, pack_record, pack_string_subrecord
from script_convert.held_package import HELD_PACKAGES, HOLDS, MUST_COMPLETE, NEAR_HELD_PACKAGES

#: Record header size.
_HEADER = 24


def held_list(writer, by_type: dict, master_index, fallout: bool = False) -> dict:
    """{EditorID: FormID} for scripts to bind: a master's lists, or this plugin's when it has such packages itself."""
    own = any(get_int(rec, 'PKDT.Flags') & HOLDS for rec in by_type.get('PACK', []))
    names = (HELD_PACKAGES, NEAR_HELD_PACKAGES) if fallout else (HELD_PACKAGES,)
    masters = {name: _master_list(master_index, name) for name in names}
    return {name: writer.derive_formid('FLST', name) if own else masters[name] for name in names if own or masters[name]}


def _master_list(master_index, name: str) -> int:
    """FormID of a master's list `name`, 0 without one."""
    return master_index.find_by_edid(b'FLST', name) if master_index else 0


def _ended_by_evp(record: bytes, name: str, fallout: bool) -> bool:
    """Whether a written PACK belongs on list `name`: a Fallout evp ends Must Complete only, and not one with a duration."""
    data = {sig: value for sig, value in subrecords(record[_HEADER:]) if sig in (b'PKDT', b'PSDT')}
    flags = struct.unpack_from('<I', data.get(b'PKDT', b'').ljust(4, bytes(1)))[0]
    if not fallout:
        return bool(flags & HOLDS)
    timed = any(data.get(b'PSDT', b'')[8:12])
    wanted = HOLDS if name == NEAR_HELD_PACKAGES else MUST_COMPLETE
    return not timed and flags & wanted == wanted


def write_held_list(writer, master_index, fallout: bool = False) -> None:
    """Write this plugin's lists, every copy of a package included, after the members of a master's."""
    for name in (HELD_PACKAGES, NEAR_HELD_PACKAGES) if fallout else (HELD_PACKAGES,):
        _write_list(writer, master_index, name, fallout)


def _write_list(writer, master_index, name: str, fallout: bool) -> None:
    """Write list `name`, unless a master's already serves."""
    fid = WELL_KNOWN_PROPERTIES.get(name)
    master = _master_list(master_index, name)
    if not fid or fid == master:
        return
    subs = pack_string_subrecord('EDID', name)
    if master:
        subs += b''.join(pack_formid_subrecord('LNAM', struct.unpack('<I', data)[0])
                         for sig, data in subrecords(master_index.record(master)[_HEADER:]) if sig == b'LNAM')
    held = [struct.unpack_from('<I', rec, 12)[0] for rec in writer.records_of('PACK') if _ended_by_evp(rec, name, fallout)]
    subs += b''.join(pack_formid_subrecord('LNAM', pack) for pack in held)
    writer.add_record('FLST', pack_record('FLST', fid, 0, subs))
    print(f"  {name}: {len(held)} packages")
