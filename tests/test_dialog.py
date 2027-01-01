"""
Tests for TES4->TES5 dialog/quest conversion (dialog_converter / dialog_conditions).

All byte-layout assertions are pinned to facts verified against real
Skyrim.esm data and xEdit wbDefinitionsTES5:
  - DIAL DATA on-disk = TopicFlags(U8) + Category(U8) + Subtype(U16); vanilla
    Hello = 00 07 49 00 (category 7 Misc, subtype 0x49=73). Swapping the
    fields puts an out-of-range value where the engine reads category ->
    EXCEPTION_ACCESS_VIOLATION at startup while topics initialize.
  - Subtype NUMBERS come from real data (Hello=73), not xEdit's display enum
    (shifted; the field is cpIgnore there and synced from SNAM).
  - CTDA is 32 bytes with raw function indices (GetIsID=72, GetIsVoiceType=426)
    and a runOn=0 / reference=0 / param3=-1 tail on ordinary conditions.
  - Quest visibility: Oblivion shows an INFO only while its own QSTI quest
    runs; Skyrim gates a DIAL's INFOs by the owning QNAM quest running.
"""

import struct

import pytest

from tes4_export.record_types.morrowind import MW_ENCHANT_SKILL
from tes5_import.base.conditions import (
    CTDA_OR,
    FUNC_GET_IS_ID,
    FUNC_GET_IS_VOICE_TYPE,
    FUNC_GET_QUEST_RUNNING,
    GET_VM_QUEST_VARIABLE,
    build_ctda,
    build_or_chain,
    convert_ctda,
    convert_ctda_list,
    convert_ctda_list_with_strings,
    has_positive_getisid,
    needs_origin_gate,
    order_condition_groups,
    read_getisid_fids,
    required_speaker_ids,
    set_whole_day_global,
)
from tes5_import.base.owned_records import _source_counts_whole_days
from tes5_import.dialogue.converter import DIAL_TYPE_COMBAT, DIAL_TYPE_CONVERSATION, DIAL_TYPE_DETECTION, DIAL_TYPE_MISC, DIAL_TYPE_PERSUASION, DIAL_TYPE_SERVICE, DIAL_TYPE_TOPIC, _EDID_SUBTYPE, classify_topic, convert_DIAL, convert_INFO, make_dlbr, make_dlvw, set_unemitted_topics, should_skip_dial
from tes5_import.dialogue.groups import build_dialog_groups
from tes5_import.dialogue.say_topics import ENGINE_TARGET, PACKAGE_TARGET, build_say_topic_dispositions
from tes5_import.dialogue.quest import (convert_QUST,
                                        set_assigned_var_names)
from tes5_import.base.tes5_reader import records
from tes5_import.base.text_reader import set_formid_index_offset
from tes5_import.record_types import world_falloutnv


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _find_subrecord(record_bytes: bytes, sig: bytes) -> 'bytes | None':
    pos = 24
    while pos + 6 <= len(record_bytes):
        sub_sig = record_bytes[pos:pos+4]
        sub_size = struct.unpack_from('<H', record_bytes, pos+4)[0]
        if sub_sig == sig:
            return record_bytes[pos+6:pos+6+sub_size]
        pos += 6 + sub_size
    return None


def _find_all_subrecords(record_bytes: bytes, sig: bytes) -> list:
    results = []
    pos = 24
    while pos + 6 <= len(record_bytes):
        sub_sig = record_bytes[pos:pos+4]
        sub_size = struct.unpack_from('<H', record_bytes, pos+4)[0]
        if sub_sig == sig:
            results.append(record_bytes[pos+6:pos+6+sub_size])
        pos += 6 + sub_size
    return results


def _sub_order(record_bytes: bytes) -> list:
    order = []
    pos = 24
    while pos + 6 <= len(record_bytes):
        order.append(record_bytes[pos:pos+4].decode('ascii'))
        pos += 6 + struct.unpack_from('<H', record_bytes, pos+4)[0]
    return order


def _tes4_ctda(type_byte=0x00, comp=0x3F800000, func=72, p1=0, p2=0) -> bytes:
    """24-byte TES4 CTDA."""
    return struct.pack('<B3xIHHII4x', type_byte, comp, func, 0, p1, p2)


class _FakeWriter:
    def __init__(self):
        self._next = 0x01F00000
        self.records = []
        self.groups = {}
        # Mirrors PluginWriter: one new master (Skyrim.esm), so index 1 is
        # this plugin's own space — the bark splitter only reuses a donor
        # DIAL FormID the plugin owns.
        self.own_index = 1

    def alloc_formid(self):
        self._next += 1
        return self._next

    def derive_formid(self, site, key):
        # Test double: derived ids need only be stable per
        # (site, key) and distinct, like the real allocator.
        if not hasattr(self, '_derived'):
            self._derived = {}
        k = (site, repr(key))
        if k not in self._derived:
            self._derived[k] = self.alloc_formid()
        return self._derived[k]
    def add_record(self, sig, rec_bytes):
        self.records.append((sig, rec_bytes))

    def add_raw_group(self, sig, content):
        self.groups[sig] = content


def _walk_records(blob):
    """Yield (sig, formid, full_record_bytes), descending into nested GRUPs."""
    for rec in records(blob, bodies=(), span=(0, len(blob))):
        yield (rec.sig.decode('ascii', 'replace'), rec.form_id,
               blob[rec.offset:rec.end])


# ---------------------------------------------------------------------------
# CTDA conversion
# ---------------------------------------------------------------------------

