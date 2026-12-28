"""What the Wastelander and weapon perks hand out or set off: a game's own records, and those only its DLC has.

A DLC's records are added to the plugin's as if its own, so the perk works without the DLC converted; their models,
sounds and effects are the main game's.

See: docs/plans/more_perks.md#wastelander
"""

from ..base.owned_records import adopted_or_derived
from ..base.text_reader import export_formid, get_formid, get_str
from ..packages.aliases import master_records
from .perk_stars import FALLOUT_3, NEW_VEGAS

#: Old World Blues's foods: name, model, icon, weight, value, bounds, Health a second, for how long, Health added.
_FOODS = {
    'TES4ThinRedPaste': ('Thin Red Paste', 'clutter\\questitems\\ms10jar01.nif',
                         'interface\\icons\\pipboyimages\\items\\items_laurel_liniment.dds', 0.1, 125,
                         (4, 4, 4), 2, 30, 5),
    'TES4BloodSausage': ('Blood Sausage', 'clutter\\food\\iguanabits.nif',
                         'interface\\icons\\pipboyimages\\items\\items_fly_meat.dds', 0.25, 175,
                         (16, 2, 3), 5, 20, 10)}
_FOOD_BOOST_SECONDS, _HEALTH_AV, _LUCK_AV = 240, 16, 11

#: How many of a food each entry of its list gives (Old World Blues's lists, both alike).
_FOOD_COUNTS = (1, 2, 1, 2, 1, 3)
#: LVLF: from every level up to the player's and for each of the count, or every entry; percent chances of nothing.
_ANY_LEVEL, _ALL, _NOTHING, _TECH_NOTHING = 3, 4, 50, 15

#: What Lonesome Road's list for Certified Tech leaves on a robot, an entry each: New Vegas's own parts.
_TECH_PARTS = ('SpareParts',) * 2 + ('ScrapElectronics',) * 3 + ('SensorModule',) * 2 + ('FissionBattery',)

#: Broken Steel's DLC03NuclearAnomalyExplosion.
_NUCLEAR = {'FULL': 'Nuke Explosion', 'Model.MODL': 'Effects\\ExplosionLarge01.NIF', 'MNAM': '0001512D',
            'DATA.Force': '450.0', 'DATA.Damage': '400.0', 'DATA.Radius': '1200.0', 'DATA.Light': '00014BFF',
            'DATA.Sound1': '0001BD60', 'DATA.Flags': '11', 'DATA.ISRadius': '2420.0',
            'DATA.ImpactDataSet': '00000000', 'DATA.Sound2': '0001BD5F', 'DATA.RadiationLevel': '10.0',
            'DATA.RadiationDissipation': '10.0', 'DATA.RadiationRadius': '900.0', 'DATA.SoundLevel': '1'}

#: The runtime's row of an explosion -> the EditorID both games give it.
_BLASTS = {'meltdown': 'MinePlasmaExplosion', 'nuclearanomaly': 'DLC03NuclearAnomalyExplosion'}
#: The bench a New Vegas campfire opens, the list Them's Good Eatin' adds, and Just Lucky I'm Alive's Luck.
_CAMPFIRE, _EATING, _LUCKY = 'TES4BenchCampfireRecipes', 'TES4ThemsGoodEating', 'TES4LuckyAlive'
#: The list Certified Tech adds.
_TECH = 'TES4CertifiedTech'


def named_forms(by_type: dict, master_export, sigs: tuple) -> dict:
    """{EditorID: FormID} of the masters' records of `sigs` and this plugin's."""
    named = {get_str(rec, 'EditorID'): fid for fid, rec in master_records(master_export, *sigs)}
    named.update({get_str(rec, 'EditorID'): get_formid(rec, 'FormID') for sig in sigs for rec in by_type.get(sig, ())})
    return named


def _add(writer, by_type: dict, sig: str, edid: str, fields: dict) -> int:
    """Add one record to the plugin's; its FormID."""
    fid = writer.derive_formid(sig, edid)
    by_type.setdefault(sig, []).append(
        {'Signature': sig, 'FormID': export_formid(fid), 'EditorID': edid, 'RecordFlags': '0', **fields})
    return fid


