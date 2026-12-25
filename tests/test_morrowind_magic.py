"""Morrowind and TES4 magic: bound items, sounds, borrowed art, flags, delivery and master effects."""

import io
import json
import struct
from types import SimpleNamespace

from asset_convert.nif.nifcore import NifFormat
from tes4_export.record_types.morrowind_magic import (_emit_conjured, _emit_sounds,
                                                      _engine_flags, _spell_flags,
                                                      game_settings)
from tes4_export.tes3_reader import Tes3Record
from tes4_export.tes4_reader import Subrecord
from tes5_import.base.text_reader import get_formid
from tes5_import.generated.vanilla_mgef_data import VANILLA_MGEF_DATA
from tes5_import.record_types import magic_art
from tes5_import.record_types.enchanted_items import write_enchanted_sidecar
from tes5_import.record_types.equipment import actor_spells, attack_spell, convert_ENCH, hand_spell
from tes5_import.record_types.magic import (A_SUMMON_CREATURE, AV_NONE, F_NO_HIT_EFFECT, MGEF_DATA_SIZE, O_CASTING_ART,
                                            O_CASTING_LIGHT, O_FLAGS, O_HIT_EFFECT_ART, O_HIT_SHADER, SUN_CONDITIONS,
                                            _fill_art, build_data, code_to_fid, mgef_tail,
                                            register_mgef_formids)
from tes5_import.record_types.magic_art_morrowind import FIRE
from tes5_import.record_types.magic_morrowind import mw_duration, mw_tes4_flags
from tes5_import.record_types.magic_variants import owner_delivery
from tools.release.detect_glows import glow_files, glow_records

#: TES5 SPIT and ENIT byte offsets of the delivery (xEdit wbSPIT / wbENIT).
_SPIT_DELIVERY = 20
_ENIT_DELIVERY = 16


class _Writer:
    """Just enough of the plugin writer to derive FormIDs and collect records."""

    def __init__(self):
        """No records yet."""
        self.records = []

    def derive_formid(self, site, key) -> int:
        """A fresh id per call, like a hash that never collides."""
        return 0x05000100 + len(self.records)

    def add_record(self, sig, data) -> None:
        """Keep the packed record."""
        self.records.append((sig, data))


def _sub(record: bytes, sig: bytes) -> bytes:
    """The first subrecord ``sig`` of a packed record."""
    at = record.index(sig, 24)
    size = struct.unpack_from('<H', record, at + 4)[0]
    return record[at + 6:at + 6 + size]


def _ctx(resolved: dict, settings: dict = None):
    """The little of MorrowindContext the MGEF exporter asks for."""
    return SimpleNamespace(game_settings=settings or {},
                           resolve=lambda rid, sig='': resolved.get((rid.lower(), sig), ''))


def _field(data: bytes, offset: int) -> int:
    """One u32 FormID field of an MGEF DATA."""
    return struct.unpack_from('<I', data, offset)[0]


def test_bound_effect_names_the_item_its_gmst_names():
    """Archetype 17 with no item crashes on cast; TES3 names the item in a GMST.

    See: docs/commentary/tes4_export_morrowind.md#bound-items
    """
    gmst = Tes3Record(type='GMST', flags=0, record_id='sMagicBoundBattleAxeID',
                      subrecords=[Subrecord(type='STRV', data=b'bound_battle_axe')])
    ctx = _ctx({('bound_battle_axe', 'WEAP'): '01100167'}, game_settings([gmst]))
    lines = []
    _emit_conjured(lines, 123, ctx)
    assert lines == ['DATA.AssocItem=01100167']


def test_summon_effect_names_the_creature_its_gmst_names():
    """A summon with no creature conjures nothing."""
    gmst = Tes3Record(type='GMST', flags=0, record_id='sMagicSkeletalMinionID',
                      subrecords=[Subrecord(type='STRV', data=b'Skeleton_summon')])
    ctx = _ctx({('skeleton_summon', 'CREA'): '01000107'}, game_settings([gmst]))
    lines = []
    _emit_conjured(lines, 107, ctx)
    assert lines == ['DATA.AssocItem=01000107']


def test_unset_sound_is_the_school_default():
    """An effect with no CSND plays "<school> cast", as the engine does; a set one is kept."""
    rec = Tes3Record(type='MGEF', flags=0,
                     subrecords=[Subrecord(type='HSND', data=b'frost hit\x00')])
    ctx = _ctx({('destruction cast', 'SOUN'): '00000A01', ('frost hit', 'SOUN'): '00000A02'})
    lines = []
    _emit_sounds(lines, rec, 2, ctx)
    assert 'DATA.CastingSound=00000A01' in lines
    assert 'DATA.HitSound=00000A02' in lines


