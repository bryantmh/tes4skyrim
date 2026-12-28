"""The sidecar LegacyRuntime's weapon condition reads: each weapon's health, wear and tools, each piece
of armor's health, and the game's rules.

`<plugin>.condition.json` lists every WEAP this plugin writes that can wear, its repair hammers and parts, and the
source game's settings over the executable's defaults. A Morrowind source's settings come from its own GMST table.

See: docs/commentary/tes_runtime_condition.md#source-rules
"""

import os

from ..base.master_export import values_of
from ..base.text_reader import get_float, get_formid, get_int, get_str
from .bodypart_falloutnv import form_ref
from .equipment_falloutnv import is_gun, write_runtime_sidecar
from .probe_morrowind import is_probe
from .repair_service import condition_global_fid, repair_global_fid
from .weapon_mod_falloutnv import mod_families

#: What can mend a weapon, a bit mask: a hammer, a spare weapon, scrap metal, scrap electronics.
HAMMER, SPARE, METAL, ELECTRONICS = 1, 2, 4, 8

#: TES3 WPDT types: the crossbow, and thrown weapons, which never wear.
_TES3_CROSSBOW, _TES3_THROWN = 10, 11

#: TES4 WEAP DATA.Type 4: a staff has health but nothing wears it.
_TES4_STAFF = 4

#: FO3/FNV animation types: the last melee one, energy guns, the launcher, and the first thrown one.
_FO_LAST_MELEE, _FO_ENERGY, _FO_LAUNCHER, _FO_FIRST_THROWN = 2, (4, 7), 9, 10

#: DNAM Flags1 bit 1 Automatic; Flags2 bit 7: the weapon's own damage-to-weapon multiplier replaces the setting.
_FO_AUTOMATIC, _FO_OWN_WEAR = 0x02, 0x80

#: What an AMEF changes, by its DATA.Type; type 1, Damage Resistance, is on no ammunition.
_AMMO_EFFECTS = {0: 'damage', 2: 'threshold', 3: 'spread', 4: 'wear', 5: 'fatigue'}

#: AMEF operations: add, multiply, subtract.
_AMMO_MULTIPLY, _AMMO_SUBTRACT = 1, 2

#: Oblivion's engine-fixed Repair Hammer, whatever the plugin names it.
_TES4_HAMMER = 0x0000000C

#: Fallout's clutter that repairs, by EditorID: the hammer, then the two kinds of parts.
_FO_TOOLS = {'Hammer01': HAMMER, 'SpareParts': METAL, 'ScrapElectronics': ELECTRONICS}

#: Each game's settings and the value its executable starts them at.
_TES4_SETTINGS = {
    'fDamageWeaponConditionBase': 0.5, 'fDamageWeaponConditionMult': 0.5, 'fDamageToWeaponPercentage': 0.01,
    'fRepairArmorerBase': 0.0, 'fRepairArmorerMult': 3.0, 'fRepairStrengthMult': 0.1, 'fRepairSkillBreakBase': 30.0,
    'fRepairSkillBreakMult': -0.2, 'fRepairCostMult': 0.9, 'fDamageToArmorPercentage': 0.5}
_FALLOUT_SETTINGS = {
    'fDamageGunWeapCondBase': 0.66, 'fDamageGunWeapCondMult': 0.34, 'fDamageMeleeWeapCondBase': 0.5,
    'fDamageMeleeWeapCondMult': 0.5, 'fItemConditionValueBase': 0.25, 'fItemConditionValueMult': 0.0316,
    'fItemConditionValueExp': 1.5, 'fRepairMin': 0.5, 'fRepairMax': 2.0, 'fRepairSkillBase': 4.0,
    'fRepairSkillMax': 9.0, 'fItemRepairCostMult': 1.0, 'fDamageToArmorPercentage': 0.5, 'fMinDamMultiplier': 0.2,
    **{f'fWeaponConditionReloadJam{i + 1}': v for i, v in enumerate((1, .75, .5, .25, .1, 0, 0, 0, 0, 0))},
    **{f'fWeaponConditionJam{i + 1}': v for i, v in enumerate((.4, .2, .1, .05, 0, 0, 0, 0, 0, 0))},
    **{f'fWeaponConditionRateOfFire{i + 1}': 1.0 for i in range(10)}}
_FO3_WEAR = {'fDamageToWeaponGunMult': 0.03, 'fDamageToWeaponEnergyMult': 0.04, 'fDamageToWeaponLauncherMult': 0.06,
             'fDamageToWeaponMeleeMult': 0.05}
_FNV_WEAR = 'fDamageToWeaponValue'


def _settings(records: list, defaults: dict) -> dict:
    """`defaults` with each GMST of `records` over them, the last winning."""
    out = dict(defaults)
    for rec in records:
        name = get_str(rec, 'EditorID')
        if name in out:
            out[name] = get_float(rec, 'DATA.Value')
    return out