class TestCTDAConversion:
    def test_size_and_field_positions(self):
        out = convert_ctda(_tes4_ctda(func=72, p1=0x1234), offset=0)
        assert out is not None and len(out) == 32
        assert struct.unpack_from('<H', out, 8)[0] == 72
        assert struct.unpack_from('<I', out, 12)[0] == 0x1234

    def test_vanilla_tail(self):
        """Ordinary conditions end with runOn=0, reference=0, param3=-1
        (the dominant tail in vanilla Skyrim.esm INFO CTDAs)."""
        out = convert_ctda(_tes4_ctda(), offset=0)
        assert struct.unpack_from('<IIi', out, 20) == (0, 0, -1)
        built = build_ctda(FUNC_GET_IS_VOICE_TYPE, param1=0x01001234)
        assert struct.unpack_from('<IIi', built, 20) == (0, 0, -1)

    def test_run_on_target_translated(self):
        """TES4 type bit 0x02 (Run on target) -> TES5 RunOn=1 with the bit
        cleared; in TES5 that bit means 'use aliases'."""
        out = convert_ctda(_tes4_ctda(type_byte=0x02), offset=0)
        assert out[0] & 0x02 == 0
        assert struct.unpack_from('<I', out, 20)[0] == 1

    def test_identity_run_on_target_is_dropped_in_a_say_topic(self):
        """An identity RunOn=Target condition must DROP in a Say-driven topic.

        `identity` (GetIsID & co.) vetoes RETARGETING onto a reference — a
        GetIsID pinned to a ref compares the wrong base form and can never
        pass. But it must not veto DROPPING: Actor.Say() has no dialogue
        target, so keeping RunOn=Target is a condition that can NEVER pass.

        CharacterGen stalled at stage 26 on exactly this. The 26->27 bridge is
        one GOODBYE INFO (0005144A) gated on GetIsID(UrielSeptim)[RunOnTarget];
        Baurus says it via Actor.Say(), so it never fired and `setstage 27`
        never ran.
        """
        raw = _tes4_ctda(type_byte=0x02, func=72, p1=0x00023F2E)
        assert convert_ctda(raw, offset=1, drop_run_on_target=True) is None

    def test_identity_run_on_target_kept_outside_say_topics(self):
        """Menu dialogue DOES have a target, so the condition stays on Target
        — this is what keeps GREETINGs working (667 INFOs regressed once)."""
        raw = _tes4_ctda(type_byte=0x02, func=72, p1=0x00023F2E)
        out = convert_ctda(raw, offset=1, drop_run_on_target=False)
        assert out is not None
        assert struct.unpack_from('<I', out, 20)[0] == 1

    def test_engine_fired_say_topic_keeps_state_target_tests(self):
        """'Die, you Orc filth!': the target-race test stays, GetIsID drops."""
        rec = {'Condition[0].Raw': _tes4_ctda(type_byte=0x02, func=69, p1=0x000191C0).hex(),
               'Condition[1].Raw': _tes4_ctda(type_byte=0x02, func=72, p1=0x00023F2E).hex()}
        out = convert_ctda_list_with_strings(rec, offset=1, drop_identity_target=True)
        assert [struct.unpack_from('<HxxxxxxxxxxI', c, 8) for c, _ in out] == [(69, 1)]

    def test_engine_fired_say_topic_disposition(self):
        """A plain `Say Attack` must not strip the combat topic's target tests."""
        by_type = {'DIAL': [{'FormID': '000000DC', 'EditorID': 'Attack'}],
                   'SCPT': [{'SCTX': 'begin OnStartCombat\n\tSay Attack\nend'}]}
        assert build_say_topic_dispositions(by_type) == {0xDC: ('drop', None)}
        assert build_say_topic_dispositions(by_type, frozenset({0xDC})) == {
            0xDC: ENGINE_TARGET}

    def test_a_terminal_item_speaks_its_topic(self):
        """Locking Philippe in the pantry from the terminal says a Conversation topic, which must survive."""
        by_type = {'DIAL': [{'FormID': '0011A20A', 'EditorID': 'VMS18PhilippeTrapped'}],
                   'TERM': [{'Item[0].Script': 'VMS18PhilippeREF.SayTo player VMS18PhilippeTrapped'}]}
        assert build_say_topic_dispositions(by_type) == {0x11A20A: ('ref', 0x14)}

    def test_identity_is_never_retargeted_onto_a_reference(self):
        """GetIsID must never land on RunOn=Reference (the 667-GREETING
        regression).  Aimed at the player, it is settled to a constant."""
        raw = _tes4_ctda(type_byte=0x02, func=72, p1=0x00023F2E)
        out = convert_ctda(raw, offset=1, run_on_target_ref=0x14)
        assert struct.unpack_from('<H', out, 8)[0] == 77
        assert struct.unpack_from('<II', out, 20) == (0, 0)

    @pytest.mark.parametrize('type_byte, comp, p1, passes', [
        (0x02, 1.0, 0x00033907, False),   # target is Martin: Oblivion 000ADC6C
        (0x02, 1.0, 0x00000007, True),    # target is the player
        (0x02, 0.0, 0x00000007, False),   # target is not the player
        (0x02, 0.0, 0x00033907, True),    # target is not Martin
        (0x22, 1.0, 0x00033907, True),    # target != Martin
    ])
    def test_player_target_identity_is_settled(self, type_byte, comp, p1, passes):
        """A greeting aimed at the player answers a target GetIsID at conversion.

        Dropping "target is Martin" let Oblivion's Goodbye blocking line greet
        the player from every NPC with its voices, so no menu opened.
        """
        raw = _tes4_ctda(type_byte=type_byte, comp=struct.unpack('<I', struct.pack('<f', comp))[0],
                         func=72, p1=p1)
        out = convert_ctda(raw, offset=1, run_on_target_ref=0x14)
        op, value, func = out[0] & 0xE0, struct.unpack_from('<f', out, 4)[0], struct.unpack_from('<H', out, 8)[0]
        assert (func, value) == (77, 0.0)
        assert op == (0x60 if passes else 0x80)

    def test_settled_identity_keeps_its_or_flag(self):
        """A settled test stays in its OR group, so a false member only drops out."""
        raw = _tes4_ctda(type_byte=0x03, func=72, p1=0x00033907)
        assert convert_ctda(raw, offset=1, run_on_target_ref=0x14)[0] & 0x01

    def test_say_drop_still_drops_a_player_identity(self):
        """A bare Say has no target: the identity test drops, as before."""
        raw = _tes4_ctda(type_byte=0x02, func=72, p1=0x00033907)
        assert convert_ctda(raw, offset=1, run_on_target_ref=0x14, drop_run_on_target=True) is None

    def test_use_global_flag_remaps_compvalue(self):
        """Only type bit 0x04 (Use Global) makes CompValue a FormID."""
        out = convert_ctda(_tes4_ctda(type_byte=0x04, comp=0x00001234, func=58,
                                      p1=0x5678), offset=1)
        assert struct.unpack_from('<I', out, 4)[0] == 0x01001234

    @pytest.mark.parametrize('type_byte, func, slot', [
        (0x84, 58, 4),     # `< GameDaysPassed` as the compared global
        (0x00, 74, 12),    # GetGlobalValue(GameDaysPassed)
    ])
    def test_game_days_passed_reads_the_whole_day_global(self, type_byte,
                                                          func, slot):
        """Oblivion's GameDaysPassed counts whole days, Skyrim's carries the
        day's fraction: `StartDay < GameDaysPassed` passed the moment Jayred
        Ice-Veins stored the day, handing over the bone arrows at once."""
        raw = _tes4_ctda(type_byte=type_byte, comp=0x39, func=func, p1=0x39)
        try:
            set_whole_day_global(0x01ABCDEF)
            assert struct.unpack_from(
                '<I', convert_ctda(raw, offset=1), slot)[0] == 0x01ABCDEF
            set_whole_day_global(0)
            assert struct.unpack_from(
                '<I', convert_ctda(raw, offset=1), slot)[0] == 0x39
        finally:
            set_whole_day_global(0)

    @pytest.mark.parametrize('fnam, whole', [('s', True), ('f', False)])
    def test_whole_day_clock_follows_the_authored_global_type(self, fnam,
                                                              whole):
        """Oblivion declares GameDaysPassed Short; FO3/FNV declare it Float
        and already count fractions like Skyrim, so they get no day clock."""
        glob = {'Signature': 'GLOB', 'EditorID': 'GameDaysPassed',
                'FNAM.Type': fnam}
        assert _source_counts_whole_days({'GLOB': [glob]}, None) is whole

    def test_notequal_operator_not_treated_as_use_global(self):
        out = convert_ctda(_tes4_ctda(type_byte=0x20, comp=0x3F800000), offset=1)
        assert struct.unpack_from('<I', out, 4)[0] == 0x3F800000

    def test_param_remapping(self):
        """Both params shift when both are FormIDs — func 60
        GetFactionRankDifference(ptFaction, ptActor)."""
        out = convert_ctda(_tes4_ctda(func=60, p1=0x00012345, p2=0x00023456),
                           offset=1)
        assert struct.unpack_from('<I', out, 12)[0] == 0x01012345
        assert struct.unpack_from('<I', out, 16)[0] == 0x01023456

    def test_engine_fixed_formids_not_remapped(self):
        """Player (0x14) and other low engine FormIDs pass through."""
        out = convert_ctda(_tes4_ctda(p1=0x14), offset=1)
        assert struct.unpack_from('<I', out, 12)[0] == 0x14

    def test_engine_fixed_items_name_skyrim_records(self):
        """GetItemCount(Gold001) counts the Skyrim gold the player carries."""
        out = convert_ctda(_tes4_ctda(func=47, p1=0x0F), offset=1)
        assert struct.unpack_from('<I', out, 12)[0] == 0x0000000F
        out = convert_ctda(_tes4_ctda(func=47, p1=0x0B), offset=1)
        assert struct.unpack_from('<I', out, 12)[0] == 0x0003A070

    def test_value_params_are_never_remapped(self):
        """A non-FormID param must survive the load-order shift untouched.

        Regression: every param was remapped unconditionally, so
        GetBaseActorValue(Speechcraft=32) became FormID 0x01000020. Skyrim
        indexes its actor-value table with that param directly, so the engine
        read 16.7M entries past the end and crashed (EXCEPTION_ACCESS_VIOLATION
        in the dialogue menu) the moment any converted NPC was spoken to.
        """
        # 277 GetBaseActorValue(ptActorValue) — the crash from Nehrim's
        # trainer topics (LehrerWortgewandheit05 / INFO 00207614).  The param
        # is TRANSLATED between the two games' actor-value tables (Speechcraft
        # 32 -> Speech 17), never load-order remapped.
        out = convert_ctda(_tes4_ctda(func=277, p1=32), offset=1)
        assert struct.unpack_from('<I', out, 12)[0] == 17
        # 14 GetActorValue(ptActorValue)
        out = convert_ctda(_tes4_ctda(func=14, p1=32), offset=1)
        assert struct.unpack_from('<I', out, 12)[0] == 17
        # 70 GetIsSex(ptSex) / 131 GetPCIsSex(ptSex) — 0/1 enums
        for func in (70, 131):
            out = convert_ctda(_tes4_ctda(func=func, p1=1), offset=1)
            assert struct.unpack_from('<I', out, 12)[0] == 1
        # 247 GetIsUsedItemType(ptFormType)
        out = convert_ctda(_tes4_ctda(func=247, p1=41), offset=1)
        assert struct.unpack_from('<I', out, 12)[0] == 41

    def test_actor_value_param_translated_between_tables(self):
        """ptActorValue is a RAW INDEX into each game's actor-value table, and
        the two tables share no entries — TES4 0 is Strength, TES5 0 is
        Aggression; TES4 5 is Endurance, TES5 5 is Assistance.

        Regression: the index was passed through unchanged, so every skill gate
        read an unrelated value. Skills must be translated to their TES5 slot.
        """
        for tes4_av, tes5_av in ((12, 10),   # Armorer     -> Smithing
                                 (14, 6),    # Blade       -> OneHanded
                                 (16, 6),    # Blunt       -> OneHanded
                                 (24, 18),   # Mysticism   -> Alteration
                                 (28, 8),    # Marksman    -> Archery
                                 (29, 17),   # Mercantile  -> Speech
                                 (30, 14),   # Security    -> Lockpicking
                                 (32, 17),   # Speechcraft -> Speech
                                 (MW_ENCHANT_SKILL + 12, 23)):
            for func in (14, 277):
                out = convert_ctda(_tes4_ctda(func=func, p1=tes4_av), offset=1)
                assert out is not None
                assert struct.unpack_from('<I', out, 12)[0] == tes5_av

    @staticmethod
    def _split(op: int, or_flag: int = 0) -> list:
        """(type byte, AV) of each TES5 CTDA a Blade `op 50` condition becomes."""
        from tes5_import.base.conditions import convert_ctda_list_with_strings
        raw = _tes4_ctda(type_byte=(op << 5) | or_flag, comp=0x42480000, func=14, p1=14)
        rec = {'FormID': '01000001', 'Condition[0].Raw': raw.hex()}
        return [(c[0], struct.unpack_from('<I', c, 12)[0]) for c, _s in
                convert_ctda_list_with_strings(rec, {}, 0x01000000)]

    def test_split_skill_at_least_is_either_half(self):
        """Blade >= 50 passes on One-Handed OR Two-Handed."""
        assert self._split(3) == [(0x60 | CTDA_OR, 6), (0x60, 7)]

    def test_split_skill_below_is_both_halves(self):
        """Blade < 50 needs One-Handed AND Two-Handed below it."""
        assert self._split(4) == [(0x80, 6), (0x80, 7)]

    def test_base_read_is_never_split(self):
        """Nehrim's trainer cap GetBaseAV Blade < 90 gates a write to One-Handed."""
        from tes5_import.base.split_skill_conditions import split_skill_ctdas
        cap = _tes4_ctda(type_byte=0x80, func=277, p1=14)
        assert split_skill_ctdas(cap, b'converted') == [b'converted']

    def test_fallout_splits_melee_weapons_not_critical_chance(self):
        """FNV's 38 is Melee Weapons and splits; its 14 is Critical Chance and does not."""
        from tes5_import.base.split_skill_conditions import split_skill_ctdas
        crit = _tes4_ctda(type_byte=0x60, func=14, p1=14) + b'\0' * 4
        assert split_skill_ctdas(crit, b'converted') == [b'converted']
        melee = _tes4_ctda(type_byte=0x60, func=14, p1=38) + b'\0' * 4
        assert len(split_skill_ctdas(melee, convert_ctda(melee, offset=1))) == 2

    def test_split_skill_below_inside_or_group_keeps_one_test(self):
        """An AND pair cannot sit inside an OR group, so One-Handed alone remains."""
        assert self._split(4, CTDA_OR) == [(0x80, 6)]

    def test_player_infamy_reads_the_scripts_global(self, monkeypatch):
        """Run-on-target Infamy >= 100 reads TES4Infamy; the speaker's own Infamy stays an AV."""
        from tes5_import.base import owned_records
        monkeypatch.setitem(owned_records.WELL_KNOWN_PROPERTIES, 'TES4Infamy', 0x01000ABC)
        player = convert_ctda(_tes4_ctda(type_byte=0x62, comp=0x42C80000, func=14, p1=39), offset=1)
        assert (player[0], struct.unpack_from('<HxxI', player, 8)) == (0x60, (74, 0x01000ABC))
        speaker = convert_ctda(_tes4_ctda(type_byte=0x60, comp=0x42480000, func=14, p1=39), offset=1)
        assert struct.unpack_from('<HxxI', speaker, 8) == (14, 61)

    def test_fame_and_infamy_functions_read_the_scripts_globals(self, monkeypatch):
        """GetPCFame >= 5 and GetPCInfamy == 0 ask about the player whoever they run on; unowned, they drop."""
        from tes5_import.base import owned_records
        fame = _tes4_ctda(type_byte=0x60, comp=0x40A00000, func=249)
        infamy = _tes4_ctda(type_byte=0x02, func=251)
        for name in ('TES4Fame', 'TES4Infamy'):
            monkeypatch.delitem(owned_records.WELL_KNOWN_PROPERTIES, name, raising=False)
        assert convert_ctda(fame, offset=1) is convert_ctda(infamy, offset=1) is None
        monkeypatch.setitem(owned_records.WELL_KNOWN_PROPERTIES, 'TES4Fame', 0x01000ABD)
        monkeypatch.setitem(owned_records.WELL_KNOWN_PROPERTIES, 'TES4Infamy', 0x01000ABC)
        read = [convert_ctda(raw, offset=1) for raw in (fame, infamy)]
        assert [(c[0], *struct.unpack_from('<HxxI', c, 8)) for c in read] == [
            (0x60, 74, 0x01000ABD), (0x00, 74, 0x01000ABC)]

    def test_npc_attribute_conditions_dropped(self):
        """An NPC's own attribute has no Skyrim value or global, so its gate drops (fails open).

        Passed through verbatim, Strength 0 became Aggression, a 0-3 enum that never reaches 30.
        """
        for attr in range(8):
            for func in (14, 277):
                assert convert_ctda(_tes4_ctda(func=func, p1=attr),
                                    offset=1) is None

    def test_player_attribute_reads_its_global(self, monkeypatch):
        """Run-on-target Strength >= 30 (the Fighters Guild's gate) reads TES4PlayerStrength."""
        from tes5_import.base import owned_records
        monkeypatch.setitem(owned_records.WELL_KNOWN_PROPERTIES, 'TES4PlayerStrength', 0x01000A01)
        player = convert_ctda(_tes4_ctda(type_byte=0x62, comp=0x41F00000, func=14, p1=0), offset=1)
        assert (player[0], struct.unpack_from('<HxxI', player, 8)) == (0x60, (74, 0x01000A01))

    def test_get_vampire_tests_the_vampirism_effect(self, monkeypatch):
        """GetVampire becomes HasMagicEffectKeyword on VAMP's family; with no family it drops."""
        from tes5_import.base import owned_records
        from tes5_import.base.constants import mgef_family_keyword_name
        ctda = _tes4_ctda(type_byte=0x02, func=40)
        assert convert_ctda(ctda, offset=1) is None
        monkeypatch.setitem(owned_records.WELL_KNOWN_PROPERTIES,
                            mgef_family_keyword_name('VAMP'), 0x01000B01)
        out = convert_ctda(ctda, offset=1)
        assert struct.unpack_from('<HxxIxxxxI', out, 8) == (699, 0x01000B01, 1)

    def test_quest_stage_param2_not_remapped(self):
        """59 GetStageDone(ptQuest, ptQuestStage): p1 is a FormID, p2 is the
        stage NUMBER and must stay a small integer."""
        out = convert_ctda(_tes4_ctda(func=59, p1=0x00012345, p2=30), offset=1)
        assert struct.unpack_from('<I', out, 12)[0] == 0x01012345
        assert struct.unpack_from('<I', out, 16)[0] == 30

    def test_formid_param_table_matches_xedit(self):
        """Spot-check the generated table against xEdit's TES5 definitions."""
        from tes5_import.generated.ctda_param_types import CTDA_FORMID_PARAMS
        assert CTDA_FORMID_PARAMS[72] == frozenset({1})      # GetIsID
        assert CTDA_FORMID_PARAMS[59] == frozenset({1})      # GetStageDone
        assert CTDA_FORMID_PARAMS[60] == frozenset({1, 2})   # GetFactionRankDiff
        assert 277 not in CTDA_FORMID_PARAMS                 # GetBaseActorValue
        assert 14 not in CTDA_FORMID_PARAMS                  # GetActorValue
        assert 70 not in CTDA_FORMID_PARAMS                  # GetIsSex

    def test_dropped_functions(self):
        """TES4-only / index-reused functions return None (e.g. 224 is reused
        as GetVATSMode in TES5, 104 IsYielding was removed)."""
        for func in (104, 224, 249, 264):
            assert convert_ctda(_tes4_ctda(func=func), offset=0) is None

    def test_chargen_fallback_strips_only_the_choice_gate(self):
        """The fail-open fallback for an all-gated chargen topic: a copy of
        the first gated INFO with a new FormID and ONLY the choice-global
        CTDA removed.  Without it, any miss in the choice chain hid the
        Emperor's whole post-birthsign topic (all 13 INFOs failed together)
        and the quest soft-locked at stage 44."""
        from tes5_import.dialogue.groups import _strip_chargen_choice_gate
        from tes5_import.base.writer import (pack_record, pack_subrecord,
                                        pack_string_subrecord)
        glob_fid = 0x0118E177
        gate = struct.pack('<B3xIHHIIII I', 0,
                           struct.unpack('<I', struct.pack('<f', 6.0))[0],
                           74, 0, glob_fid, 0, 0, 0, 0xFFFFFFFF)
        keep = struct.pack('<B3xIHHIIII I', 0,
                           struct.unpack('<I', struct.pack('<f', 44.0))[0],
                           58, 0, 0x0102466E, 0, 0, 0, 0xFFFFFFFF)
        subs = pack_string_subrecord('NAM1', 'Your stars are not mine.')
        subs += pack_subrecord('CTDA', keep)
        subs += pack_subrecord('CTDA', gate)
        rec = pack_record('INFO', 0x01032472, 0, subs)
        out = _strip_chargen_choice_gate(rec, 0x0118E160, {glob_fid})
        assert out, 'fallback build failed'
        # New FormID, one CTDA gone, the stage gate and text intact.
        assert struct.unpack_from('<I', out, 12)[0] == 0x0118E160
        assert out.count(b'CTDA') == 1
        assert struct.unpack_from('<I', rec, 4)[0] - 38 == \
            struct.unpack_from('<I', out, 4)[0]   # 6+32 bytes removed
        assert b'Your stars are not mine.' in out

    def test_chargen_choice_conditions_read_the_menu_global(self):
        """GetIsPlayerBirthsign (224) is dead in Skyrim, so the Emperor's 13
        'Your stars are not mine. Today the <sign>...' INFOs all fell to the
        first one regardless of the pick.  With the chargen-menu plan
        registered, the condition becomes GetGlobalValue(<choice GLOB>) ==
        menu index + 1 — the same value the converted ShowBirthsignMenu
        writes on selection."""
        from tes5_import.base.conditions import set_chargen_choice
        glob_fid = 0x0118E177
        set_chargen_choice({224: (glob_fid, {0x01FD93: 5})})
        try:
            one = 0x3F800000    # 1.0f raw
            # == 1 (the authored form): passes only when the sign matches.
            out = convert_ctda(_tes4_ctda(func=224, p1=0x0001FD93, comp=one),
                               offset=1)
            assert out is not None
            assert struct.unpack_from('<H', out, 8)[0] == 74  # GetGlobalValue
            assert struct.unpack_from('<I', out, 12)[0] == glob_fid
            assert struct.unpack_from('<f', out, 4)[0] == 6.0  # index 5 + 1
            assert (out[0] >> 5) == 0                          # ==
            # == 0 (negated): must become != index+1.
            out = convert_ctda(_tes4_ctda(func=224, p1=0x0001FD93, comp=0),
                               offset=1)
            assert (out[0] >> 5) == 1                          # !=
            assert struct.unpack_from('<f', out, 4)[0] == 6.0
            # A sign that never made the menu: condition dropped as before.
            assert convert_ctda(_tes4_ctda(func=224, p1=0x0001AAAA, comp=one),
                                offset=1) is None
        finally:
            set_chargen_choice({})

    def test_disposition_becomes_relationship_rank(self):
        """GetDisposition maps onto Skyrim's relationship rank, not dropped.

        Skyrim's disposition system is Relationship Rank (-4..4, default 0),
        read by CONDITION 403 against the player. Oblivion's 0-100 scale tiers
        onto it, so the ORDER of a game's dialogue tiers survives: a line
        gated on high disposition stays gated more tightly than a neutral one.
        Dropping the condition instead (the old behaviour) made every tier of
        a greeting fire at once on the same NPC.

        403 is the CTDA index (opcode 0x1193 - 0x1000); the function occupies
        ROW 419 of the engine's table, and using the row number instead emits
        GetObjectiveCompleted(Quest, Integer). Vanilla Skyrim.esm uses 403 in
        298 INFO conditions and 419 in none.
        """
        cases = [(10.0, -2), (30.0, -1), (50.0, 0), (70.0, 1), (90.0, 2)]
        for disposition, want_rank in cases:
            comp = struct.unpack('<I', struct.pack('<f', disposition))[0]
            out = convert_ctda(_tes4_ctda(func=76, comp=comp), offset=0)
            assert out is not None, f'disposition {disposition} was dropped'
            assert struct.unpack_from('<H', out, 8)[0] == 403
            assert struct.unpack_from('<f', out, 4)[0] == want_rank
            # The parameter is an ACTOR (engine param type 0x06), so the player
            # is PlayerRef 0x14 -- the placed reference -- NOT the player base
            # NPC 0x7 that GetIsID (param type 0x15, ObjectID) takes. Passing
            # 0x7 handed the engine a TESNPC where it dereferenced an Actor and
            # crashed on the first GREETING (EXCEPTION_ACCESS_VIOLATION, player
            # TESNPC 0x7 in RSI). Vanilla Skyrim.esm passes 0x14 or 0, never
            # 0x7, in all 234 uses.
            assert struct.unpack_from('<I', out, 12)[0] == 0x00000014

    def test_disposition_param_survives_load_order_offset(self):
        """PlayerRef 0x14 must not be shifted onto the converted plugin.

        Engine-fixed forms below object id 0x100 pass through unchanged; a
        remapped 0x01000014 would be a dangling reference.
        """
        comp = struct.unpack('<I', struct.pack('<f', 70.0))[0]
        out = convert_ctda(_tes4_ctda(func=76, comp=comp), offset=1)
        assert struct.unpack_from('<I', out, 12)[0] == 0x00000014

    def test_synthesized_player_param_matches_engine_param_type(self):
        """A player param must match its function's engine parameter TYPE.

        The engine distinguishes references from base forms, and the right
        player id differs between them:

            type 0x04 ObjectReferenceID / 0x06 Actor -> PlayerRef  0x14
            type 0x15 ObjectID          / 0x19 Actor Base -> Player 0x07

        Feeding a base form to a function that dereferences an Actor crashes
        the process. Reusing GetIsID's 0x7 for GetRelationshipRank did exactly
        that: EXCEPTION_ACCESS_VIOLATION on the first GREETING.

        Skipped when the extracted engine tables are absent (they are produced
        from a local Skyrim install by tools/disasm/dialog_engine_extract.py).
        """
        import json
        import os
        tables = os.path.join(os.path.dirname(os.path.dirname(
            os.path.abspath(__file__))), 'tes5_import',
            'dialog_engine_tables.json')
        if not os.path.exists(tables):
            pytest.skip('engine tables not extracted')
        with open(tables, encoding='utf-8') as fh:
            funcs = {f['ctda_index']: f for f in json.load(fh)['functions']
                     if f.get('ctda_index') is not None}

        REFERENCE_TYPES = {0x04, 0x06}
        BASE_FORM_TYPES = {0x15, 0x19}
        comp = struct.unpack('<I', struct.pack('<f', 70.0))[0]
        # (TES4 function the converter rewrites, the id it synthesizes)
        for tes4_func in (76,):          # GetDisposition -> GetRelationshipRank
            out = convert_ctda(_tes4_ctda(func=tes4_func, comp=comp), offset=0)
            assert out is not None
            emitted_func = struct.unpack_from('<H', out, 8)[0]
            emitted_param = struct.unpack_from('<I', out, 12)[0]
            spec = funcs.get(emitted_func)
            assert spec, f'function {emitted_func} not in the engine table'
            ptype = spec['params'][0]['type']
            if ptype in REFERENCE_TYPES:
                assert emitted_param == 0x00000014, (
                    f'{spec["name"]} takes {spec["params"][0]["name"]} '
                    f'(type {ptype:#04x}, a reference) but got '
                    f'{emitted_param:#x}; PlayerRef is 0x14')
            elif ptype in BASE_FORM_TYPES:
                assert emitted_param == 0x00000007, (
                    f'{spec["name"]} takes a base form but got '
                    f'{emitted_param:#x}; the Player NPC is 0x07')

    def test_remapped_functions(self):
        """Same-name functions at moved indices are remapped (xEdit join)."""
        out = convert_ctda(_tes4_ctda(func=101), offset=0)  # IsWeaponOut
        assert struct.unpack_from('<H', out, 8)[0] == 263

    def test_gettalkedtopc_passes_through(self):
        """Func 50 = GetTalkedToPC in BOTH games (xEdit tables agree) —
        it must NOT be dropped; it gates most first/repeat greetings."""
        out = convert_ctda(_tes4_ctda(func=50), offset=0)
        assert out is not None
        assert struct.unpack_from('<H', out, 8)[0] == 50

    def test_gettalkedtopc_reads_the_talked_to_faction(self, monkeypatch):
        """With the plugin's TES4TalkedToPC faction, GetTalkedToPC == 0 becomes GetInFaction on it, comparison kept."""
        from tes5_import.base import owned_records
        monkeypatch.setitem(owned_records.WELL_KNOWN_PROPERTIES, 'TES4TalkedToPC', 0x01000C01)
        out = convert_ctda(_tes4_ctda(type_byte=0x00, comp=0, func=50), offset=1)
        assert (out[0], struct.unpack_from('<IHxxI', out, 4)) == (0x00, (0, 71, 0x01000C01))

    def test_or_chain_repaired_after_drop(self):
        """Dropping the last member of an OR chain must clear the dangling
        OR flag on the new last condition."""
        rec = {
            'Condition[0].Raw': _tes4_ctda(type_byte=CTDA_OR).hex(),
            'Condition[1].Raw': _tes4_ctda(func=104).hex(),  # dropped
        }
        out = convert_ctda_list(rec, offset=0)
        assert len(out) == 1
        assert out[0][0] & CTDA_OR == 0

    def test_build_or_chain_flags(self):
        """OR flag on all but the last chain member."""
        packed = build_or_chain(FUNC_GET_IS_VOICE_TYPE, [1, 2, 3])
        ctdas = []
        pos = 0
        while pos < len(packed):
            size = struct.unpack_from('<H', packed, pos+4)[0]
            ctdas.append(packed[pos+6:pos+6+size])
            pos += 6 + size
        assert len(ctdas) == 3
        assert all(c[0] & CTDA_OR for c in ctdas[:-1])
        assert ctdas[-1][0] & CTDA_OR == 0

    def test_read_getisid_fids(self):
        rec = {
            'Condition[0].Raw': _tes4_ctda(func=72, p1=0x00012345).hex(),
            'Condition[1].Raw': _tes4_ctda(type_byte=0x20, func=72,
                                           p1=0x00099999).hex(),  # negated
        }
        fids = read_getisid_fids(rec, offset=1)
        assert fids == {0x01012345}
        assert has_positive_getisid(rec)


# ---------------------------------------------------------------------------
# DIAL
# ---------------------------------------------------------------------------

class TestDIAL:
    def test_data_byte_order(self):
        """DIAL DATA on-disk = TopicFlags(U8) + Category(U8) + Subtype(U16).

        The engine indexes per-category topic tables by byte 1 at startup;
        writing the subtype there yields an out-of-range category and an
        EXCEPTION_ACCESS_VIOLATION while initializing topics (the 2026-06-18
        crash: TESTopic "Seen" / TESQuest "Charactergen").
        """
        rec = {'FormID': '00000105', 'RecordFlags': '0',
               'EditorID': 'Seen', 'DATA.Type': '4'}
        out = convert_DIAL(rec, info_count=0, dlbr_fid=0, quest_fid=0x01000ABC,
                           category=5, subtype=51, snam=b'NOTA')
        data = _find_subrecord(out, b'DATA')
        assert data is not None and len(data) == 4
        assert data[0] == 0, "byte 0 = topic flags"
        assert data[1] == 5, "byte 1 = category (Detection)"
        assert struct.unpack_from('<H', data, 2)[0] == 51, "bytes 2-3 = subtype"

    def test_subrecord_order(self):
        rec = {'FormID': '00001234', 'RecordFlags': '0',
               'EditorID': 'TestTopic', 'FULL': 'Test', 'DATA.Type': '0'}
        out = convert_DIAL(rec, info_count=3, dlbr_fid=0x01F00001,
                           quest_fid=0x01000ABC, category=0, subtype=0,
                           snam=b'CUST')
        assert _sub_order(out) == ['EDID', 'FULL', 'PNAM', 'BNAM', 'QNAM',
                                   'DATA', 'SNAM', 'TIFC']
        assert struct.unpack('<I', _find_subrecord(out, b'TIFC'))[0] == 3
        assert _find_subrecord(out, b'SNAM') == b'CUST'

    def test_classify_reserved_edids_match_vanilla(self):
        """Reserved-EDID subtypes must be the REAL on-disk numbers from
        Skyrim.esm (xEdit's display enum is shifted: real Hello=73 not 79)."""
        expected = {
            'GREETING': (7, 73, b'HELO'),
            'GOODBYE':  (7, 72, b'GBYE'),
            'Attack':   (3, 20, b'ATCK'),
            'Hit':      (3, 23, b'HIT_'),
            'Flee':     (3, 24, b'FLEE'),
            'Trespass': (3, 43, b'TRES'),
            'Seen':     (5, 51, b'NOTA'),
            'Lost':     (5, 57, b'LOTN'),
            'AcceptYield':     (3, 34, b'ACYI'),
            'MurderNoCrime':   (3, 39, b'MUNC'),
            'TrespassNoCrime': (3, 42, b'TRAN'),
            'AlertIdle':       (5, 49, b'ALIL'),
            'AlertToNormal':   (5, 54, b'ALTN'),
            'LostToCombat':    (5, 58, b'LOTC'),
        }
        for edid, (cat, sub, snam) in expected.items():
            c, s, sn, bark = classify_topic(edid, DIAL_TYPE_TOPIC)
            assert (c, s, sn) == (cat, sub, snam), edid
            assert bark

    def test_classify_categories_in_engine_range(self):
        for edid in list(_EDID_SUBTYPE) + ['SomeCustomTopic', '']:
            for dtype in range(7):
                cat, sub, snam, _bark = classify_topic(edid, dtype)
                assert 0 <= cat <= 7, f"{edid}/{dtype}: category {cat}"
                assert len(snam) == 4
                assert 0 <= sub <= 102

    def test_classify_type_fallbacks(self):
        assert classify_topic('Foo', DIAL_TYPE_COMBAT)[3] is True
        assert classify_topic('Foo', DIAL_TYPE_DETECTION)[0] == 5
        assert classify_topic('Foo', DIAL_TYPE_MISC)[0] == 7
        cat, sub, snam, bark = classify_topic('Foo', DIAL_TYPE_CONVERSATION)
        assert (cat, sub, snam, bark) == (0, 0, b'CUST', False)

    def test_should_skip(self):
        assert should_skip_dial({'DATA.Type': str(DIAL_TYPE_PERSUASION)})
        assert should_skip_dial({'DATA.Type': str(DIAL_TYPE_SERVICE)})
        assert should_skip_dial({'DATA.Type': '0', 'EditorID': 'ANY'})
        assert should_skip_dial({'DATA.Type': '0', 'EditorID': 'TestFoo'})
        assert not should_skip_dial({'DATA.Type': '0', 'EditorID': 'Rumors'})

    def test_emotion_response_topics_are_not_converted(self):
        """Oblivion's emotion-response channels have no Skyrim equivalent.

        The engine picks these after a player line to voice the NPC's reaction;
        Skyrim has no such channel, so converting them produced player-visible
        topics ("SadGeneral", "AngerReceive", ...) hanging off every greeting.
        """
        for edid in ('SadGeneral', 'QuestionGeneral', 'FearGeneral',
                     'AngerReceive', 'HappyReceive', 'SurpriseReceive',
                     'FollowupNegative', 'FollowupPositive', 'AnswerNegative',
                     'AnswerPositive', 'AnswerStatus', 'NeutralReceive',
                     'Question'):
            assert should_skip_dial(
                {'DATA.Type': str(DIAL_TYPE_CONVERSATION), 'EditorID': edid}), \
                f'{edid} should not be converted'

        # Rumors is the ONE Oblivion conversation channel Skyrim does have
        # (subtype 2 RUMO), so it must still convert...
        assert not should_skip_dial(
            {'DATA.Type': str(DIAL_TYPE_CONVERSATION),
             'EditorID': 'INFOGENERAL'})
        # ...and CharGenEmperor sits inside the emotion block's FormID range
        # (0002410E..0002411C) but is a real main-quest conversation. This is
        # why the skip list names topics instead of skipping the range.
        assert not should_skip_dial(
            {'DATA.Type': str(DIAL_TYPE_CONVERSATION),
             'EditorID': 'CharGenEmperor'})


