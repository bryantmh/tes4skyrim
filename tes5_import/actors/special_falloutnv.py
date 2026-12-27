"""FO3/FNV S.P.E.C.I.A.L. read through the eight attributes every converted game shares.

A Fallout character has no SPECIAL of its own. Its attributes are the
Morrowind ones, and Fallout content reads them on Fallout's scale: 1-10 is
0-100, so a stat is its attribute's tenth. Charisma reads Personality;
Perception is cut and reads Agility.

See: docs/plans/character_sheet.md#special
"""

from ..base.text_reader import get_int
from .karma_falloutnv import global_values

#: FO3/FNV SPECIAL actor value -> the attribute (TES3/TES4 index) it reads.
SPECIAL_AVS = {5: 0, 6: 3, 7: 5, 8: 6, 9: 1, 10: 3, 11: 7}

#: FO3/FNV SPECIAL name (lowercase) -> the attribute it reads.
SPECIAL_NAMES = {'strength': 'Strength', 'perception': 'Agility', 'endurance': 'Endurance',
                 'charisma': 'Personality', 'intelligence': 'Intelligence', 'agility': 'Agility',
                 'luck': 'Luck'}

#: Attribute points per SPECIAL point.
SPECIAL_SCALE = 10

#: Each attribute a Fallout record authors, by index, and the DATA field it comes from.
_DATA_FIELDS = {0: 'Strength', 1: 'Intelligence', 3: 'Agility', 5: 'Endurance', 6: 'Charisma', 7: 'Luck'}

#: Every attribute of a Fallout character before its attribute screen: 8 × 40, plus the screen's 10 free points, is 330.
START_ATTRIBUTE = 40

#: Skill actor value -> governing SPECIAL actor value: FalloutNV.exe's table at 0x0119B144, the same in Fallout3.exe.
_GOVERNING = {34: 6, 35: 6, 36: 6, 37: 9, 38: 5, 39: 9, 40: 9, 41: 10, 42: 10, 43: 8}

#: TES3 skill a Skyrim skill is governed through (MorrowindRuntime's kTracked) -> the Fallout skill folded into it.
_FOLDED_SKILLS = {5: 38, 23: 41, 18: 36, 1: 39, 25: 43, 19: 42}

#: Custom skill -> the Fallout skill whose governing attribute it keeps.
_CUSTOM_SKILLS = {'guns': 41, 'energyweapons': 34, 'explosives': 35, 'science': 40, 'medicine': 37}


#: GLOB record flag Constant: no script changes its value.
_CONSTANT = 0x40

#: This run's {output FormID: value} of every Constant global, a master's included.
_constants: dict = {}


def index_constant_globals(by_type: dict, master_export: dict) -> None:
    """Record this run's Constant globals, which a SPECIAL check may compare against."""
    _constants.clear()
    _constants.update(global_values(by_type, master_export, _CONSTANT))


def constant_global(fid: int) -> 'float | None':
    """The value of Constant global `fid` (its output FormID), or None for any other."""
    return _constants.get(fid)


def governing_attribute(skill_av: int) -> int:
    """The attribute a FO3/FNV skill's governing SPECIAL reads."""
    return SPECIAL_AVS[_GOVERNING[skill_av]]


def skill_rows() -> list:
    """SKIL.txt rows `tes3=attribute|-1|0,0` for the Skyrim skills Fallout's fold into."""
    return [f'{tes3}={governing_attribute(av)}|-1|0,0' for tes3, av in sorted(_FOLDED_SKILLS.items())]


def custom_governing_rows() -> list:
    """`govern.<skill>=attribute` for each custom skill."""
    return [f'govern.{skill}={governing_attribute(av)}' for skill, av in sorted(_CUSTOM_SKILLS.items())]


def attribute_ranks(rec: dict, factions: dict) -> list:
    """[(faction, rank)] for a FO3/FNV NPC_'s or creature's authored SPECIAL, on the attribute scale."""
    return [(factions[index], max(0, min(get_int(rec, f'DATA.{field}') * SPECIAL_SCALE, 127)))
            for index, field in _DATA_FIELDS.items() if index in factions]
