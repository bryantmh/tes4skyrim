"""Crippled limbs' records in LegacyRuntime.esp: the ability that slows a crippled leg's owner, and the concussion.

The runtime (tes_runtime/legacy/limbs.cpp) gives and takes the ability, and casts the concussion.

See: docs/commentary/tes_runtime_limbs.md#records
"""

import struct

from tes5_import.base.conditions import build_ctda
from tes5_import.base.writer import (pack_formid_subrecord, pack_obnd, pack_record, pack_string_subrecord,
                                     pack_subrecord)
from tes5_import.record_types.image_space import screen_modifier
from tes5_import.record_types.magic import (A_PEAK_VALUE_MODIFIER, A_SCRIPT, AV_NONE, AV_SPEED_MULT, F_DETRIMENTAL,
                                            F_HIDE_IN_UI, F_NO_AREA, F_NO_MAGNITUDE, F_RECOVER, MGEF_DATA_SIZE,
                                            O_ACTOR_VALUE, O_ARCHETYPE, O_CASTING_TYPE, O_DUAL_CAST_SCALE, O_FLAGS,
                                            O_MAGIC_SKILL, O_RESIST_VALUE, O_SECOND_AV)

(FID_SLOWED_EFFECT, FID_SLOWED, FID_CONCUSSION_EFFECT, FID_CONCUSSION, FID_STUMBLE_EFFECT,
 FID_CONCUSSED_SCREEN) = range(0x01000C00, 0x01000C06)

#: Skyrim's actor values Left and Right Mobility Condition.
_LEGS = (50, 51)
#: The percent of speed lost with one leg crippled, and with both (FalloutNV.esm's GMSTs).
SLOW_ONE, SLOW_BOTH = 15.0, 25.0

#: Skyrim.esm's either-hand equip slot, and how long ImageSpaceConcussion lasts.
_EITHER_HAND, _SCREEN_SECONDS = 0x00013F44, 11

#: ImageSpaceConcussion (FalloutNV.esm and Fallout3.esm 0x164): its curves of (time, value...), by subrecord.
_SCREEN_CURVES = {
    b'BNAM': ((0, 0), (0.38, 0.4), (0.5, 0.05), (1, 0)),
    b'VNAM': ((0, 0), (0.38, 0.005), (1, 0)),
    b'TNAM': ((0, 1, 0.278, 0.102, 0), (0.38, 1, 0.4, 0.102, 0.149), (0.5, 1, 0.439, 0.102, 0.157),
              (1, 1, 0.278, 0.102, 0)),
    b'NAM3': ((0, 1, 1, 1, 0), (1, 1, 1, 1, 0)),
    bytes([0x13]) + b'IAD': ((0, 1), (0.38, 0.5), (0.5, 0.5), (1, 1)),
    bytes([0x52]) + b'IAD': ((0, 0), (0.38, -0.3), (1, 0)),
}
#: MGEF archetype Stagger, and the magnitude of Skyrim's smallest one.
_A_STAGGER, _STUMBLE = 33, 0.25

#: CTDA function GetActorValue, and the comparisons with 0.
_GET_ACTOR_VALUE, _AT_MOST, _ABOVE = 14, 0xA0, 0x40
#: SPIT: Manual Cost Calc; the types Spell and Ability; the casting types.
_MANUAL_COST, _SPELL, _ABILITY, _CONSTANT, _FIRE_AND_FORGET = 1, 0, 4, 0, 1


def _leg(leg: int, comparison: int, either: bool = False) -> bytes:
    """A condition on one leg's value against 0; `either` joins it to the next by OR."""
    return pack_subrecord('CTDA', build_ctda(_GET_ACTOR_VALUE, param1=leg, comp_value=0.0, operator=comparison,
                                             is_or=either))


#: One leg crippled and not the other; both crippled.
_ONE = b''.join(_leg(leg, how, leg == _LEGS[0]) for how in (_AT_MOST, _ABOVE) for leg in _LEGS)
_BOTH = b''.join(_leg(leg, _AT_MOST) for leg in _LEGS)


