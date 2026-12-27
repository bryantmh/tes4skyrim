"""The NPCs a conversation alias can hold, and what each fixes about a condition.

Every converted NPC_ that is placed or levelled and speaks with a converted
race voice is one bit of a mask.  Identity, faction, race, sex, class and voice
type are fixed per NPC, so an atom testing one of them on the speaker is a
known bitmask; every other atom is free and can come out either way.

See: docs/commentary/tes5_import_ambient_conversations.md#existence-conditions
"""

from collections import namedtuple

from ...base.equivalents import RACE_MAP
from ...base.text_reader import get_formid, get_int
from ...record_types.actor_common import resolve_npc_race
from ...record_types.crime import crime_faction
from .lines import raw_fid
from .logic import comparison, compare, func_of, is_tautology, params_of

Npc = namedtuple('Npc', 'base factions race sex klass vtyp')

#: The ten playable Skyrim races every converted humanoid maps onto.
PLAYABLE_RACES = frozenset(RACE_MAP[k] for k in (
    'Argonian', 'Breton', 'DarkElf', 'HighElf', 'Imperial', 'Khajiit', 'Nord',
    'Orc', 'Redguard', 'WoodElf'))

#: TES5 functions fixed per NPC.
FUNC_GET_IS_ID, FUNC_GET_IN_FACTION, FUNC_GET_FACTION_RANK = 72, 71, 73
FUNC_GET_IS_RACE, FUNC_GET_IS_SEX, FUNC_GET_IS_CLASS = 69, 70, 68
FUNC_GET_IS_PLAYABLE_RACE, FUNC_GET_IS_VOICE_TYPE = 254, 426


#: Fixed function -> what it returns for (npc, param1).
FIXED_VALUE = {
    FUNC_GET_IS_ID: lambda npc, p: float(npc.base == p),
    FUNC_GET_IN_FACTION: lambda npc, p: float(p in npc.factions),
    FUNC_GET_FACTION_RANK: lambda npc, p: float(npc.factions.get(p, -1)),
    FUNC_GET_IS_RACE: lambda npc, p: float(npc.race == p),
    FUNC_GET_IS_SEX: lambda npc, p: float(npc.sex == p),
    FUNC_GET_IS_CLASS: lambda npc, p: float(npc.klass == p),
    FUNC_GET_IS_PLAYABLE_RACE: lambda npc, p: float(npc.race in PLAYABLE_RACES),
    FUNC_GET_IS_VOICE_TYPE: lambda npc, p: float(npc.vtyp == p),
}


def _placed_bases(records: dict) -> set:
    """Raw base FormIDs that are placed (ACHR) or listed in a levelled list (LVLC)."""
    out = {raw_fid(r, 'NAME') for r in records.get('ACHR', [])}
    for lvl in records.get('LVLC', []):
        i = 0
        while f'Entry[{i}].FormID' in lvl:
            out.add(raw_fid(lvl, f'Entry[{i}].FormID'))
            i += 1
    return out


def _factions(rec: dict, base: int) -> dict:
    """{faction FormID: rank} of a converted NPC, its crime faction included."""
    out = {}
    for i in range(get_int(rec, 'FactionCount')):
        fid = get_formid(rec, f'Faction[{i}].FormID')
        if fid:
            out[fid] = get_int(rec, f'Faction[{i}].Rank')
    realm = crime_faction(base)
    if realm:
        out.setdefault(realm, 0)
    return out


class People:
    """The speaking NPC population as bit positions, with per-atom truth masks."""

    def __init__(self, records: dict, npc_to_vtyp: dict, voices: set):
        """Collect every placed or levelled NPC_ whose voice type is in `voices`."""
        placed = _placed_bases(records)
        self.npcs = []
        for rec in records.get('NPC_', []):
            base = get_formid(rec, 'FormID')
            vtyp = npc_to_vtyp.get(base)
            if vtyp not in voices or raw_fid(rec, 'FormID') not in placed:
                continue
            _edid, race, gender = resolve_npc_race(rec)
            self.npcs.append(Npc(base, _factions(rec, base), race,
                                 int(gender == 'Female'),
                                 get_formid(rec, 'CNAM.Class'), vtyp))
        self.all = (1 << len(self.npcs)) - 1
        self._truth = {}
        self._voices = {}
        self._falsifiers = {}

    def truth(self, atom) -> 'int | None':
        """Bitmask of NPCs for which a speaker atom is true; None when not fixed."""
        key = (atom.ctda, atom.role)
        if key not in self._truth:
            fixed = atom.role == 'self' and comparison(atom)[1] is not None
            self._truth[key] = self._scan(atom) if fixed else None
        return self._truth[key]

    def _scan(self, atom) -> 'int | None':
        """Evaluate one atom over every NPC."""
        value = FIXED_VALUE.get(func_of(atom))
        if value is None:
            return None
        param = params_of(atom)[0]
        op, comp = comparison(atom)
        mask = 0
        for i, npc in enumerate(self.npcs):
            if compare(op, value(npc, param), comp):
                mask |= 1 << i
        return mask

    def falsifiers(self, clause, mask: int, exact: bool = True) -> int:
        """NPCs of `mask` that can make every atom of an OR clause false.

        Inexact treats every atom not fixed per NPC as able to hold, so only
        clauses over NPC attributes survive.
        """
        key = (clause, mask, exact)
        found = self._falsifiers.get(key)
        if found is None:
            found = self._falsify(clause, mask, exact)
            self._falsifiers[key] = found
        return found

    def _falsify(self, clause, mask: int, exact: bool) -> int:
        """`falsifiers` without the cache."""
        free = []
        for atom in clause:
            true = self.truth(atom)
            if true is None:
                if not exact:
                    return 0
                free.append(atom)
            else:
                mask &= ~true
            if not mask:
                return 0
        return 0 if free and is_tautology(free) else mask

    def restrict(self, mask: int, clauses) -> int:
        """The NPCs of `mask` for which no clause is certainly false."""
        for clause in clauses:
            dead = mask
            for atom in clause:
                true = self.truth(atom)
                dead &= 0 if true is None else ~true
            mask &= ~dead
        return mask

    def voice_classes(self, mask: int) -> dict:
        """{voice type FormID: mask of its NPCs} within `mask`."""
        if not self._voices:
            for i, npc in enumerate(self.npcs):
                self._voices[npc.vtyp] = self._voices.get(npc.vtyp, 0) | (1 << i)
        return {vtyp: speakers & mask for vtyp, speakers in self._voices.items() if speakers & mask}

    def members(self, mask: int) -> list:
        """The Npc tuples of a mask, in index order."""
        return [npc for i, npc in enumerate(self.npcs) if mask >> i & 1]