# ---------------------------------------------------------------------------
# INFO
# ---------------------------------------------------------------------------

class TestINFO:
    def _rec(self, **extra):
        rec = {'FormID': '00012345', 'RecordFlags': '0',
               'DATA.Flags': '0', 'ResponseCount': '0',
               'ChoiceCount': '0', 'ConditionCount': '0'}
        rec.update(extra)
        return rec

    def test_enam_flag_masking(self):
        """Only bit-compatible flags survive (Goodbye/Random/SayOnce/
        InfoRefusal/RandomEnd = 0x37); Run Immediately (0x08) must not."""
        out = convert_INFO(self._rec(**{'DATA.Flags': str(0xFF)}))
        enam = _find_subrecord(out, b'ENAM')
        assert len(enam) == 4
        assert struct.unpack_from('<H', enam, 0)[0] == 0x37

    def test_trdt_24_bytes(self):
        out = convert_INFO(self._rec(
            ResponseCount='1', **{
                'Response[0].ResponseText': 'Hello there.',
                'Response[0].EmotionType': '1',
                'Response[0].EmotionValue': '150',   # clamped to 100
                'Response[0].ResponseNumber': '1',
            }))
        trdt = _find_subrecord(out, b'TRDT')
        assert len(trdt) == 24
        assert struct.unpack_from('<Ii', trdt, 0) == (1, 100)
        assert trdt[12] == 1  # response number
        assert _find_subrecord(out, b'NAM1').rstrip(b'\x00') == b'Hello there.'
        assert _find_subrecord(out, b'NAM2') is not None
        assert _find_subrecord(out, b'NAM3') is not None

    def test_tclt_choices(self):
        set_formid_index_offset(1)
        try:
            out = convert_INFO(self._rec(
                ChoiceCount='2', **{'Choice[0]': '00001111',
                                    'Choice[1]': '00002222'}))
        finally:
            set_formid_index_offset(0)
        tclts = _find_all_subrecords(out, b'TCLT')
        assert [struct.unpack('<I', t)[0] for t in tclts] \
            == [0x01001111, 0x01002222]

    def test_tclt_drops_choices_into_topics_the_master_never_emitted(self):
        """A choice into a master topic missing from the master's output dangles; the engine loops on it.

        Better Cities Resources.esm linked 445 choices to Oblivion's TRANSITION/AnswerNegative family.
        """
        class _Master:
            """A converted master in slot 01 that emitted only topic 01001111."""
            def owns(self, fid):
                return fid >> 24 == 1

            def __contains__(self, fid):
                return fid == 0x01001111

        rec = self._rec(ChoiceCount='2', **{'Choice[0]': '00001111', 'Choice[1]': '00002222'})
        set_formid_index_offset(1)
        try:
            assert set_unemitted_topics({'INFO': [rec]}, _Master()) == 1
            out = convert_INFO(rec)
        finally:
            set_unemitted_topics({}, None)
            set_formid_index_offset(0)
        tclts = _find_all_subrecords(out, b'TCLT')
        assert [struct.unpack('<I', t)[0] for t in tclts] == [0x01001111]

    def test_injected_ctdas_precede_converted(self):
        """Injected gates come BEFORE translated TES4 conditions so their OR
        chains stay isolated from any trailing TES4 OR flags."""
        from tes5_import.record_types.common import pack_subrecord
        injected = pack_subrecord(
            'CTDA', build_ctda(FUNC_GET_IS_VOICE_TYPE, param1=0x01000AAA))
        out = convert_INFO(
            self._rec(ConditionCount='1',
                      **{'Condition[0].Raw': _tes4_ctda(func=72,
                                                        p1=0x1234).hex()}),
            injected_ctdas=injected)
        ctdas = _find_all_subrecords(out, b'CTDA')
        assert len(ctdas) == 2
        assert struct.unpack_from('<H', ctdas[0], 8)[0] == FUNC_GET_IS_VOICE_TYPE
        assert struct.unpack_from('<H', ctdas[1], 8)[0] == 72

    def test_small_injected_gate_precedes_long_converted_or_chain(self):
        """A 3-way OR group of TES4 GetInCell sorts after the 1-condition gate."""
        from tes5_import.record_types.common import pack_subrecord
        injected = pack_subrecord('CTDA', build_ctda(FUNC_GET_IS_ID,
                                                     param1=0x01000AAA))
        conds = {'Condition[%d].Raw' % i: _tes4_ctda(
            type_byte=CTDA_OR if i < 2 else 0, func=67, p1=0x100 + i).hex()
            for i in range(3)}
        out = convert_INFO(self._rec(ConditionCount='3', **conds),
                           injected_ctdas=injected)
        ctdas = _find_all_subrecords(out, b'CTDA')
        assert [struct.unpack_from('<H', c, 8)[0] for c in ctdas] == \
            [FUNC_GET_IS_ID, 67, 67, 67]
        assert [c[0] & CTDA_OR for c in ctdas] == [0, 1, 1, 0]


class TestConditionOrder:
    """order_condition_groups: whole OR groups, VM reads last, then smallest."""

    @staticmethod
    def _pair(func, is_or=False, cis2=None):
        return build_ctda(func, param1=func, is_or=is_or), cis2

    @staticmethod
    def _funcs(pairs):
        return [struct.unpack_from('<H', c, 8)[0] for c, _ in pairs]

    def test_groups_sort_by_size_and_vm_reads_go_last(self):
        """Singles first, the 3-way OR group next, the VM read (with its CIS2) last."""
        pairs = [self._pair(629, cis2='::convCount_var'),
                 self._pair(67, is_or=True), self._pair(68, is_or=True),
                 self._pair(69),
                 self._pair(72)]
        out = order_condition_groups(pairs)
        assert self._funcs(out) == [72, 67, 68, 69, 629]
        assert out[-1][1] == '::convCount_var'

    def test_or_group_is_never_split_and_order_is_stable(self):
        """Equal-size groups keep their order; the 2-way OR group moves whole."""
        pairs = [self._pair(74), self._pair(72, is_or=True), self._pair(426),
                 self._pair(58)]
        out = order_condition_groups(pairs)
        assert self._funcs(out) == [74, 58, 72, 426]
        assert [c[0] & CTDA_OR for c, _ in out] == [0, 0, 1, 0]


# ---------------------------------------------------------------------------
# QUST
# ---------------------------------------------------------------------------

class TestQUST:
    def test_dnam_layout(self):
        """DNAM = Flags(U16) Priority(U8) FormVer(U8=0) Unknown(4) Type(U32);
        SGE quests also get StartsEnabled (0x10) so they run from a new game."""
        out = convert_QUST({'FormID': '00010602', 'RecordFlags': '0',
                            'EditorID': 'MQ01', 'DATA.Flags': '1',
                            'DATA.Priority': '30', 'StageCount': '0'})
        dnam = _find_subrecord(out, b'DNAM')
        assert len(dnam) == 12
        flags, prio, formver = struct.unpack_from('<HBB', dnam, 0)
        assert flags & 0x0001 and flags & 0x0010
        assert not flags & 0x8000, "HasDialogueData must never be set"
        assert prio == 30
        assert formver == 0

    #: Charactergen stage 17 log entry 1: GetQuestVariable(0002466E, 19) == 1.
    DEBUG_CTDA = '000000000000803f4f0000006e4602001300000000000000'

    def _chargen(self):
        """A one-stage Charactergen export whose entry 1 is the debug note."""
        return {
            'FormID': '0002466E', 'RecordFlags': '0',
            'EditorID': 'Charactergen', 'DATA.Flags': '0', 'StageCount': '1',
            'Stage[0].Index': '17', 'Stage[0].LogCount': '2',
            'Stage[0].Log[0].Flags': '0',
            'Stage[0].Log[1].Flags': '0',
            'Stage[0].Log[1].Text': 'DEBUG: Stage 17: Emperor approaches',
            'Stage[0].Log[1].ConditionCount': '1',
            'Stage[0].Log[1].Condition[0].Raw': self.DEBUG_CTDA,
        }

    def test_stage_log_entry_conditions_are_written(self):
        """A log entry's own CTDAs decide whether its text displays, and the
        importer used to drop them -- which is why 24 'DEBUG:'/'TEMP:' notes
        reached the player's journal during Oblivion's chargen. The variable
        name rides along as CIS2 so Skyrim can read it.

        See: docs/commentary/tes5_import_quest.md#stage-log-entry-conditions
        """
        sv = {0x02466E: {19: 'debug'}}
        out = convert_QUST(self._chargen(), script_vars=sv)
        assert len(_find_all_subrecords(out, b'CTDA')) == 1
        assert b'debug' in _find_subrecord(out, b'CIS2').lower()
        assert b'DEBUG: Stage 17' in _find_subrecord(out, b'CNAM')

    def test_never_assigned_gate_mints_no_objective(self):
        """The journal line is gated by its CTDA, but a HUD objective carries
        no condition of its own -- so an entry gated on a variable nothing
        assigns must not become one.

        See: docs/commentary/tes5_import_quest.md#stage-log-entry-conditions
        """
        sv = {0x02466E: {19: 'debug'}}
        set_assigned_var_names({'convtimer'})
        try:
            out = convert_QUST(self._chargen(), script_vars=sv)
        finally:
            set_assigned_var_names(None)
        assert _find_all_subrecords(out, b'QOBJ') == []

    def test_assigned_gate_still_mints_its_objective(self):
        """THE REGRESSION THAT MATTERS. Gating on a script variable is the
        ORDINARY way Oblivion picks between journal variants (SE46's Mania vs
        Dementia lines). Only a NEVER-ASSIGNED variable is a debug switch.

        See: docs/commentary/tes5_import_quest.md#stage-log-entry-conditions
        """
        sv = {0x02466E: {19: 'debug'}}
        set_assigned_var_names({'debug'})
        try:
            out = convert_QUST(self._chargen(), script_vars=sv)
        finally:
            set_assigned_var_names(None)
        assert len(_find_all_subrecords(out, b'QOBJ')) == 1

    def test_journal_quests_get_side_quest_type(self):
        """Quests with journal stages must be Type 8 (Side Quest). Type 0
        (None) is Skyrim's journal-INVISIBLE control-quest type — the quest
        never lists in the journal, can't be tracked, and its objective
        targets never produce compass/map markers."""
        out = convert_QUST({
            'FormID': '00010607', 'RecordFlags': '0', 'EditorID': 'QJournal',
            'DATA.Flags': '0', 'StageCount': '1',
            'Stage[0].Index': '10', 'Stage[0].LogCount': '1',
            'Stage[0].Log[0].Flags': '0', 'Stage[0].Log[0].Text': 'Entry.',
        })
        dnam = _find_subrecord(out, b'DNAM')
        assert struct.unpack_from('<I', dnam, 8)[0] == 8
        # dialogue/control quest without journal text stays Type 0
        out = convert_QUST({'FormID': '00010608', 'RecordFlags': '0',
                            'EditorID': 'QCtl', 'DATA.Flags': '0',
                            'StageCount': '0'})
        dnam = _find_subrecord(out, b'DNAM')
        assert struct.unpack_from('<I', dnam, 8)[0] == 0

    def test_morrowind_journal_quest_record(self):
        """A journal QUST carries an objective per page and keeps its id.

        Both are what kept the journal empty: a QUST with no objectives never
        displays its name however its stages are set, and `derive_formid`
        already returns a final id, so remapping it again pushed the record
        past the plugin's own master index.
        """
        from tes5_import.dialogue.quest_morrowind import as_record
        quest = {'id': 'TR_m3_FG', 'name': 'Cursing Like a Witch',
                 'stages': {10: ('Sharnoga asked for help.', False),
                            40: ('I dealt with the witch.', True)}}
        set_formid_index_offset(1)
        try:
            out = as_record(quest, 0x0418E9F6)
        finally:
            set_formid_index_offset(0)
        assert struct.unpack_from('<I', out, 12)[0] == 0x0418E9F6
        qobj = _find_all_subrecords(out, b'QOBJ')
        assert [struct.unpack('<H', q)[0] for q in qobj] == [10, 40]
        assert len(_find_all_subrecords(out, b'NNAM')) == 2
        assert struct.unpack_from('<I', _find_subrecord(out, b'DNAM'),
                                  8)[0] == 8
        assert _find_all_subrecords(out, b'QSDT')[1][0] == 0x01

    def test_morrowind_quest_name_fallbacks(self):
        """FULL: the QSTN name, else the hand-written table, else UESP's,
        else the raw id -- Morrowind.esm authors no QSTN at all."""
        from tes5_import.dialogue.quest_morrowind import quest_name
        named = {'id': 'A1_1_FindSpymaster', 'name': 'Own Name'}
        assert quest_name(named) == 'Own Name'
        assert quest_name({**named, 'name': ''}) == 'Report to Caius Cosades'
        assert (quest_name({'id': 'TR_m7_Shin_NasarKill', 'name': ''})
                == 'Enemy of the Nasar')
        assert (quest_name({'id': 'A_I_TAVERNE', 'name': ''})
                == 'The Fur Seal Tavern')
        assert quest_name({'id': 'NoSuch_Journal', 'name': ''}) == 'NoSuch_Journal'

    def test_uesp_quest_id_field_spellings(self):
        """The `|ID=` field is free text; every spelling the dump uses parses."""
        from tools.generators.gen_morrowind_quest_names import (
            display_name, journal_ids)
        assert journal_ids("IC_8_Nord_alms ''(also IC8_Briring, IC8_Eiruki)''") \
            == ['IC_8_Nord_alms', 'IC8_Briring', 'IC8_Eiruki']
        assert journal_ids('MS_BarbarianBook, MS_BarbarianBook_B, and MS_C') \
            == ['MS_BarbarianBook', 'MS_BarbarianBook_B', 'MS_C']
        assert journal_ids('CO_8 or CO_8a') == ['CO_8', 'CO_8a']
        assert journal_ids('B1_Urshilaku Kill') == ['B1_Urshilaku Kill']
        assert journal_ids("''none''") == []
        assert journal_ids('MG_Telvanni*') == []
        assert display_name('Morrowind:Ienas Sarandas (quest)') == 'Ienas Sarandas'

    def test_non_sge_quest_not_start_enabled(self):
        out = convert_QUST({'FormID': '00010603', 'RecordFlags': '0',
                            'EditorID': 'LateQuest', 'DATA.Flags': '0',
                            'StageCount': '0'})
        flags = struct.unpack_from('<H', _find_subrecord(out, b'DNAM'), 0)[0]
        assert flags & 0x0011 == 0

    def test_quest_targets_become_aliases_and_objective_targets(self):
        """TES4 quest-level targets (REFR + GetStage conditions) -> one
        forced-ref alias per unique target, plus a QSTA(alias, flags) on each
        objective whose stage the TES4 conditions admit. The quest's own
        GetStage gate is settled at build time, so no CTDA remains.
        """
        set_formid_index_offset(1)
        try:
            out = convert_QUST({
                'FormID': '00010605', 'RecordFlags': '0', 'EditorID': 'QMark',
                'DATA.Flags': '0', 'StageCount': '1',
                'Stage[0].Index': '10', 'Stage[0].LogCount': '1',
                'Stage[0].Log[0].Flags': '0',
                'Stage[0].Log[0].Text': 'Find the thing.',
                'Target[0].FormID': '0001656A',
                'Target[0].Flags': '1',
                'Target[0].ConditionCount': '1',
                'Target[0].Condition[0].Raw':
                    _tes4_ctda(func=58, comp=0x41200000, p1=0x00010605).hex(),
            })
        finally:
            set_formid_index_offset(0)
        qsta = _find_subrecord(out, b'QSTA')
        assert qsta is not None and len(qsta) == 8
        alias, tflags = struct.unpack_from('<iB', qsta, 0)
        assert alias == 0 and tflags == 1
        assert struct.unpack('<I', _find_subrecord(out, b'ALST'))[0] == 0
        assert struct.unpack('<I', _find_subrecord(out, b'ALFR'))[0] == 0x0101656A
        assert struct.unpack('<I', _find_subrecord(out, b'ANAM'))[0] == 1
        fnam_alias = _find_all_subrecords(out, b'FNAM')[-1]
        assert struct.unpack('<I', fnam_alias)[0] & 0x0002, \
            "alias must be Optional so a fill failure can't block quest start"
        assert _find_subrecord(out, b'VTCK') is not None, \
            "VTCK is on 2687/2687 vanilla forced-ref aliases"
        order = _sub_order(out)
        assert order.index('QOBJ') < order.index('QSTA') < order.index('ANAM') \
            < order.index('ALST') < order.index('ALED')
        assert not _find_all_subrecords(out, b'CTDA')

    def test_target_only_on_the_stages_its_conditions_admit(self):
        """A target gated `GetStage == 20` marks only objective 20 — not 10."""
        set_formid_index_offset(1)
        try:
            out = convert_QUST({
                'FormID': '00010609', 'RecordFlags': '0', 'EditorID': 'QGate',
                'DATA.Flags': '0', 'StageCount': '2',
                'Stage[0].Index': '10', 'Stage[0].LogCount': '1',
                'Stage[0].Log[0].Flags': '0',
                'Stage[0].Log[0].Text': 'Go see her.',
                'Stage[1].Index': '20', 'Stage[1].LogCount': '1',
                'Stage[1].Log[0].Flags': '0',
                'Stage[1].Log[0].Text': 'Now search the cellar.',
                # target 0 lives only at stage 10, target 1 only at stage 20
                'Target[0].FormID': '0001656A', 'Target[0].Flags': '0',
                'Target[0].ConditionCount': '1',
                'Target[0].Condition[0].Raw':
                    _tes4_ctda(func=58, comp=0x41200000, p1=0x00010609).hex(),
                'Target[1].FormID': '0001656B', 'Target[1].Flags': '0',
                'Target[1].ConditionCount': '1',
                'Target[1].Condition[0].Raw':
                    _tes4_ctda(func=58, comp=0x41A00000, p1=0x00010609).hex(),
            })
        finally:
            set_formid_index_offset(0)

        # Walk the objectives and collect the alias each one marks.
        marks = {}
        pos, current = 24, None
        while pos + 6 <= len(out):
            sig = out[pos:pos + 4]
            size = struct.unpack_from('<H', out, pos + 4)[0]
            body = out[pos + 6:pos + 6 + size]
            if sig == b'QOBJ':
                current = struct.unpack('<H', body)[0]
                marks[current] = []
            elif sig == b'QSTA' and current is not None:
                marks[current].append(struct.unpack_from('<i', body, 0)[0])
            pos += 6 + size

        assert marks == {10: [0], 20: [1]}, \
            "each objective must mark only the target Oblivion gated to it"

    def test_variable_gated_targets_keep_runtime_conditions(self):
        """Only the target whose quest variable matches may show a marker.

        The own-quest GetStage is settled at build time; the quest-variable
        test and another quest's GetStage become the target's CTDAs, run on
        PlayerRef as Oblivion evaluated them.
        """
        own, other = 0x00010609, 0x00010700
        gate = _tes4_ctda(type_byte=0x60, comp=0x40A00000, func=58, p1=own)
        pick = [_tes4_ctda(comp=c, func=79, p1=own, p2=26)
                for c in (0x3F800000, 0x40000000)]
        foreign = _tes4_ctda(type_byte=0x60, comp=0x41200000, func=58, p1=other)
        rec = {'FormID': f'{own:08X}', 'RecordFlags': '0', 'EditorID': 'QVar',
               'DATA.Flags': '0', 'StageCount': '1',
               'Stage[0].Index': '10', 'Stage[0].LogCount': '1',
               'Stage[0].Log[0].Flags': '0',
               'Stage[0].Log[0].Text': 'Kill the Gatekeeper.'}
        for t, conds in enumerate(([gate, pick[0]], [gate, pick[1], foreign])):
            rec[f'Target[{t}].FormID'] = f'{0x1656A + t:08X}'
            rec[f'Target[{t}].Flags'] = '0'
            for k, raw in enumerate(conds):
                rec[f'Target[{t}].Condition[{k}].Raw'] = raw.hex()
        set_formid_index_offset(1)
        try:
            out = convert_QUST(rec, script_vars={own: {26: 'Which'}})
        finally:
            set_formid_index_offset(0)

        order = _sub_order(out)
        start = order.index('QOBJ')
        run = order[start:order.index('ANAM')]
        assert run == ['QOBJ', 'FNAM', 'NNAM', 'QSTA', 'CTDA', 'CIS2',
                       'QSTA', 'CTDA', 'CTDA', 'CIS2']
        ctdas = _find_all_subrecords(out, b'CTDA')
        by_func = {struct.unpack_from('<H', c, 8)[0]: c for c in ctdas}
        assert sorted(by_func) == [58, GET_VM_QUEST_VARIABLE]
        assert struct.unpack_from('<I', by_func[58], 12)[0] == 0x01010700
        assert all(struct.unpack_from('<II', c, 20) == (2, 0x14) for c in ctdas)

    def test_duplicate_stage_objectives_deduped(self):
        """One objective per stage index — the engine keys objectives by
        index, and the stage fragment displays SetObjectiveDisplayed(stage)."""
        out = convert_QUST({
            'FormID': '00010606', 'RecordFlags': '0', 'EditorID': 'QDup',
            'DATA.Flags': '0', 'StageCount': '2',
            'Stage[0].Index': '10', 'Stage[0].LogCount': '2',
            'Stage[0].Log[0].Flags': '0', 'Stage[0].Log[0].Text': 'First.',
            'Stage[1].Log[1].Flags': '0', 'Stage[0].Log[1].Text': 'Second.',
            'Stage[1].Index': '10', 'Stage[1].LogCount': '1',
            'Stage[1].Log[0].Flags': '0', 'Stage[1].Log[0].Text': 'Third.',
        })
        qobjs = _find_all_subrecords(out, b'QOBJ')
        assert len(qobjs) == 1
        assert struct.unpack('<H', qobjs[0])[0] == 10

    def test_stages_and_anam(self):
        out = convert_QUST({
            'FormID': '00010604', 'RecordFlags': '0', 'EditorID': 'QTest',
            'DATA.Flags': '0', 'StageCount': '1',
            'Stage[0].Index': '10', 'Stage[0].LogCount': '1',
            'Stage[0].Log[0].Flags': '1',
            'Stage[0].Log[0].Text': 'Journal text.',
        })
        indx = _find_subrecord(out, b'INDX')
        assert len(indx) == 4, "TES5 INDX is 4 bytes (U16 index + flags + pad)"
        assert struct.unpack_from('<H', indx, 0)[0] == 10
        qsdt = _find_subrecord(out, b'QSDT')
        assert qsdt == b'\x01'  # Complete Quest flag preserved
        assert _find_subrecord(out, b'CNAM').rstrip(b'\x00') == b'Journal text.'
        assert _find_subrecord(out, b'ANAM') is not None
        assert _sub_order(out).index('NEXT') < _sub_order(out).index('INDX')


