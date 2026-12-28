"""FO3/FNV radiation: the player's rads and rad resistance in globals, each sickness stage an ability.

Skyrim has no Rad Level or Rad Resistance. The player's are the float globals `TES4Rads` and
`TES4RadResist`: an effect on either becomes a Script effect (`TES4_RadiationEffect`) that moves its
global, and converted scripts and conditions read them. A sickness stage (RADS) becomes an ability
named after the stage's spell, cutting max health by the stage's authored Endurance loss times
fAVDHealthEnduranceMult and doing its Health damage. LegacyRuntime adds the stage's ability, applies
placed radiation and shows the meter, from the `<plugin>.radiation.json` sidecar.

See: docs/commentary/tes_runtime_radiation.md#design
"""

import struct

from ..base.owned_records import adopt_or_write, global_record
from ..base.text_reader import get_float, get_formid, get_int, get_str
from ..base.writer import pack_obnd, pack_formid_subrecord, pack_record, pack_string_subrecord, pack_subrecord
from ..packages.aliases import master_records
from ..record_types.sound import get_sndr_for_soun
from .combat_style import game_settings
from .radiation_water_falloutnv import WATER_SETTINGS, water_sidecar

#: The player's rads and rad resistance, float globals.
RADS_GLOBAL = 'TES4Rads'
RESIST_GLOBAL = 'TES4RadResist'
#: The player's radiation exposure, rads per second (GetRadiationLevel), written by LegacyRuntime.
EXPOSURE_GLOBAL = 'TES4RadExposure'

#: FO3/FNV actor values: Rad Resistance, Rad Level, Endurance, Health.
AV_RAD_RESIST, AV_RAD_LEVEL, AV_ENDURANCE, AV_HEALTH = 20, 54, 7, 16

#: The ActiveMagicEffect script every Rad Level or Rad Resistance effect carries.
EFFECT_SCRIPT = 'TES4_RadiationEffect'

#: FO3/FNV MGEF archetype Value Modifier, and its flags Recover and Detrimental.
_VALUE_MODIFIER, _RECOVER, _DETRIMENTAL = 0, 0x02, 0x04

#: Fallout3.exe's defaults of the settings radiation reads. See: docs/commentary/tes_runtime_radiation.md#settings
ENGINE_SETTINGS = {'fRadiationAccumulationRate': 0.01, 'fRadiationDecayRate': 1.0,
                   'fAVDHealthEnduranceMult': 5.0, 'fPlayerMaxResistance': 85.0,
                   'fAVDRadResistEnduranceOffset': -1.0, 'fAVDRadResistEnduranceMult': 2.0}

#: The player's NPC_ record in both games.
PLAYER_NPC = 0x00000007

#: Fallout3.exe's notice texts for a stage change (FNV 0x008c5350); a plugin's GMST overrides them.
NOTICE_TEXTS = {'sRadiationIncrease': 'Your radiation level has increased',
                'sRadiationDecrease': 'Your radiation level has decreased',
                'sRadiationSick': 'You are now sick with',
                'sRadiationNotSick': 'You no longer have radiation sickness',
                'sHUDRads': 'Rads'}

#: The loop the HUD plays while the player stands in radiation (FNV 0x007738c0).
GEIGER_SOUND = 'UIPipBoyRadiationTestLP'

#: Skyrim MGEF: archetype Value Modifier, AV Health, flags Recover and Detrimental.
_TES5_VALUE_MODIFIER, _TES5_HEALTH, _TES5_RECOVER, _TES5_DETRIMENTAL = 0, 24, 0x02, 0x04

#: Skyrim ETYP EitherHand, which vanilla abilities carry; SPIT type Ability, Constant, Self.
_EITHER_HAND, _ABILITY, _CONSTANT, _SELF = 0x00013F44, 4, 0, 0

#: This run's globals ('rads', 'resist'), stages, settings and the plugin's sidecar texts.
_state: dict = {}


# ---------------------------------------------------------------------------
# Effects
# ---------------------------------------------------------------------------

def radiation_av(rec: dict) -> int:
    """The Rad Level or Rad Resistance a FO3/FNV Value Modifier MGEF moves; -1 for any other effect."""
    av = get_int(rec, 'DATA.ActorValue', -1)
    if get_int(rec, 'DATA.Archetype', -1) != _VALUE_MODIFIER or av not in (AV_RAD_LEVEL, AV_RAD_RESIST):
        return -1
    return av


