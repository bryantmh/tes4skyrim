"""New Vegas weapon mods: one WEAP per combination of a gun's mods, and which kit turns which into which.

Skyrim has no per-item modification, so a modded gun is a weapon of its own.
See: docs/commentary/tes_runtime_guns.md#weapon-mods
"""

from ..base.master_export import records_of
from ..base.text_reader import export_formid
from .common import get_float, get_formid, get_int, get_str
from .scope_falloutnv import SCOPE_FROM_MOD

#: A gun's mod slots; a combination of them is the sum of its slots' bits, and MWD<n> / WNM<n> name its models.
_SLOTS = (1, 2, 3)
#: The DNAM mod effects the engine reads (WEAPON_MOD_EFFECT).
(_DAMAGE, _CLIP, _SPREAD, _WEIGHT, _FIRE_SPEED, _PROJECTILE_SPEED, _HEALTH, _SILENCE, _SPLIT_BEAM,
 _SCOPE) = 1, 2, 3, 4, 8, 9, 10, 11, 12, 14
#: What a split beam deals in all, over the unsplit one (CombatFormulas, @fnv 0x00646020's file).
_SPLIT_BEAM_DAMAGE = 1.3
#: Effects that add their value to a field, and those that take it off, down to 0.
_ADDS = {_CLIP: 'DATA.ClipSize', _HEALTH: 'DATA.Health', _SPLIT_BEAM: 'DNAM.ProjectileCount'}
_TAKES = {_SPREAD: ('DNAM.MinSpread', 'DNAM.Spread'), _WEIGHT: ('DATA.Weight',)}


def _slot_bit(slot: int) -> int:
    """The bit of `slot` in a combination."""
    return 1 << (slot - 1)


def _kits(rec: dict) -> dict:
    """{slot: its kit's FormID} for the mods the gun takes."""
    return {slot: get_formid(rec, f'WMI{slot}') for slot in _SLOTS if get_formid(rec, f'WMI{slot}')}


def _values(rec: dict, combination: int) -> dict:
    """{effect: (value, second value)} of the combination; the first slot with an effect gives its value, as
    TESObjectWEAP::GetModdedWeaponValue reads it."""
    active = {get_int(rec, f'DNAM.ModEffect{slot}') for slot in _SLOTS if combination & _slot_bit(slot)}
    values = {}
    for slot in _SLOTS:
        effect = get_int(rec, f'DNAM.ModEffect{slot}')
        if effect in active:
            values.setdefault(effect, (get_float(rec, f'DNAM.ModValueA{slot}'), get_float(rec, f'DNAM.ModValueB{slot}')))
    return values


def _apply_shot(out: dict, values: dict) -> None:
    """Damage, spread and rate of fire."""
    damage = get_int(out, 'DATA.Damage') + values.get(_DAMAGE, (0.0,))[0]
    if _SPLIT_BEAM in values:
        damage *= _SPLIT_BEAM_DAMAGE
        for key in _TAKES[_SPREAD]:
            out[key] = str(get_float(out, key) * values[_SPLIT_BEAM][1])
    out['DATA.Damage'] = str(int(damage + 0.5))
    if _FIRE_SPEED in values:
        before = get_float(out, 'DNAM.AnimAttackMult', 1.0) or 1.0
        after = before + values[_FIRE_SPEED][0]
        out['DNAM.AnimAttackMult'] = str(after)
        for key in ('DNAM.ShotsPerSec', 'DNAM.FireRate'):
            out[key] = str(get_float(out, key) * after / before)


def _apply(out: dict, values: dict) -> None:
    """The effects in `values` on the gun's own fields, as the engine's getters add them up."""
    _apply_shot(out, values)
    for effect, key in _ADDS.items():
        if effect in values:
            out[key] = str(get_int(out, key) + int(values[effect][0]))
    for effect, keys in _TAKES.items():
        for key in keys if effect in values else ():
            out[key] = str(max(0.0, get_float(out, key) - values[effect][0]))
    if _SILENCE in values:
        out.update({key: out[source] for key, source in (('SNAM', 'WMS1'), ('XNAM', 'WMS2')) if source in out})
        out['Skyrim.SoundLevel'] = '2'
    if _SCOPE in values:
        out['DNAM.Flags2'] = str(get_int(out, 'DNAM.Flags2') & ~SCOPE_FROM_MOD)


def _fast_projectile(rec: dict, factor: float, writer, projectiles: dict, minted: dict) -> str:
    """The gun's projectile flying `factor` times as fast; its export FormID."""
    source = projectiles.get(get_formid(rec, 'DNAM.Projectile'))
    if source is None:
        return rec.get('DNAM.Projectile', '')
    fid = export_formid(writer.derive_formid('PROJ_MOD', f"{source['FormID']}|{factor:g}"))
    minted[fid] = dict(source, FormID=fid, EditorID=f"{get_str(source, 'EditorID')}Fast",
                       **{'DATA.Speed': str(get_float(source, 'DATA.Speed') * factor)})
    return fid


def _variant(rec: dict, combination: int, writer, projectiles: dict, minted: dict) -> dict:
    """The gun with a combination of its mods on, as a WEAP of the export."""
    out = dict(rec, FormID=export_formid(writer.derive_formid('WEAP_MOD', f"{rec['FormID']}|{combination}")),
               EditorID=f"{get_str(rec, 'EditorID')}Mod{combination}", FULL=get_str(rec, 'FULL') + '+')
    for key, source in (('Model.MODL', f'MWD{combination}'), ('WNAM', f'WNM{combination}')):
        if rec.get(source):
            out[key] = rec[source]
    values = _values(rec, combination)
    _apply(out, values)
    if _PROJECTILE_SPEED in values:
        out['DNAM.Projectile'] = _fast_projectile(rec, values[_PROJECTILE_SPEED][0], writer, projectiles, minted)
    out['ModBase'], out['ModCombination'] = rec['FormID'], str(combination)
    return out


def add_modded_weapons(writer, by_type: dict, master_export: dict = None) -> int:
    """Add to `by_type` every combination of every gun's mods, and the projectiles they need; how many weapons."""
    projectiles = dict(records_of(master_export, 'PROJ'))
    projectiles.update({get_formid(rec, 'FormID'): rec for rec in by_type.get('PROJ', ())})
    variants, minted = [], {}
    for rec in by_type.get('WEAP', ()):
        present = sum(_slot_bit(slot) for slot in _kits(rec))
        variants += [_variant(rec, combination, writer, projectiles, minted)
                     for combination in range(1, present + 1) if combination & present == combination]
    if variants:
        by_type['WEAP'].extend(variants)
        by_type.setdefault('PROJ', []).extend(minted.values())
    return len(variants)


def mod_families(weapons: list) -> dict:
    """{gun's FormID: {combination: the FormID of the gun with it}} for every gun with mods."""
    families = {}
    for rec in weapons:
        if 'ModBase' in rec:
            family = families.setdefault(get_formid(rec, 'ModBase'), {0: get_formid(rec, 'ModBase')})
            family[get_int(rec, 'ModCombination')] = get_formid(rec, 'FormID')
    return families


def mod_rows(weapons: list, ref) -> list:
    """The sidecar's rows: the kit, the gun it goes on and the gun that makes, each through `ref`."""
    families, rows = mod_families(weapons), []
    for rec in weapons:
        family = families.get(get_formid(rec, 'FormID'), {})
        for combination, gun in family.items():
            rows += [{'kit': ref(kit), 'gun': ref(gun), 'modded': ref(family[combination | _slot_bit(slot)])}
                     for slot, kit in _kits(rec).items() if not combination & _slot_bit(slot)]
    return rows
