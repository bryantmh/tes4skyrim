"""Every converted actor's TES4 attributes and kept skills, as hidden faction ranks.

Skyrim has no attribute actor values. Each attribute, and each skill the sheet
keeps (Athletics, Hand-to-Hand, Acrobatics), is a hidden conversion-owned
faction; a converted NPC_ or creature joins each at its authored value, so a
dialogue condition reads it with GetFactionRank and a script with
Get/SetFactionRank, with or without MorrowindRuntime. Factions never make
their members allies: 200 of Skyrim.esm's 1,084 factions list themselves as
Ally because membership alone does not.

A FO3/FNV source keeps its custom skills the same way (Guns, Energy Weapons,
Explosives, Science, Medicine), and the player joins them too: MorrowindRuntime holds the player's rank
at its skill. Its actors join the attribute factions at their SPECIAL × 10.

See: docs/commentary/morrowind_runtime.md#npc-attributes
See: docs/commentary/tes_runtime_custom_skills.md#design
"""

from ..base.owned_records import (TES4_ATTRIBUTE_NAMES, adopt_or_write, hidden_faction,
                                  owner_row)
from ..base.text_reader import get_int
from .karma_falloutnv import karma_memberships
from .special_falloutnv import attribute_ranks

#: The kept skills by TES4 actor value, as NPC_ DATA names them.
KEPT_SKILLS = {13: 'Athletics', 17: 'HandToHand', 26: 'Acrobatics'}

#: TES4 actor value -> its faction's EditorID: the eight attributes, then the kept skills.
STAT_FACTIONS = {**{av: f'TES4Attribute{name}' for av, name in enumerate(TES4_ATTRIBUTE_NAMES)},
                 **{av: f'TES4Skill{name}' for av, name in KEPT_SKILLS.items()}}

#: A FO3/FNV custom skill -> the NPC_ DNAM skills it holds (the highest wins).
FALLOUT_SKILLS = {'Science': ('Science',), 'Explosives': ('Explosives',), 'Guns': ('Guns', 'BigGuns'),
                  'EnergyWeapons': ('EnergyWeapons',), 'Medicine': ('Medicine',)}

#: FO3/FNV actor value -> the custom skill it reads: Big Guns, Energy Weapons, Explosives, Medicine, Science, Guns.
FALLOUT_SKILL_AVS = {33: 'Guns', 34: 'EnergyWeapons', 35: 'Explosives', 37: 'Medicine', 40: 'Science', 41: 'Guns'}

#: A faction rank is a signed byte; the few creatures authored above it hold the most it can.
RANK_MAX = 127

#: TES4 actor value -> this run's faction FormID; empty for a source without attributes.
_factions: dict = {}

#: FO3/FNV custom skill -> this run's faction FormID; empty for any other source.
_skill_factions: dict = {}


def skill_faction_edid(skill: str) -> str:
    """The stat faction EditorID of a custom skill."""
    return f'TES4Skill{skill}'


def _adopt(writer, master_index, edid: str) -> int:
    """A master's stat faction of `edid`, else a new hidden one."""
    fid, _written = adopt_or_write(writer, master_index, 'FACT', edid,
                                   lambda new: hidden_faction(new, edid))
    return fid


def create_stat_factions(writer, master_index, wanted: bool, fallout: bool = False) -> dict:
    """{EditorID: FormID} of every stat faction, a master's adopted: the attributes
    when `wanted` or `fallout`, the kept skills when `wanted`, the custom skills when `fallout`."""
    _factions.clear()
    _skill_factions.clear()
    for av, edid in STAT_FACTIONS.items():
        if wanted or (fallout and av < len(TES4_ATTRIBUTE_NAMES)):
            _factions[av] = _adopt(writer, master_index, edid)
    if fallout:
        for skill in FALLOUT_SKILLS:
            _skill_factions[skill] = _adopt(writer, master_index, skill_faction_edid(skill))
    return {**{STAT_FACTIONS[av]: fid for av, fid in _factions.items()},
            **{skill_faction_edid(skill): fid for skill, fid in _skill_factions.items()}}


def stat_faction(av: int) -> int:
    """The faction holding TES4 actor value `av`, or 0."""
    return _factions.get(av, 0)


def fallout_skill_faction(av: int) -> int:
    """The faction holding the custom skill FO3/FNV actor value `av` reads, or 0."""
    return _skill_factions.get(FALLOUT_SKILL_AVS.get(av, ''), 0)


def _fallout_memberships(rec: dict) -> list:
    """[(faction, rank)] for a FO3/FNV NPC_'s custom skills, from its DNAM skill values."""
    return [(fid, max(0, min(max(get_int(rec, f'DNAM.Skill.{name}') for name in FALLOUT_SKILLS[skill]),
                            RANK_MAX)))
            for skill, fid in _skill_factions.items()]


def stat_memberships(rec: dict, creature: bool = False) -> list:
    """[(faction, rank)] for an NPC_'s or creature's authored attributes and FO3/FNV
    karma and, for an NPC_, its kept or custom skills; a creature's skills are its
    specialization's. A FO3/FNV record's attributes are its SPECIAL."""
    if _skill_factions:
        return (attribute_ranks(rec, _factions) + ([] if creature else _fallout_memberships(rec))
                + karma_memberships(rec))
    names = dict(enumerate(TES4_ATTRIBUTE_NAMES))
    if not creature:
        names.update(KEPT_SKILLS)
    ranks = [(_factions[av], max(0, min(get_int(rec, f'DATA.{name}'), RANK_MAX)))
             for av, name in names.items() if av in _factions]
    return ranks + karma_memberships(rec)


def faction_rows(plugin: str, masters: list) -> list:
    """MorrowindRuntime's `faction.<av>=Plugin|FormID` and `skill.<name>=...` rows."""
    return ([owner_row(f'faction.{av}', fid, plugin, masters) for av, fid in sorted(_factions.items())]
            + [owner_row(f'skill.{skill.lower()}', fid, plugin, masters)
               for skill, fid in sorted(_skill_factions.items())])