def effect_vmad(rec: dict) -> bytes:
    """The VMAD subrecord of `TES4_RadiationEffect` for a Rad Level or Rad Resistance MGEF; b'' for any other.

    Detrimental adds rads or takes resistance away; Recover gives it back when the effect ends; an
    effect resisted by Rad Resistance is scaled by it. Imported in-function: script_convert.pipeline
    imports stat_access, which imports this module.
    See: docs/commentary/tes_runtime_radiation.md#effects
    """
    from script_convert.pipeline import build_vmad_object_script
    av = radiation_av(rec)
    if av < 0 or not _state.get('rads'):
        return b''
    flags = get_int(rec, 'DATA.Flags')
    harmful = bool(flags & _DETRIMENTAL)
    sign = 1.0 if harmful == (av == AV_RAD_LEVEL) else -1.0
    target = _state['rads'] if av == AV_RAD_LEVEL else _state['resist']
    return pack_subrecord('VMAD', build_vmad_object_script(EFFECT_SCRIPT, {
        'Value': target, 'Resistance': _state['resist']}, {
        'Sign': ('float', sign), 'Recover': ('bool', flags & _RECOVER),
        'Resisted': ('bool', get_int(rec, 'DATA.ResistValue', -1) == AV_RAD_RESIST),
        'MaxResistance': ('float', _state['settings']['fPlayerMaxResistance'])}))


# ---------------------------------------------------------------------------
# Sickness stages
# ---------------------------------------------------------------------------

def _source(by_type: dict, master_export, sig: str) -> list:
    """(FormID, record) of `sig`: the masters', then this plugin's own."""
    return list(master_records(master_export, sig)) + [(get_formid(r, 'FormID'), r) for r in by_type.get(sig, ())]


def _harm(spell: dict, mgef_flags: dict) -> tuple:
    """(Endurance it takes, Health damage it does) over a stage spell's detrimental effects."""
    endurance = damage = 0.0
    for i in range(get_int(spell, 'EffectCount')):
        flags = mgef_flags.get(get_str(spell, f'Effect[{i}].EFID'), 0)
        av, mag = get_int(spell, f'Effect[{i}].ActorValue', -1), get_int(spell, f'Effect[{i}].Magnitude')
        if not flags & _DETRIMENTAL:
            continue
        if av == AV_ENDURANCE:
            endurance += mag
        elif av == AV_HEALTH and not flags & _RECOVER:
            damage += mag
    return endurance, damage


def _healing(spell: dict, mgef_flags: dict) -> tuple:
    """(Health a second it gives back, on which conditions) from a stage spell: Rad Child's regeneration.

    `base.conditions` reads this module's globals, so it is imported here.
    """
    from ..base.conditions import convert_ctda_list
    for i in range(get_int(spell, 'EffectCount')):
        flags = mgef_flags.get(get_str(spell, f'Effect[{i}].EFID'), _DETRIMENTAL)
        if get_int(spell, f'Effect[{i}].ActorValue', -1) == AV_HEALTH and not flags & (_DETRIMENTAL | _RECOVER):
            tests = b''.join(pack_subrecord('CTDA', c) for c in convert_ctda_list(spell, prefix=f'Effect[{i}].'))
            if tests or not get_int(spell, f'Effect[{i}].ConditionCount'):
                return get_int(spell, f'Effect[{i}].Magnitude'), tests
    return 0, b''


def _stage_rows(by_type: dict, master_export) -> list:
    """Each RADS, lowest first: its threshold, EditorID, spell name, the Endurance and Health it takes and `_healing`."""
    spells = dict(_source(by_type, master_export, 'SPEL'))
    mgef_flags = {get_str(r, 'EditorID'): get_int(r, 'DATA.Flags') for _, r in _source(by_type, master_export, 'MGEF')}
    stages = []
    for _, rec in _source(by_type, master_export, 'RADS'):
        spell = spells.get(get_formid(rec, 'DATA.ActorEffect'), {})
        stages.append((get_int(rec, 'DATA.Threshold'), get_str(rec, 'EditorID'), get_str(spell, 'FULL'))
                      + _harm(spell, mgef_flags) + _healing(spell, mgef_flags))
    return sorted(stages)


