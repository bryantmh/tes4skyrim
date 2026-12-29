"""Package roots for the owners of a horse: they mount or get off before a Travel starts.

Skyrim's Travel faults when a loaded actor away from the player has to mount or get off on its first tick; its
Wander does either safely. So each root first runs a Wander while the actor is loaded and rides against what the
package says, and Travel only starts once that is settled.
See: docs/commentary/tes5_import_package.md#a-travel-never-mounts
"""

from dataclasses import replace

from ..record_types.common import get_formid
from .custom_roots import nearer_than_gate, on_input_gate, own_gate, procedure, root_record, stacked
from .templates import T_LOCATION, T_SINGLEREF, TRAVEL, Template

#: EditorIDs of the roots; a dependent plugin adopts its master's copies by these names.
TRAVEL_ON_FOOT_EDID, TRAVEL_RIDING_EDID, FOLLOW_RIDING_EDID = 'TES4TravelOnFoot', 'TES4TravelRiding', 'TES4FollowRiding'

#: CTDA function indices.
GET_DEAD, IS_IN_COMBAT, IS_RIDING_MOUNT, HAS_LOADED_3D, IS_BEING_RIDDEN = 46, 289, 327, 555, 714

#: Within this of the horse an actor mounts at once (Skyrim's own limit is 3000).
MOUNTS_WITHIN = 2900.0

#: Editor indices (UNAM) of the horse and of the area the first step wanders in, above every index the roots use.
HORSE_UNAM, AROUND_UNAM = 30, 31

#: That area: within this of the rider (PLDT type 12, near self). Wander gets on or off once it has a point to go to.
_AROUND_SELF = (12, 0, 512)

#: Root PKDT (type 19), verbatim from vanilla Travel.
_ROOT_PKDT = bytes.fromhex('0000000013000200ffff0000')

#: Editor names (UNAM index, BNAM label, public flag), vanilla Travel's, and the two added ones.
_TRAVEL_NAMES = ((0, 'Place to Travel', 1), (2, 'Ride Horse if possible?', 1), (4, 'Prefer Preferred Path?', 1))
AROUND_NAME, HORSE_NAME = (AROUND_UNAM, 'Mount or get off within:', 1), (HORSE_UNAM, 'Horse', 1)

#: Installed root FormIDs by EditorID, and the horse of each rider's package (0 = several horses).
_installed: dict = {}
_horses: dict = {}


def set_rider_root(edid: str, fid: int) -> None:
    """Record the FormID of root `edid`; 0 leaves its packages on the root they had."""
    _installed[edid] = fid


def index_riders(placed_actors, runners: dict) -> None:
    """Note the horse behind every package of a horse owner.

    `runners`: low-24 package FormID -> the low-24 placed actors that run it.
    """
    owned = {get_formid(rec, 'FormID') & 0xFFFFFF: get_formid(rec, 'XHRS.Horse') for rec in placed_actors}
    _horses.clear()
    for pack, refs in runners.items():
        horses = {owned[ref & 0xFFFFFF] for ref in refs if owned.get(ref & 0xFFFFFF)}
        if horses:
            _horses[pack] = horses.pop() if len(horses) == 1 else 0


def with_step(template: Template, rides: bool) -> Template:
    """`template` with the inputs of the first step: the area around the rider and, to mount, the horse (slot `horse`)."""
    at = len(template.inputs)
    stepped = replace(template, index_list=template.index_list + (AROUND_UNAM,), inputs=template.inputs + (T_LOCATION,),
                      defaults={**template.defaults, at: _AROUND_SELF})
    if not rides:
        return stepped
    return replace(stepped, index_list=stepped.index_list + (HORSE_UNAM,), inputs=stepped.inputs + (T_SINGLEREF,),
                   slots={**template.slots, 'horse': at + 1})


def rider_root(edid: str, template: Template, pack_fid: int):
    """(root `edid` made from `template`, the horse) for a rider's package; None for any other or without that root."""
    horse, fid = _horses.get(pack_fid & 0xFFFFFF), _installed.get(edid, 0)
    if horse is None or not fid or (edid != TRAVEL_ON_FOOT_EDID and not horse):
        return None
    return replace(with_step(template, edid != TRAVEL_ON_FOOT_EDID), formid=fid, edid=edid), horse


def for_rider(inputs, pack_fid: int):
    """`inputs` on the riders' root when a horse owner's package travels, else unchanged."""
    rides = bool(inputs.values.get(inputs.t.slots.get('ride_horse', -1)))
    if inputs.t.formid == TRAVEL.formid:
        edid = TRAVEL_RIDING_EDID if rides else TRAVEL_ON_FOOT_EDID
    elif inputs.t.edid in ('TES4AmbushNear', 'TES4FollowAcross') and rides:
        edid = FOLLOW_RIDING_EDID
    else:
        return inputs
    found = rider_root(edid, inputs.t, pack_fid)
    if found is None:
        return inputs
    inputs.t, horse = found
    inputs.values = {**inputs.t.defaults, **inputs.values}
    if 'horse' in inputs.t.slots:
        inputs.set('horse', (0, horse, 0))
    return inputs


def mount_step(preferred: int, ride: int) -> bytes:
    """A Wander that mounts: run while loaded, on foot, and the horse can be mounted. Arguments are input indices."""
    gates = (own_gate(HAS_LOADED_3D, 1.0), own_gate(IS_RIDING_MOUNT, 0.0),
             nearer_than_gate(HORSE_UNAM, MOUNTS_WITHIN),
             *(on_input_gate(bar, 0.0, HORSE_UNAM) for bar in (GET_DEAD, IS_IN_COMBAT, IS_BEING_RIDDEN)))
    return procedure('Wander', 0, (AROUND_UNAM, preferred, ride, 0xFF), gates)


def _travel_root(fid: int, edid: str, template: Template, step: bytes, names) -> bytes:
    """The PKDT type-19 root at `fid`: Stacked { `step` ; vanilla's Travel }. Imports `converter` here: it imports this."""
    from .converter import Inputs, package_markers
    root_inputs = Inputs(template)
    root_inputs.set_slot(0, (3, 0, 0))
    return root_record(fid, edid, _ROOT_PKDT, template, root_inputs.emit(),
                       stacked(step, procedure('Travel', 1, (0, 2, 4))), names, package_markers())


def travel_on_foot_root(fid: int) -> bytes:
    """The root of a rider's Travel on foot: gets off the horse first."""
    gates = (own_gate(HAS_LOADED_3D, 1.0), own_gate(IS_RIDING_MOUNT, 1.0))
    return _travel_root(fid, TRAVEL_ON_FOOT_EDID, with_step(TRAVEL, False),
                        procedure('Wander', 0, (AROUND_UNAM, 4, 2, 0xFF), gates), _TRAVEL_NAMES + (AROUND_NAME,))


def travel_riding_root(fid: int) -> bytes:
    """The root of a rider's Travel on horseback: mounts first."""
    return _travel_root(fid, TRAVEL_RIDING_EDID, with_step(TRAVEL, True), mount_step(4, 2),
                        _TRAVEL_NAMES + (HORSE_NAME, AROUND_NAME))
