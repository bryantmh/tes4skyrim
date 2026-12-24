"""Runs planned creatures one at a time in an open arena and records how each stands, fights, chases and dies.

Each creature spawns undetected (idle stills), then fights the player for `FIGHT` game seconds and chases a player
who moved away for `CHASE` more, sampled from the game's memory by the bridge's background tracer, then dies. A
result line is appended as soon as its creature is done, and a rerun skips the ones already in the file.

    python -m tools.live.creature_sweep start --instance N          # launch, enter the arena
    python -m tools.live.creature_sweep run --instance N --plan plan.json --out temp/<task>/sweep
        [--plugin X.esm] [--only <edid or rig>...] [--seconds 55]

Address Library ids and offsets are 1.6.1170's. Test code only.
See: docs/commentary/headless_testing.md#creature-sweep
"""
import argparse
import json
import math
import os
import struct
import sys
import time

from asset_convert.sources import output_files
from tools.live import look
from tools.live import test_instance as ti
from tools.live.creature_verdict import judge
from tools.live.game_bridge import Bridge, BridgeError
from tools.live.graph_trace import graph_model, read_records
from tools.live.graph_vars import Mem, actor_ptr, behavior_graph, value_set
from tools.live.proof_capture import frame

#: Papyrus ObjectReference.PlaceAtMe's native (vm, stack, ref, base, count, persist, disabled).
PLACE_AT_ME_RVA = 0x00A2E330
PLAYER, GAME_HOUR = 0x14, 0x38
#: Actor: heading and position, AI process, state words, hand casters; process: the hands' equipped forms.
OFF_POSITION, OFF_PROCESS, OFF_STATE, OFF_CASTERS = 0x54, 0xF8, 0xC8, 0x1A8
OFF_EQUIPPED = (0xF0, 0xF8)
#: Reference: loaded data, its 3D root, and that node's world bound (center, radius).
OFF_LOADED, OFF_ROOT, OFF_BOUND = 0x68, 0x68, 0xE4
#: Magic caster: current spell pointer, then the casting state.
OFF_SPELL = 0x28
OFF_FORM_ID, OFF_FORM_TYPE, OFF_GLOBAL_VALUE = 0x14, 0x1A, 0x34
NPC_TYPE = 43
#: Game seconds of the phases, and between samples in real milliseconds.
IDLE, FIGHT, CHASE, DYING, INTERVAL_MS = 3.0, 30.0, 20.0, 5.0, 4
#: More health than the strongest creature takes in one trial (Nehrim's level 900 minotaur hits for 9000).
PLAYER_HEALTH = 'player.forceav health 1000000'
#: Real seconds a new creature's meshes and textures stream in for before its stills.
STREAM_IN = 0.4
#: Real seconds the camera watches a creature before a still: one nobody sees keeps its bind pose.
POSED = 0.04
#: Camera distance in bound radii, the bearing of each view from the creature's heading, and how far above it looks.
FRAMING, BEARING, ABOVE = 1.9, {'front': 0, 'side': 90}, 0.35
#: Arenas: the exterior cell, where the creature spawns and where the player stands for the fight and the chase.
ARENAS = {'land': (0, -3), 'water': (0, 30)}
#: Real seconds without a tick of the game clock that count as a stopped game; a busy PC only slows it.
STANDSTILL = 20.0
#: How far the water arena's current may carry the player before being put back.
DRIFT = 40.0
#: Height the player is put at in the water arena, the Sea of Ghosts, 200 under its surface.
SWIM_HEIGHT = -14200.0
FIGHT_OFFSET, CHASE_OFFSET = (0, 700), (0, -1500)
#: Skyrim masters in every instance's load order before the first converted plugin.
FIRST_INDEX = 5


