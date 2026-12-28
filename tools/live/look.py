"""Frames a reference for proof: the free camera placed at a view of it and aimed at its center (AE 1.6.1170).

The free camera's state (PlayerCamera +0x28 while `tfc` is on) keeps its position at +0x30 (x, y, z) and its
pitch and yaw at +0x3C / +0x40 in radians; writing them moves the camera (measured 2026-12-20 on instance 1:
the state read the player's eye point and facing, and a written pose framed Dar-Ma in Chorrol). `tfc 1` freezes
the world while the camera is placed and the frame taken: at --fast a moving NPC walks a few hundred units in the
time of three bridge requests. Test code only; no pre-AE addresses.

See: docs/plans/e2e_blast_radius_and_proof.md#look-the-tool-frames-the-subject
"""
import math
import re
import struct

from tools.live.game_bridge import Bridge

#: Address Library id of the PlayerCamera singleton (AE).
PLAYER_CAMERA = 400802
#: Address Library id of the Main singleton (AE), and its world-frozen flag.
MAIN, OFF_FREEZE_TIME = 403449, 0x16
#: PlayerCamera's current state, and the free camera state's position and pitch/yaw.
OFF_STATE, OFF_POSE = 0x28, 0x30
#: Views: degrees around the subject from its facing, horizontal distance, eye height, aim height above its feet.
VIEWS = {'front': (0, 230, 110, 90), 'side': (90, 260, 110, 80), 'back': (180, 230, 110, 90),
         'top': (180, 120, 420, 60), 'face': (0, 45, 120, 118)}
#: The player's eye above the feet in first person (measured on a bottle 200 away, 2026-12-27).
EYE_HEIGHT = 112.0
#: Farther than this from the player, a reference is outside the loaded area (another cell or worldspace).
LOADED = 20000.0
#: A camera state's id, and the free camera's.
OFF_STATE_ID, FREE = 0x18, 3
#: The player's reference, and the Address Library ids (AE) of Game.ForceFirstPerson and ForceThirdPerson.
PLAYER, FIRST_PERSON, THIRD_PERSON = 0x14, 55564, 55565


class NotInView(Exception):
    """The reference cannot be framed (not loaded near the player)."""


def number(text: str) -> float:
    """The number in a console answer."""
    found = re.search(r'>>\s*(-?[\d.]+(?:e[+-]?\d+)?)', text)
    if not found:
        raise NotInView('no answer: %s' % text.strip())
    return float(found.group(1))


def asked(bridge: Bridge, ref: int, command: str) -> float:
    """The number the console answers `command` with, asked of reference `ref` or of the player."""
    return number(bridge.console('player.' + command) if ref == PLAYER else bridge.console(command, ref=ref))


def show_body(bridge: Bridge, ref: int, shown: bool) -> None:
    """Draws the player's own body (third person) before a view of the player, or gives first person back after it."""
    if ref == PLAYER:
        bridge.call(id=THIRD_PERSON if shown else FIRST_PERSON, args_=[0, 0, 0])


def u64(bridge: Bridge, address: int = None, id: int = None) -> int:
    """8 bytes of the game at `address` (or Address Library `id`)."""
    return struct.unpack('<Q', bytes.fromhex(bridge.readmem(address=address, id=id, length=8)['hex']))[0]


def is_free(bridge: Bridge) -> bool:
    """Whether the camera's current state is the free camera, read from the game's memory."""
    state = u64(bridge, u64(bridge, id=PLAYER_CAMERA) + OFF_STATE)
    return struct.unpack('<I', bytes.fromhex(bridge.readmem(address=state + OFF_STATE_ID, length=4)['hex']))[0] == FREE


def body_scale(bridge: Bridge, ref: int) -> float:
    """How large `ref` is against a person, when it is smaller: a gremlin is seen from his own height."""
    said = bridge.console('player.getscale') if ref == PLAYER else bridge.console('getscale', ref=ref)
    return min(1.0, max(0.15, number(said.replace('with base', '>>').rpartition('(')[2] or said)))


def free_camera(bridge: Bridge, freeze: bool) -> None:
    """Turns the free camera on (`tfc 1` freezes the world as well), whatever it was before."""
    if is_free(bridge):
        bridge.console('tfc')
    bridge.console('tfc 1' if freeze else 'tfc')
    if not is_free(bridge):
        raise NotInView('tfc did not turn the free camera on')


