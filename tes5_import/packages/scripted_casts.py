"""Spells a scripted scene has an actor cast, as Skyrim's people cast: a UseMagic package handed out through an alias.

An export's `XSPL` is a spell that looks like one of Skyrim's and does nothing (the script does what it is for); its
`XCST` is the quest with one alias, and package, per spell.
See: docs/commentary/tes4_export_redguard.md#scripted-casts
"""
import struct

from .converter import Inputs, PLAYER_FID, SPEED_WALK, build_pkdt
from .templates import USE_MAGIC
from .use_magic import CASTS_MAX, CASTS_MIN, WHERE_THEY_STAND
from ..base.text_reader import get_formid, get_int, get_str
from ..base.vanilla_races import vanilla_subs
from ..base.writer import pack_formid_subrecord, pack_record, pack_string_subrecord, pack_subrecord
from ..dialogue.force_greets import pool_package, pool_quest
from ..record_types.magic import (F_DETRIMENTAL, F_HOSTILE, F_NO_AREA, F_NO_MAGNITUDE, O_ACTOR_VALUE, O_ARCHETYPE,
                                  O_ASSOC_ITEM, O_COUNTER_COUNT, O_EQUIP_ABILITY, O_FLAGS, O_IMAGE_SPACE_MOD,
                                  O_MAGIC_SKILL, O_PERK_TO_APPLY, O_PROJECTILE, O_RESIST_VALUE, O_SECOND_AV)

#: MGEF archetype Script: with no script on it, an effect that is only seen.
_SCRIPT_ARCHETYPE = 1
#: Skyrim's projectile nobody sees, for a spell whose bolt the script sends off itself.
_UNSEEN_BOLT = 0x0006F793
#: USE_MAGIC's reference input: whom the spell is cast at; and the PTDA types a reference and an object ID.
_CAST_AT, _REFERENCE, _OBJECT_ID = 2, 0, 1
#: How long the look stays on whom it hits, in seconds.
_SHOWN = 2
#: SPIT flags: its cost is the one given (0).
_MANUAL_COST = 0x1
#: What the copy of an effect or a spell names anew or goes without: scripts, keywords, conditions, counters.
_LEFT_OUT = {b'EDID', b'FULL', b'DESC', b'VMAD', b'KSIZ', b'KWDA', b'CTDA', b'CIS1', b'CIS2', b'ESCE', b'DNAM', b'EFID', b'EFIT'}


def _effect_data(data: bytes, unseen: bool) -> bytes:
    """An MGEF's DATA with its art, sounds and flight, and nothing it does."""
    out = bytearray(data)
    flags = struct.unpack_from('<I', out, O_FLAGS)[0] & ~(F_HOSTILE | F_DETRIMENTAL)
    struct.pack_into('<I', out, O_FLAGS, flags | F_NO_MAGNITUDE | F_NO_AREA)
    struct.pack_into('<I', out, O_ARCHETYPE, _SCRIPT_ARCHETYPE)
    struct.pack_into('<H', out, O_COUNTER_COUNT, 0)
    for offset in (O_MAGIC_SKILL, O_RESIST_VALUE, O_ACTOR_VALUE, O_SECOND_AV):
        struct.pack_into('<i', out, offset, -1)
    for offset in (O_ASSOC_ITEM, O_EQUIP_ABILITY, O_IMAGE_SPACE_MOD, O_PERK_TO_APPLY):
        struct.pack_into('<I', out, offset, 0)
    if unseen:
        struct.pack_into('<I', out, O_PROJECTILE, _UNSEEN_BOLT)
    return bytes(out)


def _copy(subs: list, edid: str, name: str, swaps: dict) -> bytes:
    """A vanilla record's subrecords under our names, each tag of `swaps` replaced."""
    kept = [(t, swaps.get(t, d)) for t, d in subs if t not in _LEFT_OUT]
    head = [(t, d) for t, d in kept if t == b'OBND']
    rest = [(t, d) for t, d in kept if t != b'OBND']
    pack = lambda pairs: b''.join(pack_subrecord(t.decode('ascii'), d) for t, d in pairs)
    return pack_string_subrecord('EDID', edid) + pack(head) + pack_string_subrecord('FULL', name) + pack(rest)


def _write_look(rec: dict, writer) -> None:
    """Write the spell `rec` and its one effect, copies of a Skyrim spell and its first effect."""
    edid, name = get_str(rec, 'EditorID'), get_str(rec, 'FULL')
    spell = vanilla_subs(b'SPEL', int(get_str(rec, 'Copied'), 16))
    effect = vanilla_subs(b'MGEF', struct.unpack('<I', next(d for t, d in spell if t == b'EFID'))[0])
    fid = writer.derive_formid('MGEF', ('XSPL', edid))
    data = _effect_data(dict(effect)[b'DATA'], bool(get_int(rec, 'UnseenBolt')))
    writer.add_record('MGEF', pack_record('MGEF', fid, 0, _copy(effect, f'{edid}Effect', name, {b'DATA': data})
                                          + pack_string_subrecord('DNAM', '')))
    spit = bytearray(dict(spell)[b'SPIT'])
    struct.pack_into('<II', spit, 0, 0, _MANUAL_COST)
    body = _copy(spell, edid, name, {b'SPIT': bytes(spit)}) + pack_formid_subrecord('EFID', fid)
    body += pack_subrecord('EFIT', struct.pack('<fII', 0.0, 0, _SHOWN))
    writer.add_record('SPEL', pack_record('SPEL', get_formid(rec, 'FormID'), 0, body))


def _package(quest: int, edid: str, alias: int, spell: int, writer) -> int:
    """Write the package that has alias `alias` cast `spell` at the player once, from where they stand; its FormID."""
    inputs = Inputs(USE_MAGIC)
    inputs.set('location', WHERE_THEY_STAND)
    inputs.set('target', (_OBJECT_ID, spell, 0))
    inputs.set_slot(_CAST_AT, (_REFERENCE, PLAYER_FID, 0))
    inputs.set_slot(CASTS_MIN, 1)
    inputs.set_slot(CASTS_MAX, 1)
    fid = writer.derive_formid('PACK', ('XCST', edid, alias))
    writer.add_record('PACK', pool_package(f'{edid}Package{alias}', fid, alias, quest, inputs, build_pkdt(0, SPEED_WALK, 0)))
    return fid


def write_scripted_casts(by_type: dict, writer) -> int:
    """Write this plugin's spells that are only seen and the quests whose packages cast them; how many spells."""
    looks = by_type.get('XSPL', ())
    for rec in looks:
        _write_look(rec, writer)
    for rec in by_type.get('XCST', ()):
        quest, edid = get_formid(rec, 'FormID'), get_str(rec, 'EditorID')
        packs = [_package(quest, edid, i, get_formid(rec, f'Spell[{i}]'), writer) for i in range(get_int(rec, 'SpellCount'))]
        writer.add_record('QUST', pool_quest(quest, edid, 'Scripted casts', packs))
    return len(looks)