def _effect(at: int, name: str, value: int, magnitude: int, seconds: int) -> dict:
    """The fields of one effect on whoever uses or casts it."""
    fields = {'EFID': name, 'Magnitude': magnitude, 'Area': 0, 'Duration': seconds, 'Type': 'Self',
              'ActorValue': value, 'ConditionCount': 0}
    return {f'Effect[{at}].{key}': str(field) for key, field in fields.items()}


def _food(writer, by_type: dict, edid: str) -> int:
    """One of the foods."""
    name, model, icon, weight, value, half, heals, seconds, boost = _FOODS[edid]
    bounds = {f'OBND.{axis}{end}': str(sign * size) for axis, size in zip('XYZ', half)
              for end, sign in ((1, -1), (2, 1))}
    return _add(writer, by_type, 'ALCH', edid, {
        'FULL': name, 'Model.MODL': model, 'ICON': icon, 'DATA.Weight': str(weight), 'ENIT.Value': str(value),
        'ENIT.Flags': '1', **bounds, 'EffectCount': '2',
        **_effect(0, 'RestoreHealth', _HEALTH_AV, heals, seconds),
        **_effect(1, 'IncreaseHealth', _HEALTH_AV, boost, _FOOD_BOOST_SECONDS)})


def _list(writer, by_type: dict, edid: str, nothing: int, entries: list, flags: int = _ANY_LEVEL) -> int:
    """A leveled list of (FormID, count)."""
    fields = {'LVLD.ChanceNone': str(nothing), 'LVLF.Flags': str(flags), 'EntryCount': str(len(entries))}
    for i, (fid, count) in enumerate(entries):
        fields.update({f'Entry[{i}].Level': '1', f'Entry[{i}].FormID': export_formid(fid),
                       f'Entry[{i}].Count': str(count)})
    return _add(writer, by_type, 'LVLI', edid, fields)


def _add_new_vegas_goods(writer, by_type: dict) -> dict:
    """The foods with their lists, a robot's parts, and the Luck of a fight barely survived, as the runtime's rows."""
    foods = [_list(writer, by_type, f'{edid}List', 0,
                   [(_food(writer, by_type, edid), count) for count in _FOOD_COUNTS[:1]]
                   + [(writer.derive_formid('ALCH', edid), count) for count in _FOOD_COUNTS[1:]]) for edid in _FOODS]
    _list(writer, by_type, _EATING, _NOTHING, [(fid, 1) for fid in foods])
    parts = {get_str(rec, 'EditorID'): get_formid(rec, 'FormID') for rec in by_type.get('MISC', ())}
    _list(writer, by_type, _TECH, _TECH_NOTHING, [(parts[name], 1) for name in _TECH_PARTS if name in parts], _ALL)
    luck = _add(writer, by_type, 'SPEL', _LUCKY, {
        'FULL': "Just Lucky I'm Alive", 'SPIT.Type': '0', 'SPIT.Cost': '0', 'SPIT.Level': '0', 'SPIT.Flags': '0',
        'EffectCount': '1', **_effect(0, 'IncreaseLuck', _LUCK_AV, 4, 180)})
    return {'luckyalive': luck}


def create_goods(writer, master_index, by_type: dict, master_export, games: set) -> dict:
    """{name: FormID} of what the runtime sets off, for the first plugin of a game; a DLC's records are added first.

    `games` holds `NEW_VEGAS` or `FALLOUT_3` where the plugin is that game's.
    """
    blasts = named_forms(by_type, master_export, ('EXPL',))
    goods = _add_new_vegas_goods(writer, by_type) if NEW_VEGAS in games else {}
    if FALLOUT_3 in games and _BLASTS['nuclearanomaly'] not in blasts:
        blasts[_BLASTS['nuclearanomaly']] = _add(writer, by_type, 'EXPL', _BLASTS['nuclearanomaly'], _NUCLEAR)
    goods.update({name: blasts[edid] for name, edid in _BLASTS.items() if edid in blasts})
    if NEW_VEGAS in games:
        goods['campfire'] = adopted_or_derived(writer, master_index, 'FURN', _CAMPFIRE)[0]
    return goods
