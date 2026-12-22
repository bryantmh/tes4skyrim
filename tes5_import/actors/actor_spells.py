"""Actor spell lists: each source Power or Lesser Power is named by its hand-slotted copy.

See: docs/commentary/tes5_import_magic.md#actor-powers-in-hand
"""
import struct

from ..base.writer import pack_formid_subrecord, pack_subrecord
from ..base.text_reader import get_formid, get_int
from ..record_types.equipment import actor_spells, hand_spell
from ..record_types.items import convert_leveled_list
from .creature_races import spell_record


def authored_spells(rec: dict) -> list:
    """An actor's source Spell[] FormIDs, in order."""
    return [get_formid(rec, f'Spell[{i}]') for i in range(get_int(rec, 'SpellCount'))]


def actor_spell(fid: int, writer) -> int:
    """The spell a leveled spell list names for source spell ``fid``."""
    return hand_spell(fid, spell_record(fid), writer) if fid else fid


def spell_list_subs(source_fids: list, generated: list, writer) -> bytes:
    """SPCT + SPLO for an actor's source spells, then our ``generated`` ones (b'' when none)."""
    fids = [new for f in source_fids if f for new in actor_spells(f, spell_record(f), writer)] + [f for f in generated if f]
    if not fids:
        return b''
    return (pack_subrecord('SPCT', struct.pack('<I', len(fids)))
            + b''.join(pack_formid_subrecord('SPLO', f) for f in fids))


def convert_LVSP(rec: dict, writer=None) -> bytes:
    """LVSP -> LVSP; a Power or Lesser Power entry names its hand-slotted copy."""
    return convert_leveled_list(rec, 'LVSP', lambda fid: actor_spell(fid, writer))
