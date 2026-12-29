"""Records what a test game's path smoother is asked and which requests it refuses (Skyrim 1.6.1170 only).

    python -m tools.live.path_tap arm <state.json>             # on a kept test game, before the walk
    python -m tools.live.path_tap dump <state.json> [--box X0 Y0 X1 Y1]

Prints the newest 64 requests (start, goal, triangles of the strip) and refusals (also the body radius and each
obstacle circle). A strip refused from every start on one side of a spot, and granted beyond it, is blocked there.
See: docs/commentary/tes5_import_navmesh.md#a-pinch-gives-no-path
"""

import argparse
import ctypes
import json
import struct
import sys

import keystone

from tools.live import test_instance
from tools.live.game_bridge import Bridge

#: (call site, function called) RVAs: the smoother's run, and its note of a strip it could not get through.
SITES = {'ask': (0x11a30a4, 0x121af80), 'refused': (0x121b387, 0x121e230)}
#: Where the start and the goal position lie at each site.
ENDS = {'ask': ('rdx+0x10', 'r8+0x10'), 'refused': ('rcx+0x1c0', 'rcx+0x1e0')}
#: The code section, searched for the unused bytes between functions that hold the jumps out.
TEXT_START, TEXT_BYTES, PAGE = 0x1000, 0x40000, 0x1000
#: Records kept per site, bytes of each, obstacles kept per record and dwords of an obstacle.
KEPT, RECORD, OBSTACLES, OBSTACLE_WORDS = 64, 2048, 50, 9
JUMP = bytes.fromhex('FF2500000000')
PAGE_EXECUTE_READWRITE = 0x40


def record_code(name, buf, target):
    """Machine code that stores one record of site `name` in `buf` and goes on to `target`; keeps every argument."""
    start, goal = ENDS[name]
    words = """mov r10, {buf}; mov eax, 1; lock xadd dword ptr [r10], eax; and eax, {last}; shl eax, 11;
        lea r10, [r10+rax+64]; movups xmm0, [{start}]; movups [r10], xmm0; movups xmm0, [{goal}];
        movups [r10+16], xmm0; mov rax, [rcx+0x210]; mov eax, [rax+0x18]; mov [r10+32], eax;
        mov dword ptr [r10+36], 0; mov r11, [rcx+0x1a8]; mov eax, [r11+0xc0]; mov [r10+40], eax;
        mov r11, [r11+0x98]; test r11, r11; je done; mov eax, [r11+0x10]; mov [r10+36], eax; mov r11, [r11];
        cmp eax, {most}; jbe fits; mov eax, {most}; fits: imul eax, eax, {words}; add r10, 64;
        copy: test eax, eax; je done; dec eax; movss xmm0, [r11+rax*4]; movss [r10+rax*4], xmm0; jmp copy;
        done: nop""".format(buf=buf, last=KEPT - 1, start=start, goal=goal, most=OBSTACLES, words=OBSTACLE_WORDS)
    code, _count = keystone.Ks(keystone.KS_ARCH_X86, keystone.KS_MODE_64).asm(words.replace('\n', ' '))
    return bytes(code) + JUMP + struct.pack('<Q', target)


def read(bridge, address, length):
    """`length` bytes of the game's memory."""
    return bytes.fromhex(bridge.readmem(address=address, length=length)['hex'].replace(' ', ''))


def gaps(bridge, base, count):
    """`count` addresses of 14 unused bytes between two functions."""
    out = []
    for page in range(TEXT_START, TEXT_START + TEXT_BYTES, PAGE):
        at = read(bridge, base + page, PAGE).find(b'\xcc' * 15)
        if at >= 0:
            out.append(base + page + at + 1)
        if len(out) == count:
            return out
    raise SystemExit('no unused bytes found')


def unprotect(bridge, address, length):
    """Makes a stretch of the game's memory writable and executable."""
    kernel = ctypes.windll.kernel32
    kernel.GetModuleHandleW.restype = kernel.GetProcAddress.restype = ctypes.c_void_p
    kernel.GetProcAddress.argtypes = [ctypes.c_void_p, ctypes.c_char_p]
    protect = kernel.GetProcAddress(kernel.GetModuleHandleW('kernel32.dll'), b'VirtualProtect')
    bridge.call(address=protect, args_=[address, length, PAGE_EXECUTE_READWRITE, bridge.alloc(16)])


def arm(bridge):
    """Hooks both sites of a fresh game; returns `{site: buffer address}`."""
    base, buffers = bridge.resolve(rva=TEXT_START)['module_base'], {}
    for (name, (site, target)), gap in zip(SITES.items(), gaps(bridge, base, len(SITES))):
        call = read(bridge, base + site, 5)
        if call != b'\xe8' + struct.pack('<i', target - site - 5):
            raise SystemExit('%s: not the call expected (another game version, or armed already)' % name)
        buffers[name] = bridge.alloc(64 + KEPT * RECORD)
        bridge.writemem(buffers[name], bytes(64))
        code = record_code(name, buffers[name], base + target)
        cave = bridge.alloc(len(code))
        for address, data in ((cave, code), (gap, JUMP + struct.pack('<Q', cave)),
                              (base + site + 1, struct.pack('<i', gap - base - site - 5))):
            unprotect(bridge, address, len(data))
            bridge.writemem(address, data)
    return buffers


def dump(bridge, buffers, box):
    """Prints each site's records, oldest first; with `box` only those that start inside it."""
    for name, buf in buffers.items():
        count = struct.unpack('<I', read(bridge, buf, 4))[0]
        print('%s: %d' % (name, count))
        for i in range(max(0, count - KEPT), count):
            at = buf + 64 + RECORD * (i % KEPT)
            sx, sy, sz, gx, gy, gz, tris, circles, radius = struct.unpack('<3f4x3f4xIIf', read(bridge, at, 44))
            if box and not (box[0] <= sx <= box[2] and box[1] <= sy <= box[3]):
                continue
            print('  %d: %.0f %.0f %.0f -> %.0f %.0f %.0f, %d triangles, radius %.0f'
                  % (i, sx, sy, sz, gx, gy, gz, tris, radius))
            for k in range(min(circles, OBSTACLES) if name == 'refused' else 0):
                x, y, z, r = struct.unpack('<3f12xf', read(bridge, at + 64 + 4 * OBSTACLE_WORDS * k, 28))
                print('      obstacle %.0f %.0f %.0f, radius %.0f' % (x, y, z, r))


def main():
    """CLI."""
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('do', choices=('arm', 'dump'))
    ap.add_argument('state')
    ap.add_argument('--box', type=float, nargs=4, metavar=('X0', 'Y0', 'X1', 'Y1'))
    a = ap.parse_args()
    with Bridge(pipe=test_instance.PIPE, timeout=60) as bridge:
        if a.do == 'arm':
            with open(a.state, 'w', encoding='utf-8') as fh:
                json.dump(arm(bridge), fh)
        else:
            with open(a.state, encoding='utf-8') as fh:
                dump(bridge, json.load(fh), a.box)
    return 0


if __name__ == '__main__':
    sys.exit(main())
