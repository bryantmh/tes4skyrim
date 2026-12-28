"""The converter's own force-greet roots: greet once, noticed or not; the second then stands a moment.

Vanilla's ForceGreet (0003C1C4) stacks two greet branches: one for an actor that has detected the player, and one
without that test. An actor that notices the player after the second has spoken runs the first too and greets again.
TES4's StartConversation tests no detection, so this root is vanilla's without the first branch, and its greeting
does not test the distance again; every other condition, input, flag and editor name is vanilla's.
See: docs/commentary/tes5_import_package.md#a-scripted-greeting-is-given-once
See: docs/commentary/tes5_import_package.md#a-goodbye-greeting-waits-for-its-result
See: docs/commentary/tes5_import_package.md#a-greeting-under-way-outlasts-the-distance
"""

import struct
from dataclasses import replace

from .custom_roots import RUN_ON_PACKAGE_DATA, branch, procedure, root_record
from .templates import FORCE_GREET, T_BOOL, T_FLOAT, Template
from ..base.writer import pack_subrecord

#: EditorID of the root; a dependent plugin adopts its master's copy by this name.
GREET_ONCE_EDID = 'TES4ForceGreetOnce'

#: EditorID of the root for a greeting whose lines all end the talk: greet once, then wait for the result script.
GREET_THEN_WAIT_EDID = 'TES4ForceGreetThenWait'

#: Root PKDT (type 19), verbatim from vanilla ForceGreet.
_ROOT_PKDT = bytes.fromhex('001000001300020024000000')

#: Editor names (UNAM index, BNAM label, public flag), verbatim from vanilla ForceGreet.
_INPUT_NAMES = (
    (7, 'Topic', 1), (8, 'NPC Wait Location (NPC hangs out here)', 1), (17, 'Player', 0), (22, 'ForceGreetLoc', 0),
    (26, 'AlwaysFalse', 0), (29, 'AllowEating', 1), (30, 'AllowSleeping', 1), (31, 'AllowConversation', 1),
    (32, 'AllowIdleMarkers', 1), (33, 'AllowSitting', 1), (34, 'AllowWandering', 1), (36, 'WanderPreferredPath', 1),
    (40, 'Sandbox While Waiting?', 1), (62, 'Trigger Location (Player here causes forcegreet)', 1),
    (65, 'Greet Using Preferred Path?', 1), (67, 'Energy', 1), (69, 'Allow Special Furniture?', 1),
    (75, "Forcegreet Distance (Don't change ref, just radius)", 1), (79, 'Player must be detected?', 1),
    (81, 'Forcegreet if player on horseback?', 1),
)

#: Vanilla ForceGreet's inputs, with the root's own next input index.
_BASE = replace(FORCE_GREET, formid=0, edid=GREET_ONCE_EDID, xnam=82)

#: Wait's two inputs (DoNothing's names) and the seconds it stands: far past the frames a result script takes.
_WAIT_INPUTS, _WAIT_NAMES, _WAIT_SECONDS = (82, 83), ((82, 'ActualSeconds', 0), (83, 'StopMovement', 0)), 1.0

#: `_BASE` with Wait's inputs.
_BASE_WAIT = replace(_BASE, edid=GREET_THEN_WAIT_EDID, xnam=84, index_list=_BASE.index_list + _WAIT_INPUTS,
                     inputs=_BASE.inputs + (T_FLOAT, T_BOOL),
                     defaults={**_BASE.defaults, len(_BASE.inputs): _WAIT_SECONDS, len(_BASE.inputs) + 1: 1})

#: Vanilla ForceGreet's procedure inputs (PKC2), verbatim: Travel to the player, ForceGreet, Sandbox, Travel to wait.
_APPROACH, _GREET = (0x4B, 0x1A, 0x41), (0x07, 0x16, 0x16)
_SANDBOX = (0x08, 0x1D, 0x1E, 0x1F, 0x20, 0x21, 0x22, 0x24, 0x43, 0x45, 0xFF)
_WAIT = (0x08, 0x1A, 0x41)