def _effect_record(fid: int, edid: str, name: str, flags: int) -> bytes:
    """A constant self Value Modifier on Health, named after its stage."""
    data = bytearray(152)
    struct.pack_into('<I', data, 0, flags)
    struct.pack_into('<ii', data, 12, -1, -1)
    struct.pack_into('<Ii', data, 64, _TES5_VALUE_MODIFIER, _TES5_HEALTH)
    struct.pack_into('<II', data, 80, _CONSTANT, _SELF)
    struct.pack_into('<i', data, 88, -1)
    struct.pack_into('<f', data, 104, 1.0)
    struct.pack_into('<f', data, 112, 1.0)
    subs = pack_string_subrecord('EDID', edid) + pack_string_subrecord('FULL', name)
    return pack_record('MGEF', fid, 0, subs + pack_subrecord('DATA', bytes(data)))


def _ability(fid: int, edid: str, name: str, effects: list) -> bytes:
    """A constant self ability carrying `effects`, (MGEF FormID, magnitude, conditions) each."""
    subs = pack_string_subrecord('EDID', edid) + pack_obnd() + pack_string_subrecord('FULL', name)
    subs += pack_subrecord('ETYP', struct.pack('<I', _EITHER_HAND))
    subs += pack_subrecord('SPIT', struct.pack('<IIIfII12x', 0, 0, _ABILITY, 0.0, _CONSTANT, _SELF))
    for effect, magnitude, tests in effects:
        subs += pack_formid_subrecord('EFID', effect)
        subs += pack_subrecord('EFIT', struct.pack('<fII', magnitude, 0, 0)) + tests
    return pack_record('SPEL', fid, 0, subs)


def _write_stage(writer, master_index, stage: tuple, health_per_endurance: float) -> dict:
    """The stage's ability (adopted from a master that has it) as its sidecar entry; {} for a stage that takes nothing."""
    threshold, edid, name, endurance, damage, healing, tests = stage
    penalty = endurance * health_per_endurance
    parts = [(f'TES4RadSickness{edid}', penalty, _TES5_RECOVER | _TES5_DETRIMENTAL, b''),
             (f'TES4RadDamage{edid}', damage, _TES5_DETRIMENTAL, b''), (f'TES4RadHealing{edid}', healing, 0, tests)]
    effects = []
    for effect_edid, magnitude, flags, tests in parts:
        if magnitude > 0:
            fid, _ = adopt_or_write(writer, master_index, 'MGEF', effect_edid,
                                    lambda f, e=effect_edid, fl=flags: _effect_record(f, e, name, fl))
            effects.append((fid, magnitude, tests))
    if not effects:
        return {}
    spell_edid = f'TES4RadStage{edid}'
    spell, _ = adopt_or_write(writer, master_index, 'SPEL', spell_edid,
                              lambda f: _ability(f, spell_edid, name, effects))
    return {'threshold': threshold, 'name': name, 'health': penalty, 'spell': spell}


# ---------------------------------------------------------------------------
# Records and the sidecar
# ---------------------------------------------------------------------------

def _texts(by_type: dict, master_export) -> dict:
    """The notice and meter texts in effect: Fallout3.exe's, then the masters' GMSTs, then this plugin's."""
    out = dict(NOTICE_TEXTS)
    for _, rec in _source(by_type, master_export, 'GMST'):
        if get_str(rec, 'EditorID') in out:
            out[get_str(rec, 'EditorID')] = get_str(rec, 'DATA.Value')
    return out


def create_radiation_records(writer, master_index, by_type: dict, master_export, fallout: bool) -> dict:
    """{EditorID: FormID} of the rads, resistance and exposure globals, a master's adopted; each sickness stage's
    ability is written too. {} for any other source."""
    _state.clear()
    if not fallout:
        return {}
    rads, _ = adopt_or_write(writer, master_index, 'GLOB', RADS_GLOBAL, lambda f: global_record(f, RADS_GLOBAL, 'f'))
    settings = game_settings(by_type, master_export, {**ENGINE_SETTINGS, **WATER_SETTINGS})[0]
    base = base_resistance(by_type, master_export, settings)
    resist, _ = adopt_or_write(writer, master_index, 'GLOB', RESIST_GLOBAL,
                               lambda f: global_record(f, RESIST_GLOBAL, 'f', base))
    exposure, _ = adopt_or_write(writer, master_index, 'GLOB', EXPOSURE_GLOBAL,
                                 lambda f: global_record(f, EXPOSURE_GLOBAL, 'f'))
    _state.update(rads=rads, resist=resist, exposure=exposure, settings=settings, master=master_export,
                  texts=_texts(by_type, master_export),
                  effects={get_str(r, 'EditorID') for _, r in _source(by_type, master_export, 'MGEF')
                           if radiation_av(r) >= 0},
                  levels={get_str(r, 'EditorID') for _, r in _source(by_type, master_export, 'MGEF')
                          if radiation_av(r) == AV_RAD_LEVEL})
    stages = [_write_stage(writer, master_index, stage, settings['fAVDHealthEnduranceMult'])
              for stage in _stage_rows(by_type, master_export)]
    _state['stages'] = [s for s in stages if s]
    return {RADS_GLOBAL: rads, RESIST_GLOBAL: resist, EXPOSURE_GLOBAL: exposure}


