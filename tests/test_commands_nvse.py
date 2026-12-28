"""New Vegas script-extender functions, and the forms an INFO's result scripts were compiled with."""

import struct

import pytest

import papyrus_compile

from script_convert.cross_ref import CrossRefGraph
from script_convert.converter import ScriptConverter
from script_convert.script_owners import adopt_ref_scripts
from tes4_export.record_types.falloutnv import info_script_parts


class _Sub:
    """One subrecord."""

    def __init__(self, kind, data=b''):
        """Hold its type and bytes."""
        self.type, self.data = kind, data


class _Rec:
    """A record that is only its subrecords."""

    def __init__(self, *subrecords):
        """Hold them in order."""
        self.subrecords = list(subrecords)


@pytest.fixture
def converter():
    """A converter over an empty plugin."""
    return ScriptConverter(CrossRefGraph())


def _body(converter, source, extends='Actor'):
    """A whole converted script's text."""
    return converter.convert_standalone('T', source, extends, 'T')


def test_the_attacker_is_the_one_the_hit_event_names(converter):
    """GetHitAttacker inside OnHit is the event's own aggressor."""
    out = _body(converter, 'scn T\nref who\nbegin OnHit\nset who to GetHitAttacker\nend\n')
    assert 'who = akAggressor' in out


def test_the_killer_is_skyrims_own_read(converter):
    """GetKiller on a script's own actor."""
    assert 'GetKiller()' in _body(converter, 'scn T\nref who\nbegin OnDeath\nset who to GetKiller\nend\n')


@pytest.mark.parametrize('date, days', [('2277 8 18', 1), ('2281 10 13', 0)])
def test_days_count_from_the_games_own_first_day(converter, date, days):
    """A date is read against the day that game's globals start counting."""
    out = _body(converter, f'scn T\nfloat d\nbegin GameMode\nset d to GetGameDaysPassed {date}\nend\n')
    assert f'GameDaysPassed.GetValue() - {days}' in out


def test_a_line_without_a_word_is_a_comment(converter):
    """`: - - -` is decoration the source compiler ignored."""
    line = next(row for row in _body(converter, 'scn T\nbegin GameMode\n: - - -\nend\n').splitlines() if '- - -' in row)
    assert line.strip().startswith(';')


def test_an_infos_two_scripts_keep_their_own_forms():
    """The NEXT marker parts them; a TES4 INFO, without one, exports none."""
    form = _Sub('SCRO', struct.pack('<I', 5))
    begin, end = _Sub('SCTX'), _Sub('SCTX')
    assert info_script_parts(_Rec(begin, form, _Sub('NEXT'), end)) == {'Begin.': [begin, form]}
    assert info_script_parts(_Rec(begin, form)) == {}


def test_a_script_compares_itself_with_another_scripts_reference(converter):
    """Papyrus refuses `Self == <property of another script type>`; both are compared as references."""
    converter.sc.property_refs['OtherREF'] = 'TES4_OtherScript'
    monkey = converter.type_of
    converter.type_of = lambda text: 'TES4_OtherScript' if text == 'OtherREF' else monkey(text)
    out = _body(converter, 'scn T\nbegin OnActivate\nif GetIsReference OtherREF == 1\ndisable\nendif\nend\n', 'ObjectReference')
    assert '(Self as ObjectReference) == OtherREF' in out


def test_the_equipped_weapon_is_read_from_an_actor(converter):
    """GetEquippedObject's slot number is not GetEquippedWeapon's argument."""
    out = _body(converter, 'scn T\nref who\nref gun\nbegin OnDeath\nset gun to who.GetEquippedObject 5\nend\n')
    assert '.GetEquippedWeapon()' in out


def test_the_newest_header_is_passed_last():
    """The compiler takes the last folder's copy of a script, so the plugin follows its masters."""
    run = papyrus_compile._Compiler.__new__(papyrus_compile._Compiler)
    run.headers, run.skse_headers, run.script_src, run.master_src_dirs = 'vanilla', 'skse', 'own', ['old', 'new']
    assert run._header_args()[1::2] == ['vanilla', 'skse', 'old', 'new', 'own']


class _Xref:
    """The cross-reference fields `adopt_ref_scripts` reads: one creature reference without a script."""

    def __init__(self, declared):
        """`declared` is {script: {variable: type}}."""
        self.edid_to_formid = {'andyref': 'R', 'andyscript': 'S', 'other': 'O'}
        self.formid_to_edid = {'B': 'Andy'}
        self.record_base, self.record_scri, self.script_all_vars = {'R': 'B'}, {}, declared


def _lines(converter, source):
    """The converted lines, stripped."""
    return [line.strip() for line in _body(converter, source).splitlines()]


