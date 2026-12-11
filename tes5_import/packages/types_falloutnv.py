"""FO3/FNV Dialogue packages (PKDT type 15), a package type TES4 lacks.

A Dialogue package walks the actor to its location and talks to its target:
a Conversation with the player opens a conversation, as Skyrim's ForceGreet does.

See: docs/commentary/tes5_import_package.md#fallout-dialogue-packages
"""

from ..base.text_reader import PLAYER_REF_FID, get_formid, get_int
from ..record_types.world_falloutnv import is_fallout_source

#: FO3/FNV PKDT.Type of a Dialogue package.
FNV_DIALOGUE = 15

#: The TES4-lineage GREETING and HELLO topics, opened through the owning quest's own greeting instead.
_SHARED_TOPICS = frozenset({0xC8, 0xD2})


def dialogue_topic(rec: dict) -> int:
    """A Dialogue package's topic; 0 opens the quest's own greeting."""
    topic = get_formid(rec, 'PKDD.Topic')
    return 0 if (topic & 0xFFFFFF) in _SHARED_TOPICS else topic


def _player_dialogue(rec: dict) -> bool:
    """A FO3/FNV Dialogue package aimed at the player."""
    return (is_fallout_source() and get_int(rec, 'PKDT.Type', -1) == FNV_DIALOGUE
            and get_formid(rec, 'PTDT.Target') == PLAYER_REF_FID)


def is_player_conversation(rec: dict) -> bool:
    """A FO3/FNV Dialogue package that opens a conversation with the player: a force greet."""
    return _player_dialogue(rec) and rec.get('PKDD.Type') != 'SayTo'


def says_to_player(rec: dict) -> bool:
    """A FO3/FNV Dialogue package that says its topic to the player, with no conversation."""
    return _player_dialogue(rec) and rec.get('PKDD.Type') == 'SayTo'


def trigger_place(rec: dict):
    """(reference, radius) of a Dialogue package's trigger location (PLD2, a placed reference), else None.

    See: docs/commentary/tes5_import_package.md#placed-player-conversation
    """
    place = get_formid(rec, 'PLD2.Location')
    radius = get_int(rec, 'PLD2.Radius', 0)
    if get_int(rec, 'PLD2.Type', -1) != 0 or not place or radius <= 0:
        return None
    return place, radius


def travel_goal(loc: bytes) -> bytes:
    """A Travel's PLDT payload with no radius in a Fallout source: Fallout walks to the point itself.

    See: docs/commentary/tes5_import_package.md#fallout-travel-walks-to-the-point
    """
    return loc[:8] + bytes(4) if is_fallout_source() and len(loc) == 12 else loc
