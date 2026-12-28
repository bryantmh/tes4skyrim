"""FO3/FNV `GetWeaponAnimType`: the number both games' scripts tell a weapon's kind by, kept as a keyword.

See: docs/commentary/script_convert.md#weapon-anim-type
"""

from ..base.owned_records import adopt_or_write
from .common import get_int, pack_record, pack_string_subrecord

#: DNAM anim type (0 hand to hand .. 13 thrown) -> what GetWeaponAnimType answers (FalloutNV.exe 0x0118a838).
_ANSWERS = (1, 2, 3, 4, 4, 5, 6, 5, 7, 8, 9, 10, 11, 9)

#: This run's {answer: its keyword's FormID}.
_keywords: dict = {}


def create_anim_keywords(writer, master_index, fallout: bool) -> None:
    """Write the keyword of every answer, a master's adopted; none outside FO3/FNV."""
    _keywords.clear()
    for answer in sorted(set(_ANSWERS)) if fallout else ():
        edid = f'TES4WeaponAnim{answer}'
        _keywords[answer] = adopt_or_write(
            writer, master_index, 'KYWD', edid,
            lambda fid, name=edid: pack_record('KYWD', fid, 0, pack_string_subrecord('EDID', name)))[0]


def anim_keywords(rec: dict) -> list:
    """The keyword of a WEAP's anim type, in a list; empty outside FO3/FNV."""
    kind = get_int(rec, 'DNAM.FalloutAnimType', -1)
    return [_keywords[_ANSWERS[kind]]] if _keywords and 0 <= kind < len(_ANSWERS) else []
