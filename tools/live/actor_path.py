"""Read the path an actor on a running test instance is walking, from the engine's own path arbiter.

    python -m tools.live.actor_path --instance 2 0501E745

Prints the running package, the arbiter's state (0 failed, 1 queued, 2 following, 3 complete), the request's start
and goal, and every point of the path it is on. A path of two points far short of the goal is a partial one.
See: docs/commentary/tes5_import_package.md#the-pathing-queue-cap
"""

import argparse
import struct

from tools.live import fail_snapshot, test_instance
from tools.live.game_bridge import Bridge

#: Offsets on 1.6.1170: Actor -> MovementControllerNPC, controller -> an interface of its path arbiter.
OFF_CONTROLLER, OFF_ARBITER = 0x150, 0xB8
#: Offsets in the arbiter: state, request, path; in the request: start and goal; in the path: its point array.
OFF_STATE, OFF_REQUEST, OFF_PATH = 0x48, 0x50, 0x58
OFF_START, OFF_GOAL, OFF_POINTS = 0x10, 0x58, 0x90
#: Bytes per path point, and the most points read.
POINT_SIZE, MAX_POINTS = 72, 40
STATES = ('failed', 'queued', 'following', 'complete')


class Runtime:
    """The name resolver `running_package` wants, for ids that are runtime FormIDs already."""

    @staticmethod
    def runtime(ref: str) -> int:
        """`ref` as a number."""
        return int(ref, 16)


class Reader:
    """Typed reads of the live game's memory."""

    def __init__(self, bridge):
        """Reads through `bridge`."""
        self.bridge = bridge

    def unpack(self, address: int, layout: str) -> tuple:
        """The values `layout` describes at `address`."""
        data = self.bridge.readmem(address=address, length=struct.calcsize(layout))['hex']
        return struct.unpack(layout, bytes.fromhex(data))

    def pointer(self, address: int) -> int:
        """The pointer stored at `address`."""
        return self.unpack(address, '<Q')[0]

    def whole(self, interface: int) -> int:
        """The start of the object `interface` is a base of, from its RTTI locator's offset."""
        locator = self.pointer(self.pointer(interface) - 8)
        return interface - self.unpack(locator + 4, '<I')[0]


def report(bridge, ref: str) -> list:
    """The lines describing the path of the actor with runtime FormID `ref`."""
    read = Reader(bridge)
    actor = int(bridge.call(id=fail_snapshot.LOOKUP_BY_ID, args_=[int(ref, 16)])['result'])
    if not actor:
        return ['%s: no such reference' % ref]
    controller = read.pointer(actor + OFF_CONTROLLER)
    if not controller:
        return ['%s: no movement controller (not loaded)' % ref]
    arbiter = read.whole(read.pointer(controller + OFF_ARBITER))
    state = read.unpack(arbiter + OFF_STATE, '<I')[0]
    lines = ['%s: %s, path %s' % (ref, fail_snapshot.running_package(bridge, ref, Runtime),
                                  STATES[state] if state < len(STATES) else state)]
    request, path = read.pointer(arbiter + OFF_REQUEST), read.pointer(arbiter + OFF_PATH)
    if request:
        ends = [read.unpack(request + at, '<3f') for at in (OFF_START, OFF_GOAL)]
        lines.append('asked from (%.1f, %.1f, %.1f) to (%.1f, %.1f, %.1f)' % (ends[0] + ends[1]))
    if path:
        points, count = read.pointer(path + OFF_POINTS), read.unpack(path + OFF_POINTS + 0x10, '<I')[0]
        for i in range(min(count, MAX_POINTS)):
            lines.append('%3d (%.1f, %.1f, %.1f)' % ((i,) + read.unpack(points + i * POINT_SIZE, '<3f')))
    return lines


def main() -> None:
    """Print the path of each actor named on the command line."""
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--instance', type=int, default=1, help='test instance slot (1 = the first)')
    parser.add_argument('refs', nargs='+', help='runtime FormIDs, hex')
    args = parser.parse_args()
    test_instance.use_instance(args.instance)
    bridge = Bridge(pipe=test_instance.PIPE, timeout=20)
    for ref in args.refs:
        print('\n'.join(report(bridge, ref)))


if __name__ == '__main__':
    main()
