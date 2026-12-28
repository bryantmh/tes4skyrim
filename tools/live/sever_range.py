"""Takes limbs off actors of a running test instance and photographs what is left, one labeled sheet per run.

    python -m tools.live.sever_range --instance N --weapon 05004326 --out temp/<task>/body
        --cut 0502F6D3:7 000C3CA0:3+7 ... [--equip FORM ...] [--strip] [--view stump top front] [--dist 90]
        [--burst]
    python -m tools.live.sever_range --instance N --decals      # before the launch: blood on the floor

`--cut FORM:TYPE[+TYPE]`: a base form and the Fallout part types (sidecar `type`) to take off its corpse. Every hit is
a HitData handed to the runtime's own hook on Actor::ApplyHit at the part's node, as a bullet's is, repeated until the
runtime logs the cut. `--burst` freezes the world at the last cut and photographs step after step of it. Launch with `tools.live.creature_sweep start`. Address Library
ids and offsets are 1.6.1170's. Test code only.
See: docs/commentary/headless_testing.md#sever-range
"""
import argparse
import json
import math
import re
import struct
import sys
import time
from contextlib import closing
from functools import partial
from pathlib import Path

from PIL import Image

from tools.live import look
from tools.live import test_instance as ti
from tools.live.graph_vars import Mem, actor_ptr
from tools.live.gun_range import Range
from tools.live.lineup import TILE, keep, sheet
from tools.live.proof_capture import frame

#: The game's exe, not DRM-packed.
UNPACKED = r'C:\Program Files (x86)\Steam\steamapps\content\app_489830\depot_489833\SkyrimSE.1.6.1170.unpacked.exe'
#: Address Library ids of Actor::ApplyHit and Actor::GetBodyPartData, and room for a HitData.
APPLY_HIT, BODY_PART_DATA, HIT_DATA = 38586, 37181, 0x100
#: HitData: weapon and health damage.
AT_WEAPON, AT_DAMAGE = 0x30, 0x50
#: NiAVObject: name and world position; NiNode: its children and their count.
AT_NAME, AT_WORLD, AT_CHILDREN, AT_COUNT = 0x10, 0xA0, 0x118, 0x122
#: NiObject::AsNode's place in the vtable, a reference's loaded data (and the 3D root in it), a form's id.
AS_NODE, OFF_LOADED, OFF_FORM_ID = 0x18, 0x68, 0x14
#: People's body part record, in Skyrim and in Fallout.
PEOPLE = 0x1D
#: The view back along the limb that was there, and how far above it the camera stands as a share of its distance.
STUMP, STUMP_ABOVE = 'stump', 0.45
#: The other views: degrees around the wound, and the camera's height above it as a share of its distance.
VIEWS = {STUMP: (0, 0), 'side': (90, 0.5), 'front': (0, 0.5), 'top': (0, 2.5), 'back': (180, 0.5), 'other': (270, 0.5)}
#: Hits tried for one limb, real seconds each may take to show in the log, and seconds a corpse gets to fall.
TRIES, REPLY, FALL = 60, 0.05, 2.0
#: The decal settings an instance runs without, at Skyrim's High values. The game reads them only at startup.
DECALS = {'bDecals': 1, 'bSkinnedDecals': 1, 'uMaxDecals': 250, 'uMaxSkinDecals': 50, 'iMaxDecalsPerFrame': 30,
          'iMaxSkinDecalsPerFrame': 10}
#: The steps `--burst` photographs.
STEPS = 11
#: How far in front of the player an actor stands.
AWAY = 220