class Arena:
    """The running game with the player in an arena cell."""

    def __init__(self, bridge: Bridge):
        """Reads the addresses that stay put for the whole session."""
        self.b, self.m = bridge, Mem(bridge)
        self.player = actor_ptr(bridge, PLAYER)
        self.clock = actor_ptr(bridge, GAME_HOUR) + OFF_GLOBAL_VALUE
        self.home, self.current = None, False

    def hour(self) -> float:
        """The game hour."""
        return struct.unpack('<f', self.m.read(self.clock, 4))[0]

    def wait(self, seconds: float, tick=None) -> None:
        """Lets `seconds` of game time pass, calling `tick` between reads; a script's message box is answered."""
        until, spot = self.hour() + seconds / 180.0, self.player_spot()
        limit, boxes, last = time.time() + STANDSTILL, time.time() + 4, 0.0
        while (now := self.hour()) < until:
            if now != last:
                last, limit = now, time.time() + STANDSTILL
            if time.time() > boxes:
                ti.press_message_button(self.b, 0)
                boxes = time.time() + 4
            if time.time() > limit:
                raise BridgeError('the game clock stands still: %s' % ti.open_menus(self.b))
            if self.current and math.dist(spot, self.player_spot()) > DRIFT:
                self.b.batch(['player.setpos %s %f' % pair for pair in zip('xy', spot)], stop_on_error=False)
            if tick:
                tick()

    def player_spot(self) -> tuple:
        """The player's x and y."""
        return struct.unpack('<2f', self.m.read(self.player + OFF_POSITION, 8))

    def enter(self, kind: str) -> None:
        """Puts the player in arena `kind` at noon in clear weather, unkillable, with the wildlife dead."""
        self.b.console('cow Tamriel %d %d' % ARENAS[kind])
        self.b.wait_ready(60000)
        time.sleep(1)
        for line in ('set timescale to 20', 'set gamehour to 11', 'fw 81a', PLAYER_HEALTH,
                     'player.setav healrate 0', 'killall'):
            self.b.console(line)
        self.current = kind == 'water'
        if self.current:
            self.b.console('player.setpos z %f' % SWIM_HEIGHT)
        self.home = tuple(look.number(self.b.console('player.getpos %s' % axis)) for axis in 'xyz')

    def place_player(self, offset: tuple) -> None:
        """Moves the player `offset` from the arena's middle, onto the ground, facing the middle.

        An actor off screen is not posed: a still of one shows its bind pose.
        """
        self.b.batch(['player.setpos x %f' % (self.home[0] + offset[0]),
                      'player.setpos y %f' % (self.home[1] + offset[1]),
                      'player.setpos z %f' % (self.home[2] + 60),
                      'player.setangle x 0', 'player.setangle z %d' % (180 if offset[1] > 0 else 0)])

    def spawn(self, form: int) -> tuple:
        """(address, reference id) of a new `form` where the player stands."""
        base = actor_ptr(self.b, form)
        if not base or self.m.read(base + OFF_FORM_TYPE, 1)[0] != NPC_TYPE:
            raise BridgeError('%08X is not an actor base in this load order' % form)
        made = int(self.b.call(rva=PLACE_AT_ME_RVA, args_=[0, 0, self.player, base, 1, 0, 0])['result'])
        if not made:
            raise BridgeError('PlaceAtMe made nothing')
        return made, struct.unpack('<I', self.m.read(made + OFF_FORM_ID, 4))[0]

    def health(self) -> float:
        """The player's health."""
        return look.number(self.b.console('player.getav health'))


