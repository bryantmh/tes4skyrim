"""Weak liking between two factions that keeps the very aggressive members of the one off the other.

See: docs/commentary/tes5_import_actors.md#a-weak-liking-that-stops-an-attack
"""

from collections import defaultdict

from ..base.text_reader import get_formid, get_int

#: (faction, other), low 24 bits: relations of 1 to 49 that hold every very aggressive member of `faction` back.
_TRUCES = set()


def _relations(rec: dict) -> dict:
    """{other faction, low 24 bits: disposition} of a FACT."""
    return {get_formid(rec, f'Relation[{i}].Faction') & 0xFFFFFF: get_int(rec, f'Relation[{i}].Disposition')
            for i in range(get_int(rec, 'RelationCount'))}


def load_truces(factions: list, actors: list, very_aggressive) -> None:
    """Index the truces; `very_aggressive(rec)` tells an actor that attacks neutrals. Later `factions` win.

    TES4 attacks when disposition < aggression - 5, and a relation adds to the disposition.
    """
    likes = {get_formid(rec, 'FormID') & 0xFFFFFF: _relations(rec) for rec in factions}
    verdicts = defaultdict(set)
    for rec in filter(very_aggressive, actors):
        own = [get_formid(rec, f'Faction[{i}].FormID') & 0xFFFFFF for i in range(get_int(rec, 'FactionCount'))]
        most = get_int(rec, 'AIDT.Aggression') - 5 - get_int(rec, 'DATA.Personality', 50)
        for faction in own:
            for other, liking in likes.get(faction, {}).items():
                if 0 < liking < 50 and other != faction:
                    verdicts[faction, other].add(sum(likes.get(f, {}).get(other, 0) for f in own) >= most)
    _TRUCES.clear()
    _TRUCES.update(pair for pair, held in verdicts.items() if held == {True})


def is_truce(faction: int, other: int) -> bool:
    """Whether `faction`'s weak liking for `other` stops an attack."""
    return (faction & 0xFFFFFF, other & 0xFFFFFF) in _TRUCES
