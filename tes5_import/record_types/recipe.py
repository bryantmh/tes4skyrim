"""Recipes an export states in Skyrim's own terms, as COBJ records: Redguard's armor at Skyrim's benches.

See: docs/commentary/tes4_export_redguard.md#armor
"""

import struct

from ..base.writer import pack_formid_subrecord, pack_record, pack_string_subrecord, pack_subrecord
from .common import get_formid, get_int, get_str

#: Skyrim's HasPerk and EPTemperingItemIsEnchanted, its Arcane Blacksmith perk, and the operator "not equal, or".
_HAS_PERK, _IS_ENCHANTED, _ARCANE_BLACKSMITH, _NOT_OR = 448, 659, 0x0005218E, 0x21


def _condition(function: int, form: int = 0, value: float = 1.0, operator: int = 0) -> bytes:
    """One CTDA on whoever crafts."""
    return pack_subrecord('CTDA', struct.pack('<B3xfH2xIIIIi', operator, value, function, form, 0, 0, 0, -1))


def convert_COBJ(rec: dict) -> bytes:
    """`Item[]` made into `Created` at the bench keyword `Bench`: with the perk `Perk`, or improving it (`Tempers`)."""
    count = get_int(rec, 'ItemCount')
    subs = pack_string_subrecord('EDID', get_str(rec, 'EditorID')) + pack_subrecord('COCT', struct.pack('<I', count))
    subs += b''.join(pack_subrecord('CNTO', struct.pack('<Ii', get_formid(rec, f'Item[{i}].FormID'),
                                                        get_int(rec, f'Item[{i}].Count'))) for i in range(count))
    if get_int(rec, 'Tempers'):
        subs += _condition(_IS_ENCHANTED, operator=_NOT_OR) + _condition(_HAS_PERK, _ARCANE_BLACKSMITH)
    if get_formid(rec, 'Perk'):
        subs += _condition(_HAS_PERK, get_formid(rec, 'Perk'))
    subs += pack_formid_subrecord('CNAM', get_formid(rec, 'Created')) + pack_formid_subrecord('BNAM', get_formid(rec, 'Bench'))
    return pack_record('COBJ', get_formid(rec, 'FormID'), 0, subs + pack_subrecord('NAM1', struct.pack('<H', 1)))
