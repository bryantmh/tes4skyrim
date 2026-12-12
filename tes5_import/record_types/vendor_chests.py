"""A merchant chest (VENC) for each vendor faction written without one.

BarterMenu's ItemSelect puts a sold item, and the gold of a purchase, into the
resolved vendor faction's VENC; with none, a sale pays nothing and the item is
lost. Update.esm mends vanilla's hunters the same way: one empty respawning
chest, placed persistent. The merchant still pays from its own carried gold.

See: docs/commentary/tes5_import_actors.md#vendor-chest
"""

import struct

from .common import get_formid, pack_record, pack_string_subrecord, pack_subrecord

#: EditorID of the one empty chest base every minted chest places.
_CHEST_EDID = 'TES4MerchantChest'

#: Update.esm's WEMerchantHunterChest: Chest01, OBND, DATA flag 0x02 Respawns, weight 0.
_CHEST_MODEL = 'Clutter\\Containers\\Chest01\\Chest01.nif'
_CHEST_OBND = struct.pack('<6h', -48, -25, 0, 48, 24, 48)
_CHEST_DATA = struct.pack('<Bf', 0x02, 0.0)

#: TES4 Persistent record flag.
_PERSISTENT = 0x400

#: Units below the merchant's placement the chest sits, out of sight under the floor.
_BELOW = 2000.0

#: The chest REFRs planned this run, held back from the navmesh pass (flush_vendor_chests).
_PENDING: list = []

#: FormIDs of the chest bases written this run (at most one).
_WRITTEN: set = set()


def own_placements(by_type: dict, own_index: int) -> dict:
    """{remapped actor FormID: its first own ACHR/ACRE placement}."""
    out = {}
    for sig in ('ACHR', 'ACRE'):
        for ref in by_type.get(sig, []):
            if int(ref['FormID'], 16) >> 24 == own_index:
                out.setdefault(get_formid(ref, 'NAME'), ref)
    return out


def _chest_base(writer) -> int:
    """The empty chest CONT, written on first use; its FormID."""
    fid = writer.derive_formid('VENDOR_CHEST_CONT', _CHEST_EDID)
    if fid not in _WRITTEN:
        _WRITTEN.add(fid)
        subs = pack_string_subrecord('EDID', _CHEST_EDID)
        subs += pack_subrecord('OBND', _CHEST_OBND)
        subs += pack_string_subrecord('MODL', _CHEST_MODEL)
        subs += pack_subrecord('DATA', _CHEST_DATA)
        writer.add_record('CONT', pack_record('CONT', fid, 0, subs))
    return fid


def mint_chest(writer, faction_edid: str, placement: dict, own_index: int) -> int:
    """Plan a persistent chest under `placement` for the faction `faction_edid`; its FormID."""
    fid = writer.derive_formid('VENDOR_CHEST', faction_edid)
    _PENDING.append({
        'Signature': 'REFR', 'FormID': '%08X' % ((own_index << 24) | (fid & 0xFFFFFF)),
        'NAME': '00000000', 'NAME.Final': '%08X' % _chest_base(writer),
        'RecordFlags': str(_PERSISTENT), 'ParentCELL': placement.get('ParentCELL', ''),
        'PosX': placement.get('PosX') or '0', 'PosY': placement.get('PosY') or '0',
        'PosZ': str(float(placement.get('PosZ') or 0) - _BELOW),
        'RotX': '0', 'RotY': '0', 'RotZ': '0'})
    return fid


def reset_vendor_chests() -> None:
    """Forget the chests planned, and the base written, by an earlier run."""
    _PENDING.clear()
    _WRITTEN.clear()


def flush_vendor_chests(by_type: dict) -> int:
    """Append the planned chests to the REFRs the cell builder places; how many."""
    by_type.setdefault('REFR', []).extend(_PENDING)
    count = len(_PENDING)
    _PENDING.clear()
    return count