class Trial:
    """One creature's run."""

    def __init__(self, arena: Arena, row: dict, index: int, out: str):
        """`index` is the plugin's load-order slot; stills go into `out`."""
        self.arena, self.row = arena, row
        self.stem = os.path.join(out, '%s_%s_%06X' % (row['plugin'].split('.')[0], ascii(row['folder'])[1:-1].replace(chr(92), ''),
                                                      row['fid']))
        self.form = index << 24 | row['fid']
        self.actor = self.ref = 0
        self.model, self.taken = None, {}

    def still(self, name: str, view: str) -> None:
        """One still of the creature from `view`, the world frozen."""
        try:
            self.frame(view)
            self.taken[name] = frame(self.arena.b, '%s_%s.png' % (self.stem, name))
        finally:
            look.release(self.arena.b)

    def frame(self, view: str, tries: int = 3) -> None:
        """Watches the creature move from `view`, then freezes the world on it; a camera still switching is asked again."""
        try:
            for freeze in (False, True):
                look.free_camera(self.arena.b, freeze)
                look.place(self.arena.b, self.eye(view))
                time.sleep(0 if freeze else POSED)
        except look.NotInView:
            if tries < 2:
                raise
            look.release(self.arena.b)
            self.frame(view, tries - 1)

    def eye(self, view: str) -> tuple:
        """The camera pose that frames the whole model from `view`."""
        m = self.arena.m
        root = m.u64(m.u64(self.actor + OFF_LOADED) + OFF_ROOT)
        x, y, z, radius = struct.unpack('<4f', m.read(root + OFF_BOUND, 16))
        yaw = struct.unpack('<f', m.read(self.actor + OFF_POSITION - 4, 4))[0] + math.radians(BEARING[view])
        reach = max(radius, 40.0) * FRAMING
        return look.facing_point((x + reach * math.sin(yaw), y + reach * math.cos(yaw), z + reach * ABOVE), (x, y, z))

    def watch(self) -> None:
        """Takes one still of the first swing, the first shot and the first cast."""
        state = struct.unpack('<I', self.arena.m.read(self.actor + OFF_STATE, 4))[0] >> 28
        kind = 'melee' if state in (2, 3) else 'ranged' if state >= 10 else ''
        for hand in (0, 1):
            caster = self.arena.m.u64(self.actor + OFF_CASTERS + 8 * hand)
            if not kind and caster and self.arena.m.i32(caster + OFF_SPELL + 8) >= 3:
                kind = 'cast'
        if kind and kind not in self.taken:
            self.still(kind, 'side')

    def regions(self, graph: int) -> list:
        """What the tracer samples, in the order `decode` reads it."""
        process = self.arena.m.u64(self.actor + OFF_PROCESS)
        values = value_set(self.arena.m, graph, len(self.model['variables']))
        spans = [(0, self.arena.clock, 0, 4), (0, self.actor + OFF_POSITION, 0, 12), (0, self.actor + OFF_STATE, 0, 8),
                 (0, self.arena.player + OFF_POSITION, 0, 12)]
        spans += [(1, self.actor + OFF_CASTERS + 8 * hand, OFF_SPELL, 12) for hand in (0, 1)]
        spans += [(1, process + slot, OFF_FORM_ID, 4) for slot in OFF_EQUIPPED]
        spans.append((1, values + 0x10, 0, 4 * len(self.model['variables'])))
        return [{'kind': kind, 'addr': str(addr), 'off': off, 'len': size} for kind, addr, off, size in spans]

    def decode(self, path: str, regions: list) -> list:
        """The traced samples as rows; repeated clock values (a frozen world) are dropped."""
        rows, last = [], None
        for kind, payload in read_records(path):
            if kind != 1:
                continue
            at, parts = 8, []
            for region in regions:
                parts.append(payload[at + 1:at + 1 + region['len']] if payload[at] else None)
                at += 1 + region['len']
            if None in parts[:4] or parts[0] == last:
                continue
            last = parts[0]
            rows.append(self.sample(parts))
        return rows

    def sample(self, parts: list) -> dict:
        """One traced sample, named."""
        words = parts[8]
        real = {name for name, kind in zip(self.model['variables'], self.model['types']) if kind.endswith('REAL')}
        values = {name: struct.unpack_from('<f' if name in real else '<i', words, 4 * i)[0]
                  for i, name in enumerate(self.model['variables'])} if words else {}
        casters = [struct.unpack('<QI', part) if part else (0, 0) for part in parts[4:6]]
        return {'t': struct.unpack('<f', parts[0])[0] * 180.0, 'pos': struct.unpack('<3f', parts[1]),
                'state': struct.unpack('<2I', parts[2]), 'player': struct.unpack('<3f', parts[3]),
                'spell': [spell for spell, _ in casters], 'cast': [state for _, state in casters],
                'hands': [struct.unpack('<I', part)[0] if part else 0 for part in parts[6:8]], 'vars': values}

    def load_model(self, cache: str) -> None:
        """The variable names and types of the creature's shipped graph, kept in `cache`."""
        key = os.path.join(cache, os.path.basename(self.row['behavior']) + '.json')
        if not os.path.exists(key):
            shipped = shipped_graph(self.row)
            local = os.path.abspath(key[:-5])
            output_files.copy_to(shipped, local)
            model = graph_model(local)
            with open(key, 'w', encoding='utf-8') as f:
                json.dump({'variables': model['variables'], 'types': model['types']}, f)
        with open(key, encoding='utf-8') as f:
            self.model = json.load(f)

    def appear(self) -> int:
        """Spawns the creature unseen, moves the player to the fight spot; the creature's behavior graph."""
        self.arena.place_player((0, 0))
        self.actor, self.ref = self.arena.spawn(self.form)
        self.arena.place_player(FIGHT_OFFSET)
        limit = time.time() + 8
        while True:
            try:
                return behavior_graph(self.arena.b, self.arena.m, self.actor)
            except BridgeError:
                if time.time() > limit:
                    raise
                time.sleep(0.05)

    def fight(self, graph: int) -> dict:
        """The fight and the chase, traced; the samples and the health the player lost in each."""
        path, regions = os.path.abspath(self.stem + '.trace'), self.regions(graph)
        console, lost = self.arena.b.console, [self.arena.health()]
        self.arena.b.request('trace', action='start', path=path, interval_ms=INTERVAL_MS, meta='{}', regions=regions)
        try:
            console('startcombat player', ref=self.ref)
            self.arena.wait(FIGHT, self.watch)
            lost.append(self.arena.health())
            moved = self.arena.hour() * 180.0
            self.arena.place_player(CHASE_OFFSET)
            self.arena.wait(CHASE, self.watch)
            lost.append(self.arena.health())
        finally:
            self.arena.b.request('trace', action='stop')
        samples = self.decode(path, regions)
        os.remove(path)
        return {'samples': samples, 'moved': moved, 'lost': [a - b for a, b in zip(lost, lost[1:])]}

    def spell_ids(self, samples: list) -> dict:
        """Spell pointer -> FormID of every spell a caster held."""
        found = {spell for sample in samples for spell in sample['spell'] if spell}
        return {spell: struct.unpack('<I', self.arena.m.read(spell + OFF_FORM_ID, 4))[0] for spell in found}

    def run(self, cache: str) -> dict:
        """The whole trial; its result row."""
        console = self.arena.b.console
        self.load_model(cache)
        console('set gamehour to 11')
        console('fw 81a')
        console(PLAYER_HEALTH)
        console('tdetect')
        console('killall')
        try:
            graph = self.appear()
            time.sleep(STREAM_IN)
            self.arena.wait(IDLE)
            self.still('front', 'front')
            self.still('side', 'side')
        finally:
            console('tdetect')
        fought = self.fight(graph)
        spells = self.spell_ids(fought['samples'])
        console('kill', ref=self.ref)
        self.arena.wait(DYING)
        self.still('dead', 'side')
        result = judge(self.row, fought, spells)
        with open(self.stem + '.samples.json', 'w', encoding='utf-8') as f:
            json.dump(fought, f)
        return result

    def clear(self) -> None:
        """Removes the creature and whatever it left on the player."""
        if self.ref:
            self.arena.b.batch(['disable', 'markfordelete'], ref=self.ref, stop_on_error=False)
        self.arena.b.batch(['player.dispelallspells', 'player.stopcombat', 'killall'], stop_on_error=False)


