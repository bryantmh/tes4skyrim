"""Morrowind thrown weapons, and the projectile of a converted arrow.

A dart or throwing star (WPDT type 11) becomes a Crossbow, so it trains
Archery and hits with Skyrim's crossbow damage rule, and a FalloutRuntime
gun: each throw fires a hidden, damageless round whose projectile is the
weapon's own model, flying as a converted arrow's does.
See: docs/commentary/tes_runtime_guns.md#morrowind-thrown
"""

import struct

from asset_convert.havok.gun_vocabulary_falloutnv import (ATTACK_ACTIONS, GUN_CLASSES,
                                                          MORROWIND_THROWN_HAND_TYPE,
                                                          MORROWIND_THROWN_TYPE)

from ..base.equivalents import WEAPON_ANIM_CROSSBOW
from .bodypart_falloutnv import source_file
from .common import (get_float, get_formid, get_int, get_str, pack_obnd, pack_record, pack_string_subrecord,
                     pack_subrecord, prefix_path)
from .equipment_falloutnv import DEFAULT_SIGHT_FOV, add_hidden_round, thrown_ammo_id, write_runtime_sidecar

#: TES5 PROJ DATA flags of a converted arrow: Can Be Picked Up, Supersonic.
ARROW_FLAGS = 0x00C0
#: A thrown round's: Supersonic only, since picking one up would give the hidden round.
THROWN_FLAGS = 0x0080
#: derive_formid site of a thrown weapon's projectile, keyed by the weapon.
_PROJ_SITE = 'THROWN_PROJ'


def arrow_projectile(edid: str, model_path: str, speed: float, proj_fid: int, flags: int = ARROW_FLAGS,
                     name: str = '') -> bytes:
    """A PROJ of type Arrow for a converted arrow or thrown weapon.

    Order EDID OBND FULL MODL DATA NAM1 VNAM. Only a named arrow can be taken
    where it lands. DATA is 92 bytes whose offsets, Arrow's type 0x40 and the
    speed scaling are all in the offset map.
    See: docs/reference/record_mapping.md#proj-data-layout
    See: docs/commentary/asset_convert_arrows.md#pickup-name
    """
    data = bytearray(92)
    struct.pack_into('<HHfff', data, 0, flags, 0x40, 0.35, max(500.0, speed * 3600.0), 60000.0)
    struct.pack_into('<I', data, 40, 0x0003F2B4)
    struct.pack_into('<ff', data, 48, 5.0, 1.0)
    struct.pack_into('<f', data, 72, 0.5)
    struct.pack_into('<f', data, 80, 0.25)
    subs = pack_string_subrecord('EDID', edid + 'Projectile') + pack_obnd()
    if name:
        subs += pack_string_subrecord('FULL', name)
    subs += pack_string_subrecord('MODL', model_path)
    subs += pack_subrecord('DATA', bytes(data))
    subs += pack_string_subrecord('NAM1', '')
    subs += pack_subrecord('VNAM', struct.pack('<I', 1))
    return pack_record('PROJ', proj_fid, 0, subs)


def is_thrown(rec: dict) -> bool:
    """Whether the WEAP is a Morrowind thrown weapon."""
    return get_int(rec, 'MorrowindWeaponType', -1) == MORROWIND_THROWN_TYPE


def refine_anim_type(rec: dict, anim_type: int) -> int:
    """Crossbow for a Morrowind thrown weapon, else the given type unchanged."""
    return WEAPON_ANIM_CROSSBOW if is_thrown(rec) else anim_type


def add_thrown_round(rec: dict, writer) -> None:
    """Add a thrown weapon's projectile and the hidden round carrying it; nothing for any other WEAP."""
    if writer is None or not is_thrown(rec):
        return
    proj = writer.derive_formid(_PROJ_SITE, get_formid(rec, 'FormID'))
    writer.add_record('PROJ', arrow_projectile(get_str(rec, 'EditorID'), prefix_path(get_str(rec, 'Model.MODL')),
                                               get_float(rec, 'DATA.Speed', 1.0), proj, THROWN_FLAGS))
    add_hidden_round(rec, writer, proj)


def thrown_profile(rec: dict, plugin: str, writer) -> dict:
    """The guns sidecar entry of a thrown weapon: New Vegas's thrown class and attack, under its own hand type."""
    ammo = thrown_ammo_id(rec, writer)
    return {'class': GUN_CLASSES.index('1gt'), 'reload': 0, 'attack': ATTACK_ACTIONS.index('attackthrow'),
            'clip_size': 0, 'auto': 0, 'thrown': 1, 'flight': 0, 'fuse': 0.0,
            'hand_type': MORROWIND_THROWN_HAND_TYPE, 'dry_sound': '', 'sight_fov': DEFAULT_SIGHT_FOV,
            'ammo': [{'id': f'{ammo & 0xFFFFFF:06X}', 'file': source_file(ammo, plugin)}],
            'file': source_file(get_formid(rec, 'FormID'), plugin)}


def write_thrown_sidecar(records: list, plugin_out_dir: str, plugin_name: str, writer) -> str:
    """Write the plugin's thrown weapons to its guns sidecar for FalloutRuntime; the path ('' if none)."""
    guns = {f"{get_formid(rec, 'FormID') & 0xFFFFFF:06X}": thrown_profile(rec, plugin_name, writer)
            for rec in records if is_thrown(rec)}
    if not guns:
        return ''
    return write_runtime_sidecar(plugin_out_dir, plugin_name, 'guns', {'guns': guns})
