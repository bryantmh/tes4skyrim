"""Redguard's doors that never open: all their script does is have Cyrus say that they are locked.

See: docs/commentary/tes4_export_redguard.md#sealed-doors
"""

from .redguard_script import tag_string
from .redguard_soup import AssignStmt

#: The functions such a script may ask before it speaks, and the one it speaks with.
ASKS, SAYS = ('ACTIVATE', 'ActiveItem', 'PlayerDistance', 'PlayerLooking', 'Wait'), 'RTXp'
#: The ENGLISH.RTX tags of "It's locked." and of "It won't fit.", said of a key in hand.
LOCKED, NO_FIT = 'cloc', 'cwof'


def never_opens(library, scene: str, actor: str) -> bool:
    """Whether the script `actor` (upper case) can do nothing but say its thing is locked."""
    calls = [call for call in library.calls(scene) if call.actor.upper() == actor]
    says, asks = library.function_id(SAYS), {library.function_id(name) for name in ASKS}
    said = {tag_string(call.args[0] or 0) for call in calls if call.function == says}
    return (LOCKED in said and said <= {LOCKED, NO_FIT} and {call.function for call in calls} <= asks | {says}
            and not _assigns(library.scripts(scene)[0][actor].body))


def _assigns(body: list) -> bool:
    """Whether any statement in `body` sets a flag or a variable."""
    return any(isinstance(st, AssignStmt) or _assigns(getattr(st, 'body', [])) for st in body)
