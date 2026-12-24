"""TES4HeldPackages: the packages written Continue If PC Near, which a script's `evp` ends.

See: docs/commentary/tes5_import_package.md#an-evp-ends-a-continue-if-pc-near-hold
"""
import struct

from .converter import T4_CONTINUE_IF_PC_NEAR, T5_CONTINUE_IF_PC_NEAR
from ..base.owned_records import WELL_KNOWN_PROPERTIES
from ..base.text_reader import get_int
from ..base.tes5_reader import subrecords
from ..base.writer import pack_formid_subrecord, pack_record, pack_string_subrecord
from script_convert.held_package import HELD_PACKAGES

#: Record header size.
_HEADER = 24


def held_list(writer, by_type: dict, master_index) -> dict:
    """{EditorID: FormID} for scripts to bind: a master's list, or this plugin's when it has such packages itself."""
    own = any(get_int(rec, 'PKDT.Flags') & T4_CONTINUE_IF_PC_NEAR for rec in by_type.get('PACK', []))
    master = _master_list(master_index)
    return {HELD_PACKAGES: writer.derive_formid('FLST', HELD_PACKAGES) if own or not master else master}


def _master_list(master_index) -> int:
    """FormID of a master's list, 0 without one."""
    return master_index.find_by_edid(b'FLST', HELD_PACKAGES) if master_index else 0


def _is_held(record: bytes) -> bool:
    """Whether a written PACK carries the flag."""
    pkdt = next((data for sig, data in subrecords(record[_HEADER:]) if sig == b'PKDT'), b'')
    return len(pkdt) >= 4 and bool(struct.unpack_from('<I', pkdt)[0] & T5_CONTINUE_IF_PC_NEAR)


def write_held_list(writer, master_index) -> None:
    """Write this plugin's list, every copy of a package included, after the members of a master's."""
    fid = WELL_KNOWN_PROPERTIES.get(HELD_PACKAGES)
    master = _master_list(master_index)
    if not fid or fid == master:
        return
    subs = pack_string_subrecord('EDID', HELD_PACKAGES)
    if master:
        subs += b''.join(pack_formid_subrecord('LNAM', struct.unpack('<I', data)[0])
                         for sig, data in subrecords(master_index.record(master)[_HEADER:]) if sig == b'LNAM')
    held = [struct.unpack_from('<I', rec, 12)[0] for rec in writer.records_of('PACK') if _is_held(rec)]
    subs += b''.join(pack_formid_subrecord('LNAM', pack) for pack in held)
    writer.add_record('FLST', pack_record('FLST', fid, 0, subs))
    print(f"  Continue If PC Near packages an evp ends: {len(held)}")
