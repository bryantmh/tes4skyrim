"""Items that move a custom skill: skill books, and magic effects that raise
or lower one for their duration (FO3/FNV magazines, chems, apparel).

Skyrim has no actor value for a custom skill, so the converted book teaches
nothing and the converted effect touches no actor value; MorrowindRuntime
reads the `book.<skill>`, `fortify.<skill>` and `damage.<skill>` rows written
here and applies them itself.

See: docs/commentary/tes_runtime_custom_skills.md#books-and-effects
"""

from ..base.owned_records import owner_row
from ..base.text_reader import get_formid, get_int
from ..record_types.magic import source_record
from ..record_types.world_falloutnv import is_fallout_source
from .stat_factions import FALLOUT_SKILL_AVS

#: FO3/FNV skill actor values start here; BOOK DATA.Teaches is the 0-based skill index (xEdit wbSkillEnum).
FALLOUT_SKILL_AV_BASE = 32
#: TES3 skill index of Unarmored, as the Morrowind export's BOOK DATA.Skill carries it.
_TES3_UNARMORED = 17
#: FO3/FNV MGEF DATA flag Detrimental (xEdit wbMagicEffectFlags): the effect lowers its actor value.
_DETRIMENTAL = 0x4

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


def reset_skill_effects() -> None:
    """Forget the effects noted for the previous plugin."""
    _effects.clear()


def custom_skill_item_rows(books: list, plugin: str, masters: list) -> list:
    """`book.<skill>`, `fortify.<skill>` and `damage.<skill>` rows: Plugin|FormID."""
    rows = [owner_row(f'book.{skill.lower()}', get_formid(rec, 'FormID'), plugin, masters)
            for rec in books if (skill := book_custom_skill(rec))]
    return rows + [owner_row(f'{kind}.{skill.lower()}', fid, plugin, masters)
                   for fid, (skill, kind) in sorted(_effects.items())]