def test_a_step_inside_the_condition_runs_before_every_test(converter):
    """`while (i += 1) < 4` ended never as `While (i)`."""
    out = _lines(converter, 'scn T\nint i\nbegin GameMode\nset i to -1\nwhile (i += 1) < 4\ndisable\nloop\nend\n')
    start = out.index('While i < 4')
    assert out[start - 1] == 'i = i + 1' and out[out.index('EndWhile') - 1] == 'i = i + 1'


def test_a_break_ends_the_loop_and_skips_the_rest_of_the_pass(converter):
    """Papyrus has no Break: the loop's counter guards what follows and the test."""
    out = _lines(converter, 'scn T\nint i\nbegin GameMode\nwhile i < 4\nif i == 2\nbreak\nendif\nlet i += 1\nloop\nend\n')
    assert 'TES4_loop4 = 2' in out and any(line.startswith('While TES4_loop4 < 2 && ') for line in out)
    assert out[out.index('i = i + 1') - 1] == 'If TES4_loop4 == 0'


@pytest.mark.parametrize('slot, read', [(5, 'GetEquippedWeapon()'), (2, 'GetWornForm(0x00000004)')])
def test_an_equipped_object_is_read_from_its_own_slot(converter, slot, read):
    """Every slot read the weapon."""
    converter.fallout_source = True
    out = _body(converter, f'scn T\nref who\nref worn\nbegin OnDeath\nset worn to who.GetEquippedObject {slot}\nend\n')
    assert f'.{read}' in out


def test_a_list_read_is_the_form_lists_own(converter):
    """A list held in a variable is cast to one."""
    out = _body(converter, 'scn T\nref l\nref f\nbegin OnDeath\nset f to ListGetNthForm l 2\nend\n')
    assert '(l as FormList).GetAt(2)' in out


@pytest.mark.parametrize('use, emitted', [
    ('player.Dispel f', 'DispelSpell((f as Spell))'),
    ('set n to GetGlobalValue f', '(f as GlobalVariable).GetValue()'),
])
def test_a_list_item_is_cast_where_it_is_used(converter, use, emitted):
    """The later command retyped the variable, and the list read before it no longer compiled."""
    out = _body(converter, f'scn T\nref l\nref f\nfloat n\nbegin OnDeath\nset f to ListGetNthForm l 2\n{use}\nend\n')
    assert 'f = (l as FormList).GetAt(2)' in out
    assert emitted in out


@pytest.mark.parametrize('declared, bound', [
    ({'andyscript': {'talks': 'Int'}}, 'S'),
    ({'andyscript': {'talks': 'Int'}, 'other': {'talks': 'Int'}}, None),
])
def test_a_scriptless_reference_takes_the_one_script_that_names_it(declared, bound):
    """New Vegas took CG04Andy's script off, and only TTW's last plugin puts it back."""
    xref = _Xref(declared)
    adopt_ref_scripts(xref, ['scn AndyScript\nif GetIsID Andy', 'scn Other\nAndyREF.Kill'], [('AndyREF', 'talks')])
    assert xref.record_scri.get('B') == bound


@pytest.mark.parametrize('source, expected', [
    ('set a to GetStageDone MyQuest 10', 'a = MyQuest.GetStageDone(10) as Int'),
    ('set f to GetStageDone MyQuest 10', 'f = MyQuest.GetStageDone(10) as Float'),
    ('if GetDistance2D Player < 5\nendif', 'GetDistance2D(Self, Game.GetPlayer()) < 5')])
def test_answers_fit_the_variable_and_the_player_is_the_player(source, expected):
    """A yes or no goes into a number by a cast, and the player is never a property."""
    xref = CrossRefGraph()
    xref.edid_to_formid['myquest'], xref.formid_to_edid['00001002'] = '00001002', 'MyQuest'
    body = f'ScriptName T\nshort a\nfloat f\nBegin GameMode\n{source}\nEnd'
    assert expected in str(ScriptConverter(xref).convert_standalone('T', body, 'Actor', 'T'))


@pytest.mark.parametrize('source, expected', [
    ('set Eval to 1', 'Eval = 1'), ('if Eval == 0\nset a to 1\nendif', 'If Eval == 0'),
    ('if Eval\nset a to 1\nendif', 'If Eval'), ('if eval a == 2\nset a to 1\nendif', 'If a == 2')])
def test_a_variable_may_be_named_eval(converter, source, expected):
    """Oblivion's Dark17FollowingScript names one so; before an operand it is the script extender's keyword."""
    text = _body(converter, f'ScriptName T\nshort Eval\nshort a\nBegin GameMode\n{source}\nEnd')
    assert expected in text and 'Set Eval' not in text
