"""An NPC with a gun fights the player on a test instance: every shot, reload and change of sights with the distance.

    python -m tools.live.gun_npc --instance N --gun 050E3778 --round 0508ED03 [--npc FORM] [--distance 1300]
        [--seconds 60] [--still out.png] [--at 2] [--rounds 60]

`--still` freezes the fight when the gun has fired `--at` shots since its last reload: a full magazine shows the reload.
`--npc` keeps its own combat style; `--npc` without `--gun` keeps its own weapon as well. Seconds are game seconds.

See: docs/commentary/headless_testing.md#gun-sweep
"""

import argparse
import struct
import sys
import time
from contextlib import closing

from tools.live import look, test_instance as ti
from tools.live.graph_vars import Mem, actor_ptr, behavior_graph, hkarray, live_names, value_set
from tools.live.gun_range import TARGET, Range
from tools.live.proof_capture import frame

#: Graph variables one sample reads.
VARIABLES = ('iGunShots', 'iGunZoom', 'iRightHandType')
#: Game seconds in one hour of the game's clock at its usual rate.
SECONDS_PER_HOUR = 180.0


def reader(gun_range: Range, ref: int):
    """A function that reads the NPC's VARIABLES at once, as a dict."""
    mem = Mem(gun_range.b)
    graph = behavior_graph(gun_range.b, mem, actor_ptr(gun_range.b, ref))
    names = live_names(mem, graph)
    words = hkarray(mem, value_set(mem, graph, len(names)) + 0x10)[0]
    at = {name: 4 * names.index(name) for name in VARIABLES}
    return lambda: {name: struct.unpack_from('<i', mem.read(words, 4 * len(names)), at[name])[0] for name in at}


def surroundings(gun_range: Range, ref: int, rounds: int) -> dict:
    """The NPC's distance from the player, whether it fights, and the rounds it still carries."""
    b = gun_range.b
    row = {'dist': round(look.number(b.console('getdistance player', ref=ref)), -1),
           'combat': 'is in combat' in b.console('isincombat', ref=ref)}
    if rounds:
        row['rounds'] = look.number(b.console('getitemcount %x' % rounds, ref=ref))
    return row


def take_still(gun_range: Range, ref: int, path: str) -> None:
    """A frozen still of the NPC from its side."""
    look.free_camera(gun_range.b, True)
    look.aim(gun_range.b, ref, 'side', 200)
    frame(gun_range.b, path)
    look.release(gun_range.b)


def stand(gun_range: Range, args) -> int:
    """The NPC in front of the player, armed and at war with the player; its reference."""
    arena, b = gun_range.arena, gun_range.b
    gun_range.enter()
    gun_range.close()
    b.batch(['killall', 'player.stopcombat'], stop_on_error=False)
    if 'off' in b.console('tcai').lower():
        b.console('tcai')
    b.console('player.forceav health 1000000')
    arena.place_player((0, args.distance))
    ref = arena.spawn(args.npc)[1]
    arena.place_player((0, 0))
    lines = ['forceav health 1000000', 'setav confidence 4']
    if args.gun:
        lines += ['removeallitems', 'additem %x 1' % args.gun, 'additem %x %d' % (args.round, args.rounds),
                  'equipitem %x' % args.gun]
    for line in lines + ['startcombat player']:
        b.console(line, ref=ref)
    return ref


def watch(gun_range: Range, ref: int, args) -> list:
    """[(game second, graph values with the surroundings)] at every change of a graph value."""
    arena, rows, last, read = gun_range.arena, [], {}, reader(gun_range, ref)
    start = arena.hour()
    while (second := (arena.hour() - start) * SECONDS_PER_HOUR) < args.seconds:
        values = read()
        if values == last:
            time.sleep(0.002)
            continue
        last = values
        if args.still and values['iGunShots'] == args.at:
            take_still(gun_range, ref, args.still)
            args.still = ''
        rows.append((round(second, 1), {**values, **surroundings(gun_range, ref, args.round)}))
        print(rows[-1], flush=True)
    return rows


def main() -> int:
    """Command-line entry point."""
    def form(text):
        """A hexadecimal FormID."""
        return int(text, 16)
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--instance', type=int, required=True)
    parser.add_argument('--gun', type=form, default=0)
    parser.add_argument('--round', type=form, default=0)
    parser.add_argument('--npc', type=form, default=TARGET)
    parser.add_argument('--rounds', type=int, default=60)
    parser.add_argument('--distance', type=float, default=1300)
    parser.add_argument('--seconds', type=float, default=60)
    parser.add_argument('--still', default='')
    parser.add_argument('--at', type=int, default=2)
    args = parser.parse_args()
    ti.use_instance(args.instance)
    with ti.connect(20) as bridge, closing(Range(bridge)) as gun_range:
        ref = stand(gun_range, args)
        health = look.number(bridge.console('player.getav health'))
        rows = watch(gun_range, ref, args)
        lost = health - look.number(bridge.console('player.getav health'))
        print('%d rows, the player lost %.0f health' % (len(rows), lost))
        bridge.batch(['disable', 'markfordelete'], ref=ref, stop_on_error=False)
    return 0


if __name__ == '__main__':
    sys.exit(main())