def active_plugins() -> list:
    """The instance's enabled plugin files in load order, lowercase."""
    with open(ti.plugins_txt(), encoding='utf-8') as f:
        return [line[1:].strip().lower() for line in f if line.startswith('*')]


def shipped_graph(row: dict) -> str:
    """The converted behavior file of a plan row: its own plugin's, else that of the loaded master whose rig it uses."""
    folders = [os.path.join('output', name, 'meshes', row['behavior']) for name in [row['plugin'], *active_plugins()]]
    return next((path for path in folders if output_files.exists(path)), folders[0])


def load_index(plugin: str) -> int:
    """The load-order slot of the plugin inside output folder `plugin`."""
    names = [name.lower() for name in ti.plugins_of([plugin])]
    return FIRST_INDEX + next(i for i, name in enumerate(active_plugins()) if name in names)


def chosen(args, done: set) -> list:
    """The plan's rows this run takes, in order."""
    with open(args.plan, encoding='utf-8') as f:
        rows = json.load(f)
    only = {name.lower() for name in args.only}
    return [row for row in rows if (row['fight'] or only) and (not args.plugin or row['plugin'] == args.plugin)
            and (not only or only & {row['edid'].lower(), row['folder'].lower()})
            and (row['plugin'], row['fid']) not in done]


