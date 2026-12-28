"""Which way a source effect moves its Skyrim actor value, and how far when the source names no amount.

See: docs/commentary/tes5_import_magic.md#value-direction
"""

from ..base.text_reader import get_int, get_str

#: Effects that raise, and that lower, their Skyrim value, by TES4 code or Morrowind index: the source's bit is wrong here.
_RAISES, _LOWERS = frozenset({'FTHR', 47}), frozenset({'BRDN', 'SLNC', 'STMA', 135, 136})
#: Effects without an amount that take everything: Reanimate (any level), Silence and Stunted Magicka.
_WHOLE = frozenset({'REAN', 'SLNC', 'STMA', 46, 136})
#: An amount above any level or magicka pool, and the power of it in Skyrim's cost formula.
WHOLE_AMOUNT, _COST_EXPONENT = 0xFFFF, 1.1


def lowers_value(effect, authored: bool) -> bool:
    """Whether `effect` lowers its actor value; `authored` is what the source's Detrimental bit says."""
    return effect in _LOWERS or (authored and effect not in _RAISES)


def base_cost(effect, authored: float) -> float:
    """The MGEF base cost: `authored`, less what a whole amount would add to every cost and price."""
    return authored / WHOLE_AMOUNT ** _COST_EXPONENT if effect in _WHOLE else authored


def fixed_amount(effect) -> int:
    """The magnitude `effect` has when the source names none: the whole amount, else 0."""
    return WHOLE_AMOUNT if effect in _WHOLE else 0


def slot_effect(rec: dict, i: int):
    """Effect slot ``i``'s Morrowind index, else its TES4 code."""
    index = get_int(rec, f'Effect[{i}].MorrowindIndex', -1)
    return index if index >= 0 else get_str(rec, f'Effect[{i}].EFID')


def slot_magnitude(rec: dict, i: int) -> int:
    """Effect slot ``i``'s authored magnitude, or the whole amount."""
    return fixed_amount(slot_effect(rec, i)) or get_int(rec, f'Effect[{i}].Magnitude')