#: CTDA functions vanilla's branches test.
_WITHIN_LOCATION, _RIDING, _TO_NEW_SPACE, _HAS_KEYWORD, _PACKAGE_DATA = 325, 327, 358, 560, 612

#: The keyword that bars a greeting, and a condition's Run On: the player.
_BARRING_KEYWORD = 0x000DD631
_ON_PLAYER = (2, 0x14, -1)

_installed = {'fid': 0, 'wait': 0}


def set_greet_once_fid(fid: int) -> None:
    """Record the root's FormID; 0 keeps scripted greetings on vanilla ForceGreet."""
    _installed['fid'] = fid


def greet_once_template() -> Template:
    """The template a scripted greeting uses."""
    fid = _installed['fid']
    return replace(_BASE, formid=fid) if fid else FORCE_GREET


def set_greet_then_wait_fid(fid: int) -> None:
    """Record the goodbye greetings' root; 0 keeps them on greet_once_template()."""
    _installed['wait'] = fid


def greet_then_wait_template() -> Template:
    """The template a greeting uses whose every line ends the conversation."""
    fid = _installed['wait']
    return replace(_BASE_WAIT, formid=fid) if fid else greet_once_template()


def is_force_greet(template) -> bool:
    """True for vanilla's ForceGreet template and these roots."""
    return template.edid in (FORCE_GREET.edid, GREET_ONCE_EDID, GREET_THEN_WAIT_EDID)


def _gate(func: int, value: float, param: int = 0, on: tuple = (0, 0, -1), either: bool = False) -> bytes:
    """CTDA func(param) == value; `on` = (Run On, reference, package input), `either` ORs it with the next."""
    return pack_subrecord('CTDA', struct.pack('<B3xfHHIIIIi', int(either), value, func, 0, param, 0, *on))


def _tree(then: tuple = ()) -> bytes:
    """Stacked { Sequence { Travel to the player ; ForceGreet ; *then } ; Sandbox ; Travel }, the last two while waiting.

    The sequence's last step carries flag 1: its success completes the package.
    """
    unnoticed = _gate(_PACKAGE_DATA, 0.0, 0x4F)
    player_there = _gate(_WITHIN_LOCATION, 1.0, 0x3E, (RUN_ON_PACKAGE_DATA, 0, 0x11))
    settled = _gate(_TO_NEW_SPACE, 0.0)
    barred = _gate(_HAS_KEYWORD, 0.0, _BARRING_KEYWORD, _ON_PLAYER)
    on_foot = (_gate(_RIDING, 0.0, 0, _ON_PLAYER, True), _gate(_PACKAGE_DATA, 1.0, 0x51, either=True))
    approach = procedure('Travel', 0, _APPROACH, (unnoticed, _gate(_WITHIN_LOCATION, 0.0, 0x4B), settled))
    greet = procedure('ForceGreet', int(not then), _GREET, (unnoticed, player_there, *on_foot))
    return branch('Stacked', (
        branch('Sequence', (approach, greet, *then), ctdas=(unnoticed, player_there, settled, barred, *on_foot)),
        procedure('Sandbox', 0, _SANDBOX, (_gate(_PACKAGE_DATA, 1.0, 0x28),)),
        procedure('Travel', 0, _WAIT)))


def _root(fid: int, base: Template, tree: bytes, names: tuple) -> bytes:
    """The PKDT type-19 root record of `base` at `fid`.

    Imports `converter` here: converter imports this module for is_force_greet.
    """
    from .converter import Inputs, package_markers
    root_inputs = Inputs(base)
    root_inputs.set('topic', (1, struct.unpack('<I', b'HELO')[0]))
    return root_record(fid, base.edid, _ROOT_PKDT, base, root_inputs.emit(), tree, names, package_markers())


def greet_once_root_record(fid: int) -> bytes:
    """The scripted greeting's root record at `fid`."""
    return _root(fid, _BASE, _tree(), _INPUT_NAMES)


def greet_then_wait_root_record(fid: int) -> bytes:
    """The goodbye greeting's root record at `fid`."""
    return _root(fid, _BASE_WAIT, _tree((procedure('Wait', 1, _WAIT_INPUTS),)), _INPUT_NAMES + _WAIT_NAMES)
