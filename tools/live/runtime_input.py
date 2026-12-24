"""
Drive menus on a test instance from outside, through its bridge: post a UI message to an engine menu
(open Skyrim's StatsMenu, the perks), and press a key the runtime polls with `GetAsyncKeyState` (the
character sheet's hotkey), which a game on a hidden desktop never sees.

The press is harness-only and lasts one press: LegacyRuntime.dll's own import slots for
`GetForegroundWindow` and `GetAsyncKeyState` point at two small stubs ("the game window has the
keyboard", "this key is down"), then go back. Nothing shipped changes.

    python -m tools.live.test_instance --instance N --token T open StatsMenu
    python -m tools.live.test_instance --instance N --token T press C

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
    window = in_game(bridge, 'user32', b'FindWindowA', bridge.put_string(window_class), 0)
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
