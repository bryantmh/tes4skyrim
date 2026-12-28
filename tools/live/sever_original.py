"""The original New Vegas takes the same limbs off: the reference half of `sever_range`, one labeled sheet per run.

    python -m tools.live.sever_original -i N --out temp/<task>/fnv --cut 0002F6D3:7 0002F6D3:3+7 [--equip FORM ...]
        [--strip] [--view stump top] [--dist 90]

`KillActor <killer> <part>` runs Actor::ScriptDismember: an explodable part blows off, any other is severed. The player,
without collision, is the camera. Launch with `tools.live.fallout_instance launch --cell TestJoshWeapons`, then `console tcl tm`. Test code only.
See: docs/commentary/headless_testing.md#sever-range
"""
import argparse
import math
import struct
import sys
import time

from tes5_import.base.text_reader import parse_export_file
from tes5_import.record_types.bodypart_falloutnv import bptd_parts
from tools.live import look
from tools.live.fallout_instance import FORM_ID, GAMES, Instance, run as driver
from tools.live.lineup import sheet
from tools.live.sever_range import PEOPLE, STUMP, VIEWS, eye_at, tile

#: TESObjectREFR: parent cell, render state (its 3D root); TESObjectCELL: its reference list.
CELL, RENDER_STATE, ROOT, REFERENCES = 0x40, 0x64, 0x14, 0xAC
#: A form's type, and the types of a placed person and creature; a leveled one's base is a form of its own.
FORM_TYPE, ACTORS = 0x04, (0x3B, 0x3C)
#: NiAVObject: name, world position; NiNode: its child array and that array's length.
NAME, WORLD, CHILDREN, LENGTH = 0x08, 0x8C, 0xA0, 0xA6
#: The player's eye above its feet, and seconds a newcomer loads and a corpse falls.
EYE, LOAD, FALL = 117.0, 2.5, 3.0
#: Where actors stand in TestJoshWeapons.
HOME = (2548.8, 8096.7, 8452.0)


