"""FO3/FNV magic effects: the archetype and actor value each MGEF authors, as Skyrim's.

TES4 names an attribute or skill on each item's effect; Fallout names it on the MGEF, as Skyrim does. A value
Skyrim has is moved by the matching archetype. SPECIAL and the custom skills are script effects the runtime reads,
and so is a value neither has, since the engine moves Health for an effect that names no value.

See: docs/commentary/tes5_import_magic.md#fallout-values
"""

from ..actors import radiation_falloutnv
from ..actors.special_falloutnv import SPECIAL_AVS, SPECIAL_SCALE
from ..actors.stat_factions import FALLOUT_SKILL_AVS
from ..base.conditions_falloutnv import FALLOUT_AV_TO_TES5, FALLOUT_CONDITION_AVS
from ..base.text_reader import get_int, get_str
from ..base.writer import pack_subrecord
from .equipment_falloutnv import SKYRIM_PERCENT_PER_POINT
from .magic import (A_LIGHT, A_PARALYSIS, A_PEAK_VALUE_MODIFIER, A_SCRIPT, A_SLOW_TIME, A_VALUE_MODIFIER,
                    AV_INVISIBILITY, AV_NONE, AV_PARALYSIS, AV_STAMINA, code_to_fid, source_record)
from .world_falloutnv import is_fallout_source

#: FO3/FNV MGEF archetypes that heal limbs: a Stimpak heals Health with them, a Doctor's Bag them alone.
_STIMPAK, _LIMB_CONDITION = 34, 35

#: FO3/FNV MGEF archetypes that move the authored value: Value Modifier and Stimpak.
_VALUE_ARCHETYPES = (0, _STIMPAK)

#: Its other archetypes with a Skyrim twin: Invisibility, Light, Paralysis -> (TES5 archetype, actor value).
_TWINS = {12: (A_PEAK_VALUE_MODIFIER, AV_INVISIBILITY), 13: (A_LIGHT, AV_NONE), 24: (A_PARALYSIS, AV_PARALYSIS)}

#: FO3/FNV MGEF DATA flags Recover and Detrimental.
_RECOVER, _DETRIMENTAL = 0x2, 0x4

#: FO3/FNV actor value Damage Resistance: a percentage, where Skyrim's is an armor rating.
_AV_DAMAGE_RESISTANCE = 18

#: Values only an effect moves: Action Points and Fatigue are spent as Skyrim's Stamina is.
_EFFECT_AVS = {12: AV_STAMINA, 22: AV_STAMINA}

#: FO3/FNV actor value Turbo, and fTurboTimeMultiplier, the pace of time while it is above 0 (FalloutNV.exe 0x1021f44).
_AV_TURBO, _TURBO_TIME = 51, 0.35

#: FO3/FNV actor value Damage Threshold, and the index the runtime sums its effects by.
_AV_DAMAGE_THRESHOLD, _THRESHOLD_INDEX = 76, 1001

#: FO3/FNV actor value Ignore Crippled Limbs, and the index the runtime reads its effects by.
_AV_IGNORE_CRIPPLED, _IGNORE_CRIPPLED_INDEX = 72, 1002

#: Actor value -> the runtime index of an effect that moves it.
_SUMMED = {_AV_DAMAGE_THRESHOLD: _THRESHOLD_INDEX, _AV_IGNORE_CRIPPLED: _IGNORE_CRIPPLED_INDEX}

#: (Recover, Detrimental) -> the TES3 attribute effect the runtime runs it as: Fortify, Drain, Restore, Damage.
_ATTRIBUTE_EFFECT = {(True, False): 79, (True, True): 17, (False, False): 74, (False, True): 22}


