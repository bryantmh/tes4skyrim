"""The scripts of the elemental shields: Morrowind's burn a melee striker, Oblivion's raise a second value.

See: docs/commentary/tes5_import_magic.md#elemental-shields, #recast
"""

from ..base.writer import pack_subrecord

#: Morrowind effect index -> the actor value it raises: ResistFire, ElectricResist, FrostResist.
SHIELD_RESISTS = {4: 41, 5: 42, 6: 43}
#: Oblivion's Fire, Frost and Shock Shield -> the Papyrus name of the resistance each raises beside armor.
SECOND_VALUES = {'FISH': 'FireResist', 'FRSH': 'FrostResist', 'LISH': 'ElectricResist'}


def shield_vmad(effect) -> bytes:
    """The VMAD of an elemental shield (a Morrowind index or a TES4 code), b'' for any other effect."""
    from script_convert.pipeline import build_vmad_object_script
    if effect in SHIELD_RESISTS:
        script, values = 'TES4_ElementalShieldEffect', {'Element': ('int', SHIELD_RESISTS[effect])}
    elif effect in SECOND_VALUES:
        script, values = 'TES4_SecondValueEffect', {'ValueName': ('string', SECOND_VALUES[effect])}
    else:
        return b''
    return pack_subrecord('VMAD', build_vmad_object_script(script, None, values))
