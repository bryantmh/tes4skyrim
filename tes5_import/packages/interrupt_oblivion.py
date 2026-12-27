"""
Which packages keep an actor out of random conversations.

A TES4 package flagged Skip Fallout Behavior keeps its actor on the package:
Oblivion refuses such an actor as either side of an NPC-to-NPC conversation.

See: docs/commentary/tes5_import_package.md#skip-fallout-behavior
"""

from ..record_types.common import get_int

#: TES4 PKDT flag "Skip Fallout Behavior".
SKIP_FALLOUT = 0x1000

#: TES5 PKDT interrupt flag "Random conversations".
RANDOM_CONVERSATIONS = 0x0002


def oblivion_interrupt(rec: dict, interrupt: int) -> int:
    """`interrupt` without Random conversations when the package skips fallout behavior."""
    return interrupt & ~RANDOM_CONVERSATIONS if get_int(rec, 'PKDT.Flags') & SKIP_FALLOUT else interrupt