def call_site(target: int) -> int:
    """The RVA of one call to the function at RVA `target` in the exe on disk; the runtime patches every one of them."""
    data = Path(UNPACKED).read_bytes()
    pe = struct.unpack_from('<I', data, 0x3C)[0]
    text = pe + 24 + struct.unpack_from('<H', data, pe + 20)[0]
    rva, size, raw = struct.unpack_from('<3I', data, text + 12)
    at = data.find(b'\xe8', raw)
    while 0 <= at < raw + size - 5:
        if rva + at - raw + 5 + struct.unpack_from('<i', data, at + 1)[0] == target:
            return rva + at - raw
        at = data.find(b'\xe8', at + 1)
    raise SystemExit('no call to %X in %s' % (target, UNPACKED))


def part_lists() -> dict:
    """{local FormID of a body part record as the game has it: its Fallout parts}, from the sidecars of the output."""
    out = {}
    for path in Path('output').glob('*/SKSE/Plugins/LegacyRuntime/*.bodyparts.json'):
        doc = json.loads(path.read_text(encoding='utf-8'))
        parts = {body['local']: body['parts'] for body in doc['bodyparts'].values()}
        out[PEOPLE] = parts.get(PEOPLE) or out.get(PEOPLE)
        out.update({alias['local']: parts[alias['of_local']] for alias in doc['aliases'] if alias['of_local'] in parts})
    return out


