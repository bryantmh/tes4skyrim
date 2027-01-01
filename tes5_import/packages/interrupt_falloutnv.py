"""
Which unprompted speech a converted FO3/FNV package allows.

A Fallout PKDT carries its own "Fallout Behavior Flags" (hellos to player,
random conversations, ..., idle chatter in bits 0-7), the same bits in the same
order as Skyrim's PKDT interrupt flags. They count only on a package whose
general flags say so; any other allows all of them. The combat bits (observe
combat, greet corpse, aggro radius) keep the converter's own value.

See: docs/commentary/tes5_import_package.md#fallout-behavior-flags
"""

from ..record_types.common import get_int

#: PKDT general flag: the package chooses its behaviors. Without it the game allows every one.
SELECTIVE = 0x1000

#: The export field carrying PKDT's Fallout Behavior Flags.
BEHAVIOR_FIELD = 'PKDT.Behavior'

#: Speech bits: hellos 0x01, random conversations 0x02, reactions 0x10, friendly fire 0x20, idle chatter 0x80.
SPEECH_BITS = 0x00B3


def fallout_interrupt(rec: dict, default: int) -> int:
    """`default` for a package with no Fallout Behavior Flags, else `default` with the speech bits the game reads."""
    if BEHAVIOR_FIELD not in rec:
        return default
    allowed = get_int(rec, BEHAVIOR_FIELD) if get_int(rec, 'PKDT.Flags') & SELECTIVE else SPEECH_BITS
    return (default & ~SPEECH_BITS) | (allowed & SPEECH_BITS)