def release(bridge: Bridge) -> None:
    """Gives the camera back to the player and unfreezes the world, even once the free camera is off."""
    if is_free(bridge):
        bridge.console('tfc')
    bridge.writemem(u64(bridge, id=MAIN) + OFF_FREEZE_TIME, bytes(1))


def pose(where: tuple, facing: float, view: str, dist: float, size: float = 1.0) -> tuple:
    """(eye x, y, z, pitch, yaw) for `view` of a reference standing at `where` facing `facing` radians, `size` a person's."""
    around, default, height, aim = VIEWS[view]
    default, height, aim = default * size, height * size, aim * size
    side = facing + math.radians(around)
    reach = dist or default
    eye = (where[0] + reach * math.sin(side), where[1] + reach * math.cos(side), where[2] + height)
    return facing_point(eye, (where[0], where[1], where[2] + aim))


def facing_point(eye: tuple, target: tuple) -> tuple:
    """The camera pose at `eye` looking at `target`."""
    dx, dy, dz = (t - e for t, e in zip(target, eye))
    return eye + (-math.atan2(dz, math.hypot(dx, dy)), math.atan2(dx, dy))


def aim(bridge: Bridge, ref: int, view: str = 'side', dist: float = 0.0) -> tuple:
    """Places the (already free) camera at `view` of reference `ref`; the pose written."""
    if ref != PLAYER and asked(bridge, ref, 'getdistance player') > LOADED:
        raise NotInView('%08X is not in the loaded area around the player' % ref)
    where = tuple(asked(bridge, ref, 'getpos %s' % axis) for axis in 'xyz')
    facing = math.radians(asked(bridge, ref, 'getangle z'))
    return place(bridge, pose(where, facing, view, dist, body_scale(bridge, ref)))


def place(bridge: Bridge, written: tuple) -> tuple:
    """Puts the (already free) camera at an (x, y, z, pitch, yaw), checking that it took it."""
    if not is_free(bridge):
        raise NotInView('the free camera is off: another state keeps pointers where the pose goes')
    state = u64(bridge, u64(bridge, id=PLAYER_CAMERA) + OFF_STATE)
    bridge.writemem(state + OFF_POSE, struct.pack('<5f', *written))
    landed = struct.unpack('<5f', bytes.fromhex(bridge.readmem(address=state + OFF_POSE, length=20)['hex']))
    turns = [abs(math.remainder(a - b, math.tau)) for a, b in zip(written[3:], landed[3:])]
    if max(abs(a - b) for a, b in zip(written[:3], landed[:3])) > 1.0 or max(turns) > 0.01:
        raise NotInView('the camera did not take the pose (is tfc on?)')
    return written


def sight(bridge: Bridge, ref: int, up: float) -> str:
    """The player, in first person, puts the crosshair `up` units above the origin of `ref`; the angles set.

    See: docs/commentary/headless_testing.md#a-gun-is-aimed-at-a-thing
    """
    bridge.call(id=FIRST_PERSON, args_=[0, 0, 0])
    x, y, z = (asked(bridge, PLAYER, 'getpos %s' % axis) for axis in 'xyz')
    tx, ty, tz = (asked(bridge, ref, 'getpos %s' % axis) for axis in 'xyz')
    pitch, yaw = (math.degrees(turn) for turn in facing_point((x, y, z + EYE_HEIGHT), (tx, ty, tz + up))[3:])
    bridge.console('player.setangle z %.2f' % (yaw % 360))
    bridge.console('player.setangle x %.2f' % pitch)
    return 'sighted at pitch %.1f, heading %.1f' % (pitch, yaw % 360)


def parse(words: list) -> tuple:
    """`look <ref> [view] [dist]` words of a case step -> (ref, view, dist); (None, 'side', 0) without `look`."""
    if 'look' not in words:
        return None, 'side', 0.0
    rest = words[words.index('look') + 1:]
    view = rest[1] if len(rest) > 1 and rest[1] in VIEWS else 'side'
    dist = float(rest[2]) if len(rest) > 2 else 0.0
    return rest[0], view, dist
