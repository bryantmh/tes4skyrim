"""The blank SPELs of LegacyRuntime.esp that LegacyRuntime writes a player's own spells into.

See: docs/commentary/tes_runtime_spellmaking.md#blank-spells
"""

import struct

from tes5_import.base.writer import pack_formid_subrecord, pack_record, pack_string_subrecord, pack_subrecord

#: The first blank spell's FormID and how many there are; spellmaking.h's kFirstSlot and twice its kSlots.
FID_FIRST_SLOT, SLOTS = 0x01000900, 256

#: The effect slots each one carries: the most any of the games lets a spell have.
_EFFECTS = 8

#: Skyrim.esm: the EitherHand slot, Firebolt's menu art, and FireDamageFFAimed to hold the effect slots.
_EITHER_HAND, _MENU_ART, _FILLER = 0x00013F44, 0x0004E264, 0x00012F03

#: SPIT: cost 0, Manual Cost, Spell, no charge time, Fire and Forget, Aimed, no duration, range or perk.
_SPIT = struct.pack('<IIIfIIffI', 0, 1, 0, 0.0, 1, 2, 0.0, 0.0, 0)


def slot_records() -> bytes:
    """Every blank SPEL."""
    effects = (pack_formid_subrecord('EFID', _FILLER)
               + pack_subrecord('EFIT', struct.pack('<fII', 0.0, 0, 0))) * _EFFECTS
    tail = (pack_subrecord('OBND', bytes(12)) + pack_string_subrecord('FULL', 'Custom Spell')
            + pack_formid_subrecord('MDOB', _MENU_ART) + pack_formid_subrecord('ETYP', _EITHER_HAND)
            + pack_string_subrecord('DESC', '') + pack_subrecord('SPIT', _SPIT) + effects)
    return b''.join(pack_record('SPEL', FID_FIRST_SLOT + i, 0,
                                pack_string_subrecord('EDID', f'LegacyRuntimeSpell{i:03d}') + tail)
                    for i in range(SLOTS))


def last_slot() -> int:
    """The last blank spell's FormID."""
    return FID_FIRST_SLOT + SLOTS - 1
