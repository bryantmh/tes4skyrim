"""
Drive menus on a test instance from outside, through its bridge: post a UI message to an engine menu
(open Skyrim's StatsMenu, the perks), and press a key the runtime polls with `GetAsyncKeyState` (the
character sheet's hotkey), which a game on a hidden desktop never sees.

The press is harness-only and lasts one press: LegacyRuntime.dll's own import slots for
`GetForegroundWindow` and `GetAsyncKeyState` point at two small stubs ("the game window has the
keyboard", "this key is down"), then go back. Nothing shipped changes.

    python -m tools.live.test_instance --instance N --token T open StatsMenu
    python -m tools.live.test_instance --instance N --token T press C
    python -m tools.live.test_instance --instance N --token T click 480,158

See: docs/commentary/headless_testing.md#runtime-input
"""

import contextlib
import ctypes
import struct
import sys
import time

from tools.live.game_bridge import Bridge

#: tes_runtime/common/engine_ids.h: BSFixedString ctor, UIManager::AddMessage, UIManager singleton.
FIXED_STRING_CTOR_ID, UI_ADD_MESSAGE_ID, UI_MANAGER_ID = 69161, 13631, 400445
#: UI messages (tes_runtime/common/ui_message.h): show, kHide (leaves a MessageBoxMenu open) and kForceHide.
MESSAGE_OPEN, MESSAGE_HIDE, MESSAGE_FORCE_HIDE = 1, 3, 4
#: The module whose imports a press redirects, and the two functions.
RUNTIME_DLL = 'LegacyRuntime.dll'
FOREGROUND, KEY_STATE = b'GetForegroundWindow', b'GetAsyncKeyState'
#: VirtualProtect's PAGE_EXECUTE_READWRITE and PAGE_READWRITE.
EXECUTE_READWRITE, READWRITE = 0x40, 0x04
#: tes_runtime/common/menu_ids.h: a menu control's message, and where its data names the control.
MESSAGE_CONTROL, CONTROL_NAME = 7, 0x18
#: tes_runtime/common/menu_ids.h: the Scaleform message, its event types, and the vtable slot that takes it.
MESSAGE_SCALEFORM, MOUSE_MOVE, MOUSE_DOWN, MOUSE_UP, PROCESS_MESSAGE_SLOT = 6, 1, 2, 3, 4
#: The key-down and typed-character event types there; the engine sends both for one press of a letter.
KEY_DOWN, CHARACTER = 5, 13
#: The height of the stage the runtime's movies are laid out on.
STAGE_HEIGHT = 720
#: How long a press holds: several of the runtime's 33 ms ticks.
HOLD_SECONDS = 0.5


def read_u(bridge: Bridge, address: int, size: int) -> int:
    """The little-endian unsigned `size`-byte value at `address` in the game."""
    return int.from_bytes(bytes.fromhex(bridge.readmem(address=address, length=size)['hex']), 'little')


def post_menu_message(bridge: Bridge, name: str, message: int) -> None:
    """UI message `message` to menu `name`, as tes_runtime/common/ui_message.cpp posts it: the name interned with
    the BSFixedString constructor (AddMessage compares by pointer), then UIManager::AddMessage(manager, &name,
    message, null)."""
    slot = bridge.alloc(16)
    bridge.writemem(slot, bytes(16))
    bridge.call(id=FIXED_STRING_CTOR_ID, args_=[slot, bridge.put_string(name)])
    if not read_u(bridge, slot, 8):
        sys.exit('interning %r produced nothing' % name)
    manager = read_u(bridge, int(bridge.readmem(id=UI_MANAGER_ID, length=8)['address']), 8)
    bridge.call(id=UI_ADD_MESSAGE_ID, args_=[manager, slot, message, 0])


def system_function(dll: str, name: bytes) -> int:
    """`name`'s address in system `dll`: the same in the game, which shares the session's system DLL bases."""
    lib = ctypes.WinDLL(dll)
    get = ctypes.windll.kernel32.GetProcAddress
    get.restype, get.argtypes = ctypes.c_void_p, (ctypes.c_void_p, ctypes.c_char_p)
    return get(lib._handle, name)