def _fallout_means(rec: dict, anim: int) -> int:
    """What mends a Fallout weapon: a hammer for plain melee, else a spare or parts; both for fist weapons."""
    if anim in (1, 2) and not get_int(rec, 'DNAM.Flags1') & _FO_AUTOMATIC:
        return HAMMER
    parts = METAL | (ELECTRONICS if anim in _FO_ENERGY else 0)
    return SPARE | parts | (HAMMER if anim == 0 else 0)


def _fallout_wear(rec: dict, anim: int, settings: dict) -> dict:
    """Points lost: `use` per shot of a gun; for melee `hit` times the damage, or `flat` a hit in New Vegas."""
    if _FNV_WEAR in settings:
        return {'use' if is_gun(rec) else 'flat': settings[_FNV_WEAR]}
    kind = ('Melee' if anim <= _FO_LAST_MELEE else 'Energy' if anim in _FO_ENERGY else
            'Launcher' if anim == _FO_LAUNCHER else 'Gun')
    mult = settings[f'fDamageToWeapon{kind}Mult']
    if get_int(rec, 'DNAM.Flags2') & _FO_OWN_WEAR:
        mult = get_float(rec, 'DNAM.DamageToWeaponMult')
    return {'use': mult * get_int(rec, 'DATA.Damage')} if is_gun(rec) else {'hit': mult}


def _fallout_weapon(rec: dict, settings: dict, ref) -> 'dict | None':
    """A Fallout weapon's tools, wear and repair list; None for thrown weapons and mines."""
    anim = get_int(rec, 'DNAM.FalloutAnimType', -1)
    if not 0 <= anim < _FO_FIRST_THROWN:
        return None
    row = {'means': _fallout_means(rec, anim), 'gun': is_gun(rec), **_fallout_wear(rec, anim, settings)}
    repair_list = get_formid(rec, 'REPL')
    if repair_list:
        row['repair_list'] = ref(repair_list)
    if anim <= _FO_LAST_MELEE and get_int(rec, 'DNAM.Flags1') & _FO_AUTOMATIC:
        row['clip'] = max(1, get_int(rec, 'DATA.ClipSize'))
    return row


def _tes_weapon(rec: dict, tes3: bool) -> 'dict | None':
    """An Elder Scrolls weapon's tools; None for staves and thrown weapons."""
    if tes3:
        kind = get_int(rec, 'MorrowindWeaponType', -1)
        if kind == _TES3_THROWN:
            return None
        return {'means': HAMMER | SPARE, 'crossbow': True} if kind == _TES3_CROSSBOW else {'means': HAMMER}
    return None if get_int(rec, 'DATA.Type') == _TES4_STAFF else {'means': HAMMER}


def _weapon_rows(records: list, game: str, settings: dict, ref) -> dict:
    """`{form ref: row}` for every WEAP; health 0 marks one that never wears, so Skyrim's rules skip it too."""
    rows = {}
    for rec in records:
        row = (_fallout_weapon(rec, settings, ref) if game.startswith('fallout')
               else _tes_weapon(rec, game == 'morrowind'))
        rows[ref(get_formid(rec, 'FormID'))] = {'health': get_int(rec, 'DATA.Health') if row else 0, **(row or {})}
    return rows


def armor_rows(records: list, game: str, ref) -> dict:
    """`{form ref: row}` for every ARMO: a hammer mends it, or in Fallout another like it or of its Repair List."""
    rows = {}
    for rec in records:
        row = {'health': get_int(rec, 'DATA.Health'), 'means': SPARE if game.startswith('fallout') else HAMMER}
        if get_formid(rec, 'REPL'):
            row['repair_list'] = ref(get_formid(rec, 'REPL'))
        if get_float(rec, 'DNAM.DT'):
            row['threshold'] = get_float(rec, 'DNAM.DT')
        rows[ref(get_formid(rec, 'FormID'))] = row
    return rows


def ammo_rows(records: list, effects: list, ref) -> dict:
    """`{form ref: {what: [multiplier, addend]}}` for every AMMO with effects; multipliers come first, as in New Vegas.
    `case` is what a round may leave behind when fired, and the percent chance of it.

    See: docs/commentary/tes_runtime_condition.md#ammunition
    """
    named = {get_formid(rec, 'FormID'): rec for rec in effects}
    rows = {}
    for rec in records:
        row = {}
        for i in range(get_int(rec, 'RCIL.Count')):
            effect = named.get(get_formid(rec, f'RCIL[{i}]'), {})
            what = _AMMO_EFFECTS.get(get_int(effect, 'DATA.Type', -1))
            if what:
                change = row.setdefault(what, [1.0, 0.0])
                value, operation = get_float(effect, 'DATA.Value'), get_int(effect, 'DATA.Operation')
                if operation == _AMMO_MULTIPLY:
                    change[0] *= value
                else:
                    change[1] += -value if operation == _AMMO_SUBTRACT else value
        case = get_formid(rec, 'DAT2.ConsumedAmmo')
        if case:
            row['case'] = [ref(case), get_float(rec, 'DAT2.ConsumedPercent')]
        if row:
            rows[ref(get_formid(rec, 'FormID'))] = row
    return rows