class TestAuthoredObjectives:
    """FO3/FNV Objective[] blocks are written as authored, not derived.

    See docs/commentary/tes5_import_quest.md#authored-objectives.
    """

    #: FNV GetDisabled (35), Run On 2 (Reference) 00177D36 -- a real VMQ01 target gate.
    REF_CTDA = '000000000000803f23000000000000000000000002000000367d1700'

    def _rec(self):
        """VMQ01 in miniature: a stage with no CNAM and two authored objectives."""
        return {
            'FormID': '000842DD', 'RecordFlags': '0', 'EditorID': 'VMQ01',
            'DATA.Flags': '0', 'DATA.Priority': '100', 'DATA.Delay': '0',
            'StageCount': '1', 'Stage[0].Index': '10', 'Stage[0].LogCount': '1',
            'Stage[0].Log[0].Flags': '0',
            'ObjectiveCount': '2',
            'Objective[0].Index': '40', 'Objective[0].Text': 'Head to Novac.',
            'Objective[0].TargetCount': '2',
            'Objective[0].Target[0].FormID': '0009289B',
            'Objective[0].Target[0].Flags': '1',
            'Objective[0].Target[0].ConditionCount': '1',
            'Objective[0].Target[0].Condition[0].Raw': self.REF_CTDA,
            'Objective[0].Target[1].FormID': '000CDF13',
            'Objective[0].Target[1].Flags': '0',
            'Objective[1].Index': '50', 'Objective[1].Text': 'Intercept the Khans.',
            'Objective[1].TargetCount': '1',
            'Objective[1].Target[0].FormID': '0009289B',
            'Objective[1].Target[0].Flags': '1',
        }

    def test_objectives_keep_their_authored_index_and_text(self):
        """QOBJ is the authored index; NNAM the authored line, verbatim."""
        out = convert_QUST(self._rec())
        qobjs = [struct.unpack('<H', q)[0] for q in _find_all_subrecords(out, b'QOBJ')]
        assert qobjs == [40, 50]
        nnams = [n.rstrip(b'\0') for n in _find_all_subrecords(out, b'NNAM')]
        assert nnams == [b'Head to Novac.', b'Intercept the Khans.']

    def test_targets_share_aliases_and_keep_their_conditions(self):
        """One alias per distinct target; the CTDA follows its QSTA with Run On kept."""
        out = convert_QUST(self._rec())
        qstas = _find_all_subrecords(out, b'QSTA')
        assert [struct.unpack_from('<i', q)[0] for q in qstas] == [0, 1, 0]
        assert [q[4] for q in qstas] == [1, 0, 1]
        assert struct.unpack('<I', _find_subrecord(out, b'ANAM'))[0] == 2
        ctda = _find_subrecord(out, b'CTDA')
        assert len(ctda) == 32
        assert struct.unpack_from('<H', ctda, 8)[0] == 35
        assert struct.unpack_from('<II', ctda, 20) == (2, 0x00177D36)
        order = _sub_order(out)
        assert order.index('CTDA') == order.index('QSTA') + 1

    def test_authored_objectives_make_the_quest_a_journal_quest(self):
        """No CNAM anywhere, yet the quest must list: type 8, not 0."""
        dnam = _find_subrecord(convert_QUST(self._rec()), b'DNAM')
        assert struct.unpack_from('<I', dnam, 8)[0] == 8

    def test_package_alias_follows_targets_and_carries_stage_script(self):
        """A package-only ref takes the next alias id after the targets, and its alias gets the re-check script.

        See: docs/commentary/script_convert.md#setstage-re-evaluates-alias-packages
        """
        out = convert_QUST(self._rec(), pack_plan=_OnePackagePlan())
        assert [struct.unpack('<I', a)[0] for a in _find_all_subrecords(out, b'ALST')] == [0, 1, 2]
        assert struct.unpack('<I', _find_subrecord(out, b'ALPC'))[0] == _OnePackagePlan.PACK
        vmad = _find_subrecord(out, b'VMAD')
        assert b'TES4_StagePackageAlias' in vmad
        assert struct.pack('<hHhIhhh', 1, 0, 2, 0x000842DD, 5, 2, 1) in vmad
        order = _sub_order(out)
        assert order.index('EDID') < order.index('VMAD') < order.index('FULL' if 'FULL' in order else 'DNAM')

    def test_quest_without_packages_gets_no_vmad(self):
        """No fragments, script or package alias: no VMAD at all."""
        assert _find_subrecord(convert_QUST(self._rec()), b'VMAD') is None


class _OnePackagePlan:
    """A PackagePlan stand-in owning one package on one ref no objective targets."""

    REF, PACK = 0x000A0001, 0x000B0002

    def assign_aliases(self, qfid, existing):
        """Add REF after the existing aliases."""
        existing[self.REF] = max(existing.values()) + 1
        return [(self.REF, existing[self.REF])]

    def packages_for_alias(self, qfid, ref_fid):
        """PACK for REF, nothing for the objective targets."""
        return [self.PACK] if ref_fid == self.REF else []


class TestFalloutConditions:
    """A 28-byte CTDA is Fallout's: function remapped, Run On carried.

    See docs/commentary/tes5_import_conditions.md#fallout-ctda.
    """

    def test_moved_function_is_renumbered(self):
        """GetIsVoiceType is 427 in FNV and 426 in Skyrim."""
        raw = bytes.fromhex('000000000000803fab010000dd420800000000000000000000000000')
        out = convert_ctda(raw)
        assert struct.unpack_from('<H', out, 8)[0] == 426

    def test_absent_function_is_dropped(self):
        """GetObjectiveCompleted (420) has no Skyrim function."""
        raw = bytes.fromhex('000000000000803fa4010000dd420800000000000000000000000000')
        assert convert_ctda(raw) is None

    def test_tes4_index_at_a_fallout_slot_is_not_misread(self):
        """A 24-byte raw is TES4: 427 there is GetPlantedExplosive and stays put."""
        raw = bytes.fromhex('000000000000803fab010000dd42080000000000000000')
        assert struct.unpack_from('<H', convert_ctda(raw), 8)[0] == 427

    def test_run_on_target_takes_the_tes4_target_path(self):
        """Fallout Run On 1 is TES4's run-on-target bit, dropped under drop_run_on_target."""
        raw = bytes.fromhex('000000000000803f2e000000000000000000000001000000'
                            '00000000')
        assert struct.unpack_from('<I', convert_ctda(raw), 20)[0] == 1
        assert convert_ctda(raw, drop_run_on_target=True) is None

    def test_actor_values_use_fallouts_table(self):
        """FNV Speech, Barter, Repair, Guns and Variable01 keep their meaning; Karma drops."""
        for fnv_av, tes5_av in ((43, 17), (32, 17), (39, 10), (41, 8), (62, 68), (0, 0)):
            raw = _tes4_ctda(func=14, p1=fnv_av) + b'\0' * 4
            assert struct.unpack_from('<I', convert_ctda(raw, offset=1), 12)[0] == tes5_av
        assert convert_ctda(_tes4_ctda(func=14, p1=23) + b'\0' * 4, offset=1) is None

    def test_permanent_actor_value_is_translated(self):
        """GetPermanentActorValue (FNV 495, Skyrim 494) carries an actor value."""
        out = convert_ctda(_tes4_ctda(func=495, p1=43) + b'\0' * 4, offset=1)
        assert struct.unpack_from('<HxxI', out, 8) == (494, 17)

    @pytest.mark.parametrize('size', [20, 24])
    def test_short_ctda_from_a_fallout_source_is_fallouts(self, size, monkeypatch):
        """FO3/FNV masters also store 20- and 24-byte CTDAs; the source decides."""
        monkeypatch.setattr(world_falloutnv, '_IS_FALLOUT_SOURCE', [True])
        voice = convert_ctda(_tes4_ctda(func=427)[:size], offset=1)
        assert struct.unpack_from('<H', voice, 8)[0] == 426
        speech = convert_ctda(_tes4_ctda(func=14, p1=43)[:size], offset=1)
        assert struct.unpack_from('<I', speech, 12)[0] == 17

    def test_short_fallout_ctda_is_not_split_as_tes4_blade(self, monkeypatch):
        """FNV 14 is Critical Chance, not TES4 Blade: one CTDA, no Two-Handed twin."""
        monkeypatch.setattr(world_falloutnv, '_IS_FALLOUT_SOURCE', [True])
        rec = {'Condition[0].Raw': _tes4_ctda(type_byte=0x60, func=14, p1=14).hex()}
        out = convert_ctda_list_with_strings(rec, offset=1)
        assert [struct.unpack_from('<I', c, 12)[0] for c, _ in out] == [33]

    def test_short_ctda_stays_tes4_for_a_tes4_source(self):
        """Without a Fallout source a 24-byte CTDA is TES4's: 43 is no actor value there."""
        assert convert_ctda(_tes4_ctda(func=14, p1=43), offset=1) is None

    def test_run_on_field_marks_a_speaker_test_as_the_targets(self):
        """CG02 'Here we are!': GetIsID Dad on the subject, GetIsID player with Run On 1 on the target.

        See: docs/commentary/tes5_import_dialogue.md#fallout-run-on-target
        """
        rec = {'Condition[0].Raw': '000000000000803f48000000cffd0200000000000000000000000000',
               'Condition[1].Raw': '000000000000803f4800000007000000000000000100000000000000'}
        assert required_speaker_ids(rec) == {0x2FDCF}
        assert required_speaker_ids(rec, on_target=True) == {0x7}

    def test_topic_only_a_dialogue_package_speaks_keeps_its_target(self):
        """A Dialogue package's topic keeps its target tests; a script's SayTo still decides.

        See: docs/commentary/tes5_import_dialogue.md#package-spoken-topics-keep-their-target
        """
        by_type = {'DIAL': [{'FormID': '000304E5', 'EditorID': 'CG02ButchTalk'}],
                   'PACK': [{'PKDT.Type': '15', 'PKDD.Topic': '000304E5', 'PTDT.Target': '00000014'}]}
        assert build_say_topic_dispositions(by_type) == {0x304E5: PACKAGE_TARGET}
        by_type['SCPT'] = [{'SCTX': 'begin GameMode\n\tSay CG02ButchTalk\nend'}]
        assert build_say_topic_dispositions(by_type) == {0x304E5: ('drop', None)}


# ---------------------------------------------------------------------------
# DLBR / DLVW
# ---------------------------------------------------------------------------

class TestBranches:
    def test_dlbr_structure(self):
        out = make_dlbr(0x01F00001, 'TES4_Test_Branch', 0x01000ABC,
                        0x01000DEF, top_level=True)
        assert _sub_order(out) == ['EDID', 'QNAM', 'TNAM', 'DNAM', 'SNAM']
        assert struct.unpack('<I', _find_subrecord(out, b'DNAM'))[0] == 1
        assert struct.unpack('<I', _find_subrecord(out, b'SNAM'))[0] == 0x01000DEF
        linked = make_dlbr(0x01F00002, 'B', 0x01000ABC, 0x01000DEF,
                           top_level=False)
        assert struct.unpack('<I', _find_subrecord(linked, b'DNAM'))[0] == 0

    def test_dlvw_structure(self):
        out = make_dlvw(0x01F00003, 'TES4View', 0x01000ABC,
                        [0x01F00001], [0x01000DEF, 0x01000DF0])
        order = _sub_order(out)
        assert order == ['EDID', 'QNAM', 'BNAM', 'TNAM', 'TNAM', 'ENAM', 'DNAM']


# ---------------------------------------------------------------------------
# Quest ownership + per-INFO gating (build_dialog_groups)
# ---------------------------------------------------------------------------