def in_game(bridge: Bridge, dll: str, name: bytes, *args) -> int:
    """Call system function `name` of `dll` inside the game; its integer result."""
    return int(bridge.call(address=system_function(dll, name), args_=list(args))['result'])


def game_window(bridge: Bridge, window_class: str) -> int:
    """The game's `window_class` window, found from inside the game, which searches its own desktop."""
    return in_game(bridge, 'user32', b'FindWindowA', bridge.put_string(window_class), 0)


def import_slots(bridge: Bridge, base: int, dll: bytes, names: tuple) -> dict:
    """`{name: address of its IAT slot}` for `names` that the module at `base` imports from `dll`."""
    nt = base + read_u(bridge, base + 0x3C, 4)
    at = base + read_u(bridge, nt + 0x90, 4)
    out = {}
    while read_u(bridge, at + 12, 4):
        if bridge.readmem(address=base + read_u(bridge, at + 12, 4), length=64,
                          as_string=True)['string'].lower().encode() == dll.lower():
            out.update(_thunks(bridge, base, read_u(bridge, at, 4), read_u(bridge, at + 16, 4), names))
        at += 20
    return out


def _thunks(bridge: Bridge, base: int, names_rva: int, slots_rva: int, wanted: tuple) -> dict:
    """One import descriptor's slots for the `wanted` names, walking its name thunks."""
    out, i = {}, 0
    while (entry := read_u(bridge, base + names_rva + 8 * i, 8)):
        if not entry >> 63:
            name = bridge.readmem(address=base + entry + 2, length=64, as_string=True)['string'].encode()
            if name in wanted:
                out[name] = base + slots_rva + 8 * i
        i += 1
    return out


def stub(bridge: Bridge, code: bytes) -> int:
    """`code` in executable memory in the game."""
    address = bridge.alloc(64)
    bridge.writemem(address, code)
    in_game(bridge, 'kernel32', b'VirtualProtect', address, 64, EXECUTE_READWRITE, bridge.alloc(8))
    return address


@contextlib.contextmanager
def held(bridge: Bridge, vk: int, window_class: str):
    """Virtual key `vk` is down as LegacyRuntime.dll sees it, with the game's `window_class` window in front."""
    base = in_game(bridge, 'kernel32', b'GetModuleHandleA', bridge.put_string(RUNTIME_DLL))
    if not base:
        sys.exit('%s is not loaded' % RUNTIME_DLL)
    slots = import_slots(bridge, base, b'user32.dll', (FOREGROUND, KEY_STATE))
    if len(slots) < 2:
        sys.exit('%s imports only %s from user32.dll' % (RUNTIME_DLL, sorted(slots)))
    window = game_window(bridge, window_class)
    stubs = {FOREGROUND: stub(bridge, b'\x48\xb8' + struct.pack('<Q', window) + b'\xc3'),
             KEY_STATE: stub(bridge, b'\x81\xf9' + struct.pack('<I', vk) + b'\x75\x06\xb8\x00\x80\x00\x00\xc3'
                             b'\x31\xc0\xc3')}
    kept = {name: read_u(bridge, slot, 8) for name, slot in slots.items()}
    old = bridge.alloc(8)
    try:
        for name, slot in slots.items():
            in_game(bridge, 'kernel32', b'VirtualProtect', slot, 8, READWRITE, old)
            bridge.writemem(slot, struct.pack('<Q', stubs[name]))
        yield window
    finally:
        for name, slot in slots.items():
            bridge.writemem(slot, struct.pack('<Q', kept[name]))


def press(bridge: Bridge, key: str, window_class: str) -> None:
    """Holds `key` for HOLD_SECONDS, then lets go."""
    with held(bridge, ord(key.upper()), window_class) as window:
        time.sleep(HOLD_SECONDS)
    print('pressed %s (window %#x)' % (key, window))