class Bench:
    """Corpses on the arena and the hits that cut them."""

    def __init__(self, gun_range: Range, weapon: int):
        """Finds the hook the runtime put in front of ApplyHit and the weapon the hits are dealt with."""
        self.range, self.b, self.m = gun_range, gun_range.b, Mem(gun_range.b)
        base = int(self.b.resolve(rva=0)['address'])
        site = base + call_site(int(self.b.resolve(id=APPLY_HIT)['address']) - base)
        self.hook = site + 5 + struct.unpack('<i', self.m.read(site + 1, 4))[0]
        self.weapon, self.hit = actor_ptr(self.b, weapon), self.b.alloc(HIT_DATA)
        self.lists = part_lists()

    def u64(self, address: int) -> int:
        """8 bytes of the game."""
        return struct.unpack('<Q', self.m.read(address, 8))[0]

    def children(self, node: int) -> list:
        """The child objects of a NiNode; none for any other object."""
        if not int(self.b.call(address=self.u64(self.u64(node) + AS_NODE), args_=[node])['result']):
            return []
        array, count = self.u64(node + AT_CHILDREN), struct.unpack('<H', self.m.read(node + AT_COUNT, 2))[0]
        return [child for child in struct.unpack('<%dQ' % count, self.m.read(array, 8 * count)) if child] if count else []

    def nodes(self, actor: int) -> dict:
        """{name: address} of every object in the actor's 3D, the first of a name."""
        found, todo = {}, [self.u64(self.u64(actor + OFF_LOADED) + OFF_LOADED)]
        while todo:
            node = todo.pop(0)
            name = self.u64(node + AT_NAME)
            found.setdefault(self.m.read(name, 64).split(b'\0')[0].decode('latin-1') if name else '', node)
            todo += self.children(node)
        return found

    def parts(self, actor: int) -> list:
        """The Fallout parts of the actor's body part record."""
        record = int(self.b.call(id=BODY_PART_DATA, args_=[actor])['result'])
        form = struct.unpack('<I', self.m.read(record + OFF_FORM_ID, 4))[0]
        return self.lists.get(form & 0xFFFFFF) or []

    def spot(self, node: int) -> tuple:
        """Where a node is."""
        return struct.unpack('<3f', self.m.read(node + AT_WORLD, 12))

    def middle(self, node: int) -> tuple:
        """The middle of the bone `node`: on the joint itself the parent's part is as near."""
        joint = self.spot(node)
        ends = [self.spot(child) for child in self.children(node)]
        far = max(ends, key=lambda end: math.dist(joint, end), default=joint)
        return tuple((a + b) / 2 for a, b in zip(joint, far))

    def beyond(self, node: int) -> tuple:
        """A point past the middle of the bone `node`, the way the limb went."""
        return tuple(2 * b - a for a, b in zip(self.spot(node), self.middle(node)))

    def cut(self, actor: int, node: int, number: int) -> str:
        """Hits along `node` until part `number` comes off; the runtime's line about it, '' when it stayed on."""
        self.range.log.skip()
        aims = (self.middle(node), self.beyond(node), self.spot(node))
        for shot in range(TRIES):
            data = bytearray(HIT_DATA)
            struct.pack_into('<3f', data, 0, *aims[shot * len(aims) // TRIES])
            struct.pack_into('<Q', data, AT_WEAPON, self.weapon)
            struct.pack_into('<f', data, AT_DAMAGE, 5000.0)
            self.b.writemem(self.hit, bytes(data))
            self.b.call(address=self.hook, args_=[actor, self.hit])
            line = self.range.log.wait(r'sever: \w+ .*\(type %d\), -?\d+ cap' % number, REPLY)
            if line:
                return line
        return ''


def eye_at(at: tuple, along: tuple, view: str, dist: float) -> tuple:
    """Where the camera stands for `view` of the wound `at`, which the limb left toward `along`."""
    if view == STUMP:
        length = math.dist(at, along) or 1.0
        x, y, z = (a + dist * (b - a) / length for a, b in zip(at, along))
        return x, y, max(z, at[2]) + dist * STUMP_ABOVE
    around, height = VIEWS[view]
    side, away = math.radians(around), dist / math.hypot(1, height)
    return at[0] + away * math.sin(side), at[1] + away * math.cos(side), at[2] + away * height


def tile(path: str) -> Image.Image:
    """The middle of a screenshot at a tile's size."""
    with Image.open(path) as image:
        aside = (image.width - image.height * TILE[0] // TILE[1]) // 2
        return image.convert('RGB').crop((aside, 0, image.width - aside, image.height)).resize(TILE, Image.LANCZOS)


def photograph(bench: Bench, eye: tuple, at: tuple, path: str) -> Image.Image:
    """The wound `at` seen from `eye` with the world frozen."""
    look.free_camera(bench.b, True)
    try:
        look.place(bench.b, look.facing_point(eye, at))
        frame(bench.b, path)
        return tile(frame(bench.b, path))
    finally:
        look.release(bench.b)


def burst(bench: Bench, view: str, dist: float, cut, at: tuple, path: str) -> list:
    """[(step, tile)] of the wound `at` from `cut()` on, the world let go one step between two photographs."""
    flag = look.u64(bench.b, id=look.MAIN) + look.OFF_FREEZE_TIME
    look.free_camera(bench.b, False)
    try:
        look.place(bench.b, look.facing_point(eye_at(at, at, view, dist), at))
        time.sleep(1.0)
        bench.b.writemem(flag, bytes([1]))
        frame(bench.b, path)
        cut()
        tiles = []
        for step in range(STEPS):
            tiles.append(('step %d' % step, tile(frame(bench.b, path.replace('.png', '_%d.png' % step)))))
            bench.b.writemem(flag, bytes([0]))
            bench.b.writemem(flag, bytes([1]))
        return tiles
    finally:
        look.release(bench.b)


def turn_decals_on() -> None:
    """Writes DECALS into the instance's SkyrimPrefs.ini."""
    prefs = Path(ti.MY_GAMES) / 'SkyrimPrefs.ini'
    text = prefs.read_text(encoding='utf-8', errors='replace')
    for name, value in DECALS.items():
        text = re.sub(r'(?m)^%s=.*$' % name, '%s=%d' % (name, value), text)
    prefs.write_text(text, encoding='utf-8')


def enter(gun_range: Range, cell: str = 'QASmoke') -> None:
    """Puts the player on the open floor of `cell`; a box a script left open would hold the game paused."""
    ti.ready_after_load(gun_range.b, 60)
    ti.enter_cell(gun_range.b, cell, 2)
    while 'MessageBoxMenu' in dict(ti.open_menus(gun_range.b)):
        ti.press_message_button(gun_range.b, 0)
        time.sleep(0.5)
    gun_range.arena.home = tuple(look.number(gun_range.b.console('player.getpos %s' % axis)) for axis in 'xyz')


def corpse(bench: Bench, form: int, equip: list, strip: bool) -> tuple:
    """(address, reference id) of a fresh corpse of `form` in front of the player, dressed in `equip`, in nothing else if `strip`."""
    arena = bench.range.arena
    arena.place_player((0, AWAY))
    actor, ref = arena.spawn(form)
    arena.place_player((0, 0))
    time.sleep(1.5)
    if strip:
        bench.b.console('removeallitems', ref=ref)
    for item in equip:
        bench.b.console('additem %s 1' % item, ref=ref)
        bench.b.console('equipitem %s' % item, ref=ref)
    time.sleep(1.0)
    bench.b.console('kill', ref=ref)
    time.sleep(FALL)
    return actor, ref


def take_off(bench: Bench, actor: int, node: int | None, number: int, wanted: str) -> None:
    """Cuts one part and prints the runtime's line."""
    print(wanted, bench.cut(actor, node, number) if node else 'no such part', flush=True)


def run(bench: Bench, args) -> None:
    """Every `--cut` in turn; prints the runtime's lines and the sheet's path."""
    tiles = []
    for wanted in args.cut:
        form, _, types = wanted.partition(':')
        actor, ref = corpse(bench, int(form, 16), args.equip, args.strip)
        nodes, names = bench.nodes(actor), {part['type']: part['node'] for part in bench.parts(actor)}
        for number in map(int, types.split('+')):
            name = names.get(number)
            cut = partial(take_off, bench, actor, nodes.get(name), number, wanted)
            if args.burst and name in nodes:
                tiles += burst(bench, args.view[0], args.dist, cut, bench.middle(nodes[name]), args.out + '_step.png')
            else:
                cut()
        time.sleep(args.settle)
        at, along = bench.middle(nodes[name]), bench.beyond(nodes[name])
        for view in args.view if not args.burst else ():
            path = '%s_%s_%s.png' % (args.out, wanted.replace(':', '_'), view)
            tiles.append(('%s %s %s' % (wanted, name, view), photograph(bench, eye_at(at, along, view, args.dist), at, path)))
        bench.b.batch(['disable', 'markfordelete'], ref=ref, stop_on_error=False)
    keep(args, 'limbs', sheet(tiles, args.out + '.png'))


def main() -> int:
    """Command-line entry point."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--instance', type=int, required=True)
    parser.add_argument('--weapon', type=lambda text: int(text, 16), default=0)
    parser.add_argument('--cut', nargs='+', default=[])
    parser.add_argument('--equip', nargs='*', default=[])
    parser.add_argument('--view', nargs='+', choices=sorted(VIEWS), default=[STUMP, 'top'])
    parser.add_argument('--dist', type=float, default=90)
    parser.add_argument('--settle', type=float, default=1.0)
    parser.add_argument('--cell', default='QASmoke')
    parser.add_argument('--strip', action='store_true')
    parser.add_argument('--burst', action='store_true')
    parser.add_argument('--decals', action='store_true')
    parser.add_argument('--out', default='')
    parser.add_argument('--proof', default='', help='record the sheet as an item of this proof task')
    parser.add_argument('--phase', choices=('before', 'after'))
    parser.add_argument('--shows', default='')
    args = parser.parse_args()
    ti.use_instance(args.instance)
    if args.decals:
        turn_decals_on()
        return 0
    if not (args.weapon and args.cut and args.out):
        parser.error('--weapon, --cut and --out are needed')
    with ti.connect(20) as bridge, closing(Range(bridge)) as gun_range:
        enter(gun_range, args.cell)
        run(Bench(gun_range, args.weapon), args)
    return 0


if __name__ == '__main__':
    sys.exit(main())