class TestQuestOwnership:
    def _mini_by_type(self):
        """One shared 2-quest topic with 2 INFOs (one on an SGE quest, one
        not) and one single-quest topic."""
        return {
            'QUST': [
                {'FormID': '000A0001', 'EditorID': 'SGEQuest',
                 'DATA.Flags': '1', 'StageCount': '0'},
                {'FormID': '000A0002', 'EditorID': 'LateQuest',
                 'DATA.Flags': '0', 'StageCount': '0'},
            ],
            'DIAL': [
                {'FormID': '000B0001', 'EditorID': 'SharedTopic',
                 'DATA.Type': '0', 'QuestCount': '2',
                 'Quest[0]': '000A0001', 'Quest[1]': '000A0002'},
                {'FormID': '000B0002', 'EditorID': 'SingleTopic',
                 'DATA.Type': '0', 'QuestCount': '1',
                 'Quest[0]': '000A0002'},
            ],
            'INFO': [
                {'FormID': '000C0001', 'ParentDIAL': '000B0001',
                 'QSTI.Quest': '000A0001', 'ResponseCount': '0',
                 'ChoiceCount': '0', 'ConditionCount': '0', 'DATA.Flags': '0'},
                {'FormID': '000C0002', 'ParentDIAL': '000B0001',
                 'QSTI.Quest': '000A0002', 'ResponseCount': '0',
                 'ChoiceCount': '0', 'ConditionCount': '0', 'DATA.Flags': '0'},
                {'FormID': '000C0003', 'ParentDIAL': '000B0002',
                 'QSTI.Quest': '000A0002', 'ResponseCount': '0',
                 'ChoiceCount': '0', 'ConditionCount': '0', 'DATA.Flags': '0'},
            ],
        }

    def test_quest_ownership_and_per_info_gating(self):
        """Single-quest topics are owned by their quest (Skyrim's native
        quest-running gating = Oblivion's QSTI gating); shared topics go to
        the always-running generic quest and each INFO whose own QSTI quest
        is not Start-Game-Enabled gets a GetQuestRunning gate — Oblivion's
        per-INFO visibility re-expressed in Skyrim terms."""
        set_formid_index_offset(1)
        try:
            writer = _FakeWriter()
            seq_fids = build_dialog_groups(self._mini_by_type(), writer,
                                           npc_to_vtyp={})
            recs = {(sig, fid): rec_bytes
                    for sig, fid, rec_bytes in _walk_records(writer.groups['DIAL'])}

            generic_fid = struct.unpack_from('<I', writer.records[0][1], 12)[0]
            assert generic_fid in seq_fids

            qnam = _find_subrecord(recs[('DIAL', 0x010B0001)], b'QNAM')
            assert struct.unpack('<I', qnam)[0] == generic_fid, \
                "shared topic must be owned by the generic quest"

            qnam = _find_subrecord(recs[('DIAL', 0x010B0002)], b'QNAM')
            assert struct.unpack('<I', qnam)[0] == 0x010A0002, \
                "single-quest topic must be owned by its original quest"

            def ctda_funcs(rec_bytes):
                return [struct.unpack_from('<H', c, 8)[0]
                        for c in _find_all_subrecords(rec_bytes, b'CTDA')]

            # INFO on SGE quest: no GetQuestRunning gate needed
            assert FUNC_GET_QUEST_RUNNING not in ctda_funcs(recs[('INFO', 0x010C0001)])
            # INFO on non-SGE quest under shared topic: gated on its OWN quest
            gates = [c for c in _find_all_subrecords(recs[('INFO', 0x010C0002)], b'CTDA')
                     if struct.unpack_from('<H', c, 8)[0] == FUNC_GET_QUEST_RUNNING]
            assert len(gates) == 1
            assert struct.unpack_from('<I', gates[0], 12)[0] == 0x010A0002
            # INFO under single-quest topic: ownership gates natively
            assert FUNC_GET_QUEST_RUNNING not in ctda_funcs(recs[('INFO', 0x010C0003)])
        finally:
            set_formid_index_offset(0)

    def test_a_line_of_a_stopped_quest_asks_whether_it_runs(self):
        """A quest that starts with the game but that a script stops takes its lines with it."""
        by_type = self._mini_by_type()
        by_type['QUST'][0]['Stage[0].Log[0].ResultScript'] = 'StopQuest SGEQuest'
        set_formid_index_offset(1)
        try:
            writer = _FakeWriter()
            build_dialog_groups(by_type, writer, npc_to_vtyp={})
            line = next(body for sig, fid, body in _walk_records(writer.groups['DIAL']) if (sig, fid) == ('INFO', 0x010C0001))
        finally:
            set_formid_index_offset(0)
        asked = [struct.unpack_from('<I', c, 12)[0] for c in _find_all_subrecords(line, b'CTDA')
                 if struct.unpack_from('<H', c, 8)[0] == FUNC_GET_QUEST_RUNNING]
        assert asked == [0x010A0001]

    def test_voice_file_prefix_rules(self):
        """Transcribed from SkyrimSE.exe (va 0x1403a6060), NOT fitted to
        Oblivion's filenames — those follow a different rule and fitting
        them yields a name the engine never requests.

            if lenQ + lenT > 25:
                if lenQ > 10: Q, T = Q[:10], T[:15]
                else:         T = T[:25 - lenQ]
        """
        from tes5_import.dialogue.converter import voice_file_prefix
        # <= 25 combined: used verbatim. The old quest[:10] cap mangled
        # these into mg04restor_/fgd00joinf_ so the audio was never found.
        assert voice_file_prefix('MG04Restore', 'MG04Choice1A') \
            == 'mg04restore_mg04choice1a'
        assert voice_file_prefix('FGD00JoinFG', 'FGJoin1') \
            == 'fgd00joinfg_fgjoin1'
        assert voice_file_prefix('MQ01', 'Rats') == 'mq01_rats'
        # Exactly 25 -> still verbatim (boundary is `jbe`, i.e. <= 25).
        assert voice_file_prefix('MG04Restore', 'MG04Choice12AB') \
            == 'mg04restore_mg04choice12ab'
        # > 25 with quest > 10 -> quest[:10] + topic[:15].
        assert voice_file_prefix('ArenaDialogue', 'ArenaBetChoice1A') \
            == 'arenadialo_arenabetchoice1'
        assert voice_file_prefix('DialogueGeneric',
                                 'DialogueGenericSharedInfo') \
            == 'dialoguege_dialoguegeneric'
        # > 25 with quest <= 10 -> quest kept, topic absorbs the cut.
        assert voice_file_prefix('DA05', 'DA05SindingWhyKillTheSpriggan') \
            == 'da05_da05sindingwhykillthe'
        # No topic EditorID -> trailing underscore before the FormID.
        assert voice_file_prefix('DGIntimidateQuest', '') \
            == 'dgintimidatequest_'

    def test_voice_map_filled_with_owner_quest_prefix(self):
        """voice_map keys are INFO low-24 FormIDs; prefixes use the CONVERTED
        owning quest (generic for shared topics, original for single-quest)."""
        set_formid_index_offset(1)
        try:
            writer = _FakeWriter()
            vmap = {}
            build_dialog_groups(self._mini_by_type(), writer, npc_to_vtyp={},
                                voice_map=vmap)
            assert vmap[0x0C0001].startswith('tes4dialog'), \
                "shared-topic INFO named under the generic quest"
            assert vmap[0x0C0003] == 'latequest_singletopic'
        finally:
            set_formid_index_offset(0)

    def _greeting_by_type(self):
        """A shared GREETING (Hello bark) topic whose two INFOs are owned by two
        different quests — the case that must split into one HELO topic per
        quest (Skyrim honors only one bark topic per subtype per quest)."""
        return {
            'QUST': [
                {'FormID': '000A0001', 'EditorID': 'QuestA',
                 'DATA.Flags': '1', 'StageCount': '0'},
                {'FormID': '000A0002', 'EditorID': 'QuestB',
                 'DATA.Flags': '1', 'StageCount': '0'},
            ],
            'DIAL': [
                {'FormID': '000B00C8', 'EditorID': 'GREETING',
                 'DATA.Type': '0', 'QuestCount': '2',
                 'Quest[0]': '000A0001', 'Quest[1]': '000A0002'},
            ],
            'INFO': [
                {'FormID': '000C0001', 'ParentDIAL': '000B00C8',
                 'QSTI.Quest': '000A0001', 'ResponseCount': '0',
                 'ChoiceCount': '0', 'ConditionCount': '0', 'DATA.Flags': '0'},
                {'FormID': '000C0002', 'ParentDIAL': '000B00C8',
                 'QSTI.Quest': '000A0002', 'ResponseCount': '0',
                 'ChoiceCount': '0', 'ConditionCount': '0', 'DATA.Flags': '0'},
            ],
        }

    def test_bark_greeting_split_per_quest(self):
        """A shared GREETING topic must emit ONE HELO topic per owning quest
        (no single shared topic, no fallback). Skyrim honors only one bark
        topic of a subtype per quest, so each quest's greeting needs its own
        topic. Every emitted topic keeps the real Hello subtype (73/HELO)."""
        set_formid_index_offset(1)
        try:
            writer = _FakeWriter()
            build_dialog_groups(self._greeting_by_type(), writer,
                                npc_to_vtyp={})
            helo_owners = []
            for sig, fid, rec_bytes in _walk_records(writer.groups['DIAL']):
                if sig != 'DIAL':
                    continue
                data = _find_subrecord(rec_bytes, b'DATA')
                if data and struct.unpack_from('<H', data, 2)[0] == 73:
                    assert data[1] == 7, "Hello category must be 7 (Misc)"
                    assert _find_subrecord(rec_bytes, b'SNAM') == b'HELO'
                    qnam = _find_subrecord(rec_bytes, b'QNAM')
                    helo_owners.append(struct.unpack('<I', qnam)[0])
            # One HELO topic per owning quest (QuestA, QuestB), each distinct.
            assert len(helo_owners) == 2, helo_owners
            assert len(set(helo_owners)) == 2, "each quest owns its own HELO topic"
            # No fallback greeting topic remains.
            edids = [_find_subrecord(rb, b'EDID')
                     for sig, fid, rb in _walk_records(writer.groups['DIAL'])
                     if sig == 'DIAL']
            assert not any(e and b'Fallback' in e for e in edids)
        finally:
            set_formid_index_offset(0)


class TestAddTopicUnlocks:
    """AddTopic visibility -> unlock globals. Oblivion only shows a topic once
    it has been ADDED (data Add-Topics list, AddTopic script command, or a
    spoken line mentioning the topic's name). Skyrim has no AddTopic, so the
    conversion gates each explicitly-added topic on a GLOB the revealing
    fragments set."""

    def _by_type(self):
        return {
            'QUST': [
                {'FormID': '000A0001', 'EditorID': 'FGQuest',
                 'DATA.Flags': '1', 'StageCount': '1',
                 'Stage[0].Index': '10', 'Stage[0].LogCount': '1',
                 'Stage[0].Log[0].Flags': '0',
                 'Stage[0].Log[0].Text': 'Journal.',
                 'Stage[0].Log[0].ResultScript': 'AddTopic stageTopic'},
            ],
            'DIAL': [
                {'FormID': '000B0001', 'EditorID': 'contract',
                 'DATA.Type': '0', 'QuestCount': '1', 'Quest[0]': '000A0001',
                 'FULL': 'Contract'},
                {'FormID': '000B0002', 'EditorID': 'ratsTOPIC',
                 'DATA.Type': '0', 'QuestCount': '1', 'Quest[0]': '000A0001',
                 'FULL': 'Rats'},
                {'FormID': '000B0003', 'EditorID': 'choiceTopic',
                 'DATA.Type': '1', 'QuestCount': '1', 'Quest[0]': '000A0001',
                 'FULL': 'A choice'},
                {'FormID': '000B0004', 'EditorID': 'stageTopic',
                 'DATA.Type': '0', 'QuestCount': '1', 'Quest[0]': '000A0001',
                 'FULL': 'Stage things'},
            ],
            'INFO': [
                # Revealer: adds ratsTOPIC via data list, links choiceTopic via TCLT
                {'FormID': '000C0001', 'ParentDIAL': '000B0001',
                 'QSTI.Quest': '000A0001', 'ResponseCount': '1',
                 'Response[0].ResponseText': 'Arvena has a rat problem.',
                 'Response[0].EmotionType': '0', 'Response[0].EmotionValue': '0',
                 'Response[0].ResponseNumber': '1',
                 'AddTopic[0]': '000B0002',
                 'ChoiceCount': '1', 'Choice[0]': '000B0003',
                 'ConditionCount': '0', 'DATA.Flags': '0'},
                # Mention revealer: response text names the gated topic "Rats"
                {'FormID': '000C0002', 'ParentDIAL': '000B0004',
                 'QSTI.Quest': '000A0001', 'ResponseCount': '1',
                 'Response[0].ResponseText':
                     'Ask Azzan about Rats and his Contract sometime.',
                 'Response[0].EmotionType': '0', 'Response[0].EmotionValue': '0',
                 'Response[0].ResponseNumber': '1',
                 'ChoiceCount': '0', 'ConditionCount': '0', 'DATA.Flags': '0'},
                # Gated topic's own INFO
                {'FormID': '000C0003', 'ParentDIAL': '000B0002',
                 'QSTI.Quest': '000A0001', 'ResponseCount': '0',
                 'ChoiceCount': '0', 'ConditionCount': '0', 'DATA.Flags': '0'},
                # Choice-target topic INFO (must never be unlock-gated)
                {'FormID': '000C0004', 'ParentDIAL': '000B0003',
                 'QSTI.Quest': '000A0001', 'ResponseCount': '0',
                 'ChoiceCount': '0', 'ConditionCount': '0', 'DATA.Flags': '0'},
                {'FormID': '000C0006', 'ParentDIAL': '000B0003',
                 'ResultScriptEnd': 'AddTopic ratsTOPIC',
                 'QSTI.Quest': '000A0001', 'ResponseCount': '0',
                 'ChoiceCount': '0', 'ConditionCount': '0', 'DATA.Flags': '0'},
            ],
        }

    def test_unlock_plan(self):
        from tes5_import.dialogue.unlocks import build_unlock_plan
        plan = build_unlock_plan(self._by_type())
        # ratsTOPIC gated (data list); stageTopic gated (stage script AddTopic);
        # choiceTopic NOT gated (only a TCLT target, never explicitly added);
        # contract NOT gated (never added)
        assert plan['gated'] == {0x0B0002: 'TES4Unlock_ratsTOPIC',
                                 0x0B0004: 'TES4Unlock_stageTopic'}
        # data-list revealer + mention revealer
        assert plan['info_reveals'][0x0C0001] == ['TES4Unlock_ratsTOPIC']
        assert plan['info_reveals'][0x0C0002] == ['TES4Unlock_ratsTOPIC']
        assert plan['info_reveals'][0x0C0006] == ['TES4Unlock_ratsTOPIC']
        # stage script revealer
        assert plan['stage_reveals'] == {('fgquest', 10): ['TES4Unlock_stageTopic']}

    def _with_greeting(self, bt, add_topic):
        """Append a GREETING topic whose INFO explicitly adds `add_topic`."""
        bt['DIAL'].append({'FormID': '000B0005', 'EditorID': 'GREETING',
                           'DATA.Type': '6', 'QuestCount': '1',
                           'Quest[0]': '000A0001'})
        bt['INFO'].append({'FormID': '000C0005', 'ParentDIAL': '000B0005',
                           'QSTI.Quest': '000A0001', 'ResponseCount': '0',
                           'AddTopic[0]': add_topic,
                           'ChoiceCount': '0', 'ConditionCount': '0',
                           'DATA.Flags': '0'})
        return bt

    def test_bark_only_revealed_topics_are_not_gated(self):
        """A topic revealed ONLY by a GREETING/HELLO info must NOT be gated:
        the bark fires on first contact, so in Oblivion it's effectively
        visible immediately (Azzan's 'Join the Fighters Guild' via his FG-ad
        greeting). A gate only risks the fragment racing the topic menu."""
        from tes5_import.dialogue.unlocks import build_unlock_plan
        bt = self._by_type()
        # stageTopic is otherwise revealed only by the quest-stage script; give
        # it a bark revealer and drop the stage one so the bark is its sole
        # explicit revealer.
        bt['QUST'][0]['Stage[0].Log[0].ResultScript'] = ''
        plan = build_unlock_plan(self._with_greeting(bt, '000B0004'))
        assert 0x0B0004 not in plan['gated'], \
            "bark-only-revealed topic must be ungated"
        assert 0x0B0002 in plan['gated'], \
            "conversation-revealed topic stays gated"
        # no lingering revealer entries for the dropped global
        for gs in plan['info_reveals'].values():
            assert 'TES4Unlock_stageTopic' not in gs

    def test_bark_said_by_another_npc_keeps_the_gate(self):
        """Sheogorath's greeting adds Haskill's 'Greymarch': the bark only
        ungates a topic whose every speaker says that bark, or Haskill offers
        the topic before the greeting ever plays."""
        from tes5_import.dialogue.unlocks import build_unlock_plan
        sheo = '000000000000803f48000000010d00000000000000000000'
        bt = self._by_type()
        bt['QUST'][0]['Stage[0].Log[0].ResultScript'] = ''
        bt = self._with_greeting(bt, '000B0004')
        bt['INFO'][-1].update({'ConditionCount': '1', 'Condition[0].Raw': sheo})
        assert 0x0B0004 in build_unlock_plan(bt)['gated'], \
            "a conditionless topic line is not covered by one NPC's bark"
        stage_line = next(r for r in bt['INFO'] if r['FormID'] == '000C0002')
        stage_line.update({'ConditionCount': '1', 'Condition[0].Raw': sheo})
        assert 0x0B0004 not in build_unlock_plan(bt)['gated'], \
            "topic spoken only by the greeting NPC is ungated"

    def test_mention_reveals_every_topic_sharing_the_name(self):
        """Several gated topics may share one FULL name (SE04..SE10
        'Greymarch'); a line naming it reveals all of them."""
        from tes5_import.dialogue.unlocks import build_unlock_plan
        bt = self._by_type()
        bt['DIAL'].append({'FormID': '000B0006', 'EditorID': 'ratsTOPIC2',
                           'DATA.Type': '0', 'QuestCount': '1',
                           'Quest[0]': '000A0001', 'FULL': 'Rats'})
        bt['INFO'][0]['AddTopic[1]'] = '000B0006'
        plan = build_unlock_plan(bt)
        assert plan['info_reveals'][0x0C0002] == ['TES4Unlock_ratsTOPIC',
                                                  'TES4Unlock_ratsTOPIC2']

    def test_topic_revealed_by_both_bark_and_conversation_stays_gated(self):
        """A greeting revealer belongs to whichever NPC that greeting is gated
        to, and says nothing about a DIFFERENT NPC whose reveal comes from a
        topic line.  Vanilla `contract` is added by three greetings AND by the
        Fighters Guild join line; ungating it on the greetings' account
        detached it from the join, desynchronising the menu.  So a topic with
        BOTH revealer kinds keeps its gate — the reveal is then explicit and
        idempotent from either side."""
        from tes5_import.dialogue.unlocks import build_unlock_plan
        # ratsTOPIC is already added by the `contract` conversation INFO.
        bt = self._with_greeting(self._by_type(), '000B0002')
        plan = build_unlock_plan(bt)
        assert 0x0B0002 in plan['gated'], \
            "topic with a conversation revealer must keep its gate"
        # both revealers set the same global
        gname = plan['gated'][0x0B0002]
        assert gname in plan['info_reveals'][0x0C0001], 'conversation revealer'
        assert gname in plan['info_reveals'][0x0C0005], 'bark revealer'

    def test_gated_choice_target_revealed_by_tclt_parent(self):
        """A gated topic that is also a choice target keeps its gate but the
        TCLT-parent INFO becomes a revealer, so taking the choice unlocks it
        permanently (Oblivion: choices work regardless of added state)."""
        from tes5_import.dialogue.unlocks import build_unlock_plan
        bt = self._by_type()
        # make choiceTopic explicitly added by the stage script too
        bt['QUST'][0]['Stage[0].Log[0].ResultScript'] = \
            'AddTopic stageTopic\r\nAddTopic choiceTopic'
        plan = build_unlock_plan(bt)
        assert 0x0B0003 in plan['gated']
        # the TCLT parent (infoA links Choice[0]=choiceTopic) now reveals it
        assert plan['gated'][0x0B0003] in plan['info_reveals'][0x0C0001]

    def test_choice_only_topic_gets_normal_branch(self):
        """A TCLT-target topic never explicitly added is choice-only in
        Oblivion — its branch must be Normal (DNAM=0), not Top-Level, or it
        leaks into the topic menu (e.g. Azzan's 'Yes. Sign me up.')."""
        from tes5_import.dialogue.unlocks import build_unlock_plan, \
            create_unlock_globals
        set_formid_index_offset(1)
        try:
            bt = self._by_type()
            plan = build_unlock_plan(bt)
            writer = _FakeWriter()
            globals_map = create_unlock_globals(writer, plan)
            build_dialog_groups(bt, writer, npc_to_vtyp={},
                                unlock_plan=plan, unlock_globals=globals_map)
            dnam_by_start = {}
            for sig, fid, rb in _walk_records(writer.groups['DLBR']):
                start = struct.unpack('<I', _find_subrecord(rb, b'SNAM'))[0]
                dnam_by_start[start] = struct.unpack(
                    '<I', _find_subrecord(rb, b'DNAM'))[0]
            assert dnam_by_start[0x010B0003] == 0, \
                "choice-only topic must be a Normal branch"
            assert dnam_by_start[0x010B0001] == 1, \
                "ordinary topic stays top-level"
            assert dnam_by_start[0x010B0002] == 1, \
                "gated (explicitly added) topic stays top-level"
        finally:
            set_formid_index_offset(0)

    def test_fallout_top_level_topic_is_listed_and_never_gated(self):
        """A Fallout topic flagged Top-level (DIAL DATA.Flags 2) is in the menu by its own conditions:
        a choice-only target becomes a top-level branch, an AddTopic target gets no gate (Jericho's
        "I'm looking for my father", fo3 MQ01)."""
        from tes5_import.dialogue.unlocks import build_unlock_plan, create_unlock_globals
        set_formid_index_offset(1)
        try:
            bt = self._by_type()
            for dial in bt['DIAL']:
                if dial['EditorID'] in ('choiceTopic', 'ratsTOPIC'):
                    dial.update({'DATA.Type': '0', 'DATA.Flags': '2'})
            plan = build_unlock_plan(bt)
            assert 0x0B0002 not in plan['gated'] and {0x0B0002, 0x0B0003} <= plan['listed']
            writer = _FakeWriter()
            build_dialog_groups(bt, writer, npc_to_vtyp={}, unlock_plan=plan,
                                unlock_globals=create_unlock_globals(writer, plan))
            dnam = {struct.unpack('<I', _find_subrecord(rb, b'SNAM'))[0]:
                    struct.unpack('<I', _find_subrecord(rb, b'DNAM'))[0]
                    for _sig, _fid, rb in _walk_records(writer.groups['DLBR'])}
            assert dnam[0x010B0003] == 1, "an authored Top-level choice target is a top-level branch"
        finally:
            set_formid_index_offset(0)

    def test_never_added_topic_is_unreachable(self):
        """A regular topic nothing adds, links to or names never lists in
        Oblivion (Nehrim's SayTo-only NQ00Soldat01); a master's topic is
        never judged, since the master's adders are not in this export."""
        from tes5_import.dialogue.unlocks import build_unlock_plan
        bt = self._by_type()
        bt['DIAL'].append({'FormID': '000B0007', 'EditorID': 'sayOnly',
                           'DATA.Type': '0', 'QuestCount': '1',
                           'Quest[0]': '000A0001', 'FULL': 'sayOnly'})
        bt['INFO'].append({'FormID': '000C0007', 'ParentDIAL': '000B0007',
                           'QSTI.Quest': '000A0001', 'ResponseCount': '0',
                           'ChoiceCount': '0', 'ConditionCount': '0',
                           'DATA.Flags': '0'})
        plan = build_unlock_plan(bt)
        assert plan['unreachable'] == {0x0B0007}, \
            "added, choice-linked and name-mentioned topics stay reachable"
        assert build_unlock_plan(bt, own_index=1)['unreachable'] == set()

    def test_a_masters_topic_goes_by_its_flag_in_fallout(self):
        """TTW re-adds the engine's reaction topics, which no flag lists: "PLAYER PICKPOCKET" is no choice."""
        from tes5_import.dialogue import unlocks
        bt = {'DIAL': [{'FormID': '000000C6', 'EditorID': 'PLAYERPICKPOCKET', 'DATA.Type': '0', 'DATA.Flags': '0',
                        'FULL': 'PLAYER PICKPOCKET'}],
              'INFO': [{'FormID': '000C0007', 'ParentDIAL': '000000C6', 'QSTI.Quest': '000A0001'}], 'TERM': [{}]}
        assert unlocks.build_unlock_plan(bt, own_index=6)['unreachable'] == {0xC6}
        bt['DIAL'][0]['DATA.Flags'] = '2'
        assert unlocks.build_unlock_plan(bt, own_index=6)['unreachable'] == set()

    def test_greeting_line_credits_its_own_quest(self):
        """A shared GREETING's line names its speaker for its OWN quest, not
        the topic's first quest, or a condition-free reply in that quest
        reaches every NPC (Sentry Morten offering Helene's bottles line)."""
        from tes5_import.dialogue.groups import _quest_npc_sets
        helene = '000000000000803f48000000010d00000000000000000000'
        dial = {'FormID': '000B0001', 'EditorID': 'GREETING',
                'DATA.Type': '6', 'QuestCount': '2',
                'Quest[0]': '000A0001', 'Quest[1]': '000A0002'}
        info = {'FormID': '000C0001', 'ParentDIAL': '000B0001',
                'QSTI.Quest': '000A0002', 'ConditionCount': '1',
                'Condition[0].Raw': helene}
        npcs = _quest_npc_sets([dial], {0x000B0001: [info]})
        assert npcs.get(0x000A0002) == {0x00000D01}
        assert not npcs.get(0x000A0001)

    def test_infos_sorted_by_quest_priority(self):
        """Oblivion picks the first passing INFO by QUEST PRIORITY (desc);
        Skyrim walks physical order — the converter must sort each topic's
        children by their own quest's priority."""
        set_formid_index_offset(1)
        try:
            bt = {
                'QUST': [
                    {'FormID': '000A0001', 'EditorID': 'LowPrio',
                     'DATA.Flags': '1', 'DATA.Priority': '11',
                     'StageCount': '0'},
                    {'FormID': '000A0002', 'EditorID': 'HighPrio',
                     'DATA.Flags': '1', 'DATA.Priority': '60',
                     'StageCount': '0'},
                ],
                'DIAL': [
                    {'FormID': '000B0001', 'EditorID': 'GREETING',
                     'DATA.Type': '6', 'QuestCount': '2',
                     'Quest[0]': '000A0001', 'Quest[1]': '000A0002'},
                ],
                'INFO': [
                    {'FormID': '000C0001', 'ParentDIAL': '000B0001',
                     'QSTI.Quest': '000A0001', 'ResponseCount': '0',
                     'ChoiceCount': '0', 'ConditionCount': '0',
                     'DATA.Flags': '0'},
                    {'FormID': '000C0002', 'ParentDIAL': '000B0001',
                     'QSTI.Quest': '000A0002', 'ResponseCount': '0',
                     'ChoiceCount': '0', 'ConditionCount': '0',
                     'DATA.Flags': '0'},
                ],
            }
            writer = _FakeWriter()
            build_dialog_groups(bt, writer, npc_to_vtyp={})
            order = [fid for sig, fid, _ in _walk_records(writer.groups['DIAL'])
                     if sig == 'INFO']
            assert order.index(0x010C0002) < order.index(0x010C0001), \
                "priority-60 quest's INFO must precede the priority-11 one"
        finally:
            set_formid_index_offset(0)

    def test_a_greeting_line_plays_only_when_talked_to(self):
        """A TES4 GREETING line (activation only) tests IsInDialogueWithPlayer == 1; a HELLO bark tests == 0.

        See: docs/commentary/tes5_import_dialogue.md#problem-1-greeting-lines-are
        """
        from tes5_import.base.conditions import FUNC_IS_IN_DIALOGUE_WITH_PLAYER
        set_formid_index_offset(1)
        try:
            quest = {'FormID': '000A0001', 'EditorID': 'Q', 'DATA.Flags': '1', 'DATA.Priority': '50',
                     'StageCount': '0'}
            info = {'ParentDIAL': '000B0001', 'QSTI.Quest': '000A0001', 'ResponseCount': '0',
                    'ChoiceCount': '0', 'ConditionCount': '0', 'DATA.Flags': '0'}
            bt = {'QUST': [quest],
                  'DIAL': [{'FormID': '000B0001', 'EditorID': 'GREETING', 'DATA.Type': '6',
                            'QuestCount': '1', 'Quest[0]': '000A0001'},
                           {'FormID': '000B0002', 'EditorID': 'HELLO', 'DATA.Type': '1',
                            'QuestCount': '1', 'Quest[0]': '000A0001'}],
                  'INFO': [dict(info, FormID='000C0001'),
                           dict(info, FormID='000C0002', ParentDIAL='000B0002')]}
            writer = _FakeWriter()
            build_dialog_groups(bt, writer, npc_to_vtyp={})
            gates = {fid: [struct.unpack_from('<f', c, 4)[0] for c in _find_all_subrecords(rb, b'CTDA')
                           if struct.unpack_from('<H', c, 8)[0] == FUNC_IS_IN_DIALOGUE_WITH_PLAYER]
                     for sig, fid, rb in _walk_records(writer.groups['DIAL']) if sig == 'INFO'}
            assert gates == {0x010C0001: [1.0], 0x010C0002: [0.0]}
        finally:
            set_formid_index_offset(0)

    def test_gates_and_revealer_vmads_in_output(self):
        from tes5_import.dialogue.unlocks import build_unlock_plan
        from tes5_import.base.conditions import FUNC_GET_GLOBAL_VALUE
        set_formid_index_offset(1)
        try:
            by_type = self._by_type()
            plan = build_unlock_plan(by_type)
            writer = _FakeWriter()
            from tes5_import.dialogue.unlocks import create_unlock_globals
            globals_map = create_unlock_globals(writer, plan)
            build_dialog_groups(by_type, writer, npc_to_vtyp={},
                                unlock_plan=plan, unlock_globals=globals_map)
            recs = {(sig, fid): rb
                    for sig, fid, rb in _walk_records(writer.groups['DIAL'])}

            def ctda_list(rb):
                return [(struct.unpack_from('<H', c, 8)[0],
                         struct.unpack_from('<I', c, 12)[0])
                        for c in _find_all_subrecords(rb, b'CTDA')]

            # gated topic INFO carries GetGlobalValue(unlock GLOB) == 1
            gates = [c for c in ctda_list(recs[('INFO', 0x010C0003)])
                     if c[0] == FUNC_GET_GLOBAL_VALUE]
            assert gates == [(FUNC_GET_GLOBAL_VALUE,
                              globals_map['TES4Unlock_ratsTOPIC'])]
            # choice-target topic INFO has no unlock gate
            assert not [c for c in ctda_list(recs[('INFO', 0x010C0004)])
                        if c[0] == FUNC_GET_GLOBAL_VALUE]
            # revealer INFO (no result script) still gets a VMAD binding the GLOB
            vmad = _find_subrecord(recs[('INFO', 0x010C0001)], b'VMAD')
            assert vmad is not None
            assert b'TES4_TIF__000C0001' in vmad
            assert struct.pack('<I', globals_map['TES4Unlock_ratsTOPIC']) in vmad
        finally:
            set_formid_index_offset(0)


