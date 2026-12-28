#!/usr/bin/env python3
"""What a converted Redguard scene's objects are and do: every scripted reference, or one script's code.

    python tools/redguard/scene_scripts.py CATACOMB [--match RUNE] [--near X Y RADIUS]
    python tools/redguard/scene_scripts.py CATACOMB --code CTDIAL01

The list gives the id a `.tes4test` case uses (00xxxxxx), the script, where it stands, its heading in degrees and
its entry block. `--code` prints the Papyrus without its dispatcher, each flag and item index with its name.

See: docs/commentary/tes4_export_redguard.md#papyrus
"""
import argparse
import math
import os
import re

RECORD = '---RECORD_BEGIN---'
SCRIPT = 'Papyrus.Script'
#: Engine calls whose first argument is a flag's (or an item's) index in RGFlags / RGItems.
FLAG_CALL = re.compile(r'\b(Flag|SetFlag|ModFlag)\((\d+)')
ITEM_CALL = re.compile(r'\b(S_HaveItem|S_GiveItem|S_DropItem|S_SelectItem|S_ActiveItem|S_HandItem|S_AddItem|S_ShowItem)\((\d+)')


def records(path: str) -> list:
    """Each record of an export file as a dict of its first value per key."""
    with open(path, encoding='utf-8', errors='replace') as f:
        text = f.read()
    out = []
    for block in text.split(RECORD)[1:]:
        fields = {}
        for line in block.splitlines():
            key, found, value = line.partition('=')
            if found:
                fields.setdefault(key, value)
        out.append(fields)
    return out


def properties(ref: dict) -> dict:
    """The script properties of `ref`: name to value."""
    return {value: ref.get(key.replace('.Name', '.Value'), '')
            for key, value in ref.items() if key.startswith('Papyrus.Prop[') and key.endswith('.Name')}


def scripted(export: str, scene: str) -> list:
    """Every reference whose script is one of `scene`'s, REFR and ACHR."""
    prefix = f'TMRg{scene}_'
    return [r for name in ('REFR.txt', 'ACHR.txt') for r in records(os.path.join(export, name))
            if r.get(SCRIPT, '').startswith(prefix)]


def show_refs(refs: list, match: str, near: list) -> None:
    """One line per reference whose script matches, nearest first when `near` is a point and radius."""
    def distance(ref: dict) -> float:
        return math.dist((float(ref['PosX']), float(ref['PosY'])), near[:2]) if near else 0.0

    chosen = [r for r in refs if re.search(match, r[SCRIPT], re.IGNORECASE) and (not near or distance(r) <= near[2])]
    for ref in sorted(chosen, key=lambda r: (distance(r), r[SCRIPT])):
        props = properties(ref)
        at = ' '.join(f'{float(ref[axis]):.0f}' for axis in ('PosX', 'PosY', 'PosZ'))
        heading = math.degrees(float(ref.get('RotZ', 0)))
        print(f"00{ref['FormID'][2:]}  {ref[SCRIPT][4:]:26} ({at}) heading {heading:.0f}"
              f"  entry {props.get('EntryPoint', '-')}")


def names(export: str, list_name: str) -> list:
    """The EditorIDs a form list holds, in order."""
    owner = next(r for r in records(os.path.join(export, 'FLST.txt')) if r.get('EditorID') == list_name)
    ids = {r['FormID']: r.get('EditorID', '') for name in sorted(os.listdir(export))
           if name[:4] in ('GLOB', 'MISC', 'KEYM', 'BOOK', 'ALCH', 'WEAP', 'INGR', 'CLOT') and name.endswith('.txt')
           for r in records(os.path.join(export, name))}
    return [ids.get(value, '?') for key, value in owner.items() if key.startswith('LNAM[')]


def show_code(export: str, scene: str, name: str) -> None:
    """The script's code after its dispatcher, with flag and item names."""
    with open(os.path.join(export, 'papyrus', f'TMRg{scene}_{name}.psc'), encoding='utf-8', errors='replace') as f:
        text = f.read()
    start, end = text.index('Function Dispatch'), text.index('EndFunction') + len('EndFunction')
    tables = {FLAG_CALL: names(export, 'RGFlags'), ITEM_CALL: names(export, 'RGItems')}
    text = text[:start] + text[end:]
    for call, table in tables.items():
        text = call.sub(lambda m, t=table: f'{m[1]}({m[2]}'
                        + (f'{{{t[int(m[2])]}}}' if int(m[2]) < len(t) else ''), text)
    print(re.sub(r'\n\n+', '\n', text))


def main() -> None:
    """Parse arguments and print."""
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('scene', help='the scene as scripts name it: CATACOMB, ISLAND, DRINT, CAVERNS...')
    ap.add_argument('--export', default='export/Redguard.esm')
    ap.add_argument('--match', default='', help='regex over the script name')
    ap.add_argument('--near', nargs=3, type=float, metavar=('X', 'Y', 'RADIUS'))
    ap.add_argument('--code', nargs='+', help='print these scripts instead')
    args = ap.parse_args()
    for name in args.code or []:
        print(f'==== {name}')
        show_code(args.export, args.scene, name)
    if not args.code:
        show_refs(scripted(args.export, args.scene), args.match, args.near)


if __name__ == '__main__':
    main()
