"""List what a Redguard quest marker can point at, or check a file of authored targets against it.

Reads the export's text only. One line per placed base, `EditorID | name | cells it stands in (count)`, grouped by
record type. A target is a base's EditorID, or `EditorID@CELL` when it stands in more than one cell; it must name
exactly one placed reference. A targets file has one tab-separated line per objective: quest, objective, targets
(comma-separated, or NONE), confidence, reason.

Usage:
  python tools/audit/redguard_places.py [--named] [--out FILE]
  python tools/audit/redguard_places.py --check TARGETS [--quests RGQuestA RGQuestB ...]
See: docs/commentary/tes4_export_redguard.md#log-quests
"""

import argparse
import collections
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from tes5_import.dialogue.morrowind_placements import export_records

#: The record types a marker is ever pointed at, in the order they are listed.
TYPES = ('NPC_', 'CREA', 'DOOR', 'CONT', 'ACTI', 'FURN', 'BOOK', 'KEYM', 'MISC', 'WEAP', 'ALCH', 'INGR', 'CLOT')
#: Bases of the export's own that no quest is ever about: water and random loot.
SCENERY = ('RGWater', 'RGLoot')
#: The answer for an objective that gets no marker.
NONE = 'NONE'


def places(export: Path) -> list:
    """`[(type, EditorID, name, Counter of cells)]` for every base that is placed, in `TYPES` order."""
    cells = {r['FormID']: r.get('EditorID') or r.get('FULL', '') for r in
             export_records(str(export / 'CELL.txt'), ('FormID', 'EditorID', 'FULL')) if 'FormID' in r}
    stands = collections.defaultdict(collections.Counter)
    for name in ('ACHR.txt', 'ACRE.txt', 'REFR.txt'):
        for ref in export_records(str(export / name), ('NAME', 'ParentCELL')):
            stands[ref.get('NAME')][cells.get(ref.get('ParentCELL')) or 'outdoors'] += 1
    return [(sig, r.get('EditorID', ''), r.get('FULL', ''), stands[r['FormID']]) for sig in TYPES
            for r in export_records(str(export / f'{sig}.txt'), ('FormID', 'EditorID', 'FULL'))
            if stands.get(r.get('FormID'))]


def listing(rows: list, named: bool) -> str:
    """The places as text; `named` leaves out scenery and the things without a name that are not actors."""
    lines, last = [], None
    for sig, edid, name, where in rows:
        if named and (edid.startswith(SCENERY) or not (name or sig in TYPES[:2])):
            continue
        if sig != last:
            lines.append(f'\n# {sig}')
            last = sig
        lines.append(f'{edid} | {name} | ' + ', '.join(f'{c} ({n})' for c, n in where.most_common()))
    return '\n'.join(lines).strip() + '\n'


def objectives(export: Path) -> list:
    """`[(quest EditorID, objective index)]` of every quest with authored objectives."""
    keys = ('EditorID', 'ObjectiveCount', 'Objective[')
    out = []
    for block in (export / 'QUST.txt').read_text(encoding='utf-8').split('---RECORD_BEGIN---'):
        rec = dict(ln.split('=', 1) for ln in block.splitlines() if ln.startswith(keys) and '=' in ln)
        out += [(rec['EditorID'], rec[f'Objective[{i}].Index']) for i in range(int(rec.get('ObjectiveCount', 0)))]
    return out


def target_fault(target: str, where: dict) -> str:
    """Why `target` names no single placed reference, '' when it does."""
    edid, _, cell = target.partition('@')
    if edid not in where:
        return f'{edid}: nothing placed has this EditorID'
    count = where[edid][cell] if cell else sum(where[edid].values())
    if count == 1:
        return ''
    spots = ', '.join(f'{edid}@{c}' for c, n in where[edid].items() if n == 1)
    return f'{target}: placed {count} times' + (f'; one of: {spots}' if spots else '; pick another thing')


def check(path: Path, export: Path, quests: list) -> int:
    """Print every fault in a targets file and its totals; how many faults."""
    where = {edid: cells for _s, edid, _n, cells in places(export)}
    wanted = [o for o in objectives(export) if not quests or o[0] in quests]
    faults, seen, marked = [], collections.Counter(), 0
    for number, line in enumerate(path.read_text(encoding='utf-8').splitlines(), 1):
        cells = line.split('\t')
        if len(cells) != 5:
            faults.append(f'line {number}: {len(cells)} tab-separated fields, not 5')
            continue
        seen[cells[0], cells[1]] += 1
        targets = [t.strip() for t in cells[2].split(',')]
        marked += targets != [NONE]
        faults += [f'line {number}: {f}' for f in (target_fault(t, where) for t in targets if t != NONE) if f]
    faults += [f'{q} objective {n}: {seen[q, n]} lines, not 1' for q, n in wanted if seen[q, n] != 1]
    faults += [f'{q} objective {n}: no such objective here' for q, n in seen if (q, n) not in wanted]
    print('\n'.join([*faults, f'{path.name}: {len(faults)} fault(s), {marked} of {len(wanted)} objective(s) marked']))
    return len(faults)


def main() -> int:
    """CLI entry point; 1 when a checked file has faults."""
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--export', type=Path, default=ROOT / 'export' / 'Redguard.esm')
    ap.add_argument('--named', action='store_true', help='leave out scenery and unnamed things')
    ap.add_argument('--out', type=Path, help='write the list here instead of the screen')
    ap.add_argument('--check', type=Path, help='a targets file to check')
    ap.add_argument('--quests', nargs='+', default=[], help='with --check: the quests the file must cover')
    args = ap.parse_args()
    if args.check:
        return int(check(args.check, args.export, args.quests) > 0)
    text = listing(places(args.export), args.named)
    if args.out:
        args.out.write_text(text, encoding='utf-8')
        print(f'{text.count(chr(10))} lines -> {args.out}')
    else:
        sys.stdout.buffer.write(text.encode('utf-8'))
    return 0


if __name__ == '__main__':
    sys.exit(main())
