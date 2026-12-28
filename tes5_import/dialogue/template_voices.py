"""The voices of actors standing on another actor (`Template`), whose voice type is that actor's.

See: docs/commentary/tes4_export_redguard.md#creature-voices
"""

import struct

from ..base.tes5_reader import REC_HDR, subrecords, zstr
from ..base.vanilla_races import vanilla_subs
from ..record_types.common import get_formid

#: ACBS: where its template flags are, and the one that takes the template's voice.
_TEMPLATE_FLAGS_AT, _USE_TRAITS = 18, 0x01
#: {actor FormID: VTYP EditorIDs} of the run's actors that stand on another.
TEMPLATE_VOICES: dict = {}


def converted_voice(fid: int, master_index) -> int:
    """The VTYP a master's converted actor speaks with, 0 for none."""
    data = next((data for tag, data in _subs(b'NPC_', fid, master_index) if tag == b'VTCK'), None)
    return struct.unpack('<I', data)[0] if data else 0


def load_template_voices(actors: list, master_index) -> int:
    """Fill TEMPLATE_VOICES from the exported `actors`; returns how many have a voice."""
    TEMPLATE_VOICES.clear()
    for rec in actors:
        if rec.get('Template'):
            voices = _voices(get_formid(rec, 'Template'), master_index)
            if voices:
                TEMPLATE_VOICES[get_formid(rec, 'FormID')] = voices
    return len(TEMPLATE_VOICES)


def _subs(sig: bytes, fid: int, master_index) -> list:
    """[(tag, data)] of a converted master's record, else of Skyrim.esm's; [] when neither has it as `sig`."""
    if master_index is not None and fid in master_index:
        return subrecords(master_index.record(fid)[REC_HDR:]) if master_index.signature(fid) == sig else []
    return vanilla_subs(sig, fid)


def _voices(actor: int, master_index) -> set:
    """The VTYP EditorIDs of an actor, or of every actor a leveled list may give."""
    found, todo, seen = set(), [actor], set()
    while todo:
        fid = todo.pop()
        if fid in seen:
            continue
        seen.add(fid)
        todo += [struct.unpack_from('<I', data, 4)[0] for tag, data in _subs(b'LVLN', fid, master_index) if tag == b'LVLO']
        npc = dict(_subs(b'NPC_', fid, master_index))
        if not npc:
            continue
        flags = struct.unpack_from('<H', npc[b'ACBS'], _TEMPLATE_FLAGS_AT)[0]
        if flags & _USE_TRAITS and b'TPLT' in npc:
            todo.append(struct.unpack('<I', npc[b'TPLT'])[0])
        elif b'VTCK' in npc:
            voice = dict(_subs(b'VTYP', struct.unpack('<I', npc[b'VTCK'])[0], master_index))
            found |= {zstr(voice[b'EDID'])} if b'EDID' in voice else set()
    return found
