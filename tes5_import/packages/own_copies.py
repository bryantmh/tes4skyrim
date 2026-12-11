"""Own-list copies of quest-owned packages, so the engine's load-time placement sees the authored list.

At load both engines start each off-screen actor where the first package on its OWN list that holds would put
it (measured in real Fallout 3 and in Skyrim). A quest-owned package
reaches its actor only through a quest alias and may never sit on an NPC's list (`is_quest_package`), so
Skyrim chose from the rest: Red started at her Big Town meal instead of her Germantown cell. Each
quest-owned package an actor lists gets an unowned copy in the same place on that list. The alias stack
outranks the actor's list, and the copy holds exactly when its original does, so in play the original runs.

See: docs/commentary/tes5_import_package.md#own-list-copies
"""

import copy
import struct

from .actor_wiring import authored_packages, own_copy, set_own_copies, set_quest_packages
from .converter import T5_ONCE_PER_DAY, convert_PACK, forces_greet
from ..base.text_reader import get_formid, get_int
from ..base.writer import pack_record

#: Record header size, and the flag of a compressed record.
_HEADER, _COMPRESSED = 24, 0x00040000
#: EditorID suffix of a copy.
_SUFFIX = 'OwnList'
#: PKDT.Types the source sets an actor at when picked at load (Find Follow Eat Sleep Wander Travel).
_PLACED_TYPES = frozenset({0, 1, 3, 4, 5, 6})
#: A hold copy's source fields: Travel to the editor location, radius 0 (as DefaultStayAtEditorLocation).
_HOLD = {'PKDT.Type': '6', 'PLDT.Type': '3', 'PLDT.Location': '00000000', 'PLDT.Radius': '0'}


def plan_own_copies(by_type: dict, writer, quest_packages) -> int:
    """Register the quest packages, then mint a copy FormID for each one an actor lists; the count.

    A force greet is not copied: its Topic is filled in after conversion, by the original's FormID.
    """
    owned = set(quest_packages)
    set_quest_packages(owned)
    listed = {f for sig in ('NPC_', 'CREA') for rec in by_type.get(sig, []) for f in authored_packages(rec)}
    copies = {}
    for rec in by_type.get('PACK', []):
        fid = get_formid(rec, 'FormID')
        if fid in owned and fid in listed and not forces_greet(rec):
            copies[fid] = writer.derive_formid('PACK', (rec.get('FormID', ''), _SUFFIX))
    set_own_copies(copies)
    print(f"  Own-list copies of quest packages: {len(copies)}")
    return len(copies)


def own_copy_records(rec: dict, ctx) -> list:
    """[the own-list copy of package `rec`], or [] when it has none."""
    copy_fid = own_copy(get_formid(rec, 'FormID'))
    return [convert_own_copy(rec, ctx, copy_fid)] if copy_fid else []


def convert_own_copy(rec: dict, ctx, copy_fid: int) -> bytes:
    """The unowned copy of quest package `rec`: no QNAM, direct references instead of aliases.

    Built by the one PACK converter with the package's quest ownership hidden, then given its own
    FormID and EditorID. The original drops Once Per Day for being quest-gated; so does its copy.
    A type the source does not place at load becomes a hold at the editor location, same conditions.
    """
    plan = copy.copy(ctx.plan)
    plan.owner_quest = {}
    unowned = copy.copy(ctx)
    unowned.plan = plan
    record = convert_PACK(load_time_form(rec), unowned)
    flags = struct.unpack_from('<I', record, 8)[0]
    if flags & _COMPRESSED:
        raise ValueError('compressed PACK cannot be copied')
    return pack_record('PACK', copy_fid, flags, rewrite_copy(record[_HEADER:]))


def load_time_form(rec: dict) -> dict:
    """`rec` when the source places an actor at its location at load, else its hold at the editor location."""
    if get_int(rec, 'PKDT.Type', -1) in _PLACED_TYPES:
        return rec
    held = {k: v for k, v in rec.items() if not k.startswith('PTDT.')}
    held.update(_HOLD)
    return held


def rewrite_subrecords(data: bytes, edits: dict) -> bytes:
    """`data`'s subrecords, each body passed through `edits[signature]` when one is given."""
    out, pos = b'', 0
    while pos < len(data):
        sig, size = struct.unpack_from('<4sH', data, pos)
        body = data[pos + 6:pos + 6 + size]
        if sig in edits:
            body = edits[sig](body)
        out += struct.pack('<4sH', sig, len(body)) + body
        pos += 6 + size
    return out


def suffixed(suffix: str):
    """An EDID edit for `rewrite_subrecords`: the EditorID with `suffix` appended."""
    return lambda body: body.rstrip(b'\0') + suffix.encode('ascii') + b'\0'


def rewrite_copy(data: bytes) -> bytes:
    """`data`'s subrecords with the EditorID suffixed and Once Per Day cleared."""
    return rewrite_subrecords(data, {
        b'EDID': suffixed(_SUFFIX),
        b'PKDT': lambda body: struct.pack('<I', struct.unpack_from('<I', body)[0] & ~T5_ONCE_PER_DAY) + body[4:]})