def test_morrowind_effect_borrows_vanilla_art(tmp_path):
    """Fire Damage takes the Firebolt's art, not the generic destruction VFX it names.

    See: docs/commentary/tes5_import_magic.md#morrowind-borrowed-art
    """
    magic_art.begin(None, tmp_path, [])
    rec = {'EditorID': 'MW014FireDamage', 'MorrowindEffectIndex': '14',
           'MorrowindArt.Cast': 'VFX_DestructCast', 'MorrowindArt.Hit': 'VFX_DestructHit'}
    data = bytearray(MGEF_DATA_SIZE)
    _fill_art(data, rec)
    src = bytes.fromhex(VANILLA_MGEF_DATA[FIRE][1])
    for offset in (O_CASTING_ART, O_CASTING_LIGHT, O_HIT_SHADER):
        assert _field(data, offset) == _field(src, offset) != 0


def test_a_summon_always_has_hit_art():
    """Skyrim conjures through the hit art, once: a summon has one, and its caster does not play it too."""
    data = build_data({'MorrowindEffectIndex': '102'}, 'MW102SummonScamp', A_SUMMON_CREATURE, AV_NONE, 0)
    assert _field(data, O_HIT_EFFECT_ART) == 0x0003F811
    assert _field(data, O_FLAGS) & F_NO_HIT_EFFECT


def test_engine_flags_make_damage_hostile():
    """Harmful comes from the engine's table; the ranges stay the spells' own.

    See: docs/commentary/tes4_export_morrowind.md#engine-flags
    """
    assert mw_tes4_flags(_engine_flags(14)) & 0x5 == 0x5
    assert not _engine_flags(14) & 0x1C0


def test_sun_damage_burns_only_outdoors_by_day():
    """SUDG and Morrowind 135 carry vanilla's sun window; other damage does not.

    See: docs/commentary/tes5_import_magic.md#sun-damage
    """
    oblivion = mgef_tail({'EditorID': 'SUDG'})
    morrowind = mgef_tail({'EditorID': 'MW135SunDamage', 'MorrowindEffectIndex': '135'})
    assert oblivion.endswith(SUN_CONDITIONS) and morrowind.endswith(SUN_CONDITIONS)
    assert SUN_CONDITIONS not in mgef_tail({'EditorID': 'FIDG'})
    windows = [struct.unpack_from('<B3xfH', SUN_CONDITIONS, 6 + 38 * i) for i in range(3)]
    assert windows == [(0x00, 0.0, 300), (0x60, 5.0, 74), (0xA0, 19.0, 74)]


def test_spell_flags_keep_the_authored_cost():
    """Stored cost always; PCStart is a starting spell; Always Succeeds drops.

    See: docs/commentary/tes4_export_morrowind.md#spell-flags
    """
    assert [_spell_flags(f) for f in (0x0, 0x1, 0x2, 0x4)] == [0x1, 0x1, 0x5, 0x1]


def test_touch_is_target_actor_and_aimed_wins():
    """Contact casts only from a weapon, so a Touch spell is Target Actor.

    See: docs/commentary/tes5_import_magic.md#owner-casting-type
    """
    touch = {'EffectCount': '1', 'Effect[0].Type': 'Touch'}
    mixed = {'EffectCount': '2', 'Effect[0].Type': 'Touch', 'Effect[1].Type': 'Target'}
    assert (owner_delivery(touch), owner_delivery(mixed)) == (3, 2)


def test_weapon_enchantment_is_contact_and_staff_target_actor():
    """A weapon's strike is its enchantment's only delivery; a staff aims like a spell."""
    register_mgef_formids([])
    for ench_type, delivery in (('2', 1), ('1', 3)):
        rec = {'FormID': '00001000', 'ENIT.Type': ench_type, 'EffectCount': '1',
               'Effect[0].EFID': 'FIDG', 'Effect[0].Type': 'Touch'}
        enit = _sub(convert_ENCH(rec), b'ENIT')
        assert struct.unpack_from('<I', enit, _ENIT_DELIVERY)[0] == delivery


