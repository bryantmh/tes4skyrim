"""A line's TES4 conditions as TES5 OR groups, with what is constant resolved at build time.

Both actors are NPCs and no relationship record exists, so `GetIsID(player)`
is false, `GetDead` is 0 and `GetDisposition` is 50.  A pairing variable is read from the
path's own state; any other script variable, an actor value, or a function
with no TES5 form makes the whole line unusable rather than looser.
`GetPlayerInSEWorld` becomes membership in the speaker's bounty-realm faction.

See: docs/commentary/tes5_import_ambient_conversations.md#condition-translation
"""

import struct

from ...base.cell_family import expand_cell_families, or_groups
from ...base.conditions import convert_ctda
from .lines import ctda_fields
from .logic import CTDA_OR, compare, make_atom

#: TES4 functions resolved or refused before conversion.
FUNC_GET_ACTOR_VALUE, FUNC_GET_DEAD, FUNC_GET_SCRIPT_VARIABLE = 14, 46, 53
FUNC_GET_FACTION_RANK_DIFFERENCE, FUNC_GET_IS_ID = 60, 72
FUNC_GET_DISPOSITION, FUNC_GET_QUEST_VARIABLE = 76, 79
FUNC_GET_BASE_ACTOR_VALUE, FUNC_GET_PLAYER_IN_SE_WORLD = 277, 365

#: TES4 functions whose line is unusable for two NPCs.
_REFUSED = frozenset({FUNC_GET_ACTOR_VALUE, FUNC_GET_SCRIPT_VARIABLE,
                      FUNC_GET_FACTION_RANK_DIFFERENCE, FUNC_GET_BASE_ACTOR_VALUE})

#: The player's base and reference; neither conversation actor is ever the player.
_PLAYER_FIDS = frozenset({0x00000007, 0x00000014})

#: Oblivion's default disposition, which every NPC pair keeps with no relationship record.
DISPOSITION = 50.0

#: TES5 GetInFaction.
FUNC_GET_IN_FACTION = 71

#: Marker for a line no NPC pair can ever use.
REFUSE = 'refuse'


class Translator:
    """Translate lines under a path's pairing-variable state, caching by what they read.

    `realm` is the FormID of the bounty-realm faction behind a
    SetPlayerInSEWorld border, 0 when the plugin has none.
    """

    def __init__(self, graph, offset: int, realm: int):
        """Bind the graph, the load-order offset and the second realm's faction."""
        self.graph = graph
        self.offset = offset
        self.realm = realm
        self._cache = {}

    def groups(self, line, state: dict) -> 'tuple | None':
        """The line's conditions as OR groups (frozensets of atoms), None when unusable."""
        key = self.state_read(line, state)
        if key not in self._cache:
            self._cache[key] = self._translate(line, dict(key[1]))
        return self._cache[key]

    def state_read(self, line, state: dict) -> tuple:
        """(line FormID, the part of `state` the line tests): equal keys mean equal conditions."""
        return line.fid, tuple(sorted((v, state.get(v, 0)) for v, _t, _c in self.graph.reads(line)))

    def _translate(self, line, state: dict) -> 'tuple | None':
        """Resolve, convert and expand one line's conditions."""
        pairs, group = [], []
        for raw in line.conds:
            outcome = self._resolve(raw, state)
            if outcome is REFUSE:
                return None
            group.append(outcome)
            if not raw[0] & CTDA_OR:
                if not _close_group(group, pairs):
                    return None
                group = []
        if group and not _close_group(group, pairs):
            return None
        clauses = or_groups(expand_cell_families(pairs))
        return tuple(frozenset(make_atom(c, s) for c, s in g) for g in clauses)

    def _resolve(self, raw: bytes, state: dict):
        """True/False when constant, REFUSE, or the converted (CTDA, CIS2) pairs."""
        t, comp, func, p1, p2 = ctda_fields(raw)
        op = t >> 5
        if func in _REFUSED:
            return REFUSE
        if func == FUNC_GET_QUEST_VARIABLE:
            var = (p1 & 0xFFFFFF, self.graph.var_name(p1, p2))
            if var not in self.graph.handoffs:
                return REFUSE
            return compare(op, float(state.get(var, 0)), comp)
        if func == FUNC_GET_DEAD or (func == FUNC_GET_IS_ID and p1 in _PLAYER_FIDS):
            return compare(op, 0.0, comp)
        if func == FUNC_GET_DISPOSITION:
            return compare(op, DISPOSITION, comp)
        if func == FUNC_GET_PLAYER_IN_SE_WORLD:
            return self._realm(t, comp)
        ctda = convert_ctda(raw, self.offset)
        return REFUSE if ctda is None else [(ctda, None)]

    def _realm(self, type_byte: int, comp: float):
        """GetPlayerInSEWorld as the speaker's membership in the second realm's faction."""
        if not self.realm:
            return compare(type_byte >> 5, 0.0, comp)
        ctda = struct.pack('<B3xfHHIIIIi', type_byte & ~0x02, comp,
                           FUNC_GET_IN_FACTION, 0, self.realm, 0, 0, 0, -1)
        return [(ctda, None)]


def _close_group(group: list, pairs: list) -> bool:
    """Append one resolved OR group's pairs; False when the group can never pass."""
    if any(o is True for o in group):
        return True
    live = [p for o in group if isinstance(o, list) for p in o]
    if not live:
        return False
    last = len(live) - 1
    for i, (ctda, cis2) in enumerate(live):
        flag = CTDA_OR if i < last else 0
        pairs.append((bytes([(ctda[0] & ~CTDA_OR) | flag]) + ctda[1:], cis2))
    return True
