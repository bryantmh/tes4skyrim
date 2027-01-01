"""FO3/FNV talking activators on a line: who may say it, in which voice, with which Speaker.

Fallout's engine lets a talking activator pass the actor's GetIsID it speaks
as. Each such actor has a formlist holding its own base (built by
`talking_lists_falloutnv`), and each GetIsID of the actor on a line is OR'd with
`IsInList` of that list; `TES4Polyfill.SetTalkingActivatorActor` moves the
activator's base into it. Kept free of heavy imports: dialogue.converter reads it.

See: docs/commentary/tes5_import_dialogue.md#fallout-talking-activators
"""

import struct

from ..base.conditions import CTDA_OR, FUNC_GET_IS_ID, FUNC_IS_IN_LIST, build_ctda, condition_tests
from ..record_types.world_falloutnv import is_fallout_source

#: FO3/FNV IsActorTalkingThroughActivator.
_FUNC_TALKING_THROUGH = 430

#: Written actor base FormID -> its talking-as FLST.
TALKING_LIST: dict = {}

#: Written actor base FormID -> the voice types of the activators that speak as it.
TALKING_VOICES: dict = {}

#: Written TACT FormID -> the unplaced voice NPC its own lines name as Speaker.
TALKER_VOICE: dict = {}


def talker_speaker(own) -> int:
    """Voice NPC for a line whose only speakers are talking activators, else 0."""
    own = set(own)
    return TALKER_VOICE[min(own)] if own and own <= TALKER_VOICE.keys() else 0


def talking_voices(npc_fids) -> set:
    """The voice types of the activators that may speak as any of `npc_fids`."""
    return set().union(*(TALKING_VOICES.get(f, set()) for f in npc_fids))


def _talking_list(ctda: bytes) -> int:
    """The talking-as FLST of a `GetIsID(actor) == 1` whose actor an activator speaks as, else 0."""
    func, _pad, actor = struct.unpack_from('<HHI', ctda, 8)
    value, = struct.unpack_from('<f', ctda, 4)
    if func != FUNC_GET_IS_ID or ctda[0] & 0xE0 or value != 1.0:
        return 0
    return TALKING_LIST.get(actor, 0)


def talked_through(rec: dict) -> 'bool | None':
    """Whether a line's IsActorTalkingThroughActivator test wants the activator (True), the actor in person, or neither."""
    if not is_fallout_source():
        return None
    return next((value == 1.0 for func, operator, value, *_ in condition_tests(rec)
                 if func == _FUNC_TALKING_THROUGH and not operator), None)


def talking_as(pairs: list, through: 'bool | None' = None) -> list:
    """`pairs` of (CTDA, trailing subrecords), each talked-through GetIsID OR'd with `IsInList` of its list.

    The IsInList keeps the GetIsID's own run-on and OR flag, so the pair sits where the test did. A line `through`
    fixes to the activator or to the actor in person keeps only that half; the list holds the actor too, so the
    first also shuts the actor out.
    """
    out, in_person = [], []
    for ctda, extra in pairs:
        flst = _talking_list(ctda)
        speaks = not struct.unpack_from('<I', ctda, 20)[0]
        if not flst or speaks and through is False:
            out.append((ctda, extra))
            continue
        in_list = bytearray(ctda)
        struct.pack_into('<HHII', in_list, 8, FUNC_IS_IN_LIST, 0, flst, 0)
        if speaks and through:
            in_person.append((build_ctda(FUNC_GET_IS_ID, struct.unpack_from('<I', ctda, 12)[0], comp_value=0.0), b''))
            out.append((bytes(in_list), extra))
        else:
            out += [(bytes([ctda[0] | CTDA_OR]) + ctda[1:], extra), (bytes(in_list), b'')]
    return in_person + out