def _effect(fid: int, edid: str, name: str, text: str, **values) -> bytes:
    """One MGEF; `values` are its DATA fields that are not zero, by offset name."""
    data = bytearray(MGEF_DATA_SIZE)
    for offset in (O_MAGIC_SKILL, O_RESIST_VALUE, O_SECOND_AV):
        struct.pack_into('<i', data, offset, AV_NONE)
    struct.pack_into('<f', data, O_DUAL_CAST_SCALE, 1.0)
    struct.pack_into('<I', data, O_FLAGS, values['flags'])
    struct.pack_into('<I', data, O_ARCHETYPE, values['archetype'])
    struct.pack_into('<i', data, O_ACTOR_VALUE, values['value'])
    struct.pack_into('<I', data, O_CASTING_TYPE, values['casting'])
    return pack_record('MGEF', fid, 0, pack_string_subrecord('EDID', edid) + pack_string_subrecord('FULL', name)
                       + pack_subrecord('DATA', bytes(data)) + pack_string_subrecord('DNAM', text))


def _spell(fid: int, edid: str, name: str, kind: int, casting: int, effects: bytes) -> bytes:
    """One free SPEL on its caster."""
    return pack_record('SPEL', fid, 0, pack_string_subrecord('EDID', edid) + pack_obnd()
                       + pack_string_subrecord('FULL', name) + pack_formid_subrecord('ETYP', _EITHER_HAND)
                       + pack_string_subrecord('DESC', '')
                       + pack_subrecord('SPIT', struct.pack('<IIIfII12x', 0, _MANUAL_COST, kind, 0.0, casting, 0))
                       + effects)


def _entry(effect: int, magnitude: float, seconds: int) -> bytes:
    """One effect of a spell."""
    return pack_formid_subrecord('EFID', effect) + pack_subrecord('EFIT', struct.pack('<fII', magnitude, 0, seconds))


def concussed_screen() -> bytes:
    """Fallout's ImageSpaceConcussion as a Skyrim IMAD."""
    return screen_modifier(FID_CONCUSSED_SCREEN, 'LegacyRuntime_ConcussedScreen', _SCREEN_SECONDS, _SCREEN_CURVES)


def limb_records() -> dict:
    """{record type: its records' bytes} for LegacyRuntime.esp."""
    slowed = _effect(FID_SLOWED_EFFECT, 'LegacyRuntime_CrippledLegEffect', 'Crippled Leg', 'You move <mag>% slower.',
                     flags=F_RECOVER | F_DETRIMENTAL | F_NO_AREA, archetype=A_PEAK_VALUE_MODIFIER, value=AV_SPEED_MULT,
                     casting=_CONSTANT)
    dazed = _effect(FID_CONCUSSION_EFFECT, 'LegacyRuntime_ConcussionEffect', 'Concussion', 'Your sight blurs.',
                    flags=F_NO_MAGNITUDE | F_NO_AREA, archetype=A_SCRIPT, value=AV_NONE, casting=_FIRE_AND_FORGET)
    stumble = _effect(FID_STUMBLE_EFFECT, 'LegacyRuntime_ConcussionStumble', 'Concussion', '',
                      flags=F_NO_AREA | F_HIDE_IN_UI, archetype=_A_STAGGER, value=AV_NONE, casting=_FIRE_AND_FORGET)
    ability = _spell(FID_SLOWED, 'LegacyRuntime_CrippledLeg', 'Crippled Leg', _ABILITY, _CONSTANT,
                     _entry(FID_SLOWED_EFFECT, SLOW_ONE, 0) + _ONE + _entry(FID_SLOWED_EFFECT, SLOW_BOTH, 0) + _BOTH)
    concussion = _spell(FID_CONCUSSION, 'LegacyRuntime_Concussion', 'Concussion', _SPELL, _FIRE_AND_FORGET,
                        _entry(FID_CONCUSSION_EFFECT, 0.0, _SCREEN_SECONDS) + _entry(FID_STUMBLE_EFFECT, _STUMBLE, 0))
    return {'MGEF': slowed + dazed + stumble, 'SPEL': ability + concussion, 'IMAD': concussed_screen()}


def last_limb_form() -> int:
    """The highest FormID used here."""
    return FID_CONCUSSED_SCREEN
