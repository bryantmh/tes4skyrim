"""Items that move a custom skill: skill books, and magic effects that raise
or lower one for their duration (FO3/FNV magazines, chems, apparel).

Skyrim has no actor value for a custom skill, so the converted book teaches
nothing and the converted effect touches no actor value; MorrowindRuntime
reads the `book.<skill>`, `fortify.<skill>` and `damage.<skill>` rows written
here and applies them itself.

See: docs/commentary/tes_runtime_custom_skills.md#books-and-effects
"""

from ..base.owned_records import owner_row
from ..base.text_reader import get_formid, get_int, get_str
from ..record_types.addiction_falloutnv import withdrawn_marker
from ..record_types.magic import code_to_fid, source_record
from ..record_types.world_falloutnv import is_fallout_source
from .stat_factions import FALLOUT_SKILL_AVS

#: FO3/FNV skill actor values start here; BOOK DATA.Teaches is the 0-based skill index (xEdit wbSkillEnum).
FALLOUT_SKILL_AV_BASE = 32
#: TES3 skill index of Unarmored, as the Morrowind export's BOOK DATA.Skill carries it.
_TES3_UNARMORED = 17
#: FO3/FNV MGEF DATA flag Detrimental (xEdit wbMagicEffectFlags): the effect lowers its actor value.
_DETRIMENTAL = 0x4

#: FO3/FNV MGEF archetypes Stimpak and Limb Condition, and the actor value Health.
_STIMPAK, _LIMB_CONDITION, _HEALTH = 34, 35, 16
#: FO3/FNV actor values Rad Resistance and Rad Level.
_RADIATION_VALUES = (20, 54)

#: {converted MGEF FormID: (custom skill, 'fortify' or 'damage')} noted while items convert.
_effects: dict = {}


def book_custom_skill(rec: dict) -> str:
    """The custom skill a BOOK teaches, '' for none."""
    if get_int(rec, 'DATA.Skill', -1) == _TES3_UNARMORED:
        return 'Unarmored'
    teaches = get_int(rec, 'DATA.Teaches', -1)
    if teaches < 0 or not is_fallout_source():
        return ''
    return FALLOUT_SKILL_AVS.get(FALLOUT_SKILL_AV_BASE + teaches, '')


def note_skill_effect(fid: int, base_fid: int, effect_av: int) -> None:
    """Remember that converted MGEF `fid` (a copy of `base_fid`) moves the custom skill of `effect_av`."""
    skill = FALLOUT_SKILL_AVS.get(effect_av) if is_fallout_source() else None
    source = source_record(base_fid) if skill else None
    if source is not None and fid:
        kind = 'damage' if get_int(source, 'DATA.Flags') & _DETRIMENTAL else 'fortify'
        _effects[fid] = (skill, kind)


def _healed(rec: dict) -> float:
    """The Health a FO3/FNV ALCH's Stimpak effects restore: the least of its variants, which conditions pick from."""
    healed = []
    for i in range(get_int(rec, 'EffectCount')):
        source = source_record(code_to_fid.get(get_str(rec, f'Effect[{i}].EFID'), 0))
        if source and get_int(source, 'DATA.Archetype', -1) == _STIMPAK and get_int(source, 'DATA.ActorValue') == _HEALTH:
            healed.append(get_int(rec, f'Effect[{i}].Magnitude') * max(1, get_int(rec, f'Effect[{i}].Duration')))
    return min(healed, default=0)


def heal_rows(potions: list, plugin: str, masters: list) -> list:
    """`heal.medicine=Plugin|FormID|<Health>` for each ALCH that heals as a Stimpak does, which trains Medicine."""
    rows = [(get_formid(rec, 'FormID'), _healed(rec)) for rec in potions]
    return [f"{owner_row('heal.medicine', fid, plugin, masters)}|{healed:g}" for fid, healed in rows if healed > 0]


def _sources(rec: dict) -> list:
    """The source MGEF of each effect of an ALCH, None for one that is not found."""
    return [source_record(code_to_fid.get(get_str(rec, f'Effect[{i}].EFID'), 0))
            for i in range(get_int(rec, 'EffectCount'))]


def _fights_radiation(source) -> bool:
    """Whether an effect does nothing but take rads off or resist them."""
    return bool(source) and get_int(source, 'DATA.ActorValue', -1) in _RADIATION_VALUES and not (
        get_int(source, 'DATA.Flags') & _DETRIMENTAL)


def limb_rows(potions: list, plugin: str, masters: list) -> list:
    """`limb.medicine=Plugin|FormID` for each ALCH that heals limbs alone (a Doctor's Bag, Hydra), and
    `radiation.medicine` for each that only fights radiation (RadAway, Rad-X)."""
    rows = []
    for rec in potions:
        sources = _sources(rec)
        if any(source and get_int(source, 'DATA.Archetype', -1) == _LIMB_CONDITION for source in sources):
            rows.append(('limb.medicine', get_formid(rec, 'FormID')))
        elif sources and all(map(_fights_radiation, sources)):
            rows.append(('radiation.medicine', get_formid(rec, 'FormID')))
    return [owner_row(kind, fid, plugin, masters) for kind, fid in sorted(rows)]


def withdrawal_rows(plugin: str, masters: list) -> list:
    """`withdrawal.medicine=Plugin|FormID` of the effect every FO3/FNV withdrawal carries, or no row."""
    marker = withdrawn_marker()
    return [owner_row('withdrawal.medicine', marker, plugin, masters)] if marker else []


def reset_skill_effects() -> None:
    """Forget the effects noted for the previous plugin."""
    _effects.clear()


def custom_skill_item_rows(books: list, plugin: str, masters: list) -> list:
    """`book.<skill>`, `fortify.<skill>` and `damage.<skill>` rows: Plugin|FormID."""
    rows = [owner_row(f'book.{skill.lower()}', get_formid(rec, 'FormID'), plugin, masters)
            for rec in books if (skill := book_custom_skill(rec))]
    return rows + [owner_row(f'{kind}.{skill.lower()}', fid, plugin, masters)
                   for fid, (skill, kind) in sorted(_effects.items())]