def test_master_effect_found_by_editor_id():
    """A master's effect is its converted record, not the id its export numbered.

    See: docs/commentary/tes5_import_magic.md#master-effects
    """
    index = SimpleNamespace(find_by_edid=lambda sig, edid: 0x02D54380 if edid == 'MW014' else 0)
    master = {'EditorID': 'MW014', 'FormID': '02000001'}
    own = {'EditorID': 'MW999', 'FormID': '02000002'}
    register_mgef_formids([master, own], index, [own])
    assert code_to_fid['MW014'] == 0x02D54380
    assert code_to_fid['MW999'] == get_formid(own, 'FormID')


def test_creature_attack_spell_is_a_contact_copy():
    """A creature's touch attack names a Contact copy of the spell.

    See: docs/commentary/tes5_import_magic.md#creature-attack-spells
    """
    register_mgef_formids([])
    writer = _Writer()
    rec = {'Signature': 'SPEL', 'FormID': '00001000', 'EditorID': 'Frostbite',
           'SPIT.Type': '0', 'EffectCount': '1', 'Effect[0].EFID': 'FRDG',
           'Effect[0].Type': 'Touch'}
    copy = attack_spell(0x1000, rec, writer)
    assert attack_spell(0x1000, rec, writer) == copy != 0x1000
    spells = [data for sig, data in writer.records if sig == 'SPEL']
    assert len(spells) == 1
    assert struct.unpack_from('<I', spells[0], 12)[0] == copy
    assert struct.unpack_from('<I', _sub(spells[0], b'SPIT'), _SPIT_DELIVERY)[0] == 1
    assert attack_spell(0x1000, rec, None) == 0x1000


def test_actor_power_is_an_either_hand_copy():
    """An actor's Lesser Power names a free EitherHand Spell copy, a Power a free one; a Spell is named as is.

    See: docs/commentary/tes5_import_magic.md#actor-powers-in-hand
    """
    register_mgef_formids([])
    writer = _Writer()
    power = {'Signature': 'SPEL', 'FormID': '00001000', 'EditorID': 'LpGhostFrostDamageTarget',
             'SPIT.Type': '3', 'EffectCount': '1', 'Effect[0].EFID': 'FRDG',
             'Effect[0].Type': 'Target'}
    copy = hand_spell(0x1000, power, writer)
    assert hand_spell(0x1000, power, writer) == copy != 0x1000
    spells = [data for sig, data in writer.records if sig == 'SPEL']
    assert len(spells) == 1
    assert struct.unpack_from('<I', _sub(spells[0], b'ETYP'))[0] == 0x00013F44
    assert struct.unpack_from('<II', _sub(spells[0], b'SPIT'), 0)[0] == 0
    assert struct.unpack_from('<I', _sub(spells[0], b'SPIT'), 8)[0] == 0
    full = dict(power, EditorID='PwSprigganHeal', **{'SPIT.Type': '2'})
    hand_spell(0x1001, full, writer)
    assert struct.unpack_from('<I', _sub(writer.records[-1][1], b'SPIT'), 8)[0] == 2
    spell = dict(power, **{'SPIT.Type': '0'})
    assert hand_spell(0x1000, spell, writer) == 0x1000


def test_actor_touch_spell_flies_only_its_touch_distance(monkeypatch):
    """An actor's hostile touch spell is an Aimed copy whose projectile ends at the source's touch; a ranged one is not copied.

    See: docs/commentary/tes5_import_magic.md#actor-touch-reach
    """
    register_mgef_formids([{'Signature': 'MGEF', 'FormID': '00000500', 'EditorID': 'FRDG', 'DATA.Flags': '1'}])
    writer = _Writer()
    monkeypatch.setitem(magic_art._state, 'writer', writer)
    monkeypatch.setattr(magic_art, '_companions', {})
    bite = {'Signature': 'SPEL', 'FormID': '00001000', 'EditorID': 'alit bite', 'SPIT.Type': '0', 'EffectCount': '1',
            'Effect[0].EFID': 'FRDG', 'Effect[0].Type': 'Touch'}
    reaches = []
    for rec in (bite, dict(bite, EditorID='tes3 bite', **{'Effect[0].MorrowindIndex': '27'})):
        assert hand_spell(0x1000, rec, writer) != 0x1000
        spell = [data for sig, data in writer.records if sig == 'SPEL'][-1]
        assert struct.unpack_from('<I', _sub(spell, b'SPIT'), _SPIT_DELIVERY)[0] == 2
        shot = [data for sig, data in writer.records if sig == 'PROJ'][-1]
        reaches.append(struct.unpack_from('<f', _sub(shot, b'DATA'), 12)[0])
    assert [round(r, 2) for r in reaches] == [256.0, 184.96]
    assert hand_spell(0x1000, dict(bite, **{'Effect[0].Type': 'Target'}), writer) == 0x1000


