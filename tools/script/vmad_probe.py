#!/usr/bin/env python3
"""Report which records in a TES5 plugin carry a given Papyrus script VMAD,
and (with --props) the script's bound property values.

Answers "is this script attached to the base NPC_ or to the placed ACHR?" — the
distinction that decides whether reference events (OnPackageEnd, OnActivate,
OnHit, ...) are ever delivered — and "did its properties actually bind?", since
an unbound Object property is None and every `== <prop>` test silently fails.
See CLAUDE.md / object_scripts.py.

Usage:
    python tools/script/vmad_probe.py output/Oblivion.esm/Oblivion.esm TES4_CGRenoteScript
    python tools/script/vmad_probe.py <esm> <script> --props
    python tools/script/vmad_probe.py <esm> <script> --types NPC_,ACHR
"""
import argparse
import mmap
import struct
import sys

from tes5_import.base.tes5_reader import records, subrecords


def _records(buf):
    """Yield (sig, formid, flags, data) for every record, descending GRUPs."""
    for rec in records(bytes(buf)):
        yield rec.sig, rec.form_id, rec.flags, rec.body


def _subrecords(data):
    """Yield `(tag, data)`; XXXX oversized payloads are already resolved."""
    return subrecords(data)


def _wstring(buf, pos):
    n = struct.unpack_from('<H', buf, pos)[0]
    return buf[pos + 2:pos + 2 + n].decode('latin1'), pos + 2 + n


#: VMAD array property types: Object, String, Int, Float and Bool arrays.
_ARRAYS = {11: 'Object[]', 12: 'String[]', 13: 'Int[]', 14: 'Float[]', 15: 'Bool[]'}


def _parse_array(vmad, pos, ptype):
    """An array property's values (FormIDs as hex) and the position after it."""
    n = struct.unpack_from('<I', vmad, pos)[0]
    pos += 4
    values = []
    for _ in range(n):
        if ptype == 11:
            values.append(f'{struct.unpack_from("<HhI", vmad, pos)[2]:08X}')
            pos += 8
        elif ptype == 12:
            text, pos = _wstring(vmad, pos)
            values.append(text)
        elif ptype == 15:
            values.append(vmad[pos])
            pos += 1
        else:
            values.append(struct.unpack_from('<i' if ptype == 13 else '<f', vmad, pos)[0])
            pos += 4
    return values, pos


def _read_prop(vmad, pos, ptype):
    """(kind, value, position after) of one property's value; None for a type this tool does not read."""
    if ptype == 1:
        return 'Object', f'{struct.unpack_from("<HhI", vmad, pos)[2]:08X}', pos + 8
    if ptype == 2:
        text, pos = _wstring(vmad, pos)
        return 'String', text, pos
    if ptype in (3, 4):
        return ('Int' if ptype == 3 else 'Float'), struct.unpack_from('<i' if ptype == 3 else '<f', vmad, pos)[0], pos + 4
    if ptype == 5:
        return 'Bool', vmad[pos], pos + 1
    if ptype in _ARRAYS:
        values, pos = _parse_array(vmad, pos, ptype)
        return _ARRAYS[ptype], ' '.join(map(str, values)), pos
    return None


def _parse_props(vmad, want_lower):
    """Yield (prop_name, kind, value) for the named script in this VMAD."""
    pos = 6
    count = struct.unpack_from('<H', vmad, 4)[0]
    for _ in range(count):
        name, pos = _wstring(vmad, pos)
        nprops = struct.unpack_from('<H', vmad, pos + 1)[0]
        pos += 3
        for _ in range(nprops):
            pname, pos = _wstring(vmad, pos)
            found = _read_prop(vmad, pos + 2, vmad[pos])
            if found is None:
                return
            kind, value, pos = found
            if name.lower() == want_lower:
                yield pname, kind, value
        if name.lower() == want_lower:
            return


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('esm')
    ap.add_argument('script', help='Papyrus script name (case-insensitive)')
    ap.add_argument('--types', default='',
                    help='comma-separated signatures to limit the scan')
    ap.add_argument('--props', action='store_true',
                    help='also print the script\'s bound property values')
    args = ap.parse_args()

    want_l = args.script.lower()
    want = want_l.encode('ascii', 'replace')
    types = {t.strip().encode() for t in args.types.split(',') if t.strip()}

    hits = []
    with open(args.esm, 'rb') as f:
        buf = mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ)
        for sig, fid, _flags, data in _records(buf):
            if types and sig not in types:
                continue
            for ssig, sdata in _subrecords(data):
                if ssig != b'VMAD':
                    continue
                if want in sdata.lower():
                    hits.append((sig.decode('latin1'), fid, bytes(sdata)))
                break

    if not hits:
        print(f'{args.script}: NOT attached to any record')
        return 1
    for sig, fid, vmad in hits:
        print(f'{sig} {fid:08X}')
        if args.props:
            try:
                for pname, kind, val in _parse_props(vmad, want_l):
                    flag = ''
                    if kind == 'Object' and val == '00000000':
                        flag = '   <-- UNBOUND (None)'
                    print(f'    {pname:32} {kind:7} {val}{flag}')
            except (struct.error, IndexError) as exc:
                print(f'    <property parse failed: {exc}>')
    print(f'\n{len(hits)} record(s)')
    return 0


if __name__ == '__main__':
    sys.exit(main())
