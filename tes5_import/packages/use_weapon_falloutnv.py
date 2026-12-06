"""FO3/FNV Use Weapon packages (PKDT type 16): Skyrim's UseWeapon at the package's place, firing at its Target 2.

FO3's PTDT names the weapon, PTD2 the thing to shoot, and PKW3 the fire settings.
See: docs/commentary/tes5_import_package.md#fallout-use-weapon
"""
from ..base.text_reader import get_float, get_int
from .templates import (T_BOOL, T_FLOAT, T_INT, T_LOCATION, T_OBJECTLIST, T_SINGLEREF, T_TARGETSEL,
                        Template)

#: FO3/FNV PKDT.Type of a Use Weapon package.
FNV_USE_WEAPON = 16

#: PKW3 flag bits (xEdit wbDefinitionsFO3): Always Hit, Do No Damage, Crouch To Reload, Hold Fire When Blocked.
_ALWAYS_HIT, _NO_DAMAGE, _CROUCH, _HOLD_BLOCKED = 0x1, 0x100, 0x10000, 0x1000000

#: PKW3 Fire Rate 1 = Volley Fire (pauses between volleys); Fire Count 1 = Repeat Fire (never ends).
_VOLLEY_FIRE, _REPEAT_FIRE = 1, 1

#: Skyrim's UseWeapon (0001C338): inputs in the order of its vanilla instance MGRArniel04UseWeaponPackage.
USE_WEAPON = Template(
    formid=0x0001C338, edid='UseWeapon', xnam=37, version=13,
    index_list=(0, 1, 2, 3, 4, 28, 30, 34, 5, 6, 32, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 19, 21, 23, 25,
                35, 36),
    inputs=(T_LOCATION, T_TARGETSEL, T_OBJECTLIST, T_LOCATION, T_SINGLEREF, T_SINGLEREF, T_INT, T_BOOL,
            T_BOOL, T_BOOL, T_BOOL, T_BOOL, T_BOOL, T_BOOL, T_BOOL, T_INT, T_FLOAT, T_FLOAT, T_INT, T_INT,
            T_FLOAT, T_BOOL, T_BOOL, T_BOOL, T_INT, T_BOOL, T_BOOL, T_BOOL),
    defaults={0: (12, 0, 0), 1: (2, 0x13, 0), 2: 0, 6: 350, 7: 0, 8: 0, 9: 0, 10: 0, 11: 1, 12: 0, 13: 1,
              14: 0, 15: 0, 16: 0.0, 17: 0.0, 18: 0, 19: 0, 20: 0.0, 21: 0, 22: 0, 23: 1, 24: 0, 25: 0,
              26: 0, 27: 1},
    slots={'location': 3, 'weapon': 2, 'target': 4, 'trigger_ref': 5, 'always_hit': 8, 'no_damage': 9,
           'hold_blocked': 11, 'crouch': 12, 'never_end': 13, 'pause': 14, 'barrages': 15,
           'pause_min': 16, 'pause_max': 17, 'shots_min': 18, 'shots_max': 19},
)


#: Skyrim's UseWeaponCreature (0004F750, Travel -> UseWeapon -> Wait, no weapon to find): its root's input order.
USE_WEAPON_CREATURE = Template(
    formid=0x0004F750, edid='UseWeaponCreature', xnam=32, version=6,
    index_list=(1, 2, 3, 20, 22, 4, 8, 26, 9, 5, 6, 29, 12, 30, 31, 10, 11, 13, 14, 18, 17, 19, 7, 28),
    inputs=(T_LOCATION, T_TARGETSEL, T_SINGLEREF, T_SINGLEREF, T_INT, T_BOOL, T_BOOL, T_BOOL, T_BOOL, T_BOOL,
            T_BOOL, T_BOOL, T_INT, T_BOOL, T_BOOL, T_FLOAT, T_FLOAT, T_INT, T_INT, T_FLOAT, T_BOOL, T_BOOL, T_BOOL,
            T_BOOL),
    defaults={0: (3, 0, 0), 1: (2, 0x12, 0), 3: (6, 0, 0), 4: 500, 5: 0, 6: 1, 7: 0, 8: 0, 9: 1, 10: 1, 11: 0,
              12: 0, 13: 0, 14: 1, 15: 0.0, 16: 0.0, 17: 0, 18: 0, 19: 0.0, 20: 0, 21: 0, 22: 0, 23: 1},
    slots={'location': 0, 'weapon': 1, 'target': 2, 'trigger_ref': 3, 'always_hit': 5, 'no_damage': 6, 'hold_blocked': 8, 'never_end': 9,
           'pause': 10, 'barrages': 12, 'pause_min': 15, 'pause_max': 16, 'shots_min': 17, 'shots_max': 18,
           'crouch': 22},
)


def target_two(rec: dict) -> dict:
    """The record seen with its PTD2 (the thing to shoot) as its PTDT, for the converter's target resolver."""
    return {**rec, 'PTDT.Type': rec.get('PTD2.Type', '-1'), 'PTDT.Target': rec.get('PTD2.Target', '0'),
            'PTDT.Count': rec.get('PTD2.Count', '0')}


#: PTDA/PTDT type of a form named by FormID (Object ID), how FO3's PTDT names the weapon.
OBJECT_ID = 1


def use_weapon_inputs(rec: dict, location, target, make_inputs, creature: bool = False, weapon: int = 0):
    """UseWeapon inputs (UseWeaponCreature for a creature): stand at `location`, fire `weapon` (a WEAP FormID, 0 for
    the template's default) at `target` (a PTDA) with PKW3's settings.

    The creature template's own Weapon default is object type 18, Skyrim's "Weapons: None", which takes the gun off.
    The Trigger Ref is the target, so the UseWeapon step's range gate always holds, as in FO3.

    See: docs/commentary/tes5_import_package.md#fallout-use-weapon
    """
    flags = get_int(rec, 'PKW3.Flags', 0)
    inputs = make_inputs(USE_WEAPON_CREATURE if creature else USE_WEAPON)
    inputs.set('location', location)
    inputs.set('target', target)
    if weapon:
        inputs.set('weapon', (OBJECT_ID, weapon, 0) if creature else weapon)
    inputs.set('trigger_ref', target)
    inputs.set('always_hit', int(bool(flags & _ALWAYS_HIT)))
    inputs.set('no_damage', int(bool(flags & _NO_DAMAGE)))
    inputs.set('crouch', int(bool(flags & _CROUCH)))
    inputs.set('hold_blocked', int(bool(flags & _HOLD_BLOCKED)))
    inputs.set('never_end', int(get_int(rec, 'PKW3.FireCount', _REPEAT_FIRE) == _REPEAT_FIRE))
    inputs.set('barrages', get_int(rec, 'PKW3.Bursts', 0))
    inputs.set('pause', int(get_int(rec, 'PKW3.FireRate', 0) == _VOLLEY_FIRE))
    inputs.set('pause_min', get_float(rec, 'PKW3.PauseMin', 0.0))
    inputs.set('pause_max', get_float(rec, 'PKW3.PauseMax', 0.0))
    inputs.set('shots_min', get_int(rec, 'PKW3.ShotsMin', 0))
    inputs.set('shots_max', get_int(rec, 'PKW3.ShotsMax', 0))
    return inputs
