"""An actor's spell that summons and attacks in one cast, as the two spells its AI casts instead.

See: docs/commentary/tes5_import_magic.md#summon-and-strike
"""

from ..base.text_reader import get_int, get_str
from .magic import A_SUMMON_CREATURE, get_archetype
from .magic_variants import get_mgef_formid, is_hostile

#: Key prefixes of effect slot `i`: the effect, and the script a script effect names.
_SLOTS = ('Effect[{}].', 'ScriptEffect[{}].')


def with_slots(rec: dict, slots: list, suffix: str) -> dict:
    """``rec`` keeping only effect ``slots``, renumbered, its EditorID ending in ``suffix``."""
    out = {key: value for key, value in rec.items() if not key.startswith(('Effect[', 'ScriptEffect['))}
    for new, old in enumerate(slots):
        for slot in _SLOTS:
            prefix = slot.format(old)
            out.update((slot.format(new) + key[len(prefix):], value)
                       for key, value in rec.items() if key.startswith(prefix))
    return dict(out, EditorID=get_str(rec, 'EditorID') + suffix, EffectCount=str(len(slots)))


def summon_and_strike(rec: dict) -> tuple:
    """(the summoning spell, the attacking one) of a spell that does both; () for any other."""
    slots = range(get_int(rec, 'EffectCount'))
    codes = [get_str(rec, f'Effect[{i}].EFID') for i in slots]
    summons = [i for i in slots if get_archetype(codes[i]) == A_SUMMON_CREATURE]
    rest = [i for i in slots if i not in summons]
    strikes = any(get_str(rec, f'Effect[{i}].Type') != 'Self' and is_hostile(
        get_mgef_formid(codes[i], get_int(rec, f'Effect[{i}].ActorValue', -1))) for i in rest)
    if not (summons and strikes):
        return ()
    return with_slots(rec, summons, 'Summon'), with_slots(rec, rest, 'Strike')