def test_a_spell_that_summons_and_strikes_is_two_for_an_actor():
    """Its list names a Self summon and a separate attack; a spell that only strikes is named as is.

    See: docs/commentary/tes5_import_magic.md#summon-and-strike
    """
    register_mgef_formids([{'Signature': 'MGEF', 'FormID': '00000500', 'EditorID': 'FRDG', 'DATA.Flags': '1'},
                           {'Signature': 'MGEF', 'FormID': '00000501', 'EditorID': 'ZSTA', 'DATA.Flags': '262144'}])
    writer = _Writer()
    wrath = {'Signature': 'SPEL', 'FormID': '00001000', 'EditorID': 'wrath', 'SPIT.Type': '0', 'EffectCount': '2',
             'Effect[0].EFID': 'ZSTA', 'Effect[0].Type': 'Self',
             'Effect[1].EFID': 'FRDG', 'Effect[1].Type': 'Target', 'Effect[1].Magnitude': '15'}
    assert len(set(actor_spells(0x1000, wrath, writer)) - {0x1000}) == 2
    made = [data for sig, data in writer.records if sig == 'SPEL']
    assert [struct.unpack_from('<I', _sub(d, b'SPIT'), _SPIT_DELIVERY)[0] for d in made] == [0, 2]
    assert [struct.unpack_from('<f', _sub(d, b'EFIT'))[0] for d in made] == [0.0, 15.0]
    bolt = dict(wrath, EffectCount='1', **{'Effect[0].EFID': 'FRDG', 'Effect[0].Type': 'Target'})
    assert actor_spells(0x1000, bolt, writer) == [0x1000]


def test_lasting_runtime_effects_run_at_least_a_second():
    """Skyrim never lists an effect of 0 seconds, so a cast one the runtime watches gets Morrowind's 1."""
    rec = {'Effect[0].Duration': '0', 'Effect[0].MorrowindIndex': '37', 'Effect[1].Duration': '5',
           'Effect[1].MorrowindIndex': '66', 'Effect[2].Duration': '0', 'Effect[2].MorrowindIndex': '14'}
    assert [mw_duration(rec, i, 1) for i in range(3)] == [1, 5, 0]
    assert mw_duration(rec, 0, 0) == 0


def test_used_items_are_listed_with_a_free_spell_and_their_charge(tmp_path):
    """An item cast when used casts a free hand spell for its own charge; a staff and a worn one keep theirs."""
    used = {'FormID': '01000001', 'ENIT.Type': '1', 'ENIT.Cost': '18', 'ENIT.Charge': '95', 'EffectCount': '0'}
    by_type = {'ENCH': [used, {'FormID': '01000002', 'ENIT.Type': '3'}],
               'WEAP': [{'Signature': 'WEAP', 'FormID': '01000010', 'EditorID': 'blade', 'ENAM': '01000001',
                         'DATA.Type': '0'},
                        {'Signature': 'WEAP', 'FormID': '01000011', 'ENAM': '01000001', 'DATA.Type': '4'}],
               'CLOT': [{'Signature': 'CLOT', 'FormID': '01000012', 'ENAM': '01000002'}]}
    writer = _Writer()
    writer.masters = ['Skyrim.esm']
    assert write_enchanted_sidecar(by_type, writer, str(tmp_path / 'M.esm' / 'M.esm')) == 1
    items = json.loads(next(tmp_path.rglob('*.enchanted.json')).read_text())['items']
    assert [(item[-6:], row['cost'], row['charge']) for item, row in items.items()] == [('000010', 18, 95)]
    (sig, spell), = writer.records
    assert sig == 'SPEL' and b'bladeUsed' in spell and struct.unpack_from('<I', _sub(spell, b'SPIT'))[0] == 0


def test_detect_lights_show_through_walls():
    """The spot of light has no depth test and faces the camera, and each glow's shader has the fill it needs."""
    for _path, nif in glow_files():
        data = NifFormat.Data()
        data.read(io.BytesIO(nif))
        shaders = [b for b in data.blocks if isinstance(b, NifFormat.BSEffectShaderProperty)]
        assert len(shaders) == 1 and not shaders[0].shader_flags_1.slsf_1_z_buffer_test
        assert any(isinstance(b, NifFormat.NiBillboardNode) for b in data.blocks)
    assert glow_records().count(b'ICON') == 2 and glow_records().count(b'EFSH') == 2