class TestOriginGate:
    """Cross-plugin dialogue containment.

    Two converted plugins loaded together (Oblivion.esm + Nehrim.esm) share the
    whole condition namespace: Skyrim arbitrates dialogue across every loaded
    file, not per-plugin. A line is only scoped to its own plugin if some
    condition POSITIVELY names a form that plugin owns.
    """

    @staticmethod
    def _ctda(func, operator=0x00, comp=1.0, param1=0x00A082,
              run_on_target=False):
        type_byte = operator | (0x02 if run_on_target else 0x00)
        return (bytes([type_byte, 0, 0, 0]) + struct.pack('<f', comp)
                + struct.pack('<H', func) + bytes(2)
                + struct.pack('<I', param1) + bytes(4)).hex()

    @pytest.mark.parametrize('own_actor', [False, True])
    def test_an_actorless_addon_gates_on_its_masters_audience(self, own_actor):
        """A dialogue-only add-on's own faction has no members to speak its lines."""
        from tes5_import.base.writer import PluginWriter
        from tes5_import.record_types.actor_common import (
            create_origin_faction, origin_gate, reset_origin_faction)

        class MasterIndex:
            def find_all_by_edid(self, sig, edid):
                return [0x02000010]

        set_formid_index_offset(2)
        try:
            reset_origin_faction(MasterIndex())
            writer = PluginWriter(masters=['Skyrim.esm', 'Oblivion.esm', 'Master.esm'])
            by_type = {'NPC_': [{'FormID': '01000042' if own_actor else '00000042'}]}
            own = create_origin_faction(writer, False, by_type)
            gate = origin_gate({'FormID': '01000200'})
            expected = own if own_actor else 0x02000010
            assert struct.pack('<I', expected) in gate
            assert struct.pack('<I', 0x02000010 if own_actor else own) not in gate
        finally:
            set_formid_index_offset(0)
            reset_origin_faction()

    @pytest.mark.parametrize('master_marker', [0x01000777, 0])
    def test_a_reply_under_the_masters_barter_topic_is_service_gated(self, master_marker):
        """Without the gate a dependent's barter reply opened barter on any NPC."""
        from types import SimpleNamespace
        from tes5_import.base.writer import PluginWriter
        from tes5_import.dialogue.converter import DIAL_TYPE_SERVICE
        from tes5_import.overrides.nested import _nested_info
        from tes5_import.record_types.actor_common import create_vendor_factions

        class MasterIndex:
            def find_by_edid(self, sig, edid):
                return master_marker if edid == 'TES4MerchantFaction' else 0

        create_vendor_factions({}, PluginWriter(masters=['Skyrim.esm']), MasterIndex())
        ctx = SimpleNamespace(master_export={'0000010F': {
            'FormID': '0000010F', 'DATA.Type': str(DIAL_TYPE_SERVICE)}}, xref=None, well_known={}, replies=[], script_vars={})
        rec = {'FormID': '01000200', 'ParentDIAL': '0000010F', 'DATA.Flags': '0',
               'ResponseCount': '1', 'Response[0].ResponseNumber': '1',
               'Response[0].ResponseText': 'Have a look.'}
        info = _nested_info(rec, ctx, 0x0100010F)
        assert ctx.replies == ([(rec, 0x0100010F)] if master_marker else [])
        if master_marker:
            assert struct.pack('<I', master_marker) in info
        else:
            assert info == b''

    def test_run_on_target_pin_does_not_scope_the_speaker(self):
        """A Target-side test is about the LISTENER, not who is talking.

        `GetIsID(PlayerRef)[Target] == 1` just means "the addressee is the
        player" — true of every conversation. Oblivion attaches it to greeting
        and rumour lines; counting it as a pin left 55 INFOs reachable by any
        actor in the load order.
        """
        rec = {'Condition[0].Raw': self._ctda(72, param1=0x00000007,
                                              run_on_target=True)}
        assert needs_origin_gate(rec)

    def test_subject_side_pin_still_scopes(self):
        """The same function on the SUBJECT does scope, and must stay ungated."""
        rec = {'Condition[0].Raw': self._ctda(72, run_on_target=False)}
        assert not needs_origin_gate(rec)

    def test_positive_identity_pin_needs_no_gate(self):
        """A positive test on a plugin-owned form excludes foreign actors.

        GetIsClass(68) counts: CLAS records are converted into the plugin at
        its own load-order index and the param takes the ordinary load-order
        remap, unlike GetIsRace whose param is rewritten to a vanilla race.
        """
        # GetIsClass / GetInFaction / GetIsID / GetFactionRank
        for func in (68, 71, 72, 73):
            rec = {'Condition[0].Raw': self._ctda(func)}
            assert not needs_origin_gate(rec), f'func {func} should count as pinned'

    def test_negated_identity_is_an_exclusion_not_an_audience(self):
        """GetIsID(X) == 0 means "anyone EXCEPT X" — it scopes nothing.

        Oblivion's Rumors channel (INFOGENERAL, 1854 lines) is built almost
        entirely this way. Treating it as pinned let 395 rumour lines reach
        Nehrim NPCs, which is what showed up in-game as the Oblivion Rumors
        topic on a Nehrim NPC.
        """
        assert needs_origin_gate({'Condition[0].Raw': self._ctda(72, comp=0.0)})
        assert needs_origin_gate({'Condition[0].Raw': self._ctda(72, 0x20, 1.0)})
        assert needs_origin_gate({'Condition[0].Raw': self._ctda(71, comp=0.0)})

    def test_race_and_cell_do_not_scope_across_plugins(self):
        """These do not resolve to a form this plugin uniquely owns.

        GetIsRace's param is rewritten to a VANILLA Skyrim race every converted
        plugin's NPCs share, so "GenericImperial" means every Imperial in the
        load order. Race was Oblivion's plugin boundary only because Oblivion
        was the only file loaded. GetInCell's param is a cell name, not an
        owned form reference.
        """
        for func in (67, 69):              # GetInCell / GetIsRace
            rec = {'Condition[0].Raw': self._ctda(func)}
            assert needs_origin_gate(rec), f'func {func} must not count as pinned'

    def test_unconditioned_line_is_gated(self):
        assert needs_origin_gate({})

    def test_one_positive_pin_anywhere_is_enough(self):
        """An exclusion alongside a real pin still leaves the line scoped."""
        rec = {'Condition[0].Raw': self._ctda(72, comp=0.0),
               'Condition[1].Raw': self._ctda(72, comp=1.0)}
        assert not needs_origin_gate(rec)

    def test_dependent_group_test_on_a_master_form_is_gated(self):
        """A dependent's GetIsClass/GetInFaction on a MASTER's form reaches the
        master's actors (Morroblivion's "invest in my shop" on Oblivion merchants)."""
        for func in (68, 71, 73):
            rec = {'FormID': '01F8E5C3',
                   'Condition[0].Raw': self._ctda(func, param1=0x0000A082)}
            assert needs_origin_gate(rec, own_index=1), f'func {func}'

    def test_dependent_own_form_or_named_actor_scopes(self):
        """Its own faction, or any actor it names outright, pins the speaker."""
        own = {'FormID': '01F8E5C3',
               'Condition[0].Raw': self._ctda(71, param1=0x0100A082)}
        named = {'FormID': '01F8E5C3',
                 'Condition[0].Raw': self._ctda(72, param1=0x0000A082)}
        assert not needs_origin_gate(own, own_index=1)
        assert not needs_origin_gate(named, own_index=1)

    def test_or_group_pins_only_if_every_member_pins(self):
        """GetIsClass(own) OR GetIsClass(master's) lets the master's class in."""
        mixed = {'FormID': '0101BE90',
                 'Condition[0].Raw': self._ctda(68, 0x01, param1=0x01240048),
                 'Condition[1].Raw': self._ctda(68, param1=0x00023E6B)}
        own = {'FormID': '0101BE90',
               'Condition[0].Raw': self._ctda(68, 0x01, param1=0x01240048),
               'Condition[1].Raw': self._ctda(68, param1=0x0124003B)}
        assert needs_origin_gate(mixed, own_index=1)
        assert not needs_origin_gate(own, own_index=1)

    def test_override_of_a_master_info_keeps_its_audience(self):
        """An edited master line is the master's line: never gated on the dependent."""
        assert not needs_origin_gate({'FormID': '0000A0B1'}, own_index=1)


class TestPluginAuthoredRaceConditionsSurvive:
    """A GetIsRace naming a race the PLUGIN adds must not be dropped.

    TES4_RACE_FID_TO_EDID holds only the 15 vanilla Oblivion races, so
    Morroblivion's mwBMRieklingRace resolved to None and the whole condition
    was deleted.  A deleted condition fails OPEN: mwGenericRieklingGreeting's
    three greetings carry no INFO conditions of their own, so with the
    quest-level race gate gone they matched every actor in the plugin, and that
    quest's priority (47) outranks fbmwMSGreetings (44).  Fargoth, a Wood Elf,
    greeted the player with "What is it, human?" and so never played the
    greeting whose fragment unlocks his "ring" topic.

    The param must resolve exactly as _resolve_npc_race does, fallback
    included, because that is the race the actors were actually converted to.
    """

    @staticmethod
    def _race_ctda(race_fid: int) -> str:
        import struct
        return (bytes(4)
                + struct.pack('<f', 1.0)
                + struct.pack('<I', 69)          # GetIsRace
                + struct.pack('<I', race_fid)
                + bytes(8)).hex()

    def _params(self, race_fid: int) -> list:
        import struct
        from tes5_import.base.conditions import convert_ctda_list_with_strings
        rec = {'FormID': '010628F9', 'ConditionCount': '1',
               'Condition[0].Raw': self._race_ctda(race_fid)}
        out = convert_ctda_list_with_strings(rec, {}, 0x01000000)
        return [struct.unpack_from('<I', c, 12)[0] for c, _s in out]

    def test_plugin_authored_race_is_kept_not_dropped(self):
        """mwBMRieklingRace -> the same DEFAULT_RACE its NPCs converted to."""
        from tes5_import.base.constants import DEFAULT_RACE
        assert self._params(0x01A804D3) == [DEFAULT_RACE]

    def test_vanilla_race_keeps_its_own_skyrim_race(self):
        """WoodElf must NOT collapse onto the fallback -- that separation is
        what keeps the Riekling gate off Fargoth."""
        from tes5_import.base.constants import DEFAULT_RACE
        from tes5_import.base.equivalents import RACE_MAP
        got = self._params(0x000223C8)           # WoodElf
        assert got == [RACE_MAP['WoodElf']]
        assert got != [DEFAULT_RACE]

    def test_authored_race_becomes_its_marker_faction(self, monkeypatch):
        """With a marker FACT registered, GetIsRace(Riekling) is GetInFaction on
        it -- never a vanilla race, which every Imperial (or Nord) would pass."""
        import struct
        from tes5_import.base import race_factions
        from tes5_import.base.conditions import convert_ctda_list_with_strings
        monkeypatch.setitem(race_factions._faction_by_race, 0x02A804D3, 0x01ABC123)
        rec = {'FormID': '010628F9', 'ConditionCount': '1',
               'Condition[0].Raw': self._race_ctda(0x01A804D3)}
        (ctda, _s), = convert_ctda_list_with_strings(rec, {}, 1)
        assert struct.unpack_from('<HxxI', ctda, 8) == (71, 0x01ABC123)


class TestVmConditionsEvaluateLast:
    """GetVMQuestVariable(629)/GetVMScriptVariable(630) cross into the Papyrus
    VM per evaluation, and the engine walks a topic's INFOs evaluating each
    one's conditions in order until the first failure — so a VM read placed
    before the cheap native gates runs for every candidate INFO on every
    Say() (CharGenMain: 59 INFOs, one visible main-thread hitch per line).
    AND-joined units are order-independent, so the converter moves VM reads
    last; an OR-group is one unit and must move (or stay) whole.
    """

    @staticmethod
    def _raw(func: int, p1: int, p2: int, or_flag: bool = False) -> str:
        import struct
        return (bytes([0x01 if or_flag else 0x00]) + bytes(3)
                + struct.pack('<f', 1.0)
                + struct.pack('<I', func)
                + struct.pack('<I', p1)
                + struct.pack('<I', p2)
                + bytes(4)).hex()

    def _convert(self, raws):
        from tes5_import.base.conditions import convert_ctda_list_with_strings
        rec = {'FormID': '01000001', 'ConditionCount': str(len(raws))}
        for i, raw in enumerate(raws):
            rec[f'Condition[{i}].Raw'] = raw
        # quest 0x2466E with var index 1 named convCount (the strings path)
        script_vars = {0x2466E: {1: 'convCount'}}
        out = convert_ctda_list_with_strings(rec, script_vars, 1)
        import struct
        return [struct.unpack_from('<H', c, 8)[0] for c, _s in out]

    def test_quest_variable_read_moves_after_getisid(self):
        funcs = self._convert([
            self._raw(79, 0x2466E, 1),      # GetQuestVariable -> 629 (VM)
            self._raw(72, 0x23F2B, 0),      # GetIsID (native)
        ])
        assert funcs == [72, 629]

    def test_or_group_containing_vm_read_moves_whole(self):
        funcs = self._convert([
            self._raw(79, 0x2466E, 1, or_flag=True),  # VM, ORed with next
            self._raw(58, 0x2466E, 0),                # GetStage, same group
            self._raw(72, 0x23F2B, 0),                # GetIsID (native)
        ])
        # the OR pair stays intact and moves after the standalone native
        assert funcs == [72, 629, 58]

    def test_native_only_lists_are_untouched(self):
        funcs = self._convert([
            self._raw(58, 0x2466E, 0),
            self._raw(72, 0x23F2B, 0),
        ])
        assert funcs == [58, 72]


if __name__ == '__main__':
    pytest.main([__file__, '-v', '--tb=short'])