def run(args) -> int:
    """Runs rows until none is left or `--seconds` have passed; 0 when all are done."""
    os.makedirs(args.out, exist_ok=True)
    results = os.path.join(args.out, 'results.jsonl')
    done = set()
    if os.path.exists(results):
        with open(results, encoding='utf-8') as f:
            done = {(row['plugin'], row['fid']) for row in map(json.loads, f)}
    rows, started = chosen(args, done), time.time()
    with ti.connect(20) as bridge:
        arena, inside = Arena(bridge), None
        while rows and time.time() - started < args.seconds:
            row = rows.pop(0)
            kind = 'water' if row['flags'] & 0x70 == 0x10 else 'land'
            if kind != inside:
                arena.enter(kind)
                inside = kind
            trial = Trial(arena, row, load_index(row['plugin']), args.out)
            try:
                result = trial.run(args.out)
            except (BridgeError, look.NotInView) as error:
                if not ti.running_pid() or bridge.request('status').get('in_main_menu'):
                    raise
                result = {'verdict': ['ERROR %s' % error]}
            trial.clear()
            line = {key: row[key] for key in ('plugin', 'folder', 'edid', 'name', 'fid')}
            line.update(result, stills=trial.taken)
            with open(results, 'a', encoding='utf-8') as f:
                f.write(json.dumps(line) + '\n')
            print('%-22s %-30s %s' % (row['folder'], row['edid'], result.get('summary', '')), result['verdict'], flush=True)
    print('%d left' % len(rows))
    return 0 if not rows else 3


def start() -> int:
    """Launches the instance at the fixed-step speed and enters a cell, grass and menus off."""
    with ti.ini_overrides(ti.FAST_INI):
        ti.launch()
        with ti.connect(120) as bridge:
            ti.enter_cell(bridge, 'QASmoke', 3)
            bridge.console('tg')
            bridge.console('tm')
    return 0


def main() -> int:
    """Command-line entry point."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('action', choices=('start', 'run'))
    parser.add_argument('--instance', type=int, required=True)
    parser.add_argument('--plan')
    parser.add_argument('--out')
    parser.add_argument('--plugin')
    parser.add_argument('--only', nargs='*', default=[])
    parser.add_argument('--seconds', type=float, default=55)
    args = parser.parse_args()
    ti.use_instance(args.instance)
    return start() if args.action == 'start' else run(args)


if __name__ == '__main__':
    sys.exit(main())
