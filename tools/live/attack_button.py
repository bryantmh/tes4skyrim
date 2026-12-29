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
The menu keys (Right, Left, Up, Down, Accept, Cancel, Journal, Quick Stats, and an item menu's RightEquip, LeftEquip) have no player handler: use them with `--dispatch`.
`--dispatch` sends the event to every sink of the input event source instead, as a key press reaches
them: PlayerControls, the menus, and SKSE's (Papyrus OnKeyDown).

Chain (1.6.1170; ids are Address Library ids, RVAs are this build's):
    PlayerControls singleton           id 400864 (pointer)
    its AttackBlockHandler             the member whose RTTI class is AttackBlockHandler (vtable RVA 0x18b6df0)
    AttackBlockHandler::ProcessButton  vtable slot 4 (0x79f0d0): (handler, event, controls+0x24)
    ButtonEvent                        vtable RVA 0x18b6cf8; device +0x8, type +0xC (0 button),
                                       next +0x10, user event +0x18 (BSFixedString), id +0x20,
                                       value +0x28, held seconds +0x2c
    input event source                 id 402776 (pointer): its sinks' array at +0, their count at +0x10
                                       (ConsoleHotkeyManager, MenuControls, PlayerControls, SKSE's,
                                       BGSMoviePlayer); ProcessEvent is slot 1: (sink, &event, source)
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
INPUT_SOURCE_ID = 402776
PROCESS_EVENT_SLOT = 1
CONTROLS_DATA = 0x24
CONTROLS_SCAN = 0x200
USER_EVENT = 'Right Attack/Block'
#: user event: (handler RTTI class, device, key id); device 0 keyboard (DirectInput scan code), 1 mouse.
EVENT_HANDLERS = {'Right Attack/Block': ('AttackBlockHandler', 1, 0), 'Left Attack/Block': ('AttackBlockHandler', 1, 1),
                  'Forward': ('MovementHandler', 0, 0x11),
                  'Back': ('MovementHandler', 0, 0x1F), 'Strafe Left': ('MovementHandler', 0, 0x1E),
                  'Strafe Right': ('MovementHandler', 0, 0x20), 'Toggle Always Run': ('ToggleRunHandler', 0, 0x3A),
                  'Jump': ('JumpHandler', 0, 0x39), 'Ready Weapon': ('ReadyWeaponHandler', 0, 0x13), 'Sneak': ('SneakHandler', 0, 0x1D),
                  'Activate': ('ActivateHandler', 0, 0x12), 'Toggle POV': ('TogglePOVHandler', 0, 0x21),
                  'Right': ('', 0, 0xCD), 'Left': ('', 0, 0xCB), 'Up': ('', 0, 0xC8), 'Down': ('', 0, 0xD0),
                  'Accept': ('', 0, 0x1C), 'Journal': ('', 0, 0x24), 'Item Zoom': (None, 0, 0x2e),
                  'Cancel': ('', 0, 0x01), 'Quick Stats': ('', 0, 0x23),
                  'RightEquip': ('', 1, 0), 'LeftEquip': ('', 1, 1)}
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


def input_sinks(bridge: Bridge) -> list:
    """[(input event source, sink, its ProcessEvent)] for every sink on the engine's input event source."""
    source = read_u64(bridge, bridge.resolve(id=INPUT_SOURCE_ID)['address'])
    data = read_u64(bridge, source)
    count = struct.unpack('<I', bytes.fromhex(bridge.readmem(address=source + 0x10, length=4)['hex']))[0]
    sinks = [read_u64(bridge, data + 8 * k) for k in range(count)]
    return [(source, sink, read_u64(bridge, read_u64(bridge, sink) + 8 * PROCESS_EVENT_SLOT)) for sink in sinks]


class Button:
    """One ButtonEvent in game memory, re-sent with new value / held seconds."""

    def __init__(self, bridge: Bridge, event: str = USER_EVENT, dispatch: bool = False):
        """Build the event for the user event `event`; resolve its handler, or with `dispatch` the input sinks."""
        self.bridge = bridge
        base = bridge.resolve(id=PLAYER_CONTROLS_ID)['module_base']
        cls, device, key = EVENT_HANDLERS[event]
        self.sinks = input_sinks(bridge) if dispatch else []
        if not dispatch:
            controls, self.handler = control_handler(bridge, base, cls)
            self.data = controls + CONTROLS_DATA
            self.process = read_u64(bridge, read_u64(bridge, self.handler) + 8 * PROCESS_BUTTON_SLOT)
        self.event = bridge.alloc(0x40)
        self.cell = bridge.alloc(8)
        bridge.writemem(self.cell, struct.pack('<Q', self.event))
        name = bridge.alloc(16)
        bridge.writemem(name, bytes(16))
        bridge.call(id=runtime_input.FIXED_STRING_CTOR_ID, args_=[name, bridge.put_string(event)])
        bridge.writemem(self.event, struct.pack('<QIIQQI4xff', base + BUTTON_EVENT_VTABLE_RVA, device, 0, 0,
                                                read_u64(bridge, name), key, 0.0, 0.0))

    def send(self, value: float, held: float) -> None:
        """Hand the handler (or every input sink) the event with this value and held time."""
        self.bridge.writemem(self.event + 0x28, struct.pack('<ff', value, held))
        if not self.sinks:
            self.bridge.call(address=self.process, args_=[self.handler, self.event, self.data])
        for source, sink, process in self.sinks:
            self.bridge.call(address=process, args_=[sink, self.cell, source])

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
    ap.add_argument('--dispatch', action='store_true', help='send to every input sink, SKSE (Papyrus) included')
    args = ap.parse_args()
    test_instance.use_instance(args.instance)
    with Bridge(test_instance.PIPE) as bridge:
        button = Button(bridge, args.event, args.dispatch)
        for i in range(args.taps):
            if i:
                time.sleep(args.gap)
            button.tap(args.hold)
    print(f'{args.taps} tap(s) of {args.hold:.2f} s sent')


if __name__ == '__main__':
    main()
