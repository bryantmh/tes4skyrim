"""TES4 `GetIsClass` on a class some converted NPCs hold a copy of.

Skyrim reads a trainer's skill off the class, so each trainer gets a copy of its class that carries the skill. A test
naming the class is asked of the class and of every copy.

See: docs/commentary/tes5_import_actors.md#trainers
"""

import struct

from .ctda_bool import bool_outcomes

FUNC_GET_IS_CLASS = 68

#: CLAS FormID -> the FormIDs of its copies this run.
CLASS_COPIES: dict = {}


def class_tests(ctda: bytes) -> 'tuple | None':
    """(passes when in any of them, the test on the class and on each copy), or None for any other condition."""
    copies = CLASS_COPIES.get(struct.unpack_from('<I', ctda, 12)[0])
    if not copies or struct.unpack_from('<H', ctda, 8)[0] != FUNC_GET_IS_CLASS:
        return None
    outcomes = bool_outcomes(ctda[0], struct.unpack_from('<I', ctda, 4)[0])
    if outcomes is None or outcomes[0] == outcomes[1]:
        return None
    return outcomes[0], [ctda] + [ctda[:12] + struct.pack('<I', copy) + ctda[16:] for copy in sorted(copies)]
