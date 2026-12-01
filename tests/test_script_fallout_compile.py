"""Fallout 3 scripts that failed to compile, and broke MQ01 through the scripts naming their types."""
import pytest

from script_convert.converter import ScriptConverter
from script_convert.cross_ref import CrossRefGraph
from script_convert.emit import script as _S
from script_convert.tes4 import nodes as N
from script_convert.tes4.lexer import tokenize
from script_convert.tes4.parser import Mode, parse


@pytest.fixture
def converter():
    """A converter over an empty cross-reference graph."""
    return ScriptConverter(CrossRefGraph())


def _lines(converter, source, extends='ObjectReference'):
    """Every line the first statement of `source` emits, newline-joined."""
    body = [s for s in parse(source, Mode.FRAGMENT).body if not isinstance(s, N.Blank)]
    return '\n'.join(ln.strip() for ln in _S.emit_stmt(converter, body[0], extends, 0))


def test_every_unknown_call_in_an_or_chain_is_inert(converter):
    """`IsLimbGone -1 || IsLimbGone 0 || ...` (FO3 RobcoRobotScript): each term 0, none becomes its argument."""
    out = _lines(converter, 'if IsLimbGone -1 || IsLimbGone 0 || IsLimbGone 1\nset x to 1\nendif')
    assert out.splitlines()[0].startswith('If 0 || 0 || 0')


def test_a_redundant_name_before_a_comparand_still_drops(converter):
    """`GetDistance Player <= Player 500` keeps reading as `<= 500`."""
    assert _lines(converter, 'if GetDistance Player <= Player 500\nendif').startswith(
        'If GetDistance(Game.GetPlayer()) <= 500')


def test_a_bare_fallout_function_is_inert(converter):
    """GetKillingBlowLimb has no Papyrus spelling: an inert false, not an undefined name."""
    out = _lines(converter, 'if GetKillingBlowLimb == 1\nendif')
    assert 'GetKillingBlowLimb ==' not in out.split(';')[0]


def test_fallout_tan_with_the_arc_flag_is_arctangent(converter):
    """FO3 `tan x 1` is the arc function (MQ11LDPrimeSCRIPT aims its marker with it)."""
    assert _lines(converter, 'set ang to tan fvar 1') == 'ang = Math.atan(fvar)'


def test_sca_on_a_named_actor_acts_on_it(converter):
    """`SCAOnActor Player` in a door script stops the player's alarm, not the door's."""
    out = _lines(converter, 'SCAOnActor Player')
    assert out.startswith(('Game.GetPlayer().', '(Game.GetPlayer() as Actor).'))
    assert out.endswith('.StopCombatAlarm()')


def test_playsound3d_in_a_quest_plays_at_the_player(converter):
    """A quest has no reference to play a 3D sound at (FO3 MS18QuestScript)."""
    assert _lines(converter, 'Playsound3D AMBPowerUp', 'Quest') == 'AMBPowerUp.Play(Game.GetPlayer())'


def test_a_stray_control_character_is_blank():
    """FO3 dialogue results carry a DEL; the lexer drops it rather than handing it to Papyrus."""
    assert [t.text for t in tokenize('  \x7f  ;note')] == [';note', '']


def test_get_pc_sleep_hours_in_menu_mode_is_the_sleep_idiom(converter):
    """FO3 MS10QuestScript's `GetPCSleepHours > 0` in a bare MenuMode block runs on sleep."""
    src = 'scn T\nshort x\nbegin MenuMode\nif ( GetPCSleepHours > 0 )\nset x to 1\nendif\nend\n'
    out = converter.convert_standalone('T', src, 'Quest', 'T')
    assert 'Event OnSleepStart(' in out
    assert 'If (TES4_PCSleeping > 0)' in out


def test_a_say_its_script_waits_on_asks_until_it_begins(converter):
    """CG03MrBrotchSCRIPT: a poll's `Say T` with `begin SayToDone T` survives an ambient hello; others stay plain.

    See: docs/commentary/script_convert.md#saytodone
    """
    body = 'scn T\nshort t\nbegin GameMode\nif t == 0\nSay CG03BrotchSpeech 1\nset t to 1\nendif\nend\n'
    waits = converter.convert_standalone('T', body + 'begin SayToDone CG03BrotchSpeech\nset t to 0\nend\n',
                                         'Actor', 'T')
    plain = converter.convert_standalone('T', body, 'Actor', 'T')
    assert 'TES4Polyfill.SayUntilBegun(Self, CG03BrotchSpeech)' in waits
    assert 'Self.Say(CG03BrotchSpeech)' in plain and 'SayUntilBegun' not in plain
