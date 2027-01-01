"""
Tests for script_convert/ — TES4 script → Papyrus conversion.
"""

import os
import re
import struct
from pathlib import Path

import pytest
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from script_convert.cross_ref import CrossRefGraph
from script_convert.resolve import resolve_property_formid
from script_convert.commands_falloutnv import sign_after_race
from script_convert.converter import ScriptConverter
from script_convert.message_menus import build_message_plan
from script_convert.blocks import BLOCK_MAP, block_filter_guard
from script_convert.emit.dispatch import emit_command
from script_convert.constants import (
    TYPE_MAP,
    ACTOR_VALUE_MAP,
    TES4_ATTRIBUTES,
    PAPYRUS_MAX_SCRIPT_NAME,
    is_generated_script_type,
    papyrus_script_name,
    safe_property_name,
    script_prefix,
    PLAYER_ALIAS_EXTENDS,
)
from asset_convert.game_paths import (current_namespace,
                                      set_namespace)
from script_convert.tes4 import nodes as N
from script_convert.emit import expr as _E
from script_convert.emit import script as _S
from script_convert.tes5.blocks import (
    Kind,
    classify,
    hoist_quest_start_above_writes,
    scan,
)
from script_convert.tes4.lexer import T, tokenize
from script_convert.tes4.parser import (
    Mode,
    is_self_contained,
    parse,
    split_call_args,
    split_param_names,
    split_trailing_comment,
)
from script_convert.objective_completion import (
    _target_closes,
    objective_lines,
    parallel_stages,
    residue_stages,
    superseded_stages,
)
from script_convert.pipeline import (
    sanitize_name,
    _pack_wstring,
    build_vmad_quest_fragments,
    build_vmad_info_fragment,
    convert_all_scripts,
)


# ===========================================================================
# Node-path shims
#
# `_convert_line` / `_convert_expression` / `_convert_function_call` were the
# string seams into the converter.  The parser owns that job now, so these
# helpers do what those methods did internally: parse the source, emit the
# node.  Tests keep asserting on the same converted text.
# ===========================================================================

def conv_expr(converter, source, extends='ObjectReference'):
    """Convert one TES4 EXPRESSION, via the parse tree."""
    tree = _parse(f'if {source}\nendif')
    if not tree.body or not hasattr(tree.body[0], 'cond'):
        return source.strip()
    return _E.emit(converter, tree.body[0].cond, extends)


def conv_line(converter, source, extends='ObjectReference'):
    """Convert one TES4 STATEMENT, via the parse tree.

    An empty body means the line emits nothing on its own: a declaration is
    hoisted to `tree.variables`, and a block CLOSER (`endif`, `else`) belongs
    to the walk that owns the block, not to a line.
    """
    tree = _parse(source)
    body = [s for s in tree.body if not isinstance(s, N.Blank)]
    if not body:
        # A lone comment rides on the NEXT statement's `.comment`, so a
        # fragment holding only one parses to an empty body; a declaration
        # goes to `tree.variables` and a block closer belongs to the walk.
        stripped = source.strip()
        return stripped if stripped.startswith(';') else ''

    lines = _S.emit_stmt(converter, body[0], extends, 0)
    return lines[0].strip() if lines else ''


# ------------------------------------------------------------------------
# Multi-line statement shim
# ------------------------------------------------------------------------
def conv_lines(converter, source, extends='ObjectReference'):
    """Every line one TES4 STATEMENT emits, newline-joined.

    A Say assignment emits the pre-charge AND the SayLine call, so a
    first-line-only view of it is blind to the call itself.
    """
    tree = _parse(source)
    body = [st for st in tree.body if not isinstance(st, N.Blank)]
    if not body:
        return ''
    lines = _S.emit_stmt(converter, body[0], extends, 0)
    return '\n'.join(ln.strip() for ln in lines) if lines else ''


def _parse(source):
    from script_convert.tes4.parser import Mode, parse as _p
    return _p(source, Mode.FRAGMENT)


# ===========================================================================
# Fixtures
# ===========================================================================

@pytest.fixture
def xref():
    """Empty CrossRefGraph for unit tests."""
    return CrossRefGraph()


@pytest.fixture
def xref_with_quests():
    """CrossRefGraph with some quest references."""
    x = CrossRefGraph()
    x.quest_edids = {'mq01', 'daazura', 'tg04mistake'}
    x.formid_to_edid['00012345'] = 'TestQuest'
    x.edid_to_formid['testquest'] = '00012345'
    return x


@pytest.fixture
def converter(xref):
    return ScriptConverter(xref)


@pytest.fixture
def converter_with_quests(xref_with_quests):
    return ScriptConverter(xref_with_quests)


# ===========================================================================
# CrossRefGraph tests
# ===========================================================================

class TestCrossRefGraph:
    def test_empty_graph(self, xref):
        assert len(xref.formid_to_edid) == 0
        assert len(xref.quest_edids) == 0
        assert not xref.is_quest_ref('anything')

    def test_is_quest_ref(self, xref_with_quests):
        assert xref_with_quests.is_quest_ref('MQ01')
        assert xref_with_quests.is_quest_ref('DAAzura')
        assert not xref_with_quests.is_quest_ref('SomeNPC')

    def test_extends_class_quest(self):
        xref = CrossRefGraph()
        xref.script_formid_to_type['1234'] = 1
        assert xref.get_extends_class('1234') == 'Quest'

    def test_extends_class_magic_effect(self):
        xref = CrossRefGraph()
        xref.script_formid_to_type['2345'] = 256
        assert xref.get_extends_class('2345') == 'ActiveMagicEffect'

    def test_extends_class_object(self):
        xref = CrossRefGraph()
        xref.script_formid_to_type['3456'] = 0
        assert xref.get_extends_class('3456') == 'ObjectReference'

    def test_extends_class_actor_attachment(self):
        xref = CrossRefGraph()
        xref.script_formid_to_type['AAAA'] = 0
        xref.record_scri['BBBB'] = 'AAAA'
        xref.record_type['BBBB'] = 'NPC_'
        assert xref.get_extends_class('AAAA') == 'Actor'

    def test_load_from_export(self, tmp_path):
        """Test loading from a minimal export directory."""
        qust_file = tmp_path / 'QUST.txt'
        qust_file.write_text(
            '---RECORD_BEGIN---\n'
            'Signature=QUST\n'
            'FormID=00012345\n'
            'EditorID=TestQuest\n'
            'RecordFlags=0\n'
            '---RECORD_END---\n'
        )
        scpt_file = tmp_path / 'SCPT.txt'
        scpt_file.write_text(
            '---RECORD_BEGIN---\n'
            'Signature=SCPT\n'
            'FormID=00054321\n'
            'EditorID=MyScript\n'
            'SCHR.Type=1\n'
            '---RECORD_END---\n'
        )
        xref = CrossRefGraph()
        xref.load_from_export(str(tmp_path))
        assert xref.formid_to_edid['00012345'] == 'TestQuest'
        assert 'testquest' in xref.quest_edids
        assert xref.script_formid_to_edid['00054321'] == 'MyScript'
        assert xref.script_formid_to_type['00054321'] == 1

    def test_load_from_export_includes_masters(self, tmp_path):
        """An override plugin resolves EditorIDs owned by its MASTER.

        Translation.esp authors no GLOBs but 430 of its scripts read Nehrim's
        (SetGewitter, VarTrapMine); without the master's records the names are
        emitted as bare identifiers and the compiler rejects them.
        """
        master = tmp_path / 'Master.esm'
        master.mkdir()
        (master / 'GLOB.txt').write_text(
            '---RECORD_BEGIN---\n'
            'Signature=GLOB\n'
            'FormID=00020A0F\n'
            'EditorID=SetGewitter\n'
            'FNAM.Type=s\n'
            'FLTV.Value=0.0\n'
            '---RECORD_END---\n'
        )
        plugin = tmp_path / 'Plugin.esp'
        plugin.mkdir()
        (plugin / '_HEADER.txt').write_text('Master[0]=Master.esm\n')

        xref = CrossRefGraph()
        xref.load_from_export(str(plugin))
        assert xref.edid_to_formid['setgewitter'] == '00020A0F'
        assert xref.record_type['00020A0F'] == 'GLOB'
        assert xref.global_types['setgewitter'] == 's'

    def test_plugin_record_overrides_master(self, tmp_path):
        """Masters are scanned FIRST so the plugin's own version wins."""
        master = tmp_path / 'Master.esm'
        master.mkdir()
        (master / 'GLOB.txt').write_text(
            '---RECORD_BEGIN---\n'
            'Signature=GLOB\n'
            'FormID=00001111\n'
            'EditorID=SharedGlobal\n'
            'FNAM.Type=s\n'
            'FLTV.Value=1.0\n'
            '---RECORD_END---\n'
        )
        plugin = tmp_path / 'Plugin.esp'
        plugin.mkdir()
        (plugin / '_HEADER.txt').write_text('Master[0]=Master.esm\n')
        (plugin / 'GLOB.txt').write_text(
            '---RECORD_BEGIN---\n'
            'Signature=GLOB\n'
            'FormID=00001111\n'
            'EditorID=SharedGlobal\n'
            'FNAM.Type=f\n'
            'FLTV.Value=7.0\n'
            '---RECORD_END---\n'
        )
        xref = CrossRefGraph()
        xref.load_from_export(str(plugin))
        assert xref.global_types['sharedglobal'] == 'f'
        assert xref.global_values['sharedglobal'] == 7.0


# ===========================================================================
# Expression conversion tests
# ===========================================================================

class TestExpressionConversion:
    def test_simple_number(self, converter):
        assert conv_expr(converter, '42', 'ObjectReference') == '42'

    def test_simple_variable(self, converter):
        assert conv_expr(converter, 'myVar', 'ObjectReference') == 'myVar'

    def test_player_substitution(self, converter):
        result = conv_expr(converter, 'player', 'ObjectReference')
        assert result == 'Game.GetPlayer()'

    def test_getself_substitution(self, converter):
        result = conv_expr(converter, 'getSelf', 'ObjectReference')
        assert result == 'Self'

    def test_comparison_simple(self, converter):
        result = conv_expr(converter, 'x == 1', 'ObjectReference')
        assert result == 'x == 1'

    def test_comparison_with_function(self, converter_with_quests):
        result = conv_expr(converter_with_quests,
            'getstage MQ01 == 10', 'Quest')
        assert 'MQ01.GetStage()' in result
        assert '== 10' in result

    def test_logical_or(self, converter_with_quests):
        result = conv_expr(converter_with_quests,
            'getstage MQ01 == 10 || getstage MQ01 == 15', 'Quest')
        assert '||' in result
        assert 'MQ01.GetStage()' in result

    def test_logical_and(self, converter):
        result = conv_expr(converter, 'x == 1 && y == 2', 'ObjectReference')
        assert '&&' in result

    def test_not_equal(self, converter):
        result = conv_expr(converter, 'x <> y', 'ObjectReference')
        assert '!=' in result

    def test_isactionref_eq_1(self, converter):
        converter._current_event = 'Event OnActivate(ObjectReference akActionRef)'
        result = conv_expr(converter, 'IsActionRef player == 1', 'ObjectReference')
        assert 'akActionRef' in result
        assert 'Game.GetPlayer()' in result
        assert '((' not in result  # No double parens

    def test_isactionref_eq_0(self, converter):
        converter._current_event = 'Event OnActivate(ObjectReference akActionRef)'
        result = conv_expr(converter, 'IsActionRef player == 0', 'ObjectReference')
        assert '!' in result or 'not' in result.lower()
        assert 'akActionRef' in result

    def test_getsecondspassed(self, converter):
        result = conv_expr(converter, 'GetSecondsPassed', 'ObjectReference')
        assert '0.5' in result


# ===========================================================================
# Line conversion tests
# ===========================================================================

class TestLineConversion:
    def test_set_to(self, converter):
        result = conv_line(converter, 'set myVar to 42', 'ObjectReference')
        assert result == 'myVar = 42'

    def test_set_to_expression(self, converter):
        result = conv_line(converter, 'set myVar to x', 'ObjectReference')
        assert result == 'myVar = x'

    def test_if_statement(self, converter):
        result = conv_line(converter, 'if x == 1', 'ObjectReference')
        assert result == 'If x == 1'

    def test_else_belongs_to_the_block_not_the_line(self, converter):
        # A closer is emitted by the walk that owns the `If` (emit/script.py),
        # so on its own it converts to nothing.  The string path had to emit
        # `Else` here and then count keywords afterwards to check the block
        # balanced -- which is what `_balance_if_endif` existed to repair.
        assert conv_line(converter, 'else', 'ObjectReference') == ''

    def test_endif_belongs_to_the_block_not_the_line(self, converter):
        assert conv_line(converter, 'endif', 'ObjectReference') == ''

    def test_block_closers_are_emitted_by_the_walk(self, converter):
        # The pair really is emitted -- by the statement that owns the body.
        out = _S.emit_stmt(
            converter, _parse('if a == 1\nset b to 2\nelse\nset b to 3\nendif')
            .body[0], 'ObjectReference', 0)
        assert [ln.strip() for ln in out] == [
            'If a == 1', 'b = 2', 'Else', 'b = 3', 'EndIf']

    def test_return(self, converter):
        result = conv_line(converter, 'return', 'ObjectReference')
        assert result == 'Return'

    def test_comment(self, converter):
        result = conv_line(converter, '; This is a comment', 'ObjectReference')
        assert result == '; This is a comment'

    def test_empty_line(self, converter):
        result = conv_line(converter, '', 'ObjectReference')
        assert result == ''

    def test_variable_declaration(self, converter):
        # Variable declarations are handled at script level (_parse_source),
        # _convert_line skips them (returns empty)
        result = conv_line(converter, 'short myCount', 'ObjectReference')
        assert result == ''

    def test_float_declaration(self, converter):
        result = conv_line(converter, 'float timer', 'ObjectReference')
        assert result == ''




def convert_args(conv, args_src, func_name, extends):
    """`_convert_args` with `args_src` parsed into argument NODES."""
    from script_convert.tes4.lexer import tokenize
    from script_convert.tes4.parser import Parser
    call = Parser(tokenize('%s %s' % (func_name, args_src))).parse_expression()
    conv._arg_nodes = tuple(getattr(call, 'args', ()) or ())
    return emit_command(conv, None, func_name, extends, args=conv._arg_nodes)


def emit_function(conv, ref_name, func_name, args_src, extends):
    """`_emit_function` with `args_src` parsed into argument NODES."""
    from script_convert.tes4.lexer import tokenize
    from script_convert.tes4.parser import Parser
    args = ()
    if args_src.strip():
        call = Parser(tokenize(f'{func_name} {args_src}')).parse_expression()
        args = tuple(getattr(call, 'args', ()) or ())
    return emit_command(conv, ref_name, func_name, extends, args=args)


# ===========================================================================
# Function conversion tests
# ===========================================================================

class TestFunctionConversion:
    def test_additem(self, converter):
        result = emit_function(converter, 'player', 'AddItem', 'Gold001 100', 'ObjectReference')
        assert 'Game.GetPlayer()' in result
        assert 'AddItem' in result
        assert 'Gold001' in result

    def test_enable(self, converter):
        result = emit_function(converter, 'myRef', 'Enable', '', 'ObjectReference')
        assert 'myRef.Enable()' in result

    def test_disable(self, converter):
        result = emit_function(converter, None, 'Disable', '', 'ObjectReference')
        assert 'Disable()' in result

    def test_messagebox(self, converter):
        result = emit_function(converter, None, 'MessageBox', '"Hello World"', 'ObjectReference')
        assert 'Debug.MessageBox' in result
        assert 'Hello World' in result

    def test_essential_death_reload_ends_the_game_with_its_message(self, converter):
        """Jauffre's / Martin's OnDeath game over is a real call, not a dropped comment."""
        msg = '"You have failed. Jauffre has been slain. All hope is now lost."'
        result = emit_function(converter, None, 'EssentialDeathReload', msg, 'Actor')
        assert result.strip() == f'TES4Polyfill.EssentialDeathReload({msg})'

    def test_getpos_x(self, converter):
        result = emit_function(converter, 'myRef', 'GetPos', 'X', 'ObjectReference')
        assert 'GetPositionX' in result

    def test_getpos_z(self, converter):
        result = emit_function(converter, 'myRef', 'GetPos', 'Z', 'ObjectReference')
        assert 'GetPositionZ' in result

    def test_setpos(self, converter):
        result = emit_function(converter, 'myRef', 'SetPos', 'X 100', 'ObjectReference')
        assert 'SetPosition' in result
        assert '100' in result

    def test_getangle(self, converter):
        result = emit_function(converter, 'myRef', 'GetAngle', 'Z', 'ObjectReference')
        assert 'GetAngleZ' in result

    def test_setstage(self, converter_with_quests):
        """A scriptless quest's SetStage re-checks alias packages via the Polyfill."""
        result = emit_function(converter_with_quests, None, 'SetStage', 'MQ01 20', 'Quest')
        assert result == 'TES4Polyfill.SetStage(MQ01, 20)'

    def test_getstage(self, converter_with_quests):
        result = emit_function(converter_with_quests, None, 'GetStage', 'MQ01', 'Quest')
        assert 'MQ01.GetStage()' in result

    def test_startquest(self, converter):
        result = emit_function(converter, None, 'StartQuest', 'MyQuest', 'ObjectReference')
        assert 'MyQuest.Start()' in result

    def test_getrandompercent(self, converter):
        result = emit_function(converter, None, 'GetRandomPercent', '', 'ObjectReference')
        assert 'Utility.RandomInt(0, 99)' in result

    def test_kill(self, converter):
        result = emit_function(converter, 'myActor', 'Kill', '', 'Actor')
        assert 'myActor.Kill()' in result

    def test_getdead(self, converter):
        result = emit_function(converter, 'myActor', 'GetDead', '', 'Actor')
        assert 'IsDead' in result

    def test_actor_value_function(self, converter):
        result = emit_function(converter, None, 'GetActorValue', 'Armorer', 'Actor')
        assert 'GetActorValue' in result
        assert 'Smithing' in result

    def test_actor_value_alchemy(self, converter):
        result = emit_function(converter, None, 'ModActorValue', 'Alchemy 5', 'Actor')
        assert 'ModActorValue' in result
        assert 'Alchemy' in result

    def test_unknown_function_generates_todo(self, converter):
        """An unknown call is an inert 0 plus a line note, never a mid-line comment."""
        result = emit_function(converter, None, 'SomeObscureFunc', 'arg1', 'ObjectReference')
        assert result == '0'
        assert any('TODO: SomeObscureFunc' in c for c in converter._line_comments)

    def test_isactionref(self, converter):
        converter._current_event = 'Event OnActivate(ObjectReference akActionRef)'
        result = emit_function(converter, None, 'IsActionRef', 'player', 'ObjectReference')
        assert 'akActionRef' in result
        assert 'Game.GetPlayer()' in result

    def test_getactionref(self, converter):
        converter._current_event = 'Event OnActivate(ObjectReference akActionRef)'
        result = emit_function(converter, None, 'GetActionRef', '', 'ObjectReference')
        assert result == 'akActionRef'

    def test_getself(self, converter):
        result = emit_function(converter, None, 'GetSelf', '', 'ObjectReference')
        assert result == 'Self'


# ===========================================================================
# Actor value mapping tests
# ===========================================================================

class TestActorValueMap:
    def test_blade_to_onehanded(self):
        assert ACTOR_VALUE_MAP['blade'] == 'OneHanded'

    def test_marksman_to_marksman(self):
        assert ACTOR_VALUE_MAP['marksman'] == 'Marksman'

    def test_security_to_lockpicking(self):
        assert ACTOR_VALUE_MAP['security'] == 'Lockpicking'

    def test_fatigue_to_stamina(self):
        assert ACTOR_VALUE_MAP['fatigue'] == 'Stamina'

    def test_mysticism_to_alteration(self):
        """Mysticism reads Alteration, the school its converted spells train."""
        assert ACTOR_VALUE_MAP['mysticism'] == 'Alteration'

    def test_resistfire(self):
        assert ACTOR_VALUE_MAP['resistfire'] == 'FireResist'

    def test_attributes_have_no_mapping(self):
        """Skyrim has no attributes -- none may alias onto a live actor value.

        They used to (strength->UnarmedDamage, endurance->HealRate,
        agility/speed->SpeedMult), which broke every Morroblivion guild: the
        Fighters Guild gates each rank on `Player.GetAV Strength >= 30 &&
        Player.GetAV Endurance >= 30` and UnarmedDamage sits near 0, so no
        character could qualify at any level.
        """
        for attr in TES4_ATTRIBUTES:
            assert attr not in ACTOR_VALUE_MAP

    def test_player_attribute_reads_its_global(self, converter):
        """The player's attribute is the global MorrowindRuntime keeps current."""
        result = conv_expr(converter,
            'Player.GetAV Strength >= 30 && Player.GetAV Endurance >= 30',
            'Quest')
        assert result == ('TES4_Attributes.Read(TES4PlayerStrength) >= 30 && '
                          'TES4_Attributes.Read(TES4PlayerEndurance) >= 30')

    def test_player_attribute_writes_its_global(self, converter):
        """SetAV writes the global and ModAV adds to it; the runtime moves the attribute."""
        assert conv_line(converter, 'Player.SetAV Strength 50', 'Quest').strip() == \
            'TES4_Attributes.Write(TES4PlayerStrength, 50)'
        assert conv_line(converter, 'player.modav Luck 1', 'Quest').strip() == \
            'TES4_Attributes.Modify(TES4PlayerLuck, 1)'

    def test_npc_attribute_reads_its_stat_faction(self, converter):
        """Another actor's attribute is its stat faction rank; the player global rides along."""
        assert conv_expr(converter, 'OtherRef.GetAV Strength >= 30', 'Quest') == (
            'TES4_Attributes.ReadActor(OtherRef, TES4AttributeStrength, TES4PlayerStrength) >= 30')
        assert conv_line(converter, 'OtherRef.ModAV Luck 2', 'Quest').strip() == (
            'TES4_Attributes.ModifyActor(OtherRef, TES4AttributeLuck, TES4PlayerLuck, 2)')

    def test_npc_kept_skill_reads_its_stat_faction(self, converter):
        """An NPC's Athletics is its rank; the player's still reads the Skyrim stand-in."""
        assert conv_line(converter, 'OtherRef.SetAV Athletics 40', 'Quest').strip() == (
            'TES4_Attributes.WriteSkill(OtherRef, TES4SkillAthletics, "Stamina", 40)')
        assert conv_expr(converter, 'player.GetAV Athletics > 5', 'Quest') == (
            'Game.GetPlayer().GetActorValue("Stamina") > 5')

    def test_skill_read_still_maps(self, converter):
        """Skills survive the attribute no-op -- only attributes are stubbed."""
        result = conv_expr(converter, 'Player.GetAV Armorer >= 10',
                                               'Quest')
        assert result == 'Game.GetPlayer().GetActorValue("Smithing") >= 10'


class TestFalloutActorValueNames:
    """FO3/FNV actor-value names read as the conditions map them, stub, or go inert.

    See: docs/commentary/script_convert.md#fallout-actor-value-names
    """

    @pytest.mark.parametrize('name, skyrim', [
        ('Repair', 'Smithing'), ('Speech', 'Speechcraft'), ('Barter', 'Speechcraft'),
        ('Lockpick', 'Lockpicking'), ('Unarmed', 'OneHanded')])
    def test_renamed_skill_reads_skyrim_name(self, converter, name, skyrim):
        """Each renamed skill reads the Skyrim value its condition reads."""
        result = conv_expr(converter, f'player.getav {name} >= 50', 'Quest')
        assert result == f'Game.GetPlayer().GetActorValue("{skyrim}") >= 50'

    def test_melee_weapons_reads_the_higher_half(self, converter):
        """Melee Weapons covered both hands, like Blade and Blunt."""
        result = conv_expr(converter, 'player.getav MeleeWeapons >= 50', 'Quest')
        assert 'HigherActorValue(Game.GetPlayer(), "OneHanded", "TwoHanded")' in result

    def test_renamed_skill_write(self, converter):
        """A write renames the argument too."""
        assert 'ModActorValue("Speechcraft", 5)' in conv_line(converter, 'player.modav Speech 5', 'Quest')

    @pytest.mark.parametrize('name, attribute', [('Charisma', 'Personality'), ('Perception', 'Agility'),
                                                 ('Strength', 'Strength')])
    def test_special_reads_its_attribute_tenth(self, converter, monkeypatch, name, attribute):
        """A Fallout SPECIAL read is its attribute on the 1-10 scale.

        See: docs/plans/character_sheet.md#special
        """
        monkeypatch.setattr(ScriptConverter, 'fallout_source', True)
        assert conv_expr(converter, f'player.getav {name} >= 6', 'Quest') == (
            f'Math.Floor(TES4_Attributes.Read(TES4Player{attribute}) / 10.0) >= 6')

    def test_special_write_is_ten_attribute_points(self, converter, monkeypatch):
        """A Fallout SPECIAL write moves its attribute ten points per point."""
        monkeypatch.setattr(ScriptConverter, 'fallout_source', True)
        assert conv_line(converter, 'player.modav Charisma 1', 'Quest').strip() == (
            'TES4_Attributes.Modify(TES4PlayerPersonality, (1) * 10)')

    def test_special_outside_fallout_is_stubbed_open(self, converter):
        """Another game's script naming Charisma reads the stub, as before."""
        assert conv_expr(converter, 'player.getav Charisma >= 6', 'Quest') == '100.0 >= 6'

    @pytest.mark.parametrize('line', ['SetSPECIALPoints 40', 'ShowLoveTesterMenuParams 40', 'ssbmp 40'])
    def test_special_screen_asks_for_the_attribute_screen(self, converter, monkeypatch, line):
        """Fallout's SPECIAL screen asks MorrowindRuntime for the attribute screen."""
        monkeypatch.setattr(ScriptConverter, 'fallout_source', True)
        assert conv_line(converter, line, 'Quest').strip() == (
            'TES4_Chargen.AskAttributes(TES4ChargenRequest)')

    @pytest.mark.parametrize('line, kind', [('SetTagSkills 3 1', 1), ('ShowTraitMenu', 2)])
    def test_tag_skills_and_traits_ask_for_the_shared_menus(self, converter, monkeypatch, line, kind):
        """Tag skills ask for the class and traits for the birthsign, as every other game's opening does."""
        monkeypatch.setattr(ScriptConverter, 'fallout_source', True)
        assert conv_line(converter, line, 'Quest').strip() == f'TES4_Chargen.AskOnce(TES4ChargenRequest, {kind})'

    def test_race_menu_asks_for_the_sign_only_without_a_trait_menu(self, converter, monkeypatch):
        """Fallout 3, which has no trait menu, asks for the birthsign after its race menu; other games do not."""
        assert conv_line(converter, 'ShowRaceMenu', 'Quest').strip() == 'Game.ShowRaceMenu()'
        plain = {'SCPT': [{'SCTX': 'SetTagSkills 3'}], 'QUST': [{'Stage[0].Log[0].ResultScript': 'ShowRaceMenu'}]}
        assert sign_after_race({**plain, 'INFO': [{'ResultScriptEnd': 'ShowTraitMenu'}]}) == {}
        monkeypatch.setattr(converter, 'chargen_menus', sign_after_race(plain))
        assert conv_lines(converter, 'ShowRaceMenu', 'Quest') == (
            'Game.ShowRaceMenu()\nTES4_Chargen.AskOnce(TES4ChargenRequest, 2)')

    def test_unmapped_read_is_inert(self, converter):
        """Dehydration is no Skyrim actor value: the comparison folds, even against a negative."""
        assert conv_expr(converter, 'player.getav Dehydration >= -250', 'Quest') == 'false'

    def test_unmapped_write_is_dropped(self, converter):
        """A write to a value Skyrim lacks becomes a comment."""
        result = conv_line(converter, 'player.modav Dehydration 10', 'Quest')
        assert result.lstrip().startswith(';') and 'ModActorValue' not in result

    @pytest.mark.parametrize('name, skill', [
        ('Science', 'Science'), ('Explosives', 'Explosives'), ('Guns', 'Guns'), ('SmallGuns', 'Guns'),
        ('BigGuns', 'Guns'), ('EnergyWeapons', 'EnergyWeapons'), ('Medicine', 'Medicine')])
    def test_custom_skill_reads_its_stat_faction(self, converter, name, skill):
        """Science, Explosives and the gun skills are every actor's stat faction rank, the player's too.

        See: docs/commentary/tes_runtime_custom_skills.md#design
        """
        assert conv_expr(converter, f'player.getav {name} >= 50', 'Quest') == (
            f'TES4_Attributes.ReadCustomSkill(Game.GetPlayer(), TES4Skill{skill}) >= 50')

    def test_custom_skill_write(self, converter):
        """A write moves the rank, which MorrowindRuntime takes as the player's new level."""
        assert conv_line(converter, 'player.modav Science 10', 'Quest').strip() == (
            'TES4_Attributes.ModifyCustomSkill(Game.GetPlayer(), TES4SkillScience, 10)')
        assert conv_line(converter, 'OtherRef.SetAV Guns 40', 'Quest').strip() == (
            'TES4_Attributes.WriteCustomSkill(OtherRef, TES4SkillGuns, 40)')

    def test_rename_applies_to_the_actor_value_argument_only(self, converter):
        """`lockpick` is also Fallout's bobby-pin item, which must keep its name."""
        assert 'Lockpicking' not in conv_expr(converter, 'player.GetItemCount lockpick < 1', 'Quest')


def test_negative_comparand_folds_an_inert_read(converter):
    """`-250` is unary minus over a literal, and still a number.

    See: docs/commentary/script_convert.md#negative-comparand
    """
    assert conv_expr(converter, 'GetPCMiscStat 99 >= -250', 'Quest') == 'false'


# ===========================================================================
# Standalone script conversion tests
# ===========================================================================

class TestConvertStandalone:
    def test_simple_script(self, converter):
        source = """ScriptName TestScript

short myVar

Begin OnActivate
  set myVar to 1
  MessageBox "Activated!"
End
"""
        result = converter.convert_standalone('TestScript', source, 'ObjectReference', 'TestScript')
        assert 'ScriptName TES4_TestScript extends ObjectReference' in result
        assert 'Int Property myVar Auto' in result
        assert 'Event OnActivate(ObjectReference akActionRef)' in result
        assert 'myVar = 1' in result
        assert 'Debug.MessageBox' in result
        assert 'EndEvent' in result

    def test_gamemode_to_onupdate(self, converter):
        """An object GameMode poll starts on OnCellAttach, re-arms first
        through SafeGameModeGate (never a bare Is3DLoaded(), which throws on a
        held item), and never unregisters on detach.

        See: docs/commentary/script_convert.md#poll-lifecycle
        """
        source = """ScriptName UpdateScript

Begin GameMode
  set x to 1
End
"""
        result = converter.convert_standalone('UpdateScript', source, 'ObjectReference', 'UpdateScript')
        assert 'Event OnUpdate()' in result
        assert 'RegisterForSingleUpdate' in result
        assert 'Event OnCellAttach()' in result
        moved_in = result.split('Event OnAttachedToCell()', 1)[1].split('EndEvent', 1)[0]
        assert 'RegisterForSingleUpdate' in moved_in
        assert 'If (TES4Polyfill.SafeGameModeGate(Self)' in result
        assert 'If (Is3DLoaded())' not in result
        assert 'UnregisterForUpdate()' not in result
        body = result.split('Event OnUpdate()', 1)[1].split('EndEvent', 1)[0]
        assert body.index('RegisterForSingleUpdate') < body.index('x = 1')

    def test_gamemode_loop_starts_when_already_loaded(self, converter):
        """OnCellAttach alone is not enough to start a GameMode poll.

        OnCellAttach only fires when a cell BECOMES attached.  A persistent actor
        standing in an already-attached cell when the script is first bound (new
        game, or the player is simply already there) never receives it, so the
        loop would never start and a GameMode-set variable stays 0 forever —
        which is what left Arielle (MG04Restore) standing still: her travel
        package waits on `startconv == 1`, and only her GameMode body sets it.

        The OnInit start MUST stay GATED.  An UNCONDITIONAL OnInit register is
        what once made every scripted object in the game tick at load and
        flooded the engine — that must not come back.
        """
        source = """ScriptName UpdateScript

Begin GameMode
  set x to 1
End
"""
        result = converter.convert_standalone('UpdateScript', source,
                                              'ObjectReference', 'UpdateScript')
        assert 'Event OnInit()' in result, \
            'a GameMode poll must also start for an already-loaded reference'
        init = result.split('Event OnInit()', 1)[1].split('EndEvent', 1)[0]
        assert 'If (TES4Polyfill.SafeGameModeGate(Self)' in init, \
            'OnInit registration must stay gated (anti-storm)'
        assert 'RegisterForSingleUpdate' in init

    def test_gamemode_gate_is_cell_scoped_not_3d_scoped(self, converter):
        """The poll gate must survive a reference having no 3D.

        Oblivion's GameMode is cell-scoped: an attached cell ticks its refs
        whether or not they are visible.  Two idioms depend on it, and a
        3D-only gate deadlocks both:

        * self-ENABLE — an initially-disabled placement whose own GameMode body
          calls Enable().  No 3D while disabled, so the poll never starts and
          the Enable() that would grant 3D never runs (~200 Nehrim refs,
          Celebro the intro companion among them).
        * self-DISABLE — Nehrim MQ00LichtScript Disable()s itself in state 0,
          then five seconds later runs the plugin's only `SetStage MQ00 2`,
          whose result script holds the only EnablePlayerControls.  Under a 3D
          gate the quest pins at stage 1 and the player never regains control.

        The gate keeps the container guard (GetParentCell() first, so
        Is3DLoaded() is never called on a held item), so this asserts the
        polyfill call is emitted, not a bare Is3DLoaded().
        """
        source = """ScriptName EnableScript

Begin GameMode
  if ( GetStage MQ00 == 5 )
    enable
  endif
End
"""
        result = converter.convert_standalone('EnableScript', source,
                                              'ObjectReference', 'EnableScript')
        init = result.split('Event OnInit()', 1)[1].split('EndEvent', 1)[0]
        assert 'If (TES4Polyfill.SafeGameModeGate(Self)' in init
        assert 'Is3DLoaded()' not in result, \
            'the gate must go through the polyfill, never a bare 3D test'

        polyfill = (Path(__file__).resolve().parents[1] / 'script_convert' /
                    'static_scripts' / 'TES4Polyfill.psc').read_text(
                        encoding='utf-8', errors='replace')
        body = polyfill.split('Bool Function SafeGameModeGate', 1)[1] \
                       .split('EndFunction', 1)[0]
        assert 'Is3DLoaded() && WithPlayer(' in body, 'the street keeps its 3D while the player is indoors'
        assert 'IsAttached()' in body, \
            'SafeGameModeGate fell back to a 3D-only test — see the ' \
            'self-disable deadlock (Nehrim MQ00, controls never re-enabled)'

    def test_carried_item_poll_follows_its_holder(self, converter):
        """A GameMode item keeps polling while carried: OnContainerChanged
        records the holder and the gate also accepts a loaded holder.

        See: docs/commentary/script_convert.md#carried-items-and-read-books
        """
        source = """ScriptName ItemScript
Begin GameMode
  set x to 1
End
"""
        result = converter.convert_standalone('ItemScript', source,
                                              'ObjectReference', 'ItemScript')
        changed = result.split('Event OnContainerChanged(', 1)[1].split(
            'EndEvent', 1)[0]
        assert 'TES4_Holder = akNewContainer' in changed
        assert 'RegisterForSingleUpdate' in changed
        assert ('TES4Polyfill.SafeGameModeGate(Self) || '
                'TES4Polyfill.SafeGameModeGate(TES4_Holder)') in result

    def test_carried_menumode_runs_from_the_equip_event(self, converter):
        """A carried item's bare MenuMode runs in-event while a menu is open.

        See: docs/commentary/script_convert.md#carried-menumode-runs-in-event
        """
        source = """ScriptName DiaryScript
short step
Begin OnEquip player
  set step to 1
End
Begin MenuMode
  if step != 1
    return
  endif
  set step to 2
End
"""
        result = converter.convert_standalone('DiaryScript', source,
                                              'ObjectReference', 'DiaryScript')
        equipped = result.split('Event OnEquipped(', 1)[1].split('EndEvent', 1)[0]
        assert equipped.rstrip().endswith('TES4_MenuPasses()')
        update = result.split('Event OnUpdate()', 1)[1].split('EndEvent', 1)[0]
        assert 'TES4_PollPass()' in update
        passes = result.split('Function TES4_PollPass()', 1)[1].split('EndFunction', 1)[0]
        assert 'RegisterForSingleUpdate' not in passes
        loop = result.split('Function TES4_MenuPasses()', 1)[1].split('EndFunction', 1)[0]
        assert 'Utility.WaitMenuMode(' in loop
        assert 'RegisterForSingleUpdate' not in loop
        assert 'TES4_LastPass' not in result and 'TES4_CarriedPasses' not in result

    def test_carried_gamemode_runs_from_the_holder_events(self, converter):
        """An inventory item's GameMode runs from a Wait loop its holder events start (SE03's Focus Crystal).

        See: docs/commentary/script_convert.md#carried-gamemode-runs-in-event
        """
        converter.sc.on_item = True
        source = "ScriptName CrystalScript\nBegin OnAdd Player\n  set x to 1\nEnd\nBegin GameMode\n  set x to 2\nEnd\n"
        result = converter.convert_standalone('CrystalScript', source, 'ObjectReference', 'CrystalScript')
        changed = result.split('Event OnContainerChanged(', 1)[1].split('EndEvent', 1)[0]
        assert changed.rstrip().endswith('TES4_CarriedPasses()')
        update = result.split('Event OnUpdate()', 1)[1].split('EndEvent', 1)[0]
        assert update.index('TES4_PollPass()') < update.index('TES4_LastPass = Utility.GetCurrentRealTime()')
        loop = result.split('Function TES4_CarriedPasses()', 1)[1].split('EndFunction', 1)[0]
        assert 'Utility.Wait(' in loop and 'RegisterForSingleUpdate' not in loop
        assert 'TES4_LastPass > 2 *' in loop and 'SafeGameModeGate(TES4_Holder)' in loop
        assert 'TES4_Holder == Game.GetPlayer()' in loop.split('\n')[3]

    def test_plain_poll_keeps_its_body_in_onupdate(self, converter):
        """A GameMode-only item has no menu loop and no pass function."""
        source = "ScriptName ItemScript\nBegin GameMode\n  set x to 1\nEnd\n"
        result = converter.convert_standalone('ItemScript', source,
                                              'ObjectReference', 'ItemScript')
        assert 'TES4_PollPass' not in result
        assert 'TES4_MenuPasses' not in result

    def test_message_drops_a_repeat_still_on_screen(self, converter):
        """A script's Message goes through TES4_Notify; a fragment's stays Debug.Notification.

        See: docs/commentary/script_convert.md#message-rewrites-one-line
        """
        source = 'ScriptName NagScript\nBegin GameMode\n  Message "Level up!"\nEnd\n'
        result = converter.convert_standalone('NagScript', source,
                                              'ObjectReference', 'NagScript')
        assert 'TES4_Notify("Level up!")' in result
        helper = result.split('Function TES4_Notify(String asText)', 1)[1]
        assert 'TES4_since >= 3.33' in helper
        assert 'TES4_since < 0.0' in helper
        fragment = '\n'.join(converter.convert_fragment('Message "Done"', 'Quest'))
        assert 'Debug.Notification("Done")' in fragment

    def test_stray_elseif_at_block_top_starts_a_new_chain(self, converter):
        """An `elseif` after its chain closed tests its own condition, as Oblivion did.

        See: docs/commentary/script_convert.md#stray-elseif-starts-a-chain
        """
        source = """ScriptName StepScript
short step
Begin GameMode
  if step == 1
    set step to 2
  endif
  endif
  elseif step == -10
    set step to 10
  elseif step == -20
    set step to 20
  endif
End
"""
        result = converter.convert_standalone('StepScript', source,
                                              'ObjectReference', 'StepScript')
        chain = result.split('If step == -10', 1)[1]
        assert chain.index('step = 10') < chain.index('ElseIf step == -20')
        assert 'elseif  ;unmatched closer' not in result

    def test_button_box_passes_its_format_values(self, converter):
        """A button MessageBox hands its format values to Show() as Floats.

        See: docs/commentary/script_convert.md#messagebox-values-fill-show
        """
        source = ('ScriptName DiaryScript\nshort ep\n\nBegin GameMode\n'
                  '  MessageBox "EP: %5.0f / %3.0f", ep, 7, "Level up", "Close"\nEnd\n')
        converter.message_menus = build_message_plan(
            [{'EditorID': 'DiaryScript', 'SCTX': source}])
        out = converter.convert_standalone('DiaryScript', source, 'ObjectReference',
                                           'DiaryScript')
        assert ('TES4_ShowMsg(TES4Msg_DiaryScript_01, (ep) as Float, (7) as Float)'
                in out)
        assert 'Int TES4_shown = TES4_akMsg.Show(afArg1, afArg2, afArg3' in out

    def test_a_second_box_request_leaves_the_open_box_alone(self, converter):
        """While this script's box is up, TES4_ShowMsg shows nothing and keeps the pressed state.

        See: docs/commentary/script_convert.md#one-box-at-a-time
        """
        source = ('ScriptName QuizScript\nshort stage\n\nBegin GameMode\n'
                  '  if stage == 1\n    MessageBox "Pick", "A", "B"\n  endif\nEnd\n')
        converter.message_menus = build_message_plan(
            [{'EditorID': 'QuizScript', 'SCTX': source}])
        out = converter.convert_standalone('QuizScript', source, 'Quest', 'QuizScript')
        helper = out.split('Int Function TES4_ShowMsg(', 1)[1].split('EndFunction', 1)[0]
        assert helper.index('If TES4_MsgOpen\n    Return TES4_MsgButton') < helper.index(
            'TES4_MsgButton = -1')
        assert helper.index('TES4_MsgOpen = True') < helper.index('.Show(') < helper.index(
            'TES4_MsgOpen = False')

    def test_messageboxex_pipe_buttons_are_a_button_box(self, converter):
        """MessageBoxEX's `text|button` box is a MESG numbered after the MessageBox sites.

        See: docs/commentary/script_convert.md#messageboxex-buttons
        """
        source = ('ScriptName QuizScript\nshort b\nstring_var q\nstring_var a\n\nBegin GameMode\n'
                  '  MessageBoxEX "Take the quiz?|Take Quiz|Skip Quiz"\n'
                  '  MessageBoxEX "%z|Yes|No", q\n'
                  '  set q to sv_Construct "Pick one."\n'
                  '  set a to sv_Construct "The sword"\n'
                  '  MessageBoxEX "%z%r|%z|None", q, a\n'
                  '  MessageBox "Rest?", "Yes", "No"\n'
                  '  set b to GetButtonPressed\nEnd\n')
        plan = build_message_plan([{'EditorID': 'QuizScript', 'SCTX': source}])
        assert plan['quizscript'] == [('TES4Msg_QuizScript_01', 'Rest?', ['Yes', 'No']),
                                      ('TES4Msg_QuizScript_02', 'Take the quiz?',
                                       ['Take Quiz', 'Skip Quiz']),
                                      ('TES4Msg_QuizScript_03', 'Pick one.\n',
                                       ['The sword', 'None'])]
        converter.message_menus = plan
        out = converter.convert_standalone('QuizScript', source, 'ObjectReference', 'QuizScript')
        for n in ('01', '02', '03'):
            assert f'TES4_ShowMsg(TES4Msg_QuizScript_{n})' in out
        assert out.count('TES4_ShowMsg(TES4Msg_') == 3
        assert 'b = TES4_TakeMsgButton()' in out

    def test_book_read_while_carried_runs_the_read_hook(self, converter):
        """A book's opening OnActivate also runs from OnRead for a carried
        read: the opening Activate is dropped, a flag skips the read the
        world activation raised, and the poll runs once after the menu.

        See: docs/commentary/script_convert.md#carried-items-and-read-books
        """
        source = """ScriptName NoteScript
short lesen
Begin OnActivate
if ( lesen == 0 )
  Activate
  set lesen to 1
endif
End
Begin GameMode
if ( lesen == 1 )
  set lesen to 2
endif
End
"""
        converter.sc.on_book = True
        result = converter.convert_standalone('NoteScript', source,
                                              'ObjectReference', 'NoteScript')
        activate = result.split('Event OnActivate(', 1)[1].split(
            'EndEvent', 1)[0]
        read = result.split('Event OnRead()', 1)[1].split('EndEvent', 1)[0]
        assert 'TES4_ReadByActivate = akActionRef == Game.GetPlayer()' in activate
        assert 'lesen = 1' in read
        assert 'Activate(' not in read
        assert read.index('Utility.Wait(0.001)') < read.index('OnUpdate()')

    def test_bare_activate_waits_for_a_last_activator(self, converter):
        """A GameMode bare Activate goes to the last activator only once there is one (Protectron pods).

        See: docs/commentary/script_convert.md#last-activator
        """
        source = """ScriptName PodScript
Begin OnActivate
  Activate
End
Begin GameMode
  Activate
End
"""
        result = converter.convert_standalone('PodScript', source, 'ObjectReference', 'PodScript')
        poll = result.split('Event OnUpdate()', 1)[1]
        assert 'If TES4_LastActivator\n' in poll
        assert poll.index('If TES4_LastActivator') < poll.index('Activate(TES4_LastActivator')

    def test_non_book_gets_no_read_hook(self, converter):
        """Only scripts on BOOK records turn OnActivate into a read hook."""
        source = """ScriptName LeverScript
Begin OnActivate
  Activate
End
"""
        result = converter.convert_standalone('LeverScript', source,
                                              'ObjectReference', 'LeverScript')
        assert 'Event OnRead()' not in result

    def test_gamemode_oninit_not_duplicated(self, converter):
        """A script with its own OnInit must not get a second one."""
        source = """ScriptName UpdateScript

Begin OnInit
  set x to 2
End

Begin GameMode
  set x to 1
End
"""
        result = converter.convert_standalone('UpdateScript', source,
                                              'ObjectReference', 'UpdateScript')
        assert result.count('Event OnInit()') == 1

    def test_gamemode_quest_still_uses_oninit(self, converter):
        # Quest scripts run globally, so their loop DOES self-start from OnInit.
        source = """ScriptName QUpdateScript

Begin GameMode
  set x to 1
End
"""
        result = converter.convert_standalone('QUpdateScript', source, 'Quest', 'QUpdateScript')
        assert 'Event OnInit()' in result
        assert 'Event OnCellAttach()' not in result

    def test_extends_quest(self, converter):
        source = """ScriptName QuestScript

Begin GameMode
End
"""
        result = converter.convert_standalone('QuestScript', source, 'Quest', 'QuestScript')
        assert 'extends Quest' in result

    def test_multiple_blocks(self, converter):
        source = """ScriptName MultiBlock

Begin OnActivate
  Enable
End

Begin OnDeath
  Disable
End
"""
        result = converter.convert_standalone('MultiBlock', source, 'Actor', 'MultiBlock')
        assert 'OnActivate' in result
        assert 'OnDeath' in result
        assert 'Enable()' in result
        assert 'Disable()' in result

    def test_float_variable(self, converter):
        source = """ScriptName FloatTest

float timer

Begin GameMode
End
"""
        result = converter.convert_standalone('FloatTest', source, 'ObjectReference', 'FloatTest')
        assert 'Float Property timer = 0.0 Auto' in result

    def test_variable_shadowing_a_tes4_command(self, converter):
        """A local whose name collides with a TES4 command must stay a variable.

        DiveRockScript declares `short message`; `if message == 0` was compiled as
        the TES4 `Message` COMMAND (`If Debug.Notification("") == 0`), which does
        not type-check. The declaration renamed it to myMessage (Message is a
        Papyrus type), but the reference kept the original spelling — so the
        original spelling must be recognised as a local too.
        """
        source = """ScriptName DiveRockScript

short message

Begin GameMode
  if message == 0
    set message to 1
  endif
End
"""
        result = converter.convert_standalone(
            'DiveRockScript', source, 'ObjectReference', 'DiveRockScript')
        assert 'Int Property myMessage Auto' in result
        assert 'If myMessage == 0' in result
        assert 'myMessage = 1' in result
        assert 'Debug.Notification' not in result

    def test_menumode_body_is_not_run_in_onupdate(self, converter_with_quests):
        """`begin MenuMode <id>` has no Skyrim equivalent and must NOT execute.

        These bodies used to be merged, unguarded, into the GameMode OnUpdate
        loop — so MQ01Script's MenuMode 1014/1030 blocks ran `setstage MQ01 70/84`
        on the first tick of a new game, blowing the tutorial quest through its
        whole stage machine and into stage 100's `stopquest MQ01`. The body
        survives only as a comment, so it can be hand-ported.
        """
        source = """ScriptName MQ01Script

short tutorialOff

Begin GameMode
  set tutorialOff to 0
End

Begin MenuMode 1014
  setstage MQ01 70
End
"""
        result = converter_with_quests.convert_standalone(
            'MQ01Script', source, 'Quest', 'MQ01Script')
        lines = result.split('\n')
        onupdate = lines[lines.index('Event OnUpdate()'):]
        onupdate = onupdate[:onupdate.index('EndEvent')]
        assert not any('SetStage(MQ01, 70)' in ln for ln in onupdate)
        assert any(ln.lstrip().startswith(';') and 'SetStage(MQ01, 70)' in ln
                   for ln in lines)


# ===========================================================================
# Fragment conversion tests
# ===========================================================================

class TestConvertFragment:
    def test_simple_fragment(self, converter):
        source = "set myVar to 1\nmessagebox \"Done\""
        result = converter.convert_fragment(source, 'Quest')
        assert any('myVar = 1' in line for line in result)
        assert any('Debug.MessageBox' in line for line in result)

    def test_fragment_strips_scriptname(self, converter):
        source = "ScriptName foo\nset x to 1"
        result = converter.convert_fragment(source, 'Quest')
        assert not any('ScriptName' in line for line in result)

    def test_fragment_local_variables(self, converter):
        source = "short counter\nset counter to 0"
        result = converter.convert_fragment(source, 'Quest')
        assert any('Int counter' in line for line in result)

    def test_fragment_begin_end_stripped(self, converter):
        source = "Begin GameMode\nset x to 1\nEnd"
        result = converter.convert_fragment(source, 'Quest')
        assert not any('Begin' in line for line in result)
        assert not any(line.strip() == 'End' for line in result)


# ===========================================================================
# VMAD binary tests
# ===========================================================================

class TestVMADBuilders:
    def test_pack_wstring(self):
        result = _pack_wstring('Hello')
        assert result == struct.pack('<H', 5) + b'Hello'

    def test_pack_wstring_empty(self):
        result = _pack_wstring('')
        assert result == struct.pack('<H', 0)

    def test_vmad_quest_fragments_header(self):
        result = build_vmad_quest_fragments('TestQuest', [(10, 0), (20, 0)])
        # Check VMAD header
        version, obj_format = struct.unpack_from('<HH', result, 0)
        assert version == 5
        assert obj_format == 2

    def test_vmad_quest_fragments_script_count(self):
        result = build_vmad_quest_fragments('TestQuest', [(10, 0)])
        # After VMAD header (4 bytes), script count
        script_count = struct.unpack_from('<H', result, 4)[0]
        assert script_count == 1

    def test_vmad_quest_parses_to_exactly_its_length(self):
        """A QUST VMAD must end with the alias-script array count (S16).

        Per xEdit's wbVMADFragmentedQUST the QUST VMAD is
        Version, ObjectFormat, Scripts, ScriptFragmentsQuest, **Aliases** —
        and the engine parses it strictly. Omitting the trailing count runs the
        parser off the end of the buffer and it abandons the record's whole
        script/alias binding: every quest alias fills as NONE and every QF
        script property comes back None (journal objective shows, no marker).
        Vanilla ends with exactly these two bytes — Skyrim.esm's
        DBSideContract03 VMAD parses 643/643 only once they are read.

        So parse the whole thing back and require we consume every byte.
        """
        data = build_vmad_quest_fragments(
            'TestQuest', [(10, 0), (20, 1)],
            property_values={'SomeQuest': 0x01035713})
        off = 0

        def take(fmt):
            nonlocal off
            vals = struct.unpack_from(fmt, data, off)
            off += struct.calcsize(fmt)
            return vals

        def wstring():
            nonlocal off
            (length,) = take('<H')
            s = data[off:off + length].decode('latin1')
            off += length
            return s

        version, obj_format, script_count = take('<hhH')
        assert (version, obj_format) == (5, 2)
        for _ in range(script_count):
            wstring()                       # script name
            take('<B')                      # flags
            (prop_count,) = take('<H')
            for _ in range(prop_count):
                wstring()                   # property name
                prop_type, _status = take('<BB')
                assert prop_type == 1, 'object property'
                take('<HhI')                # unused, aliasId, formid

        frag_version, frag_count = take('<bH')
        assert frag_version == 2
        wstring()                           # fragment file name
        for _ in range(frag_count):
            take('<HhiB')
            wstring()                       # script name
            wstring()                       # fragment name

        (alias_count,) = take('<h')
        assert alias_count == 0

        assert off == len(data), (
            f'QUST VMAD must parse to exactly its length; consumed {off} '
            f'of {len(data)} — a truncated tail silently kills alias filling')

    @staticmethod
    def _strict_parse_qust_vmad(data):
        """Parse a QUST VMAD; returns (scripts, frag_count, frag_file) and
        asserts every byte is consumed."""
        off = 0

        def take(fmt):
            nonlocal off
            vals = struct.unpack_from(fmt, data, off)
            off += struct.calcsize(fmt)
            return vals

        def wstring():
            nonlocal off
            (length,) = take('<H')
            s = data[off:off + length].decode('latin1')
            off += length
            return s

        version, obj_format, script_count = take('<hhH')
        assert (version, obj_format) == (5, 2)
        scripts = []
        for _ in range(script_count):
            sname = wstring()
            take('<B')
            (prop_count,) = take('<H')
            props = {}
            for _ in range(prop_count):
                pname = wstring()
                prop_type, _status = take('<BB')
                assert prop_type == 1
                _un, _alias, fid = take('<HhI')
                props[pname] = fid
            scripts.append((sname, props))
        frag_version, frag_count = take('<bH')
        assert frag_version == 2
        frag_file = wstring()
        for _ in range(frag_count):
            take('<HhiB')
            wstring()
            wstring()
        (alias_count,) = take('<h')
        assert alias_count == 0
        assert off == len(data)
        return scripts, frag_count, frag_file

    def test_vmad_quest_attached_script_with_fragments(self):
        """Attached quest script rides alongside the QF fragment script."""
        data = build_vmad_quest_fragments(
            'TestQuest', [(10, 0)], property_values={'SomeRef': 0x01000800},
            attached_script=('TES4_TestQuestScript', {'OtherRef': 0x01000801}))
        scripts, frag_count, frag_file = self._strict_parse_qust_vmad(data)
        assert [s[0] for s in scripts] == ['TES4_QF_TestQuest',
                                          'TES4_TestQuestScript']
        assert scripts[0][1] == {'SomeRef': 0x01000800}
        assert scripts[1][1] == {'OtherRef': 0x01000801}
        assert frag_count == 1
        assert frag_file == 'TES4_QF_TestQuest'

    def test_vmad_quest_attached_script_no_fragments(self):
        """No fragments: only the attached script, and the fragments section
        carries count=0 with an EMPTY file name (vanilla: MS12PostQuest,
        WIThief01 in Skyrim.esm write exactly this shape)."""
        data = build_vmad_quest_fragments(
            'TestQuest', [], attached_script=('TES4_TestQuestScript', {}))
        scripts, frag_count, frag_file = self._strict_parse_qust_vmad(data)
        assert [s[0] for s in scripts] == ['TES4_TestQuestScript']
        assert frag_count == 0
        assert frag_file == ''

    def test_vmad_info_fragment_header(self):
        result = build_vmad_info_fragment('00012345')
        version, obj_format = struct.unpack_from('<HH', result, 0)
        assert version == 5
        assert obj_format == 2

    def test_vmad_info_fragment_no_persistent_scripts(self):
        result = build_vmad_info_fragment('00012345')
        # After header (4), 1 persistent script (holds properties)
        persistent_count = struct.unpack_from('<H', result, 4)[0]
        assert persistent_count == 1

    def test_vmad_info_script_name(self):
        result = build_vmad_info_fragment('AABBCCDD')
        # Script name should contain the FormID
        assert b'TES4_TIF__AABBCCDD' in result


# ===========================================================================
# Utility tests
# ===========================================================================

class TestUtilities:
    def test_sanitize_name_simple(self):
        assert sanitize_name('TestScript') == 'TestScript'

    def test_sanitize_name_spaces(self):
        assert sanitize_name('Test Script') == 'Test_Script'

    def test_sanitize_name_special(self):
        assert sanitize_name('Test-Script!') == 'Test_Script_'


class TestScroRefTyping:
    """_add_scro_ref must key property_refs on the Papyrus-SAFE name.

    Keying on the raw EditorID created a second entry for any EditorID that gets
    renamed — MS14 is a vanilla Skyrim script name, so it becomes myMS14. The
    generic 'Quest' from the SCRO and the specific 'TES4_MS14Script' promoted by
    _convert_ref then lived under different keys, the downgrade guard never fired,
    and the generic type won the declaration: `Quest Property myMS14` with a body
    calling `myMS14.QuestDone` ("field or property QuestDone not found").
    """

    def _xref(self):
        x = CrossRefGraph()
        x.formid_to_edid['00017606'] = 'MS14'
        x.edid_to_formid['ms14'] = '00017606'
        x.record_type['00017606'] = 'QUST'
        x.quest_edids.add('ms14')
        x.record_scri['00017606'] = '0001B94A'
        x.script_formid_to_edid['0001B94A'] = 'MS14Script'
        x.script_formid_to_type['0001B94A'] = 1
        return x

    def test_scro_does_not_shadow_promoted_quest_script_type(self):
        from script_convert.scro_refs import add_scro_ref
        x = self._xref()
        conv = ScriptConverter(x)
        add_scro_ref(conv, '00017606', x)
        conv.convert_fragment('set MS14.QuestDone to 1', 'Quest')
        refs = conv.get_property_refs()
        # Exactly one entry, under the safe name, with the specific type.
        assert 'MS14' not in refs
        assert refs['myMS14'] == 'TES4_MS14Script'

    def test_scro_preload_after_promotion_does_not_downgrade(self):
        """_preload_stage_scro_refs runs once per stage; a later stage must not
        reset a type an earlier stage's body already promoted."""
        from script_convert.scro_refs import add_scro_ref
        x = self._xref()
        conv = ScriptConverter(x)
        conv.convert_fragment('set MS14.QuestDone to 1', 'Quest')
        add_scro_ref(conv, '00017606', x)
        assert conv.get_property_refs()['myMS14'] == 'TES4_MS14Script'


class TestPlaceAtMeBindsABaseForm:
    """PlaceAtMe's argument is a BASE form, so its property takes a base type.

    The SCRO typed a scripted CREA as its attached Actor script, which a base
    record can never bind: Nehrim's rat-hole spawners read None and spawned
    nothing.
    See: docs/commentary/script_convert.md#property-type-merge
    """

    def _xref(self, rtype, edid, fid):
        """A scripted base record of `rtype` named `edid`."""
        x = CrossRefGraph()
        x.formid_to_edid[fid] = edid
        x.edid_to_formid[edid.lower()] = fid
        x.record_type[fid] = rtype
        x.record_scri[fid] = '001AB00E'
        x.script_formid_to_edid['001AB00E'] = 'NQ00Ratte02Script'
        x.script_formid_to_type['001AB00E'] = 0
        return x

    @pytest.mark.parametrize('rtype, ptype', [('CREA', 'ActorBase'), ('NPC_', 'ActorBase'),
                                              ('ACTI', 'Activator')])
    def test_scripted_base_is_typed_as_a_base(self, rtype, ptype):
        """The spawned form's property is a base type, not its attached script."""
        from script_convert.scro_refs import add_scro_ref
        x = self._xref(rtype, 'NQRatte02', '001AB066')
        conv = ScriptConverter(x)
        add_scro_ref(conv, '001AB066', x)
        out = conv.convert_fragment('PlaceAtMe NQRatte02 1,1,1', 'ObjectReference')
        assert 'Self.PlaceAtMe(NQRatte02, 1)' in '\n'.join(out)
        assert conv.get_property_refs()['NQRatte02'] == ptype


class TestScroTableAsksWhetherAScriptClassBinds:
    """The SCRO table types a scripted record by its script class only where that class binds.

    See: docs/commentary/script_convert.md#script-type-property-binding
    """

    @staticmethod
    def _conv(rtype, placed=0):
        """A converter whose SCRO table named one scripted record of `rtype`, placed `placed` times."""
        from script_convert.scro_refs import add_scro_ref
        x = CrossRefGraph()
        x.formid_to_edid['0001FEF0'] = 'TheThing'
        x.edid_to_formid['thething'] = '0001FEF0'
        x.record_type['0001FEF0'] = rtype
        x.record_scri['0001FEF0'] = '000AAAAA'
        x.script_formid_to_edid['000AAAAA'] = 'TheThingScript'
        x.script_formid_to_type['000AAAAA'] = 1
        for n in range(placed):
            x.record_base['0002AAA%d' % n] = '0001FEF0'
            x.record_type['0002AAA%d' % n] = 'REFR'
        conv = ScriptConverter(x)
        add_scro_ref(conv, '0001FEF0', x)
        return conv

    @pytest.mark.parametrize('rtype, ptype', [
        ('KEYM', 'Key'), ('BOOK', 'Book'), ('ARMO', 'Armor'), ('CLOT', 'Armor'), ('WEAP', 'Weapon'),
        ('INGR', 'Ingredient'), ('MISC', 'MiscObject'), ('ALCH', 'Potion'), ('AMMO', 'Ammo'),
        ('SLGM', 'SoulGem'), ('SGST', 'Scroll'), ('APPA', 'MiscObject')])
    def test_a_scripted_item_keeps_its_item_type(self, rtype, ptype):
        """An inventory base is never declared with its script class."""
        assert self._conv(rtype).get_property_refs()['TheThing'] == ptype

    @pytest.mark.parametrize('placed', [1, 3])
    def test_an_item_placed_in_the_world_is_still_a_base(self, placed):
        """A lone world placement does not turn an item property into that reference."""
        assert self._conv('KEYM', placed).get_property_refs()['TheThing'] == 'Key'

    @pytest.mark.parametrize('rtype', ['NPC_', 'CREA', 'CONT', 'DOOR', 'FLOR', 'FURN', 'STAT'])
    def test_a_reference_type_keeps_the_script_class(self, rtype):
        """Where the record's own type is a reference type the script class binds."""
        assert self._conv(rtype).get_property_refs()['TheThing'] == 'TES4_TheThingScript'

    @pytest.mark.parametrize('sig', ['REFR', 'ACHR', 'ACRE'])
    def test_a_placed_reference_keeps_its_bases_script_class(self, sig):
        """The commonest SCRO entry: a reference whose base carries the script."""
        from script_convert.scro_refs import add_scro_ref
        conv = self._conv('ACTI' if sig == 'REFR' else 'NPC_', placed=2)
        conv.xref.record_type['0002AAA0'] = sig
        conv.xref.formid_to_edid['0002AAA0'] = 'TheThingRef'
        conv.xref.edid_to_formid['thethingref'] = '0002AAA0'
        add_scro_ref(conv, '0002AAA0', conv.xref)
        assert conv.get_property_refs()['TheThingRef'] == 'TES4_TheThingScript'

    @pytest.mark.parametrize('rtype, placed, ptype', [
        ('ACTI', 1, 'TES4_TheThingScript'), ('LIGH', 1, 'TES4_TheThingScript'),
        ('ACTI', 0, 'Activator'), ('ACTI', 2, 'Activator'), ('LIGH', 0, 'Light'), ('LIGH', 2, 'Light')])
    def test_a_world_object_keeps_the_script_class_only_when_placed_once(self, rtype, placed, ptype):
        """The measured exception: one placed reference carries the script instance."""
        assert self._conv(rtype, placed).get_property_refs()['TheThing'] == ptype

    def test_a_later_stage_table_does_not_undo_the_item_type(self):
        """Each quest stage reads its own SCRO list after earlier stages' bodies."""
        from script_convert.scro_refs import add_scro_ref
        conv = self._conv('KEYM')
        conv.convert_fragment('player.AddItem TheThing 1', 'Quest')
        add_scro_ref(conv, '0001FEF0', conv.xref)
        assert conv.get_property_refs()['TheThing'] == 'Key'


# ===========================================================================
# Stale source names recovered from the SCRO table
# ===========================================================================

class TestScroAliasRecovery:
    """Oblivion runs the COMPILED script, so the SCRO table outranks the text.

    Knights.esp's quest-stage result scripts still read
    `player.additem NDArmorCuirass 1` and `player.additem NDLL0WeaponSword 1`,
    names no record in the plugin carries, while the SCROs those same stages
    ship bind NDArmorHeavyCuirass1 and NDLL0WeaponSwordLvl100.  Unrecovered the
    names reach the compiler undefined, which fails the CHECKER and emits no
    .pex for the WHOLE script — every other stage of the quest dies with it.
    """

    def _xref(self):
        x = CrossRefGraph()
        for fid, edid, rtype in (
                ('01002D3F', 'ND02', 'QUST'),
                ('01002D3E', 'ND03', 'QUST'),
                ('01000ECE', 'NDArmorHeavyCuirass1', 'ARMO'),
                ('01000FCA', 'NDLL0WeaponSwordLvl100', 'LVLI'),
        ):
            x.formid_to_edid[fid] = edid
            x.edid_to_formid[edid.lower()] = fid
            x.record_type[fid] = rtype
        return x

    def test_rename_with_an_inserted_word_is_recovered(self):
        """NDArmorCuirass -> NDArmorHeavyCuirass1 is NOT a prefix relation."""
        from script_convert.scro_refs import resolve_scro_aliases
        body = ('; quickstart\nsetstage ND02 0\nsetstage ND02 10\n'
                'setstage ND02 60\nplayer.additem NDArmorCuirass 1\n'
                'setstage ND03 10')
        aliases = resolve_scro_aliases(
            body, ['00000014', '01002D3F', '01000ECE', '01002D3E'], self._xref())
        assert aliases == {'ndarmorcuirass': 'NDArmorHeavyCuirass1'}

    def test_alias_binds_the_property_with_the_records_own_type(self):
        from script_convert.scro_refs import resolve_scro_aliases
        x = self._xref()
        conv = ScriptConverter(x)
        body = 'player.additem NDArmorCuirass 1\nsetstage ND03 10'
        conv.set_scro_aliases(resolve_scro_aliases(
            body, ['00000014', '01000ECE', '01002D3E'], x))
        out = '\n'.join(conv.convert_fragment(body, 'Quest'))
        assert 'NDArmorHeavyCuirass1' in out
        assert 'NDArmorCuirass,' not in out
        assert conv.get_property_refs()['NDArmorHeavyCuirass1'] == 'Armor'

    def test_a_live_editorid_is_never_redirected(self):
        """Every name resolves, so there is nothing to recover."""
        from script_convert.scro_refs import resolve_scro_aliases
        body = 'setstage ND02 10\nsetstage ND03 10'
        assert resolve_scro_aliases(
            body, ['01002D3F', '01002D3E'], self._xref()) == {}

    def test_ambiguity_is_left_alone(self):
        """Two unspelled SCROs cannot be told apart — bind neither."""
        from script_convert.scro_refs import resolve_scro_aliases
        body = 'player.additem NDArmorCuirass 1\nplayer.additem NDMystery 1'
        assert resolve_scro_aliases(
            body, ['00000014', '01000ECE', '01000FCA'], self._xref()) == {}

    def test_an_unnameable_scro_abandons_recovery(self):
        """A master-owned SCRO this export cannot name could be the target."""
        from script_convert.scro_refs import resolve_scro_aliases
        body = 'player.additem NDArmorCuirass 1'
        assert resolve_scro_aliases(
            body, ['00000014', '0001BEEF'], self._xref()) == {}

    def test_a_quoted_editorid_counts_as_spelled(self):
        """Oblivion's parser accepts quotes around any EditorID, and the vanilla
        scripts use them.  Stripping the whole literal made TG03Elven's
        `PlaceAtMe "TG03LlathasasBust"` look like a SCRO the body never spells,
        and that stage's `IsXBox` — an OBSE command with no FUNCTION_MAP entry —
        then looked like the rename it paired with, binding a variable to a
        statue."""
        from script_convert.scro_refs import resolve_scro_aliases
        x = CrossRefGraph()
        for fid, edid, rtype in (
                ('00008032', 'TG03LlathasasBust', 'STAT'),
                ('00034EA2', 'TG03Elven', 'QUST'),
        ):
            x.formid_to_edid[fid] = edid
            x.edid_to_formid[edid.lower()] = fid
            x.record_type[fid] = rtype
        body = ('BustMarker.PlaceAtMe "TG03LlathasasBust" 1,0,0\n'
                'If IsXBox == 1\n  AddAchievement 25\nEndIf\n'
                'StopQuest TG03Elven')
        assert resolve_scro_aliases(
            body, ['00008032', '00034EA2'], x) == {}


# ===========================================================================
# Zero-argument commands read bare
# ===========================================================================

class TestBytecodeAliasRecovery:
    """TamRes.esm's CellarKeyholeBronzeScript, bytes as exported: the text says AADDBronzeKey, the record is now
    CellarBronzeKey, and slot 1 is the local ref `parent` (SCRV), slot 2 the player, slot 3 the key."""

    SCDA = ("1d0000001000080002006d00000000000d100500010072020016001b00040017002058051000002030203d3d2073010020302"
            "03d3d20262615000b0066020006002058131100001c00010013100900020003006e010000001c00020052100a0002007203006e"
            "0100000015000700730100020020311900000011000000")
    BODY = ("scn AADDKeyholeBronzeScript\r\n\r\nshort open\r\nref parent\r\n\r\nbegin onactivate\r\n\r\n"
            "activate player\r\n\r\nif getlocked == 0 && open == 0\r\n\r\nset parent to getparentref\r\n"
            "parent.playgroup forward 1\r\nplayer.removeitem AADDBronzeKey 1\r\nset open to 1\r\n\r\nendif\r\n"
            "\r\nend")

    def _rec(self):
        """The script's exported SCDA and ref list."""
        return {"SCDA": self.SCDA, "SCRV[0]": "1", "SCRO[0]": "00000014", "SCRO[1]": "01005EB9"}

    def _xref(self):
        """The key under its new name, and two ingredients."""
        x = CrossRefGraph()
        for fid, edid, rtype in (('01005EB9', 'CellarBronzeKey', 'KEYM'), ('01001DAC', 'Yeast', 'INGR'),
                                 ('01001671', 'Salt', 'INGR')):
            x.formid_to_edid[fid] = edid
            x.edid_to_formid[edid.lower()] = fid
            x.record_type[fid] = rtype
        return x

    def test_the_slots_put_the_local_variable_first(self):
        """SCRV and SCRO number one list, in record order."""
        from script_convert.scro_refs import compiled_slots
        assert compiled_slots(self._rec())[1] == [None, '00000014', '01005EB9']

    def test_a_stale_name_beside_locals_and_a_non_form_argument_is_recovered(self):
        """Locals, the block type and `playgroup forward` defeat the set difference; removeitem reads slot 3."""
        from script_convert.scro_refs import compiled_slots, resolve_scro_aliases
        assert resolve_scro_aliases(self.BODY, ['00000014', '01005EB9'], self._xref(),
                                    compiled_slots(self._rec())) == {'aaddbronzekey': 'CellarBronzeKey'}

    def test_two_stale_names_on_one_line_pair_in_order(self):
        """TamResBakingScript: the statement reads Yeast then Salt, as the text spells them."""
        from script_convert.scro_refs import bytecode_aliases
        scda = bytes.fromhex('1c00010052100f0002007202006e01000000720300')
        aliases = bytecode_aliases('player.removeitem TamResYeast 1 TamResSalt', (
            scda, ['00000014', '01001DAC', '01001671']), self._xref())
        assert aliases == {'tamresyeast': 'Yeast', 'tamressalt': 'Salt'}

    def test_lines_that_do_not_pair_with_statements_recover_nothing(self):
        """A text edited after its last compile has a different statement count: no line is trusted."""
        from script_convert.scro_refs import compiled_slots, resolve_scro_aliases
        body = self.BODY.replace('set open to 1', 'set open to 1\r\nset open to 2')
        assert resolve_scro_aliases(body, ['00000014', '01005EB9'], self._xref(),
                                    compiled_slots(self._rec())) == {}


class TestBareZeroArgCommands:

    def test_getcurrentweatherpercent_reaches_the_real_handler(self):
        """Takes no arguments, so it is ALWAYS read bare.  Unrouted it survived
        as an undefined identifier; the stubbed spelling returned a constant 0,
        which made every `< 0.1` transition test permanently true."""
        conv = ScriptConverter(CrossRefGraph())
        out = '\n'.join(conv.convert_fragment(
            'if getCurrentWeatherPercent < .1\n  return\nendif', 'Quest'))
        assert 'Weather.GetCurrentWeatherTransition()' in out
        assert 'getCurrentWeatherPercent' not in out

    def test_getweatherpercent_is_no_longer_stubbed_to_zero(self):
        conv = ScriptConverter(CrossRefGraph())
        out = '\n'.join(conv.convert_fragment(
            'if getWeatherPercent < .1\n  return\nendif', 'Quest'))
        assert 'Weather.GetCurrentWeatherTransition()' in out

    def test_isplayerslastriddenhorse_alias_is_neutralised(self):
        """The other authored spelling of GetPlayerHasLastRiddenHorse (0x1153).
        Skyrim tracks no last-ridden horse, so it neutralises to 0 — but it must
        be ROUTED, or the name survives undefined and kills the script."""
        conv = ScriptConverter(CrossRefGraph())
        out = '\n'.join(conv.convert_fragment(
            'if HorseRef.IsPlayersLastRiddenHorse == 0\n  return\nendif',
            'Quest'))
        assert 'IsPlayersLastRiddenHorse ==' not in out
        assert ';NE:' in out


class TestInertOperandInAChain:
    """See docs/commentary/script_convert.md#comparing-an-inert-operand."""

    def test_unknown_equals_zero_never_becomes_true(self):
        """`isActor == 0` must DROP, not convert to the always-true `0 == 0`.

        Nehrim's freeze spells guard on it and returned immediately.
        """
        conv = ScriptConverter(CrossRefGraph())
        out = '\n'.join(conv.convert_fragment(
            'if (Target.isActor == 0) || (Target.getDead == 1)\n'
            '  return\nendif', 'ActiveMagicEffect'))
        assert '0 == 0' not in out
        assert 'IsDead()' in out

    def test_an_or_chain_that_loses_every_term_stays_shut(self):
        """`||` narrows, so nothing surviving means the guard never fires."""
        conv = ScriptConverter(CrossRefGraph())
        out = '\n'.join(conv.convert_fragment(
            'if ( GetCrimeKnown 0 Player NivanRef == 1 ) || '
            '( GetCrimeKnown 1 Player HrolRef == 1 )\n'
            '  set BleakerCrime to 1\nendif', 'ObjectReference'))
        assert 'If True' not in out
        assert 'If False' in out

    def test_a_lone_inert_comparison_still_yields_an_expression(self):
        """Outside a chain the note must stay inert, never comment out the If."""
        conv = ScriptConverter(CrossRefGraph())
        out = '\n'.join(conv.convert_fragment(
            'if HorseRef.IsPlayersLastRiddenHorse == 0\n  return\nendif',
            'Quest'))
        assert not any(ln.strip().startswith('If ;') for ln in out.split('\n'))


# ===========================================================================
# Raw FormIDs in form-argument positions
# ===========================================================================

class TestRawFormIdOperands:

    def test_getisid_quoted_operand_binds_the_base_record(self):
        """`GetIsId "Reman"` names the NPC_ base, quoted or not.  The quoted spelling
        typed a property keyed `"Reman"`, so `Reman` kept the type of the NPC's
        actor script, bound to his placed ref, and never equalled a base object
        (Nehrim MQ05SpellScript: stage 10 never set)."""
        x = CrossRefGraph()
        for fid, edid, rtype in (('001BD522', 'Reman', 'NPC_'), ('001BCBB0', 'RemanRef', 'ACHR'),
                                 ('001BCC00', 'MQ05RemanScript', 'SCPT')):
            x.formid_to_edid[fid] = edid
            x.edid_to_formid[edid.lower()] = fid
            x.record_type[fid] = rtype
        x.record_scri['001BD522'] = '001BCC00'
        x.script_formid_to_edid['001BCC00'] = 'MQ05RemanScript'
        x.record_base['001BCBB0'] = '001BD522'
        conv = ScriptConverter(x)
        conv.convert_fragment('if ( GetIsId "Reman" == 1 )\n  return\nendif', 'ActiveMagicEffect')
        assert {k: v for k, v in conv.sc.property_refs.items() if 'eman' in k} == {'Reman': 'ActorBase'}

    def test_getisid_resolves_a_short_raw_formid(self):
        """`GetIsID 7` names the Player NPC_ at 0x00000007.  A number in a FORM
        slot is never a literal, so the 6-digit floor the bare-identifier path
        uses must not apply — left a literal, the comparison became
        `Form == Int` and the checker rejected the whole script."""
        x = CrossRefGraph()
        x.formid_to_edid['00000007'] = 'Player'
        x.edid_to_formid['player'] = '00000007'
        x.record_type['00000007'] = 'NPC_'
        conv = ScriptConverter(x)
        out = '\n'.join(conv.convert_fragment(
            'if ( GetIsID 7 == 0 )\n  return\nendif', 'ActiveMagicEffect'))
        assert 'GetBaseObject() == Player' in out
        assert '== 7' not in out
        # No `d7` artifact from naming a property after the digit.
        assert 'd7' not in conv.get_property_refs()


# ===========================================================================
# Type mapping tests
# ===========================================================================

class TestTypeMaps:
    def test_type_map_short(self):
        assert TYPE_MAP['short'] == 'Int'

    def test_type_map_long(self):
        assert TYPE_MAP['long'] == 'Int'

    def test_type_map_float(self):
        assert TYPE_MAP['float'] == 'Float'

    def test_type_map_ref(self):
        assert TYPE_MAP['ref'] == 'ObjectReference'

    def test_block_map_onactivate(self):
        event, end = BLOCK_MAP['onactivate']
        assert 'OnActivate' in event
        assert end == 'EndEvent'

    def test_block_map_gamemode(self):
        event, end = BLOCK_MAP['gamemode']
        assert 'OnUpdate' in event

    def test_block_map_ondeath(self):
        event, end = BLOCK_MAP['ondeath']
        assert 'OnDeath' in event


# ===========================================================================
# Arg parsing tests (comma handling)
# ===========================================================================

class TestArgParsing:
    def test_space_separated(self, converter):
        result = convert_args(converter, 'Gold001 100', 'additem', 'ObjectReference')
        assert 'Gold001' in result
        assert '100' in result
        assert ', ' in result

    def test_comma_separated(self, converter):
        result = convert_args(converter, 'DarkBrotherhood, 2', 'modfactionrank', 'ObjectReference')
        assert 'DarkBrotherhood' in result
        assert '2' in result
        # Should have exactly one comma
        assert result.count(',') == 1

    def test_actor_value_arg(self, converter):
        result = convert_args(converter, 'Blade', 'getactorvalue', 'Actor')
        assert '"OneHanded"' in result

    def test_actor_value_with_amount(self, converter):
        result = convert_args(converter, 'Health 50', 'setactorvalue', 'Actor')
        assert '"Health"' in result
        assert '50' in result


# ===========================================================================
# Integration test with export data
# ===========================================================================

class TestIntegration:
    def test_convert_all_scripts_with_empty_dir(self, tmp_path):
        export_dir = tmp_path / 'export'
        export_dir.mkdir()
        output_dir = tmp_path / 'output'

        stats = convert_all_scripts(str(export_dir), str(output_dir))
        assert stats['scpt_total'] == 0
        assert stats['info_total'] == 0
        assert stats['qust_total'] == 0
        assert stats['scpt_err'] == 0

    def test_convert_all_scripts_with_scpt(self, tmp_path):
        export_dir = tmp_path / 'export'
        export_dir.mkdir()
        output_dir = tmp_path / 'output'

        (export_dir / 'SCPT.txt').write_text(
            '---RECORD_BEGIN---\n'
            'Signature=SCPT\n'
            'FormID=00001234\n'
            'EditorID=TestScript\n'
            'SCHR.Type=0\n'
            'SCTX=ScriptName TestScript\\nshort myVar\\nBegin OnActivate\\nset myVar to 1\\nEnd\n'
            '---RECORD_END---\n',
            encoding='utf-8'
        )

        stats = convert_all_scripts(str(export_dir), str(output_dir))
        assert stats['scpt_ok'] == 1
        assert stats['scpt_err'] == 0
        assert os.path.exists(os.path.join(str(output_dir), 'TES4_TestScript.psc'))

    def test_convert_all_scripts_with_info(self, tmp_path):
        export_dir = tmp_path / 'export'
        export_dir.mkdir()
        output_dir = tmp_path / 'output'

        (export_dir / 'INFO.txt').write_text(
            '---RECORD_BEGIN---\n'
            'FormID=AABB0001\n'
            'ResultScript=set myVar to 1\n'
            '---RECORD_END---\n',
            encoding='utf-8'
        )

        stats = convert_all_scripts(str(export_dir), str(output_dir))
        assert stats['info_ok'] == 1
        assert os.path.exists(os.path.join(str(output_dir), 'TES4_TIF__AABB0001.psc'))


# ===========================================================================
# Creation Kit PapyrusCompiler contracts
#
# Each of these was verified against Skyrim's own PapyrusCompiler.exe (see
# docs/commentary/script_convert.md).  A violated contract means the script does
# not compile, produces no .pex, and the record it is bound to silently does
# nothing in-game — so these are regression tests, not style checks.
# ===========================================================================

class TestPapyrusCompilerContracts:

    def test_script_name_never_exceeds_38_chars(self):
        """The CK rejects a ScriptName longer than 38 characters."""
        long_edid = 'TrigZoneCloseCurrentOblivionRdCitadel01SCRIPT'
        name = papyrus_script_name(long_edid)
        assert len(name) <= PAPYRUS_MAX_SCRIPT_NAME
        assert name.startswith('TES4_')

    def test_truncated_script_names_stay_unique(self):
        """Names that differ only past the 38-char cut must not collide."""
        a = papyrus_script_name('TrigZoneCloseCurrentOblivionRdCitadel01SCRIPT')
        b = papyrus_script_name('TrigZoneCloseCurrentOblivionRdCitadel02SCRIPT')
        assert a != b

    def test_short_script_name_is_left_alone(self):
        assert papyrus_script_name('SE38OdditySCRIPT') == 'TES4_SE38OdditySCRIPT'

    def test_script_name_is_deterministic(self):
        """The .psc name, the filename and the VMAD name all call this — they
        must agree, or the script never binds to its record."""
        assert (papyrus_script_name('SETombstoneUshnargraShadborgobSCRIPT')
                == papyrus_script_name('SETombstoneUshnargraShadborgobSCRIPT'))

    def test_temp_prefixed_names_are_renamed(self):
        """PapyrusCompiler reserves the ::temp* register namespace for itself."""
        for name in ('temp', 'tempstage', 'template', 'tempRef'):
            assert not safe_property_name(name).startswith('temp')

    def test_temp_rename_is_case_sensitive(self):
        """`Temp` and `tmp` compile fine — only a lowercase `temp` prefix clashes."""
        assert safe_property_name('Temp') == 'Temp'
        assert safe_property_name('tmp') == 'tmp'
        assert safe_property_name('atemp') == 'atemp'

    def test_vanilla_script_names_are_reserved(self):
        """A property may not reuse ANY Skyrim script name, not just a type."""
        for name in ('Door', 'DarkBrotherhood', 'MS14'):
            assert safe_property_name(name) != name

    def test_reserved_rename_preserves_casing(self):
        assert safe_property_name('DarkBrotherhood') == 'myDarkBrotherhood'

    def test_no_doubled_cast(self, xref):
        """`X as Int as Int` is a parse error."""
        conv = ScriptConverter(xref)
        assert conv._cast('GameDaysPassed.GetValue() as Int', 'Int') == \
            'GameDaysPassed.GetValue() as Int'
        assert conv._cast('someVar', 'Int') == 'someVar as Int'

    def test_quest_script_gamemode_is_gated_on_isrunning(self, xref):
        """TES4 quest-script GameMode only runs while the quest runs; Skyrim
        raises OnInit regardless, and SetStage on a stopped quest STARTS it."""
        src = 'scn QS\n\nshort n\n\nbegin gamemode\n  set n to 1\nend'
        out = ScriptConverter(xref).convert_standalone('QS', src, 'Quest', 'QS')
        assert 'If (!IsRunning())' in out

    def test_object_script_gamemode_is_not_isrunning_gated(self, xref):
        """Only quest scripts get the IsRunning gate; object scripts are gated
        on load state instead."""
        src = 'scn OS\n\nshort n\n\nbegin gamemode\n  set n to 1\nend'
        out = ScriptConverter(xref).convert_standalone('OS', src, 'ObjectReference', 'OS')
        assert 'IsRunning()' not in out

    def test_getisid_uses_getbaseobject_not_actor_cast(self, xref):
        """GetIsID compares against ANY base form — the SE38 oddities are MISC
        items, so `(Self as Actor).GetActorBase()` is an invalid cast."""
        src = 'scn S\n\nbegin onadd\n  if getIsID SomeItem == 1\n    return\n  endif\nend'
        out = ScriptConverter(xref).convert_standalone('S', src, 'ObjectReference', 'S')
        assert 'GetBaseObject()' in out
        assert 'as Actor).GetActorBase()' not in out

    def test_bool_function_compared_to_number_is_cast(self, xref):
        """Papyrus refuses to order a Bool; TES4's GetDetected returns Int 0/1."""
        src = 'scn S\n\nbegin gamemode\n  if SomeRef.getdetected player > 0\n    return\n  endif\nend'
        out = ScriptConverter(xref).convert_standalone('S', src, 'ObjectReference', 'S')
        assert 'as Int) > 0' in out

    def test_magic_effect_event_signatures_match_parent(self):
        """OnEffectStart/Finish signatures are fixed by ActiveMagicEffect.psc."""
        assert BLOCK_MAP['scripteffectstart'][0] == \
            'Event OnEffectStart(Actor akTarget, Actor akCaster)'
        assert BLOCK_MAP['scripteffectfinish'][0] == \
            'Event OnEffectFinish(Actor akTarget, Actor akCaster)'


# ===========================================================================
# Quest objective completion (TES4 log -> TES5 objective states)
# ===========================================================================

def _stage_gate(op: int, value: float, or_next: bool = False) -> str:
    """A raw TES4 CTDA hex for `GetStage <op> value` on the quest itself.

    Byte layout matches the real records (verified against FGC01Rats): type byte
    (op in the top 3 bits, 0x01 = OR with next), comparison float at +4,
    function index at +8 (58 = GetStage).
    """
    raw = (bytes([op | (0x01 if or_next else 0x00), 0, 0, 0])
           + struct.pack('<f', float(value))
           + struct.pack('<H', 58) + b'\x00' * 2
           + b'\x13\x57\x03\x00' + b'\x00' * 8)
    return raw.hex()


_EQ = 0x00
_GE = 0x60
_LE = 0xA0


def _stage_done_gate(stage, op=_EQ, value=1):
    """A CTDA hex for GetStageDone(quest, stage) - func 59, stage is param 2."""
    raw = (bytes([op, 0, 0, 0])
           + struct.pack('<f', float(value))
           + struct.pack('<H', 59) + b'\x00' * 2
           + b'\x13\x57\x03\x00' + struct.pack('<I', int(stage))
           + b'\x00' * 4)
    return raw.hex()


def _frags(*stages):
    """fragments tuples as _convert_qust_scripts builds them."""
    return [(s, 0, f'Log text {s}.', '', False, i, 0)
            for i, s in enumerate(stages)]


class TestQuestObjectiveCompletion:
    """Oblivion's journal is an append-only log with no notion of a completed
    objective; Skyrim's is a set of independently-stated objectives.  The
    completion points are recovered from the TES4 quest-target stage gates.
    """

    def test_objective_completes_when_its_own_step_ends(self):
        """The core bug: walking stages must tick off the steps left behind.

        One target live only at stage 10 and another only at 20 => reaching 20
        finishes step 10.
        """
        rec = {
            'Target[0].FormID': '0000BC69',
            'Target[0].Condition[0].Raw': _stage_gate(_EQ, 10),
            'Target[1].FormID': '0000BC72',
            'Target[1].Condition[0].Raw': _stage_gate(_EQ, 20),
        }
        sup = superseded_stages(rec, _frags(10, 20))
        assert sup[(20, 0)] == [10], "stage 20 must complete objective 10"
        assert sup[(10, 0)] == [], "nothing precedes stage 10"

    def test_parallel_objectives_stay_open(self):
        """A target live across 40..50 keeps BOTH objectives open — a quest can
        have several objectives outstanding at once, so 50 must NOT close 40."""
        rec = {
            'Target[0].FormID': '0000BC72',
            'Target[0].Condition[0].Raw': _stage_gate(_GE, 40),
            'Target[0].Condition[1].Raw': _stage_gate(_LE, 50),
            'Target[1].FormID': '0000BC69',
            'Target[1].Condition[0].Raw': _stage_gate(_EQ, 55),
        }
        sup = superseded_stages(rec, _frags(40, 50, 55))
        assert sup[(50, 0)] == [], \
            "stage 50 shares 40's live marker — 40 is still in progress"
        assert sup[(55, 0)] == [40, 50], \
            "both parallel objectives close together when the marker goes dark"

    def test_not_a_blanket_sweep_of_lower_indices(self):
        """Regression: completing every lower-numbered objective would tick a
        still-live parallel step.  Only the finished step may be completed."""
        rec = {
            'Target[0].FormID': '0000BC72',
            'Target[0].Condition[0].Raw': _stage_gate(_GE, 10),
            'Target[0].Condition[1].Raw': _stage_gate(_LE, 90),  # live throughout
            'Target[1].FormID': '0000BC69',
            'Target[1].Condition[0].Raw': _stage_gate(_EQ, 20),
        }
        sup = superseded_stages(rec, _frags(10, 20, 90))
        assert 10 not in sup[(20, 0)], \
            "objective 10's marker is still live at 20 — it must stay open"
        assert 10 not in sup[(90, 0)] or sup[(90, 0)] == [20], \
            "only genuinely-finished steps close"

    def test_objective_completed_exactly_once(self):
        """An objective is closed by the FIRST stage that ends it, not re-closed
        by every later stage."""
        rec = {
            'Target[0].FormID': '0000BC69',
            'Target[0].Condition[0].Raw': _stage_gate(_EQ, 10),
            'Target[1].FormID': '0000BC72',
            'Target[1].Condition[0].Raw': _stage_gate(_EQ, 20),
            'Target[2].FormID': '0000BC73',
            'Target[2].Condition[0].Raw': _stage_gate(_EQ, 30),
        }
        sup = superseded_stages(rec, _frags(10, 20, 30))
        closes = [s for done in sup.values() for s in done]
        assert closes.count(10) == 1, "objective 10 must be completed once"
        assert sup[(30, 0)] == [20]

    def test_no_targets_falls_back_to_linear_log(self):
        """A quest with no QSTA gates has nothing to read, so each entry is
        closed when the log moves on — Oblivion's linear default."""
        sup = superseded_stages({}, _frags(10, 20, 30))
        assert sup[(20, 0)] == [10]
        assert sup[(30, 0)] == [20]

    def test_unbounded_target_never_blocks_completion(self):
        """MS48's shape: a target gated `GetStage >= 50` stays live to the end
        of the quest, so its liveness says nothing about whether a step ended.
        Reading it as still-in-progress stranded objectives 50..90 forever."""
        rec = {
            'Target[0].FormID': '00028A7A',
            'Target[0].Condition[0].Raw': _stage_gate(_GE, 50),
        }
        frags = _frags(50, 60, 70)
        assert residue_stages(rec, frags) == [], \
            "an open-ended gate must not leave objectives unresolvable"
        sup = superseded_stages(rec, frags)
        assert sup[(60, 0)] == [50]
        assert sup[(70, 0)] == [60]

    def test_getstagedone_target_counts_as_closing(self):
        """fbmwBMStones' six ritual targets are gated GetStageDone, not a stage
        window. They DO close - just order-independently - so they must stay in
        the liveness test; dropping them re-ordered the rituals sequentially."""
        assert _target_closes([_stage_done_gate(60)]), \
            "a GetStageDone gate has a closing edge"
        assert not _target_closes([_stage_gate(_GE, 50)]), \
            "an open-ended GetStage gate has none"
        assert _target_closes([_stage_gate(_LE, 90)])

    def test_terminal_stage_is_never_superseded(self):
        """SE44: stage 200 ends the quest one way, 201 the other. TES4 has no
        fail bit, so both carry QSDT 0x01 - mutually exclusive endings that must
        never close each other."""
        rec = {
            'Stage[0].Index': 200, 'Stage[0].LogCount': 1,
            'Stage[0].Log[0].Flags': 0x01,
            'Stage[1].Index': 201, 'Stage[1].LogCount': 1,
            'Stage[1].Log[0].Flags': 0x01,
        }
        frags = [(200, 0, 'Rewarded.', '', True, 0, 0),
                 (201, 0, 'He is dead.', '', True, 1, 0)]
        sup = superseded_stages(rec, frags)
        assert sup[(201, 0)] == [], \
            "a quest-ending stage must not be closed by the other ending"

    def test_residue_objectives_are_swept_at_runtime(self):
        """An objective no static rule can finish is closed only if the player
        actually saw it - a branch never taken was never Displayed."""
        lines = objective_lines({}, [8, 50], 60, 0)
        assert '  If IsObjectiveDisplayed(8) && !IsObjectiveCompleted(8)' in lines
        assert '    SetObjectiveCompleted(8, true)' in lines
        assert '  SetObjectiveDisplayed(60, true)' in lines
        assert not any('IsObjectiveDisplayed(60)' in x for x in lines), \
            "a stage never sweeps itself or anything later"

    def test_parallel_quests_are_exempt_from_the_sweep(self):
        """MQ11's six city gates are closable in any order, so an earlier one is
        still a live task when a later one is displayed."""
        assert 40 in parallel_stages('MQ11')
        assert 45 in parallel_stages('mq11'), "lookup is case-insensitive"
        assert parallel_stages('MS48') == frozenset(), \
            "a quest absent from the table is swept normally"


# ===========================================================================
# TES4-only functions made functional (pme/sme, IsSpellTarget, OnAlarm, ...)
# ===========================================================================

@pytest.fixture
def xref_magic():
    """CrossRefGraph stocked with MGEF/SPEL/PACK records the new
    handlers resolve through.  DRHE is the one MGEF record, so SEFF is an
    effect code with no record and TestScriptSpell has no MGEF effect."""
    x = CrossRefGraph()
    x.mgef_models.add('strp')
    x.formid_to_edid['00001234'] = 'DRHE'
    x.edid_to_formid['drhe'] = '00001234'
    x.record_type['00001234'] = 'MGEF'
    x.spell_effects['testdrainspell'] = [('SEFF', 69), ('DRHE', 8)]
    x.spell_effects['testscriptspell'] = [('SEFF', 69)]
    # A PACK record for GetIsCurrentPackage/GetCurrentAIPackage
    x.formid_to_edid['00023456'] = 'TestWanderPkg'
    x.edid_to_formid['testwanderpkg'] = '00023456'
    x.record_type['00023456'] = 'PACK'
    return x


class TestMagicEffectVisuals:
    """pme plays the effect's model through its Visual Effect record; its shader is pms's business."""

    def test_pme_plays_the_effects_visuals(self, xref_magic):
        """No duration means until sme, as -1 does in Papyrus."""
        conv = ScriptConverter(xref_magic)
        result = conv_line(conv, 'pme STRP', 'ObjectReference')
        assert 'TES4Visuals_strp.Play(Self, -1.0)' in result
        assert conv._property_refs['TES4Visuals_strp'] == 'VisualEffect'

    def test_pme_duration_and_ref(self, xref_magic):
        """The reference and the seconds are kept."""
        conv = ScriptConverter(xref_magic)
        conv._property_refs['SomeRef'] = 'ObjectReference'
        result = conv_line(conv, 'SomeRef.pme STRP 5', 'ObjectReference')
        assert 'TES4Visuals_strp.Play(SomeRef, 5)' in result

    def test_sme_stops(self, xref_magic):
        """sme takes the same visuals away."""
        conv = ScriptConverter(xref_magic)
        result = conv_line(conv, 'sme STRP', 'ObjectReference')
        assert 'TES4Visuals_strp.Stop(Self)' in result

    def test_pme_of_an_effect_without_a_model_is_a_note(self, xref_magic):
        """An effect with no model shows nothing in Oblivion either."""
        conv = ScriptConverter(xref_magic)
        result = conv_line(conv, 'pme XXXX', 'ObjectReference')
        assert ';TODO' not in result and '.Play(' not in result


class TestIsSpellTarget:
    def test_tests_first_mgef_effect_family(self, xref_magic):
        """The spell's first effect with an MGEF record is tested by its family keyword."""
        conv = ScriptConverter(xref_magic)
        result = conv_line(conv, 'if player.IsSpellTarget TestDrainSpell',
                                    'ObjectReference')
        assert 'Game.GetPlayer().HasMagicEffectWithKeyword(TES4FX_drhe)' in result
        assert conv.get_property_refs()['TES4FX_drhe'] == 'Keyword'
        assert ';TODO' not in result

    def test_spell_without_mgef_reads_false(self, xref_magic):
        """A spell none of whose effects has an MGEF record tests nothing."""
        conv = ScriptConverter(xref_magic)
        result = conv_line(conv, 'if player.IsSpellTarget TestScriptSpell',
                                    'ObjectReference')
        assert 'HasMagicEffectWithKeyword' not in result


class TestHasMagicEffect:
    """Every copy of an MGEF carries its family keyword; the script tests that."""

    def test_mgef_tests_family_keyword(self, xref_magic):
        """HasMagicEffect on an MGEF becomes HasMagicEffectWithKeyword on its family."""
        conv = ScriptConverter(xref_magic)
        result = conv_line(conv, 'if player.HasMagicEffect DRHE == 0',
                                    'ObjectReference')
        assert '!(Game.GetPlayer().HasMagicEffectWithKeyword(TES4FX_drhe))' in result
        assert conv.get_property_refs()['TES4FX_drhe'] == 'Keyword'

    def test_non_mgef_keeps_plain_call(self, xref_magic):
        """An argument that is not an MGEF keeps the plain HasMagicEffect call."""
        conv = ScriptConverter(xref_magic)
        result = conv_line(conv, 'if player.HasMagicEffect SEFF',
                                    'ObjectReference')
        assert 'HasMagicEffect(' in result
        assert 'WithKeyword' not in result


class TestAnimAndPackage:
    def test_isanimplaying_bare(self, converter):
        result = conv_line(converter, 'if isAnimPlaying == 0', 'ObjectReference')
        assert 'GetAnimationVariableBool("TES4IsAnimPlaying")' in result
        assert ';TODO' not in result

    def test_isanimplaying_on_ref(self, converter):
        converter._property_refs['DoorRef'] = 'ObjectReference'
        result = conv_line(converter, 'if DoorRef.IsAnimPlaying == 0',
                                         'ObjectReference')
        assert 'DoorRef.GetAnimationVariableBool("TES4IsAnimPlaying")' in result

    def test_isanimplaying_names_its_group(self, converter):
        """Fallout's group argument asks about that sequence only, not the mesh's looping idle."""
        result = conv_line(converter, 'if ( IsAnimPlaying backward == 0 )', 'ObjectReference')
        assert 'GetAnimationVariableBool("TES4IsAnimPlayingbackward")' in result

    def test_getiscurrentpackage(self, xref_magic):
        conv = ScriptConverter(xref_magic)
        result = conv_line(conv, 'if GetIsCurrentPackage TestWanderPkg',
                                    'Actor')
        assert 'GetCurrentPackage() == TestWanderPkg' in result
        assert conv._property_refs['TestWanderPkg'] == 'Package'

    def test_getcurrentaipackage_vs_form(self, xref_magic):
        conv = ScriptConverter(xref_magic)
        result = conv_line(conv, 'if ( GetCurrentAIPackage == TestWanderPkg )',
                                    'Actor')
        assert 'GetCurrentPackage() == TestWanderPkg' in result

    def test_dialogue_procedure_reads_the_conversation(self, xref_magic):
        """Procedure 4 (Dialogue) is a scene or a player conversation; another number stays inert.

        See: docs/commentary/script_convert.md#the-dialogue-procedure
        """
        conv = ScriptConverter(xref_magic)
        result = conv_line(conv, 'if ( GetCurrentAIProcedure != 4 )', 'Actor')
        assert '!(Self.GetCurrentScene() != None || Self.IsInDialogueWithPlayer())' in result
        assert 'GetCurrentScene' not in conv_line(ScriptConverter(xref_magic), 'if ( GetCurrentAIProcedure == 8 )', 'Actor')

    def test_getcurrentaipackage_vs_number_stays_neutral(self, xref_magic):
        conv = ScriptConverter(xref_magic)
        result = conv_line(conv, 'if ( GetCurrentAIPackage != 5 )', 'Actor')
        assert 'GetCurrentPackage()' not in result


class TestOnAlarmBlock:
    def test_onalarm_becomes_combat_state_guard(self, converter):
        source = ('scriptname TestAlarm\n'
                  'begin onAlarm 4, player\n'
                  '  set doOnce to 1\n'
                  'end\n')
        result = converter.convert_standalone('TestAlarm', source, 'Actor',
                                              'TestAlarm')
        text = result if isinstance(result, str) else '\n'.join(result)
        assert 'Event OnCombatStateChanged(Actor akTarget, int aeCombatState)' in text
        assert 'If aeCombatState != 0' in text
        assert 'No Papyrus equivalent for OnAlarm' not in text

    def test_ondrop_ignores_an_item_given_or_destroyed(self, converter):
        """MQ05BriefScript: AddItem and RemoveItem change the container too, but neither is a drop."""
        src = 'scn B\nshort state\nbegin OnDrop\nif state == 0\nset state to 1\nendif\nend\n'
        out = converter.convert_standalone('B', src, 'ObjectReference', 'B')
        assert 'If akOldContainer && (akNewContainer || Self.GetParentCell())' in out

    def test_onstartcombat_gets_state_guard(self, converter):
        source = ('scriptname TestSC\n'
                  'begin onStartCombat\n'
                  '  set doOnce to 1\n'
                  'end\n')
        result = converter.convert_standalone('TestSC', source, 'Actor', 'TestSC')
        text = result if isinstance(result, str) else '\n'.join(result)
        assert 'If aeCombatState == 1' in text


class TestSetAlert:
    """SetAlert maps to Skyrim's native Actor.SetAlert, NOT DrawWeapon.

    Oblivion's SetAlert sets the AI combat-readiness flag; it does not block
    dialogue. Mapping `SetAlert 1` to DrawWeapon() while `SetAlert 0` was a
    no-op left CharacterGen's Uriel permanently weapon-drawn after the prison
    ambush, so he could never initiate the conversation with the player and
    the intro soft-locked with controls disabled.
    """

    def test_setalert_1_alerts_not_draws(self, converter):
        result = conv_line(converter, 'UrielSeptimRef.setalert 1', 'Quest')
        assert 'UrielSeptimRef.SetAlert(true)' in result
        assert 'DrawWeapon' not in result

    def test_setalert_0_stands_down(self, converter):
        result = conv_line(converter, 'UrielSeptimRef.setalert 0', 'Quest')
        assert 'UrielSeptimRef.SetAlert(false)' in result

    def test_setalert_bare_ref_casts_to_actor(self, converter):
        result = conv_line(converter, 'setalert 1', 'Quest')
        assert '(Self as Actor).SetAlert(true)' in result


class TestIgnoreFriendlyHits:
    """Set/GetIgnoreFriendlyHits map to Skyrim's native pair.

    Dropping the setter made Nehrim's Celebro turn on the player at the first
    stray hit in the intro's troll fights (`CelebroRef.SetIgnoreFriendlyHits 3`).
    """

    def test_nonzero_flag_is_true(self, converter):
        result = conv_line(converter, 'CelebroRef.SetIgnoreFriendlyHits 3', 'Quest')
        assert 'CelebroRef.IgnoreFriendlyHits(true)' in result

    def test_zero_flag_is_false(self, converter):
        result = conv_line(converter, 'CelebroRef.sifh 0', 'Quest')
        assert 'CelebroRef.IgnoreFriendlyHits(false)' in result

    def test_getter_reads_the_flag(self, converter):
        """The guard reads the real flag instead of folding to `false`."""
        result = conv_line(converter, 'if Target.GetIgnoreFriendlyHits == 0', 'ObjectReference')
        assert 'IsIgnoringFriendlyHits()' in result
        assert ';NE:' not in result


class TestLastActivator:
    """A bare Activate in a timer block reuses the object's last activator.

    Nehrim's mining rock opens itself for the player a second after the swing;
    `Activate(None, true)` opened it for nobody.
    """

    SOURCE = ('scn Rock\nshort DoOnce\n'
              'Begin OnActivate Player\n set DoOnce to 1\nEnd\n'
              'Begin GameMode\n if DoOnce == 1\n  set DoOnce to 0\n  Activate\n endif\nEnd\n')

    def test_timer_activate_uses_recorded_activator(self, converter):
        """The poll activates with the variable OnActivate filled."""
        out = converter.convert_standalone('Rock', self.SOURCE, 'ObjectReference', 'Rock')
        assert 'Activate(TES4_LastActivator, true)' in out
        assert 'ObjectReference TES4_LastActivator' in out
        assert 'TES4_LastActivator = akActionRef' in out
        assert 'Activate(None' not in out

    def test_script_without_onactivate_is_untouched(self, converter):
        """No OnActivate block means no recorded activator."""
        source = 'scn Plain\nBegin GameMode\n Activate\nEnd\n'
        out = converter.convert_standalone('Plain', source, 'ObjectReference', 'Plain')
        assert 'TES4_LastActivator' not in out


class TestItemPickedUpOnce:
    """An item's OnActivate that lets the click through must not pick the item up a second time."""

    SOURCE = 'scn Stone\nBegin OnActivate Player\n sms Glow\n Activate\nEnd\n'

    def _convert(self, converter, source, picked_up=True):
        """The converted script of an item (or of something else)."""
        converter.sc.picked_up = picked_up
        return converter.convert_standalone('Stone', source, 'ObjectReference', 'Stone')

    def test_passthrough_leaves_the_pick_up_to_the_engine(self, converter):
        """Treomar's stones: the engine's own activation is the only one."""
        out = self._convert(converter, self.SOURCE)
        assert '(akActionRef, true)' not in out
        assert 'Event OnActivate(' in out

    def test_anything_else_keeps_its_activate(self, converter):
        """A door or an actor converts as before."""
        assert 'Activate(akActionRef, true)' in self._convert(converter, self.SOURCE, picked_up=False)

    def test_a_blocked_item_keeps_its_activate(self, converter):
        """A conditional `Activate` is the only pick-up once the default is blocked."""
        source = 'scn Stone\nshort x\nBegin OnActivate\n if x == 1\n  Activate\n endif\nEnd\n'
        out = self._convert(converter, source)
        assert 'BlockActivation(true)' in out and 'Activate(akActionRef, true)' in out


class TestObseBlockAndCallFixes:
    """Nehrim's AAGeneralUpdateQuest: a forEach, a nested Call argument, misc stats."""

    @staticmethod
    def _poll(converter, body: str) -> str:
        """The OnUpdate body converted from a GameMode block holding `body`."""
        source = f'scn T\nshort n\nshort x\narray_var it\nref r\nbegin gameMode\n{body}\nend\n'
        out = converter.convert_standalone('T', source, 'Quest', 'T')
        return out.split('Event OnUpdate()', 1)[1].split('EndEvent', 1)[0]

    def test_foreach_comments_only_its_own_block(self, converter):
        """Statements after `loop` stay live."""
        body = self._poll(converter, 'forEach it <- r.getItems\n set n to 1\nloop\nset x to 2')
        assert ';n = 1' in body
        assert '\n  x = 2' in body

    def test_nested_call_keeps_outer_arguments(self, converter):
        """A command inside one argument does not erase the ones after it."""
        body = self._poll(converter, 'Call G 30 * ( getPCMiscStat 15 - x ), 1, 1, -1')
        assert 'Houses Owned") - x), 1, 1, -1)' in body

    def test_misc_stat_by_name(self, converter):
        """The TES4 index becomes Skyrim's stat name; one no Skyrim stat stands for is our global."""
        assert ('(Game.QueryStat("Locations Discovered") + TES4MiscStat07.GetValueInt())'
                in self._poll(converter, 'set n to getPCMiscStat 7'))
        assert 'Game.IncrementStat("Houses Owned", 2)' in self._poll(converter, 'ModPCMiscStat 15 2')
        body = self._poll(converter, 'set n to getPCMiscStat 13')
        assert 'QueryStat' not in body and 'TES4MiscStat13.GetValueInt()' in body

    def test_engine_kept_stat_write_is_our_global(self, converter):
        """Nehrim's EP write to stat 22 lands in our global, never Days as a Vampire."""
        body = self._poll(converter, 'ModPCMiscStat 22 x')
        assert 'IncrementStat' not in body and 'TES4MiscStat22.Mod(x)' in body
        assert converter._property_refs['TES4MiscStat22'] == 'GlobalVariable'


class TestHealthLeft:
    """A dead actor has no Health left, as in Oblivion: a Skyrim killmove takes none."""

    def test_current_health_goes_through_the_polyfill(self, converter):
        """Nehrim's MQ34TriggerHerz01SCN waits for the dead player's Health to be below 40."""
        body = TestObseBlockAndCallFixes._poll(converter, 'if player.getav health < 40\nset n to 1\nendif')
        assert 'TES4Polyfill.HealthLeft(Game.GetPlayer()) < 40' in body

    def test_base_reads_and_writes_stay(self, converter):
        """The base value and every write stay the plain actor value."""
        body = TestObseBlockAndCallFixes._poll(converter, 'player.setav health 40\nset n to player.getbaseav health')
        assert 'GetBaseActorValue("Health")' in body and 'HealthLeft' not in body


class TestPlayerRevival:
    """Skyrim keeps its death camera, and the slow time with it, for a player a script revives."""

    def test_the_players_revival_restores_the_view_the_poll_noted(self, converter):
        """Nehrim's MQ34TriggerHerz01SCN: the view is noted each pass and handed to the revival."""
        body = TestObseBlockAndCallFixes._poll(converter, 'if player.getav health < 40\nplayer.resurrect\nendif')
        assert 'TES4Polyfill.RevivePlayer(TES4_ThirdPerson)' in body
        assert 'TES4_ThirdPerson = TES4Polyfill.InThirdPerson(TES4_ThirdPerson)' in body

    def test_another_actors_revival_stays_plain(self, converter):
        """Only the player has a camera."""
        body = TestObseBlockAndCallFixes._poll(converter, 'x.resurrect')
        assert '.Resurrect()' in body and 'RevivePlayer' not in body


class TestSplitSkillReads:
    """Blade and Blunt read the higher of One-Handed and Two-Handed; writes stay One-Handed."""

    def test_read_takes_the_higher_half(self, converter):
        """GetAV Blade goes through TES4Polyfill.HigherActorValue."""
        body = TestObseBlockAndCallFixes._poll(converter, 'set n to player.getav blade')
        assert 'TES4Polyfill.HigherActorValue(Game.GetPlayer(), "OneHanded", "TwoHanded")' in body

    def test_base_read_matches_the_write(self, converter):
        """A trainer's GetBaseAV Blade reads the One-Handed its SetAV writes."""
        base = TestObseBlockAndCallFixes._poll(converter, 'set n to player.getbaseav blunt')
        assert 'GetBaseActorValue("OneHanded")' in base and 'HigherActorValue' not in base

    def test_write_stays_one_handed(self, converter):
        """A trainer's SetAV Blade still lands on One-Handed."""
        body = TestObseBlockAndCallFixes._poll(converter, 'player.setav blade 40')
        assert 'SetActorValue("OneHanded", 40)' in body


class TestSetFunctionValue:
    """SetFunctionValue sets the result and the function keeps running (HMSfromFloat24h)."""

    def test_result_survives_to_the_end(self, converter):
        """No `return` after it: the value still comes back, typed as set."""
        source = ('scn HMS\nstring_var s\nbegin Function {v}\n let s := "x"\n'
                  ' SetFunctionValue s\n sv_destruct s\nend\n')
        out = converter.convert_standalone('HMS', source, 'Quest', 'HMS')
        assert 'String Function TES4Call(' in out
        assert 'TES4_Result = s' in out
        assert out.count('Return TES4_Result') == 1


class TestUdfCallingReference:
    """`Player.Call F x` runs F on Player; the function's `Self` is that reference."""

    def test_body_self_is_the_calling_reference(self, converter):
        """`MoveTo` in the body acts on the caller's reference."""
        source = 'scn F\nref t\nbegin Function {t}\n MoveTo t\nend\n'
        out = converter.convert_standalone('F', source, 'Quest', 'F')
        assert 'Function TES4Call(ObjectReference akCallingRef, ' in out
        assert 'TES4Polyfill.MoveTo(akCallingRef, ' in out

    def test_call_passes_the_receiver(self, converter):
        """An explicit receiver is passed first; a quest script passes None."""
        assert 'TES4Call(Game.GetPlayer(), ' in conv_line(converter, 'Player.Call F Marker', 'ObjectReference')
        assert 'TES4Call(None, ' in conv_line(converter, 'Call F Marker', 'Quest')


class TestFunctionScriptHosting:
    """An OBSE function script is hosted on its own quest, so it extends Quest."""

    def test_function_script_is_quest_hosted(self):
        """The export-escaped `begin Function` header marks a quest-hosted script."""
        from script_convert.cross_ref import hosted_script_type
        sctx = r'scn F\r\nshort x\r\n\r\nBegin Function{ a, b }\r\n\tset x to a\r\nEnd'
        assert hosted_script_type(0, sctx) == 1
        assert hosted_script_type(0, r'scn F\nBegin GameMode\nEnd') == 0
        assert hosted_script_type(0, 'scn F\r\n\r\nBegin Function{ a }\r\nEnd') == 1


class TestSingletonFixes:
    def test_getiscreature_polyfill(self, converter):
        result = conv_line(converter, 'if GetIsCreature == 0', 'ActiveMagicEffect')
        assert 'TES4Polyfill.GetIsCreature(GetTargetActor())' in result

    def test_isguard_polyfill(self, converter):
        result = conv_line(converter, 'if IsGuard == 0', 'ActiveMagicEffect')
        assert 'TES4Polyfill.IsGuard(GetTargetActor())' in result

    def test_hasvampirefed_polyfill(self, converter):
        result = conv_line(converter, 'if player.HasVampireFed == 1',
                                         'ObjectReference')
        assert 'TES4Polyfill.HasVampireFed()' in result

    def test_negative_setfactionrank_removes_instead_of_joining(self, converter):
        """TES4 `SetFactionRank <faction> -1` means LEAVE the faction.

        Papyrus SetFactionRank adds the actor if necessary and keeps a negative
        rank, so the 1:1 mapping joined the faction the script meant to leave —
        271 of 1033 corpus calls pass -1, and the vampirism CURES
        (`playervampirefaction`, Morroblivion's `0clanS*`) are what made every
        NPC read a non-vampire player as a vampire.
        See: docs/commentary/script_convert.md#setfactionrank--1-is-removal
        """
        result = conv_line(converter,
            'player.setfactionrank playervampirefaction -1', 'ObjectReference')
        assert 'RemoveFromFaction(playervampirefaction)' in result
        assert 'SetFactionRank' not in result
        assert ';TODO' not in result

    def test_comma_separated_negative_rank_also_removes(self, converter):
        """The `-1` idiom is written with either separator."""
        result = conv_line(converter,
            'SrazirrRef.setfactionrank claudemaricthugfaction, -1',
            'ObjectReference')
        assert 'SrazirrRef.RemoveFromFaction(claudemaricthugfaction)' in result

    def test_non_negative_setfactionrank_sets_the_rank(self, converter):
        """Rank 0 is a real rank (374 corpus calls) and is no removal; SetRank
        also moves a rank the base record lists.

        See: docs/commentary/morrowind_runtime.md#a-base-listed-faction-rank
        """
        result = conv_line(converter,
            'player.setfactionrank fightersguild 0', 'ObjectReference')
        assert 'TES4Polyfill.SetRank(' in result and 'fightersguild, 0)' in result
        assert 'RemoveFromFaction' not in result

    def test_attribute_ranks_go_through_the_removing_set_rank(self):
        """TES4_Attributes.SetRank and the disposition writers use the remove-then-set SetRank.

        See: docs/commentary/morrowind_runtime.md#a-base-listed-faction-rank
        """
        poly = open('script_convert/static_scripts/TES4Polyfill.psc', encoding='utf-8').read()
        attrs = open('script_convert/static_scripts/TES4_Attributes.psc', encoding='utf-8').read()
        body = poly[poly.index('Function SetRank('):]
        body = body[:body.index('EndFunction')]
        assert 'RemoveFromFaction' in body and 'SetFactionRank' in body
        assert body.index('RemoveFromFaction') < body.index('SetFactionRank')
        assert 'TES4Polyfill.SetRank(' in attrs

    def test_variable_rank_defers_the_sign_test_to_runtime(self, converter):
        """A non-literal rank (Nehrim's `NehrimSymbolVar`) cannot be decided at
        conversion time, so the polyfill branches on the sign instead."""
        result = conv_line(converter,
            'Player.setfactionrank NehrimSymbolFaction NehrimSymbolVar',
            'ObjectReference')
        assert 'TES4Polyfill.SetFactionRank(' in result
        assert 'NehrimSymbolVar' in result

    def test_modfactionrank_negative_is_not_a_removal(self, converter):
        """ModFactionRank is RELATIVE and means the same in both games."""
        result = conv_line(converter,
            'player.modfactionrank fightersguild -1', 'ObjectReference')
        assert 'ModFactionRank(fightersguild, -1)' in result
        assert 'RemoveFromFaction' not in result

    def test_setfactionreaction_mixed_separators(self, converter):
        """SetAlly, never SetReaction, whatever separators are used.

        SetReaction writes XNAM's 'Modifier', which Skyrim ignores
        (1,035 of 1,036 vanilla relations store 0); combat is gated on
        the Group Combat Reaction enum that SetAlly/SetEnemy write.
        """
        result = conv_line(converter,
            'setfactionreaction FacA, FacB 20', 'ObjectReference')
        assert 'FacA.SetAlly(FacB, true, true)' in result
        assert 'SetReaction' not in result
        assert ';TODO' not in result

    def test_setfactionreaction_negative_makes_enemy(self, converter):
        """A negative flip writes the Group Combat Reaction enum and nothing
        else — combat initiation is the ENGINE's job once the packages
        authorise combat behaviour (pack_converter.DEFAULT_INTERRUPT).  The
        FactionWar member-pairing push was removed: it sampled actors
        probabilistically and paired them with relationship ranks that
        silently no-op between non-unique actors."""
        result = conv_line(converter,
            'setfactionreaction FacA FacB -100', 'ObjectReference')
        assert 'FacA.SetEnemy(FacB, false, false)' in result
        assert 'FactionWar' not in result

    def test_setfactionreaction_strong_positive_becalms(self, converter):
        result = conv_line(converter,
            'setfactionreaction FacA FacB 100', 'ObjectReference')
        assert 'FacA.SetAlly(FacB, true, true)' in result
        assert 'FactionPeace' not in result

    def test_playerfaction_flip_is_mirrored_to_vanilla(self, converter):
        """The runtime player is never a member of the CONVERTED PlayerFaction
        (membership lives on Skyrim's own Player NPC), so a flip against it
        must also land on vanilla PlayerFaction to reach the actual player.
        Mode is an int: 1 enemy, 0 neutral, 2 friend — the neutral clear must
        mirror too (CharacterGen stage 23 stands the assassins down from
        hunting the player with `setfactionreaction MythicDawnCG
        PlayerFaction 0`)."""
        result = conv_lines(converter,
            'setfactionreaction FacA PlayerFaction -100', 'ObjectReference')
        assert 'TES4Polyfill.MirrorPlayerFactionRelation(FacA, 1)' in result
        result = conv_lines(converter,
            'setfactionreaction FacA PlayerFaction 0', 'ObjectReference')
        assert 'TES4Polyfill.MirrorPlayerFactionRelation(FacA, 0)' in result
        result = conv_lines(converter,
            'setfactionreaction FacA PlayerFaction 100', 'ObjectReference')
        assert 'TES4Polyfill.MirrorPlayerFactionRelation(FacA, 2)' in result

    def test_setfactionreaction_variable_amount_branches(self, converter):
        """A non-literal amount still has to reach a real enum tier."""
        result = conv_lines(converter,
            'setfactionreaction FacA FacB someVar', 'ObjectReference')
        assert 'SetEnemy' in result and 'SetAlly' in result
        assert 'SetReaction' not in result

    def test_pushactoraway(self, converter):
        converter._property_refs['MarkerRef'] = 'ObjectReference'
        converter._property_refs['VictimRef'] = 'ObjectReference'
        result = conv_line(converter, 'MarkerRef.pushActorAway VictimRef 30',
                                         'ObjectReference')
        assert ('MarkerRef.PushActorAway((VictimRef as Actor), TES4_Attributes.PushForce((VictimRef as Actor), 30, '
                'TES4AttributeAgility, TES4PlayerAgility))') in result
        assert ';TODO' not in result

    def test_getarmorrating(self, converter):
        converter._property_refs['GuardRef'] = 'Actor'
        result = conv_line(converter, 'if GuardRef.GetArmorRating > 20',
                                         'ObjectReference')
        assert 'GuardRef.GetActorValue("DamageResist")' in result

    def test_if_without_space_is_condition(self, converter):
        result = conv_line(converter, 'if((myVar == 1))', 'ObjectReference')
        assert result.lstrip().lower().startswith('if')
        assert ';TODO' not in result

    def test_setactorrefraction(self, converter):
        result = conv_line(converter, 'SetActorRefraction 1', 'Actor')
        assert 'TES4Polyfill.SetActorRefraction(Self, 1)' in result


# ===========================================================================
# 2026-07-19 quest-bug sweep regressions (MG04 sleep / Say timers / guards)
# ===========================================================================

class TestMenuModeSleepConversion:
    SRC = '''Scriptname TestSleep

short sleepcheck
short time

begin gamemode
if ( sleepcheck > 0 )
	SetStage MG04Restore 40
endif
end

Begin menumode
if ( isPCSleeping == 1 )
	set sleepcheck to 1
endif
End

Begin MenuMode 1014
set time to 99
End
'''

    def test_sleep_menumode_becomes_sleep_events(self, converter):
        result = converter.convert_standalone('TestSleep', self.SRC, 'Quest',
                                              'TestSleep')
        assert 'Event OnSleepStart(float afSleepStartTime, float afDesiredSleepEndTime)' in result
        assert 'Event OnSleepStop(bool abInterrupted)' in result
        assert 'Function TES4_MenuModeSleepBody()' in result
        # isPCSleeping inside the sleep body reads the managed flag
        assert 'If (TES4_PCSleeping == 1)' in result
        assert 'RegisterForSleep()' in result
        # body is executable (not commented out)
        assert ';  If (TES4_PCSleeping' not in result

    def test_menu_id_block_stays_commented(self, converter):
        """1014 is UNMAPPED: running MQ01Script's `setstage MQ01 70` on any
        lockpick close still blows the tutorial's stage machine."""
        result = converter.convert_standalone('TestSleep', self.SRC, 'Quest',
                                              'TestSleep')
        assert 'begin MenuMode 1014' in result
        assert ';  time = 99' in result

    def test_racesex_menu_id_becomes_a_close_listener(self, converter):
        """1036 IS mapped: FNV's VCG01 parks at stage 36 forever without it —
        stage 36 is `ShowRaceMenu` and only this block sets stage 40."""
        src = ('Scriptname TestRaceMenu\n\nshort stage\n\n'
               'begin gamemode\nset stage to 1\nend\n\n'
               'Begin MenuMode 1036\nset stage to 40\nEnd\n')
        result = converter.convert_standalone('TestRaceMenu', src, 'Quest',
                                              'TestRaceMenu')
        assert 'Event OnMenuClose(String TES4_MenuName)' in result
        assert 'RegisterForMenu("RaceSex Menu")' in result
        assert 'If TES4_MenuName != "RaceSex Menu"' in result
        assert ';  stage = 40' not in result, 'body must EXECUTE, not comment'

    def test_non_sleep_bare_menumode_stays_commented(self, converter):
        src = ('Scriptname TestNoSleep\n\nshort x\n\n'
               'begin gamemode\nset x to 1\nend\n\n'
               'Begin menumode\nset x to 2\nEnd\n')
        result = converter.convert_standalone('TestNoSleep', src, 'Quest',
                                              'TestNoSleep')
        assert 'OnSleepStart' not in result
        assert 'RegisterForSleep' not in result


class TestOwnerIsABase:
    """SetOwnership and IsOwner name an actor BASE, a placed actor or a faction."""

    @staticmethod
    def _conv(edid, sig):
        """A converter whose graph holds one record, `edid`, of type `sig`."""
        x = CrossRefGraph()
        x.edid_to_formid[edid.lower()] = '01001234'
        x.formid_to_edid['01001234'] = edid
        x.record_type['01001234'] = sig
        return ScriptConverter(x)

    @pytest.mark.parametrize('sig', ['NPC_', 'CREA'])
    def test_a_base_owner_is_passed_as_it_is(self, sig):
        """DLCFrostcrag's quest says `SetOwnership Aurelinwae`, an NPC_ base."""
        conv = self._conv('Aurelinwae', sig)
        out = conv_line(conv, 'AddonsRef.SetOwnership Aurelinwae', 'Quest')
        assert out.strip() == 'AddonsRef.SetActorOwner(Aurelinwae)'
        assert conv.sc.property_refs['Aurelinwae'] == 'ActorBase'

    def test_a_placed_actor_owner_is_read_for_its_base(self):
        """A reference is not the owner Skyrim wants; its base is."""
        conv = self._conv('AurelinwaeRef', 'ACHR')
        out = conv_line(conv, 'AddonsRef.SetOwnership AurelinwaeRef', 'Quest')
        assert out.strip() == 'AddonsRef.SetActorOwner(AurelinwaeRef.GetActorBase())'
        assert conv.sc.property_refs.get('AurelinwaeRef') != 'ActorBase'

    def test_is_owner_compares_a_base_as_it_is(self):
        """The read side is split the same way as the write side."""
        conv = self._conv('Aurelinwae', 'NPC_')
        out = conv_expr(conv, 'AddonsRef.IsOwner Aurelinwae', 'Quest')
        assert out == '(AddonsRef.GetActorOwner() == Aurelinwae)'
        assert conv.sc.property_refs['Aurelinwae'] == 'ActorBase'

    def test_is_owner_reads_a_placed_actor_for_its_base(self):
        """Unchanged: a reference is compared through its base."""
        conv = self._conv('AurelinwaeRef', 'ACHR')
        out = conv_expr(conv, 'AddonsRef.IsOwner AurelinwaeRef', 'Quest')
        assert out == '(AddonsRef.GetActorOwner() == AurelinwaeRef.GetActorBase())'

    def test_a_faction_owner_is_untouched(self):
        """A faction never reaches the base test."""
        conv = self._conv('ThievesGuild', 'FACT')
        out = conv_line(conv, 'AddonsRef.SetOwnership ThievesGuild', 'Quest')
        assert out.strip() == 'AddonsRef.SetFactionOwner(ThievesGuild)'
        assert conv.sc.property_refs.get('ThievesGuild') != 'ActorBase'

    @pytest.mark.parametrize('operand', ['aurelinwae', '"Aurelinwae"'])
    def test_the_type_goes_to_the_property_however_the_owner_is_spelled(self, operand):
        """Scripts spell an EditorID in any case, and some quote it."""
        conv = self._conv('Aurelinwae', 'NPC_')
        out = conv_line(conv, f'AddonsRef.SetOwnership {operand}', 'Quest')
        assert out.strip() == 'AddonsRef.SetActorOwner(Aurelinwae)'
        assert conv.sc.property_refs.get('Aurelinwae') == 'ActorBase'

    def test_the_record_is_found_by_the_name_the_script_wrote(self):
        """A property cannot start with a digit, so its name is not the EditorID."""
        conv = self._conv('1stOwner', 'NPC_')
        out = conv_line(conv, 'AddonsRef.SetOwnership 1stOwner', 'Quest')
        assert out.strip() == 'AddonsRef.SetActorOwner(d1stOwner)'
        assert conv.sc.property_refs.get('d1stOwner') == 'ActorBase'

    @pytest.mark.parametrize('operand', ['player', 'Player', 'PlayerRef'])
    def test_the_player_is_never_retyped(self, operand):
        """`Player` is an NPC_ record, and every other command passes that name as a reference."""
        conv = self._conv('Player', 'NPC_')
        out = conv.convert_standalone(
            'T', f'scn T\n\nbegin onactivate\n\tsetownership {operand}\n\tmoveto player\nend\n',
            'ObjectReference', 'T')
        assert 'ActorBase Property' not in out
        assert 'SetActorOwner(Player)' not in out and 'SetActorOwner(PlayerRef)' not in out

    def test_an_unresolved_owner_keeps_the_old_read(self):
        """A local `ref`, or a name no record carries, is read as a reference."""
        conv = self._conv('Aurelinwae', 'NPC_')
        out = conv_line(conv, 'AddonsRef.SetOwnership myOwner', 'Quest')
        assert out.strip() == 'AddonsRef.SetActorOwner(myOwner.GetActorBase())'
        assert 'ActorBase' not in conv.sc.property_refs.values()

    def test_a_record_that_is_no_actor_keeps_the_old_read(self):
        """Only NPC_ and CREA are actor bases."""
        conv = self._conv('SomeDoor', 'DOOR')
        out = conv_line(conv, 'AddonsRef.SetOwnership SomeDoor', 'Quest')
        assert out.strip() == 'AddonsRef.SetActorOwner(SomeDoor.GetActorBase())'
        assert conv.sc.property_refs.get('SomeDoor') != 'ActorBase'

    def test_is_owner_compares_a_faction_as_before(self):
        """The only form the game files use (15 in Oblivion.esm)."""
        conv = self._conv('ThievesGuild', 'FACT')
        out = conv_expr(conv, 'AddonsRef.IsOwner ThievesGuild', 'Quest')
        assert out == '(AddonsRef.GetFactionOwner() == ThievesGuild)'
        assert conv.sc.property_refs.get('ThievesGuild') != 'ActorBase'

    @pytest.mark.parametrize('body', ['setessential Aurelinwae 0\n\tsetownership Aurelinwae',
                                      'setownership Aurelinwae\n\tsetessential Aurelinwae 0'])
    def test_an_owner_that_is_also_set_essential_is_one_actorbase(self, body):
        """SetEssential types the name `ActorBase`; reading its base then did not compile."""
        conv = self._conv('Aurelinwae', 'NPC_')
        out = conv.convert_standalone('T', f'scn T\n\nbegin onactivate\n\t{body}\nend\n',
                                      'ObjectReference', 'T')
        assert 'ActorBase Property Aurelinwae Auto' in out
        assert 'SetActorOwner(Aurelinwae)' in out and 'Aurelinwae.SetEssential(false)' in out
        assert 'Aurelinwae.GetActorBase()' not in out


class TestInfoFragmentVmadLayout:
    """Every INFO VMAD declares BOTH fragments: Fragment_1 (OnBegin) and
    Fragment_0 (OnEnd) -- the line hooks TES4Polyfill.SayLine relies on.

    Fragment entries are POSITIONAL: the engine binds the Nth entry to the
    Nth set flag bit, so the Begin entry must be written FIRST.  Verified
    against Skyrim.esm, where the 250 both-fragment INFOs use every naming
    order -- only position is load-bearing.
    """

    @staticmethod
    def parse(d):
        import struct
        pos = 4
        n = struct.unpack_from('<H', d, pos)[0]
        pos += 2
        for _ in range(n):
            ln = struct.unpack_from('<H', d, pos)[0]
            pos += 2 + ln + 1
            pc = struct.unpack_from('<H', d, pos)[0]
            pos += 2
            for _ in range(pc):
                pl = struct.unpack_from('<H', d, pos)[0]
                pos += 2 + pl
                t = d[pos]
                pos += 2
                pos += 8 if t == 1 else 4
        pos += 1                      # extra bind data version
        flags = d[pos]
        pos += 1
        ln = struct.unpack_from('<H', d, pos)[0]
        pos += 2 + ln
        frags = []
        for _ in range(bin(flags).count('1')):
            pos += 1
            ln = struct.unpack_from('<H', d, pos)[0]
            pos += 2 + ln
            ln = struct.unpack_from('<H', d, pos)[0]
            frags.append(d[pos + 2:pos + 2 + ln].decode())
            pos += 2 + ln
        return flags, frags, pos, len(d)

    def test_vmad_sets_both_bits_and_writes_begin_entry_first(self):
        flags, frags, used, total = self.parse(
            build_vmad_info_fragment('00032B0B', {'CharacterGen': 0x0102466E}))
        assert flags == 0x03, 'bit0 (OnBegin) and bit1 (OnEnd) must both be set'
        assert frags == ['Fragment_1', 'Fragment_0'], \
            'the OnBegin entry must come FIRST -- binding is positional'
        assert used == total          # no trailing garbage

    def test_shared_static_script_gets_both_too(self):
        flags, frags, used, total = self.parse(
            build_vmad_info_fragment('', script_name='TES4_ShowBarterMenu'))
        assert flags == 0x03 and frags == ['Fragment_1', 'Fragment_0']
        assert used == total


class TestInfoFragmentEmission:
    """The generated TES4_TIF__ script: Begin reports the line's own measured
    length, End runs the result and then the line-over hook LAST."""

    def _emit(self, tmp_path, rec, durations=None, quest_vars=None,
              quest_names=None):
        from script_convert import pipeline
        from script_convert.converter import ScriptConverter
        from script_convert.cross_ref import CrossRefGraph
        saved = ScriptConverter.say_durations
        saved_topics = ScriptConverter.say_topics
        ScriptConverter.say_durations = durations or {}
        # These cases test what a fragment CONTAINS, not whether one is
        # emitted (info_needs_fragment decides that, and drops a line with no
        # result script whose topic no script drives).  Give the record a
        # parent topic and mark that topic script-driven, so the emitter takes
        # the same path a real scripted line does.
        rec = dict(rec)
        rec.setdefault('ParentDIAL', '000000AA')
        ScriptConverter.say_topics = set(saved_topics) | {'000000AA'}
        pipeline._WORKER_CTX['quest_script_vars'] = quest_vars or {}
        pipeline._WORKER_CTX['quest_edid_by_fid'] = quest_names or {}
        stats = pipeline._new_stats()
        try:
            pipeline._info_batch([rec], str(tmp_path), CrossRefGraph(), stats)
        finally:
            ScriptConverter.say_durations = saved
            ScriptConverter.say_topics = saved_topics
        assert not stats['errors'], stats['errors']
        return (tmp_path / f"TES4_TIF__{rec['FormID']}.psc").read_text()

    def test_scriptless_line_gets_begin_and_end_hooks(self, tmp_path):
        psc = self._emit(tmp_path, {'FormID': '00032469'},
                         {'info:00032469': 12.62})
        begin = psc.split('Function Fragment_1', 1)[1].split('EndFunction')[0]
        end = psc.split('Function Fragment_0', 1)[1].split('EndFunction')[0]
        assert 'TES4Polyfill.LineBegan(akSpeakerRef, 12.62, Self.GetFormID())' in begin
        assert 'TES4Polyfill.LineEnded(akSpeakerRef, 12.62)' in end

    def test_unmeasured_line_reports_zero(self, tmp_path):
        psc = self._emit(tmp_path, {'FormID': '00000ABC'})
        assert 'TES4Polyfill.LineBegan(akSpeakerRef, 0, Self.GetFormID())' in psc

    def test_a_plugin_with_masters_finds_its_line_by_the_low_bits(self, tmp_path):
        """Voice files carry index 00, so 0103D326 is `info:0003D326`.

        See: docs/commentary/script_convert.md#info-length-key
        """
        psc = self._emit(tmp_path, {'FormID': '0103D326'}, {'info:0003D326': 9.82})
        assert 'TES4Polyfill.LineBegan(akSpeakerRef, 9.82, Self.GetFormID())' in psc

    def test_result_runs_before_line_ended(self, tmp_path):
        """A poll waiting on this speaker (SayLine's busy wait) proceeds the
        moment LineEnded runs, so the result's state writes must be visible
        by then -- the hook is the LAST statement of the End fragment."""
        psc = self._emit(tmp_path, {
            'FormID': '00032B0B',
            'ResultScript': 'set characterGen.speaker to 3',
        })
        end = psc.split('Function Fragment_0', 1)[1]
        assert end.index('speaker = 3') < end.index('TES4Polyfill.LineEnded')
        assert 'Fragment_1' in psc

    def test_fragment_never_writes_a_timer(self, tmp_path):
        """Fragments carry the speaker only; the conversation timer belongs to
        the calling script (TES4Polyfill.SayLine returns its value)."""
        psc = self._emit(tmp_path, {'FormID': '00032B0B'})
        assert 'convTimer' not in psc and 'Property' not in psc


class TestMultiResponseLineDuration:
    """An INFO's responses play back to back: the line length is their SUM.

    Taking the MAX under-charged every multi-response INFO, so the owning
    script's `timer <= 0` gate reopened mid-line and the poller re-Said over
    the still-playing line.  The engine drops a Say on an actor already
    talking, so the remaining responses are never heard.

    Measured in game 2026-08-15: Uriel Septim's CharacterGen greeting is
    5.51 + 1.59 + 5.51 = 12.62s but was charged 5.51 -- he spoke two of his
    three responses and the quest never left stage 42.
    """

    def _scan(self, tmp_path, files):
        import os
        from script_convert import say_durations as sd
        d = tmp_path / "sound" / "voice" / "ob.esm" / "imperial" / "m"
        d.mkdir(parents=True)
        for nm in files:
            (d / nm).write_bytes(b"")
        real = sd.mp3_duration
        sd.mp3_duration = lambda p: files[os.path.basename(p)]
        try:
            return sd.scan_voice_durations(str(tmp_path), use_cache=False)
        finally:
            sd.mp3_duration = real

    def test_responses_are_summed_not_maxed(self, tmp_path):
        got = self._scan(tmp_path, {
            "q_greeting_00032469_1.mp3": 5.51,
            "q_greeting_00032469_2.mp3": 1.59,
            "q_greeting_00032469_3.mp3": 5.51,
        })
        assert abs(got["info:00032469"] - 12.61) < 0.02

    def test_topic_max_is_over_whole_lines(self, tmp_path):
        """The call-site fallback must cover the longest LINE, so a topic
        whose longest line is multi-response reports the summed length."""
        got = self._scan(tmp_path, {
            "q_greeting_00032469_1.mp3": 5.51,
            "q_greeting_00032469_2.mp3": 1.59,
            "q_greeting_00032469_3.mp3": 5.51,
            "q_greeting_000AAAAA_1.mp3": 9.0,
        })
        assert abs(got["greeting"] - 12.61) < 0.02


class TestSayTimerConversion:
    def test_getsecondspassed_measures_real_elapsed_time(self, converter):
        """getSecondsPassed drains timers in MEASURED real time.

        The old emission substituted the registration interval as a constant,
        which assumed every tick took exactly that long — under VM load ticks
        run late and every counted timer drained slower than real time, so
        all conversation pacing floated with load (and changed whenever the
        poll cadence changed).  The prologue measures the actual elapsed
        time per pass instead; the clamp resets it across suspensions
        (unload/menu/save-load), which TES4's GameMode never counted.
        """
        src = ('Scriptname TestTick\n\nfloat timer\n\n'
               'begin gamemode\nset timer to timer - GetSecondsPassed\nend\n')
        result = converter.convert_standalone('TestTick', src, 'Quest',
                                              'TestTick')
        assert 'Float TES4_SecondsPassed' in result
        assert 'Utility.GetCurrentRealTime()' in result
        assert 'timer - TES4_SecondsPassed' in result
        # the prologue must run before the body's first decrement
        body = result.split('Event OnUpdate()', 1)[1]
        assert body.index('TES4_LastTick = TES4_Now') \
            < body.index('timer - TES4_SecondsPassed')

    def test_getsecondspassed_outside_a_poll_keeps_the_constant(self, converter):
        """A script with no GameMode/ScriptEffectUpdate block has no prologue,
        so the substitution must stay a literal there."""
        src = ('Scriptname TestNoPoll\n\nfloat timer\n\n'
               'begin onActivate\nset timer to timer - GetSecondsPassed\nend\n')
        result = converter.convert_standalone('TestNoPoll', src,
                                              'ObjectReference', 'TestNoPoll')
        assert 'TES4_SecondsPassed' not in result

    def test_nothing_follows_a_poll_that_ends_in_return(self, converter):
        """Papyrus parses `Return` and a next-line assignment as one statement and fails.

        See: docs/commentary/script_convert.md#poll-pile-up
        """
        src = 'Scriptname TestReturn\n\nshort votes\n\nbegin gamemode\nreturn\nend\n'
        result = converter.convert_standalone('TestReturn', src, 'Quest', 'TestReturn')
        event = result.split('Event OnUpdate()', 1)[1].split('EndEvent', 1)[0]
        assert event.rstrip().splitlines()[-1].strip() == 'Return'

    def test_a_quest_stage_waits_for_its_line_and_an_info_does_not(self, converter):
        """A stage's Say returns the line's own length; an INFO's still fires and goes on.

        See: docs/commentary/script_convert.md#stage-say-waits
        """
        converter._property_refs['UrielSeptimRef'] = 'Actor'
        body = 'set convTimer to UrielSeptimRef.Say CharGenVoice'
        stage = '\n'.join(converter.convert_fragment(body, 'Quest'))
        info = '\n'.join(converter.convert_fragment(body, 'TopicInfo'))
        assert 'TES4Polyfill.SayLine(UrielSeptimRef, CharGenVoice' in stage
        assert 'TES4Polyfill.SayLineNoWait(UrielSeptimRef, CharGenVoice' in info

    def test_say_assignment_becomes_a_blocking_sayline(self, converter):
        """`set T to ref.Say topic` -> T := TES4Polyfill.SayLine(ref, topic, fallback).

        TES4 returned the selected line's length synchronously and the script
        went on at once; SayLine blocks until the engine has BEGUN the line and
        returns that line's real length.  T holds SAY_TIMER_HOLD until then, so
        the poll's own `T <= 0` guard stays closed while SayLine blocks.
        """
        converter._property_refs['ThadonRef'] = 'Actor'
        result = conv_lines(converter,
            'set timer to ThadonRef.Say DeathSpeech01', 'Quest')
        lines = [l.strip() for l in result.split('\n')]
        assert lines[0].startswith('timer = 601.5  ;')
        assert lines[1] == 'timer = TES4Polyfill.SayLine(ThadonRef, DeathSpeech01, 3)'
        # nothing else Says the line
        assert result.count('.Say(') == 0

    def test_quoted_topic_and_spell_register_bare(self, converter):
        """A quoted EditorID is filed without its quotes, or the importer cannot bind it."""
        converter._property_refs['AraRef'] = 'Actor'
        conv_line(converter, 'AraRef.SayTo ArktRef "MQ07AraTalk" 1', 'ObjectReference')
        conv_line(converter, 'AraRef.Cast "MQ07AraBolt" ArktRef', 'ObjectReference')
        refs = converter.get_property_refs()
        assert (refs.get('MQ07AraTalk'), refs.get('MQ07AraBolt')) == ('Topic', 'Spell')
        assert not [name for name in refs if '"' in name]

    def test_speak_as_waits_for_its_line_only_in_a_poll(self, converter):
        """A speak-as Say picks its INFO at the call only if the caller waits.

        The Arena announcer sets CityAnnounced = 1 right after speaking, and the
        welcome INFO requires it to be 0 (confirmed in game: without the wait
        the scene picked the next line).  An engine callback must not block.
        See: docs/commentary/tes5_import_dialogue.md#speaker-activator-construction
        """
        x = converter.xref
        x.edid_to_formid.update(arenamouth='00046653', announcer='00046652')
        x.record_type.update({'00046653': 'NPC_', '00046652': 'DIAL'})
        say = 'ArenaMatchPlayerRef.Say Announcer 1 ArenaMouth 1\n'
        poll = converter.convert_standalone(
            'TestPoll', 'scn TestPoll\nbegin GameMode\n' + say + 'end\n',
            'Quest', 'TestPoll')
        assert ('TES4Polyfill.SpeakAs(Announcer, '
                'TES4Scene_arenamatchplayerref_arenamouth_announcer, True)') in poll
        assert dict(converter.sc.property_refs)['ArenaMouth'] == 'ActorBase'
        callback = converter.convert_standalone(
            'TestAct', 'scn TestAct\nbegin OnActivate\n' + say + 'end\n',
            'ObjectReference', 'TestAct')
        assert ('TES4Polyfill.SpeakAs(Announcer, '
                'TES4Scene_arenamatchplayerref_arenamouth_announcer)') in callback

    def test_startconversation_player_joins_its_force_greet_pool(self, converter):
        """`StartConversation Player <topic>` fills a slot of that topic's pool.

        See: docs/commentary/tes5_import_dialogue.md#startconversation-player-force-greet
        """
        from tes5_import.dialogue.say_topics import build_force_greet_slots
        by_type = {'SCPT': [{'SCTX': 'begin GameMode\nGaiusRef.StartConversation Player'
                                     ' SE01GaiusForceGreet\nFooRef.StartConversation '
                                     'player\nBarRef.StartConversation Baz Topic\nend'}]}
        slots = build_force_greet_slots(by_type)
        assert slots == {'': (0, 1), 'se01gaiusforcegreet': (1, 1)}
        saved = ScriptConverter.force_greet_slots
        ScriptConverter.force_greet_slots = slots
        try:
            converter._property_refs['GaiusRef'] = 'Actor'
            result = conv_lines(converter,
                'GaiusRef.StartConversation Player SE01GaiusForceGreet', 'Quest')
            converter._current_event = 'Event OnUpdate()'
            polled = conv_lines(converter,
                'GaiusRef.StartConversation Player SE01GaiusForceGreet', 'Quest')
        finally:
            ScriptConverter.force_greet_slots = saved
        assert 'TES4Polyfill.ForceGreet(TES4ForceGreets, 1, 1, GaiusRef)' in result
        assert 'TES4Polyfill.PolledGreet(TES4ForceGreets, 1, 1, GaiusRef)' in polled

    def test_startconversation_on_a_talking_activator_is_the_player_activating_it(self, converter):
        """A TACT receiver opens its dialogue the Skyrim way: the player activates it.

        See: docs/commentary/script_convert.md#a-talking-activator-starts-a-conversation
        """
        from script_convert.cross_ref import CrossRefGraph
        xref = CrossRefGraph()
        xref.edid_to_formid['mq09edenref'] = '00095986'
        xref.record_base['00095986'] = '0007DDCE'
        xref.record_type['0007DDCE'] = 'TACT'
        saved, converter.xref = converter.xref, xref
        try:
            result = conv_lines(converter, 'MQ09EdenRef.StartConversation Player', 'ObjectReference')
        finally:
            converter.xref = saved
        assert result == 'MQ09EdenRef.Activate(Game.GetPlayer())'

    def test_startconversation_walk_runs_the_route_script(self, converter):
        """A started topic whose lines continue hands both actors to the plugin's walk.

        See: docs/commentary/tes5_import_dialogue.md#script-started-conversation-chains
        """
        saved = ScriptConverter.conversation_starts
        ScriptConverter.conversation_starts = {'sermon01': 'TES4_ConvRoute_Knights'}
        try:
            result = conv_lines(converter, 'StartConversation ProphetRef Sermon01', 'Actor')
        finally:
            ScriptConverter.conversation_starts = saved
        assert result.startswith('TES4_ConvRoute_Knights.Run(Self, ')
        assert result.endswith(', Sermon01)')

    def test_forceflee_joins_its_destinations_flee_pool(self, converter):
        """`ForceFlee <cell>, <ref>` fills a slot of that destination's pool; a variable named Flee does not count.

        See: docs/commentary/script_convert.md#forceflee-is-a-package
        """
        from tes5_import.dialogue.say_topics import build_force_flee_slots
        by_type = {'INFO': [{'ResultScript': 'forceflee ParadiseGrotto01, MQ15ResurrectPad3'}],
                   'SCPT': [{'SCTX': 'begin GameMode\nKimballRef.ForceFlee\n'
                                     'set Flee to 1\nif Flee == 1\nendif\nend'}]}
        slots = build_force_flee_slots(by_type)
        assert slots == {'paradisegrotto01|mq15resurrectpad3': (0, 1), '|': (1, 1)}
        saved = ScriptConverter.force_flee_slots
        ScriptConverter.force_flee_slots = slots
        try:
            result = conv_lines(converter,
                'forceflee ParadiseGrotto01, MQ15ResurrectPad3', 'Actor')
        finally:
            ScriptConverter.force_flee_slots = saved
        assert result == 'TES4Polyfill.FillPoolSlot(TES4ForceFlees, 0, 1, Self)'

    def test_useweapon_fills_a_slot_of_its_call_shapes_pool(self, converter):
        """`<actor>.UseWeapon <weapon> <source> <target> <rounds> ...` fills a three-alias slot; defaults fill gaps.

        See: docs/commentary/script_convert.md#useweapon-is-a-package
        """
        from tes5_import.packages.use_weapon_calls import build_use_weapon_slots
        line = 'MQ11LDPrimeRef.useWeapon libertyPrimeLaser MQ11LDPrimeREF MQ11Partybus01 3 0 0 1'
        by_type = {'SCPT': [{'SCTX': f'begin GameMode\n{line}\nBatterREF.useWeapon weapBaseballBat BatterMarker '
                                     'activatron 1\nend'}]}
        slots = build_use_weapon_slots(by_type)
        assert slots == {'batterref|weapbaseballbat|1|1|1|0|0': (0, 1), 'mq11ldprimeref|libertyprimelaser|3|0|0|1|0': (3, 1)}
        saved = ScriptConverter.use_weapon_slots
        ScriptConverter.use_weapon_slots = slots
        try:
            result = conv_lines(converter, line, 'Actor')
        finally:
            ScriptConverter.use_weapon_slots = saved
        assert result.startswith('TES4Polyfill.UseWeapon(TES4UseWeapons, 3, 1, ')
        assert result.endswith(', libertyPrimeLaser, MQ11LDPrimeREF, MQ11Partybus01)')

    def test_sayline_uses_the_topics_measured_maximum_as_fallback(self, converter):
        from script_convert.converter import ScriptConverter
        saved = ScriptConverter.say_durations
        ScriptConverter.say_durations = {'chargentaunt2': 14.63}
        try:
            result = conv_lines(converter,
                'set timer to SayTo player CharGenTaunt2 1', 'Actor')
        finally:
            ScriptConverter.say_durations = saved
        assert 'TES4Polyfill.SayLine(Self, CharGenTaunt2, 14.63)' in result
        assert 'timer = 601.5  ;' in result

    def test_say_timer_hold_outlasts_every_sayline_wait(self):
        """The hold covers SayLine's speaker wait and start timeout, as the polyfill states them.

        A shorter hold reopens the caller's `T <= 0` guard while SayLine still blocks: the stage-16
        fragment's Emperor line was lost when a late poll pass drained a 1.75 s pre-charge.
        See: docs/commentary/script_convert.md#a-say-holds-its-timer
        """
        import re as _re
        from script_convert.converter import SAY_HOLD, SAY_START_WAIT, SAY_TIMER_HOLD
        src = open('script_convert/static_scripts/TES4Polyfill.psc',
                   encoding='utf-8').read()
        for name, value in (('SAY_START_WAIT', SAY_START_WAIT), ('SAY_HOLD', SAY_HOLD)):
            m = _re.search(rf'Float Function {name}\(\) Global\s*\n\s*Return\s+([\d.]+)', src)
            assert m and float(m.group(1)) == value, f'converter {name}={value}, polyfill {m and m.group(1)}'
        assert 'While waited < SAY_HOLD() &&' in src
        assert SAY_TIMER_HOLD > SAY_HOLD + SAY_START_WAIT - 0.01

    def test_sayline_returns_length_only_no_tail(self):
        """SayLine must NOT add a tail to the value it returns.

        The tail is the engine's End-fragment overhead.  Adding it to the
        return value charged it to the CALLER'S COUNTDOWN, i.e. as silence
        after every line -- and 26 of the 31 audible gaps in the 2026-08-16
        recording handed off to a DIFFERENT actor, for whom the padding buys
        nothing.  It belongs in _IsSpeaking, where only a re-Say on the same
        actor pays it.
        """
        src = open('script_convert/static_scripts/TES4Polyfill.psc',
                   encoding='utf-8').read()
        body = src[src.index('Float Function SayLine('):]
        body = body[:body.index(chr(10) + 'EndFunction')]
        assert 'Return len + tail' not in body
        assert 'Return len' in body
        # and the grace it replaced must be enforced on the speaker instead
        assert 'Variable03' in src, 'the End-grace stamp is gone'
        isspeaking = src[src.index('Bool Function _IsSpeaking('):]
        isspeaking = isspeaking[:isspeaking.index(chr(10) + 'EndFunction')]
        assert 'SAY_GRACE()' in isspeaking, (
            '_IsSpeaking must hold the post-End grace, or a re-Say can be dropped')

    def test_stage_timer_guard_waits_one_pass_at_the_new_stage(self, converter):
        """`GetStage()==N && <timer> <= 0` must not fire the pass stage N arrives.

        The timer is charged by stage N's OWN fragment, and nothing orders that
        charge before the guard is first tested.  The timer's resting state is
        <= 0 (and it goes NEGATIVE whenever a line is dropped), so the guard is
        already satisfied the instant stage N is set.

        Measured 2026-08-16 (temp/chargen_rec_4.log): CharacterGen sat at
        convTimer = -0.076 for four seconds after a dropped line, so
        `GetStage()==16 && convTimer<=0` fired the moment stage 16 arrived.
        SetStage(17) ran, the force-greet took the player into the menu, and
        the Emperor's stage-16 line never played -- INFO 00032B11 is gated on
        `GetStage CharacterGen == 16` and is the only CharGenVoice entry for
        that stage, so at 17 nothing qualifies at all.
        """
        src = ('scn T\n\nfloat convTimer\n\nbegin gamemode\n'
               'if getstage CharacterGen == 16 && convTimer <= 0\n'
               'setstage CharacterGen 17\n'
               'endif\nend\n')
        out = converter.convert_standalone('T', src, 'Quest', 'T')
        guard = [l for l in out.split('\n') if 'GetStage() == 16' in l]
        assert guard, out
        assert 'TES4_LastStage_CharacterGen == 16' in guard[0], guard[0]
        # declared as -1 so the FIRST pass at any stage cannot satisfy it
        assert 'Int TES4_LastStage_CharacterGen = -1' in out
        # and updated at the END of the poll, after every guard above it
        body = out[out.index('Event OnUpdate()'):]
        upd = body.index('TES4_LastStage_CharacterGen = CharacterGen.GetStage()')
        assert upd > body.index('GetStage() == 16'), 'latch updated before the guard'

    def test_one_latch_per_quest_regardless_of_spelling(self, converter):
        """TES4 spells the same quest both ways in one file.

        CharacterGen's own poll uses `characterGen` on some lines and
        `CharacterGen` on others.  Keying the latch on the raw spelling emitted
        TWO variables for one quest, and a guard could compare against the one
        the poll tail never updated -- so the guard would never open and the
        beat would hang.  Papyrus is case-insensitive, so the duplicate
        declarations COMPILED; only an in-game stall would have shown it.
        """
        src = ('scn T\n\nfloat convTimer\n\nbegin gamemode\n'
               'if getstage characterGen == 16 && convTimer <= 0\n'
               'setstage characterGen 17\n'
               'endif\n'
               'if getstage CharacterGen == 45 && convTimer <= 0\n'
               'setstage CharacterGen 46\n'
               'endif\nend\n')
        out = converter.convert_standalone('T', src, 'Quest', 'T')
        decls = [l for l in out.split('\n') if l.startswith('Int TES4_LastStage')]
        assert len(decls) == 1, decls
        updates = [l for l in out.split('\n')
                   if 'TES4_LastStage' in l and '.GetStage()' in l
                   and not l.strip().startswith('If')]
        assert len(updates) == 1, updates
        # both guards must reference that single latch
        guards = [l for l in out.split('\n') if l.strip().startswith('If ')
                  and 'TES4_LastStage' in l]
        assert len(guards) == 2, guards
        name = decls[0].split()[1]
        assert all(name in g for g in guards), guards

    def test_stage_latch_runs_before_an_early_return(self, converter):
        """A pass that leaves by `return` still records the stage (MQ16 60 -> 65 -> 80)."""
        src = ('scn T\n\nfloat timer\nshort setup\n\nbegin gamemode\n'
               'if getstage MQ16 == 65 && timer <= 0\nsetstage MQ16 80\nendif\n'
               'if setup == 0\nreturn\nendif\nset setup to 0\nend\n')
        out = converter.convert_standalone('T', src, 'Quest', 'T')
        lines = [l.strip() for l in out[out.index('Event OnUpdate()'):].split('\n')]
        ret = lines.index('Return', lines.index('If setup == 0'))
        assert lines[ret - 2] == 'TES4_LastStage_MQ16 = MQ16.GetStage()', lines[ret - 3:ret + 1]

    def test_stage_guard_without_a_timer_is_untouched(self, converter):
        """Only the timer-gated shape races; a plain stage test must not change."""
        src = ('scn T\n\nshort x\n\nbegin gamemode\n'
               'if getstage CharacterGen == 16\nset x to 1\nendif\nend\n')
        out = converter.convert_standalone('T', src, 'Quest', 'T')
        assert 'TES4_LastStage' not in out

    def test_sayline_waits_out_another_actors_line(self):
        """A Say issued while ANOTHER actor is mid-line is refused by Skyrim.

        The caller then sits out the whole SAY_START_WAIT and returns 0.0, and
        its poll retries a tick later -- the 2-3s cluster of gaps.  Measured
        2026-08-16: 13 of 17 drops in temp/chargen_rec_5.log had a DIFFERENT
        actor speaking while the dropped actor was silent, because each
        participant's guard is `speaker == N && convTimer <= 0` and convTimer
        counts the AUDIO length, so it reaches zero before the previous
        speaker's End fragment has run.

        Waiting is strictly cheaper than being refused: the wait ends when the
        other line does, a refusal costs the full timeout plus a retry.
        """
        src = open('script_convert/static_scripts/TES4Polyfill.psc',
                   encoding='utf-8').read()
        body = src[src.index('Float Function SayLine('):]
        body = body[:body.index(chr(10) + 'EndFunction')]
        assert '_OtherLineInProgress()' in body, (
            'SayLine must wait out another actor before issuing its Say')
        # the record has to be both SET when a line begins and RELEASED when it
        # ends early, or a skipped line strands the next speaker
        began = src[src.index('Function LineBegan('):]
        began = began[:began.index(chr(10) + 'EndFunction')]
        assert 'Variable07' in began, 'LineBegan must record the game-wide line'
        ended = src[src.index('Function LineEnded('):]
        ended = ended[:ended.index(chr(10) + 'EndFunction')]
        assert 'Variable07", 0.0' in ended, (
            'LineEnded must release the record, or a skipped line stalls the next')

    def test_authored_offset_survives(self, converter):
        converter._property_refs['ThadonRef'] = 'Actor'
        result = conv_lines(converter,
            'set timer to (ThadonRef.Say DeathSpeech01) + 2', 'Quest')
        assert 'TES4Polyfill.SayLine(ThadonRef, DeathSpeech01, 3) + 2' in result

    def test_short_timer_rounds_the_length_up(self, converter):
        """A TES4 `short` holding a Say length truncates in Papyrus; ceil so
        the tail that covers the End fragment's latency survives."""
        converter.sc.var_types['saylen'] = 'Int'
        converter._property_refs['ThadonRef'] = 'Actor'
        result = conv_lines(converter,
            'set saylen to ThadonRef.Say DeathSpeech01', 'Quest')
        assert 'saylen = Math.Ceiling(TES4Polyfill.SayLine(ThadonRef, DeathSpeech01, 3))' in result

    def test_measure_then_deliver_pair_speaks_once(self, converter):
        """Oblivion's `set L to ref.Say T` / `ref.Say T` idiom: SayLine both
        measures and delivers, so the bare delivery is dropped."""
        converter._property_refs['ArmandRef'] = 'Actor'
        src = ('Scriptname T\n\nshort InfoLength\n\nbegin gamemode\n'
               'set InfoLength to ArmandRef.Say TG01Armand1\n'
               'ArmandRef.SayTo Player TG01Armand1\n'
               'end\n')
        joined = converter.convert_standalone('T', src, 'Quest', 'T')
        assert joined.count('SayLine(') == 1
        assert '.Say(' not in joined

    def test_polls_are_suspended_while_the_player_is_in_dialogue(self, converter):
        """TES4 GameMode never ran while a menu was open.  Actor AND quest
        polls skip the pass while the player is in dialogue with anyone (or
        that actor is still speaking the Goodbye line), so a poll cannot
        Say() over a live menu line or fire a stage that sends another actor
        in over it (both measured in game, CharacterGen 42-50)."""
        src = ('scn T\n\nshort x\n\nbegin gamemode\nset x to 1\n'
               'sayto player SomeTopic\nend\n')
        actor = converter.convert_standalone('T', src, 'Actor', 'T')
        body = actor.split('Event OnUpdate()', 1)[1]
        # own dialogue OR any dialogue (Baurus's torch line fired into the
        # player's conversation with the Emperor)
        assert ('If IsInDialogueWithPlayer() || '
                'TES4Polyfill.PlayerIsInDialogue()') in body
        assert body.index('IsInDialogueWithPlayer') < body.index('x = 1')
        # Quest polls are gated too (stage 45->50 fired from the quest poll
        # while the player was still in the Emperor's dialogue and sent
        # Baurus in over it); the countdown pausing in a menu is Oblivion's
        # own behaviour now that SayLine returns real line lengths.
        quest = converter.convert_standalone('T', src, 'Quest', 'T')
        qbody = quest.split('Event OnUpdate()', 1)[1]
        assert 'If TES4Polyfill.PlayerIsInDialogue()' in qbody
        assert 'If IsInDialogueWithPlayer()' not in qbody
        obj = converter.convert_standalone('T', src.replace('sayto player', 'ArmandRef.sayto player'),
                                           'ObjectReference', 'T')
        assert 'If TES4Polyfill.PlayerIsInDialogue()' in obj.split('Event OnUpdate()', 1)[1]
        greets = converter.convert_standalone('T', src.replace('sayto player SomeTopic', 'ArmandRef.StartConversation Player'),
                                              'Quest', 'T')
        assert 'If TES4Polyfill.PlayerIsInDialogue()' in greets.split('Event OnUpdate()', 1)[1]
        # A poll that never speaks is NOT gated: the gate on ~210 quest polls
        # starved the VM (End fragments 11-17s late -> repeats).
        silent = ('scn T\n\nshort x\n\nbegin gamemode\nset x to 1\nend\n')
        for ext in ('Actor', 'Quest'):
            out = converter.convert_standalone('T', silent, ext, 'T')
            assert 'PlayerIsInDialogue' not in out

    def test_the_runtime_dialogue_global_holds_a_speaking_poll(self, converter):
        """A greeting with no fragment stamps no speaker (Kathutet, run 41e), so the
        runtime's TES4DialogueOpen global holds actor and quest polls too."""
        src = 'scn T\n\nshort x\n\nbegin gamemode\nset x to 1\nsayto player SomeTopic\nend\n'
        for ext in ('Actor', 'Quest'):
            out = converter.convert_standalone('T', src, ext, 'T')
            assert 'GlobalVariable Property TES4DialogueOpen Auto' in out
            assert '(TES4DialogueOpen && TES4DialogueOpen.GetValue() > 0)' in out

    def test_a_poll_that_raises_a_message_box_holds_during_dialogue(self, converter):
        """Blade1Script's practice box opened over Jauffre's greeting (run 46a): a MessageBox poll is gated too,
        unless MenuMode work shares the poll."""
        box = ('scn T\n\nshort x\n\nbegin gamemode\nif x == 0\nmessagebox "Learned."\nset x to 1\nendif\nend\n')
        for ext in ('Actor', 'ObjectReference'):
            out = converter.convert_standalone('T', box, ext, 'T')
            assert 'TES4 GameMode did not run while a menu was open' in out
        menu = box + 'begin menumode\nset x to 2\nend\n'
        out = converter.convert_standalone('T', menu, 'ObjectReference', 'T')
        assert 'TES4 GameMode did not run while a menu was open' not in out

    def test_say_driving_script_polls_fast(self, converter):
        """The `T <= 0` guard is what starts the next line, so the poll tick
        is dead air between lines: a script with a timer-Say ticks at 0.15s;
        an ordinary actor script keeps 0.5.

        0.1 for all of them once overloaded the VM and LENGTHENED the gaps,
        but that was measured while SayLine still blocked on two fixed
        Utility.Wait calls and fragments blocked the dispatch path.  With
        those gone the contention is gone too."""
        say = ('scn T\n\nfloat t\n\nbegin gamemode\n'
               'if t <= 0\nset t to Say SomeTopic\nendif\nend\n')
        out = converter.convert_standalone('T', say, 'Actor', 'T')
        assert 'RegisterForSingleUpdate(0.15)' in out
        plain = ('scn T\n\nshort x\n\nbegin gamemode\nset x to 1\nend\n')
        out = converter.convert_standalone('T', plain, 'Actor', 'T')
        assert 'RegisterForSingleUpdate(0.5)' in out

    def test_countdown_and_overrides_are_plain(self, converter):
        """The timer is an ordinary countdown again: no park-safe decrement,
        no guarded override, no beat companion.  TES4 semantics need none of
        them once SayLine returns the length at line START (an override right
        after the Say replaces the length before any countdown, exactly as
        `set convTimer to 12` did in Oblivion)."""
        src = ('Scriptname T\n\nfloat convTimer\n\nbegin gamemode\n'
               'if convTimer > 0\n set convTimer to convTimer - getSecondsPassed\nendif\n'
               'if convTimer <= 0\n set convTimer to Say SomeTopic\n'
               ' set convTimer to 12\n set convTimer to convTimer + 2.5\nendif\n'
               'end\n')
        result = converter.convert_standalone('T', src, 'Actor', 'T')
        assert 'convTimer = convTimer - TES4_SecondsPassed' in result
        assert '_tes4Tick' not in result
        assert 'PendingBeat' not in result
        assert 'convTimer = 12' in result and 'If convTimer <= 0  ; not while' not in result
        assert 'convTimer = convTimer + 2.5' in result


class TestFilterGuardTes4Type:
    def test_guard_kept_when_property_bound_as_tes4_script(self, xref):
        xref.edid_to_formid['cgassassin01ref'] = '00012345'
        xref.record_type['00012345'] = 'ACHR'
        conv = ScriptConverter(xref)
        conv.sc.property_refs['CGAssassin01Ref'] = 'TES4_CGAssassinScript'
        guard = block_filter_guard(conv, 'onhit', 'CGAssassin01Ref')
        assert guard == 'akAggressor == CGAssassin01Ref'


class TestOnHitWithAmmo:
    """OnHit's akSource is the bow, never the arrow: an AMMO filter reads the shooter.

    See: docs/commentary/script_convert.md#onhitwith-ammo
    """

    def test_ammo_filter_tests_the_shooters_equipped_ammo(self, xref):
        """An AMMO filter becomes HitWithAmmo on the aggressor, bound as an Ammo property."""
        xref.edid_to_formid['se02gkbonearrow1'] = '0007E0BF'
        xref.record_type['0007E0BF'] = 'AMMO'
        conv = ScriptConverter(xref)
        guard = block_filter_guard(conv, 'onhitwith', 'SE02GKBoneArrow1')
        assert guard == 'TES4Polyfill.HitWithAmmo(akAggressor, SE02GKBoneArrow1)'
        assert conv.sc.property_refs['SE02GKBoneArrow1'] == 'Ammo'

    def test_weapon_filter_still_tests_the_source(self, xref):
        """A WEAP filter is still the weapon OnHit passes as akSource."""
        xref.edid_to_formid['ironsword'] = '00001234'
        xref.record_type['00001234'] = 'WEAP'
        conv = ScriptConverter(xref)
        assert block_filter_guard(conv, 'onhitwith', 'IronSword') == 'akSource == IronSword'


class TestGameHourFractional:
    """GameHour is a FLOAT global in Skyrim (FormID 0x38, FNAM=102).

    Truncating the read with `as Int` collapsed every hour-boundary window
    (`>= 23.98 || <= 0.02`) into an always-true whole-hour test, so the guarded
    body ran every frame — the Erodans-Kapelle chapel bell and Oblivion's
    BellTowerScript rang continuously instead of once on the hour.
    """

    def test_gamehour_read_is_not_truncated(self, converter):
        assert conv_expr(converter, 'GameHour', 'ObjectReference') \
            == 'GameHour.GetValue()'

    def test_hour_boundary_window_survives(self, converter):
        out = conv_expr(converter,
            '( GameHour >= 23.98 ) || ( GameHour <= 0.02 )', 'ObjectReference')
        assert 'as Int' not in out
        assert '23.98' in out and '0.02' in out

    def test_integer_global_still_truncated(self, xref):
        """A genuinely short global keeps its cast — only floats are exempt."""
        xref.edid_to_formid['myshortglobal'] = '00099001'
        xref.record_type['00099001'] = 'GLOB'
        xref.formid_to_edid['00099001'] = 'MyShortGlobal'
        xref.global_types['myshortglobal'] = 's'
        conv = ScriptConverter(xref)
        assert conv_expr(conv, 'MyShortGlobal', 'ObjectReference') \
            == 'MyShortGlobal.GetValue() as Int'

    def test_float_typed_global_not_truncated(self, xref):
        xref.edid_to_formid['myfloatglobal'] = '00099002'
        xref.record_type['00099002'] = 'GLOB'
        xref.formid_to_edid['00099002'] = 'MyFloatGlobal'
        xref.global_types['myfloatglobal'] = 'f'
        conv = ScriptConverter(xref)
        assert conv_expr(conv, 'MyFloatGlobal', 'ObjectReference') \
            == 'MyFloatGlobal.GetValue()'

    def test_day_count_without_a_record_is_whole_days(self, converter):
        """Nehrim.esm has no GameDaysPassed record; Oblivion.exe makes one that counts whole days."""
        out = conv_expr(converter, 'GameDaysPassed + GameHour / 24', 'ObjectReference')
        assert 'GameDaysPassed.GetValue() as Int' in out
        assert 'GameHour.GetValue() as Int' not in out

    def test_fallout_day_count_keeps_its_fraction(self, converter, monkeypatch):
        """FO3/FNV declare GameDaysPassed float."""
        monkeypatch.setattr(converter, 'fallout_source', True)
        assert conv_expr(converter, 'GameDaysPassed', 'ObjectReference') == 'GameDaysPassed.GetValue()'


class TestEnumActorValues:
    """TES4 stores Aggression/Confidence on 0-100; TES5 defines them as small
    enums (xEdit wbAggressionEnum 0-3, wbConfidenceEnum 0-4).  Writing the raw
    TES4 number is rejected by the engine ("attempt made to set illegal
    value") and leaves the trait UNCHANGED, so every scripted "turn hostile"
    beat silently did nothing.
    """

    def test_aggression_100_becomes_tier(self, converter):
        out = conv_line(converter,
            'SetActorValue Aggression, 100', 'ObjectReference')
        assert 'SetAggression((Self as Actor), 2, (100) as Int,' in out

    def test_low_aggression_fights_enemies_not_bystanders(self, converter):
        """`setav aggression 10` must NOT become "attack neutrals on sight".

        TES4 aggression is half of a per-target rule — attack when
        disposition(actor->target) < aggression - 5 (UESP Oblivion:Aggression).
        10 only beats a disposition below 5, so it means "join this specific
        fight", not "turn on bystanders". TES5 tier 2 attacks Neutrals, and the
        player is a Neutral to most factions, so 10 -> 2 made converted guards
        hostile to the player.

        This is CharacterGen stage 22: the Emperor's guards get
        `setav aggression 10` so they respond to the Mythic Dawn ambush, and
        their disposition toward the player is ~47. Landing them on tier 2 made
        them attack the player from stage 22 on. UESP names the failure mode
        directly: "a guard would attack the whole town if their aggression were
        sufficiently raised."
        """
        out = conv_line(converter,
            'SetActorValue Aggression, 10', 'ObjectReference')
        assert 'SetAggression((Self as Actor), 1,' in out

    def test_high_aggression_still_attacks_on_sight(self, converter):
        """The real "now attack anyone" beats (90/100) must keep tier 2."""
        for value in (70, 90, 100):
            out = conv_line(converter,
                f'SetActorValue Aggression, {value}', 'ObjectReference')
            assert 'SetAggression((Self as Actor), 2,' in out, value

    def test_aggression_five_never_initiates(self, converter):
        """<=5 is Oblivion's "never attack" floor."""
        out = conv_line(converter,
            'SetActorValue Aggression, 5', 'ObjectReference')
        assert 'SetAggression((Self as Actor), 0,' in out

    def test_frenzy_range_attacks_everyone(self, converter):
        """>=106 is Frenzy: attacks anyone, including allies."""
        out = conv_line(converter,
            'SetActorValue Aggression, 110', 'ObjectReference')
        assert 'SetAggression((Self as Actor), 3,' in out

    def test_in_range_value_passes_through(self, converter):
        """An already-legal tier is a deliberate value, not re-bucketed."""
        out = conv_line(converter,
            'SetActorValue Aggression, 0', 'ObjectReference')
        assert 'SetAggression((Self as Actor), 0,' in out

    def test_confidence_write_goes_through_the_polyfill(self, converter):
        """The 0-100 value reaches TES4Polyfill.SetConfidence unscaled.

        See: docs/commentary/script_convert.md#confidence-through-the-polyfill
        """
        out = conv_line(converter, 'SetActorValue Confidence, 80', 'Actor')
        assert out == ('TES4Polyfill.SetConfidence(Self, 80, TES4ConfidenceFaction, '
                       'TES4FleeMarginFaction, TES4ConfidenceFlee, TES4FleeHealthScale)')

    def test_confidence_read_and_mod_round_trip(self, converter):
        """GetAV reads the 0-100 value back; ModAV adds to it (the ULC fish script)."""
        read = conv_line(converter, 'set baseConf to GetAV Confidence', 'Actor')
        mod = conv_line(converter, 'ModAV Confidence fMod', 'Actor')
        current = 'TES4Polyfill.GetConfidence(Self, TES4ConfidenceFaction)'
        assert read == f'baseConf = {current}'
        assert mod == (f'TES4Polyfill.SetConfidence(Self, {current} + (fMod), '
                       'TES4ConfidenceFaction, TES4FleeMarginFaction, TES4ConfidenceFlee, '
                       'TES4FleeHealthScale)')

    def test_non_enum_actor_value_untouched(self, converter):
        out = conv_line(converter,
            'SetActorValue Health, 100', 'ObjectReference')
        assert 'SetActorValue("Health", 100)' in out

    def test_variable_operand_left_alone(self, converter):
        """A non-literal cannot be bucketed at conversion time."""
        conv_out = conv_line(converter,
            'SetActorValue Aggression, myVar', 'ObjectReference')
        assert 'myVar' in conv_out


class TestZeroArgRefReceiver:
    """A zero-argument command's comma-led token (`StopCombat, Player`).

    See: docs/commentary/script_convert.md#comma-argument-is-discarded
    """

    def test_stopcombat_comma_argument_is_discarded(self, converter):
        """Oblivion compiles `StopCombat, Player` as a bare StopCombat on Self."""
        out = conv_line(converter, 'StopCombat, Player', 'ObjectReference')
        assert out == ('TES4Polyfill.EndCombatApproach((Self as Actor), TES4ForceCombatAttackers, '
                       'TES4CombatApproaches)')

    def test_isincombat_comma_receiver_in_comparison(self, converter):
        out = conv_expr(converter, 'IsInCombat, Player == 1', 'ObjectReference')
        assert out == 'Game.GetPlayer().IsInCombat()'

    def test_getdeadcount_prefix_not_split(self, xref):
        """`GetDead` must not match the prefix of `GetDeadCount`."""
        xref.edid_to_formid['narel'] = '00099010'
        xref.record_type['00099010'] = 'NPC_'
        xref.formid_to_edid['00099010'] = 'Narel'
        conv = ScriptConverter(xref)
        out = conv_expr(conv, 'GetDeadCount Narel == 1', 'ObjectReference')
        assert out == 'Narel.GetDeadCount() == 1'

    def test_arg_taking_function_keeps_its_argument(self, xref):
        """GetInFaction takes a real argument — it must NOT be promoted."""
        xref.edid_to_formid['myfaction'] = '00099011'
        xref.record_type['00099011'] = 'FACT'
        xref.formid_to_edid['00099011'] = 'MyFaction'
        conv = ScriptConverter(xref)
        out = conv_expr(conv, 'GetInFaction, MyFaction == 1', 'ObjectReference')
        assert 'MyFaction' in out and 'IsInFaction(' in out


class TestTES4SpeedAttribute:
    """SetAV/GetAV Speed share one baseline so a saved Speed round-trips.

    See: docs/commentary/script_convert.md#speed-write-becomes-speedmult
    """

    @staticmethod
    def _converter(xref):
        """A converter whose graph knows a Speed-33 NPC, the player, and the walk GMSTs."""
        xref.edid_to_formid.update({'ravenref': '0001C001', 'player': '00000007'})
        xref.record_base['0001C001'] = '0001C000'
        xref.record_type.update({'0001C000': 'NPC_', '00000007': 'NPC_'})
        xref.actor_speed.update({'0001C000': 33, '00000007': 40})
        xref.move_gmsts.update({'fmovecharwalkmin': 90.0, 'fmovecharwalkmax': 130.0})
        return ScriptConverter(xref)

    def test_read_and_write_use_the_authored_baseline(self, xref):
        """Raven's saved Speed is his own 33, never the attribute stub."""
        conv = self._converter(xref)
        read = conv_line(conv, 'set x to RavenRef.GetAV Speed', 'ObjectReference')
        write = conv_line(conv, 'RavenRef.SetAV Speed x', 'ObjectReference')
        assert 'GetTES4Speed(' in read and read.endswith(', 33, 90.0, 130.0)')
        assert 'SetTES4Speed(' in write and write.endswith(', x, 33, 90.0, 130.0)')

    def test_player_speed_stays_on_the_walk_formula(self, xref):
        """Player Speed reads and writes share the movement baseline; a Mod adds to it."""
        conv = self._converter(xref)
        out = conv_line(conv, 'set x to player.GetBaseAV Speed', 'ObjectReference')
        assert 'GetTES4Speed(Game.GetPlayer(), 100.0, 90.0, 130.0)' in out
        write = conv_line(conv, 'player.modAV Speed 100', 'ObjectReference')
        assert write.strip() == ('TES4Polyfill.SetTES4Speed(Game.GetPlayer(), TES4Polyfill.GetTES4Speed('
                                 'Game.GetPlayer(), 100.0, 90.0, 130.0) + (100), 100.0, 90.0, 130.0)')

    def test_unknown_subject_writes_its_stat_faction(self, converter):
        """With no actor record to read a walk baseline from, Speed is the stat faction's."""
        assert conv_line(converter, 'OtherRef.SetAV Speed 5', 'ObjectReference').strip() == (
            'TES4_Attributes.WriteActor(OtherRef, TES4AttributeSpeed, TES4PlayerSpeed, 5)')


class TestLocalVariableShadowsPlayer:
    """TES4 scripts may declare `Short Player` as their own flag
    (StartCelleAufzugTriggerZone01Script does).  Rewriting that to
    Game.GetPlayer() produced the un-assignable `Game.GetPlayer() = 1`.
    """

    def test_local_wins_in_value_position(self, converter):
        converter.sc.local_vars = {'player'}
        converter.sc.var_types = {'player': 'Int'}
        assert converter._convert_ref('Player', 'ObjectReference') == 'Player'

    def test_keyword_wins_as_receiver(self, converter):
        """A Short has no methods, so `Player.GetDistance` is the keyword."""
        converter.sc.local_vars = {'player'}
        converter.sc.var_types = {'player': 'Int'}
        assert converter._convert_ref('Player', 'ObjectReference',
                                      as_receiver=True) == 'Game.GetPlayer()'

    def test_keyword_used_when_no_local(self, converter):
        assert converter._convert_ref('Player', 'ObjectReference') \
            == 'Game.GetPlayer()'


class TestEarlyReturnKeepsPolling:
    """TES4 `return` ends only THIS FRAME's GameMode pass — the script runs
    again next frame.  Papyrus OnUpdate is one-shot and self-rescheduling, so:

    * the poll is armed FIRST with a LONG (5s) abort-insurance interval, so a
      RUNTIME ABORT in the body ("Cannot call X on a None object" ends the
      event at that line) cannot kill the poll for the rest of the game;
    * every early `Return` re-arms at the REAL interval itself (115 such
      Returns existed across 96 scripts; MG05RockScript fires one shock bolt
      per tick and used `return` to serialize six);
    * the bottom arm sets the cadence, measured from the END of the pass.

    🛑 The top arm must NOT be the real interval.  RegisterForSingleUpdate
    counts from now, so a top arm at `interval` starts the next pass
    `interval` after this one STARTED; a pass longer than that overlaps
    itself and the pile grows without bound (measured 2026-08-16: 251
    concurrent TES4_MQ01Script.OnUpdate stacks, the whole VM starved).
    """

    SRC = """Scriptname TestEarlyReturn
short foo
float fQuestDelayTime
begin gamemode
if ( foo == 0 )
    return
endif
set foo to 1
End
"""

    def test_quest_script_top_arm_is_long_insurance_only(self, converter):
        out = converter.convert_standalone('T', self.SRC, 'Quest', 'T')
        body = out.split('Event OnUpdate()')[1].split('EndEvent')[0]
        # The 5s insurance arm precedes both the IsRunning() guard and the
        # body, so an abort cannot stop the loop -- but the real interval is
        # never armed from the top.
        assert body.index('RegisterForSingleUpdate(5.0)')             < body.index('IsRunning()')
        assert body.count('RegisterForSingleUpdate(5.0)') == 1
        assert body.lstrip().startswith('RegisterForSingleUpdate(5.0)')

    def test_early_return_re_arms_at_the_real_interval(self, converter):
        """The authored Return re-arms at the real interval and ends the pass; the bottom arm stays."""
        out = converter.convert_standalone('T', self.SRC, 'Quest', 'T')
        body = out.split('Event OnUpdate()')[1].split('EndEvent')[0]
        ret = body.index('Return', body.index('foo == 0'))
        before = [line.strip() for line in body[:ret].rstrip().splitlines()[-2:]]
        arm = 'RegisterForSingleUpdate(TES4Polyfill.QuestDelay(fQuestDelayTime))'
        assert before == [arm, 'TES4_PassAt = 0.0']
        assert body.rstrip().endswith(arm)

    def test_object_script_uses_the_load_gated_form(self, converter):
        """An object/actor script's poll is MEANT to stop on unload, so both
        the insurance arm and the spliced re-arm carry the load gate — not an
        unconditional call that would keep ticking forever."""
        out = converter.convert_standalone('T', self.SRC, 'ObjectReference',
                                           'T')
        body = out.split('Event OnUpdate()')[1].split('EndEvent')[0]
        idx = body.index('Return', body.index('TES4_PassAt = TES4_passNow'))
        before = body[:idx]
        assert before.count('If (TES4Polyfill.SafeGameModeGate(Self)') == 2
        assert 'RegisterForSingleUpdate(5.0)' in before
        assert 'RegisterForSingleUpdate(0.5)' in before

    def test_value_returning_function_untouched(self, converter):
        """`Return <value>` belongs to an OBSE user function, not a GameMode
        early-out, and must not have a poll re-arm spliced in front of it."""
        converter.sc.udf_returns = True
        assert conv_line(converter, 'return', 'Quest') == 'Return TES4_Result'


class TestNoPollFreeze:
    """A poll that never SPEAKS is never frozen: the 2026-08-14 attempt froze
    every poll (Utility.IsInMenuMode / TES4_LastSpeaker) and shifted every
    conversation beat; the 2026-08-16 dialogue gate on every poll starved the
    VM.  Only scripts with a Say/SayTo carry TES4Polyfill.PlayerIsInDialogue
    (see TestSayTimerConversion)."""

    SRC = """Scriptname T
short foo
begin gamemode
set foo to 1
End
"""

    def test_silent_polls_are_not_frozen(self, converter):
        for extends in ('Quest', 'ObjectReference', 'Actor'):
            out = converter.convert_standalone('T', self.SRC, extends, 'T')
            assert 'IsInMenuMode' not in out
            assert 'TES4_LastSpeaker' not in out
            assert 'PlayerIsInDialogue' not in out


class TestChargenMenus:
    """ShowBirthsignMenu/ShowClassMenu → modal Message pages (see
    message_menus.build_chargen_menus).  TES4's menus paused the game and
    scripted scenes depend on that beat: CharacterGen's Emperor carries an
    authored Goodbye at the birthsign point and re-force-greets afterwards —
    a no-op dumped the player into a free-roam gap mid-scene where Baurus's
    pending torch force-greet could steal them."""

    PLAN = {
        'birthsign': {
            'pages': [('TES4Msg_ChargenBirthsign_01', 'Title',
                       ['A', 'B', 'C', 'D', 'E', 'F', 'G', 'H', 'I',
                        'More ...']),
                      ('TES4Msg_ChargenBirthsign_02', 'Title', ['J', 'K'])],
            'actions': [['SpellA'], [], [], [], [], [], [], [], [],
                        ['SpellJ1', 'SpellJ2'], []],
            'choice_global': 'TES4ChargenBirthsignChoice',
        },
    }

    def test_unchosen_class_and_sign_read_the_choice_globals(self, converter):
        """Morroblivion opens each menu only while nothing is chosen: `GetPCIsClass
        CharactergenClass` (the player record's starting class) and
        `GetPlayerBirthsign == 0`. Both read the menus' choice globals, which stay 0
        until a pick; a listed class is its row."""
        converter.chargen_menus = dict(self.PLAN, **{'class': {
            'choice_global': 'TES4ChargenClassChoice', 'start': 'charactergenclass',
            'edid_to_index': {'mage': 2}}})
        assert conv_expr(converter, 'GetPCIsClass CharactergenClass', 'Quest') == \
            '(TES4ChargenClassChoice.GetValueInt() == 0)'
        assert conv_expr(converter, 'player.GetIsClass Mage', 'Quest') == \
            '(TES4ChargenClassChoice.GetValueInt() == 3)'
        assert conv_expr(converter, 'GetPlayerBirthsign == 0', 'Quest') == \
            'TES4ChargenBirthsignChoice.GetValueInt() == 0'
        assert converter._property_refs['TES4ChargenClassChoice'] == 'GlobalVariable'

    def test_runtime_menu_is_asked_first(self, converter):
        """MorrowindRuntime's menu is asked for; the message pages show only when it
        does not answer (-1), and only then does the script grant the spells and
        write the choice -- the runtime did both for its own menu."""
        converter.chargen_menus = self.PLAN
        out = conv_lines(converter, 'ShowBirthsignMenu', 'Quest')
        ask = ('Int TES4_menuPick1 = TES4_Chargen.Ask(TES4ChargenRequest, 2, '
               'TES4ChargenBirthsignChoice)')
        assert ask in out
        branch = out.index('If TES4_menuPick1 == -1')
        assert out.index(ask) < branch < out.index('.Show()')
        assert branch < out.index('AddSpell(SpellA') < out.index('TES4_ChargenMenuBusy = False')
        assert branch < out.index('.SetValue(TES4_menuPick1 + 1)')
        assert converter._property_refs['TES4ChargenRequest'] == 'GlobalVariable'

    def test_player_set_class_opens_the_menu_on_that_class(self, converter):
        """A quiz's `Player.SetClass Mage` writes Mage's row, then asks for the class menu.

        See: docs/commentary/morrowind_runtime.md#a-script-names-the-class
        """
        pages = [('TES4Msg_ChargenClass_01', 'Title', ['Warrior', 'Mage'])]
        converter.chargen_menus = {'class': {
            'pages': pages, 'actions': [[], []], 'choice_global': 'TES4ChargenClassChoice',
            'start': 'charactergenclass', 'edid_to_index': {'mage': 1}}}
        out = conv_lines(converter, 'Player.SetClass Mage', 'Quest')
        ask = 'TES4_Chargen.Ask(TES4ChargenRequest, 1, TES4ChargenClassChoice)'
        assert out.index('TES4ChargenClassChoice.SetValue(2)') < out.index(ask)
        assert 'Ask' not in conv_lines(converter, 'SomeNPC.SetClass Mage', 'Quest')
        assert 'Ask' not in conv_lines(converter, 'Player.SetClass Unlisted', 'Quest')

    def test_menu_emission(self, converter):
        converter.chargen_menus = self.PLAN
        out = conv_lines(converter, 'ShowBirthsignMenu', 'Quest')
        assert 'TES4Msg_ChargenBirthsign_01.Show()' in out
        # page chaining: "More ..." is button 9, global index = 9*page+button
        assert 'If TES4_menuPick1 == 9' in out
        assert '9 + TES4Msg_ChargenBirthsign_02.Show()' in out
        # the chosen sign's spells are granted
        assert 'If TES4_menuPick1 == 0' in out
        assert 'Game.GetPlayer().AddSpell(SpellA, false)' in out
        assert 'ElseIf TES4_menuPick1 == 9' in out
        assert 'Game.GetPlayer().AddSpell(SpellJ1, false)' in out
        # properties minted for VMAD binding
        assert converter._property_refs['TES4Msg_ChargenBirthsign_01'] == 'Message'
        assert converter._property_refs['SpellA'] == 'Spell'

    def test_menu_is_reentrancy_latched(self, converter):
        """Message.Show() parks only its own thread; an OnUpdate tick queued
        behind the open menu re-enters the body while the menu is STILL OPEN
        (the poll re-arms at the top of OnUpdate, so the next tick lands
        0.1s later on another thread).

        That pass must RETURN, not fall through.  TES4's menu was modal to
        the whole GameMode pass: the `setstage 44` on the next source line
        did not run until the player had chosen.  Falling through ran it
        mid-menu, and stage 44's fragment force-greets the Emperor
        (`UrielSeptimRef.evp`) at a player still locked in the menu — the
        greet is consumed with nobody able to receive it, so the menu closes
        onto a silent Emperor and CharacterGen soft-locks.  Verified live
        through the game bridge (2026-08-15): stage 43 advanced to 44
        instantly while the choice global was still 0.
        """
        converter.chargen_menus = self.PLAN
        converter._current_event = 'Event OnUpdate()'
        out = conv_lines(converter, 'ShowBirthsignMenu', 'Quest')
        assert 'If TES4_ChargenMenuBusy' in out
        assert 'TES4_ChargenMenuBusy = True' in out
        assert 'TES4_ChargenMenuBusy = False' in out
        # A latched-out pass returns before reaching the menu...
        assert out.index('If TES4_ChargenMenuBusy') < out.index('Return')
        assert out.index('Return') < out.index('.Show()')
        # ...and the latch is only taken once the guard has passed.
        assert out.index('TES4_ChargenMenuBusy = True') < out.index('.Show()')
        assert converter.sc.uses_chargen_menus

    def test_oneshot_menu_site_falls_through(self, converter):
        """A ONE-SHOT site (quest-stage fragment, OnActivate) must NOT
        Return on a latched-out pass: nothing repeating re-enters it, so the
        latch can only trip on a genuine race, and a Return would DROP the
        authored tail instead of deferring it.  CharacterGen stage 87 puts
        `MQ02.SetStage(20)`, the end-of-chargen topic unlocks and the
        autosave after its class menu — skipping those is worse than showing
        the menu twice."""
        converter.chargen_menus = self.PLAN
        converter._current_event = 'Function Fragment_Stage_0087_Item_0()'
        out = conv_lines(converter, 'ShowBirthsignMenu', 'Quest')
        assert 'If !TES4_ChargenMenuBusy' in out
        assert 'Return' not in out
        assert out.rstrip().endswith('EndIf')
        assert out.index('If !TES4_ChargenMenuBusy') < out.index('.Show()')

    def test_menu_reevaluates_the_dialogue_partner(self, converter):
        """The modal closes the dialogue it opened from (TES4 kept it open),
        so the partner is captured BEFORE Show() and re-evaluates his
        packages AFTER the menu: CharacterGen stage 87's class menu ends
        Baurus's conversation, and his authored `CGBaurusToPlayerB`
        (`GetStage == 87`) re-greets only when his stack is evaluated.
        See docs/commentary/script_convert.md#chargen-menu-reopens-the-dialogue.
        """
        converter.chargen_menus = self.PLAN
        converter._current_event = 'Function Fragment_Stage_0087_Item_0()'
        out = conv_lines(converter, 'ShowBirthsignMenu', 'Quest')
        assert 'Actor TES4_menuPartner1 = TES4Polyfill.DialogueSpeaker()' in out
        assert out.index('DialogueSpeaker()') < out.index('.Show()')
        assert 'TES4_menuPartner1.EvaluatePackage()' in out
        assert (out.index('TES4_ChargenMenuBusy = False')
                < out.index('.EvaluatePackage()'))

    def test_menu_persists_choice_to_global(self, converter):
        """The pick lands in the choice GLOB as index+1 (0 = unchosen) so
        the rewritten GetIsPlayerBirthsign conditions can match it — the
        Emperor's 'Your stars are not mine. Today the <sign>...' line must
        agree with the sign actually picked.  A failed pick (Show() -1)
        must never be persisted: the SetValue is guarded, and the dialogue
        side keeps an ungated fallback line for the unchosen case."""
        plan = {'birthsign': dict(self.PLAN['birthsign'],
                                  choice_global='TES4ChargenBirthsignChoice')}
        converter.chargen_menus = plan
        out = conv_lines(converter, 'ShowBirthsignMenu', 'Quest')
        assert 'TES4ChargenBirthsignChoice.SetValue(TES4_menuPick1 + 1)' in out
        assert out.index('If TES4_menuPick1 >= 0') \
            < out.index('.SetValue(TES4_menuPick1 + 1)')
        assert (converter._property_refs['TES4ChargenBirthsignChoice']
                == 'GlobalVariable')

    def test_page_variable_write_is_mirrored(self, converter):
        """A write to a variable a game's statistics page showed also writes its
        mirror global, which the Statistics tab reads; other writes do not."""
        out = conv_lines(converter, 'set ErothinBankQuest.PlayerKontostand to 5', 'Quest')
        mirror = 'TES4PageStat_ErothinBankQuest_PlayerKontostand'
        assert f'{mirror}.SetValue(' in out
        assert converter._property_refs[mirror] == 'GlobalVariable'
        assert 'TES4PageStat' not in conv_lines(converter, 'set OtherQuest.Value to 5', 'Quest')

    def test_menu_show_retries_on_display_failure(self, converter):
        """Show() returns -1 when the box cannot display (a menu/dialogue
        transition still in flight — this menu opens 0.1s after an
        authored Goodbye closes the conversation).  The emission retries
        briefly instead of swallowing the player's choice."""
        converter.chargen_menus = self.PLAN
        out = conv_lines(converter, 'ShowBirthsignMenu', 'Quest')
        assert 'While TES4_menuPick1 < 0 && TES4_menuRetry1 < 20' in out
        assert 'Utility.Wait(0.5)' in out

    def test_no_plan_stays_noop(self, converter):
        """A plugin without BSGN records keeps the inert conversion."""
        converter.chargen_menus = {}
        out = conv_lines(converter, 'ShowBirthsignMenu', 'Quest')
        assert 'Show()' not in out
        assert ';NE: ShowBirthsignMenu' in out

    def test_pagination_contract(self):
        """Both sides derive identical pages: 13 labels → 9 + More, then 4."""
        from script_convert.message_menus import _paged
        pages = _paged('P_%02d', 'T', [chr(65 + i) for i in range(13)])
        assert len(pages) == 2
        assert pages[0][2][-1] == 'More ...'
        assert len(pages[0][2]) == 10 and len(pages[1][2]) == 4


class TestStartCombatIsForced:
    """TES4 StartCombat forces the fight regardless of aggression, disposition
    or faction relations; Skyrim's native is only a nudge the combat AI drops
    when the actor's Aggression is 0 or the target is not hostile to it
    (CharacterGen stage 74: the aggression-0 final assassin, whose only
    faction the Emperor's faction Friends, must still kill the Emperor).
    TES4Polyfill.ForceCombat supplies the preconditions before the native.
    """

    def test_npc_startcombat_routes_through_forcecombat(self, converter):
        """ForceCombat carries the conversion-owned enemy-faction pair: the
        earlier relationship-rank approach silently no-ops between
        non-unique actors (the final assassin is non-unique), so the pair
        hostility comes from AddToFaction into record-side mutual enemies."""
        src = ('scn T\n\nbegin gamemode\n'
               '\tCGAssassinFinal.startcombat UrielSeptimRef\nend\n')
        out = converter.convert_standalone('T', src, 'Quest', 'T')
        assert ('TES4Polyfill.ForceCombatApproach(' in out
                and 'TES4ForceCombatAttackers, TES4ForceCombatVictims, TES4CombatApproaches)' in out)
        assert '.StartCombat(' not in out
        # faction properties minted for VMAD binding to the import's records
        assert 'Faction Property TES4ForceCombatAttackers Auto' in out
        assert 'Faction Property TES4ForceCombatVictims Auto' in out

    def test_player_attacker_keeps_plain_native(self, converter):
        """The player's combat is player-driven; forcing would brand the
        target the player's archenemy for the rest of the save."""
        src = ('scn T\n\nbegin gamemode\n'
               '\tplayer.startcombat BanditRef\nend\n')
        out = converter.convert_standalone('T', src, 'Quest', 'T')
        assert 'TES4Polyfill.ForceCombatApproach(' not in out
        assert '.StartCombat(' in out

    def test_bare_startcombat_in_a_non_actor_script_casts_self(self, converter):
        """Nehrim's UNUSED MQ33Sarantha02Script (attached to nothing, so it
        extends ObjectReference) does `StartCombat, Player`.  ForceCombat's
        parameter is Actor-typed and Papyrus refuses an ObjectReference there
        (Checker error: cannot convert type ... to type Actor), which took the
        whole plugin's compile pass to 3738/3739."""
        src = ('scn T\n\nbegin gamemode\n'
               '\tStartCombat, Player\nend\n')
        out = converter.convert_standalone('T', src, 'ObjectReference', 'T')
        assert 'TES4Polyfill.ForceCombatApproach((Self as Actor), Game.GetPlayer()' in out
        # An actor script keeps the plain Self
        out = converter.convert_standalone('T', src, 'Actor', 'T')
        assert 'TES4Polyfill.ForceCombatApproach(Self, Game.GetPlayer()' in out

    def test_moddisposition_hostile_idiom_is_forced_too(self, converter):
        """`ModDisposition <npc> -100` is the same "attack now" idiom; toward the
        player the polyfill applies Oblivion's attack rule to the moved rank."""
        src = ('scn T\n\nbegin gamemode\n'
               '\tUngolimRef.ModDisposition player -100\n'
               '\tUngolimRef.ModDisposition GlarthirRef -100\nend\n')
        out = converter.convert_standalone('T', src, 'Quest', 'T')
        assert ('TES4Polyfill.ModDisposition(UngolimRef, (-100) as Int, TES4DispositionFaction, '
                'TES4AggressionFaction, TES4DispositionHostileFaction)') in out
        assert 'TES4Polyfill.ForceCombatApproach(UngolimRef, GlarthirRef' in out

    def test_forcecombat_retargets_an_actor_already_fighting(self):
        """TES4 StartCombat steers an actor already in combat onto the new
        target (SE02's Gatekeeper, one orc at a time); Skyrim's is a no-op once
        the target is in the combat group and StopCombat only takes effect on
        the controller's next update, so ForceCombat stops, waits for combat to
        end, then starts.
        See: docs/commentary/script_convert.md#startcombat-retargets"""
        src = open('script_convert/static_scripts/TES4Polyfill.psc',
                   encoding='utf-8').read()
        body = src[src.index('Function ForceCombatNow('):]
        body = body[:body.index('EndFunction')]
        assert 'GetCombatTarget() != akTarget' in body
        assert body.index('StandDown(akAttacker)') < body.index('StartCombat(akTarget)')
        stand = src[src.index('Function StandDown('):]
        stand = stand[:stand.index('EndFunction')]
        assert stand.index('StopCombat()') < stand.index('While akActor.IsInCombat()')

    def test_startcombat_pairs_after_the_native_and_stopcombat_unpairs(self):
        """Dead actors are skipped; the queue pairs after the forced StartCombat and unpairs before StopCombat.

        See: docs/commentary/script_convert.md#startcombat-approaches-an-undetected-target
        """
        src = open('script_convert/static_scripts/TES4Polyfill.psc', encoding='utf-8').read()
        body = src[src.index('Function ForceCombatNow('):]
        body = body[:body.index('EndFunction')]
        assert 'akAttacker.IsDead() || akTarget.IsDead()' in body.split('\n')[1]
        drain = open('script_convert/static_scripts/TES4_CombatQueue.psc', encoding='utf-8').read()
        drain = drain[drain.index('Event OnUpdate()'):drain.index('EndEvent')]
        assert drain.index('If TES4Polyfill.ForceCombatNow(') < drain.index('Hold(attacker, target)')
        assert drain.index('Release(attacker)') < drain.index('TES4Polyfill.EndCombat(attacker')

    def test_startcombat_and_stopcombat_return_at_once(self):
        """Both queue on the pool, so a script starting a dozen fights keeps its timers (Nehrim's mine exit fire).

        See: docs/commentary/script_convert.md#startcombat-approaches-an-undetected-target
        """
        src = open('script_convert/static_scripts/TES4Polyfill.psc', encoding='utf-8').read()
        for name, push in (('ForceCombatApproach', 'queue.Push(akAttacker, akTarget'),
                           ('EndCombatApproach', 'queue.Push(akActor, None')):
            body = src[src.index(f'Function {name}('):]
            body = body[:body.index('EndFunction')]
            assert push in body and 'StartCombat' not in body and 'StopCombat()' not in body

    def test_same_burst_startcombat_adds_a_target_and_unpairs(self):
        """TES4 StartCombat calls in one frame ADD targets (Nehrim's elevator trolls: Player,
        then Celebro): no stand-down, and the several-target fight leaves its pair.

        See: docs/commentary/script_convert.md#startcombat-adds-targets
        """
        src = open('script_convert/static_scripts/TES4Polyfill.psc', encoding='utf-8').read()
        body = src[src.index('Function ForceCombatNow('):]
        body = body[:body.index('EndFunction')]
        assert 'Bool abAdd = False' in body.split('\n')[0]
        assert '!abAdd && akAttacker.IsInCombat()' in body
        drain = open('script_convert/static_scripts/TES4_CombatQueue.psc', encoding='utf-8').read()
        update = drain[drain.index('Event OnUpdate()'):drain.index('EndEvent')]
        assert 'ForceCombatNow(attacker, target, attackerFaction, victimFaction, adds)' in update
        assert update.index('If adds') < update.index('Release(attacker)') < update.index('Hold(attacker, target)')
        adds = drain[drain.index('Bool Function AddsTarget('):]
        adds = adds[:adds.index('EndFunction')]
        assert 'HeldTargets[n].IsDead()' in adds and 'HeldAt[n] < 1.0' in adds

    def test_two_foes_stopped_together_end_every_fight_against_both(self):
        """A drained stop notes the foe it fought; two foes stopped within a second both get
        StopCombatAlarm (SE02's captain and Gatekeeper), never the player.

        See: docs/commentary/script_convert.md#se02-gatekeeper-killed-by-his-ally
        """
        src = open('script_convert/static_scripts/TES4_CombatQueue.psc', encoding='utf-8').read()
        update = src[src.index('Event OnUpdate()'):src.index('EndEvent')]
        assert (update.index('Actor foe = attacker.GetCombatTarget()')
                < update.index('TES4Polyfill.EndCombat(attacker') < update.index('NoteStop(attacker, foe)'))
        note = src[src.index('Function NoteStop('):]
        note = note[:note.index('EndFunction')]
        assert 'now - StoppedAt[i] < 1.0' in note and 'StoppedFoes[i] == akActor || akFoe == other' in note
        assert 'akActor != player && other != player' in note
        assert 'akActor.StopCombatAlarm()' in note and 'other.StopCombatAlarm()' in note

    def test_a_raised_attacker_calms_down_once_its_targets_are_dead(self):
        """Only an attacker the queue raised from 0, out of combat, all its targets dead, never the player's enemy.

        See: docs/commentary/script_convert.md#a-forced-attacker-calms-down
        """
        src = open('script_convert/static_scripts/TES4_CombatQueue.psc', encoding='utf-8').read()
        update = src[src.index('Event OnUpdate()'):src.index('EndEvent')]
        assert update.index('GetActorValue("Aggression") < 1.0') < update.index('ForceCombatNow(')
        settle = src[src.index('Bool Function SettleRaised('):]
        settle = settle[:settle.index('EndFunction')]
        assert 'owner.IsInCombat() || !FightOver(n)' in settle
        assert settle.index('IsInCombat()') < settle.index('SetActorValue("Aggression", 0)') < settle.index('ClearSlot(n)')
        over = src[src.index('Bool Function FightOver('):]
        over = over[:over.index('EndFunction')]
        assert '0x06E02D' in over and '!SlotTargets[i].IsDead()' in over and 'Return given' in over

    def test_equipitem_equips_only_a_carried_item(self, converter):
        """TES4 EquipItem goes through EquipOwned (no add), lock flag kept, NS variants silent.

        See: docs/commentary/script_convert.md#equipitem-never-adds
        """
        assert conv_line(converter, 'EquipItem SE03ObeliskStaff01 1', 'Actor') == \
            'TES4Polyfill.EquipOwned(Self, SE03ObeliskStaff01, true)'
        assert conv_line(converter, 'BaurusRef.EquipItem CGTorch') == \
            'TES4Polyfill.EquipOwned(BaurusRef, CGTorch, false)'
        assert conv_line(converter, 'player.EquipItemNS SomeSword') == \
            'TES4Polyfill.EquipOwned(Game.GetPlayer(), SomeSword, false, True)'
        src = open('script_convert/static_scripts/TES4Polyfill.psc', encoding='utf-8').read()
        body = src[src.index('Function EquipOwned('):]
        body = body[:body.index('EndFunction')]
        assert 'akActor.GetItemCount(akItem) > 0' in body

    def test_getitemcount_creates_an_untouched_inventory(self, converter):
        """A reference's GetItemCount goes through the polyfill; the player's stays native.

        See: docs/commentary/script_convert.md#getitemcount-untouched-inventory
        """
        assert conv_expr(converter, 'SackRef.GetItemCount Orders < 1') == \
            'TES4Polyfill.GetItemCount(SackRef, Orders) < 1'
        assert conv_expr(converter, 'GetItemCount Gold001 > 0', 'ActiveMagicEffect') == \
            'TES4Polyfill.GetItemCount(GetTargetActor(), Gold001) > 0'
        assert conv_expr(converter, 'player.GetItemCount Gold001 > 0', 'Quest') == \
            'Game.GetPlayer().GetItemCount(Gold001) > 0'
        src = open('script_convert/static_scripts/TES4Polyfill.psc', encoding='utf-8').read()
        body = src[src.index('Int Function GetItemCount('):]
        body = body[:body.index('EndFunction')]
        assert 'akRef.GetItemCount(akRef.GetNthForm(0)) == 0' in body
        assert body.index('AddItem(token, 1, True)') < body.index('RemoveItem(token, 1, True)')

    def test_queue_pair_count_matches_the_importer(self):
        """The queue's fixed pair count is the number of alias pairs the importer writes."""
        from tes5_import.actors.combat_approach import PAIRS
        src = open('script_convert/static_scripts/TES4_CombatQueue.psc', encoding='utf-8').read()
        assert f'Int Property Pairs = {PAIRS} AutoReadOnly' in src
        assert f'new Actor[{PAIRS}]' in src

    def test_forcecombat_never_puts_the_player_in_the_shared_pair(self):
        """A player in TES4ForceCombatVictims makes every forced Attacker (Nehrim's
        ally Celebro, set on the elevator trolls) hostile to them; a fight with
        the player goes through vanilla WIPlayerEnemyFaction instead.
        See: docs/commentary/script_convert.md#forcecombat-player-faction"""
        src = open('script_convert/static_scripts/TES4Polyfill.psc',
                   encoding='utf-8').read()
        body = src[src.index('Function ForceCombatNow('):]
        body = body[:body.index('EndFunction')]
        assert 'GetFormFromFile(0x06E02D, "Skyrim.esm")' in body
        assert 'player.RemoveFromFaction(akVictims)' in body
        assert body.index('akTarget == player') < body.index('akTarget.AddToFaction(akVictims)')


class TestJailIsNotExpulsion:
    """`IsPlayerInJail` (TES4 opcode 0x10AB) means "is the player serving a jail
    sentence".  All four spellings emitted
    TES4CyrodiilCrimeFaction.IsPlayerExpelled() — an unrelated question that is
    never true, since nothing expels the player from the synthesized crime
    faction.  Skyrim has the exact native: vanilla Actor.psc declares
    `bool Function IsArrested() native`, "Is this actor currently arrested?".

    TG00FindThievesGuildScript's stage 10 is the entry point of the whole
    Thieves Guild questline and was gated on this.
    """

    @pytest.mark.parametrize('spelling', [
        'IsPlayerInJail', 'GetPlayerInJail', 'IsPlayerInPrison', 'SentToJail',
    ])
    def test_maps_to_isarrested(self, converter, spelling):
        out = conv_expr(converter, spelling, 'Quest')
        assert out == 'Game.GetPlayer().IsArrested()'
        assert 'Expelled' not in out

    def test_does_not_register_a_crime_faction_property(self, converter):
        conv_expr(converter, 'IsPlayerInJail', 'Quest')
        assert 'TES4CrimeFactions' not in converter.get_property_refs()


class TestScriptAddTopicOpensTheGate:
    """A script `AddTopic X` is the THIRD reveal route for Oblivion's topic
    visibility model, alongside INFO fragments and quest stages.  It emitted an
    inert comment, so 19 gated topics lost that route — including TGGrayFox,
    whose reveal is reading the wanted poster / the mysterious note.
    """

    def test_gated_topic_opens_the_gate_and_names_the_topic(self, converter):
        """The gate opens and MorrowindRuntime hears the display name."""
        converter.topic_reveals = {'tggrayfox': ('TES4Unlock_TGGrayFox', 'Gray Fox')}
        out = conv_line(converter, 'AddTopic TGGrayFox', 'ObjectReference')
        assert out == 'TES4Polyfill.AddTopic(TES4Unlock_TGGrayFox, "Gray Fox")'
        assert converter.get_property_refs()['TES4Unlock_TGGrayFox'] \
            == 'GlobalVariable'

    def test_ungated_topic_still_names_the_topic(self, converter):
        """An ungated topic has no global, but the runtime still learns it."""
        converter.topic_reveals = {'1background': ('', 'Background')}
        out = conv_line(converter, 'AddTopic 1Background', 'ObjectReference')
        assert out == 'TES4Polyfill.AddTopic(None, "Background")'
        assert 'TES4Unlock_' not in str(converter.get_property_refs())

    def test_unknown_topic_stays_inert(self, converter):
        """A topic no DIAL defines emits no call."""
        converter.topic_reveals = {}
        converter._line_comments = []
        out = conv_line(converter, 'AddTopic NoSuchTopic', 'ObjectReference')
        assert 'AddTopic(' not in out


class TestBareMenuModeRuns:
    """A BARE `begin MenuMode` (no menu id) is time-and-inventory bookkeeping
    that Oblivion runs on the frames where GameMode does NOT — wait/sleep and
    inventory.  Commenting it out deleted real logic: MelisandeScript's body
    holds the ONLY `set MS40.cureready to 1` in the plugin, so MS40's
    vampirism cure could never be handed over.  Menu-ID blocks (the MQ01
    stage-blowout case) must still stay inert.
    """

    BARE = """Scriptname TestBareMenu
short flag
begin gamemode
set flag to 1
End
begin MenuMode
set flag to 2
End
"""

    WITH_ID = """Scriptname TestMenuId
short flag
begin gamemode
set flag to 1
End
begin MenuMode 1014
set flag to 2
End
"""

    SLEEP = """Scriptname TestSleepMenu
short flag
begin gamemode
set flag to 1
End
begin MenuMode
if ( isPCSleeping == 1 )
    set flag to 2
endif
End
"""

    def test_bare_body_runs_in_the_update_loop(self, converter):
        out = converter.convert_standalone('T', self.BARE, 'Quest', 'T')
        body = out.split('Event OnUpdate()')[1].split('EndEvent')[0]
        assert 'flag = 2' in body, 'bare MenuMode body must execute'
        assert 'NOT executed' not in out

    def test_menu_id_body_stays_inert(self, converter):
        out = converter.convert_standalone('T', self.WITH_ID, 'Quest', 'T')
        assert 'NOT executed' in out
        body = out.split('Event OnUpdate()')[1].split('EndEvent')[0]
        assert 'flag = 2' not in body

    def test_sleep_idiom_still_routes_to_onsleepstart(self, converter):
        """The isPCSleeping exception must keep its own route, not be
        swallowed by the new bare-block merge."""
        out = converter.convert_standalone('T', self.SLEEP, 'Quest', 'T')
        assert 'TES4_MenuModeSleepBody' in out
        assert 'Event OnSleepStart' in out
        body = out.split('Event OnUpdate()')[1].split('EndEvent')[0]
        assert 'flag = 2' not in body


class TestIsPCAMurdererIsNotZero:
    """IsPCAMurderer takes NO arguments, so it is always read bare — the bare
    fallback returned the literal 0 and the real handler was unreachable dead
    code.  DarkBrotherhoodScript's site is the ONLY trigger for the entire
    Dark Brotherhood questline, so `If 0 == 1` meant it could never begin.
    """

    def test_bare_read_asks_the_crime_faction(self, converter):
        out = conv_line(converter, 'if IsPCAMurderer == 1', 'Quest')
        assert '0 == 1' not in out
        assert 'GetCrimeGoldViolent()' in out
        assert converter.get_property_refs()['TES4CrimeFactions'] \
            == 'FormList'

    def test_uses_the_murder_band_not_any_violence(self, converter):
        """`> 0` is R4-1's ASSAULT test — it would make the player a murderer
        for a bar brawl.  Murder is the 1000-gold band."""
        from script_convert.constants import TES4_MURDER_BOUNTY
        out = conv_line(converter, 'if IsPCAMurderer == 1', 'Quest')
        assert f'>= {TES4_MURDER_BOUNTY}' in out


class TestGetDetectionLevelIsDetection:
    """GetDetectionLevel has the same shape as GetDetected (opcode 0x10B4, 1
    Actor param, "Actor Reference" receiver) and every one of the plugin's 56
    sites is a threshold test (>=2, >=3, ==3) — never a numeric read.  It was
    a flat 0, killing all 7 of Dark04Execution's guard-aggro triggers among
    others.
    """

    def test_receiver_and_argument_swap(self, converter):
        """`Player` converts to Game.GetPlayer(); what matters is that the
        TARGET became the receiver and the OBSERVER the argument."""
        out = conv_line(converter,
            'if GuardRef.GetDetectionLevel Player == 3', 'Quest')
        assert '.IsDetectedBy(GuardRef)' in out, \
            'observer/target must swap, as for GetDetected'
        assert 'GuardRef.IsDetectedBy' not in out

    def test_threshold_is_rescaled_to_the_tes4_range(self, converter):
        """`true as Int` is 1, so a raw Bool would make every `>= 2` / `>= 3`
        site permanently false — trading one dead form for another."""
        for op, num in (('==', 3), ('>=', 2), ('>=', 3)):
            out = conv_line(converter,
                f'if GuardRef.GetDetectionLevel Player {op} {num}', 'Quest')
            assert '* 3)' in out, f'{op} {num} must be rescaled'

    def test_undetected_fails_every_threshold(self):
        """0 must fail ==3, >=2 and >=3; 3 must satisfy all three."""
        for detected, expected in ((False, False), (True, True)):
            val = (1 if detected else 0) * 3
            assert ((val == 3) is expected)
            assert ((val >= 2) is expected)
            assert ((val >= 3) is expected)


class TestPlaySoundPropertyIsNotQuoted:
    """Vanilla writes the EditorID quoted (`PlaySound "AMBBaenlinDeath"`).
    Registering the RAW argument kept the quotes, and safe_property_name
    turned each into an underscore — declaring a second, never-referenced
    `Sound Property _X_ Auto` beside the real one (75 across 23 files).
    """

    def test_quoted_editorid_registers_the_stripped_name(self, converter):
        out = conv_line(converter, 'PlaySound "AMBBaenlinDeath"', 'Quest')
        props = converter.get_property_refs()
        assert 'AMBBaenlinDeath' in props
        assert not [p for p in props if p.startswith('_') and p.endswith('_')]
        assert 'AMBBaenlinDeath.Play(' in out

    def test_unquoted_editorid_still_works(self, converter):
        out = conv_line(converter, 'PlaySound AMBBaenlinMiss', 'Quest')
        assert 'AMBBaenlinMiss' in converter.get_property_refs()
        assert 'AMBBaenlinMiss.Play(' in out


class TestInferExtendsDoesNotBreakBinding:
    """Papyrus binds a script to a form only when the declared base type
    matches, so an `extends Actor` script on a WEAP/ACTI/CONT/DOOR is rejected
    outright ("Unable to bind script X because their base types do not match")
    and never runs.  `_infer_extends` upgraded 88 non-actor scripts that way;
    67 were logged as unbindable in-game.  Four distinct causes, one per test.
    """

    def test_objectreference_shared_call_does_not_upgrade(self):
        """A shared method must not upgrade the 101 scripts calling it."""
        src = 'scn X\n\nbegin gamemode\n\tif getdistance SomeMarker > 500\n\tendif\nend'
        assert ScriptConverter._infer_extends(src, 'ObjectReference') == 'ObjectReference'

    def test_comment_and_string_text_does_not_upgrade(self):
        # `DAMalacathStatueScript` ("...not kill them!"), `SE09AltarScript`
        # (";StartCombat to get the scene rolling"), `ICUmbacanoExitDoorScript`
        # ("; evp the post guards").
        for src in ('scn X\n\nbegin gamemode\n\tMessageBox "do not kill them!"\nend',
                    'scn X\n\nbegin gamemode\n\t;StartCombat to get it rolling\nend',
                    'scn X\n\nbegin gamemode\n\t; evp the post guards\nend'):
            assert ScriptConverter._infer_extends(src, 'ObjectReference') == 'ObjectReference'

    def test_local_named_like_an_actor_function_does_not_upgrade(self):
        # `MS05DreamworldAmuletScript` declares `short isEquipped`; reading or
        # assigning it is not a call.
        src = ('scn X\n\nshort isEquipped\n\nbegin gamemode\n'
               '\tif isEquipped == 1\n\tendif\nend')
        assert ScriptConverter._infer_extends(src, 'ObjectReference') == 'ObjectReference'

    def test_actor_event_body_does_not_upgrade(self):
        # `OnEquipped(Actor akActor)` supplies the subject itself, so an
        # actor-only call inside it says nothing about the script's own type —
        # the `MGBloodwormHelmScript*` helms ride on ARMO records.
        src = ('scn X\n\nBegin OnEquip Player\n\taddspell SomeSpell\nEnd\n'
               'Begin OnUnequip Player\n\tremovespell SomeSpell\nEnd')
        assert ScriptConverter._infer_extends(src, 'ObjectReference') == 'ObjectReference'

    def test_a_genuine_self_acting_actor_call_still_upgrades(self):
        # The upgrade must still fire for its real purpose: `SEShambles2`'s
        # bare `getdead`, `DAPeryiteIlvelScript`'s `setghost`.
        for src in ('scn X\n\nbegin gamemode\n\tif getdead == 1\n\tendif\nend',
                    'scn X\n\nbegin gamemode\n\tsetghost 1\nend'):
            assert ScriptConverter._infer_extends(src, 'ObjectReference') == 'Actor'

    def test_a_script_also_on_a_non_actor_keeps_objectreference(self):
        """FO3 MQ09HoldingCellPresIntercomScript (CREA + TACT): `Look Player` is cast, the type stays bindable."""
        src = 'scn X\nshort x\nBegin GameMode\n\tif x == 1\n\t\tLook Player\n\tendif\nEnd\n'
        conv = ScriptConverter(CrossRefGraph())
        conv.sc.on_object = True
        out = conv.convert_standalone('X', src, 'ObjectReference', 'X')
        assert 'extends ObjectReference' in out
        assert '(Self as Actor).SetLookAt(Game.GetPlayer())' in out

    def test_a_bare_evp_on_a_non_actor_is_cast(self):
        """Nehrim MQ19DachScript (an ACTI): bare `EVP` must cast Self, or the script does not compile."""
        src = 'scn X\nshort x\nBegin GameMode\n\tif x == 1\n\t\tEVP\n\t\tStopLook\n\tendif\nEnd\n'
        conv = ScriptConverter(CrossRefGraph())
        conv.sc.on_object = True
        out = conv.convert_standalone('X', src, 'ObjectReference', 'X')
        assert 'extends ObjectReference' in out
        assert '(Self as Actor).EvaluatePackage()' in out
        assert '(Self as Actor).ClearLookAt()' in out


class TestBareActorCallUsesTheEventActor:
    """Inside an event that hands us the actor it is about, TES4's implicit
    subject for an actor-only call is THAT actor, not the item.  The helms'
    bare `addspell` is cast on the WEARER; `(Self as Actor)` on an ARMO is
    None, so the helm's whole effect was silently lost.
    """

    def test_bare_addspell_in_onequipped_targets_akactor(self, converter):
        converter._current_event = 'Event OnEquipped(Actor akActor)'
        out = conv_line(converter, 'addspell MG15BloodWormHelm25',
                                      'ObjectReference')
        assert out.strip().startswith('akActor.AddSpell(')

    def test_bare_call_outside_an_actor_event_still_casts_self(self, converter):
        converter._current_event = 'Event OnUpdate()'
        out = conv_line(converter, 'addspell MG15BloodWormHelm25',
                                      'ObjectReference')
        assert '(Self as Actor).AddSpell(' in out


class TestSharedScriptUsesTheCommonBaseType:
    """A script attached to BOTH an actor and a non-actor record cannot be
    `Actor` — Papyrus would refuse to bind the non-actor copies.  Oblivion puts
    `NoActivationScript` on a DOOR and an NPC_; scanning for the first actor
    attachment and returning early left every DOOR copy unbound, so the empty
    `OnActivate` that BLOCKS activation never ran on the doors.
    """

    def _graph(self, attachments):
        from script_convert.cross_ref import CrossRefGraph
        g = CrossRefGraph()
        g.script_formid_to_type['00000001'] = 0
        for i, sig in enumerate(attachments):
            rec = f'0000A{i:03d}'
            g.record_type[rec] = sig
            g.record_scri[rec] = '00000001'
        return g

    def test_actor_and_door_share_objectreference(self):
        g = self._graph(['NPC_', 'DOOR'])
        assert g.get_extends_class('00000001') == 'ObjectReference'

    def test_actor_only_still_extends_actor(self):
        g = self._graph(['NPC_', 'CREA'])
        assert g.get_extends_class('00000001') == 'Actor'

    def test_non_actor_only_stays_objectreference(self):
        g = self._graph(['DOOR', 'ACTI'])
        assert g.get_extends_class('00000001') == 'ObjectReference'


class TestGetCurrentAIPackageNumeric:
    """R9-1: `GetCurrentAIPackage == <n>` compared a package TYPE code.

    Skyrim's Actor.GetCurrentPackage() returns the Package form and neither
    vanilla Package.psc nor SKSE exposes its type, so the numeric comparison
    was flattened to the literal 0 — `If (0 == 5)` killed MG17's whole flee
    sequence.  The set of packages an actor can run is fixed at conversion
    time by its own AIPackage list, so the test is reconstructed as a
    disjunction over that actor's packages of the requested type.
    """

    def _graph(self):
        from script_convert.cross_ref import CrossRefGraph
        g = CrossRefGraph()
        # Two Wander (5) packages and one Travel (6) on one actor.
        for fid, edid, ptype in (('0000B001', 'WanderA', 5),
                                 ('0000B002', 'WanderB', 5),
                                 ('0000B003', 'TravelA', 6)):
            g.record_type[fid] = 'PACK'
            g.formid_to_edid[fid] = edid
            g.edid_to_formid[edid.lower()] = fid
            g.pack_type[fid] = ptype
        g.record_type['0000A001'] = 'NPC_'
        g.formid_to_edid['0000A001'] = 'Guard'
        g.edid_to_formid['guard'] = '0000A001'
        g.actor_packages['0000A001'] = ['0000B001', '0000B002', '0000B003']
        # A placed reference onto that base, to exercise the NAME chain.
        g.record_type['0000C001'] = 'ACHR'
        g.formid_to_edid['0000C001'] = 'GuardRef'
        g.edid_to_formid['guardref'] = '0000C001'
        g.record_base['0000C001'] = '0000A001'
        return g

    def test_wander_expands_to_the_actors_wander_packages(self):
        g = self._graph()
        assert g.get_actor_packages_of_type('Guard', 5) == ['WanderA', 'WanderB']

    def test_travel_picks_only_the_travel_package(self):
        g = self._graph()
        assert g.get_actor_packages_of_type('Guard', 6) == ['TravelA']

    def test_placed_reference_follows_the_name_chain(self):
        g = self._graph()
        assert g.get_actor_packages_of_type('GuardRef', 5) == ['WanderA', 'WanderB']

    def test_unknown_actor_returns_empty_so_caller_keeps_the_noop(self):
        g = self._graph()
        assert g.get_actor_packages_of_type('NoSuchActor', 5) == []
        assert g.get_actor_packages_of_type('Guard', 9) == []

    def test_bare_call_resolves_through_the_owning_script(self):
        g = self._graph()
        g.script_formid_to_edid['0000D001'] = 'GuardScript'
        g.record_scri['0000A001'] = '0000D001'
        assert g.get_script_owner_packages_of_type('GuardScript', 5) == [
            'WanderA', 'WanderB']

    def test_equality_emits_an_or_chain(self):
        conv = ScriptConverter(self._graph())
        out = conv.convert_standalone(
            'T', 'scn T\nbegin gamemode\nif Guard.GetCurrentAIPackage == 5\n'
            'set x to 1\nendif\nend', 'Quest', 'T')
        assert 'GetCurrentPackage() == WanderA' in out
        assert 'GetCurrentPackage() == WanderB' in out
        assert '||' in out
        assert '0 == 5' not in out

    def test_inequality_emits_an_and_chain(self):
        conv = ScriptConverter(self._graph())
        out = conv.convert_standalone(
            'T', 'scn T\nbegin gamemode\nif Guard.GetCurrentAIPackage != 5\n'
            'set x to 1\nendif\nend', 'Quest', 'T')
        assert 'GetCurrentPackage() != WanderA' in out
        assert 'GetCurrentPackage() != WanderB' in out
        assert '&&' in out

    def test_a_pack_editorid_comparand_still_converts_directly(self):
        conv = ScriptConverter(self._graph())
        out = conv.convert_standalone(
            'T', 'scn T\nbegin gamemode\nif Guard.GetCurrentAIPackage == WanderA\n'
            'set x to 1\nendif\nend', 'Quest', 'T')
        test = next(line for line in out.splitlines() if 'GetCurrentPackage()' in line)
        assert 'GetCurrentPackage() == WanderA' in test
        assert '||' not in test


class TestPlayerControlsShadow:
    """R9-2: GetPlayerControlsDisabled was the literal 0.

    Skyrim has both WRITERS as natives but no getter.  Flattening the read was
    not inert: MG18Script polls it to sequence Mannimarco's confrontation, so
    `== 1` was permanently false (he never spoke) while `== 0` was permanently
    true (he attacked at once).  The writers now shadow the state into the
    synthesized TES4ControlsDisabled global and the read returns it.
    """

    def test_read_returns_the_global(self, converter):
        out = converter.convert_standalone(
            'T', 'scn T\nbegin gamemode\nif GetPlayerControlsDisabled == 1\n'
            'set x to 1\nendif\nend', 'Quest', 'T')
        assert 'TES4ControlsDisabled.GetValue() == 1' in out
        assert '0 == 1' not in out

    def test_disable_writes_the_shadow(self, converter):
        out = converter.convert_standalone(
            'T', 'scn T\nbegin gamemode\nDisablePlayerControls\nend', 'Quest', 'T')
        assert 'Game.DisablePlayerControls()' in out
        assert 'TES4ControlsDisabled.SetValue(1)' in out

    def test_enable_clears_the_shadow(self, converter):
        out = converter.convert_standalone(
            'T', 'scn T\nbegin gamemode\nEnablePlayerControls\nend', 'Quest', 'T')
        assert 'Game.EnablePlayerControls()' in out
        assert 'TES4ControlsDisabled.SetValue(0)' in out

    def test_writer_declares_the_property_even_without_a_read(self, converter):
        # The only reader (MG18Script) is a DIFFERENT script from the two
        # writers, so the shadow must not be gated on a same-script read.
        out = converter.convert_standalone(
            'T', 'scn T\nbegin gamemode\nDisablePlayerControls\nend', 'Quest', 'T')
        assert 'GlobalVariable Property TES4ControlsDisabled Auto' in out

    def test_a_trailing_source_comment_does_not_strand_the_shadow(self, converter):
        out = converter.convert_standalone(
            'T', 'scn T\nbegin gamemode\nDisablePlayerControls ; cutscene\nend',
            'Quest', 'T')
        lines = [ln.strip() for ln in out.splitlines()]
        i = next(i for i, ln in enumerate(lines)
                 if ln.startswith('Game.DisablePlayerControls()'))
        assert lines[i + 1].startswith('TES4ControlsDisabled.SetValue(1)')

    @pytest.mark.parametrize('line, call', [
        ('DisablePlayerControls 0 0 1',
         'Game.DisablePlayerControls(false, true, false, false, false, false, false)'),
        ('DisablePlayerControls',
         'Game.DisablePlayerControls(true, true, false, false, false, true, false)'),
        ('EnablePlayerControls 1 1 0',
         'Game.EnablePlayerControls(true, false, true, true, true, true, true)'),
    ])
    def test_fallout_flags_pick_the_controls(self, converter, monkeypatch, line, call):
        """FO3 `0 0 1` disables fighting only; it froze the player before the G.O.A.T."""
        monkeypatch.setattr(ScriptConverter, 'fallout_source', True)
        out = converter.convert_standalone(
            'T', f'scn T\nbegin gamemode\n{line}\nend', 'Quest', 'T')
        assert call in out


# ===========================================================================
# Runtime game-setting writes (OBSE SetNumericGameSetting) and fall damage
#
# Skyrim has vanilla Papyrus GMST *readers* but no writer — SKSE's
# Game.SetGameSettingFloat does NOT compile against the vanilla headers this
# pipeline builds with (verified against papyrus.exe: "undefined function
# SetGameSettingFloat", while the getter resolves).  So the settings that have
# a per-actor equivalent go through Actor.ForceActorValue instead.
# ===========================================================================

class TestRuntimeGameSettingWrites:
    _SRC = ('scn T\nfloat orig\n'
            'begin scripteffectstart\n'
            '  set orig to GetGameSetting fJumpHeightMin\n'
            '  SetNumericGameSetting fJumpHeightMin 9000\n'
            'end\n')

    def test_write_becomes_an_actor_value(self, converter):
        out = converter.convert_standalone(
            'T', self._SRC, 'ActiveMagicEffect', 'T')
        assert 'akTarget.ForceActorValue("JumpingBonus", 9000)' in out
        # SKSE-only, does not compile against vanilla headers.
        assert 'SetGameSettingFloat' not in out

    def test_read_uses_the_same_channel_as_the_write(self, converter):
        """The save/restore pattern these scripts use ("remember the old
        value, set a new one, put it back") reads back a number the write
        never changed if the getter still goes to the global GMST."""
        out = converter.convert_standalone(
            'T', self._SRC, 'ActiveMagicEffect', 'T')
        assert 'akTarget.GetActorValue("JumpingBonus")' in out
        assert 'Game.GetGameSettingFloat("fJumpHeightMin")' not in out

    def test_a_setting_with_no_actor_value_keeps_a_visible_marker(self, converter):
        """A call that silently does nothing is the dangerous conversion; a
        marker is the healthy failure (docs/commentary/script_convert.md)."""
        out = converter.convert_standalone(
            'T', 'scn T\nbegin gamemode\nSetNumericGameSetting fNoSuchSetting 5\nend',
            'Quest', 'T')
        assert ';TODO' in out and 'fNoSuchSetting' in out


class TestResetFallDamageTimerIsPaired:
    """ResetFallDamageTimer applies a lasting actor value, so it MUST be undone
    when the effect ends.

    A no-op on one half of a paired on/off command is a latent soft-lock, not a
    cosmetic gap — here it would leave the actor permanently damage-resistant.
    """

    _SRC = ('scn T\n'
            'begin scripteffectupdate\n  ResetFallDamageTimer\nend\n'
            'begin scripteffectfinish\n  Return\nend\n')

    def test_suppression_is_emitted(self, converter):
        out = converter.convert_standalone(
            'T', self._SRC, 'ActiveMagicEffect', 'T')
        assert 'TES4Polyfill.SuppressFallDamage(' in out

    def test_restore_lands_in_the_teardown_event(self, converter):
        out = converter.convert_standalone(
            'T', self._SRC, 'ActiveMagicEffect', 'T')
        lines = [ln.strip() for ln in out.splitlines()]
        start = lines.index('Event OnEffectFinish(Actor akTarget, Actor akCaster)')
        end = lines.index('EndEvent', start)
        assert any('TES4Polyfill.RestoreFallDamage(akTarget, TES4NoFallDamage)' in ln
                   for ln in lines[start:end])

    def test_restore_is_synthesized_when_there_is_no_teardown_block(self, converter):
        out = converter.convert_standalone(
            'T', 'scn T\nbegin scripteffectupdate\n  ResetFallDamageTimer\nend\n',
            'ActiveMagicEffect', 'T')
        assert 'Event OnEffectFinish(' in out
        assert 'TES4Polyfill.RestoreFallDamage(akTarget, TES4NoFallDamage)' in out

    def test_an_actor_script_suppresses_its_own_fall(self, converter):
        """A GameMode caller names Self and the spell, never a defaulted player."""
        out = converter.convert_standalone(
            'G', 'scn G\nbegin gamemode\n  ResetFallDamageTimer\nend\n', 'Actor', 'G')
        assert 'TES4Polyfill.SuppressFallDamage(Self, TES4NoFallDamage)' in out
        assert 'Spell Property TES4NoFallDamage Auto' in out

    def test_the_flag_does_not_leak_between_scripts(self, converter):
        """The converter instance is reused across every SCPT in a job."""
        converter.convert_standalone('T', self._SRC, 'ActiveMagicEffect', 'T')
        other = converter.convert_standalone(
            'U', 'scn U\nbegin scripteffectfinish\n  Return\nend\n',
            'ActiveMagicEffect', 'U')
        assert 'RestoreFallDamage' not in other


class TestQuotedEditorIds:
    """Oblivion's parser accepts quotes around any EditorID, and Nehrim's
    authors use them constantly (173 sites).  Left in, the property sanitiser
    turned each quote into an underscore, so `SetStage "MQ01Tate" 20` produced
    the property `_MQ01Tate_` while the SAME script's unquoted
    `GetStage MQ01Tate` produced `MQ01Tate`.  Only the unquoted spelling
    matches an EditorID, so only it was bound in the VMAD — `_MQ01Tate_` stayed
    None and every `_MQ01Tate_.SetStage(...)` threw.  MQ01Tate was stranded at
    stage 15, never reaching the stage 40 that is the only thing starting MQ01,
    so MQ00 could never complete either.
    """

    @pytest.fixture
    def converter(self):
        return ScriptConverter(CrossRefGraph())

    def test_quoted_and_unquoted_name_the_same_property(self, converter):
        quoted = conv_line(converter, 'SetStage "MQ01Tate" 20', 'Quest')
        bare = conv_line(converter, 'SetStage MQ01Tate 20', 'Quest')
        assert quoted == bare == 'TES4Polyfill.SetStage(MQ01Tate, 20)'

    @pytest.mark.parametrize('line,expected', [
        ('if ( GetStage "MQ01Tate" == 15 )', 'If (MQ01Tate.GetStage() == 15)'),
        ('StartQuest "NQ05"', 'NQ05.Start()'),
        ('StopQuest "Charactergen"', 'Charactergen.Stop()'),
    ])
    def test_quest_commands_unquote(self, converter, line, expected):
        assert conv_line(converter, line, 'Quest') == expected

    def test_dotted_member_access_unquotes_both_sides(self, converter):
        """Both sides of a dotted assignment lose their quotes.

        1AlmanachDerBeschwoerungSCN: the TARGET went through
        _convert_ref (mangling the quotes) while the VALUE went through
        _convert_expression (leaving them), emitting unparseable Papyrus.
        """
        out = conv_line(converter,
            'Set "NQ16"."NQ16CountBooksVar" to "NQ16"."NQ16CountBooksVar" +1',
            'Quest')
        assert out == 'NQ16.NQ16CountBooksVar = NQ16.NQ16CountBooksVar + 1'
        assert '"' not in out

    @pytest.mark.parametrize('line', [
        'Message "Ihr habt den Erfolg verdient!"',
        'MessageBox "Ihr habt Punkte erhalten."',
    ])
    def test_real_string_literals_keep_their_quotes(self, converter, line):
        assert '"' in conv_line(converter, line, 'Quest')

    def test_safe_property_name_strips_wrapping_quotes(self):
        assert safe_property_name('"MQ01Tate"') == safe_property_name('MQ01Tate')


class TestPlayerBaseScriptRidesAQuestAlias:
    """A TES4 script on the player's BASE record (NPC_ 0x07) cannot run there
    in Skyrim: the acting player is PlayerRef 0x14 (signature PLYR, so a plugin
    cannot override it), whose base is Skyrim's OWN 0x07 — never the converted
    plugin's shifted copy.  Vanilla hosts player-side logic on a quest's
    PlayerRef reference alias (JailQuestPlayerScript, TutorialPlayerScript;
    71 Skyrim.esm quests force an alias to 0x14), so the script is emitted
    against that alias's base type.  Nehrim's GlobalplayerScript holds the whole
    XP economy AND the only `SetStage MQ00 1`, which starts the main quest.
    """

    _SRC = ('scn GlobalplayerScript\n'
            'short StartQuest\n'
            'begin gamemode\n'
            '  if ( StartQuest == 0 )\n'
            '    SetStage MQ00 1\n'
            '    set StartQuest to -1\n'
            '  endif\n'
            '  set foo to GetLevel\n'
            'end\n')

    @pytest.fixture
    def out(self):
        return ScriptConverter(CrossRefGraph()).convert_standalone(
            'GlobalplayerScript', self._SRC, PLAYER_ALIAS_EXTENDS,
            'GlobalplayerScript')

    def test_extends_reference_alias(self, out):
        assert out.splitlines()[0].startswith(
            f'ScriptName TES4_GlobalplayerScript extends {PLAYER_ALIAS_EXTENDS}')

    def test_the_stage_call_survives(self, out):
        assert 'TES4Polyfill.SetStage(MQ00, 1)' in out

    def test_no_self_as_actor_cast(self, out):
        """`Self` is the ReferenceAlias, so the cast the compiler rejects must
        never be emitted; the alias's filled reference is the subject."""
        assert 'Self as Actor' not in out
        assert 'GetActorReference().GetLevel()' in out

    def test_poll_is_not_load_gated(self, out):
        """The player is always loaded, so the update loop registers
        unconditionally — an Is3DLoaded() gate is for placed objects."""
        assert 'Is3DLoaded' not in out
        assert 'RegisterForSingleUpdate' in out


class TestPlayerIsNeverAScriptTypedProperty:
    """`player`/`playerref` is a converter keyword emitted as
    `Game.GetPlayer()`, never a bound property — even though the player's base
    NPC_ has EditorID "Player" and CAN carry a SCRI.  Typing it made every
    caller declare `TES4_GlobalplayerScript Property Player`, which then failed
    to convert to ObjectReference at each use (242 Nehrim scripts)."""

    def test_get_record_script_type_ignores_the_player(self):
        xref = CrossRefGraph()
        xref.edid_to_formid['player'] = '00000007'
        xref.record_scri['00000007'] = '00004E1A'
        xref.script_formid_to_edid['00004E1A'] = 'GlobalplayerScript'
        assert xref.get_record_script_type('Player') == ''
        assert xref.get_record_script_type('PlayerRef') == ''



class TestGetIsClassReadsTheActorBase:
    """GetPCIsClass/GetIsClass were absent from FUNCTION_MAP entirely, so the
    call survived untranslated and Papyrus parsed `GetPCIsClass
    CharactergenClass` as a bare name after a name — a syntax error that failed
    the WHOLE script.  Morroblivion's fbmwChargenQuestScript is the site, and
    the Chargen-and-Transport start menu imports it, so the compile failure
    took the Imperial City transport NPC down with it.

    Skyrim reads the class off the ActorBase (`ActorBase.GetClass()`); Actor has
    no GetClass() of its own.
    """

    def test_bare_player_read_converts(self, converter):
        out = conv_line(converter, 'if GetPCIsClass CharactergenClass', 'Quest')
        assert 'GetPCIsClass' not in out
        assert 'Game.GetPlayer().GetActorBase().GetClass() == CharactergenClass' in out

    def test_compared_form_converts(self, converter):
        out = conv_line(converter, 'if GetPCIsClass CharactergenClass == 0', 'Quest')
        assert 'GetPCIsClass' not in out
        assert 'GetActorBase().GetClass() == CharactergenClass' in out

    def test_explicit_ref_goes_through_the_actor_base(self, converter):
        out = conv_line(converter, 'if ActorRef.GetIsClass Warrior == 1', 'Quest')
        assert 'GetIsClass' not in out
        assert 'GetActorBase().GetClass() == Warrior' in out

    def test_argument_is_typed_class(self, converter):
        conv_line(converter, 'if GetPCIsClass CharactergenClass', 'Quest')
        assert converter.get_property_refs()['CharactergenClass'] == 'Class'


class TestSvConstructIsAStringLiteral:
    """sv_Construct is the one OBSE string command with an exact Papyrus
    equivalent — it builds a string_var from a literal, and Papyrus String IS
    that literal.  It fell through to the inert ar_/sv_ catch-all, so
    `quizQuestion = sv_Construct "..."` survived as an undefined identifier and
    failed the whole script: Morroblivion's fbmwChargenQuestScript (the class
    quiz), which the Chargen-and-Transport start menu imports.
    """

    def test_literal_passes_through(self, converter):
        out = conv_line(converter, 'set q to sv_Construct "Hello there."', 'Quest')
        assert 'sv_Construct' not in out
        assert '"Hello there."' in out

    def test_destruct_stays_a_no_op(self, converter):
        """Papyrus strings are garbage-collected — there is nothing to free."""
        out = conv_line(converter, 'set q to sv_Destruct', 'Quest')
        assert 'NE: sv_Destruct' in out


class TestMoveToBindsItsDestination:
    """MoveTo's destination is a PLACED REFERENCE that nothing else in the
    script necessarily declares, so the call has to register it as a property.

    `player.moveto` is a COMPOUND FUNCTION_MAP entry, so the `Player.`-prefixed
    form short-cut past the dedicated handler and emitted a bare identifier no
    property backed — the compiler then rejected the whole script.  A plain
    `ref.MoveTo` looked fine, which hid it.  Morroblivion's
    CATChargenAndTransport is the site (`Player.MoveTo CGPlayerStartMarker1`).
    """

    def test_player_prefixed_form_binds_the_target(self, converter):
        out = conv_line(converter, 'Player.MoveTo CGPlayerStartMarker1', 'Quest')
        assert out == 'Game.GetPlayer().MoveTo(CGPlayerStartMarker1)'
        assert converter.get_property_refs()['CGPlayerStartMarker1'] == 'ObjectReference'

    def test_explicit_ref_form_binds_the_target(self, converter):
        out = conv_line(converter, 'fbmwfargothref.moveto mwCGFargothStartMarker', 'Quest')
        assert converter.get_property_refs()['mwCGFargothStartMarker'] == 'ObjectReference'

    def test_space_separated_offsets_survive(self, converter):
        """Oblivion writes the offsets space-separated; comma-splitting glued
        them onto the target name and the call did not parse."""
        out = conv_line(converter, 'ref.MoveTo SomeMarker 0 100 0', 'Quest')
        assert out == 'TES4Polyfill.MoveTo(ref, SomeMarker, 0, 100, 0, TES4Restrained)'

    def test_an_npc_move_keeps_its_restraint(self, converter):
        """A non-player MoveTo goes through the polyfill with the restrained list, which
        SetRestrained fills, so a restrained actor is held again after the move."""
        moved = conv_line(converter, 'ghostRef.MoveTo SomeMarker', 'Quest')
        held = conv_line(converter, 'ghostRef.SetRestrained 1', 'Quest')
        assert moved == 'TES4Polyfill.MoveTo(ghostRef, SomeMarker, 0, 0, 0, TES4Restrained)'
        assert held == 'TES4Polyfill.SetRestrained(ghostRef, true, TES4Restrained)'
        assert converter.get_property_refs()['TES4Restrained'] == 'FormList'

    def test_set_no_rumors_goes_to_tesruntime(self, converter):
        """SetNoRumors has no Papyrus native; it becomes the mod event TESRuntime's no_rumors.cpp handles."""
        out = conv_line(converter, 'FarwilRef.SetNoRumors 0', 'Quest')
        assert out == 'FarwilRef.SendModEvent("TES4SetNoRumors", "", 0)'

    def test_player_target_is_not_a_property(self, converter):
        """`player` is a converter keyword, never a bound property."""
        out = conv_line(converter, 'Player.MoveTo Player', 'Quest')
        assert out == 'Game.GetPlayer().MoveTo(Game.GetPlayer())'
        assert 'Player' not in converter.get_property_refs()


class TestTriggerEntryFires:
    """A converted `begin OnTrigger` must fire on the ENTRY frame too.

    Skyrim does not deliver OnTrigger for a fast crossing -- which is exactly
    what walking over a tripwire or pressure plate is -- so stepping on the
    Vilverin plate ran nothing at all.  Vanilla is unanimous: Tripwire.pex,
    PressurePlate.pex, TrapTriggerBase.pex and TrapTriggerHinge.pex ALL define
    OnTriggerEnter, and vanilla's Tripwire never defines OnTrigger.

    The body stays on OnTrigger (per-frame semantics: Nehrim's Magieverbot
    scripts count their own executions), and a generated OnTriggerEnter
    delegates to it.  BOTH are required -- see docs/commentary/script_convert.md.
    """

    SRC = """scn T
short triggered
begin onTrigger
  set triggered to 1
end
"""

    def test_body_stays_on_the_repeating_event(self, converter):
        out = converter.convert_standalone('T', self.SRC, 'ObjectReference', 'T')
        event = out.split('Event OnTrigger(')[1].split('EndEvent')[0]
        assert 'TES4_OnTriggerBody(akActionRef)' in event
        body = out.split('Function TES4_OnTriggerBody(')[1].split('EndFunction')[0]
        assert 'triggered = 1' in body

    def test_entry_event_is_emitted_and_delegates(self, converter):
        out = converter.convert_standalone('T', self.SRC, 'ObjectReference', 'T')
        assert 'Event OnTriggerEnter(ObjectReference akActionRef)' in out
        entry = out.split('Event OnTriggerEnter(')[1].split('EndEvent')[0]
        assert 'OnTrigger(akActionRef)' in entry

    def test_block_filter_survives_the_delegation(self, converter):
        """The filter guard lives in the body, so every path into it stays filtered."""
        src = "scn T\nshort x\nbegin onTrigger player\n  set x to 1\nend\n"
        out = converter.convert_standalone('T', src, 'ObjectReference', 'T')
        body = out.split('Function TES4_OnTriggerBody(')[1].split('EndFunction')[0]
        assert 'Game.GetPlayer()' in body

    def test_actor_and_mob_variants_also_get_entry(self, converter):
        for block in ('onTriggerActor', 'onTriggerMob'):
            src = f"scn T\nshort x\nbegin {block}\n  set x to 1\nend\n"
            out = converter.convert_standalone('T', src, 'ObjectReference', 'T')
            assert 'Event OnTriggerEnter(' in out, block

    def test_authored_entry_block_is_not_duplicated(self, converter):
        """Papyrus allows one definition per event, so a script that authors
        its own OnTriggerEnter must not also get a generated one."""
        src = ("scn T\nshort x\nbegin onTrigger\n  set x to 1\nend\n"
               "begin onTriggerEnter\n  set x to 2\nend\n")
        out = converter.convert_standalone('T', src, 'ObjectReference', 'T')
        assert out.count('Event OnTriggerEnter(') == 1

    def test_trigger_actor_admits_only_actors(self, converter):
        """OnTriggerActor's body runs only for an actor, not for clutter settling in the zone.

        See: docs/commentary/script_convert.md#block-type-guards
        """
        src = "scn T\nshort x\nbegin onTriggerActor\n  set x to 1\nend\n"
        out = converter.convert_standalone('T', src, 'ObjectReference', 'T')
        body = out.split('Function TES4_OnTriggerBody(')[1].split('EndFunction')[0]
        assert body.split('\n')[1].strip() == 'If akActionRef as Actor'
        assert 'x = 1' in body

    def test_plain_trigger_stays_unguarded(self, converter):
        """A plain OnTrigger fires for any object, as in TES4."""
        out = converter.convert_standalone('T', self.SRC, 'ObjectReference', 'T')
        assert 'as Actor' not in out.split('Function TES4_OnTriggerBody(')[1]


class TestPhysicalTrapDamage:
    """A physical trap's damage lives in TES4's ENGINE, not in its script.

    When an OL_TRAP (layer 14) body struck an actor, Oblivion read the magic
    variables fTrapDamage / fLevelledDamage / fTrapPushBack off the striking
    object's script and applied `fTrapDamage + fLevelledDamage * level` plus
    pushback.  Nothing in the script body says so, which is why converted
    swinging maces and logs connected but dealt ZERO damage.

    Skyrim keeps the layer-14 contact detection but dispatches it as
    OnTrapHitStart and leaves the damage to the script (vanilla
    TrapHitBase.psc -> native ProcessTrapHit).  In-game confirmed 2026-08-09;
    see docs/commentary/script_convert.md.
    """

    # CTrapSwingMace01SCRIPT's shape: armed at 0, 20 on release, 5 after 6s.
    SRC = """scn T
short triggered
float fTrapDamage
float fTrapPushBack
float fLevelledDamage
begin onActivate
  set fTrapDamage to 20
  set fTrapPushBack to 900
  set fLevelledDamage to 1.5
  set triggered to 1
end
"""

    def _handler(self, converter, src=None, extends='ObjectReference'):
        out = converter.convert_standalone('T', src or self.SRC, extends, 'T')
        assert 'Event OnTrapHitStart(' in out, out
        return out.split('Event OnTrapHitStart(')[1].split('EndEvent')[0]

    def test_handler_applies_levelled_damage_via_processtraphit(self, converter):
        body = self._handler(converter)
        assert 'fTrapDamage + fLevelledDamage * victim.GetLevel()' in body
        assert '.ProcessTrapHit(Self, totalDamage, fTrapPushBack,' in body

    def test_variables_are_read_live_not_baked(self, converter):
        """The authored lifecycle (0 while held -> 20 -> 5) only survives if
        the handler reads the properties at hit time.  Baking the literals in
        would arm the trap permanently and ignore the decay."""
        body = self._handler(converter)
        assert '20' not in body and '1.5' not in body, \
            'damage numbers must come from the live properties, not literals'

    def test_unarmed_trap_deals_nothing(self, converter):
        """TES4 leaves the variables at 0 until the trap fires, so brushing a
        held mace must be harmless."""
        body = self._handler(converter)
        assert 'totalDamage <= 0.0' in body
        guard = body.split('totalDamage <= 0.0')[1].split('EndIf')[0]
        assert 'Return' in guard

    def test_non_actor_hits_are_ignored(self, converter):
        body = self._handler(converter)
        assert 'akTarget as Actor' in body
        assert 'victim == None' in body

    def test_flat_only_trap_omits_the_level_term(self, converter):
        """A script declaring fTrapDamage alone must not reference variables
        it never declared -- that would not compile."""
        src = ("scn T\nfloat fTrapDamage\nbegin onActivate\n"
               "  set fTrapDamage to 10\nend\n")
        body = self._handler(converter, src)
        assert 'fLevelledDamage' not in body
        assert 'fTrapPushBack' not in body
        assert 'Float totalDamage = fTrapDamage' in body

    def test_scripts_without_trap_variables_get_no_handler(self, converter):
        src = "scn T\nshort x\nbegin onActivate\n  set x to 1\nend\n"
        out = converter.convert_standalone('T', src, 'ObjectReference', 'T')
        assert 'OnTrapHitStart' not in out

    def test_quest_scripts_get_no_handler(self, converter):
        """OnTrapHitStart is an ObjectReference event; emitting it on a Quest
        script would not compile."""
        out = converter.convert_standalone('T', self.SRC, 'Quest', 'T')
        assert 'OnTrapHitStart' not in out


class TestDestroyDoesNotCancelTheClip:
    """SetDestroyed(1) must not tear down the animation started just above it.

    TES4 pairs `playgroup <grp>` with `setDestroyed 1` on the next line
    (CTrigTripwire01SCRIPT, CTrapLogs01SCRIPT, CTrapCaveIn01SCRIPT).  In
    Oblivion that was harmless -- with no destruction data it only blocked
    re-activation, and Oblivion ships ZERO DEST subrecords.  Skyrim's
    SetDestroyed still RESETS THE REFERENCE'S 3D, killing the
    NiControllerSequence before a frame drew.
    """

    def test_destroy_after_animation_is_deferred(self, converter):
        src = ("scn T\nbegin onActivate\n"
               "  playgroup forward 0\n  setDestroyed 1\nend\n")
        out = converter.convert_standalone('T', src, 'ObjectReference', 'T')
        assert 'TES4Polyfill.DestroyAfterAnimation(Self, TES4DestroyedRefs)' in out
        assert 'TES4Polyfill.SetDestroyed(Self, TES4DestroyedRefs, true)' not in out

    def test_unrelated_destroy_is_left_alone(self, converter):
        """Only the object that was just animated is at risk."""
        src = "scn T\nbegin onActivate\n  setDestroyed 1\nend\n"
        out = converter.convert_standalone('T', src, 'ObjectReference', 'T')
        assert 'DestroyAfterAnimation' not in out

    def test_setdestroyed_zero_is_never_deferred(self, converter):
        """OnReset re-arms the trap; deferring that would be wrong."""
        src = ("scn T\nbegin onActivate\n  playgroup forward 0\nend\n"
               "begin onReset\n  setDestroyed 0\nend\n")
        out = converter.convert_standalone('T', src, 'ObjectReference', 'T')
        assert 'TES4Polyfill.SetDestroyed(Self, TES4DestroyedRefs, false)' in out


class TestGetDestroyedReadsWhatSetDestroyedWrote:
    """TES4's destroyed flag must survive the round trip.

    Skyrim kept ObjectReference.SetDestroyed but ships NO reader for the flag,
    and GetCurrentDestructionStage() reads the unrelated DEST stage system that
    this conversion never writes -- so every `getdestroyed` used to be a read
    that could not become true.  MS48OblivionGateScript's ONLY `setstage ms48
    50` is gated on `getdestroyed == 1`, so the Kvatch quest pinned at stage 10
    after the gate was closed (measured in game 2026-08-27).  Both halves now
    go through the polyfill's TES4DestroyedRefs FormList.
    """

    def test_read_and_write_share_the_formlist(self, converter):
        src = ("scn T\nbegin gamemode\n"
               "  if getdestroyed == 1\n    setDestroyed 0\n"
               "  endif\nend\n")
        out = converter.convert_standalone('T', src, 'ObjectReference', 'T')
        assert 'TES4Polyfill.GetDestroyed(Self, TES4DestroyedRefs)' in out
        assert 'TES4Polyfill.SetDestroyed(Self, TES4DestroyedRefs, false)' in out
        # The dead reads that caused the bug must not come back.
        assert 'GetCurrentDestructionStage' not in out
        assert converter.get_property_refs()['TES4DestroyedRefs'] == 'FormList'

    def test_ref_prefixed_read_uses_the_polyfill(self, converter):
        src = ("scn T\nbegin gamemode\n"
               "  if MS48OblivionGate.getdestroyed == 1\n"
               "    setstage MS48 50\n  endif\nend\n")
        out = converter.convert_standalone('T', src, 'ObjectReference', 'T')
        assert 'TES4Polyfill.GetDestroyed(MS48OblivionGate, TES4DestroyedRefs)' in out
        assert 'GetCurrentDestructionStage' not in out

    def test_gate_close_marks_the_gate_destroyed(self, converter):
        """The engine call that closes a gate feeds the same FormList, which is
        what lets the gate's own `getdestroyed` poll advance the quest, and
        counts Oblivion Gates Shut, as Oblivion.exe's own call did."""
        src = ("scn T\nbegin onActivate\n"
               "  CloseCurrentOblivionGate\nend\n")
        out = converter.convert_standalone('T', src, 'ObjectReference', 'T')
        assert 'TES4Polyfill.CloseCurrentOblivionGate(TES4DestroyedRefs, TES4MiscStat13)' in out
        assert 'GlobalVariable Property TES4MiscStat13 Auto' in out


class TestDisablingAGateStillAdvancesTheQuest:
    """Closing a gate must remove it AND advance the quest.

    Removing a closed gate needs Disable() (SetDestroyed only makes it
    non-interactable), but MS48 and MS94 open their poll with
    `if getdisabled == 1 / return` ABOVE the `getdestroyed` setstage. In
    Oblivion those are independent bits and closing set only destroyed, so the
    preamble never fired for a closed gate. Disabling ours would strand the
    setstage forever -- the measured MS48-at-stage-10 defect. The polyfill
    keeps them independent: a DESTROYED ref never reports as disabled.
    """

    SRC = ("scn T\nbegin gamemode\n"
           "  if getdisabled == 1\n    return\n  endif\n"
           "  if getdestroyed == 1 && getstage MS48 < 50\n"
           "    setstage MS48 50\n  endif\nend\n")

    def test_getdisabled_routes_through_the_polyfill(self, converter):
        out = converter.convert_standalone('T', self.SRC, 'ObjectReference', 'T')
        assert 'TES4Polyfill.GetDisabled(Self, TES4DestroyedRefs)' in out
        # The bare native would let a disabled-but-destroyed gate short-circuit
        # the setstage below it.
        assert 'If IsDisabled()' not in out

    def test_the_destroyed_branch_is_still_reachable(self, converter):
        out = converter.convert_standalone('T', self.SRC, 'ObjectReference', 'T')
        lines = [l.strip() for l in out.splitlines()]
        dis = next(i for i, l in enumerate(lines) if 'GetDisabled(' in l)
        des = next(i for i, l in enumerate(lines) if 'GetDestroyed(' in l)
        # Preamble still comes first (faithful), but it now reads False for a
        # destroyed gate, so the setstage below it can run.
        assert dis < des
        assert 'TES4Polyfill.SetStage(MS48, 50)' in out or 'TES4Polyfill.SetStage(ms48, 50)' in out


class TestBaseItemPropertiesKeepTheirRecordType:
    """An attached TES4 script must not retype a BASE-OBJECT property.

    TES4 attaches scripts to base items freely (mwCWUItemScript rides 195 of
    Morroblivion's clothing records). The converter preferred that script class
    over the record class so cross-script property reads would work -- but the
    VM refuses to bind an `extends ObjectReference` script class to a base
    record, and the property then reads None. From the game's Papyrus log:

        Property fbmwEngravedRingofHealing on script TES4_TIF__013236A5 ...
          cannot be bound because (1B001677) is not the right type
        error: Cannot add None to a container
          [ (00000014)].Actor.RemoveItem() - "<native>"

    So `player.removeitem fbmwEngravedRingofHealing 1` no-oped and the ring
    stayed in the player's inventory after being handed to Fargoth, while the
    quest still advanced (native errors are non-fatal).
    """

    @staticmethod
    def _xref_with_scripted_item(rtype: str):
        x = CrossRefGraph()
        x.formid_to_edid['01001677'] = 'fbmwRing'
        x.edid_to_formid['fbmwring'] = '01001677'
        x.record_type['01001677'] = rtype
        x.record_scri['01001677'] = '01000AAA'
        x.script_formid_to_edid['01000AAA'] = 'mwCWUItemScript'
        return x

    def test_clot_item_property_is_armor_not_the_script_class(self):
        conv = ScriptConverter(self._xref_with_scripted_item('CLOT'))
        src = "scn T\nbegin onActivate\n  player.removeitem fbmwRing 1\nend\n"
        out = conv.convert_standalone('T', src, 'ObjectReference', 'T')
        assert 'Armor Property fbmwRing' in out
        assert 'TES4_mwCWUItemScript Property fbmwRing' not in out

    def test_reference_types_still_take_the_script_class(self):
        """The cross-script access this preference exists for must survive."""
        conv = ScriptConverter(self._xref_with_scripted_item('CONT'))
        src = "scn T\nbegin onActivate\n  player.removeitem fbmwRing 1\nend\n"
        out = conv.convert_standalone('T', src, 'ObjectReference', 'T')
        assert 'TES4_mwCWUItemScript Property fbmwRing' in out


class TestGetInCellSplitsInteriorFromExterior:
    """`GetInCell` must not declare a Cell property for an EXTERIOR cell.

    A Papyrus `Cell` property binds only to an interior -- every one of the 43
    Cell properties in vanilla Skyrim's own scripts names an interior, and none
    names an exterior. Declaring one for an exterior grid cell produced, at
    runtime, "cannot be bound because (...) is not the right type", and the
    property then read None. Measured in one session: 773 such failures, and in
    MS08BoatScript the split was exact -- 44 interior bound, 41 exterior failed.

    Exteriors are still part of the TES4 prefix match, so they must not simply
    be dropped: they are matched by worldspace + grid coordinates instead.
    """

    @staticmethod
    def _xref():
        x = CrossRefGraph()
        # One interior and one exterior in the same prefix family.
        for fid, edid, sig in (('01000001', 'BravilCastleBarracks', 'CELL'),
                               ('01000002', 'BravilBeach01', 'CELL'),
                               ('0100003C', 'Tamriel', 'WRLD')):
            x.formid_to_edid[fid] = edid
            x.edid_to_formid[edid.lower()] = fid
            x.record_type[fid] = sig
        x.cell_geom['01000001'] = (True, '', None, None)
        x.cell_geom['01000002'] = (False, '0100003C', 17, -12)
        return x

    def test_split_separates_the_two(self):
        interior, exterior = self._xref().split_cell_family('Bravil')
        assert interior == ['BravilCastleBarracks']
        assert exterior == [('TES4Tamriel', 17, -12)]

    def test_renamed_worldspace_resolves_to_its_tes4_formid(self):
        """The emitted name must bind back to the TES4 record.

        See: docs/commentary/script_convert.md#worldspace-property-rename
        """
        fid = resolve_property_formid(self._xref(), 'TES4Tamriel')
        assert fid == '0100003C'

    def test_exterior_gets_no_cell_property(self):
        conv = ScriptConverter(self._xref())
        src = ("scn T\nbegin GameMode\n"
               "  if player.GetInCell Bravil == 1\n"
               "    set x to 1\n  endif\nend\n")
        out = conv.convert_standalone('T', src, 'Quest', 'T')
        out += '\n'.join(conv.get_cell_family_helpers())
        assert 'Cell Property BravilCastleBarracks' in out
        assert 'Cell Property BravilBeach01' not in out

    def test_exterior_is_matched_by_grid_instead(self):
        """The worldspace is a DECLARED property, under its converted name.

        Helpers are emitted after the declarations, so registering the ref
        while emitting them would leave an undefined identifier.
        """
        conv = ScriptConverter(self._xref())
        src = ("scn T\nbegin GameMode\n"
               "  if player.GetInCell Bravil == 1\n"
               "    set x to 1\n  endif\nend\n")
        out = conv.convert_standalone('T', src, 'Quest', 'T')
        helpers = '\n'.join(conv.get_cell_family_helpers())
        assert 'WorldSpace Property TES4Tamriel' in out
        assert 'TES4_gx == 17' in helpers and 'TES4_gy == -12' in helpers


class TestWeatherFunctions:
    """Scripted weather drives the REAL converted records now.

    The old stubs (';NE: ... weather not converted') existed because the CLMT
    chain was gated off; with WTHR/CLMT/REGN converted, the Oblivion-gate
    storm scripts must force the converted OblivionStormTamriel.  Signatures
    verified against references/skse64-master/scripts/vanilla/Weather.psc.
    """

    def _convert(self, body):
        conv = ScriptConverter(CrossRefGraph())
        src = f"scn T\nbegin GameMode\n{body}\nend\n"
        return conv.convert_standalone('T', src, 'Quest', 'T')

    def test_forceweather_is_instant_but_never_engine_locked(self):
        """abOverride must be False: Oblivion holds scripted weather by
        re-applying it every GameMode pass, not by an engine lock.  Mapping
        to True let a fast-travel away from an Oblivion gate strand
        OblivionStormTamriel over the whole world forever — the release call
        lives in the same unloaded script's update loop."""
        out = self._convert('  forceweather OblivionStormTamriel 1')
        assert 'OblivionStormTamriel.ForceActive(False)' in out
        assert 'Weather Property OblivionStormTamriel Auto' in out
        assert ';NE:' not in out

    def test_setweather_transitions_naturally_without_lock(self):
        out = self._convert('  setweather OblivionStormTamriel 1')
        assert 'OblivionStormTamriel.SetActive(False, False)' in out

    def test_release_weather_override(self):
        out = self._convert('  ReleaseWeatherOverride')
        assert 'Weather.ReleaseOverride()' in out

    def test_get_is_current_weather_compares_converted_record(self):
        out = self._convert('  if getiscurrentweather OblivionStormTamriel == 0\n'
                            '    set x to 1\n  endif')
        assert 'Weather.GetCurrentWeather() == OblivionStormTamriel' in out
        assert 'Weather Property OblivionStormTamriel Auto' in out


class TestObjRefSharedFunctionsNeverCastToActor:
    """A bare TES4 call to a function that exists on ObjectReference must NOT
    become `(Self as Actor).F()`.

    `(Self as Actor)` on a non-actor reference is **None** at runtime, so the
    call aborts — and Papyrus substitutes 0 for the aborted result rather than
    stopping the script.  That silently INVERTS distance guards: MS48Oblivion-
    GateScript (an ACTI) has TES4 `if getdistance player < 1000`, which became
    `If (Self as Actor).GetDistance(Player) < 1000` -> `0 < 1000` -> always
    true, so the Oblivion gate called `OblivionStormTamriel.ForceActive()`
    every 0.1s while the player transitioned worldspaces
    (crash-2026-08-09-23-34-53, "Cannot call getDistance() on a None object"
    x34 in Papyrus.0.log immediately before the CTD).

    `ACTOR_ONLY_FUNCTIONS` and `OBJREF_SHARED_FUNCTIONS` deliberately
    overlap; every site that consults the first must subtract the second.
    """

    def _convert(self, body, extends='ObjectReference'):
        conv = ScriptConverter(CrossRefGraph())
        src = f"scn T\nbegin GameMode\n{body}\nend\n"
        return conv.convert_standalone('T', src, extends, 'T')

    def test_bare_getdistance_is_not_cast_to_actor(self):
        out = self._convert('  if getdistance player < 1000\n'
                            '    set x to 1\n  endif')
        assert '(Self as Actor).GetDistance' not in out, \
            'cast yields None at runtime -> aborted call -> 0 -> guard inverts'
        assert 'GetDistance(' in out

    def test_every_objref_shared_function_stays_uncast(self):
        """The invariant across the whole overlap, not just getdistance."""
        from script_convert.command_rows import (
            ACTOR_ONLY_FUNCTIONS, OBJREF_SHARED_FUNCTIONS)
        overlap = sorted(ACTOR_ONLY_FUNCTIONS & OBJREF_SHARED_FUNCTIONS)
        assert overlap, 'fixture expects the two sets to overlap'
        for fn in overlap:
            out = self._convert(f'  {fn}')
            assert f'(Self as Actor).{fn}' not in out.lower(), \
                f'{fn} is valid on ObjectReference and must not be cast'

    def test_shared_function_on_topicinfo_gets_a_receiver_not_a_bare_call(self):
        """Removing the bogus `as Actor` must not leave the call receiverless.

        TopicInfo/ActiveMagicEffect have no implicit reference, so a bare
        `AddItem(...)` is `undefined function` at compile time — and an
        uncompilable script takes every script naming its type down with it.
        Route the receiver instead; just don't cast it to Actor.
        """
        conv = ScriptConverter(CrossRefGraph())
        src = "scn T\nbegin GameMode\n  additem gold001 5\nend\n"
        out = conv.convert_standalone('T', src, 'TopicInfo', 'T')
        add = [l.strip() for l in out.splitlines() if 'AddItem' in l]
        assert add, 'AddItem was dropped entirely'
        for line in add:
            assert not line.startswith('AddItem('), \
                f'bare receiverless call will not compile: {line}'
            assert '(Self as Actor).AddItem' not in line, \
                'must not reintroduce the None-yielding cast'


class TestInfoFragmentSkipping:
    """Only INFOs whose fragment DOES something get one.

    The engine BINDS an INFO's fragment script when it selects that line --
    loading and linking the .pex before anything is spoken -- so a fragment
    with no behaviour is a cost paid on the dialogue path itself.  Every INFO
    used to get one (19,278 .pex against vanilla Skyrim's ~5,500).
    """

    def test_a_cut_lines_end_waits_for_its_begin_steps(self):
        """OnEnd of a line cut at once can run while OnBegin is still stepping the counter; it must wait for the
        step, or its `turn still ours` test fails and the hand-off is lost (run 57c, Mankar's 0001F876)."""
        from script_convert import pipeline
        begin = ['Function Fragment_1(ObjectReference akSpeakerRef)', '  MQ.TES4Add_n(1)', 'EndFunction', '']
        end = ['Function Fragment_0(ObjectReference akSpeakerRef)', '  If MQ.n == 3', '    MQ.next = 2', '  EndIf',
               'EndFunction', '']
        out = pipeline._end_watch(begin, end, 5.0)
        assert out.index('  TES4_stepped += 1') > out.index('  MQ.TES4Add_n(1)')
        assert out.index('  While TES4_stepped <= 0 && TES4_waits < 40') < out.index('  If MQ.n == 3')
        assert 'Int TES4_stepped' in out

    def test_a_line_of_several_responses_counts_once(self):
        """Without a menu every response fires OnBegin; only the first may count, or the result runs once for each.

        See: docs/commentary/script_convert.md#one-begin-per-response
        """
        from script_convert import pipeline
        begin = ['Function Fragment_1(ObjectReference akSpeakerRef)', '  TES4_firstSay = own.GetValue() == 0',
                 'EndFunction', '']
        end = ['Function Fragment_0(ObjectReference akSpeakerRef)', '  Player.AddItem(Map, 1)', '  Done()',
               'EndFunction', '']
        out = pipeline._end_watch(begin, end, 95.0, 7)
        again = out.index('  If TES4_pending > 0 && TES4_speaker == akSpeakerRef')
        assert out[again + 1] == '    Return'
        assert again < out.index('  TES4_pending += 1') < out.index('  TES4_firstSay = own.GetValue() == 0')
        assert 'ObjectReference TES4_speaker' in out
        assert not any('TES4_speaker' in line for line in pipeline._end_watch(begin, end, 95.0))

    def _emit(self, tmp_path, rec, say_topics=(), info_reveals=None,
              service_topics=None):
        from script_convert import pipeline
        from script_convert.converter import ScriptConverter
        from script_convert.cross_ref import CrossRefGraph
        saved = ScriptConverter.say_topics
        ScriptConverter.say_topics = set(say_topics)
        stats = pipeline._new_stats()
        try:
            pipeline._info_batch([rec], str(tmp_path), CrossRefGraph(), stats,
                                 info_reveals or {}, service_topics or {})
        finally:
            ScriptConverter.say_topics = saved
        assert not stats['errors'], stats['errors']
        return (tmp_path / f"TES4_TIF__{rec['FormID']}.psc").exists()

    def test_reoffered_say_once_line_runs_its_result_only_the_first_time(self, tmp_path):
        """A say-once greeting re-offered after an early exit must not give its item a second time."""
        own = 'TES4SaidOnce_03C93C'
        rec = {'FormID': '0003C93C', 'ParentDIAL': '000000AA',
               'ResultScript': 'player.additem MQ15Key 1'}
        assert self._emit(tmp_path, rec, info_reveals={0x03C93C: [own]})
        psc = (tmp_path / 'TES4_TIF__0003C93C.psc').read_text()
        assert f'TES4_firstSay = {own}.GetValue() == 0' in psc
        first = psc.index(f'TES4_firstSay = {own}.GetValue() == 0')
        assert first < psc.index(f'{own}.SetValue(1)')
        gate = psc.index('If TES4_firstSay')
        assert gate < psc.index('AddItem') < psc.index('TES4Polyfill.LineEnded')

    def test_plain_player_line_gets_no_fragment(self, tmp_path):
        """A menu line with no result script needs no fragment: the player
        picked it, so no SayLine is waiting on Begin/End timing."""
        assert not self._emit(tmp_path,
                              {'FormID': '00001111', 'ParentDIAL': '000000AA'})

    def test_script_driven_topic_keeps_its_timing_fragment(self, tmp_path):
        """SayLine blocks until OnBegin reports the line started, so a topic a
        script drives via Say/SayTo MUST keep its fragment."""
        assert self._emit(tmp_path,
                          {'FormID': '00002222', 'ParentDIAL': '000000AA'},
                          say_topics={'000000AA'})

    def test_result_script_keeps_its_fragment(self, tmp_path):
        assert self._emit(tmp_path, {'FormID': '00003333',
                                     'ParentDIAL': '000000BB',
                                     'ResultScript': 'set MyQuest.x to 1'})

    def test_comment_only_result_script_is_not_a_reason(self, tmp_path):
        """A result script of nothing but comments produces no code, so the
        fragment would be empty."""
        assert not self._emit(tmp_path, {'FormID': '00004444',
                                         'ParentDIAL': '000000BB',
                                         'ResultScript': '; nothing here\n'})

    def test_unlock_revealer_keeps_its_fragment(self, tmp_path):
        assert self._emit(tmp_path,
                          {'FormID': '00005555', 'ParentDIAL': '000000BB'},
                          info_reveals={0x005555: ['TES4Unlock_Topic']})

    def test_service_topic_keeps_its_fragment(self, tmp_path):
        assert self._emit(tmp_path,
                          {'FormID': '00006666', 'ParentDIAL': '000000CC'},
                          service_topics={'000000CC': 'barter'})

    def test_emitter_and_importer_agree(self):
        """🛑 The .pex emitter and the VMAD writer must never disagree: a flag
        bit with no function behind it makes the engine bind a missing
        function.  Both call info_needs_fragment, so assert it is decisive for
        the same record either side asks about."""
        from script_convert.pipeline import info_needs_fragment
        from script_convert.converter import ScriptConverter
        saved = ScriptConverter.say_topics
        ScriptConverter.say_topics = {'000000AA'}
        try:
            driven = {'FormID': '00007777', 'ParentDIAL': '000000AA'}
            plain = {'FormID': '00008888', 'ParentDIAL': '000000FF'}
            assert info_needs_fragment(driven) is True
            assert info_needs_fragment(plain) is False
        finally:
            ScriptConverter.say_topics = saved


class TestObjectReferenceMethodsDoNotPromoteToActor:
    """A method declared on ObjectReference must never retype its receiver.

    The Imperial City Arena softlocked because `Say` promoted its receiver to
    `Actor`.  Its four announcer speakers (ArenaMatchPlayerRef,
    ArenaGalleryMarkerRef, ICArenaPlayerMarkerRef, ICMonsterFightPlayerRef) are
    XMarker **STAT** refs, so `Actor Property` refused to bind, the property was
    None, and the first call on it aborted the whole announcer function.
    See docs/commentary/script_convert.md.
    """

    def test_say_does_not_promote_receiver(self, converter):
        result = conv_line(converter,
            'ArenaMatchPlayerRef.Say Announcer 1 ArenaMouth 1', 'Quest')
        assert 'ArenaMatchPlayerRef.Say(' in result
        assert converter._property_refs.get('ArenaMatchPlayerRef') != 'Actor'

    def test_say_keeps_existing_objectreference_type(self, converter):
        converter._property_refs['ArenaGalleryMarkerRef'] = 'ObjectReference'
        conv_line(converter, 'ArenaGalleryMarkerRef.Say Announcer', 'Quest')
        assert converter._property_refs['ArenaGalleryMarkerRef'] == 'ObjectReference'

    def test_cast_source_does_not_promote(self, converter):
        result = conv_line(converter,
            'SEHaskillSummonMarker.Cast SummonSpell Player', 'Quest')
        assert '.Cast(SEHaskillSummonMarker' in result
        assert converter._property_refs.get('SEHaskillSummonMarker') != 'Actor'

    def test_pms_subject_does_not_promote(self, converter):
        result = conv_line(converter,
            'SEXedPuzStatue1.pms effectSoulTrap', 'Quest')
        assert '.Play(SEXedPuzStatue1' in result
        assert converter._property_refs.get('SEXedPuzStatue1') != 'Actor'

    def test_getangle_does_not_promote(self, converter):
        result = conv_line(converter,
            'set x to SEXedPuzStatue2.GetAngle Z', 'Quest')
        assert 'SEXedPuzStatue2.GetAngleZ()' in result
        assert converter._property_refs.get('SEXedPuzStatue2') != 'Actor'

    def test_moveto_does_not_promote_subject(self, converter):
        result = conv_line(converter,
            'SEHaskillSummonMarker.MoveTo SEHaskillSummonReturnMarker', 'Quest')
        assert 'TES4Polyfill.MoveTo(SEHaskillSummonMarker,' in result
        assert converter._property_refs.get('SEHaskillSummonMarker') != 'Actor'

    def test_actor_only_call_still_promotes(self, converter):
        """The guard must not disarm genuine Actor-only promotion."""
        conv_line(converter, 'SomeGuardRef.EVP', 'Quest')
        assert converter._property_refs.get('SomeGuardRef') == 'Actor'


class TestQuestStartDoesNotClobberSeededWrites:
    """`Quest.Start()` must not wipe property writes the author seeded first.

    TES4 quest variables persist across StartQuest, so "seed then start" is a
    common authored idiom.  TES5 `Quest.Start()` on a stopped quest re-inits
    its scripts and resets every Auto property, silently erasing the seed.
    This softlocked the Imperial City Arena: `Arena.ReadyMatch = 1` then
    `Arena.Start()` left ReadyMatch at 0, so the announcer never fired.
    See docs/commentary/script_convert.md.
    """

    def _hoist(self, converter, body):
        # `converter` is unused: the hoist moved to `tes5.blocks` when the
        # `__new__(ScriptConverter)` hack that called it from the pipeline was
        # deleted -- it never touched instance state, only three class-level
        # regexes.  The parameter stays so the cases below read unchanged.
        return hoist_quest_start_above_writes(body)

    def test_start_hoisted_above_its_own_writes(self, converter):
        out = self._hoist(converter, [
            '  Arena.ReadyMatch = 1',
            '  Arena.ChorrolMatch = 1',
            '  Arena.Start()',
        ])
        assert out.index('  Arena.Start()') == 0
        assert out[1:] == ['  Arena.ReadyMatch = 1', '  Arena.ChorrolMatch = 1']

    def test_writes_after_start_are_left_alone(self, converter):
        body = ['  Arena.Start()', '  Arena.ReadyMatch = 1']
        assert self._hoist(converter, body) == body

    def test_other_quests_writes_are_not_a_barrier(self, converter):
        out = self._hoist(converter, [
            '  Arena.ReadyMatch = 1',
            '  Other.Something = 2',
            '  Arena.Start()',
        ])
        assert out[0] == '  Arena.Start()'

    def test_unrelated_statement_before_write_is_preserved(self, converter):
        out = self._hoist(converter, [
            '  Game.GetPlayer().RemoveItem(Gold001, 25)',
            '  Spec.BetAmount = 1',
            '  Spec.Start()',
        ])
        assert out[0] == '  Game.GetPlayer().RemoveItem(Gold001, 25)'
        assert out[1] == '  Spec.Start()'
        assert out[2] == '  Spec.BetAmount = 1'

    def test_branch_between_blocks_the_hoist(self, converter):
        body = [
            '  Arena.ReadyMatch = 1',
            '  If (x == 1)',
            '  Arena.Start()',
            '  EndIf',
        ]
        assert self._hoist(converter, body) == body

    def test_start_with_no_preceding_write_is_untouched(self, converter):
        body = ['  DoThing()', '  Arena.Start()']
        assert self._hoist(converter, body) == body

    def test_comparison_is_not_mistaken_for_a_write(self, converter):
        body = ['  If Arena.ReadyMatch == 1', '  Arena.Start()']
        assert self._hoist(converter, body) == body

    def test_quest_script_restarts_keeping_its_variables(self, converter):
        """TES4 kept quest variables across StopQuest/StartQuest; Skyrim's
        Start() resets them, so the Arena re-armed its first, dead opponent."""
        out = converter.convert_standalone(
            'ArenaScript', 'scn ArenaScript\nshort CombatantsKilled\n'
            'float OpenTimer\nbegin gamemode\nend', 'Quest', 'ArenaScript')
        body = out[out.index('Function TES4Start(TES4_ArenaScript akQuest) Global'):]
        assert body.index('Int v0 = akQuest.CombatantsKilled') \
            < body.index('akQuest.Start()') \
            < body.index('akQuest.CombatantsKilled = v0')
        assert 'Float v1 = akQuest.OpenTimer' in body

    def test_restart_restores_only_a_variable_still_at_its_reset_value(self, converter):
        """A stage set by a second caller runs before the write-back ends; its value must stay.

        See: docs/commentary/script_convert.md#setstage-start-keeps-variables
        """
        out = converter.convert_standalone(
            'ArenaScript', 'scn ArenaScript\nshort CombatantsKilled\n'
            'float OpenTimer\nbegin gamemode\nend', 'Quest', 'ArenaScript')
        body = out[out.index('Function TES4Start(TES4_ArenaScript akQuest) Global'):]
        assert body.index('If akQuest.CombatantsKilled == 0') < body.index('akQuest.CombatantsKilled = v0')
        assert 'If akQuest.OpenTimer == 0.0' in body

    def test_setstage_rechecks_alias_packages(self, converter):
        """TES4SetStage sets the stage, then signals the quest's package aliases.

        See: docs/commentary/script_convert.md#setstage-re-evaluates-alias-packages
        """
        out = converter.convert_standalone(
            'ArenaScript', 'scn ArenaScript\nshort n\nbegin gamemode\nend', 'Quest', 'ArenaScript')
        body = out[out.index('Bool Function TES4SetStage('):].split('EndFunction')[0]
        assert body.index('akQuest.SetStage(aiStage)') < body.index('TES4Polyfill.StageSet(akQuest)') \
            < body.index('Return TES4_done')

    def test_polyfill_stage_advance_is_lifted(self):
        """A scriptless quest's `TES4Polyfill.SetStage` is still lifted behind its GetStageDone guard."""
        from script_convert.conversation_sequence import split_stage_advances
        gated, advances = split_stage_advances(['  x = 1', '  TES4Polyfill.SetStage(MQ00, 20)'])
        assert gated == ['  x = 1']
        assert advances == ['  If !MQ00.GetStageDone(20)  ; advance survives a rejected turn',
                            '    TES4Polyfill.SetStage(MQ00, 20)', '  EndIf']

    def test_a_choice_topic_tests_what_its_lines_test(self):
        """An INFO's tested set is the GetQuestVariable conditions of its choice topic's INFOs.

        See: docs/commentary/script_convert.md#choice-gate-writes-run-at-begin
        """
        from script_convert.conversation_sequence import choice_tested_vars
        raw = struct.pack('<BxxxfHxxII', 0, 2.0, 79, 0x36660, 3).hex()
        infos = [{'FormID': '00036666', 'ParentDIAL': '00036600', 'Choice[0]': '00036700'},
                 {'FormID': '00036667', 'ParentDIAL': '00036700', 'Condition[0].Raw': raw}]
        tested = choice_tested_vars(infos, {0x36660: {3: 'ghostTalk'}}, {0x36660: 'MQ09'})
        assert tested == {0x36666: {'MQ09.ghostTalk'}}

    def test_an_added_topic_tests_what_its_lines_test(self):
        """Jayred's Gatekeeper answer adds SE02Gardens, whose lines need SE02.JayredGardens: that write runs at Begin.

        See: docs/commentary/script_convert.md#choice-gate-writes-run-at-begin
        """
        from script_convert.conversation_sequence import choice_tested_vars, split_choice_writes
        raw = struct.pack('<BxxxfHxxII', 0, 1.0, 79, 0x11F9D, 33).hex()
        infos = [{'FormID': '0008E4C8', 'ParentDIAL': '00011F97', 'AddTopicCount': '1', 'AddTopic[0]': '0003E7CF'},
                 {'FormID': '0008E4F7', 'ParentDIAL': '0003E7CF', 'Condition[0].Raw': raw}]
        tested = choice_tested_vars(infos, {0x11F9D: {33: 'JayredGardens'}}, {0x11F9D: 'SE02'})
        assert tested == {0x08E4C8: {'SE02.JayredGardens'}}
        early, rest = split_choice_writes(['  SE02.JayredGardens = 1'], tested[0x08E4C8])
        assert early == ['  SE02.JayredGardens = 1'] and rest == []
        stage = struct.pack('<BxxxfHxxII', 0, 1.0, 59, 0x11F9D, 150).hex()
        infos[1]['Condition[0].Raw'] = stage
        assert choice_tested_vars(infos, {0x11F9D: {33: 'JayredGardens'}}, {0x11F9D: 'SE02'}) == {}

    def test_a_choice_tested_write_moves_to_begin(self):
        """A top-level step of a tested variable moves; one after a read or a return stays.

        See: docs/commentary/script_convert.md#choice-gate-writes-run-at-begin
        """
        from script_convert.conversation_sequence import split_choice_writes
        tested = {'MQ09.ghostTalk'}
        step = '  MQ09.TES4Add_ghostTalk(1)'
        assert split_choice_writes(['  Foo()', step], tested) == ([step], ['  Foo()'])
        read = ['  If MQ09.ghostTalk == 1', '    Foo()', '  EndIf', step]
        assert split_choice_writes(read, tested) == ([], read)
        returned = ['  Return', step]
        assert split_choice_writes(returned, tested) == ([], returned)

    def test_a_stage_set_its_choice_tests_moves_to_begin(self):
        """Burd (MQ10): the greeting sets stage 30 and its choice "Let's go." needs GetStage MQ10 == 30.

        See: docs/commentary/script_convert.md#choice-gate-writes-run-at-begin
        """
        from script_convert.conversation_sequence import choice_tested_vars, split_choice_writes
        raw = struct.pack('<BxxxfHxxII', 0, 30.0, 58, 0x1E72C, 0).hex()
        infos = [{'FormID': '00026EE9', 'ParentDIAL': '000000C8', 'Choice[0]': '0003A83F'},
                 {'FormID': '0003A853', 'ParentDIAL': '0003A83F', 'Condition[0].Raw': raw}]
        tested = choice_tested_vars(infos, {}, {0x1E72C: 'MQ10'})[0x26EE9]
        assert tested == {'stage:mq10'}
        stage = '  TES4_MQ10Script.TES4SetStage(MQ10 as TES4_MQ10Script, 30)'
        assert split_choice_writes([stage], tested) == ([stage], [])
        assert split_choice_writes(['  Foo()', stage], tested) == ([], ['  Foo()', stage])
        other = '  TES4_MQ11Script.TES4SetStage(MQ11 as TES4_MQ11Script, 30)'
        assert split_choice_writes([other], tested) == ([], [other])

    def test_a_said_line_moves_its_topics_global_at_begin(self):
        """MQ11Conversation: Callisto's line sets storyvar 102, which Akarus's next line needs before hers is over.

        See: docs/commentary/script_convert.md#a-said-lines-global-moves-at-begin
        """
        from script_convert.conversation_sequence import begin_tests, split_choice_writes
        gate = struct.pack('<BxxxfHxxII', 0, 102.0, 74, 0x193BA9, 0).hex()
        by_type = {'GLOB': [{'FormID': '00193BA9', 'EditorID': 'storyvar'}],
                   'INFO': [{'FormID': '001D870E', 'ParentDIAL': '001D870C'},
                            {'FormID': '001D870F', 'ParentDIAL': '001D870C', 'Condition[0].Raw': gate}]}
        assert begin_tests(by_type, {}, {}, set()) == {}
        tested = begin_tests(by_type, {}, {}, {'001D870C'})
        assert tested == {0x1D870E: {'global:storyvar'}}
        lines = ['  Storyvar.SetValue(102)', '  EP.SetValue(5)']
        assert split_choice_writes(lines, tested[0x1D870E]) == (lines[:1], lines[1:])

    def test_a_begin_write_of_its_own_gate_waits_for_the_end(self):
        """Sarah (FO3 MQ01): the greeting, gated GetStage MQ01 < 60, sets 60 in its Begin script and offers three
        replies; Skyrim rechecks the line's conditions when it lists them, so the set waits for the End.

        See: docs/commentary/script_convert.md#own-gate-writes-wait-for-the-end
        """
        from script_convert.conversation_sequence import order_writes
        gate = struct.pack('<BxxxfHxxII', 0x80, 60.0, 58, 0x14E87, 0).hex()
        greeting = {'FormID': '000228A0', 'ParentDIAL': '000000C8', 'Choice[0]': '000A6D41',
                    'Condition[0].Raw': gate}
        stage = '  TES4_MQ01Script.TES4SetStage(MQ01 as TES4_MQ01Script, 60)'
        names = {0x14E87: 'MQ01'}
        assert order_writes([stage], ['  Foo()'], set(), greeting, {}, names) == ([], [stage, '  Foo()'])
        assert order_writes([stage], [], {'stage:mq01'}, greeting, {}, names) == ([stage], [])
        plain = {k: v for k, v in greeting.items() if k != 'Choice[0]'}
        assert order_writes([stage], [], set(), plain, {}, names) == ([stage], [])
        open_gate = dict(greeting, **{'Condition[0].Raw': struct.pack('<BxxxfHxxII', 0x80, 40.0, 58, 0x14E87, 0).hex()})
        early = '  TES4_MQ01Script.TES4SetStage(MQ01 as TES4_MQ01Script, 36)'
        assert order_writes([early], [], set(), open_gate, {}, names) == ([early], []), 'a write leaving it open stays'
        done = dict(greeting, **{'Condition[0].Raw': struct.pack('<BxxxfHxxII', 0, 0.0, 59, 0x14E87, 60).hex()})
        assert order_writes([stage], [], set(), done, {}, names) == ([], [stage])

    def test_object_script_has_no_restart(self, converter):
        """Only a quest script is restarted, so only it carries TES4Start."""
        out = converter.convert_standalone(
            'DoorScript', 'scn DoorScript\nshort open\nbegin onactivate\nend',
            'ObjectReference', 'DoorScript')
        assert 'TES4Start' not in out

    def test_startquest_calls_the_quest_scripts_restart(self, xref):
        """StartQuest on a quest with a script goes through its TES4Start."""
        xref.edid_to_formid['arena'] = '0002991F'
        xref.record_scri['0002991F'] = '0002991E'
        xref.script_formid_to_edid['0002991E'] = 'ArenaScript'
        result = conv_line(ScriptConverter(xref), 'StartQuest Arena', 'Quest')
        assert 'TES4_ArenaScript.TES4Start(Arena as TES4_ArenaScript)' in result

    def test_resetinterior_sends_moved_refs_home(self, converter):
        """ResetInterior passes the cell's moved-in references to the polyfill."""
        result = conv_line(converter, 'ResetInterior ArenaMatchCell', 'Quest')
        assert ('TES4Polyfill.ResetInterior(ArenaMatchCell, '
                'TES4Movers_arenamatchcell)') in result

    def test_global_call_on_a_generated_script_survives(self):
        """`TES4_X.TES4Start(...)` names a script, not an undeclared property."""
        from script_convert.pipeline import _comment_dangling
        text = ('Quest Property Arena Auto\n'
                'Function Fragment_0()\n'
                '  TES4_ArenaScript.TES4Start(Arena as TES4_ArenaScript)\n'
                '  fbmwMissing.follownow = 1\n'
                'EndFunction')
        out = _comment_dangling(text).split('\n')
        assert out[2] == '  TES4_ArenaScript.TES4Start(Arena as TES4_ArenaScript)'
        assert out[3].lstrip().startswith(';')

    def test_static_script_call_survives_any_prefix(self, monkeypatch):
        """Nehrim's own scripts are NEHRIM_, but its static scripts stay TES4_."""
        from asset_convert.game_paths import NAMESPACE_ENV, current_namespace, set_namespace
        from script_convert.pipeline import _comment_dangling
        previous = current_namespace()
        monkeypatch.setenv(NAMESPACE_ENV, previous)
        set_namespace('nehrim')
        try:
            out = _comment_dangling('Function F()\n  TES4_Attributes.WriteActor(a, b, c, 1)\n'
                                    'EndFunction')
        finally:
            set_namespace(previous)
        assert out.split('\n')[1] == '  TES4_Attributes.WriteActor(a, b, c, 1)'

    def test_converted_fragment_is_hoisted(self, converter):
        """The emitter itself applies the hoist, not just the function."""
        out = [ln.strip() for ln in converter.convert_fragment(
            'set Arena.ReadyMatch to 1\nStartQuest Arena', 'Quest')]
        assert out.index('Arena.Start()') < out.index('Arena.ReadyMatch = 1')


# ===========================================================================
# TES4 lexer  (script_convert/tes4/lexer.py)
# ===========================================================================

class TestTes4Lexer:
    """The lexer is the foundation of the parse tree: if it loses a token, the
    parser cannot rebuild the statement, so every case here is about NOT
    dropping input rather than about producing a pretty token list."""

    def _kinds(self, src):
        return [(t.kind.name, t.text) for t in tokenize(src)
                if t.kind is not T.EOF]

    def test_trailing_comment_is_kept_as_a_token(self):
        toks = tokenize('short done\t\t; set to 1 when Ob 13 turned on')
        assert toks[-2].kind is T.COMMENT
        assert toks[-2].text == '; set to 1 when Ob 13 turned on'

    def test_comment_mid_expression_does_not_eat_following_lines(self):
        # The whole reason the tree exists: a comment ends at the newline, so
        # a following statement is still tokenised.
        toks = tokenize('if x == 1  ; why\nset y to 2')
        assert any(t.kind is T.IDENT and t.text == 'set' for t in toks)

    def test_member_dot_is_an_operator_not_a_number(self):
        assert self._kinds('BaurusRef.getdisposition player') == [
            ('IDENT', 'BaurusRef'), ('OP', '.'),
            ('IDENT', 'getdisposition'), ('IDENT', 'player')]

    def test_leading_dot_number_is_a_number(self):
        assert self._kinds('set x to .5') == [
            ('IDENT', 'set'), ('IDENT', 'x'), ('IDENT', 'to'), ('NUMBER', '.5')]

    def test_two_char_operators_beat_one_char(self):
        assert self._kinds('if a <= 1 && b != 2') == [
            ('IDENT', 'if'), ('IDENT', 'a'), ('OP', '<='), ('NUMBER', '1'),
            ('OP', '&&'), ('IDENT', 'b'), ('OP', '!='), ('NUMBER', '2')]

    def test_string_literal_keeps_its_quotes_and_spaces(self):
        toks = tokenize('MessageBox "Hello there, friend"')
        assert toks[1].kind is T.STRING
        assert toks[1].text == '"Hello there, friend"'

    def test_semicolon_inside_a_string_is_not_a_comment(self):
        toks = tokenize('MessageBox "a ; b"')
        assert toks[1].text == '"a ; b"'
        assert not any(t.kind is T.COMMENT for t in toks)

    def test_unterminated_string_runs_to_end_of_line(self):
        # Oblivion's compiler accepted this; refusing it would fail a script
        # the source plugin actually ships.
        toks = tokenize('MessageBox "oops\nset x to 1')
        assert toks[1].kind is T.STRING
        assert any(t.kind is T.IDENT and t.text == 'set' for t in toks)

    def test_stray_backtick_does_not_raise(self):
        # MG09Script line 132 ships a bare '`' after `endif` in Oblivion.esm.
        toks = tokenize('endif`')
        assert [t.text for t in toks if t.kind is not T.EOF] == ['endif', '`']

    def test_newlines_are_significant(self):
        toks = tokenize('a\nb')
        assert sum(1 for t in toks if t.kind is T.NEWLINE) == 1

# ===========================================================================
# TES4 parser  (script_convert/tes4/parser.py)
# ===========================================================================

class TestTes4Parser:
    """Verified against every script body in all 10 exports (19,013 bodies):
    zero crashes, and 17 Raw statements total -- all of them authored typos
    (a bare `-----` separator or a `:` where the author meant `;`)."""

    def _block(self, src, btype='gamemode'):
        tree = parse(f'scn X\nbegin {btype}\n{src}\nend\n')
        return tree.blocks[0].body

    def test_block_owns_its_body(self):
        # The whole point of the tree: nesting is structural, so it cannot
        # come out unbalanced and need `_balance_if_endif` to repair it.
        body = self._block('\tif a == 1\n\t\tset b to 2\n\tendif')
        assert len(body) == 1
        assert isinstance(body[0], N.If)
        assert len(body[0].body) == 1
        assert isinstance(body[0].body[0], N.Assign)

    def test_command_absorbs_its_arguments_before_a_comparison(self):
        # `if getstage charactergen == 74` means (getstage charactergen) == 74.
        cond = self._block('\tif getstage charactergen == 74\n\t\tset a to 1\n\tendif')[0].cond
        assert isinstance(cond, N.BinOp) and cond.op == '=='
        assert isinstance(cond.left, N.Call)
        assert cond.left.name == 'getstage'
        assert [a.name for a in cond.left.args] == ['charactergen']

    def test_command_on_both_sides_of_an_operator(self):
        # Absorbing only the leftmost operand silently dropped the right-hand
        # arguments (Knights.esp NDBrellinSCRIPT).
        cond = self._block(
            '\tif getstage ND10 >= 20 && getstage ND10 < 50\n\t\tset a to 1\n\tendif')[0].cond
        assert cond.op == '&&'
        assert isinstance(cond.left.left, N.Call)
        assert isinstance(cond.right.left, N.Call)

    def test_parenthesised_command_call(self):
        cond = self._block(
            '\tif ( GetStageDone ND10 100 == 1 ) && ( Active == 0 )\n'
            '\t\tset a to 1\n\tendif')[0].cond
        assert cond.op == '&&'
        assert isinstance(cond.left.left, N.Call)
        assert len(cond.left.left.args) == 2

    def test_receiver_and_whitespace_separated_args(self):
        stmt = self._block('\tplayer.additem Gold001 100')[0]
        call = stmt.expr
        assert call.name == 'additem'
        assert call.receiver.name == 'player'
        assert len(call.args) == 2

    def test_command_as_a_value_keeps_its_arguments(self):
        # `set t to SayTo BaurusRef, CharGenMain 1` -- Say returns the line
        # duration, which CharacterGen stores in a timer.
        stmt = self._block(
            '\tset CharacterGen.convTimer to SayTo BaurusRef, CharGenMain 1')[0]
        assert isinstance(stmt.value, N.Call)
        assert stmt.value.name == 'SayTo'
        assert len(stmt.value.args) == 3

    def test_quoted_editor_id_receiver_is_unquoted(self):
        # Nehrim writes references quoted; 890 statements were affected.
        call = self._block('\t"NQ15W02TresorRef" . AddItem "Gold001" , 100')[0].expr
        assert call.receiver.name == 'NQ15W02TresorRef'
        assert call.name == 'AddItem'

    def test_quoted_member_on_both_sides_of_an_assignment(self):
        stmt = self._block('\tSet "NQ16"."NQ16CountVar" to "NQ16"."NQ16CountVar" + 1')[0]
        assert stmt.target.owner.name == 'NQ16'
        assert stmt.target.name == 'NQ16CountVar'
        assert stmt.value.left.name == 'NQ16CountVar'

    def test_variables_hoist_out_of_blocks(self):
        tree = parse('scn X\nshort a\nbegin gamemode\nfloat b\nend\n')
        assert [(v.vtype, v.name) for v in tree.variables] == [
            ('short', 'a'), ('float', 'b')]

    def test_duplicate_declaration_is_deduped(self):
        # SE08QuestScript declares PasswallBattleBegin twice; the current
        # converter emits one property, so the parser keeps one.
        tree = parse('scn X\nshort a\nshort a\n')
        assert len(tree.variables) == 1

    def test_digit_leading_script_name(self):
        # `scn 01FlayerBladeScript` lexes as NUMBER + IDENT (31 Nehrim scripts).
        assert parse('scn 01FlayerBladeScript\n').name == '01FlayerBladeScript'

    def test_block_filter_is_preserved(self):
        # The filter RESTRICTS the block; dropping it fires for everyone.
        tree = parse('scn X\nbegin OnHit CGAssassinFinal\n\tkill\nend\n')
        assert tree.blocks[0].btype == 'onhit'
        assert tree.blocks[0].filter == 'CGAssassinFinal'

    def test_elseif_chain_and_else(self):
        body = self._block(
            '\tif a == 1\n\t\tset b to 1\n\telseif a == 2\n\t\tset b to 2\n'
            '\telse\n\t\tset b to 3\n\tendif')
        node = body[0]
        assert len(node.elifs) == 1
        assert len(node.orelse) == 1

    def test_trailing_comment_attaches_to_its_statement(self):
        # A comment on the NODE cannot eat the rest of an expression, which is
        # what `_repair_commented_condition` exists to clean up in the text path.
        stmt = self._block('\tset a to 1  ; why')[0]
        assert stmt.comment == '; why'
        assert isinstance(stmt.value, N.Literal)

    def test_unparseable_line_degrades_to_a_comment_not_a_crash(self):
        # AkarusScript ships a bare `-----` separator with no `;`.  It is not
        # an expression -- emitted as one it became a chain of unary minuses
        # and failed to compile -- so the parser absorbs the authored damage
        # and yields a Comment, keeping the text.
        body = self._block('\t------------------')
        assert isinstance(body[0], N.Comment)
        assert set(body[0].text) <= {';', '-'}

    def test_fragment_mode_parses_a_bare_statement_list(self):
        # An INFO result script has no begin/end -- a parser PARAMETER, not a
        # reason for a second hand-written line loop.
        tree = parse('set a to 1\nplayer.additem Gold001 10\n', Mode.FRAGMENT)
        assert len(tree.body) == 2
        assert not tree.blocks

    def test_negative_argument_without_a_comma(self):
        # `Player.SetFactionRank SEHeretic -1` passes -1; the current
        # converter emits `SetFactionRank(SEHeretic, -1)`.  Treating the `-`
        # as a binary operator silently dropped the number on 229 bodies.
        call = self._block('\tPlayer.SetFactionRank SEHeretic -1')[0].expr
        assert call.name == 'SetFactionRank'
        assert len(call.args) == 2
        assert isinstance(call.args[1], N.Unary)

    def test_negative_argument_after_a_comma(self):
        call = self._block('\trotate z, -30')[0].expr
        assert len(call.args) == 2

    def test_operator_after_a_bare_name_is_not_an_argument(self):
        # `x + 1` on a plain variable must stay arithmetic, not become a
        # call taking `+ 1` as an argument.
        stmt = self._block('\tset a to b + 1')[0]
        assert isinstance(stmt.value, N.BinOp)
        assert stmt.value.op == '+'


# ===========================================================================
# Symbol table  (script_convert/symbols.py)
# ===========================================================================

class TestSymbols:
    """Verified against the generated corpus: 39,590 scripts, 36 recovered
    UDF signatures, 526 TES4Call arguments and 184,608 `Owner.member`
    statements, with ZERO disagreements against the two whole-tree grep
    passes it replaces."""

    def test_obse_call_args_join_across_an_operator(self):
        # `Call GlobalScriptExpGained 30 * ( x - y ), 1, 1, -1` is FOUR
        # arguments; the first is spelled with spaces around the operator.
        # Naive whitespace splitting emitted `TES4Call(30, *, (...), ...)`
        # and a bare `*` is not an expression.
        assert split_call_args('30 * ( x - y ), 1, 1, -1') == [
            '30 * ( x - y )', '1', '1', '-1']

    def test_obse_call_args_keep_a_quoted_filename_whole(self):
        # `IsModLoaded "Voice Overs V002.esp"` became three arguments once and
        # emitted `IsModLoaded("Voice, Overs, V002.esp(")`, which converted to
        # a bare `If True` and fired a warning unconditionally.
        assert split_call_args('"Voice Overs V002.esp"') == [
            '"Voice Overs V002.esp"']

    def test_obse_call_args_treat_a_sign_as_a_new_argument(self):
        # `-` introduces the next argument far more often than it continues
        # this one; the comma form covers subtraction unambiguously.
        assert split_call_args('Foo 1 -1') == ['Foo', '1', '-1']
        assert split_call_args('10, 1, -1') == ['10', '1', '-1']

    def test_obse_call_args_stop_at_a_comment(self):
        assert split_call_args('KnightFollow ; set to 1 to follow') == [
            'KnightFollow']

    def test_digit_leading_editor_id_is_one_identifier(self):
        # `01FlayerBladeScript`, `1TrapFireMineWorldRef` -- splitting the digit
        # run off turned one argument into two on 709 Nehrim argument tails.
        assert split_call_args('01FlayerBladeScript') == ['01FlayerBladeScript']
        assert [t.text for t in tokenize('1TrapFireMineWorldRef')
                if t.kind is T.IDENT] == ['1TrapFireMineWorldRef']

    def test_number_is_still_a_number(self):
        assert [t.kind.name for t in tokenize('100') if t.kind is not T.EOF] \
            == ['NUMBER']
        assert [t.kind.name for t in tokenize('1.5') if t.kind is not T.EOF] \
            == ['NUMBER']

    def test_non_ascii_identifier(self):
        # Nehrim is German: `MQ32Spiegelsch<umlaut>ssel01SCN` is one EditorID,
        # and an ASCII-only character class tore it into three tokens.
        name = 'MQ32Spiegelsch\u00fcssel01SCN'
        assert [t.text for t in tokenize(name) if t.kind is T.IDENT] == [name]

    def test_split_param_names(self):
        # `begin Function{...}` accepts commas, whitespace, or a mix.
        assert split_param_names('{ a, b, c }') == ['a', 'b', 'c']
        assert split_param_names('{ refRuneSpell levelRequired}') == [
            'refRuneSpell', 'levelRequired']
        assert split_param_names('{ }') == []

    def test_split_trailing_comment_respects_strings(self):
        assert split_trailing_comment('a == 1  ; why') == ('a == 1', '; why')
        assert split_trailing_comment('MessageBox "a ; b"') == (
            'MessageBox "a ; b"', '')

    def test_is_self_contained_detects_a_truncated_condition(self):
        # This is what tells a condition EATEN by a mid-expression comment
        # from one that merely carries an ordinary trailing comment.
        # Blanket-rewriting the latter to `True` silently deleted real guards.
        assert is_self_contained('(x == 1)')
        assert is_self_contained('a && b')
        assert not is_self_contained('(False ')      # unbalanced
        assert not is_self_contained('x == ')        # dangling operator
        assert not is_self_contained('a and')        # TES4 spells some as words

class TestTes5Blocks:
    """The single structural classifier the post-emit passes share.

    Before it existed each pass carried its own keyword list and they
    disagreed; see docs/commentary/script_convert.md §5.
    """

    def test_classify_keywords(self):
        assert classify('If x') is Kind.IF
        assert classify('  ElseIf y  ') is Kind.ELSEIF
        assert classify('Else') is Kind.ELSE
        assert classify('EndIf') is Kind.ENDIF
        assert classify('While x') is Kind.WHILE
        assert classify('EndWhile') is Kind.ENDWHILE
        assert classify('Return') is Kind.RETURN
        assert classify('Event OnInit()') is Kind.HEADER
        assert classify('EndEvent') is Kind.END_HEADER
        assert classify('foo.Bar()') is Kind.OTHER

    def test_typed_function_header_is_a_header(self):
        # An OBSE user function returning a value; matching only a leading
        # `Function ` missed these, so nothing inside them was balanced.
        assert classify('Int Function TES4Call(Form a)') is Kind.HEADER
        assert classify('Bool Function TES4_IsInANQDune(ObjectReference r)') is Kind.HEADER

    def test_paren_opener_is_an_opener(self):
        # The dead-code pass matched only `if `, so `If(x)` read as a plain
        # statement and a Return inside it looked top-level.
        assert classify('If(x)') is Kind.IF
        assert classify('While(x)') is Kind.WHILE
        assert classify('ElseIf(x)') is Kind.ELSEIF

    def test_comment_only_line_is_never_a_keyword(self):
        assert classify('; EndIf') is Kind.OTHER
        assert classify(';  Return  ;dead code after Return') is Kind.OTHER

    def test_inline_comment_does_not_hide_the_keyword(self):
        assert classify('EndIf ; closes the guard') is Kind.ENDIF
        assert classify('If x ; note') is Kind.IF

    def test_scan_reports_depth_inside_the_header(self):
        depths = [(l.text, len(l.stack)) for l in scan(
            ['Event A()', 'If x', 'foo', 'EndIf', 'bar', 'EndEvent'])]
        assert depths == [('Event A()', 0), ('If x', 0), ('foo', 1),
                          ('EndIf', 1), ('bar', 0), ('EndEvent', 0)]

    def test_scan_flattens_multiline_entries(self):
        # A converted statement can be one string holding several lines; read
        # as one, a blob starting with `If` counted a phantom open block.
        out = [l.text for l in scan(['Event A()', 'If x\n  foo\nEndIf', 'EndEvent'])]
        assert out == ['Event A()', 'If x', '  foo', 'EndIf', 'EndEvent']

    def test_scan_header_resets_the_stack(self):
        # An unclosed If must not leak into the next function.
        lines = list(scan(['Event A()', 'If x', 'Event B()', 'foo', 'EndEvent']))
        # `foo` is inside B, at B's top level -- A's unclosed If is gone.
        assert lines[-2].text == 'foo'
        assert lines[-2].stack == () and lines[-2].in_header

    def test_scan_tolerates_an_orphan_closer(self):
        lines = list(scan(['Event A()', 'EndIf', 'foo', 'EndEvent']))
        assert lines[2].stack == ()

class TestDeadCodeAfterReturn:
    """`If(x)` used to hide a Return's real depth, deleting live code."""

class TestTypeOf:
    """The one property/local type lookup the coercion passes share."""

    def test_locals_win_over_properties(self, converter):
        converter.sc.var_types = {'x': 'Int'}
        converter._property_refs = {'x': 'ObjectReference'}
        assert converter.type_of('x') == 'Int'
        assert converter.type_of('x', locals_first=False) == 'ObjectReference'

    def test_type_of_keeps_the_authored_spelling(self, converter):
        # type_of must NOT match a case variant: making it do so stopped the
        # startquest handler from registering the script's own spelling, and
        # the emitted property became the record's `TG02taxes` instead of the
        # script's `TG02Taxes` (2 files).
        converter._property_refs = {'Owner': 'TES4_Remote'}
        assert converter.type_of('Owner') == 'TES4_Remote'
        assert converter.type_of('OWNER') == ''

    def test_cross_script_resolver_is_case_insensitive(self, converter):
        # The resolvers DO need it: `Owner.Var` may spell Owner any way.
        converter._property_refs = {'Owner': 'TES4_Remote'}
        for spelling in ('Owner', 'owner', 'OWNER'):
            assert converter._property_type_ci(spelling) == 'TES4_Remote'

    def test_dotted_name_is_not_matched_by_its_owner(self, converter):
        # EmfridDEMO's script holds a variable `emfridDEMO`.  Matching the
        # dot-split TAIL case-insensitively resolved `EmfridDEMO.emfridDEMO`
        # to the OWNER's script type, and the assignment came out `= None`
        # (TES4_TIF__00028A2E, 1 compile failure).
        converter._property_refs = {'EmfridDEMO': 'TES4_EmfridDEMOScript'}
        assert converter.type_of('EmfridDEMO.emfridDEMO') == ''
        assert converter.type_of('EmfridDEMO') == 'TES4_EmfridDEMOScript'

    def test_undeclared_name_has_no_type(self, converter):
        converter._property_refs = {}
        converter.sc.var_types = {}
        assert converter.type_of('nothing') == ''


class TestGeneratedScriptTypeNamespace:
    """The generated-script prefix is per-game; nothing may hardcode 'TES4_'.

    See: docs/commentary/script_convert.md#generated-script-types
    """

    @pytest.fixture(autouse=True)
    def _restore_namespace(self):
        """Put the process-global namespace back after each test."""
        previous = current_namespace()
        yield
        set_namespace(previous)

    @staticmethod
    def _graph(edid, variables):
        """A CrossRefGraph whose only script is `edid` declaring `variables`."""
        xref = CrossRefGraph()
        xref.script_formid_to_edid['00001111'] = edid
        xref.script_all_vars[edid.lower()] = dict.fromkeys(
            variables, 'ObjectReference')
        return xref

    @pytest.mark.parametrize('namespace', ['tes4', 'falloutnv'])
    def test_predicate_and_remote_type_follow_the_namespace(self, namespace):
        """A cross-script member read resolves under EVERY namespace."""
        set_namespace(namespace)
        edid = 'MyQuestScript'
        xref = self._graph(edid, ['refvar'])
        xref.script_all_vars[edid.lower()]['counter'] = 'Int'
        ptype = papyrus_script_name(edid)
        assert ptype.startswith(script_prefix())
        assert is_generated_script_type(ptype)
        assert not is_generated_script_type('Actor')
        conv = ScriptConverter(xref)
        conv.sc.property_refs['Owner'] = ptype
        assert conv.remote_type_of('Owner.counter') == 'Int'

    def test_truncated_owner_still_resolves_its_editorid(self):
        """A name that only truncates under the longer prefix still resolves.

        Slicing the prefix off a truncated type yields a hash-suffixed stem
        matching no EditorID, which silently disabled every lookup keyed by
        one -- including the dangling-access check that keeps an authored bad
        write from reaching the compiler.
        See: docs/commentary/script_convert.md#stem-a-script-type-via-script-edid-for
        """
        set_namespace('falloutnv')
        edid = 'GomorrahCasinoEnterTriggerScript'
        xref = self._graph(edid, ['companion1ref'])
        ptype = papyrus_script_name(edid)
        assert ptype.endswith('_B9F2')
        assert len(ptype) <= PAPYRUS_MAX_SCRIPT_NAME
        conv = ScriptConverter(xref)
        conv.sc.property_refs['TriggerREF'] = ptype
        assert conv._script_edid_for(ptype) == edid.lower()
        assert 'not declared' in conv._dangling_cross_script_target(
            'TriggerREF.Follower1')
        assert conv._dangling_cross_script_target(
            'TriggerREF.Companion1REF') == ''


class TestScaleEnumAv:
    """Tier ladders as data, verified against the thresholds they replaced."""

    def test_aggression_tiers(self, converter):
        assert converter._scale_enum_av('aggression', '5') == '0'
        assert converter._scale_enum_av('aggression', '10') == '1'
        assert converter._scale_enum_av('aggression', '65') == '2'
        assert converter._scale_enum_av('aggression', '106') == '3'

    def test_aggression_boundary_is_gt_five_not_ge_six(self, converter):
        # The threshold is `> 5`, not `>= 6`: the ladder's floor must be just
        # above 5 so a fractional 5.5 lands on tier 1, as `raw <= 5` did.
        assert converter._scale_enum_av('aggression', '5') == '0'
        assert converter._scale_enum_av('aggression', '5.5') == '1'
        assert converter._scale_enum_av('aggression', '6') == '1'

    def test_confidence_is_not_bucketed(self, converter):
        """Confidence keeps its 0-100 value for TES4Polyfill.SetConfidence."""
        assert converter._scale_enum_av('confidence', '80') is None

    def test_value_already_in_range_passes_through(self, converter):
        # A deliberate Skyrim-style tier is not re-bucketed.
        assert converter._scale_enum_av('aggression', '2') == '2'

    def test_non_literal_operand_is_declined(self, converter):
        assert converter._scale_enum_av('aggression', 'someVar') is None

    def test_non_enum_actor_value_is_declined(self, converter):
        assert converter._scale_enum_av('health', '50') is None


# ===========================================================================
# FO3/FNV quest delay and objectives
# ===========================================================================

class TestAuthoredQuestDelay:
    """An authored FO3/FNV quest delay is the OnUpdate poll interval.

    See docs/commentary/script_convert.md#poll-interval.
    """

    SOURCE = "ScriptName CanteenScript\n\nBegin GameMode\n  set x to 1\nEnd\n"

    def _convert(self, converter, delay):
        """The Papyrus for a bare GameMode quest script polling at `delay`."""
        converter.sc.quest_delay = delay
        return converter.convert_standalone('CanteenScript', self.SOURCE,
                                            'Quest', 'CanteenScript')

    def test_delay_replaces_the_content_driven_interval(self, converter):
        """300 s authored: the OnInit start and the re-arm both use it."""
        out = self._convert(converter, 300.0)
        assert out.count('RegisterForSingleUpdate(300.0)') == 2
        assert 'RegisterForSingleUpdate(0.5)' not in out

    def test_delay_floors_at_the_fastest_poll(self, converter):
        """0.01 s authored polls at 0.1 s; a faster registration is every frame anyway."""
        assert 'RegisterForSingleUpdate(0.1)' in self._convert(converter, 0.01)

    def test_no_delay_keeps_the_half_second_default(self, converter):
        """A TES4 quest script (delay 0) still polls at 0.5 s."""
        assert 'RegisterForSingleUpdate(0.5)' in self._convert(converter, 0.0)

    def test_quest_script_delays_keys_the_script_by_scri(self):
        """Only quests writing a non-zero delay and a SCRI contribute."""
        from script_convert.poll_interval import quest_script_delays
        by_type = {'QUST': [{'SCRI': '00174091', 'DATA.Delay': '300'},
                            {'SCRI': '00000001', 'DATA.Delay': '0'},
                            {'DATA.Delay': '5'}]}
        assert quest_script_delays(by_type) == {'00174091': 300.0}


class TestFalloutObjectiveCommands:
    """SetObjectiveDisplayed/Completed and their reads route to the Quest natives.

    See docs/commentary/script_convert.md#fnv-objective-commands.
    """

    def test_set_displayed_defaults_the_flag_to_true(self, converter_with_quests):
        """`SetObjectiveDisplayed Q 10` is Q.SetObjectiveDisplayed(10), on a quest it starts first."""
        lines = conv_lines(converter_with_quests, 'SetObjectiveDisplayed MQ01 10', 'Quest').splitlines()
        assert lines[0] == 'If !MQ01.IsRunning() && !MQ01.IsCompleted()'
        assert 'Start(' in lines[1] and lines[2:] == ['EndIf', 'MQ01.SetObjectiveDisplayed(10)']

    def test_hiding_an_objective_starts_nothing(self, converter_with_quests):
        """Only a shown objective enables its quest."""
        assert conv_lines(converter_with_quests, 'SetObjectiveDisplayed MQ01 10 0', 'Quest') == (
            'MQ01.SetObjectiveDisplayed(10, 0)')

    def test_set_completed_passes_an_explicit_zero(self, converter_with_quests):
        """The trailing 0 un-completes, as in the GECK."""
        line = conv_line(converter_with_quests,
                         'SetObjectiveCompleted MQ01 20 0', 'Quest')
        assert line == 'MQ01.SetObjectiveCompleted(20, 0)'

    def test_get_completed_reads_the_quest_native(self, converter_with_quests):
        """GetObjectiveCompleted is Quest.IsObjectiveCompleted."""
        expr = conv_expr(converter_with_quests,
                         'GetObjectiveCompleted MQ01 20 == 1', 'Quest')
        assert expr.startswith('MQ01.IsObjectiveCompleted(20)')


_FNV_SEX_MENU_SRC = ('ScriptName VCG01SCRIPT\n\nshort bChooseSex\nshort nButton\n\n'
                     'BEGIN GameMode\n\tif bChooseSex == 0\n'
                     '\t\tShowMessage VCG01ChooseSexMessage\n\t\tset bChooseSex to 1\n'
                     '\tendif\n\tif bChooseSex == 1\n\t\tset nButton to GetButtonPressed\n'
                     '\tendif\nEND\n')


class TestFalloutShowMessageMenus:
    """FNV `ShowMessage <MESG>` + GetButtonPressed is the button-menu idiom.

    See docs/commentary/script_convert.md#fnv-showmessage-menus.
    """
    SRC = _FNV_SEX_MENU_SRC

    @staticmethod
    def _records():
        """(SCPT record, buttoned MESG record) for the stage-17 sex prompt."""
        return ({'EditorID': 'VCG01SCRIPT', 'SCTX': _FNV_SEX_MENU_SRC},
                {'EditorID': 'VCG01ChooseSexMessage', 'DNAM': '1',
                 'Button[0].Text': 'Mister', 'Button[1].Text': "Ma'am"})

    def test_authored_mesg_enters_the_plan_with_no_text(self):
        """The site is keyed by the MESG's own EDID; text None marks it authored."""
        scpt, mesg = self._records()
        plan = build_message_plan([scpt], [mesg])
        assert plan == {'vcg01script': [('VCG01ChooseSexMessage', None,
                                         ['Mister', "Ma'am"])]}

    def test_buttonless_mesg_is_not_a_site(self):
        """A MESG without buttons keeps the row's plain Show()."""
        scpt, _mesg = self._records()
        assert build_message_plan([scpt],
                                  [{'EditorID': 'VCG01ChooseSexMessage'}]) == {}

    def test_show_and_poll_share_the_button_state(self, converter):
        """Show() lands in TES4_MsgButton; GetButtonPressed consumes it once
        -- without the plan it was the dead `-1` and the poll never fired."""
        converter.message_menus = build_message_plan(*[[r] for r in self._records()])
        out = converter.convert_standalone('VCG01SCRIPT', self.SRC, 'Quest',
                                           'VCG01SCRIPT')
        assert 'TES4_MsgButton = TES4_ShowMsg(VCG01ChooseSexMessage)' in out
        assert 'nButton = TES4_TakeMsgButton()' in out
        assert 'Int Function TES4_ShowMsg(Message TES4_akMsg, Float afArg1 = 0.0' in out
        assert 'Message Property VCG01ChooseSexMessage Auto' in out

    def test_the_prompt_to_press_the_vats_key_is_not_shown(self, tmp_path):
        """Found by its key token; the help page naming VATS and any other message still show."""
        texts = {'CGTutorialVATS': 'To enter VATS, &sUActnVats;.', 'HelpVATS': 'Hold &-sUActnVats; to pause.'}
        (tmp_path / 'MESG.txt').write_text(''.join(
            f'---RECORD_BEGIN---\nSignature=MESG\nFormID=0000100{i}\nEditorID={edid}\nDESC={text}\n---RECORD_END---\n'
            for i, (edid, text) in enumerate(texts.items())), encoding='utf-8')
        xref = CrossRefGraph()
        xref.load_from_export(str(tmp_path), workers=1)
        converter = ScriptConverter(xref)
        assert '.Show(' not in conv_line(converter, 'ShowMessage CGTutorialVATS', 'Quest')
        assert conv_line(converter, 'ShowMessage HelpVATS', 'Quest').startswith('HelpVATS.Show(')

    def test_importer_writes_no_record_for_an_authored_site(self):
        """The MESG record is converted by convert_MESG; a synthesized twin
        would collide on the EDID."""
        from tes5_import.base.owned_records import create_message_menu_records

        class Writer:
            def __init__(self):
                """Record the signatures written."""
                self.added = []

            def derive_formid(self, site, key):
                """A fixed id; the test only counts records."""
                return 0x01000001

            def add_record(self, sig, blob):
                """Remember that a record of `sig` was written."""
                self.added.append(sig)

        plan = build_message_plan(*[[r] for r in self._records()])
        plan['other'] = [('TES4Msg_Other_01', 'Pick one', ['A', 'B'])]
        writer = Writer()
        out = create_message_menu_records(writer, plan)
        assert list(out) == ['TES4Msg_Other_01']
        assert writer.added == ['MESG']


class TestFurnitureUse:
    """IsCurrentFurnitureRef/Obj read SKSE's GetFurnitureReference through the
    polyfill -- as a dead `0`, VCG01's couch objective could never complete."""

    def test_ref_form(self, converter):
        """The player's furniture is compared against the named REFR."""
        expr = conv_expr(converter, 'player.IsCurrentFurnitureRef DocCouchREF == 1',
                         'ObjectReference')
        assert expr.startswith(
            'TES4Polyfill.IsCurrentFurnitureRef(Game.GetPlayer(), DocCouchREF)')
        assert converter._property_refs['DocCouchREF'] == 'ObjectReference'

    def test_obj_form(self, converter):
        """The base-object form takes any furniture of that base."""
        expr = conv_expr(converter, 'DocRef.IsCurrentFurnitureObj DocChair',
                         'ObjectReference')
        assert expr.startswith('TES4Polyfill.IsCurrentFurnitureObj(DocRef, DocChair)')


class TestQuestFragmentObjectives:
    """A quest with authored objectives displays none of its own.

    See docs/commentary/script_convert.md#one-objective-per-stage.
    """

    def _rec(self, authored):
        """One journal stage, optionally with an Objective[] block."""
        rec = {'EditorID': 'VMQ01', 'StageCount': '1', 'Stage[0].Index': '10',
               'Stage[0].LogCount': '1', 'Stage[0].Log[0].Flags': '0',
               'Stage[0].Log[0].Text': 'Travel to Novac.'}
        if authored:
            rec['ObjectiveCount'] = '1'
        return rec

    def _psc(self, xref, authored):
        """The generated _QF_ source for that record."""
        from script_convert.quest_fragments import (quest_fragment_psc,
                                                    stage_fragments)
        rec = self._rec(authored)
        return quest_fragment_psc(rec, 'VMQ01', xref, stage_fragments(rec), {})[1]

    def test_authored_objectives_suppress_stage_objective_calls(self, xref):
        """The fragment exists, but displays no stage-indexed objective."""
        psc = self._psc(xref, True)
        assert 'Function Fragment_Stage_0010_Item_0()' in psc
        assert 'SetObjectiveDisplayed' not in psc

    def test_derived_objectives_are_displayed_per_stage(self, xref):
        """A TES4 quest still displays the objective its stage index names."""
        assert 'SetObjectiveDisplayed(10, true)' in self._psc(xref, False)


class TestFalloutCastAliases:
    """`cios` / `CastImmediateOnSelf` are the shared `cast` handler.

    See docs/commentary/script_convert.md#fnv-unrouted-commands.
    """

    def test_cios_casts_the_spell_on_the_receiver(self, converter):
        """`player.cios X` is X.Cast(player, player), never an NE note."""
        line = conv_line(converter, 'player.cios TestSpell', 'Quest')
        assert line == 'TestSpell.Cast(Game.GetPlayer(), Game.GetPlayer())'

    def test_long_spelling_is_the_same_handler(self, converter):
        """CastImmediateOnSelf converts identically."""
        line = conv_line(converter, 'player.CastImmediateOnSelf TestSpell',
                         'Quest')
        assert line == 'TestSpell.Cast(Game.GetPlayer(), Game.GetPlayer())'

    def test_do_is_damage_object(self, converter):
        """`MQ11Partybus01.do 1000` (the destroy trigger's "make sure vertibird is destroyed") damages the object."""
        line = conv_line(converter, 'MQ11Partybus01.do 1000', 'ObjectReference')
        assert line == 'MQ11Partybus01.DamageObject(1000 as Float)'


class TestConsoleSavesAreDropped:
    """A save manager's console saves write nothing; `Autosave` still saves.

    See docs/commentary/script_convert.md#console-saves-are-dropped.
    """

    @pytest.mark.parametrize('src', ['con_Save Autosave1', 'SaveGame foo',
                                     'con_SaveGame bar'])
    def test_console_save_is_a_note(self, converter, src):
        """The line is a comment, with no RequestSave call."""
        line = conv_line(converter, src, 'Quest')
        assert line.lstrip().startswith(';')
        assert 'RequestSave' not in line

    def test_autosave_still_saves(self, converter):
        """`Autosave` stays the engine's rotating autosave."""
        assert conv_line(converter, 'Autosave', 'Quest') == 'Game.RequestAutoSave()'


def test_a_copy_of_the_player_is_frenzied_to_fight_the_player():
    """SE11's shadow: ForceCombatNow gives an attacker of the player's own base aggression 3 against the player.

    See: docs/commentary/script_convert.md#a-copy-of-the-player-is-not-the-player
    """
    poly = open('script_convert/static_scripts/TES4Polyfill.psc', encoding='utf-8').read()
    body = poly[poly.index('Bool Function ForceCombatNow('):]
    body = body[:body.index('EndFunction')]
    rule = body.index('akAttacker.GetActorBase() == player.GetActorBase()')
    assert 'SetActorValue("Aggression", 3)' in body[rule:] and rule < body.index('StartCombat(akTarget)')


def test_sayto_with_a_comma_names_its_topic():
    """SESheogorathScript's `set Timer to Sayto SESheogorathREF, SE11SheogorathFarewell1` drives that topic."""
    from script_convert.pipeline import scan_say_topics
    by_type = {'DIAL': [{'EditorID': 'SE11SheogorathFarewell1'}, {'EditorID': 'Hello'}],
               'SCPT': [{'SCTX': 'begin GameMode\nset Timer to Sayto SESheogorathREF, SE11SheogorathFarewell1\n'
                                 'Say Hello\nend'}]}
    assert scan_say_topics(by_type) == {'se11sheogorathfarewell1', 'hello'}


def test_a_quoted_say_target_still_names_the_topic():
    """Nehrim's Akarus: `SayTo "CalistoRef" MQ11Conversation 1`; the topic may be the quoted name too."""
    from script_convert.pipeline import scan_say_topics
    text = 'AkarusRef.SayTo "CalistoRef" MQ11Conversation 1\nSay "MQ23Talk" 2'
    by_type = {'DIAL': [{'EditorID': 'MQ11Conversation'}, {'EditorID': 'MQ23Talk'}], 'SCPT': [{'SCTX': text}]}
    assert scan_say_topics(by_type) == {'mq11conversation', 'mq23talk'}


def test_a_ref_tested_against_a_marker_is_not_promoted_to_actor(converter):
    """SEObeliskNewSCRIPT: `myActivator` holds the SEObeliskTurnOn marker too, so it stays an ObjectReference.

    See: docs/commentary/script_convert.md#ref-tested-against-a-marker
    """
    for name, fid, sig in (('SEObeliskTurnOn', '0008D9DB', 'REFR'), ('SEKithlanRef', '00012345', 'ACHR')):
        converter.sc.property_refs[name] = 'ObjectReference'
        converter.xref.edid_to_formid[name.lower()] = fid
        converter.xref.record_type[fid] = sig
    src = ('scn O\nref myActivator\nshort active\nbegin OnActivate\nset myActivator to GetActionRef\n'
           'if myActivator.GetInFaction SEOrderPriestFaction == 1\nmyActivator.evp\n'
           'elseif myActivator.GetIsReference SEObeliskTurnOn == 1\nset active to 1\nendif\nend\n')
    out = converter.convert_standalone('O', src, 'ObjectReference', 'O')
    assert 'ObjectReference Property myActivator Auto' in out and '  myActivator = akActionRef\n' in out
    assert 'myActivator == SEObeliskTurnOn' in out
    assert '(myActivator as Actor).IsInFaction(' in out and '(myActivator as Actor).EvaluatePackage()' in out
    npc = converter.convert_standalone('H', src.replace('SEObeliskTurnOn', 'SEKithlanRef'), 'ObjectReference', 'H')
    assert 'Actor Property myActivator Auto' in npc


class TestFrameFadesAreRates:
    """A GameMode float step that a fade command shows is per frame: x 30 x the pass's seconds.

    See docs/commentary/script_convert.md#frame-fades-are-rates.
    """

    def test_alpha_fade_steps_by_the_frames_of_the_pass(self, converter):
        """SESheogorathScript's `alpha - .01` + SetActorAlpha fades at 30 frames a second."""
        src = ('scn F\nfloat alpha\nbegin GameMode\nset alpha to alpha - .01\n'
               'setactoralpha alpha\nend\n')
        out = converter.convert_standalone('F', src, 'Actor', 'F')
        assert 'alpha = alpha - 0.01 * 30.0 * TES4_SecondsPassed' in out.replace('(', '').replace(')', '')
        assert 'TES4_SecondsPassed = TES4_Now - TES4_LastTick' in out

    def test_a_step_no_fade_shows_stays_as_written(self, converter):
        """A say-length padding (`sayLength + 4`) is a one-off add, not a frame step."""
        src = ('scn S\nfloat sayLength\nbegin GameMode\nset sayLength to sayLength + 4\nend\n')
        out = converter.convert_standalone('S', src, 'Actor', 'S')
        assert 'sayLength = sayLength + 4' in out.replace('(', '').replace(')', '')
        assert 'TES4_SecondsPassed' not in out


class TestGameModeStepsAreRates:
    """A GameMode SetPos/SetAngle stepping from the object's own read is a rate for TESRuntime.

    See docs/commentary/script_convert.md#gamemode-steps-are-rates.
    """

    WHEEL = ('scn W\nshort a\nshort b\nbegin GameMode\nset a to GetAngle Z\n'
             'set b to a - 2\nSetAngle Z b\nend\n')

    def test_per_frame_step_spins_at_thirty_frames(self, converter):
        """Two degrees a frame is -(2) * 30.0 degrees a second."""
        out = converter.convert_standalone('W', self.WHEEL, 'ObjectReference', 'W')
        assert 'TES4Polyfill.SpinAxis(Self, 5, b, -(2) * 30.0,' in out

    def test_base_read_once_is_not_a_step(self, converter):
        """A base read behind a DoOnce is not this pass's pose: the lift stays a glide."""
        src = ('scn L\nfloat base\nfloat t\nfloat p\nshort once\nbegin GameMode\n'
               'if once == 0\n  set base to GetPos Z\n  set once to 1\nendif\n'
               'set t to t + GetSecondsPassed\nset p to base + t * 62\n'
               'SetPos Z p\nend\n')
        out = converter.convert_standalone('L', src, 'ObjectReference', 'L')
        assert 'TES4Polyfill.GlideAxis(Self, 2, p,' in out
        assert 'SpinAxis' not in out

    def test_seconds_passed_step_is_per_pass(self, converter):
        """A step scaled by GetSecondsPassed is divided back into a rate."""
        src = ('scn G\nbegin GameMode\n'
               'SetAngle Z (GetAngle Z + 40 * GetSecondsPassed)\nend\n')
        out = converter.convert_standalone('G', src, 'ObjectReference', 'G')
        assert '/ TES4_SecondsPassed, TES4_GlideRefs' in out

    def test_a_player_turned_to_a_fixed_angle_does_not_glide(self, converter):
        """A glide would hold the player's position too, through the script's own MoveTo.

        See docs/commentary/script_convert.md#the-player-turns-without-a-glide.
        """
        src = 'scn K\nbegin GameMode\nPlayer.SetAngle, Z 0\nPlayer.SetPos Z 50\nend\n'
        out = converter.convert_standalone('K', src, 'ObjectReference', 'K')
        assert 'Game.GetPlayer().SetAngle(Game.GetPlayer().GetAngleX(), Game.GetPlayer().GetAngleY(), 0)' in out
        assert 'GlideAxis(Game.GetPlayer(), 2, 50,' in out

    def test_a_moving_poll_reads_an_angle_within_one_turn(self, converter):
        """Skyrim's GetAngleZ counts on past 360; a script that moves nothing keeps the native read."""
        src = 'scn T\nfloat a\nbegin GameMode\nset a to Well.GetAngle, Z\nWell.Rotate Z 10\nend\n'
        out = converter.convert_standalone('T', src, 'ObjectReference', 'T')
        assert 'a = TES4Polyfill.AxisOf(Well, 5)' in out
        still = converter.convert_standalone('T', src.replace('Well.Rotate Z 10\n', ''), 'ObjectReference', 'T')
        assert 'a = Well.GetAngleZ()' in still

    def test_a_view_kept_in_a_range_has_no_end(self, converter):
        """A cutscene pushes the player's view back into a range of angles: no test there ends a move."""
        src = """scn V
short look
float a
begin GameMode
set a to Player.GetAngle, Z
if ( look == 1 ) && ( a > 10 ) && ( a < 20 )
set a to a - 1
Player.SetAngle Z a
set look to 0
endif
end
"""
        assert 'SpinFor' not in converter.convert_standalone('V', src, 'ObjectReference', 'V')

    def test_rotate_in_gamemode_spins_at_its_rate(self, converter):
        """TES4 `Rotate z 10` is ten degrees a SECOND, handed over as that rate."""
        src = 'scn R\nbegin GameMode\nRotate z, -20\nend\n'
        out = converter.convert_standalone('R', src, 'ObjectReference', 'R')
        assert ('TES4Polyfill.SpinAxis(Self, 5, TES4Polyfill.AxisOf(Self, 5) + (-20) * '
                'TES4_SecondsPassed, -20,') in out

    def test_absolute_glide_hands_its_target_to_the_runtime(self):
        """GlideAxis sends a non-actor's target to the runtime's tick when it can."""
        src = open('script_convert/static_scripts/TES4Polyfill.psc',
                   encoding='utf-8').read()
        body = src[src.index('Function GlideAxis('):]
        body = body[:body.index('EndFunction')]
        assert 'akRef.SendModEvent("TES4Track", aiAxis as String, afValue)' in body
        assert 'If RuntimeMoves(akRef)' in body

    def test_the_polyfill_asks_for_the_runtime_by_its_own_name(self):
        """The plugin name the scripts look up is the one the DLL registers, or its moves are never used."""
        polyfill = open('script_convert/static_scripts/TES4Polyfill.psc', encoding='utf-8').read()
        plugin = open('tes_runtime/legacy/plugin.cpp', encoding='utf-8').read()
        name, least = re.search(r'!\(akRef as Actor\) && SKSE\.GetPluginVersion\("(\w+)"\) >= (\d+)', polyfill).groups()
        assert '"%s",' % name in plugin
        assert int(re.search(r'kPluginVersion = (\d+);', plugin).group(1)) >= int(least)


class TestMovingRefTestedAlongItsPath:
    """A moving poll's `GetDistance <= R` asks about the path since the last pass, not one sample.

    See docs/commentary/script_convert.md#a-moving-ref-is-tested-along-its-path.
    """

    RIDE = ('scn G\nfloat t\nshort x\nbegin GameMode\nset t to t + GetSecondsPassed\n'
            'set x to t * 119\nSetPos X x\nif GetDistance MarkerRef <= 100\n'
            'set stage to 7\nendif\nend\n')

    def test_moving_poll_distance_test_is_swept(self, converter):
        """The gondola's marker test becomes SweptDistance over site 0, with its memo allocated."""
        out = converter.convert_standalone('G', self.RIDE, 'ObjectReference', 'G')
        assert 'TES4Polyfill.SweptDistance(Self, MarkerRef, TES4_Sweeps, 0, 0, TES4_SweepPass) <= 100' in out
        assert 'TES4_SweepPass += 1' in out
        assert 'Float[] TES4_Sweeps' in out
        assert 'TES4_Sweeps = new Float[128]' in out

    def test_second_test_of_one_ref_shares_its_position(self, converter):
        """A second marker test of the same moved ref reads the first site's position (share 0)."""
        src = self.RIDE.replace('endif\nend', 'endif\nif GetDistance OtherRef <= 100\nset stage to 8\nendif\nend')
        out = converter.convert_standalone('G', src, 'ObjectReference', 'G')
        assert 'TES4Polyfill.SweptDistance(Self, OtherRef, TES4_Sweeps, 1, 0, TES4_SweepPass) <= 100' in out

    def test_still_poll_keeps_plain_distance(self, converter):
        """Without SetPos/SetAngle in the poll nothing glides, so the plain test stays."""
        src = self.RIDE.replace('SetPos X x\n', '')
        out = converter.convert_standalone('G', src, 'ObjectReference', 'G')
        assert 'SweptDistance' not in out and 'TES4_Sweeps' not in out

    def test_far_test_is_not_swept(self, converter):
        """`> R` asks whether it is away NOW; a path that passed close does not answer that."""
        src = self.RIDE.replace('<= 100', '> 100')
        out = converter.convert_standalone('G', src, 'ObjectReference', 'G')
        assert 'SweptDistance' not in out

    @pytest.mark.parametrize('rtype, radius, swept', [('REFR', 80, True), ('REFR', 200, True), ('REFR', 300, False), ('ACHR', 80, False)])
    def test_an_actor_running_through_a_small_circle_is_swept(self, converter, rtype, radius, swept):
        """Nehrim's creature burns in a beam 160 wide, less than it runs between two passes."""
        converter.xref.edid_to_formid['beamref'] = '001DD1E4'
        converter.xref.record_type['001DD1E4'] = rtype
        src = 'scn C@begin GameMode@if GetDistance BeamRef < %d@kill@endif@end@'.replace('@', '\n') % radius
        assert ('SweptDistance(Self, BeamRef' in converter.convert_standalone('C', src, 'Actor', 'C')) is swept


class TestOwnFarDistance:
    """A script's own `GetDistance X > R` is false while its reference stands in a cell that is not loaded.

    See: docs/commentary/script_convert.md#own-distance-after-a-door
    """

    FLEE = 'scn N\nshort flucht\nbegin GameMode\nif %s\nset flucht to -1\nendif\nend\n'

    def _convert(self, converter, test):
        """The script whose one GameMode test is `test`."""
        return converter.convert_standalone('N', self.FLEE % test, 'Actor', 'N')

    def test_own_far_test_asks_whether_the_cell_is_loaded(self, converter):
        """Narel's escape test goes through OwnDistance."""
        out = self._convert(converter, 'GetDistance Player > 3500')
        assert 'TES4Polyfill.OwnDistance(Self, ' in out and ') > 3500' in out

    def test_near_and_foreign_tests_stay_plain(self, converter):
        """`< R` is false at any far distance already, and another reference's distance is not the script's own."""
        for test in ('GetDistance Player < 1000', 'OtherRef.GetDistance Player > 3500'):
            assert 'OwnDistance' not in self._convert(converter, test)


def _shared_pack_export(tmp_path):
    """Export side of a two-plugin `Pack` mod: Base.esm and its dependent Empty.esp."""
    import json
    export = tmp_path / 'export'
    export.mkdir()
    names = ['Base.esm', 'Empty.esp']
    (export / 'sources.json').write_text(json.dumps({'version': 1, 'sources': {
        name: {'kind': 'archive', 'plugin': name, 'group_id': 'pack',
               'group_label': 'Pack', 'group_plugins': names} for name in names}}))
    for name in names:
        records = export / 'Pack' / name
        records.mkdir(parents=True)
        (records / '_HEADER.txt').write_text('Master[0]=Base.esm\n'
                                             if name == 'Empty.esp' else '')


def _shared_pack_output(tmp_path, owns_script):
    """The shared output folder, where Base.esm already ships the current statics."""
    import shutil
    from script_convert.ownership import write_owned
    from script_convert.static_scripts import STATIC_DIR, static_script_files
    source = tmp_path / 'output' / 'Pack' / 'scripts' / 'source'
    source.mkdir(parents=True)
    (source / 'MasterScript.psc').write_text('Scriptname MasterScript extends Quest\n')
    for name in static_script_files():
        shutil.copy2(os.path.join(STATIC_DIR, name), source / name)
    write_owned(source, 'Base.esm', ['MasterScript'])
    write_owned(source, 'Empty.esp', ['OwnScript'] if owns_script else [])
    if owns_script:
        (source / 'OwnScript.psc').write_text('Scriptname OwnScript extends Quest\n')
    return source


def _fake_compiler_install(tmp_path):
    """A placeholder compiler exe and vanilla header dir; returns the Data dir."""
    executable = tmp_path / 'external' / 'papyrus-compiler' / 'papyrus.exe'
    executable.parent.mkdir(parents=True)
    executable.touch()
    data = tmp_path / 'Skyrim' / 'Data'
    headers = data / 'Source' / 'Scripts'
    headers.mkdir(parents=True)
    for name in ('Debug', 'Actor', 'ObjectReference', 'UI', 'SKSE', 'StringUtil'):
        (headers / f'{name}.psc').write_text(f'Scriptname {name}\n')
    return data


def test_compile_dependent_refuses_stale_root_statics(tmp_path, monkeypatch, capsys):
    """A root's out-of-date TES4Polyfill fails the dependent's compile and names the master to reconvert."""
    import papyrus_compile as compiler

    monkeypatch.setattr(compiler, 'SCRIPT_DIR', tmp_path)

    monkeypatch.setattr(compiler, 'DATA_ROOT', tmp_path)
    _shared_pack_export(tmp_path)
    source = _shared_pack_output(tmp_path, False)
    (source / 'TES4Polyfill.psc').write_text('Scriptname TES4Polyfill Hidden\n')
    data = _fake_compiler_install(tmp_path)
    compiled = []
    monkeypatch.setattr(compiler._Compiler, '_run',
                        lambda self, argv, timeout: compiled.append(argv) or ('', 0))

    result = compiler.phase_compile('Empty.esp', {'tes5DataPath': str(data)}, str(tmp_path / 'output'))

    assert result is False and compiled == []
    assert 'convert.py -f "Base.esm" --scripts-only' in capsys.readouterr().out
    assert (source / 'TES4Polyfill.psc').read_text() == 'Scriptname TES4Polyfill Hidden\n'


@pytest.mark.parametrize('owns_script', [False, True])
def test_compile_shared_sources_respects_empty_plugin_ownership(tmp_path, monkeypatch, owns_script):
    """Empty ownership succeeds; an owned script that fails compilation still fails."""
    import papyrus_compile as compiler

    monkeypatch.setattr(compiler, 'SCRIPT_DIR', tmp_path)

    monkeypatch.setattr(compiler, 'DATA_ROOT', tmp_path)
    _shared_pack_export(tmp_path)
    source = _shared_pack_output(tmp_path, owns_script)
    output = tmp_path / 'output'
    data = _fake_compiler_install(tmp_path)

    compiled_names = set()
    def fail_compile(self, argv, timeout):
        from pathlib import Path
        inputs = Path(argv[argv.index('-i') + 1])
        scripts = list(inputs.glob('*.psc')) if inputs.is_dir() else [inputs]
        compiled_names.update(path.stem for path in scripts)
        if not scripts:
            return '', 0
        return 'OwnScript.psc:1:1: forced compilation failure', 1
    monkeypatch.setattr(compiler._Compiler, '_run', fail_compile)
    result = compiler.phase_compile('Empty.esp', {'tes5DataPath': str(data)}, str(output))

    assert result is (not owns_script)
    assert compiled_names == ({'OwnScript'} if owns_script else set())
    assert (source / 'MasterScript.psc').is_file()



def test_a_quest_poll_follows_its_own_quest_delay():
    """A TES4 quest without an authored delay re-arms at its fQuestDelayTime (5 s while 0); others keep theirs.

    See: docs/commentary/script_convert.md#a-quest-script-keeps-its-delay
    """
    from script_convert.context import ScriptContext
    from script_convert.poll_interval import rearm_interval, update_interval
    sc = ScriptContext()
    sc.var_types = {'fquestdelaytime': 'Float'}
    assert rearm_interval(sc, 'Quest') == 'TES4Polyfill.QuestDelay(fQuestDelayTime)'
    assert rearm_interval(sc, 'Actor') == update_interval(sc)
    sc.var_types = {}
    assert rearm_interval(sc, 'Quest') == '5.0'
    sc.quest_delay = 2.0
    assert rearm_interval(sc, 'Quest') == '2.0'


def test_setting_another_quests_delay_stores_it_and_starts_its_pass(converter_with_quests):
    """`set Q.fQuestDelayTime to N` writes the delay its poll re-arms at, then starts its next pass at that delay."""
    result = conv_lines(converter_with_quests, 'set MQ01.fQuestDelayTime to 0.1', 'Quest')
    assert result.split('\n') == ['MQ01.fQuestDelayTime = 0.1',
                                  'MQ01.RegisterForSingleUpdate(TES4Polyfill.QuestDelay(0.1))']
