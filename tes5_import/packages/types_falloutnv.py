"""FO3/FNV Dialogue (PKDT type 15) and Patrol (13) packages, package types TES4 lacks.

A Dialogue package walks the actor to its location and talks to its target:
a Conversation with the player opens a conversation, as Skyrim's ForceGreet does.

A Patrol walks a chain of linked references, as Skyrim's does.

See: docs/commentary/tes5_import_package.md#fallout-dialogue-packages
See: docs/commentary/tes5_import_package.md#fallout-linked-references
"""

import math
import struct

from ..base.text_reader import PLAYER_REF_FID, get_formid, get_int
from ..record_types.common import pack_subrecord
from ..record_types.world_falloutnv import is_fallout_source
from .templates import PATROL

#: FO3/FNV PKDT.Type of a Patrol and of a Dialogue package.
FNV_PATROL, FNV_DIALOGUE = 13, 15

#: "Linked reference" as a FO3/FNV PTDT and PLDT type; Skyrim's PTDA and PLDT number it the same.
LINKED_TARGET, LINKED_LOCATION = 3, 6

#: PKDT types the source skips while the linked reference their location names is missing: Travel, Sandbox, Patrol.
_NEEDS_LINK = frozenset({6, 12, FNV_PATROL})

#: Skyrim's HasLinkedRef condition function.
_HAS_LINKED_REF = 362

#: PLDT types naming a reference (0) or a reference alias (8), as PTDA types.
_PATROL_STARTS = {0: 0, 8: 4}

#: How near a patrol point counts as reached, a radius Skyrim.esm's own Patrol packages use.
_POINT_RADIUS = 50.0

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


#: {trigger box a package's PLD2 names: the radius of the sphere through its corners}, FormIDs as converted.
_BOX_RADII = {}


def index_trigger_boxes(packs, refs) -> None:
    """Find the size of each trigger box among `refs` that one of `packs` names as its trigger location.

    See: docs/commentary/tes5_import_package.md#a-trigger-box-is-the-trigger
    """
    _BOX_RADII.clear()
    named = {place for rec in packs if (place := get_formid(rec, 'PLD2.Location'))}
    for rec in refs if named else ():
        if 'XPRM.BoundX' in rec and get_formid(rec, 'FormID') in named:
            corner = math.hypot(*(float(rec[f'XPRM.Bound{axis}']) for axis in 'XYZ'))
            _BOX_RADII[get_formid(rec, 'FormID')] = math.ceil(corner)


def trigger_place(rec: dict):
    """(reference, radius) of a Dialogue package's trigger location (PLD2, a placed reference), else None.

    See: docs/commentary/tes5_import_package.md#placed-player-conversation
    """
    place = get_formid(rec, 'PLD2.Location')
    radius = _BOX_RADII.get(place) or get_int(rec, 'PLD2.Radius', 0)
    if get_int(rec, 'PLD2.Type', -1) != 0 or not place or radius <= 0:
        return None
    return place, radius


def linked_gate(rec: dict) -> bytes:
    """The CTDA `HasLinkedRef == 1` of a package that needs its actor's link to run, else b''.

    See: docs/commentary/tes5_import_package.md#fallout-linked-references
    """
    if get_int(rec, 'PLDT.Type', -1) != LINKED_LOCATION or get_int(rec, 'PKDT.Type', -1) not in _NEEDS_LINK:
        return b''
    return pack_subrecord('CTDA', struct.pack('<B3xfHHIIIII', 0, 1.0, _HAS_LINKED_REF, 0, 0, 0, 0, 0, 0xFFFFFFFF))


def patrol_inputs(rec: dict, loc: bytes, inputs):
    """A Patrol's inputs (`inputs` is the Inputs class): its first point, and a repeatable one's nearest-point start.

    See: docs/commentary/tes5_import_package.md#fallout-linked-references
    """
    kind, value = struct.unpack_from('<iI', loc)
    start = (_PATROL_STARTS[kind], value) if kind in _PATROL_STARTS else (LINKED_TARGET, 0)
    out = inputs(PATROL)
    out.set('target', struct.pack('<iIi', *start, 0))
    out.set('radius', _POINT_RADIUS)
    repeatable = get_int(rec, 'PKPT.Repeatable', 0)
    out.set('repeatable', repeatable)
    out.set('start_nearest', repeatable)
    return out


def travel_goal(loc: bytes) -> bytes:
    """A Travel's PLDT payload with no radius in a Fallout source: Fallout walks to the point itself.

    See: docs/commentary/tes5_import_package.md#fallout-travel-walks-to-the-point
    """
    return loc[:8] + bytes(4) if is_fallout_source() and len(loc) == 12 else loc