class TestPlayerScriptQuest:
    """A TES4 script attached to the player's BASE record is rehosted on a
    start-game-enabled quest holding a reference alias forced to PlayerRef
    (0x00000014) — the mechanism 71 vanilla Skyrim quests use, and the only one
    available: the acting player is PlayerRef, whose signature is PLYR (a
    plugin cannot author an override) and whose base is Skyrim's own 0x07,
    never the converted plugin's shifted copy."""

    def _fake_plan(self, scripts):
        from tes5_import.base import object_scripts as object_scripts
        object_scripts._PLAYER_ALIAS_SCRIPTS.clear()
        object_scripts._PLAYER_ALIAS_SCRIPTS.extend(scripts)

    def test_no_quest_when_no_player_script(self):
        from tes5_import.dialogue.player_quests import make_player_script_quest
        self._fake_plan([])
        writer = _FakeWriter()
        assert make_player_script_quest(writer) == 0
        assert writer.records == []

    def test_quest_is_sge_with_a_playerref_alias(self):
        from tes5_import.dialogue.player_quests import make_player_script_quest
        self._fake_plan([('TES4_GlobalplayerScript', {})])
        writer = _FakeWriter()
        fid = make_player_script_quest(writer)
        assert fid
        sig, rec = writer.records[0]
        assert sig == 'QUST'
        body = rec[24:]
        # StartGameEnabled (0x0001) so the .seq file starts it on a new game.
        dnam = _find_subrecord(rec, b'DNAM')
        assert struct.unpack_from('<H', dnam, 0)[0] & 0x01
        # The alias is forced onto PlayerRef itself.
        assert struct.unpack('<I', _find_subrecord(rec, b'ALFR'))[0] == 0x00000014
        assert _find_subrecord(rec, b'ALID').rstrip(b'\x00') == b'Player'
        assert struct.unpack('<I', _find_subrecord(rec, b'ALST'))[0] == 0
        # Next Alias ID must account for the one we just wrote.
        assert struct.unpack('<I', _find_subrecord(rec, b'ANAM'))[0] == 1

    def test_subrecord_order_matches_vanilla(self):
        """EDID VMAD FULL DNAM — unanimous across all 912 vanilla QUSTs that
        carry a VMAD."""
        from tes5_import.dialogue.player_quests import make_player_script_quest
        self._fake_plan([('TES4_GlobalplayerScript', {})])
        writer = _FakeWriter()
        make_player_script_quest(writer)
        rec = writer.records[0][1]
        order = [rec[i:i + 4] for i in range(24, len(rec))
                 if rec[i:i + 4] in (b'EDID', b'VMAD', b'FULL', b'DNAM')]
        assert order[:4] == [b'EDID', b'VMAD', b'FULL', b'DNAM']

    def test_script_is_bound_to_the_alias_not_the_quest(self):
        """Vanilla puts the script in the VMAD's Aliases array (verified by
        parsing JailQuest / TutorialEnchanting out of Skyrim.esm), so the
        top-level Scripts array stays empty."""
        import sys as _sys, os as _os
        _sys.path.insert(0, _os.path.join(_os.path.dirname(__file__), '..'))
        from tools.dialog.quest_walkthrough import parse_vmad, parse_qust_alias_scripts
        from tes5_import.dialogue.player_quests import make_player_script_quest
        self._fake_plan([('TES4_GlobalplayerScript', {})])
        writer = _FakeWriter()
        make_player_script_quest(writer)
        vmad = _find_subrecord(writer.records[0][1], b'VMAD')
        top, tail = parse_vmad(vmad)
        assert top == []
        alias_scripts = parse_qust_alias_scripts(tail)
        assert [n for n, _p in alias_scripts] == ['TES4_GlobalplayerScript']


class TestQuestFragmentPropertiesAllBind:
    """Every property a QF_ quest fragment declares must be BOUND.

    An unbound VMAD property reads None for the whole session and the first use
    aborts the ENTIRE Papyrus function. convert_QUST once merged the whole
    well-known registry into every scripted quest; replacing that with a
    per-declared-name lookup fixed 100+ MB of bloat but bound ONLY names the
    registry held. Player is in no registry, so it stopped binding in 18 quests
    -- `UrielSeptimRef.SetLookAt(Player)` then aborted Charactergen stage 12
    before it unlocked CGEmperor01-24, leaving the Emperor with only 'Rumors'.
    """

    def _resolve(self, declared, well_known=None):
        from tes5_import.dialogue.quest import _resolve_declared_properties
        return _resolve_declared_properties(declared, well_known)

    def test_player_binds_to_playerref(self):
        """PlayerRef 0x14, never the converted TES4 player NPC_."""
        assert self._resolve({'Player'}) == {'Player': 0x14}

    def test_playerref_spelling_also_binds(self):
        assert self._resolve({'PlayerRef'}) == {'PlayerRef': 0x14}

    def test_engine_global_keeps_vanilla_formid(self):
        from tes5_import.base.object_scripts import ENGINE_GLOBAL_FORMIDS
        out = self._resolve({'GameHour'})
        assert out['GameHour'] == ENGINE_GLOBAL_FORMIDS['gamehour']

    def test_well_known_record_binds(self):
        out = self._resolve({'TES4Fame'}, well_known={'TES4Fame': 0x0100BEEF})
        assert out == {'TES4Fame': 0x0100BEEF}

    def test_player_wins_over_a_same_named_registry_entry(self):
        """The engine's player must never be displaced by a registry hit."""
        out = self._resolve({'Player'}, well_known={'Player': 0x01000007})
        assert out == {'Player': 0x14}

    def test_unresolvable_name_is_left_unbound(self):
        """A name that resolves to nothing is omitted, not bound to zero."""
        assert self._resolve({'NoSuchRecord'}) == {}

    def test_no_declared_properties_yields_nothing(self):
        assert self._resolve(set()) == {}
        assert self._resolve(None) == {}

    def test_a_declared_name_no_scro_names_binds_by_editor_id(self):
        """`pme Z003` plays effectEnchantConjuration, which no SCRO lists; a SCRO-bound name keeps its value.

        See: docs/commentary/tes5_import_quest.md#vmad-property-binding
        """
        from script_convert.cross_ref import CrossRefGraph
        from tes5_import.dialogue.quest import _bind_unnamed
        xref = CrossRefGraph()
        xref.edid_to_formid['effectenchantconjuration'] = '0001AAAA'
        xref.record_type['0001AAAA'] = 'EFSH'
        props = {'SE13Obelisk2Ref': 0x01015645}
        _bind_unnamed(props, {'effectEnchantConjuration': 'EffectShader', 'se13obelisk2ref': 'ObjectReference'},
                      xref, {})
        assert props['SE13Obelisk2Ref'] == 0x01015645 and 'se13obelisk2ref' not in props
        assert props['effectEnchantConjuration'] & 0xFFFFFF == 0x01AAAA


# ---------------------------------------------------------------------------
# NPC-to-NPC conversation chains (npc_conversations.py)
# ---------------------------------------------------------------------------

class TestNpcConversationChains:
    """Oblivion's engine-scheduled NPC-to-NPC conversations have no Skyrim
    scheduler; quest-advancing chains are replayed by a generated driver
    (CharacterGen 26->27 is the canonical case). The plan is the mirroring
    contract between the importer (VMAD bindings) and the script pipeline
    (generated .psc) — these tests pin the analysis both sides share."""

    A_BASE, B_BASE = 0x000AAA01, 0x000AAA02
    QUEST = 0x000AAA10
    HELLO_D, MID_D, GBYE_D = 0x000000D2, 0x000AAA20, 0x000AAA21

    @staticmethod
    def _f(v: float) -> int:
        return struct.unpack('<I', struct.pack('<f', v))[0]

    def _info(self, fid, parent, text, conds, choices=(), result='', ns='0'):
        rec = {'Signature': 'INFO', 'FormID': f'{fid:08X}',
               'ParentDIAL': f'{parent:08X}', 'DATA.DialogType': '1',
               'DATA.NextSpeaker': ns, 'DATA.Flags': '0',
               'QSTI.Quest': f'{self.QUEST:08X}',
               'Response[0].ResponseText': text,
               'ConditionCount': str(len(conds))}
        for i, c in enumerate(conds):
            rec[f'Condition[{i}].Raw'] = c.hex()
        rec['ChoiceCount'] = str(len(choices))
        for i, ch in enumerate(choices):
            rec[f'Choice[{i}]'] = f'{ch:08X}'
        if result:
            rec['ResultScript'] = result
        return rec

    def _by_type(self, head_conds=None, goodbye_result='setstage MyQuest 27'):
        head_conds = head_conds if head_conds is not None else [
            _tes4_ctda(func=72, p1=self.A_BASE),
            _tes4_ctda(type_byte=0x02, func=72, p1=self.B_BASE),
            _tes4_ctda(func=58, comp=self._f(26.0), p1=self.QUEST),
        ]
        head = self._info(0x000AAA30, self.HELLO_D,
                          'Are you all right, sire?', head_conds,
                          choices=(self.MID_D,))
        mid = self._info(0x000AAA31, self.MID_D, 'Captain Renault?', [
            _tes4_ctda(func=72, p1=self.B_BASE),
            _tes4_ctda(func=58, comp=self._f(26.0), p1=self.QUEST),
        ], choices=(self.GBYE_D,))
        gbye = self._info(0x000AAA32, self.GBYE_D, 'She is dead.', [
            _tes4_ctda(func=72, p1=self.A_BASE),
            _tes4_ctda(func=58, comp=self._f(26.0), p1=self.QUEST),
        ], result=goodbye_result)
        return {
            'DIAL': [
                {'Signature': 'DIAL', 'FormID': f'{self.HELLO_D:08X}',
                 'EditorID': 'HELLO', 'DATA.Type': '1'},
                {'Signature': 'DIAL', 'FormID': f'{self.MID_D:08X}',
                 'EditorID': 'MidTopic', 'DATA.Type': '1'},
                {'Signature': 'DIAL', 'FormID': f'{self.GBYE_D:08X}',
                 'EditorID': 'GOODBYE', 'DATA.Type': '1'},
            ],
            'INFO': [head, mid, gbye],
            'QUST': [{'Signature': 'QUST', 'FormID': f'{self.QUEST:08X}',
                      'EditorID': 'MyQuest'}],
            'SCPT': [],
            'ACHR': [
                {'Signature': 'ACHR', 'FormID': '000AAB01',
                 'EditorID': 'ARef', 'NAME': f'{self.A_BASE:08X}'},
                {'Signature': 'ACHR', 'FormID': '000AAB02',
                 'EditorID': 'BRef', 'NAME': f'{self.B_BASE:08X}'},
            ],
            'ACRE': [],
        }

    def _plan(self, **kw):
        from tes5_import.dialogue.conversations import build_conversation_plan
        return build_conversation_plan(self._by_type(**kw),
                                       plugin_stem='Test')

    def test_quest_advancing_chain_is_restored(self):
        plan = self._plan()
        assert len(plan['chains']) == 1
        c = plan['chains'][0]
        assert c['subj']['ref_edid'] == 'ARef'
        assert c['tgt']['ref_edid'] == 'BRef'
        assert [h['topic_edid'] for h in c['hops']] == ['MidTopic', 'GOODBYE']
        # NextSpeaker=Target alternates: head is A, so Mid is B, GOODBYE is A.
        assert [h['speaker'] for h in c['hops']] == ['B', 'A']
        assert c['gates'] == [{'kind': 'stage', 'quest_fid': self.QUEST,
                               'quest_edid': 'MyQuest', 'op': '==',
                               'value': 26}]

    def test_dropped_mid_topic_is_undropped_not_skipped(self):
        """MidTopic is Type-1 chatter the NPC-to-NPC drop would remove; a
        restored chain must instead carry it (the driver Says it)."""
        plan = self._plan()
        assert plan['chains'][0]['undrop_topic_fids'] == [self.MID_D]

    def test_flavor_chain_stays_dropped(self):
        """No quest-advancing result anywhere -> not restored (the
        better-absent-than-wrong rule for pure chatter)."""
        plan = self._plan(goodbye_result='')
        assert plan['chains'] == []

    def test_negative_identity_is_not_an_address(self):
        """GetIsID(npc)[Target] == 0 EXCLUDES that npc — such a head is a
        player greeting with an exclusion, not an NPC-to-NPC opener."""
        conds = [
            _tes4_ctda(func=72, p1=self.A_BASE),
            _tes4_ctda(type_byte=0x02, comp=0, func=72, p1=self.B_BASE),
            _tes4_ctda(func=58, comp=self._f(26.0), p1=self.QUEST),
        ]
        plan = self._plan(head_conds=conds)
        assert plan['chains'] == []

    def test_unsupported_gate_skips_the_chain(self):
        """A gate the driver cannot compile must SKIP the chain — firing a
        conversation early is worse than leaving it absent."""
        conds = [
            _tes4_ctda(func=72, p1=self.A_BASE),
            _tes4_ctda(type_byte=0x02, func=72, p1=self.B_BASE),
            _tes4_ctda(func=45, comp=self._f(1.0), p1=self.A_BASE),
        ]
        plan = self._plan(head_conds=conds)
        assert plan['chains'] == []
        assert any('unsupported gate' in why for _fid, why in plan['skipped'])

    def test_generated_psc_shape(self):
        """Each hop is asked until it begins, then waited out plus the 0.6s beat.

        The measured length is only the FALLBACK argument, and the `!= None`
        guards disable a chain whose binding diverged instead of aborting the
        poll function.
        """
        from tes5_import.dialogue.conversations import generate_driver_psc
        plan = self._plan()
        psc = generate_driver_psc(plan, {'info:000AAA31': 3.0})
        assert psc.startswith('ScriptName TES4NPCConvTest extends Quest')
        assert '_length = TES4Polyfill.SayLineUntilBegun(Conv0A, Conv0T0, 4.00)' in psc
        assert 'SayLineUntilBegun(Conv0B, Conv0T1, 3.00)' in psc
        assert 'SayLineUntilBegun(Conv0A, Conv0T2, 4.00)' in psc
        assert psc.count('Utility.Wait(_length + 0.6)') == 3
        latch = psc.index('If _length > 0.0')
        assert psc.index('Conv0T2, 4.00') < latch < psc.index('_done0 = True')
        assert '.Say(' not in psc
        assert 'Conv0Q0.GetStage() == 26' in psc
        assert 'Conv0T0 != None' in psc and 'Conv0Q0 != None' in psc

    def test_property_bindings_mirror_the_psc(self):
        """Every Conv* property the psc declares must be bound by
        chain_property_bindings + the caller's T0 — name-for-name."""
        import re as _re
        from tes5_import.dialogue.conversations import (chain_property_bindings,
                                                   generate_driver_psc)
        plan = self._plan()
        chain = plan['chains'][0]
        props = chain_property_bindings(chain, lambda f: 0x01000000 | f,
                                        lambda hop: 0x01BB0000)
        props['Conv0T0'] = 0x01AA0000
        psc = generate_driver_psc(plan, {})
        declared = set(_re.findall(r'Property (Conv\w+) Auto', psc))
        assert declared == set(props)

    def test_overlapping_chains_are_mutually_exclusive(self):
        """Two heads opening the same authored talk must retire each other,
        or the whole conversation replays (MS91 Weebam-Na/Mazoga)."""
        from tes5_import.dialogue.conversations import (build_conversation_plan,
                                                   generate_driver_psc)
        by_type = self._by_type()
        second = self._info(0x000AAA33, self.HELLO_D, 'You wanted me?', [
            _tes4_ctda(func=72, p1=self.B_BASE),
            _tes4_ctda(type_byte=0x02, func=72, p1=self.A_BASE),
            _tes4_ctda(func=58, comp=self._f(26.0), p1=self.QUEST),
        ], choices=(self.GBYE_D,))
        by_type['INFO'].append(second)
        plan = build_conversation_plan(by_type, plugin_stem='Test')
        assert len(plan['chains']) == 2
        assert plan['chains'][0]['exclusive_with'] == [1]
        assert plan['chains'][1]['exclusive_with'] == [0]
        psc = generate_driver_psc(plan, {})
        done1 = [l for l in psc.splitlines() if l.strip() == '_done1 = True']
        assert len(done1) == 2      # its own block and chain 0's

    def _speaker_only_head(self, by_type, mid_speakers=None):
        """`by_type` with a head naming only A plus a player-distance gate, and Mid lines by `mid_speakers`."""
        by_type['INFO'][0] = self._info(0x000AAA30, self.HELLO_D, 'You are in good spirits today', [
            _tes4_ctda(func=72, p1=self.A_BASE),
            _tes4_ctda(func=58, comp=self._f(26.0), p1=self.QUEST),
            _tes4_ctda(type_byte=0x80, comp=self._f(400.0), func=1, p1=0x14),
        ], choices=(self.MID_D,))
        for k, spk in enumerate(mid_speakers or ()):
            by_type['INFO'].append(self._info(0x000AAA40 + k, self.MID_D, 'Indeed.', [
                _tes4_ctda(func=72, p1=spk),
                _tes4_ctda(func=58, comp=self._f(26.0), p1=self.QUEST),
            ], choices=(self.GBYE_D,)))
        return by_type

    def test_reply_named_listener_is_restored(self):
        """A head naming only its speaker takes its listener from the reply (TG04 Hlidara/Alessia).

        Its GetDistance(Player) gate is kept and runs on the speaker.
        See: docs/commentary/tes5_import_dialogue.md#the-npc-to-npc-conversation-scheduler
        """
        from tes5_import.dialogue.conversations import build_conversation_plan, generate_driver_psc
        plan = build_conversation_plan(self._speaker_only_head(self._by_type()), plugin_stem='Test')
        assert len(plan['chains']) == 1
        c = plan['chains'][0]
        assert (c['subj']['ref_edid'], c['tgt']['ref_edid']) == ('ARef', 'BRef')
        assert [h['speaker'] for h in c['hops']] == ['B', 'A']
        assert {'kind': 'distance', 'op': '<', 'value': 400.0} in c['gates']
        assert 'Conv0A.GetDistance(Game.GetPlayer()) < 400' in generate_driver_psc(plan, {})

    def test_reply_naming_two_npcs_names_no_listener(self):
        """Reply lines spoken by two different NPCs name no single listener: no chain."""
        from tes5_import.dialogue.conversations import build_conversation_plan
        by_type = self._speaker_only_head(self._by_type(), mid_speakers=(0x000AAA03,))
        assert build_conversation_plan(by_type, plugin_stem='Test')['chains'] == []

    def test_follow_up_in_another_quest_continues_the_chain(self):
        """A reply filed under another quest still continues the chain (MQ15 -> MQConversations).

        As in MQ15, the head itself advances its quest.
        """
        by_type = self._by_type()
        by_type['INFO'][0]['ResultScript'] = 'setstage MyQuest 27'
        by_type['INFO'][2]['QSTI.Quest'] = '000AAA11'
        by_type['QUST'].append({'Signature': 'QUST', 'FormID': '000AAA11', 'EditorID': 'Talk'})
        from tes5_import.dialogue.conversations import build_conversation_plan
        hops = build_conversation_plan(by_type, plugin_stem='Test')['chains'][0]['hops']
        assert [h['topic_edid'] for h in hops] == ['MidTopic', 'GOODBYE']


