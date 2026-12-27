"""Read, set and call the ActionScript of a menu open in a test game, through the engine's own movie interface.

A path is an ActionScript one (`_root.QuestJournalFader.Menu_mc.iCurrentTab`); a call names the object and the method,
so `this` is bound as in the movie's own code.

Usage:
  python -m tools.live.movie_call --instance N JournalMenu get PATH
  python -m tools.live.movie_call --instance N JournalMenu set PATH NUMBER
  python -m tools.live.movie_call --instance N JournalMenu call OBJECT METHOD [NUMBER ...]
"""
import argparse
import struct
import sys

from tools.live import test_instance
from tools.live.game_bridge import Bridge
from tools.live.runtime_input import read_u, stub

#: GFxValue ObjectInterface::Invoke, and IMenu's movie view (tes_runtime/common/menu_ids.h, custom_menu.h).
OBJECT_INVOKE_ID, MENU_VIEW = 82256, 0x10
#: GFxMovieView's vtable slots and GFxValue's size and types (tes_runtime/common/menu_ids.h).
SET_VARIABLE_SLOT, GET_VARIABLE_SLOT, VALUE_SIZE = 0x10, 0x11, 0x18
BOOL, NUMBER, STRING, DISPLAY_OBJECT, MANAGED, TYPE_MASK = 2, 3, 4, 8, 0x40, 0x8F


class Movie:
    """The movie of one open menu of the bridge's game."""

    def __init__(self, bridge: Bridge, menu: str):
        """Finds `menu` among the open ones; exits when it is not open."""
        found = [address for name, _flags, address in test_instance.open_menus(bridge, True) if name == menu]
        if not found:
            sys.exit(f'{menu} is not open')
        self.bridge = bridge
        self.view = read_u(bridge, found[-1] + MENU_VIEW, 8)

    def _slot(self, index: int) -> int:
        """The view's virtual function `index`."""
        return read_u(self.bridge, read_u(self.bridge, self.view, 8) + 8 * index, 8)

    def _read(self, path: str) -> tuple:
        """(object interface, type, data) of the value at `path`."""
        value = self.bridge.alloc(VALUE_SIZE)
        self.bridge.writemem(value, bytes(VALUE_SIZE))
        self.bridge.call(address=self._slot(GET_VARIABLE_SLOT), args_=[self.view, value, self.bridge.put_string(path)])
        return struct.unpack('<QIIQ', bytes.fromhex(self.bridge.readmem(address=value, length=VALUE_SIZE)['hex']))

    def get(self, path: str):
        """The number, bool or text at `path`; the value's type number for anything else, None for undefined."""
        _interface, kind, _pad, data = self._read(path)
        plain = kind & TYPE_MASK
        if plain == NUMBER:
            return struct.unpack('<d', struct.pack('<Q', data))[0]
        if plain == BOOL:
            return bool(data & 0xFF)
        if plain == STRING:
            text = read_u(self.bridge, data, 8) if kind & MANAGED else data
            return self.bridge.readmem(address=text, length=512, as_string=True)['string']
        return f'type {plain}' if plain else None

    def set(self, path: str, number: float) -> None:
        """Writes `number` at `path`."""
        value = self.bridge.alloc(VALUE_SIZE)
        self.bridge.writemem(value, struct.pack('<QIId', 0, NUMBER, 0, number))
        self.bridge.call(address=self._slot(SET_VARIABLE_SLOT),
                         args_=[self.view, self.bridge.put_string(path), value, 0])

    def call(self, path: str, method: str, *numbers: float) -> bool:
        """Calls `method` of the object at `path`; whether the engine ran it."""
        interface, kind, _pad, data = self._read(path)
        if not interface:
            sys.exit(f'{path} is no object')
        args = self.bridge.alloc(VALUE_SIZE * max(1, len(numbers)))
        self.bridge.writemem(args, b''.join(struct.pack('<QIId', 0, NUMBER, 0, n) for n in numbers) or bytes(8))
        result = self.bridge.alloc(VALUE_SIZE)
        self.bridge.writemem(result, bytes(VALUE_SIZE))
        rest = self.bridge.alloc(24)
        display = int(kind & TYPE_MASK == DISPLAY_OBJECT)
        self.bridge.writemem(rest, struct.pack('<QQQ', args, len(numbers), display))
        target = int(self.bridge.resolve(id=OBJECT_INVOKE_ID)['address'])
        answer = self.bridge.call(address=stub(self.bridge, seven_argument_call(target, rest)),
                                  args_=[interface, data, result, self.bridge.put_string(method)])
        return bool(int(answer.get('result', 0)) & 0xFF)


def seven_argument_call(target: int, rest: int) -> bytes:
    """x64 code that calls `target` with its own four arguments and the three 64-bit ones stored at `rest`."""
    code = b'\x48\x83\xec\x48' + b'\x49\xba' + struct.pack('<Q', rest)
    for index in range(3):
        code += b'\x49\x8b\x42' + bytes([8 * index]) + b'\x48\x89\x44\x24' + bytes([0x20 + 8 * index])
    return code + b'\x48\xb8' + struct.pack('<Q', target) + b'\xff\xd0' + b'\x48\x83\xc4\x48\xc3'


def main() -> int:
    """CLI entry point."""
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--instance', type=int, required=True)
    parser.add_argument('menu')
    parser.add_argument('action', choices=('get', 'set', 'call'))
    parser.add_argument('path')
    parser.add_argument('rest', nargs='*')
    args = parser.parse_args()
    test_instance.use_instance(args.instance)
    with test_instance.connect(30) as bridge:
        movie = Movie(bridge, args.menu)
        if args.action == 'get':
            print(movie.get(args.path))
        elif args.action == 'set':
            movie.set(args.path, float(args.rest[0]))
        else:
            print(movie.call(args.path, args.rest[0], *map(float, args.rest[1:])))
    return 0


if __name__ == '__main__':
    sys.exit(main())
