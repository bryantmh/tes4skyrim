"""An actor's touch spells, cast at the source game's touch distance.

Skyrim's AI casts a Target Actor spell from any distance, and nothing on the spell limits it. The copy an
actor's list names is Aimed instead, on an unseen projectile that flies only as far as the source's touch.

See: docs/commentary/tes5_import_magic.md#actor-touch-reach
"""

from .magic_variants import REACH_KEY, get_mgef_formid, is_hostile, touch_distance
from ..base.text_reader import get_int, get_str

#: SPIT.Type of what an actor casts: Spell, Power, Lesser Power.
_CAST_TYPES = frozenset({0, 2, 3})


def at_touch_reach(rec: dict) -> dict:
    """``rec`` with its hostile Touch effects given their reach; ``rec`` itself when an actor needs no such copy.

    A spell with a Target effect already flies, and a helpful touch is cast on an ally.
    """
    slots = range(get_int(rec, 'EffectCount'))
    ranges = [get_str(rec, f'Effect[{i}].Type') for i in slots]
    if get_int(rec, 'SPIT.Type') not in _CAST_TYPES or 'Target' in ranges:
        return rec
    touches = [i for i in slots if ranges[i] == 'Touch']
    if not any(_hostile(rec, i) for i in touches):
        return rec
    return {**rec, **{f'Effect[{i}].{REACH_KEY}': str(touch_distance(rec, i)) for i in touches}}


def _hostile(rec: dict, i: int) -> bool:
    """Whether effect slot ``i`` harms its target."""
    code, actor_value = get_str(rec, f'Effect[{i}].EFID'), get_int(rec, f'Effect[{i}].ActorValue', -1)
    return is_hostile(get_mgef_formid(code, actor_value))
