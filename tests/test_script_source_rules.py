"""What the source engines' script runners do with odd lines, kept in the converted script.

See: docs/commentary/script_convert.md#text-after-else-is-dropped
"""
import pytest

from script_convert.converter import ScriptConverter
from script_convert.cross_ref import CrossRefGraph, _new_scan_out, _scan_actor


def _convert(body: str, variables: str = 'short a\nshort b\n', extends: str = 'ObjectReference', xref=None) -> str:
    """The Papyrus of a small script."""
    return ScriptConverter(xref or CrossRefGraph()).convert_standalone('T', f'scn T\n{variables}{body}\n', extends, 'T')


@pytest.mark.parametrize('words', ['else if a == 2', 'else ( a == 2 )'])
def test_text_after_else_is_not_a_condition(words):
    """Both engines store a plain else, whatever follows it on the line."""
    out = _convert(f'begin onload\nif a == 1\nset b to 1\n{words}\nset b to 2\nendif\nend')
    assert 'ElseIf' not in out and out.split('  Else\n', 1)[1].lstrip().startswith('b = 2')


def test_no_branch_runs_after_an_else():
    """A second else belongs to the same chain and never runs; what follows the endif is outside it."""
    out = _convert('begin onload\nif a == 1\nset b to 1\nelse if a == 2\nset b to 2\nelse\nset b to 3\nendif\nset a to 9\nend')
    assert 'b = 3' not in out and out.split('b = 2', 1)[1].split()[:4] == ['EndIf', 'a', '=', '9']


def test_get_self_of_an_object_is_that_object():
    """SEBlackrootLairGate04SCRIPT: the trap's trigger was replaced by the gate itself."""
    out = _convert('begin onload\nset r to TrapRef.getSelf\nr.enable\nend', 'ref r\n')
    assert 'r = TrapRef' in out and 'r = Self' not in out


def test_a_command_on_a_reference_never_filled_acts_on_the_object():
    """MG10EndStairs02SCRIPT: the switch aims its animation at a variable nothing sets."""
    out = _convert('begin onload\nswitch.playgroup forward 1\nswitch.disable\nend', 'ref switch\n')
    assert 'TES4Polyfill.PlayGroup(Self, "Forward")' in out and 'switch.Disable' not in out


def test_a_reference_another_script_fills_keeps_its_subject():
    """Nothing in the script sets it, but another script does."""
    xref = CrossRefGraph()
    xref.remote_writes = {('t', 'other')}
    out = _convert('begin onload\nother.disable\nend', 'ref other\n', xref=xref)
    assert 'other' in out.split('Event OnLoad', 1)[1].split('Disable', 1)[0]


def test_a_quest_has_no_object_to_act_on():
    """A quest's script keeps the empty subject, as the engine ends the line there."""
    out = _convert('begin gamemode\nother.disable\nend', 'ref other\n', 'Quest')
    assert 'other' in out.split('Event OnUpdate', 1)[1].split('Disable', 1)[0]


def test_on_activate_runs_for_everyone_whatever_it_names():
    """`begin OnActivate Player` is no filter in either engine; `begin OnHit Player` is one."""
    assert 'If akActionRef == Game.GetPlayer()' not in _convert('begin onactivate player\nset b to 1\nend')
    assert 'akAggressor == Game.GetPlayer()' in _convert('begin onhit player\nset b to 1\nend')


def test_alert_and_rain_are_read():
    """Both were a fixed 0."""
    assert 'IsAlerted()' in _convert('begin onload\nif GetIsAlerted == 0\nset b to 1\nendif\nend', extends='Actor')
    assert 'GetClassification() == 2' in _convert('begin onload\nif IsRaining == 1\nset b to 1\nendif\nend')


def test_an_object_whose_record_holds_no_script_is_not_bound_by_one():
    """SE38MuseumItem7REF is a soul gem: Skyrim's record has no scripts, so its script type never binds."""
    xref = CrossRefGraph()
    xref.edid_to_formid['gemref'] = '00000002'
    xref.record_base['00000002'] = '00000001'
    xref.record_scri['00000001'] = '00000003'
    xref.script_formid_to_edid['00000003'] = 'GemScript'
    xref.record_type['00000001'] = 'SLGM'
    assert xref.get_record_script_type('GemRef') == ''
    xref.record_type['00000001'] = 'MISC'
    assert xref.get_record_script_type('GemRef') == 'TES4_GemScript'


def _carried_by(health: str) -> CrossRefGraph:
    """A script graph in which one NPC of this authored health carries the script T."""
    out = _new_scan_out()
    _scan_actor({'DATA.Health': health}, '00000001', 'Body', out)
    xref = CrossRefGraph()
    xref.dead_bases |= out['dead_bases']
    xref.record_scri['00000001'] = '00000003'
    xref.script_formid_to_edid['00000003'] = 'T'
    return xref


@pytest.mark.parametrize('health, guarded', [('0', True), ('50', False)])
def test_a_body_lying_dead_does_not_run_its_death_block(health, guarded):
    """Syl's double starts dead and carries Syl's script; Skyrim sends OnDeath as the body loads."""
    out = _convert('begin ondeath\nset b to 1\nend', extends='Actor', xref=_carried_by(health))
    assert ('If (akKiller || GetBaseActorValue("Health") > 0.0)' in out) is guarded
