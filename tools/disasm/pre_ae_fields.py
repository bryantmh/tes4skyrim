"""Which struct fields a function reads on AE 1.6.1170, SE 1.5.97 and VR 1.4.15, side by side.

The check `pre_ae_ids.txt` needs before an id is listed: a function whose three bodies read the same
displacements is the same code on the same layout, and a Papyrus native's body shows where a vanilla
function reads a field the runtime reads too (a shift on SE, a per-field value on VR).

Usage:
    python -m tools.disasm.pre_ae_fields --native Quest.GetCurrentStageID Actor.GetSitState
    python -m tools.disasm.pre_ae_fields --rva 1.6.1170=0x747740 1.5.97=0x6b2c80 VR=0x6d5ff0
    python -m tools.disasm.pre_ae_fields --vtable PlayerCharacter 186 186 188
See: docs/reference/address_library_formats.md#pre-ae-tables
"""

from __future__ import annotations

import argparse
import re
import sys

from tools.disasm.pre_ae_map import EXES, Image, registration

#: A `[reg + disp]` memory operand that is not the stack or rip.
DISP = re.compile(r'\[(r(?!sp|ip)\w+) \+ (0x[0-9a-f]+)\]')
#: A direct call or jump target.
TARGET = re.compile(r'^0x([0-9a-f]+)$')


def reads(image: Image, start: int, depth: int = 0, limit: int = 200) -> list:
    """Displacements read from `start` to its first `ret` (and direct callees to `depth`), in first-seen order."""
    out, base = [], image.bin.base
    for insn in image.bin.disasm(start, limit):
        out += [d for _r, d in DISP.findall(insn.op_str) if d not in out]
        m = TARGET.match(insn.op_str) if insn.mnemonic in ('call', 'jmp') else None
        if m and depth and image.is_code(int(m.group(1), 16) - base):
            out += [d for d in reads(image, int(m.group(1), 16) - base, depth - 1, 60) if d not in out]
        if insn.mnemonic == 'ret' or (insn.mnemonic == 'jmp' and m):
            break
    return out


def starts(args, image: Image, build: str, index: int) -> list:
    """(label, rva) of every function the arguments name in `build`."""
    if args.native:
        return [(n, registration(image, *n.split('.'))) for n in args.native]
    if args.vtable:
        vtable = image.bin.vtables_for(args.vtable[0])[0]
        slot = int(args.vtable[1 + index])
        return [('%s slot %d' % (args.vtable[0], slot), image.bin.u64(vtable + slot * 8) - image.bin.base)]
    rows = dict(r.split('=') for r in args.rva)
    return [(build, int(rows[build], 16))] if build in rows else []


def main() -> int:
    """Print each named function's reads per build."""
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    group = ap.add_mutually_exclusive_group(required=True)
    group.add_argument('--native', nargs='+', help='Script.Function natives, found at their registration')
    group.add_argument('--rva', nargs='+', help='build=rva pairs (builds: 1.6.1170 1.5.97 VR)')
    group.add_argument('--vtable', nargs=4, help='RTTI class, then its slot on AE, SE and VR')
    ap.add_argument('--depth', type=int, default=0, help='direct-call levels to follow')
    args = ap.parse_args()
    for index, (build, exe) in enumerate(EXES.items()):
        image = Image(exe)
        for label, rva in starts(args, image, build, index):
            found = ' '.join(reads(image, rva, args.depth)) if rva else '(not found)'
            print('%-36s %-9s %-10s %s' % (label, build, hex(rva) if rva else '-', found), flush=True)
    return 0


if __name__ == '__main__':
    sys.exit(main())
