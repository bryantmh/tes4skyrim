"""The Self effects of a spell, scroll or strike that reaches someone else, as a spell cast on the caster.

Skyrim gives every effect of a magic item to the item's target; TES3 and TES4 give a Self effect to the caster.

See: docs/commentary/tes5_import_magic.md#self-half
"""

from ..base.text_reader import SKYRIM_PREFIX, get_int, get_str
from ..base.writer import pack_record, pack_string_subrecord, pack_subrecord
from .magic import code_to_fid, is_derived, source_record
from .magic_variants import ATTRIBUTE_NAMES, SKILL_NAMES, owner_delivery, script_effect, variant_name, written_once
from .split_summon import with_slots
from .world_falloutnv import is_fallout_source

#: The ActiveMagicEffect script that casts the Self half, and the keyword that keeps its effects out of spellmaking.
EFFECT_SCRIPT, FAMILY_KEYWORD = 'TES4_SelfHalfEffect', 'TES4FX_selfhalf'

#: A sigil stone's Self effects are for apparel and its Touch effects for a weapon: never one cast.
_SIGIL_STONE = 'SGST'

#: Casting type Fire and Forget, the only one split: a disease or a worn enchantment is not cast at anyone.
_FIRE_AND_FORGET = 1

#: SPIT fields of a Self half: a free spell (Manual Spell Cost, cost 0).
_FREE_SPELL = {'Signature': 'SPEL', 'SPIT.Type': '0', 'SPIT.Cost': '0', 'SPIT.Flags': '1'}


def family_keyword(writer) -> int:
    """The keyword every Self-half effect of this plugin carries, written on first use."""
    return written_once('KYWD_SELF_HALF', FAMILY_KEYWORD, writer, lambda fid: writer.add_record(
        'KYWD', pack_record('KYWD', fid, 0, pack_string_subrecord('EDID', FAMILY_KEYWORD))))


def _effect_name(rec: dict, i: int) -> str:
    """What effect slot `i` is called: its MGEF's name, with its attribute or skill."""
    code, value = get_str(rec, f'Effect[{i}].EFID'), get_int(rec, f'Effect[{i}].ActorValue', -1)
    source = source_record(code_to_fid.get(code, 0)) or {}
    name = get_str(source, 'FULL') or code
    stat = ATTRIBUTE_NAMES.get(value) or SKILL_NAMES.get(value)
    return variant_name(name, stat) if stat and is_derived(code, source) else name


def _caster_effect(rec: dict, spell: int, names: list, delivery: int, writer) -> int:
    """The script effect that casts `spell` on the caster, named after the effects in it."""
    from script_convert.pipeline import build_vmad_object_script
    vmad = pack_subrecord('VMAD', build_vmad_object_script(EFFECT_SCRIPT, {'SelfHalf': spell}))
    edid = f'{get_str(rec, "EditorID")}SelfEffect{delivery}'
    return script_effect(writer, edid, ('SELF_HALF', spell, delivery), vmad,
                         ', '.join(dict.fromkeys(names)) + ' on Self', delivery, family_keyword(writer))


def to_caster(rec: dict, owner: tuple, writer, pack_spell) -> dict:
    """`rec` with its Self effects replaced by one that casts them on the caster; `rec` itself when none need it.

    `owner` is (casting type, fixed delivery or None), and `pack_spell(rec, EditorID)` a SPEL's subrecords.
    """
    slots = range(get_int(rec, 'EffectCount'))
    own = [i for i in slots if get_str(rec, f'Effect[{i}].Type') in ('', 'Self')]
    delivery = owner_delivery(rec) if owner[1] is None else owner[1]
    cast = owner[0] == _FIRE_AND_FORGET and get_str(rec, 'Signature') != _SIGIL_STONE
    if not own or not delivery or not cast or writer is None or is_fallout_source():
        return rec
    half = dict(with_slots(rec, own, 'Self'), **_FREE_SPELL)
    spell = written_once('SPEL_SELF', (get_str(rec, 'Signature'), half['EditorID']), writer, lambda fid: writer.add_record(
        'SPEL', pack_record('SPEL', fid, 0, pack_spell(half, half['EditorID']))))
    effect = _caster_effect(rec, spell, [_effect_name(rec, i) for i in own], delivery, writer)
    rest = with_slots(rec, [i for i in slots if i not in own], '')
    last = len(slots) - len(own)
    return dict(rest, EffectCount=str(last + 1), **{
        f'Effect[{last}].EFID': f'{SKYRIM_PREFIX}{effect:08X}', f'Effect[{last}].Magnitude': '0',
        f'Effect[{last}].Duration': '1', f'Effect[{last}].Type': 'Touch'})
