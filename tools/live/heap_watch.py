"""Watch the game's default memory heap on a running test instance.

Prints, every few seconds, the bytes the engine's default heap has handed out against its fixed 2 GB size,
read with ReadProcessMemory (no thread is ever suspended). A heap at its size makes the next allocation run the
out-of-memory handler, which can deadlock a cell load.
See: docs/commentary/headless_testing.md#default-heap-exhaustion

    python -m tools.live.heap_watch --instance 3 [--every 10] [--out temp/heap/run.txt]
"""
from __future__ import annotations

import argparse
import ctypes
import os
import struct
import time

from tools.live import test_instance
from tools.live.win_stackwalk import k32, module_map, open_proc

#: MemoryManager singleton RVA in SkyrimSE 1.6.1170 (the instances' build; game_bridge ids.h kMemoryManager).
MEMORY_MANAGER_RVA = 0x35F11E0
#: MemoryManager field holding the default heap.
DEFAULT_HEAP = 0x28
#: Default-heap u32 fields: reserved size, current (committed) size, bytes allocated, high-water mark.
FIELDS = (('size', 0x48), ('current', 0x58), ('used', 0x68), ('high', 0x70))


def read(h, addr: int, n: int) -> bytes | None:
    """n bytes at addr in the target, None when unreadable."""
    buf = ctypes.create_string_buffer(n)
    got = ctypes.c_size_t()
    ok = k32.ReadProcessMemory(ctypes.c_void_p(h), ctypes.c_void_p(addr), buf,
                               ctypes.c_size_t(n), ctypes.byref(got))
    return buf.raw if ok and got.value == n else None


def heap_stats(h, base: int) -> dict | None:
    """The default heap's FIELDS in bytes, None when the heap is not readable yet."""
    raw = read(h, base + MEMORY_MANAGER_RVA + DEFAULT_HEAP, 8)
    heap = struct.unpack('<Q', raw)[0] if raw else 0
    block = read(h, heap, 0x78) if heap else None
    if not block:
        return None
    return {name: struct.unpack_from('<I', block, off)[0] for name, off in FIELDS}


def line(stats: dict) -> str:
    """One report line: each field in MB, and the share of the heap in use."""
    mb = '  '.join('%s %7.1f MB' % (k, v / 2 ** 20) for k, v in stats.items())
    return '%s  %s  (%.1f%% used)' % (time.strftime('%H:%M:%S'), mb, 100.0 * stats['used'] / stats['size'])


def main() -> int:
    """Poll the instance's game until it exits, printing and appending one line per sample."""
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--instance', type=int, required=True)
    ap.add_argument('--every', type=float, default=10.0)
    ap.add_argument('--out')
    args = ap.parse_args()
    test_instance.use_instance(args.instance)
    pid = test_instance.running_pid()
    if not pid:
        raise SystemExit('instance %d runs no game' % args.instance)
    h = open_proc(pid)
    base = next(b for b, _e, name in module_map(h) if os.path.basename(name).lower() == 'skyrimse.exe')
    while test_instance.running_pid() == pid:
        stats = heap_stats(h, base)
        if stats:
            text = line(stats)
            print(text, flush=True)
            if args.out:
                with open(args.out, 'a', encoding='utf-8') as f:
                    f.write(text + '\n')
        time.sleep(args.every)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
