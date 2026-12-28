"""Fallout 3 scripts that failed to compile, and broke MQ01 through the scripts naming their types."""
import pytest

from script_convert.converter import ScriptConverter
from script_convert.cross_ref import CrossRefGraph
from script_convert.emit import script as _S
from script_convert.say_to_done import say_to_done_hooks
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


def test_a_topicless_say_to_done_hooks_topics_said_outside_its_script():
    """LucasSimmsScript: a package's `sayTo player MS11LucasSimmsSayToPlayer` still runs his topic-less block.

    See: docs/commentary/script_convert.md#saytodone
    """
    by_type = {'DIAL': [{'EditorID': 'HelloTopic', 'FormID': '0003DBCD'},
                        {'EditorID': 'OwnTopic', 'FormID': '00000AAA'}],
               'SCPT': [{'EditorID': 'LucasSimmsScript',
                         'SCTX': 'scn LucasSimmsScript\nbegin SayToDone\nset talking to 0\nend\n'},
                        {'EditorID': 'NamedOnly',
                         'SCTX': 'scn NamedOnly\nbegin SayToDone OwnTopic\nset t to 0\nend\n'}]}
    hooks = say_to_done_hooks(by_type, {'0003DBCD'})
    assert hooks['0003DBCD'] == [('TES4_LucasSimmsScript', 'TES4_SayToDone')]
    assert hooks['00000AAA'] == [('TES4_NamedOnly', 'TES4_SayToDone_owntopic')]


def test_karma_reads_and_writes_the_global_or_the_rank(converter):
    """RewardKarma (a loss too) and the player's karma use TES4Karma; another actor's, TES4KarmaRank scaled.

    See: docs/commentary/tes_runtime_karma.md#scripts
    """
    body = ('scn T\nfloat k\nref who\nbegin GameMode\nRewardKarma 50\nplayer.RewardKarma -100\n'
            'set k to player.GetAV Karma\nmodactorvalue karma -15\nset k to who.GetAV Karma\nend\n')
    out = converter.convert_standalone('T', body, 'Actor', 'T')
    assert 'GlobalVariable Property TES4Karma Auto' in out and 'Faction Property TES4KarmaRank Auto' in out
    assert 'TES4Karma.Mod(50)' in out and 'TES4Karma.Mod(-100)' in out
    assert 'k = TES4Karma.GetValue()' in out
    assert 'TES4_Attributes.ModifyCustomSkill(Self, TES4KarmaRank, (-15) / 20.0)' in out
    assert 'k = (TES4_Attributes.ReadCustomSkill(who, TES4KarmaRank) * 20.0 - 1000.0)' in out


def test_three_valued_reads_compare_as_numbers(converter):
    """GetLocked and GetMapMarkerVisible answer 0 / 1 / 2, so `== 2` can hold; a real Bool's `== 2` cannot.

    See: docs/commentary/script_convert.md#a-bool-against-another-number
    """
    assert _lines(converter, 'if MyTerm.GetLocked == 2\nendif').startswith('If TES4Polyfill.GetLocked(MyTerm) == 2')
    assert _lines(converter, 'if MyTerm.GetLocked == 1\nendif').startswith('If TES4Polyfill.GetLocked(MyTerm) == 1')
    assert _lines(converter, 'if MyMarker.GetMapMarkerVisible == 2\nendif').startswith(
        'If TES4Polyfill.GetMapMarkerVisible(MyMarker) == 2')
    assert _lines(converter, 'if MyRef.GetDead == 2\nendif').startswith('If (MyRef.IsDead() as Int) == 2')


def test_a_guns_fire_script_reaches_the_runtime(converter):
    """The C-4 detonator's and Euclid's C-Finder's OnFire blocks and their three commands survive."""
    src = 'scn T\nshort hit\nbegin OnFire\nplayer.DetonatePlacedExplosives\nend\n'
    out = converter.convert_standalone('T', src, 'ObjectReference', 'T')
    assert 'Event OnTES4Fire()' in out
    assert 'SendModEvent("LegacyRuntimeDetonate")' in out
    placed = _lines(converter, 'set hit to PlaceAtReticle Target 1 0 12000')
    assert placed.startswith('hit = TES4_Reticle.Place(Target, ')
    swap = _lines(converter, r'SwapTexture player "##Screen:0" "weapons\gun\Ok"')
    assert swap.endswith('.SendModEvent("LegacyRuntimeSwapTexture", "##Screen:0|Textures/tes4/weapons/gun/Ok.dds")')


@pytest.mark.parametrize('source, expected', [
    ('if GetQuestCompleted MyQuest', 'If MyQuest.IsCompleted()'), ('if GetQC MyQuest == 1', 'If MyQuest.IsCompleted()'),
    ('if GetQuestCompleted MyQuest == 0', 'If !(MyQuest.IsCompleted())'), ('if GetQR MyQuest', 'If MyQuest.IsRunning()')])
def test_fallouts_quest_state_reads_are_natives(converter, source, expected):
    """GetQuestCompleted and the short GetQC and GetQR read the quest, not an inert false."""
    assert _lines(converter, f'{source}\nendif').startswith(expected)


def test_casino_winnings_are_decided_in_a_chain(converter):
    """The level is 0 and stays in the chain: dropped, `bBanned == 0` alone banned every new player."""
    line = _lines(converter, 'if GetCasinoWinningsLevel MyCasino >= 4 && bBanned == 0\nendif').splitlines()[0]
    assert line.startswith('If 0 >= 4 && ')


def test_is_actor_ref_essential_reads_the_actor(converter):
    """The bare name never resolves to a record."""
    assert 'IsEssential()' in _lines(converter, 'if IsActorRefEssential != 1\nendif', 'Actor')


def test_a_fragments_nested_declaration_is_a_local(converter):
    """`Short bRand` inside an `if` of a package's OnChange script is declared at the function's top."""
    lines = converter.convert_fragment('if x\nshort bRand\nset bRand to 5\nendif', 'TopicInfo')
    assert lines[0].strip() == 'Int bRand = 0'


def test_a_reference_is_never_another_number(converter):
    """`MyDoor != 3` holds whatever the door is, and `== 3` never does."""
    src = ('scn T\nref MyDoor\nbegin GameMode\nif MyDoor != 3\nMyDoor.Disable\nendif\n'
           'if MyDoor == 3\nMyDoor.Enable\nendif\nend\n')
    out = converter.convert_standalone('T', src, 'ObjectReference', 'T')
    assert 'If True' in out and 'If False' in out


def test_character_generation_is_read_back(converter, monkeypatch):
    """`GetInCharGen` reads what `SetInCharGen` wrote."""
    monkeypatch.setattr(type(converter), 'fallout_source', True)
    assert _lines(converter, 'SetInCharGen 1').startswith('TES4InCharGen.SetValue(1)')
    assert _lines(converter, 'if GetInCharGen == 1\nendif').startswith('If TES4InCharGen.GetValue() == 1')


def test_a_fragments_bare_disabled_test_reads_its_actor(converter):
    """In a package's result script `GetDisabled` is the actor running it, never the package."""
    lines = converter.convert_fragment('if GetDisabled != 1\nPlayIdle LooseNPCTaking\nendif', 'TopicInfo')
    assert 'GetDisabled(akSpeakerRef, ' in '\n'.join(lines)


def test_a_moves_offset_may_be_a_global(converter):
    """`moveto player 0 -20 <global>` passes the global's value, and a number as it is."""
    out = _lines(converter, 'MyRef.moveto player 0 -20 GameHour')
    assert ', 0, -20, GameHour.GetValue(), ' in out