def _tool(rec: dict, game: str) -> 'dict | None':
    """A MISC that repairs: its bit in `means`, and a Morrowind hammer's quality and uses."""
    if game == 'morrowind':
        if get_str(rec, 'MorrowindTool') != 'REPA':
            return None
        return {'means': HAMMER, 'quality': get_float(rec, 'MorrowindQuality'), 'uses': get_int(rec, 'MorrowindUses')}
    if game == 'oblivion':
        return {'means': HAMMER} if int(get_str(rec, 'FormID', '0'), 16) == _TES4_HAMMER else None
    means = _FO_TOOLS.get(get_str(rec, 'EditorID'))
    return {'means': means} if means else None


def _repair_lists(records: list, items: list, ref) -> dict:
    """`{list ref: [item refs]}` for every Repair List one of the rows `items` names, the lists inside one opened up."""
    wanted = {row['repair_list'] for row in items if 'repair_list' in row}
    members = {ref(get_formid(rec, 'FormID')): [ref(get_formid(rec, key)) for key in rec if key.startswith('LNAM[')]
               for rec in records}

    def weapons_of(name: str, seen: frozenset) -> set:
        """The members of `name` that are no lists, through every list not already `seen`."""
        inner = [m for m in members[name] if m in members and m not in seen]
        return {m for m in members[name] if m not in members}.union(
            *(weapons_of(m, seen | {m}) for m in inner))

    return {name: sorted(weapons_of(name, frozenset({name}))) for name in sorted(wanted & set(members))}


def _share_mods(weapons: dict, lists: dict, families: list) -> None:
    """Guns that differ only in their mods mend each other: each list naming one names all, and a gun with no list
    gets one of its family."""
    for family in families:
        for members in lists.values():
            if family[0] in members:
                members[:] = sorted({*members, *family})
        for gun in family:
            if gun in weapons and 'repair_list' not in weapons[gun]:
                weapons[gun]['repair_list'] = f'mods {family[0]}'
                lists[f'mods {family[0]}'] = family


def source_game(by_type: dict, tes3: bool, fallout: bool, gmsts: list) -> tuple:
    """(rules name, settings): New Vegas is the Fallout whose masters or self set `fDamageToWeaponValue`."""
    if tes3:
        return 'morrowind', {}
    if not fallout:
        return 'oblivion', _settings(gmsts, _TES4_SETTINGS)
    new_vegas = any(get_str(rec, 'EditorID') == _FNV_WEAR for rec in gmsts)
    wear = {_FNV_WEAR: 0.2} if new_vegas else _FO3_WEAR
    return 'falloutnv' if new_vegas else 'fallout3', _settings(gmsts, {**_FALLOUT_SETTINGS, **wear})


def write_condition_sidecar(by_type: dict, writer, output_path: str, tes3: bool, fallout: bool,
                            master_export=None) -> int:
    """Write `<plugin>.condition.json` when the plugin has weapons or repair tools. Files written."""
    plugin = os.path.basename(output_path)
    gmsts = values_of(master_export, 'GMST') + by_type.get('GMST', [])
    game, settings = source_game(by_type, tes3, fallout, gmsts)

    def ref(fid: int) -> str:
        return form_ref(fid, plugin, writer.masters)

    weapons = _weapon_rows(by_type.get('WEAP', []), game, settings, ref)
    weapons.update({ref(get_formid(rec, 'FormID')): {'health': 0} for rec in by_type.get('MISC', []) if is_probe(rec)})
    tools = {ref(get_formid(rec, 'FormID')): tool for rec in by_type.get('MISC', [])
             for tool in [_tool(rec, game)] if tool}
    armor = armor_rows(by_type.get('ARMO', []), game, ref)
    ammo = ammo_rows(by_type.get('AMMO', []), values_of(master_export, 'AMEF') + by_type.get('AMEF', []), ref)
    if not weapons and not tools and not armor and not ammo:
        return 0
    lists = _repair_lists(by_type.get('FLST', []), [*weapons.values(), *armor.values()], ref)
    _share_mods(weapons, lists, [[ref(gun) for gun in family.values()]
                                 for family in mod_families(by_type.get('WEAP', [])).values()])
    write_runtime_sidecar(os.path.dirname(output_path), plugin, 'condition', {
        'rules': game, 'settings': settings, 'weapons': weapons, 'armor': armor, 'tools': tools,
        'ammo': ammo,
        'repair_lists': lists,
        'repair_global': ref(repair_global_fid()), 'condition_global': ref(condition_global_fid())})
    print(f'  Weapon condition: {len(weapons)} weapons, {len(armor)} pieces of armor, {len(tools)} tools, '
          f'{len(ammo)} kinds of ammunition ({game} rules)')
    return 1
