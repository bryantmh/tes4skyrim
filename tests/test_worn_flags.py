"""Clothing in TES4's shield slot is worn as a ring, never as a shield; an ARMO shield is unchanged."""
import struct

from asset_convert.character.skyrim_overrides import SBP_36_RING
from asset_convert.character.wearable_plan import body_part_for_flags
from asset_convert.character.wearable_plan_falloutnv import shield_flags
from asset_convert.character.worn_flags import worn_flags
from tes5_import.record_types.equipment import convert_ARMO, convert_CLOT

MONOCLE = {'Signature': 'CLOT', 'FormID': '00229C93', 'EditorID': 'DorianMonocleGold', 'BMDT.BipedFlags': '8192'}
SHIELD = {**MONOCLE, 'Signature': 'ARMO', 'EditorID': 'IronShield'}


def _bod2(raw: bytes) -> int:
    """The slots of a packed ARMO."""
    at = raw.index(b'BOD2')
    return struct.unpack_from('<I', raw, at + 6)[0]


def test_clothing_leaves_the_shield_slot():
    """Record and mesh agree on the ring slot, and nothing calls the piece a shield."""
    raw = convert_CLOT(MONOCLE)
    assert _bod2(raw) == 1 << (SBP_36_RING - 30) and b'ETYP' not in raw
    flags = worn_flags(MONOCLE)
    assert body_part_for_flags(flags) == SBP_36_RING and not shield_flags(flags)


def test_a_shield_stays_a_shield():
    """An ARMO keeps slot 39 and the shield equip type."""
    raw = convert_ARMO(SHIELD)
    assert _bod2(raw) == 1 << 9 and b'ETYP' in raw and shield_flags(worn_flags(SHIELD))