def base_resistance(by_type: dict, master_export: dict, settings: dict) -> float:
    """The player's Rad Resistance before any effect: `(Endurance + offset) x mult`, as
    AiFormulas_AVDeriveResistance derives it, from the player's own NPC_ record, the plugin's before a master's."""
    rows = list(by_type.get('NPC_', ())) + [r for _, r in master_records(master_export, 'NPC_')]
    player = next((r for r in rows if get_formid(r, 'FormID') & 0x00FFFFFF == PLAYER_NPC), None)
    if player is None or get_str(player, 'DATA.Endurance') == '':
        return 0.0
    endurance = get_float(player, 'DATA.Endurance')
    return max(0.0, (endurance + settings['fAVDRadResistEnduranceOffset']) * settings['fAVDRadResistEnduranceMult'])


def exposure_global() -> int:
    """The player's exposure global this run (GetRadiationLevel), 0 when the run made none."""
    return _state.get('exposure', 0)


def effect_duration(code: str, duration: int, cast: int) -> int:
    """An entry's seconds: at least 1 for a non-Constant (`cast` 0) rad effect.

    See: docs/commentary/tes_runtime_radiation.md#effects
    """
    return max(duration, 1) if cast and code in _state.get('effects', ()) else duration


def moves_rad_level(code: str) -> bool:
    """Whether MGEF `code` (its EditorID) moves the player's rads."""
    return code in _state.get('levels', ())


def radiation_global(actor_value: int) -> int:
    """The player's global for FO3/FNV Rad Level or Rad Resistance this run; 0 for any other actor value."""
    return _state.get({AV_RAD_LEVEL: 'rads', AV_RAD_RESIST: 'resist'}.get(actor_value), 0)


def _markers(by_type: dict) -> list:
    """(FormID, rads per second, radius) of each placed reference giving off radiation."""
    return [(get_formid(r, 'FormID'), get_float(r, 'XRAD.Radiation'), get_float(r, 'XRDS.Radius'))
            for r in by_type.get('REFR', ()) if get_float(r, 'XRAD.Radiation') > 0 and get_float(r, 'XRDS.Radius') > 0]


def _geiger(by_type: dict) -> int:
    """The SNDR of this plugin's Geiger loop, 0 when it has none."""
    for rec in by_type.get('SOUN', ()):
        if get_str(rec, 'EditorID') == GEIGER_SOUND:
            return get_sndr_for_soun(get_formid(rec, 'FormID'))
    return 0


def radiation_sidecar(by_type: dict, form) -> dict:
    """The `radiation` sidecar's body: globals, settings, stages, placed radiation, radioactive water, texts
    and the Geiger loop, each form as `form(fid)`; {} when this run made no radiation records.

    See: docs/commentary/tes_runtime_radiation.md#sidecar
    """
    if not _state:
        return {}
    s = _state['settings']
    geiger = _geiger(by_type)
    return {'rads': form(_state['rads']), 'resist': form(_state['resist']), 'exposure': form(_state['exposure']),
            'accumulation': s['fRadiationAccumulationRate'], 'decay': s['fRadiationDecayRate'],
            'max_resist': s['fPlayerMaxResistance'], 'texts': _state['texts'],
            'stages': [{**st, 'spell': form(st['spell'])} for st in _state['stages']],
            'markers': [{**form(fid), 'level': level, 'radius': radius} for fid, level, radius in _markers(by_type)],
            'geiger': form(geiger) if geiger else None,
            'water': water_sidecar(by_type, _state['master'], s, form)}
