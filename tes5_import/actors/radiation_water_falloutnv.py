"""FO3/FNV radioactive water, for LegacyRuntime: which waters irradiate, and where they lie.

A water irradiates through its actor effect (WATR XNAM): the spell's detrimental Rad Level magnitude, which the
engine caches on the water when it loads (TESWaterForm, FNV teswaterform.cpp) and which is scaled by
fSwimRadiationDamageMult or fWadeRadiationDamageMult. The water lies in a cell (its own XCWT, else its worldspace's, at the cell's
height), or in a placed volume: a reference to a placeable water (PWAT DNAM). An activator's WNAM is the water
drunk from it, not a volume, so it is not one.

See: docs/commentary/tes_runtime_radiation.md#water
"""

from ..base.text_reader import get_float, get_formid, get_int, get_str
from ..packages.aliases import master_records

#: FO3/FNV Rad Level, and the MGEF flag Detrimental.
_AV_RAD_LEVEL, _DETRIMENTAL = 54, 0x04

#: CELL DATA flags: Interior, Has Water.
_INTERIOR, _HAS_WATER = 0x01, 0x02

#: Fallout3.exe's water multipliers; a plugin's GMST overrides them.
WATER_SETTINGS = {'fSwimRadiationDamageMult': 0.5, 'fWadeRadiationDamageMult': 0.1}


def _water_rules() -> tuple:
    """world's cell_water_height and cell_water_type, imported here: world imports this module back.

    See: docs/commentary/tes_runtime_radiation.md#water
    """
    from ..record_types.world import cell_water_height, cell_water_type
    return cell_water_height, cell_water_type


def _rows(by_type: dict, master_export, sig: str) -> list:
    """`sig`'s records: the masters', then this plugin's own (an override wins by coming last)."""
    return [r for _, r in master_records(master_export, sig)] + list(by_type.get(sig, ()))


def _spell_rads(by_type: dict, master_export) -> dict:
    """{SPEL FormID: rads per second} over each spell's detrimental Rad Level effects."""
    detrimental = {get_str(r, 'EditorID') for r in _rows(by_type, master_export, 'MGEF')
                   if get_int(r, 'DATA.Flags') & _DETRIMENTAL}
    rads = {}
    for spell in _rows(by_type, master_export, 'SPEL'):
        total = sum(get_int(spell, f'Effect[{i}].Magnitude') for i in range(get_int(spell, 'EffectCount'))
                    if get_int(spell, f'Effect[{i}].ActorValue', -1) == _AV_RAD_LEVEL
                    and get_str(spell, f'Effect[{i}].EFID') in detrimental)
        rads[get_formid(spell, 'FormID')] = total
    return rads


def water_rads(by_type: dict, master_export) -> dict:
    """{WATR FormID: rads per second at full immersion} of every water whose actor effect irradiates."""
    spells = _spell_rads(by_type, master_export)
    waters = {get_formid(w, 'FormID'): spells.get(get_formid(w, 'XNAM.ActorEffect'), 0)
              for w in _rows(by_type, master_export, 'WATR')}
    return {fid: rads for fid, rads in waters.items() if rads > 0}


def _worlds(by_type: dict, master_export) -> dict:
    """{WRLD FormID: record} of the masters' and this plugin's worldspaces."""
    return {get_formid(w, 'FormID'): w for w in _rows(by_type, master_export, 'WRLD')}


def world_rows(worlds: dict, rads: dict, form) -> list:
    """Each worldspace whose default water irradiates: its rads and default water height."""
    height = _water_rules()[0]
    return [{**form(fid), 'rads': rads[get_formid(w, 'NAM2.Water')], 'height': height({}, w)}
            for fid, w in worlds.items() if get_formid(w, 'NAM2.Water') in rads]


def _cell_row(cell: dict, worlds: dict, world_water: dict, rads: dict) -> 'tuple | None':
    """(rads, water height) of a cell that sets its own water, or None when it takes its worldspace's as is.

    An interior's water is its own; an exterior's differs from its worldspace's only with its own type or
    height, and a safe type over a radioactive worldspace's is kept as 0 rads.
    """
    flags = get_int(cell, 'DATA.Flags')
    interior = bool(flags & _INTERIOR)
    own_height = -1e9 < get_float(cell, 'XCLW.WaterHeight', -2e9) < 1e9
    if interior and not flags & _HAS_WATER:
        return None
    if not interior and not get_formid(cell, 'XCWT.Water') and not own_height:
        return None
    cell_water_height, cell_water_type = _water_rules()
    water = cell_water_type(cell, world_water)
    world = worlds.get(get_formid(cell, 'ParentWRLD'))
    world_rads = rads.get(world_water.get(get_formid(cell, 'ParentWRLD')), 0)
    if not rads.get(water) and not world_rads:
        return None
    return rads.get(water, 0), cell_water_height(cell, world)


def cell_rows(by_type: dict, worlds: dict, rads: dict, form) -> list:
    """Each of this plugin's cells whose water differs from its worldspace's and irradiates or shields."""
    world_water = {fid: get_formid(w, 'NAM2.Water') for fid, w in worlds.items()}
    rows = []
    for cell in by_type.get('CELL', ()):
        row = _cell_row(cell, worlds, world_water, rads)
        if row:
            rows.append({**form(get_formid(cell, 'FormID')), 'rads': row[0], 'height': row[1]})
    return rows


def _volume_bases(by_type: dict, master_export, rads: dict) -> dict:
    """{PWAT FormID: (rads, bounds)} of each placeable water whose water irradiates."""
    bases = {}
    for rec in _rows(by_type, master_export, 'PWAT'):
        water = get_formid(rec, 'DNAM.Water')
        if water in rads:
            bounds = [get_float(rec, f'OBND.{axis}') for axis in ('X1', 'Y1', 'Z1', 'X2', 'Y2', 'Z2')]
            bases[get_formid(rec, 'FormID')] = (rads[water], bounds)
    return bases


def volume_rows(by_type: dict, master_export, rads: dict, form) -> list:
    """Each of this plugin's placed water volumes that irradiates: its rads and its box, scaled."""
    bases = _volume_bases(by_type, master_export, rads)
    rows = []
    for ref in by_type.get('REFR', ()):
        base = bases.get(get_formid(ref, 'NAME'))
        if base:
            scale = get_float(ref, 'XSCL.Scale', 1.0)
            rows.append({**form(get_formid(ref, 'FormID')), 'rads': base[0], 'box': [b * scale for b in base[1]]})
    return rows


def water_sidecar(by_type: dict, master_export, settings: dict, form) -> dict:
    """The `water` part of the radiation sidecar: the multipliers, and each worldspace, cell and placed
    volume whose water irradiates."""
    rads = water_rads(by_type, master_export)
    worlds = _worlds(by_type, master_export)
    return {'swim': settings['fSwimRadiationDamageMult'], 'wade': settings['fWadeRadiationDamageMult'],
            'worlds': world_rows({get_formid(w, 'FormID'): w for w in by_type.get('WRLD', ())}, rads, form),
            'cells': cell_rows(by_type, worlds, rads, form),
            'volumes': volume_rows(by_type, master_export, rads, form)}
