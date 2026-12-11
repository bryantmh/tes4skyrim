#!/usr/bin/env python3
"""Press the player's attack button (or any control: `--event Forward`) in a running test instance, the way the
input arrives.

`player.sae` sends a graph event and skips the engine's input path; this hands
the engine's own AttackBlockHandler a ButtonEvent for the "Right Attack/Block"
user event, so the action dispatcher, the attack-hold logic and every hook on
them run as for a real click: one press, held-frames while the button stays
down, one release.

Usage:
    python tools/live/attack_button.py --instance 1 [--hold 0.15] [--taps 1] [--gap 0.5] [--event Back]

`--event` names a controlmap user event; its handler is the PlayerControls member whose RTTI class is
EVENT_HANDLERS' entry (Forward/Back/Strafe Left/Strafe Right: MovementHandler, a keyboard key).

Chain (1.6.1170; ids are Address Library ids, RVAs are this build's):
    PlayerControls singleton           id 400864 (pointer)
    its AttackBlockHandler             the member whose RTTI class is AttackBlockHandler (vtable RVA 0x18b6df0)
    AttackBlockHandler::ProcessButton  vtable slot 4 (0x79f0d0): (handler, event, controls+0x24)
    ButtonEvent                        vtable RVA 0x18b6cf8; device +0x8, type +0xC (0 button),
                                       next +0x10, user event +0x18 (BSFixedString), id +0x20,
                                       value +0x28, held seconds +0x2c
See: docs/commentary/headless_testing.md#attack-button
"""
from __future__ import annotations

import argparse
import struct
import time

from tools.live import runtime_input, test_instance
from tools.live.game_bridge import Bridge, BridgeError

PLAYER_CONTROLS_ID = 400864
BUTTON_EVENT_VTABLE_RVA = 0x18b6cf8
PROCESS_BUTTON_SLOT = 4
CONTROLS_DATA = 0x24
CONTROLS_SCAN = 0x200
USER_EVENT = 'Right Attack/Block'
#: user event: (handler RTTI class, device, key id); device 0 keyboard (DirectInput scan code), 1 mouse.
EVENT_HANDLERS = {'Right Attack/Block': ('AttackBlockHandler', 1, 0), 'Forward': ('MovementHandler', 0, 0x11),
                  'Back': ('MovementHandler', 0, 0x1F), 'Strafe Left': ('MovementHandler', 0, 0x1E),
                  'Strafe Right': ('MovementHandler', 0, 0x20), 'Toggle Always Run': ('ToggleRunHandler', 0, 0x3A)}
FRAME = 1 / 30


def read_u64(bridge: Bridge, address: int) -> int:
    """The qword at `address`."""
    return struct.unpack('<Q', bytes.fromhex(bridge.readmem(address=address, length=8)['hex'].replace(' ', '')))[0]


def rtti_name(bridge: Bridge, base: int, vtable: int) -> str:
    """The MSVC RTTI type name behind `vtable` ('' when unreadable)."""
    try:
        type_rva = struct.unpack('<I', bytes.fromhex(bridge.readmem(
            address=read_u64(bridge, vtable - 8) + 12, length=4)['hex'].replace(' ', '')))[0]
        name = bytes.fromhex(bridge.readmem(address=base + type_rva + 16, length=64)['hex'].replace(' ', ''))
        return name.split(bytes(1))[0].decode()
    except (BridgeError, ValueError, struct.error):
        return ''


def control_handler(bridge: Bridge, base: int, cls: str) -> tuple:
    """(PlayerControls, its member handler whose RTTI class is `cls`)."""
    controls = read_u64(bridge, bridge.resolve(id=PLAYER_CONTROLS_ID)['address'])
    raw = bytes.fromhex(bridge.readmem(address=controls, length=CONTROLS_SCAN)['hex'].replace(' ', ''))
    for off in range(0, CONTROLS_SCAN, 8):
        ptr = struct.unpack_from('<Q', raw, off)[0]
        try:
            if ptr > 0x10000 and rtti_name(bridge, base, read_u64(bridge, ptr)) == f'.?AU{cls}@@':
                return controls, ptr
        except BridgeError:
            continue
    raise SystemExit(f'no {cls} in PlayerControls')


class Button:
    """One ButtonEvent in game memory, re-sent with new value / held seconds."""

    def __init__(self, bridge: Bridge, event: str = USER_EVENT):
        """Build the event for the user event `event` and resolve its handler."""
        self.bridge = bridge
        base = bridge.resolve(id=PLAYER_CONTROLS_ID)['module_base']
        cls, device, key = EVENT_HANDLERS[event]
        controls, self.handler = control_handler(bridge, base, cls)
        self.data = controls + CONTROLS_DATA
        self.process = read_u64(bridge, read_u64(bridge, self.handler) + 8 * PROCESS_BUTTON_SLOT)
        self.event = bridge.alloc(0x40)
        name = bridge.alloc(16)
        bridge.writemem(name, bytes(16))
        bridge.call(id=runtime_input.FIXED_STRING_CTOR_ID, args_=[name, bridge.put_string(event)])
        bridge.writemem(self.event, struct.pack('<QIIQQI4xff', base + BUTTON_EVENT_VTABLE_RVA, device, 0, 0,
                                                read_u64(bridge, name), key, 0.0, 0.0))

    def send(self, value: float, held: float) -> None:
        """Hand the handler the event with this value and held time."""
        self.bridge.writemem(self.event + 0x28, struct.pack('<ff', value, held))
        self.bridge.call(address=self.process, args_=[self.handler, self.event, self.data])

    def tap(self, hold: float) -> None:
        """Press, keep it down `hold` seconds (a held frame each tick), release."""
        self.send(1.0, 0.0)
        start = time.time()
        while time.time() - start < hold:
            time.sleep(FRAME)
            self.send(1.0, time.time() - start)
        self.send(0.0, time.time() - start)


def main() -> None:
    """Parse arguments and tap."""
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('--instance', type=int, default=1)
    ap.add_argument('--hold', type=float, default=0.15, help='seconds the button stays down')
    ap.add_argument('--taps', type=int, default=1)
    ap.add_argument('--gap', type=float, default=0.5, help='seconds between taps')
    ap.add_argument('--event', default=USER_EVENT, choices=sorted(EVENT_HANDLERS), help='the control pressed')
    args = ap.parse_args()
    test_instance.use_instance(args.instance)
    with Bridge(test_instance.PIPE) as bridge:
        button = Button(bridge, args.event)
        for i in range(args.taps):
            if i:
                time.sleep(args.gap)
            button.tap(args.hold)
    print(f'{args.taps} tap(s) of {args.hold:.2f} s sent')


if __name__ == '__main__':
    main()
