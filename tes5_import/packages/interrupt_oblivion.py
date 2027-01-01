"""
Which packages let an actor greet the player and talk to others.

A TES4 package flagged Skip Fallout Behavior keeps its actor on the package:
Oblivion refuses such an actor as either side of an NPC-to-NPC conversation,
and gives it no greeting for a player who comes near. Any other allows both.

See: docs/commentary/tes5_import_package.md#oblivion-hellos
"""

from ..record_types.common import get_int
from .interrupt_morrowind import HELLO_FIELD

#: TES4 PKDT flag "Skip Fallout Behavior".
SKIP_FALLOUT = 0x1000

#: TES5 PKDT interrupt flags "Hellos to player" and "Random conversations".
HELLOS, RANDOM_CONVERSATIONS = 0x0001, 0x0002


def oblivion_interrupt(rec: dict, interrupt: int) -> int:
    """`interrupt` with hellos unless Morrowind's rule set them; without any speech when it is skipped."""
    if get_int(rec, 'PKDT.Flags') & SKIP_FALLOUT:
        return interrupt & ~(HELLOS | RANDOM_CONVERSATIONS)
    return interrupt if HELLO_FIELD in rec else interrupt | HELLOS
