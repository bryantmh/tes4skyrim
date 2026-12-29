"""Keep copies: an actor none of whose packages holds goes on with the one it runs, as the source does.

TES4's PackageList::FindCurrentPackage returns the CURRENT package when no package on the list passes;
Skyrim drops to the default package list instead. Each listed package that can stop holding gets a copy
at the end of the actor's list, holding only while it or its original is the actor's current package,
or the last one an actor that was unloaded ran.
The copies are allocated after every other generated record, so they never move an existing FormID.

See: docs/commentary/tes5_import_package.md#an-actor-keeps-its-package
"""

import copy
import struct

from .actor_wiring import PKID_CREATURE_MASTER, authored_packages, own_copy
from .converter import ANY_TIME_PSDT, T4_TRAVEL, T5_ONCE_PER_DAY, convert_PACK, forces_greet
from .moved_at_end import destinations_of_moved, end_block_packages, packages_ending_in_a_move
from .own_copies import suffixed
from ..base.conditions import build_ctda
from ..base.owned_records import WELL_KNOWN_PROPERTIES, hidden_faction
from ..base.text_reader import get_formid, get_int, get_str
from ..base.writer import pack_formid_subrecord, pack_record, pack_string_subrecord
from ..record_types.common import pack_subrecord
from script_convert.package_done import KEPT_PACKAGES
from script_convert.pipeline import build_vmad_package_fragment

#: Record header size, and the flag of a compressed record.
_HEADER, _COMPRESSED = 24, 0x00040000
#: EditorID suffix of a keep copy, and the FormID site key part.
_SUFFIX = 'Keep'
#: Skyrim condition function GetIsCurrentPackage(ptPackage).
_GET_IS_CURRENT_PACKAGE = 161
#: Skyrim condition functions GetFactionRank(faction) and GetCurrentAIPackage(), 0 for an actor without a package.
_GET_FACTION_RANK, _GET_CURRENT_AI_PACKAGE = 73, 110
#: The faction whose rank names the keep copy an actor runs, and the script that sets it.
_KEPT_FACTION, _KEPT_SCRIPT = 'TES4KeptPackage', 'TES4_KeptPackage'
#: Skyrim condition function GetDistance(ref), the CTDA operator `>`, and the distance at which a traveler is there.
_GET_DISTANCE, _GREATER, _ARRIVED = 1, 0x40, 128.0
#: Subrecords a keep copy drops: the original's gates and its script fragments.
_DROPPED = frozenset({b'CTDA', b'CIS1', b'CIS2', b'VMAD'})
#: Actor record types whose package lists get keep copies.
_ACTORS = ('NPC_', 'CREA')


def can_stop_holding(rec: dict) -> bool:
    """True if the package has conditions or a schedule, so it can stop holding while it runs."""
    return get_int(rec, 'ConditionCount') > 0 or get_int(rec, 'PSDT.Time', -1) != -1


def add_keep_copies(writer, by_type: dict, pack_ctx) -> dict:
    """Write the keep copies and append them to the written actors' package lists; {package: its copy}.

    A force greet is not copied: once its greeting is spoken it has nothing left to go on with. Nor is a
    Travel at whose end a script moves the actor: its copy would walk the actor back.
    See: docs/commentary/tes5_import_package.md#a-travel-that-ends-in-a-move-is-not-kept
    """
    moved, destinations = packages_ending_in_a_move(by_type), destinations_of_moved(by_type)
    listed = {f for sig in _ACTORS for rec in by_type.get(sig, []) for f in authored_packages(rec)}
    keeps, kept, ranks = {}, writer.derive_formid('FACT', _KEPT_FACTION), kept_ranks(by_type)
    for rec in by_type.get('PACK', []):
        fid = get_formid(rec, 'FormID')
        travels = get_int(rec, 'PKDT.Type', -1) == T4_TRAVEL
        walks_back = travels and get_str(rec, 'EditorID').lower() in moved
        if fid in listed and can_stop_holding(rec) and not forces_greet(rec) and not walks_back:
            keeps[fid] = writer.derive_formid('PACK', (rec.get('FormID', ''), _SUFFIX))
            writer.add_record('PACK', keep_record(rec, pack_ctx, keeps[fid], (kept, ranks[fid]),
                                                  destinations.get(fid, 0) if travels else 0))
    if keeps:
        writer.add_record('FACT', hidden_faction(kept, _KEPT_FACTION))
    lists = {get_formid(rec, 'FormID'): [keeps[f] for f in authored_packages(rec) if f in keeps]
             for sig in _ACTORS for rec in by_type.get(sig, [])}
    for sig in _ACTORS:
        writer.patch_records(sig, lambda blob: with_keeps(blob, lists.get(struct.unpack_from('<I', blob, 12)[0])))
    _write_kept_list(writer, by_type, keeps)
    print(f"  Keep copies of listed packages: {len(keeps)}")
    return keeps


def kept_ranks(by_type: dict) -> dict:
    """{listed package: faction rank from 1}: no two packages of one actor share a rank."""
    lists = [authored_packages(rec) for sig in _ACTORS for rec in by_type.get(sig, [])]
    beside = {}
    for listed in lists:
        for fid in listed:
            beside.setdefault(fid, set()).update(listed)
    ranks = {}
    for fid in beside:
        taken = {ranks.get(other) for other in beside[fid]}
        ranks[fid] = next(rank for rank in range(1, 128) if rank not in taken)
    return ranks


def kept_list(writer) -> dict:
    """{EditorID: FormID} of the FormList `add_keep_copies` writes, for script properties to bind."""
    return {KEPT_PACKAGES: writer.derive_formid('FLST', KEPT_PACKAGES)}


