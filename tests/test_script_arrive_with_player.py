"""People a block moves before it moves the player are put back once the player has arrived."""
from script_convert.release_order import arrive_with_player

#: Arkt's move to the grave as converted from Nehrim's ArktEndeScript.
ARKT = '  TES4Polyfill.MoveTo(Self, MQ16MarkerPlayer, 0, 0, 0, TES4Restrained)'
#: The player's move after it.
PLAYER = '  Game.GetPlayer().MoveTo(MQ16MarkerArantheal)'


def test_the_others_are_put_back_after_the_player():
    """Nehrim's ArktEndeScript: Arkt walks from his marker once the player is at the grave."""
    assert arrive_with_player([ARKT, '  GameHour.SetValue(6.6)', PLAYER, '  x = 1']) == [
        ARKT, '  GameHour.SetValue(6.6)', PLAYER, ARKT.replace('.MoveTo(', '.PutBack('), '  x = 1']


def test_a_move_after_the_player_or_in_another_branch_stays():
    """Only the same straight run of statements ran in the player's frame before the player."""
    after = [PLAYER, ARKT]
    branched = ['  If a', '  ' + ARKT, '  EndIf', PLAYER]
    assert arrive_with_player(after) == after and arrive_with_player(branched) == branched
