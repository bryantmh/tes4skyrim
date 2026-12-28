"""Whether a creature's magicka pays for the spells it knows, at the source game's prices.

See: docs/commentary/tes5_import_actors.md#unaffordable-spells
"""

import math

from ..base.text_reader import get_float, get_int
from ..record_types.equipment import HAND_CAST_POWER_TYPES
from ..record_types.world_falloutnv import is_fallout_source
from ..record_types.world_morrowind import is_tes3_source
from .attack_score import PC_LEVEL_OFFSET, possible_spells, spell_cost

#: SPIT.Type of an ordinary Spell, the only kind that costs magicka.
_SPELL = 0


def _price(rec: dict, spell: dict) -> float:
    """What `spell` costs the actor: TES3 charges the flat cost (OpenMW calcSpellCost), TES4 weighs its skill."""
    return get_float(spell, 'SPIT.Cost') if is_tes3_source() else spell_cost(rec, spell)


def _largest_pool(rec: dict) -> float:
    """The CREA's magicka at its highest level: a PC Level Offset creature's SpellPoints are per level."""
    points, top = get_int(rec, 'ACBS.SpellPoints'), get_int(rec, 'ACBS.CalcMax')
    if points <= 0 or not get_int(rec, 'ACBS.Flags') & PC_LEVEL_OFFSET:
        return points
    return points * top if top > 0 else math.inf


def affords_a_spell(rec: dict) -> bool:
    """Whether a CREA's full magicka pays for a Spell it can be given at some level, or for a Power, which is free.

    Fallout's creatures have no magicka, so theirs always do.
    """
    if is_fallout_source():
        return True
    pool = _largest_pool(rec)
    return any(get_int(spell, 'SPIT.Type') in HAND_CAST_POWER_TYPES
               or (get_int(spell, 'SPIT.Type') == _SPELL and _price(rec, spell) <= pool)
               for spell in possible_spells(rec))
