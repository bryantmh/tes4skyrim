"""A poll that waits for the player to be elsewhere keeps passing while its actor is unloaded."""
from script_convert.away_polls import pass_while_away

ARM = ['  If (TES4Polyfill.SafeGameModeGate(Self))', '    RegisterForSingleUpdate(5.0)', '  EndIf']


def _poll(test: str) -> list:
    """A one-test poll body."""
    return ['Float TES4_LastTick = 0.0', 'Event OnUpdate()', *ARM, f'  If ({test})', '    Disable()', '  EndIf', 'EndEvent']


def test_a_poll_that_needs_the_player_gone_passes_on_game_time():
    """The shut gate arms a game-time pass, which runs the poll; a disabled actor stops."""
    out = pass_while_away(_poll('!(Self.GetParentCell() == Player.GetParentCell())'), 'Actor')
    at = out.index('    RegisterForSingleUpdate(5.0)')
    assert out[at - 1:at + 4] == ['    TES4_AwayHours = 0.15', '    RegisterForSingleUpdate(5.0)', '  ElseIf !IsDisabled()',
                                  '    RegisterForSingleUpdateGameTime(TES4_AwayHours)', '  EndIf']
    assert out[-5:] == ['Event OnUpdateGameTime()', '  TES4_AwayHours = 1.0', '  TES4_LastTick = 0.0', '  OnUpdate()',
                        'EndEvent']


def test_other_polls_are_left_alone():
    """A test for the player's presence, and one on an object, change nothing."""
    present = _poll('Self.GetParentCell() == Player.GetParentCell()')
    away = _poll('!(Self.GetParentCell() == Player.GetParentCell())')
    assert pass_while_away(present, 'Actor') is present
    assert pass_while_away(away, 'ObjectReference') is away
