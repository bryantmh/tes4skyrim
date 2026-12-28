"""The converter's own root for a TES4 Wander that never wanders: HoldPosition at its marker, else a Travel to it.

Oblivion's and Fallout's Wander tests its radius first: under 60 units the actor walks back to the place when it is
off it, takes a heading marker's angle and stands. Skyrim's Sandbox shuffles around the place at any radius and with
every allow flag off; HoldPosition stands but takes no heading; Travel takes the heading but moves on once done.
Built like vanilla's HoldPositionWithTravel512, whose distance condition brings a displaced actor back.
See: docs/commentary/tes5_import_package.md#a-wander-under-60-stands
"""

from dataclasses import replace

from ..record_types.common import get_formid, get_int
from .custom_roots import branch, nearer_than_gate, procedure, root_record
from .interrupt_morrowind import HELLO_FIELD
from .templates import T_SINGLEREF, TRAVEL

#: EditorID of the root; a dependent plugin adopts its master's copy by this name.
STAND_AT_EDID = 'TES4StandAt'

#: The Wander radius under which the source engines stand (Oblivion.exe 0x63866D, @fnv 0x008ed420).
STANDS_UNDER = 60

#: How near its marker the source engines want the actor (TESPackage::IsActorWithinPackageRadius, @fnv 0x006768d0).
AT_PLACE = 20.0

#: Editor index (UNAM) of the root's own SingleRef input naming the marker.
MARKER_UNAM = 6

#: Branch flag of vanilla's hold roots; without it the package ends with the Travel and the actor strolls off.
REPEAT_WHEN_COMPLETE = 1

#: Root PKDT (type 19), verbatim from vanilla Sit.
_ROOT_PKDT = bytes.fromhex('0000000013000200fffe0000')

#: Editor names (UNAM index, BNAM label, public flag), vanilla Travel's.
_INPUT_NAMES = ((0, 'Place to Travel', 1), (2, 'Ride Horse if possible?', 1), (4, 'Prefer Preferred Path?', 1),
                (MARKER_UNAM, 'Marker', 1))

#: Vanilla Travel's data inputs plus the marker as a SingleRef (slot `marker`).
_BASE = replace(TRAVEL, formid=0, edid=STAND_AT_EDID, index_list=TRAVEL.index_list + (MARKER_UNAM,),
                inputs=TRAVEL.inputs + (T_SINGLEREF,), slots={**TRAVEL.slots, 'marker': len(TRAVEL.inputs)})

_installed = {'fid': 0}


def set_stand_at_fid(fid: int) -> None:
    """Record the root's FormID; 0 keeps such Wanders on vanilla Sandbox."""
    _installed['fid'] = fid


def stand_at_template():
    """The installed root as a Template, or None when there is none."""
    fid = _installed['fid']
    return replace(_BASE, formid=fid) if fid else None


def stands_at_its_place(rec: dict) -> bool:
    """Whether a Wander has a place (a reference, where it is, its editor location) and a radius under STANDS_UNDER."""
    if HELLO_FIELD in rec or get_int(rec, 'PLDT.Radius', 0) >= STANDS_UNDER:
        return False
    kind = get_int(rec, 'PLDT.Type', -1)
    return kind in (2, 3) or kind == 0 and bool(get_formid(rec, 'PLDT.Location'))


def stand_at_root_record(fid: int) -> bytes:
    """The PKDT type-19 root record at `fid`. Imports `converter` here: converter imports this module."""
    from .converter import Inputs, package_markers
    root_inputs = Inputs(_BASE)
    root_inputs.set_slot(0, (3, 0, 0))
    hold = procedure('HoldPosition', 0, (0,), ctdas=(nearer_than_gate(MARKER_UNAM, AT_PLACE),))
    tree = branch('Stacked', (hold, procedure('Travel', 0, (0, 2, 4))), flags=REPEAT_WHEN_COMPLETE)
    return root_record(fid, STAND_AT_EDID, _ROOT_PKDT, _BASE, root_inputs.emit(), tree, _INPUT_NAMES,
                       package_markers())
