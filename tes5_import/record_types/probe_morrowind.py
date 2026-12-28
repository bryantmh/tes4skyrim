"""Morrowind probes as weapons: a probe is held in the right hand and swung at a trapped door or container.

The record keeps its MISC FormID; the runtime reads the swing and disarms.
See: docs/commentary/morrowind_runtime.md#traps
"""

from .common import get_str
from .equipment import convert_WEAP
from .items import convert_MISC

#: WEAP DNAM Flags2: Not Used in Normal Combat, so no NPC fights with one, and Non-hostile.
_PROBE_FLAGS2 = 0x40 | 0x1000
#: TES5 weapon animation type Dagger.
_DAGGER = 2


def is_probe(rec: dict) -> bool:
    """Whether the MISC is a TES3 PROB."""
    return get_str(rec, 'MorrowindTool') == 'PROB'


def convert_misc_or_probe(rec: dict, writer=None) -> bytes:
    """Convert MISC; a probe becomes a damageless dagger still sold as clutter."""
    if not is_probe(rec):
        return convert_MISC(rec)
    return convert_WEAP({**rec, 'DATA.Damage': '0', 'DATA.Speed': '1.0', 'DATA.Reach': '1.0',
                         'Skyrim.AnimType': str(_DAGGER), 'Skyrim.WeaponFlags2': str(_PROBE_FLAGS2),
                         'Skyrim.VendorKeyword': 'Clutter'}, writer)