def fallout_effect(rec: dict) -> 'tuple | None':
    """(TES5 archetype, actor value) of a FO3/FNV MGEF, or None for another game's."""
    archetype = get_int(rec, 'DATA.Archetype', -1)
    if archetype < 0 or not is_fallout_source():
        return None
    if archetype not in _VALUE_ARCHETYPES:
        return _TWINS.get(archetype, (A_SCRIPT, AV_NONE))
    value = get_int(rec, 'DATA.ActorValue', -1)
    if value == _AV_TURBO:
        return A_SLOW_TIME, AV_NONE
    native = AV_NONE if value in FALLOUT_SKILL_AVS else FALLOUT_CONDITION_AVS.get(value, _EFFECT_AVS.get(value, AV_NONE))
    if native == AV_NONE:
        return A_SCRIPT, AV_NONE
    lasting = get_int(rec, 'DATA.Flags') & _RECOVER
    return A_PEAK_VALUE_MODIFIER if lasting else A_VALUE_MODIFIER, native


def limb_vmad(rec: dict) -> bytes:
    """The VMAD that has a FO3/FNV Stimpak or limb medicine heal limbs; b'' for any other effect.

    See: docs/commentary/tes_runtime_limbs.md#medicine
    """
    from script_convert.pipeline import build_vmad_object_script
    if get_int(rec, 'DATA.Archetype', -1) not in (_STIMPAK, _LIMB_CONDITION) or not is_fallout_source():
        return b''
    return pack_subrecord('VMAD', build_vmad_object_script('TES4_LimbEffect', None))


def effect_duration(code: str, duration: int, cast: int) -> int:
    """An entry's seconds: at least 1 for a cast limb medicine or radiation effect, whose script reads its magnitude."""
    medicine = is_fallout_source() and get_int(source_record(code_to_fid.get(code, 0)) or {}, 'DATA.Archetype', -1) in (
        _STIMPAK, _LIMB_CONDITION)
    return max(duration, 1) if cast and medicine else radiation_falloutnv.effect_duration(code, duration, cast)


def fallout_resist(rec: dict) -> int:
    """The TES5 actor value that resists a FO3/FNV MGEF: a percentage in both games, so never Damage Resistance."""
    value = get_int(rec, 'DATA.ResistValue', -1)
    return AV_NONE if value == _AV_DAMAGE_RESISTANCE else FALLOUT_AV_TO_TES5.get(value, AV_NONE)


def _moved_value(rec: 'dict | None') -> int:
    """The authored actor value a FO3/FNV value effect moves, or -1."""
    if not rec or not is_fallout_source() or get_int(rec, 'DATA.Archetype', -1) not in _VALUE_ARCHETYPES:
        return -1
    return get_int(rec, 'DATA.ActorValue', -1)


def magnitude_scale(code: str) -> float:
    """What an item's authored magnitude of the effect named `code` is multiplied by.

    A SPECIAL point is ten attribute points; a percent of Damage Resistance is the armor rating that stops as much.
    Slow Time's magnitude is the pace of time.
    """
    value = _moved_value(source_record(code_to_fid.get(code, 0)))
    if value in SPECIAL_AVS:
        return SPECIAL_SCALE
    if value == _AV_TURBO:
        return _TURBO_TIME
    return 1 / SKYRIM_PERCENT_PER_POINT if value == _AV_DAMAGE_RESISTANCE else 1


def special_effects(effects) -> dict:
    """{EditorID: table value} of each effect among the source MGEF records `effects` that the runtime sums:
    `TES3 effect:attribute` for SPECIAL, its own index for the other values the runtime reads."""
    rows = {}
    for rec in effects:
        if _moved_value(rec) in _SUMMED:
            rows[get_str(rec, 'EditorID')] = str(_SUMMED[_moved_value(rec)])
        attribute = SPECIAL_AVS.get(_moved_value(rec))
        if attribute is not None:
            flags = get_int(rec, 'DATA.Flags')
            kind = _ATTRIBUTE_EFFECT[bool(flags & _RECOVER), bool(flags & _DETRIMENTAL)]
            rows[get_str(rec, 'EditorID')] = f'{kind}:{attribute}'
    return rows