def _write_kept_list(writer, by_type: dict, keeps: dict) -> None:
    """Write the list: each kept package a script's end block names, followed by its copy.

    See: docs/commentary/script_convert.md#a-keep-copy-ends-as-its-original
    """
    named = end_block_packages(by_type)
    subs = pack_string_subrecord('EDID', KEPT_PACKAGES)
    for rec in by_type.get('PACK', []):
        fid = get_formid(rec, 'FormID')
        if fid in keeps and get_str(rec, 'EditorID').lower() in named:
            subs += pack_formid_subrecord('LNAM', fid) + pack_formid_subrecord('LNAM', keeps[fid])
    writer.add_record('FLST', pack_record('FLST', WELL_KNOWN_PROPERTIES[KEPT_PACKAGES], 0, subs))


def keep_record(rec: dict, ctx, keep_fid: int, kept: tuple, destination: int = 0) -> bytes:
    """The keep copy of package `rec`, converted unowned; `kept` is its (faction, rank) (`keep_body`)."""
    plan = copy.copy(ctx.plan)
    plan.owner_quest = {}
    unowned = copy.copy(ctx)
    unowned.plan = plan
    record = convert_PACK(rec, unowned)
    flags = struct.unpack_from('<I', record, 8)[0]
    if flags & _COMPRESSED:
        raise ValueError('compressed PACK cannot be copied')
    original = get_formid(rec, 'FormID')
    held_by = [f for f in (original, own_copy(original), keep_fid) if f]
    return pack_record('PACK', keep_fid, flags, keep_body(record[_HEADER:], held_by, kept, destination))


def current_package_gate(pack_fids: list, kept: tuple) -> bytes:
    """CTDA subrecords: one of `pack_fids` runs, or none runs and the actor holds `kept`'s (faction, rank).

    Written as (one runs OR the rank) AND (one runs OR no package), as conditions only AND groups of ORs.
    See: docs/commentary/tes5_import_package.md#a-kept-package-survives-an-unload
    """
    faction, rank = kept
    runs = b''.join(pack_subrecord('CTDA', build_ctda(_GET_IS_CURRENT_PACKAGE, param1=f, is_or=True))
                    for f in pack_fids)
    return (runs + pack_subrecord('CTDA', build_ctda(_GET_FACTION_RANK, param1=faction, comp_value=rank))
            + runs + pack_subrecord('CTDA', build_ctda(_GET_CURRENT_AI_PACKAGE, comp_value=0.0)))


def kept_vmad(kept: tuple) -> bytes:
    """VMAD of a keep copy: it holds its `kept` (faction, rank) for its actor while it runs."""
    return pack_subrecord('VMAD', build_vmad_package_fragment(
        _KEPT_SCRIPT, {'Rank': ('int', kept[1])}, {'Kept': kept[0]},
        on_begin='Fragment_Begin', on_end='Fragment_Left', on_change='Fragment_Left'))


def short_of(destination: int) -> bytes:
    """CTDA subrecord: the actor is not at reference `destination` yet."""
    return pack_subrecord('CTDA', build_ctda(_GET_DISTANCE, param1=destination, comp_value=_ARRIVED,
                                             operator=_GREATER))


def keep_body(data: bytes, held_by: list, kept: tuple, destination: int = 0) -> bytes:
    """`data` as a keep copy: suffixed, any time, no Once Per Day, `kept`'s fragments, gated on `held_by`.

    With a `destination` it also stops holding there.
    See: docs/commentary/tes5_import_package.md#a-moved-traveler-lets-go-on-arrival
    """
    out = b''
    for sig, body in subrecords(data):
        if sig in _DROPPED:
            continue
        if sig == b'EDID':
            body = suffixed(_SUFFIX)(body)
        elif sig == b'PKDT':
            body = struct.pack('<I', struct.unpack_from('<I', body)[0] & ~T5_ONCE_PER_DAY) + body[4:]
        elif sig == b'PSDT':
            body = ANY_TIME_PSDT
        out += struct.pack('<4sH', sig, len(body)) + body
        if sig == b'EDID':
            out += kept_vmad(kept)
        if sig == b'PSDT':
            out += current_package_gate(held_by, kept) + (short_of(destination) if destination else b'')
    return out


def subrecords(data: bytes) -> list:
    """[(signature, body)] of a record body."""
    out, pos = [], 0
    while pos < len(data):
        sig, size = struct.unpack_from('<4sH', data, pos)
        out.append((sig, data[pos + 6:pos + 6 + size]))
        pos += 6 + size
    return out


def with_keeps(blob: bytes, keeps: list) -> bytes:
    """Actor record `blob` with PKID `keeps` after its own packages (before a creature's master package)."""
    if not keeps:
        return blob
    if struct.unpack_from('<I', blob, 8)[0] & _COMPRESSED:
        raise ValueError('compressed actor record cannot take keep copies')
    subs = subrecords(blob[_HEADER:])
    pkids = [i for i, (sig, _) in enumerate(subs) if sig == b'PKID']
    at = next((i for i, (sig, _) in enumerate(subs) if sig == b'AIDT'), len(subs) - 1) + 1
    if pkids:
        last = subs[pkids[-1]][1] == struct.pack('<I', PKID_CREATURE_MASTER)
        at = pkids[-1] + (0 if last else 1)
    added = [(b'PKID', struct.pack('<I', f)) for f in keeps]
    body = b''.join(struct.pack('<4sH', sig, len(b)) + b for sig, b in subs[:at] + added + subs[at:])
    return blob[:4] + struct.pack('<I', len(body)) + blob[8:_HEADER] + body