def send_events(bridge: Bridge, menu: int, events: list) -> None:
    """Hands the runtime's own menu at address `menu` each packed GFxEvent of `events` through its ProcessMessage,
    as the engine does."""
    message, data, event = (bridge.alloc(64) for _ in range(3))
    handler = read_u(bridge, read_u(bridge, menu, 8) + 8 * PROCESS_MESSAGE_SLOT, 8)
    bridge.writemem(message, struct.pack('<QQQ', 0, MESSAGE_SCALEFORM, data))
    bridge.writemem(data, struct.pack('<QQQ', 0, 0, event))
    for packed in events:
        bridge.writemem(event, packed.ljust(32, bytes(1)))
        bridge.call(address=handler, args_=[menu, message])


def mouse(bridge: Bridge, menu: int, at: tuple, events: tuple) -> None:
    """Hands menu `menu` each mouse event type of `events` at screen pixel `at`."""
    send_events(bridge, menu, [struct.pack('<Iff', kind, *at) for kind in events])


def type_text(bridge: Bridge, text: str, menus: list) -> None:
    """Types `text` (letters, digits and spaces) into the topmost of the runtime's open `menus` (addresses): for each
    character its key down, then the character, the pair the engine sends while text input is raised."""
    if not menus:
        sys.exit("none of the runtime's menus is open")
    send_events(bridge, menus[-1], [packed for c in text for packed in (
        struct.pack('<IIIII', KEY_DOWN, ord(c.upper()), 0, 0, int(c.isupper())), struct.pack('<II', CHARACTER, ord(c)))])


def stage_mouse(bridge: Bridge, target: str, window_class: str, menus: list, events: tuple) -> None:
    """`events` at `target` ('x,y' on the 1280x720 stage) to the topmost of the runtime's open `menus` (addresses)."""
    if not menus:
        sys.exit("none of the runtime's menus is open")
    rect = bridge.alloc(16)
    in_game(bridge, 'user32', b'GetClientRect', game_window(bridge, window_class), rect)
    scale = read_u(bridge, rect + 12, 4) / STAGE_HEIGHT
    mouse(bridge, menus[-1], tuple(float(part) * scale for part in target.split(',')), events)


def control(bridge: Bridge, name: str, menus: list) -> None:
    """Hands the topmost of the runtime's open `menus` (addresses) menu control `name`, as a bound key or button does."""
    if not menus:
        sys.exit("none of the runtime's menus is open")
    message, data = bridge.alloc(64), bridge.alloc(64)
    handler = read_u(bridge, read_u(bridge, menus[-1], 8) + 8 * PROCESS_MESSAGE_SLOT, 8)
    bridge.writemem(message, struct.pack('<QQQ', 0, MESSAGE_CONTROL, data))
    bridge.writemem(data + CONTROL_NAME, struct.pack('<Q', bridge.put_string(name)))
    bridge.call(address=handler, args_=[menus[-1], message])


#: A test_instance subcommand -> its help, and what it does with (bridge, target, window class, the runtime's open menus).
ACTIONS = {
    'open': ("post the engine's show message to a menu, e.g. StatsMenu",
             lambda bridge, target, _window, _menus: post_menu_message(bridge, target, MESSAGE_OPEN)),
    'press': ('press a key the runtime polls, e.g. C, the character sheet hotkey',
              lambda bridge, target, window, _menus: press(bridge, target, window)),
    'point': ("move the mouse to x,y on the stage in the runtime's topmost menu",
              lambda bridge, target, window, menus: stage_mouse(bridge, target, window, menus, (MOUSE_MOVE,))),
    'click': ("click at x,y on the stage in the runtime's topmost menu",
              lambda bridge, target, window, menus: stage_mouse(bridge, target, window, menus,
                                                                (MOUSE_MOVE, MOUSE_DOWN, MOUSE_UP))),
    'control': ("give the runtime's topmost menu a menu control: Up, Down, Left, Right, Accept or Cancel",
                lambda bridge, target, _window, menus: control(bridge, target, menus)),
    'type': ("type text into the runtime's topmost menu, a key and its character at a time",
             lambda bridge, target, _window, menus: type_text(bridge, target, menus)),
}


def act(bridge: Bridge, action: str, target: str, window_class: str, menus: list) -> None:
    """Runs one of ACTIONS on `target`."""
    ACTIONS[action][1](bridge, target, window_class, menus)
