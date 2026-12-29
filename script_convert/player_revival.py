"""`Player.Resurrect` puts the player back into the view they died in.

Skyrim never revives its player, so its death camera, which also slows the world, would stay for good.
See: docs/commentary/script_convert.md#a-revived-player-leaves-the-death-camera
"""
from tes5_import.dialogue.say_topics import PLAYER_TOKENS

#: Whether the player is in third person, noted at the end of every poll pass.
VIEW_VAR = 'TES4_ThirdPerson'

#: The line that notes it.
VIEW_NOTE = f'{VIEW_VAR} = TES4Polyfill.InThirdPerson({VIEW_VAR})'


def revive_player(ctx, call):
    """The player's revival with the view the poll noted, or None for any other actor."""
    if (call.ref or '').lower() not in PLAYER_TOKENS:
        return None
    if not ctx.sc.can_halt:
        return 'TES4Polyfill.RevivePlayer(false)'
    ctx.sc.revives_player = True
    return f'TES4Polyfill.RevivePlayer({VIEW_VAR})'


REVIVAL_HANDLERS = {'resurrect': revive_player}
