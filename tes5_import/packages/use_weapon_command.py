"""FO3/FNV `UseWeapon` (the script command) as a UseWeapon package handed out through an alias pool.

The engine builds a Use Weapon package on the spot (FNV decomp `Actor_InitiateUseWeaponPackage`, 0x008bbf40): the
actor stands at the source reference and fires at the target. Papyrus cannot make a package, so one start-game quest
owns a pool per call shape; a slot is three aliases (shooter, spot, target) and the shooter's package reads the other
two. `TES4Polyfill.UseWeapon` fills a slot; the package's OnEnd fragment (`TES4_ForceGreetDone`) empties it.

See: docs/commentary/script_convert.md#useweapon-is-a-package
"""
from script_convert.constants import USE_WEAPON_QUEST
from .converter import Inputs, build_alias_location, build_alias_target, build_pkdt, SPEED_RUN
from .use_weapon_calls import SLOT_ALIASES
from .use_weapon_falloutnv import use_weapon_inputs
from ..base.master_export import values_of
from ..base.text_reader import get_formid, get_str
from ..dialogue.force_greets import alias_quest, pool_package
from ..record_types.common import pack_formid_subrecord

#: derive_formid sites.
_QUEST_SITE, _PACK_SITE = 'USE_WEAPON_QUST', 'USE_WEAPON_PACK'

#: PKDT flags and interrupts of vanilla's quest-handed MGRArniel04UseWeaponPackage (both 0).
_PKDT_FLAGS, _INTERRUPT = 0, 0


def _creature_refs(by_type: dict, master_export) -> set:
    """Lowercased EditorIDs of placed creatures (ACRE), the plugin's and its masters'."""
    return {get_str(r, 'EditorID').lower() for r in values_of(master_export, 'ACRE') + by_type.get('ACRE', [])
            if get_str(r, 'EditorID')}


def _weapons(by_type: dict, master_export) -> dict:
    """Lowercased WEAP EditorID -> FormID, the plugin's own over its masters'."""
    return {get_str(r, 'EditorID').lower(): get_formid(r, 'FormID')
            for r in values_of(master_export, 'WEAP') + by_type.get('WEAP', []) if get_str(r, 'EditorID')}


def _inputs(key: str, spot: int, target: int, creature: bool, weapon: int) -> Inputs:
    """UseWeapon inputs for one key: stand at the spot alias, fire `rounds` shots of `weapon` at the target alias."""
    _shooter, _weapon, rounds, volley, always_hit, no_damage, crouch = key.split('|')
    rec = {'PKW3.Flags': str(int(always_hit) * 0x1 | int(no_damage) * 0x100 | int(crouch) * 0x10000),
           'PKW3.FireRate': volley, 'PKW3.FireCount': '0', 'PKW3.Bursts': '1',
           'PKW3.ShotsMin': rounds, 'PKW3.ShotsMax': rounds}
    return use_weapon_inputs(rec, build_alias_location(spot), build_alias_target(target), Inputs, creature, weapon)


def write_use_weapon_quest(writer, slots: dict, by_type: dict, master_export=None) -> int:
    """Mint the TES4UseWeapons quest and one UseWeapon PACK per slot of `slots`; 0 without call sites."""
    if not slots:
        return 0
    creatures = _creature_refs(by_type, master_export)
    weapons = _weapons(by_type, master_export)
    quest_fid = writer.derive_formid(_QUEST_SITE, USE_WEAPON_QUEST)
    bodies = []
    pkdt = build_pkdt(_PKDT_FLAGS, SPEED_RUN, _INTERRUPT)
    for key, (first, count) in slots.items():
        for n in range(count):
            shooter = first + n * SLOT_ALIASES
            who, gun = key.split('|')[:2]
            inputs = _inputs(key, shooter + 1, shooter + 2, who in creatures, weapons.get(gun, 0))
            fid = writer.derive_formid(_PACK_SITE, (key, n))
            edid = f'TES4UseWeapon_{key.replace("|", "_")}_{n}'
            writer.add_record('PACK', pool_package(edid, fid, shooter, quest_fid, inputs, pkdt))
            bodies += [pack_formid_subrecord('ALPC', fid), b'', b'']
    writer.add_record('QUST', alias_quest(quest_fid, USE_WEAPON_QUEST, 'TES4 Use Weapon', bodies))
    return quest_fid