class TestStartConversationWalk:
    """`StartConversation A B topic` continues through each played line's Choice list.

    Modeled on Knights.esp's ND09ProphetSermon01 -> 02 -> 03 (`setstage ND09 25`).
    See: docs/commentary/tes5_import_dialogue.md#script-started-conversation-chains
    """

    S1, S2, S3, CHAT, BYE = 0x01000100, 0x01000200, 0x01000300, 0x01000400, 0x01000500
    QUEST, OTHER_QUEST = 0x01000900, 0x01000901

    @staticmethod
    def _dial(fid, edid):
        """A Type-1 conversation topic."""
        return {'Signature': 'DIAL', 'FormID': f'{fid:08X}', 'EditorID': edid,
                'DATA.Type': '1'}

    @staticmethod
    def _info(fid, parent, quest, choices=(), ns=1):
        """A line under `parent` owned by `quest`, naming `choices` next."""
        rec = {'Signature': 'INFO', 'FormID': f'{fid:08X}', 'ParentDIAL': f'{parent:08X}',
               'QSTI.Quest': f'{quest:08X}', 'DATA.NextSpeaker': str(ns)}
        rec.update({f'Choice[{i}]': f'{c:08X}' for i, c in enumerate(choices)})
        return rec

    def _by_type(self):
        """Three chained sermon topics, plus off-quest chatter and GOODBYE choices."""
        return {
            'DIAL': [self._dial(self.S1, 'Sermon01'), self._dial(self.S2, 'Sermon02'),
                     self._dial(self.S3, 'Sermon03'), self._dial(self.CHAT, 'Chatter'),
                     self._dial(self.BYE, 'GOODBYE')],
            'INFO': [self._info(0x01000101, self.S1, self.QUEST, (self.S2,)),
                     self._info(0x01000201, self.S2, self.QUEST,
                                (self.S3, self.CHAT, self.BYE), ns=0),
                     self._info(0x01000301, self.S3, self.QUEST),
                     self._info(0x01000401, self.CHAT, self.OTHER_QUEST, (self.S1,)),
                     self._info(0x01000501, self.BYE, self.QUEST)],
            'SCPT': [{'SCTX': 'begin GameMode\nstartconversation ProphetRef Sermon01\nend'}],
        }

    def test_walk_keeps_continuations_only(self):
        """Choice-linked topics are reached; another quest's chatter and GOODBYE are not."""
        from tes5_import.dialogue.conversation_routes import reachable_topics
        assert set(reachable_topics(self._by_type())) == {self.S1, self.S2, self.S3}

    def test_routes_follow_each_line(self):
        """Each line routes to its own reached next topics; a line with none ends it."""
        from tes5_import.dialogue.conversation_routes import conversation_routes, routed_starts
        by_type = self._by_type()
        routes = conversation_routes(by_type, 'Knights.esp', ['Oblivion.esm'])
        assert routes == {0x000101: (1, [('Knights.esp', 0x000200)]),
                          0x000201: (0, [('Knights.esp', 0x000300)])}
        assert routed_starts(by_type, routes) == {'sermon01'}

    def test_route_script_names_topics_by_plugin(self):
        """The generated script finds each next topic in its own plugin file."""
        from tes5_import.dialogue.conversation_routes import (conversation_routes,
                                                              generate_route_psc)
        psc = generate_route_psc('TES4_ConvRoute_Knights', conversation_routes(
            self._by_type(), 'Knights.esp', ['Oblivion.esm']))
        assert 'Game.GetFormFromFile(0x000300, "Knights.esp") as Topic' in psc
        assert '  If aiInfo == 0x000201\n    Return 1\n' in psc


class TestForceGreetOncePerDay:
    def test_quest_gated_forcegreet_keeps_once_per_day(self):
        """convert_flags strips Once Per Day from quest-gated packages (the
        Renault secret-door regression), but a FORCE-GREET's daily latch is
        its only retire mechanism when the greeting advances no stage —
        CGBaurusGreetPlayer re-fired forever and stalled CharacterGen 56.
        Vanilla ships 0x400 on 57 of its 302 ForceGreet-template packages,
        including quest-gated ones, so restoring it is vanilla-legal."""
        from tes5_import.packages.converter import convert_PACK, PackContext
        rec = {'Signature': 'PACK', 'FormID': '0002C2F1',
               'EditorID': 'CGBaurusGreetPlayer',
               'PKDT.Type': '0', 'PKDT.Flags': '5124',
               'PLDT.Type': '2', 'PLDT.Location': '0', 'PLDT.Radius': '500',
               'PTDT.Type': '0', 'PTDT.Target': '00000014',
               'PTDT.Count': '200'}
        ctx = PackContext()
        ctx.quest_of = lambda fid: 0x0100AAAA          # quest-gated
        blob = convert_PACK(rec, ctx)
        pkdt = _find_subrecord(blob, b'PKDT')
        flags = struct.unpack_from('<I', pkdt, 0)[0]
        assert flags & 0x400, 'Once Per Day lost - the greet never retires'
        assert flags & 0x004, 'Must Complete lost'

    def test_non_forcegreet_quest_gated_still_strips_once_per_day(self):
        """The Renault fix must survive: an ordinary quest-gated package
        (UseItemAt/Travel) still loses the daily latch."""
        from tes5_import.packages.converter import (convert_flags, T4_ONCE_PER_DAY,
                                                T5_ONCE_PER_DAY)
        flags, _ = convert_flags(T4_ONCE_PER_DAY, 2, True, quest_gated=True)
        assert not (flags & T5_ONCE_PER_DAY)


class TestSaySpeakAsIdentityGate:
    """Actor-identity gates must fail OPEN inside a speak-as topic.

    TES4 `ArenaMatchPlayerRef.Say Announcer 1 ArenaMouth 1` resolves the
    speaker to ArenaMouth, so the INFO's `GetIsID ArenaMouth` passes.  Skyrim's
    Say has no speak-as argument: the speaker stays the emitting XMarker, which
    has no base NPC, no voice type and no race, so those gates can never pass.
    No INFO is selected and the line is SILENT while the caller's timers run on
    (the Arena announcer said nothing yet the gates opened).

    Keyed on the TOPIC, never the NPC -- SEThadon is a real actor who speaks
    his own lines AND lends his identity to a marker-spoken shout.
    See tes5_import/dialogue/speak_as.py.
    """

    ARENA_ANNOUNCER_DIAL = 0x046652

    def _ctda(self, func, param1, run_on_target=False):
        import struct
        return struct.pack('<B3xIIII', 0x02 if run_on_target else 0x00,
                           struct.unpack('<I', struct.pack('<f', 1.0))[0],
                           func, param1, 0)

    def _info(self, dial=None, raws=()):
        rec = {'ParentDIAL': f'{dial:08X}'} if dial is not None else {}
        for i, r in enumerate(raws):
            rec[f'Condition[{i}].Raw'] = r.hex()
        return rec

    def test_identity_gate_dropped_in_speak_as_topic(self):
        from tes5_import.base import conditions as dc
        dc.set_speak_as_topics({self.ARENA_ANNOUNCER_DIAL})
        try:
            out = dc.convert_ctda(self._ctda(72, 0x00046653), offset=0,
                                  in_speak_as_topic=True)
            assert out is None
        finally:
            dc.set_speak_as_topics(set())

    def test_playable_race_gate_dropped_in_speak_as_topic(self):
        """The QUST-level gate ArenaAnnouncer carries."""
        from tes5_import.base import conditions as dc
        out = dc.convert_ctda(self._ctda(254, 0), offset=0,
                              in_speak_as_topic=True)
        assert out is None

    def test_identity_gate_survives_outside_a_speak_as_topic(self):
        """A normal speaker keeps its authored identity gate."""
        from tes5_import.base import conditions as dc
        out = dc.convert_ctda(self._ctda(72, 0x0001C1A2), offset=0,
                              in_speak_as_topic=False)
        assert out is not None

    def test_thadons_own_lines_are_untouched(self):
        """SEThadon lends his identity to a marker shout in ANOTHER topic;
        that must not weaken the lines he delivers himself."""
        from tes5_import.base import conditions as dc
        dc.set_speak_as_topics({0x07B20F})       # some other, speak-as topic
        try:
            rec = self._info(dial=0x0000D2,      # Thadon's own topic
                             raws=[self._ctda(72, 0x00012106)])
            assert dc.is_speak_as_record(rec) is False
            out = dc.convert_ctda(self._ctda(72, 0x00012106), offset=0,
                                  in_speak_as_topic=dc.is_speak_as_record(rec))
            assert out is not None
        finally:
            dc.set_speak_as_topics(set())

    def test_target_run_identity_is_not_touched_by_this_rule(self):
        """RunOnTarget identities have their own, separate handling."""
        from tes5_import.base import conditions as dc
        out = dc.convert_ctda(self._ctda(72, 0x00046653, run_on_target=True),
                              offset=0, in_speak_as_topic=True)
        assert out is not None

    def test_is_speak_as_record_reads_the_parent_topic(self):
        from tes5_import.base import conditions as dc
        dc.set_speak_as_topics({self.ARENA_ANNOUNCER_DIAL})
        try:
            assert dc.is_speak_as_record(
                self._info(dial=self.ARENA_ANNOUNCER_DIAL)) is True
            assert dc.is_speak_as_record(self._info(dial=0x0000C8)) is False
            assert dc.is_speak_as_record({}) is False
        finally:
            dc.set_speak_as_topics(set())

    def test_no_speaker_gate_is_added_to_a_speak_as_line(self, monkeypatch):
        """The stand-in speaker is no actor, so an added identity gate mutes it."""
        from collections import defaultdict
        from tes5_import.base import conditions as dc
        from tes5_import.dialogue import groups
        from tes5_import.record_types import actor_common
        monkeypatch.setattr(actor_common, 'origin_gate', lambda rec: b'ORIGIN')
        rec = self._info(dial=self.ARENA_ANNOUNCER_DIAL)

        def gates(is_bark):
            return groups._build_injected_ctdas(
                rec, is_bark, {}, set(), set(), b'QUEST', b'', 0,
                defaultdict(int), sibling_npcs={0x01000001})

        assert all(gates(bark) != b'QUEST' for bark in (True, False))
        monkeypatch.setattr(dc, 'is_speak_as_record', lambda _rec: True)
        assert [gates(bark) for bark in (True, False)] == [b'QUEST', b'QUEST']

    def test_scanner_finds_the_announcer_topic_not_the_npc(self):
        from tes5_import.dialogue.speak_as import scan_speak_as_topics
        by_type = {
            'DIAL': [{'FormID': '00046652', 'EditorID': 'Announcer'}],
            'NPC_': [{'FormID': '00046653', 'EditorID': 'ArenaMouth'}],
            'SCPT': [{'SCTX': 'ArenaMatchPlayerRef.Say Announcer 1 '
                              'ArenaMouth 1'}],
        }
        assert scan_speak_as_topics(by_type) == {0x046652}

    def test_scanner_ignores_a_plain_say(self):
        from tes5_import.dialogue.speak_as import scan_speak_as_topics
        by_type = {
            'DIAL': [{'FormID': '000000C8', 'EditorID': 'GREETING'}],
            'SCPT': [{'SCTX': 'SomeRef.Say GREETING'}],
        }
        assert scan_speak_as_topics(by_type) == set()


class TestSeqListsEveryOwnStartGameQuest:
    """The .seq lists every start-game QUST this file writes, synthesized ones included.

    A start-game quest missing from it gets no dialogue loaded in a new game:
    `TES4SpeakAs` was left out and every speak-as scene was silent until a
    save was loaded (confirmed in game).
    See: docs/commentary/tes5_import_dialogue.md#speak-as-quest-in-the-seq
    """

    def test_scans_written_quests(self):
        """Own-index quests with DNAM bit 0 are listed, compressed ones too."""
        import zlib
        from tes5_import.base.writer import pack_record, pack_subrecord
        from tes5_import.pipeline_finalize import _own_sge_quests

        def quest(fid, dnam_flags, compress=False):
            """One packed QUST carrying only a DNAM with `dnam_flags`."""
            body = pack_subrecord('DNAM', struct.pack('<HBBII', dnam_flags, 0, 0, 0, 0))
            if not compress:
                return pack_record('QUST', fid, 0, body)
            packed = struct.pack('<I', len(body)) + zlib.compress(body)
            return (b'QUST' + struct.pack('<III', len(packed), 0x40000, fid)
                    + b'\0' * 8 + packed)

        w = _FakeWriter()
        w._top_groups = {'QUST': [quest(0x0129CBF5, 0x0011),
                                  quest(0x01000010, 0x0000),
                                  quest(0x01000020, 0x0011, compress=True),
                                  quest(0x00000030, 0x0011)]}
        assert _own_sge_quests(w) == {0x0129CBF5, 0x01000020}


class TestSpeakAsScenes:
    """A speak-as line is a one-action scene of `TES4SpeakAs` on a voiced TACT.

    The engine names a scene line's voice file after the SCENE's quest, so the
    scene topic must be owned by `TES4SpeakAs` too (confirmed in game: the
    announcer was silent until it was).
    See: docs/commentary/tes5_import_dialogue.md#speaker-activator-construction
    """

    def _by_type(self):
        return {
            'DIAL': [{'FormID': '00046652', 'EditorID': 'Announcer'}],
            'NPC_': [{'FormID': '00046653', 'EditorID': 'ArenaMouth',
                      'FULL': 'Arena Mouth'}],
            'REFR': [{'FormID': '0000A000', 'EditorID': 'ArenaMatchPlayerRef',
                      'NAME': '0000003B'}],
            'SCPT': [{'SCTX': 'ArenaMatchPlayerRef.Say Announcer 1 ArenaMouth 1'}],
        }

    def _build(self):
        """(speak_as module, writer) after building the announcer's speaker and scene."""
        from tes5_import.dialogue import speak_as
        speak_as.reset()
        writer = _FakeWriter()
        by_type = self._by_type()
        speak_as.build_speaker_activators(by_type, writer, {0x01046653: 0x01000777})
        return speak_as, writer

    def test_a_dependent_plugins_speaker_is_its_own_record(self):
        """The minted reference of a plugin with a master sits at the plugin's index, never over a master's record."""
        from tes5_import.base.text_reader import get_formid
        from tes5_import.dialogue import speak_as
        speak_as.reset()
        set_formid_index_offset(1)
        try:
            by_type, writer = self._by_type(), _FakeWriter()
            writer._next, writer.own_index = 0x02F00000, 2
            speak_as.build_speaker_activators(by_type, writer, {0x01046653: 0x01000777})
            assert get_formid(by_type['REFR'][-1], 'FormID') == speak_as._SPEAKER_REFS[
                ('arenamatchplayerref', 'arenamouth')]
        finally:
            set_formid_index_offset(0)

    def test_scene_speaks_the_topic_at_its_own_index(self):
        """get_formid already shifts the index; the scene must not shift it again."""
        from tes5_import.base import tes5_reader as R
        set_formid_index_offset(1)
        try:
            speak_as, writer = self._build()
            scen = [b for s, b in writer.records if s == 'SCEN']
            assert len(scen) == 1
            subs = R.subrecords(scen[0][24:])
            topics = [struct.unpack('<I', d)[0] for s, d in subs if s == b'DATA']
            quests = [struct.unpack('<I', d)[0] for s, d in subs if s == b'PNAM']
            assert topics == [0x01046652]
            assert quests == [speak_as.scene_quest_fid()] != [0]
        finally:
            set_formid_index_offset(0)

    def test_scene_topic_is_owned_by_the_scene_quest(self):
        """A scene topic's owner is TES4SpeakAs; any other keeps its own quest."""
        from tes5_import.dialogue import groups
        set_formid_index_offset(1)
        try:
            speak_as, _w = self._build()
            dial = {'FormID': '00046652', 'Quest[0]': '0001E641', 'QuestCount': '1'}
            orig, owner = groups._topic_owner(dial, 0x01F0FFFF, True)
            assert (orig, owner) == (0x0101E641, speak_as.scene_quest_fid())
            assert groups._topic_owner(dial, 0x01F0FFFF, False)[1] == 0x0101E641
        finally:
            set_formid_index_offset(0)

    def test_topic_whose_lines_all_name_another_quest_is_owned_by_it(self):
        """SE04XedilianChoice lists SE04, its only line is SE04Shell's: SE04Shell owns it, SE04 never starts in time."""
        from tes5_import.dialogue import groups
        set_formid_index_offset(1)
        try:
            dial = {'FormID': '00044F50', 'Quest[0]': '00012105', 'QuestCount': '1'}
            lines = [{'FormID': '00044F52', 'QSTI.Quest': '0004A755'}]
            assert groups._topic_owner(dial, 0x01F0FFFF, False, lines) == (0x0104A755, 0x0104A755)
            assert groups._topic_owner(dial, 0x01F0FFFF, False)[1] == 0x01012105
        finally:
            set_formid_index_offset(0)

    def test_info_names_its_speaker_and_2d_output(self):
        """A speak-as INFO gets ANAM = the spoken-as NPC and ONAM = SOMDialogue2D."""
        set_formid_index_offset(1)
        try:
            speak_as, _w = self._build()
            out = speak_as.speaker_subrecords({'ParentDIAL': '00046652'}, 1)
            assert out[:6] == b'ANAM\x04\x00'
            assert struct.unpack('<I', out[6:10])[0] == 0x01046653
            assert out[10:16] == b'ONAM\x04\x00'
            assert speak_as.speaker_subrecords({'ParentDIAL': '000000C8'}, 1) == b''
        finally:
            set_formid_index_offset(0)


class TestResetInteriorMovers:
    """ResetInterior sends home what scripts moved into the reset cell.

    See: docs/commentary/script_convert.md#resetinterior-sends-moved-refs-home
    """

    def _by_type(self, result):
        """An Arena in miniature: a holding cell, a match cell, one combatant."""
        return {
            'CELL': [{'FormID': '0018AE56', 'EditorID': 'Holding'},
                     {'FormID': '00091B46', 'EditorID': 'ArenaMatchCell'}],
            'REFR': [{'FormID': '00091B7B', 'EditorID': 'OpponentMarkerRef',
                      'ParentCELL': '00091B46'},
                     {'FormID': '00091B7C', 'EditorID': 'LocalRef',
                      'ParentCELL': '00091B46'}],
            'ACHR': [{'FormID': '0018AE5B', 'EditorID': 'Combatant0ARef',
                      'ParentCELL': '0018AE56'}],
            'INFO': [{'ResultScript': result}],
        }

    def test_moved_in_combatant_is_listed(self):
        """A ref moved to a marker in a reset cell is that cell's mover."""
        from tes5_import.dialogue.reset_interior import scan_reset_movers
        movers = scan_reset_movers(self._by_type(
            'Combatant0ARef.MoveTo OpponentMarkerRef\r\n'
            'LocalRef.MoveTo OpponentMarkerRef\r\nResetInterior ArenaMatchCell'))
        assert movers == {'arenamatchcell': {0x0018AE5B}}

    def test_unreset_cell_has_no_movers(self):
        """Without a ResetInterior on the cell nothing is listed."""
        from tes5_import.dialogue.reset_interior import scan_reset_movers
        movers = scan_reset_movers(self._by_type(
            'Combatant0ARef.MoveTo OpponentMarkerRef'))
        assert not movers


def test_said_once_greeting_retires_only_at_the_end_of_its_chain():
    """Kathutet (MQ15): a say-once greeting is retired by the line ending its choice chain, not the first answer."""
    from tes5_import.dialogue.unlocks import _said_once_reveals, said_once_global

    def info(fid, topic, choices=(), flags=0):
        """One export INFO with its choices."""
        rec = {"FormID": fid, "ParentDIAL": topic, "DATA.Flags": str(flags)}
        rec.update({"Choice[%d]" % i: c for i, c in enumerate(choices)})
        return rec

    infos = [info("0003C93C", "000000C8", ["0003E8EE"], flags=4),
             info("0003E8F3", "0003E8EE", ["0003E8ED"]),
             info("0003E8F4", "0003E8ED", ["0003E8EB"]),
             info("0003E8F7", "0003E8EB"),
             info("0003E8F9", "0003E8EB", ["0003E8EE"], flags=1)]
    dials = {int(t, 16): {"EditorID": "T%s" % t} for t in ("0003E8EE", "0003E8ED", "0003E8EB")}
    out = _said_once_reveals(infos, dials, lambda d: False, lambda edid, kind: (None, None, None, False))
    gname = said_once_global(0x03C93C)
    assert {f for f, gs in out.items() if gname in gs} == {0x03C93C, 0x03E8F7, 0x03E8F9}


def test_fallout_prompt_is_the_info_rnam():
    """A FO3/FNV INFO's Prompt becomes the Skyrim INFO's RNAM; an INFO with none writes nothing."""
    from tes5_import.dialogue import converter
    assert converter._info_prompt({'RNAM': 'Sure, I can help.'}) == b'RNAM' + struct.pack('<H', 18) + b'Sure, I can help.\x00'
    assert converter._info_prompt({}) == b''


def test_fallout_stage_log_text_is_not_journal_text(monkeypatch):
    """A FO3/FNV stage log note (CG03Test's) lists no quest, writes no CNAM, mints no objective."""
    from tes5_import.dialogue import quest
    rec = {'FormID': '00038AEF', 'EditorID': 'CG03Test', 'FULL': 'G.O.A.T. script quest',
           'StageCount': '1', 'Stage[0].Index': '1', 'Stage[0].LogCount': '1',
           'Stage[0].Log[0].Flags': '0', 'Stage[0].Log[0].Text': 'Check if barter skill'}
    assert struct.unpack_from('<I', quest._quest_dnam(rec), 8)[0] == 8
    monkeypatch.setattr(world_falloutnv, '_IS_FALLOUT_SOURCE', [True])
    assert struct.unpack_from('<I', quest._quest_dnam(rec), 8)[0] == 0
    assert b'CNAM' not in quest._quest_stages(rec, 1)
    assert quest.quest_objectives(rec, []) == b''
