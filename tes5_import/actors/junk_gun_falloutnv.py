"""Guns that throw junk: Fallout 3's Rock-It Launcher, whose ammo list names misc items. Each gets a hopper to load
and `TES4_JunkGun`, which keeps one hidden round carried for every item in it.

See: docs/commentary/tes_runtime_guns.md#junk-gun
"""

import struct

from ..base.object_scripts import add_object_script
from ..base.text_reader import get_formid, get_str
from ..base.writer import pack_record, pack_string_subrecord, pack_subrecord
from ..record_types.common import pack_obnd
from ..record_types.equipment_falloutnv import thrown_ammo_id
from ..record_types.projectile_falloutnv import is_junk_gun

#: The script every such gun carries.
GUN_SCRIPT = 'TES4_JunkGun'


def attach_junk_guns(by_type: dict, writer) -> int:
    """Adds the hopper, the list that keeps its placed reference and TES4_JunkGun for each junk gun; how many."""
    guns = [rec for rec in by_type.get('WEAP', ()) if is_junk_gun(rec)]
    for rec in guns:
        gun, edid = get_formid(rec, 'FormID'), f"TES4_{get_str(rec, 'EditorID')}"
        hopper, placed = writer.derive_formid('JUNK_HOPPER', gun), writer.derive_formid('JUNK_HOPPER_PLACED', gun)
        subs = pack_string_subrecord('EDID', edid + '_Hopper') + pack_obnd()
        subs += pack_string_subrecord('FULL', get_str(rec, 'FULL')) + pack_subrecord('DATA', struct.pack('<Bf', 0, 0.0))
        writer.add_record('CONT', pack_record('CONT', hopper, 0, subs))
        writer.add_record('FLST', pack_record('FLST', placed, 0, pack_string_subrecord('EDID', edid + '_Placed')))
        add_object_script(gun, GUN_SCRIPT, {'Junk': get_formid(rec, 'NAM0'), 'Round': thrown_ammo_id(rec, writer),
                                            'Hopper': hopper, 'Placed': placed, 'Gun': gun})
    return len(guns)