class Original:
    """The running game, its scene read from memory."""

    def __init__(self, instance: int):
        """Finds the player and reads the authored parts."""
        self.game = Instance(GAMES['fnv'], instance)
        self.player = self.game.pointer(GAMES['fnv'].player)
        self.records = {int(rec['FormID'], 16): bptd_parts(rec) for rec in parse_export_file('export/FalloutNV.esm/BPTD.txt')}
        self.creatures = {int(rec['FormID'], 16) & 0xFFFFFF: int(rec.get('PNAM.BodyPartData', '0'), 16)
                          for rec in parse_export_file('export/FalloutNV.esm/CREA.txt')}

    def say(self, *lines) -> str:
        """Console lines, in one frame."""
        return self.game.request(['console ' + line for line in lines])

    def references(self) -> dict:
        """{reference id: address} of the player's cell."""
        at, found = self.game.pointer(self.player + CELL) + REFERENCES, {}
        while at:
            ref, at = struct.unpack('<2I', self.game.read(at, 8))
            if ref:
                found[self.game.pointer(ref + FORM_ID)] = ref
        return found

    def nodes(self, actor: int) -> dict:
        """{name: address} of the bones of the actor's 3D."""
        found, todo = {}, [self.game.pointer(self.game.pointer(actor + RENDER_STATE) + ROOT)]
        while todo:
            node = todo.pop(0)
            name = self.game.pointer(node + NAME)
            text = self.game.read(name, 48).split(b'\0')[0].decode('latin-1') if name else ''
            if not found or text.startswith('Bip01'):
                found[text] = node
                todo += self.children(node)
        return found

    def children(self, node: int) -> list:
        """A NiNode's children."""
        array, count = self.game.pointer(node + CHILDREN), struct.unpack('<H', self.game.read(node + LENGTH, 2))[0]
        raw = self.game.read(array, 4 * count) if array and 0 < count < 200 else b''
        return [child for child in struct.unpack('<%dI' % (len(raw) // 4), raw) if child]

    def spot(self, node: int) -> tuple:
        """Where a node is."""
        return struct.unpack('<3f', self.game.read(node + WORLD, 12))

    def middle(self, node: int) -> tuple:
        """The middle of the bone `node`."""
        joint = self.spot(node)
        ends = [self.spot(child) for child in self.children(node)]
        far = max((end for end in ends if math.dist(end, (0, 0, 0)) > 1), key=lambda end: math.dist(joint, end), default=joint)
        return tuple((a + b) / 2 for a, b in zip(joint, far))

    def parts(self, base: int) -> dict:
        """{part type: bone name} of an actor base."""
        body = self.records[self.creatures.get(base, PEOPLE)]
        return {struct.unpack_from('<b', part['BPND'], 5)[0]: part['Node'] for part in body}

    def spawn(self, base: int) -> tuple:
        """(address, reference id) of a new `base` in front of the player; (0, 0) when none appears."""
        before = self.references()
        self.say(*('player.setpos %s %f' % pair for pair in zip('xyz', HOME)), 'player.placeatme %08X 1' % base)
        for _ in range(4):
            time.sleep(LOAD)
            for ref, actor in self.references().items():
                if ref not in before and self.game.read(actor + FORM_TYPE, 1)[0] in ACTORS:
                    return actor, ref
        return 0, 0

    def shot(self, eye: tuple, at: tuple, path: str) -> None:
        """A screenshot from `eye` of `at`, the player standing in for the camera."""
        x, y, z, pitch, yaw = look.facing_point(eye, at)
        place = ['player.setpos x %f' % x, 'player.setpos y %f' % y, 'player.setpos z %f' % (z - EYE),
                 'player.setangle x %f' % math.degrees(pitch), 'player.setangle z %f' % (math.degrees(yaw) % 360)]
        driver(self.game, ['console ' + line for line in place] + ['@8 console ' + line for line in place]
               + ['@30 shot ' + path])


def run(game: Original, args) -> None:
    """Every `--cut` in turn, then the sheet."""
    tiles = []
    for wanted in args.cut:
        base, _, types = wanted.partition(':')
        actor, ref = game.spawn(int(base, 16))
        if not actor:
            print(wanted, 'was not placed')
            continue
        dress = ['removeallitems'] * args.strip + ['additem %s 1' % item for item in args.equip]
        for line in dress + ['equipitem %s' % item for item in args.equip]:
            game.say('%08X.%s' % (ref, line))
        time.sleep(1)
        game.say('%08X.kill' % ref)
        time.sleep(FALL)
        nodes, names = game.nodes(actor), game.parts(int(base, 16))
        for number in types.split('+'):
            node = nodes[names[int(number)]]
            along = game.middle(node)
            print(wanted, game.say('%08X.killactor player %s' % (ref, number)).strip(), flush=True)
        time.sleep(args.settle)
        at = game.spot(node)
        for view in args.view:
            path = '%s_%s_%s.png' % (args.out, wanted.replace(':', '_'), view)
            game.shot(eye_at(at, along, view, args.dist), at, path)
            tiles.append(('%s %s %s' % (wanted, names[int(number)], view), tile(path)))
        game.say('%08X.disable' % ref)
        time.sleep(1)
    sheet(tiles, args.out + '.png')


def main() -> int:
    """Command-line entry point."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('-i', '--instance', type=int, required=True)
    parser.add_argument('--cut', nargs='+', required=True)
    parser.add_argument('--equip', nargs='*', default=[])
    parser.add_argument('--strip', action='store_true')
    parser.add_argument('--view', nargs='+', choices=sorted(VIEWS), default=[STUMP, 'top'])
    parser.add_argument('--dist', type=float, default=90)
    parser.add_argument('--settle', type=float, default=1.0)
    parser.add_argument('--out', required=True)
    args = parser.parse_args()
    game = Original(args.instance)
    game.say('tgm', 'player.setav invisibility 0')
    run(game, args)
    return 0


if __name__ == '__main__':
    sys.exit(main())
