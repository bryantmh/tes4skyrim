"""Batches for writing a Morrowind-format plugin's quest marker targets, and the check on what is written.

`index` reads what the plugin's load chain places, once, into WORK/index.json. `batches` writes WORK/in/NNN.txt:
each quest's journal pages, who writes the next page from each (and the items and deaths that line needs), and the
only targets allowed. An answer file WORK/out/NNN.txt has one tab-separated line per page: number, targets
(separated by `;`, or NONE), confidence, reason. `check` reports every fault in answer files. `review` writes
WORK/review/NNN.txt, the medium and low answers under their quests, for a stronger model to correct in WORK/fix/;
`apply` puts the corrections into WORK/out/. `merge` writes the answers to the plugin's table in
tes5_import/generated/quest_targets/.

A target is an EditorID placed once, `EditorID@Cell` for one of several placements, or `cell:Name`, the way in.

Usage:
  python tools/generators/quest_target_kit.py index|batches|merge --plugin TR_Mainland.esm --work temp/tr_targets
  python tools/generators/quest_target_kit.py review|apply --work temp/tr_targets
  python tools/generators/quest_target_kit.py check --work temp/tr_targets 001 002 ...
See: docs/commentary/tes_runtime_quest_markers.md#authoring
"""

import argparse
import collections
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from core.plugin_masters import masters_from_export_header
from asset_convert.sources.source_registry import record_dir
from tes5_import.dialogue.morrowind_placements import export_records
from tes5_import.dialogue.quest_markers import TARGET_BASES
from tes5_import.dialogue.quest_morrowind import journal_quests, objective_line
from tools.dialog.journal_lines import holds, journal_gates, journal_writes, load_chain

#: The people among the types a target can be.
ACTORS = ('NPC_', 'CREA')
#: The most spots of one thing that are listed; more is no place to point at.
MAX_SPOTS = 4
#: The most cells one name in a text may stand for; more is a town.
MAX_CELLS = 8
#: Pages, and characters, that fill a batch.
BATCH_PAGES, BATCH_CHARS = 75, 60000
#: The things that identify a cell in a translation.
MAX_WITNESSES = 9
#: How much a review shows of a page that is not in doubt.
CUT = 170
NONE = 'NONE'
CONFIDENCE = ('high', 'medium', 'low')
_PLACED = re.compile(rb'FormID=(\w+)\r?\n(?:EditorID=[^\n]*\n)?RecordFlags=(\d+)\r?\n(?:EditorID=[^\n]*\n)?'
                     rb'NAME=(\w+)\r?\nParentCELL=(\w+)')
_LEADS = re.compile(rb'XTEL\.Door=(\w+)')
_WORD = re.compile(r"[^\W_]+(?:['\u2019-][^\W_]+)*")
_PAGE = re.compile(r'^\[(\d{4,5})\] ', re.M)


# ---------------------------------------------------------------------------
#  What the load chain places
# ---------------------------------------------------------------------------

class Export:
    """One plugin's export folder and the plugins its FormIDs' index bytes name."""

    def __init__(self, plugin: str):
        """Find the folder and its masters."""
        self.plugin, self.folder = plugin, Path(record_dir(ROOT / 'export', plugin))
        self.slots = masters_from_export_header(str(self.folder)) + [plugin]

    def key(self, form_id: str) -> str:
        """A FormID as `plugin|local id`, the same from every plugin of the chain."""
        slot = int(form_id[:2], 16)
        return f'{self.slots[min(slot, len(self.slots) - 1)].lower()}|{form_id[2:].upper()}'

    def bases(self) -> dict:
        """`{key: [type, EditorID, name]}` of the things a target can be."""
        keys = ('FormID', 'EditorID', 'FULL')
        return {self.key(r['FormID']): [sig, r['EditorID'], r.get('FULL', '')] for sig in TARGET_BASES
                for r in export_records(str(self.folder / f'{sig}.txt'), keys) if r.get('EditorID') and 'FormID' in r}

    def cells(self) -> dict:
        """`{key: [name, outdoors]}`."""
        keys = ('FormID', 'EditorID', 'FULL', 'ParentWRLD')
        return {self.key(r['FormID']): [r.get('FULL') or r.get('EditorID', ''), 'ParentWRLD' in r]
                for r in export_records(str(self.folder / 'CELL.txt'), keys) if 'FormID' in r}

    def placements(self):
        """`(reference key, base key, cell key, key of the door it leads to or '')` of every placed thing."""
        for name in ('ACHR.txt', 'ACRE.txt', 'REFR.txt'):
            path = self.folder / name
            if not path.is_file():
                continue
            data = path.read_bytes()
            leads = {data.rfind(b'Signature=', 0, m.start()): m[1].decode() for m in _LEADS.finditer(data)}
            for m in _PLACED.finditer(data):
                door = leads.get(data.rfind(b'Signature=', 0, m.start())) if leads else None
                yield (self.key(m[1].decode()), self.key(m[3].decode()), self.key(m[4].decode()),
                       self.key(door) if door else '')


def build_index(plugin: str) -> dict:
    """`{things: {EditorID: [type, name, [cell...]]}, cells: {name: outdoors}}` over the plugin's chain.

    A master's item is left out, since only its actors are sure to be persistent, and so is a master's actor that
    stands in several places. A cell counts when a door of
    this plugin leads into it.
    """
    chain = [Export(p) for p in Export(plugin).slots]
    bases, cells, rows = {}, {}, []
    for export in chain:
        bases.update(export.bases())
        cells.update(export.cells())
        own = export.plugin == plugin
        rows += [(ref, base, cell, door, own) for ref, base, cell, door in export.placements()
                 if base in bases and (own or bases[base][0] in ACTORS)]
        print(export.plugin, len(bases), 'bases', len(rows), 'placements', flush=True)
    stands = {ref: cell for ref, _b, cell, _d, own in rows if own}
    spots, ways = {}, {}
    for _ref, base, cell, door, own in rows:
        sig, edid, name = bases[base]
        where, _outdoors = cells.get(cell, ['', False])
        spots.setdefault(edid.lower().strip(), ([sig, name], [], []))[1 if own else 2].append(where)
        inside = cells.get(stands.get(door, ''), ['', True])
        if own and door and not inside[1] and inside[0] != where:
            ways[inside[0]] = False
    things = {edid: [*what, own or theirs] for edid, (what, own, theirs) in spots.items() if own or len(theirs) == 1}
    return {'things': things, 'cells': ways}


# ---------------------------------------------------------------------------
#  What a quest says and names
# ---------------------------------------------------------------------------

class Names:
    """Finds the placed things and the cells a text names."""

    def __init__(self, index: dict):
        """Index every name, a cell by its whole name and by each part of it."""
        self.things, self.by_name, self.by_cell = index['things'], collections.defaultdict(list), {}
        for edid, (_sig, name, spots) in self.things.items():
            if len(name) > 3 and len(spots) <= MAX_SPOTS:
                self.by_name[_words(name)].append(edid)
        parts = collections.defaultdict(set)
        for cell in index['cells']:
            for part in (cell, *re.split(r'[,:]', cell)):
                parts[_words(part)].add(cell)
        self.by_cell = {part: found for part, found in parts.items() if part and len(found) <= MAX_CELLS}

    def in_text(self, text: str) -> tuple:
        """(EditorIDs, cells) whose names stand in `text`."""
        words, things, cells = _words(text), set(), set()
        for size in range(1, 7):
            for at in range(len(words) - size + 1):
                run = words[at:at + size]
                things.update(self.by_name.get(run, ()) if len(self.by_name.get(run, ())) <= MAX_SPOTS else ())
                cells.update(self.by_cell.get(run, ()) if size > 1 or len(run[0]) > 4 else ())
        return things, cells


def _words(text: str) -> tuple:
    """A text's words, lower case."""
    return tuple(w.lower().replace('\u2019', "'") for w in _WORD.findall(text))


def _needs(rec: dict) -> list:
    """The items carried and the deaths an INFO's conditions ask for, `item:ID` and `dead:ID`."""
    out = []
    for i in range(int(rec.get('ConditionCount', '0') or 0)):
        kind = {'I': 'item', 'D': 'dead'}.get(rec.get(f'Condition[{i}].VarType'))
        above = int(rec.get(f'Condition[{i}].Comparison') or 0) in (0, 2, 3)
        if kind and above and float(rec.get(f'Condition[{i}].Value') or 0) >= (0 if kind == 'item' else 1):
            out.append(f'{kind}:{rec[f"Condition[{i}].Variable"].lower()}')
    return out


def _anyone(rec: dict) -> str:
    """Who may say a line that names no speaker."""
    kinds = [f'{key.lower()} {rec[key]}' for key in ('Class', 'Faction', 'Race', 'Cell') if rec.get(key)]
    return f'anyone ({", ".join(kinds)})' if kinds else 'anyone'


def dialogue_steps(infos: dict) -> dict:
    """`{journal: [(tests, pages written, speaker, who else may say it, topic, needs)]}` of every line that writes one."""
    out = collections.defaultdict(list)
    for rec in infos.values():
        if rec.get('InfoType') == 'Journal' or rec.get('Deleted') == '1':
            continue
        gates = journal_gates(rec)
        for journal, pages in journal_writes(rec.get('ResultScript', '')).items():
            out[journal].append((gates.get(journal, []), pages, rec.get('Actor', '').lower(), _anyone(rec),
                                 rec.get('Topic', ''), _needs(rec)))
    return out


def script_steps(chain: list) -> dict:
    """`{journal: [(pages written, [EditorID of each thing carrying the script])]}` of every object script."""
    carriers, out = collections.defaultdict(list), collections.defaultdict(list)
    for plugin in chain:
        for row in _rows(plugin, 'SCPT_objects.txt'):
            thing, _, script = row.rpartition('=')
            carriers[script.lower()].append(thing.lower())
    for plugin in chain:
        for row in _rows(plugin, 'SCPT_source.txt'):
            script, _, source = row.partition('=')
            for journal, pages in journal_writes(source).items():
                out[journal].append((pages, carriers.get(script.lower(), [])))
    return out


def _rows(plugin, table: str) -> list:
    """The lines of a plugin's staged table."""
    path = Path(plugin.side) / table
    return path.read_text(encoding='utf-8', errors='replace').splitlines() if path.is_file() else []


def next_steps(page: int, lines: list, scripts: list) -> list:
    """`(text, EditorIDs)` for each way the journal moves on from `page`, the nearest page first."""
    found = {}
    for tests, pages, actor, others, topic, needs in lines:
        ahead = [w for w in pages if w > page]
        if ahead and holds(tests, page):
            who = actor or others
            text = f'st{min(ahead)} by {who} ("{topic}")' + (f' needs {", ".join(sorted(needs))}' if needs else '')
            found.setdefault((min(ahead), who, tuple(sorted(needs))), (text, [actor] + [n.split(':')[1] for n in needs]))
    for pages, carriers in scripts:
        ahead = [w for w in pages if w > page]
        if ahead and carriers:
            found.setdefault((min(ahead), *carriers[:1], 'script'),
                             (f'st{min(ahead)} by the script on {", ".join(carriers[:3])}', carriers[:3]))
    return [found[key] for key in sorted(found, key=lambda k: (k[0], str(k)))][:6]


def quest_block(quest: dict, number, lines: list, scripts: list, names: Names, known) -> tuple:
    """(the quest's text, `{page number: [journal, index]}`, EditorIDs and cells it names); `number()` numbers a page.

    A page in `known` is a master's, answered in its own table, so it is only context.
    """
    body, ids, wanted, cells = [], {}, set(), set()
    for index in sorted(quest['stages']):
        text, finished = quest['stages'][index]
        flat = ' '.join(text.split())
        if finished or index == 0 or not flat or index in known:
            body.append(f'(context) st{index}{" END" if finished else ""}: {flat[:300]}')
            continue
        steps = next_steps(index, lines, scripts)
        page = number()
        ids[page] = [quest['id'], index]
        body.append(f'[{page}] st{index}: {flat[:700]}\n    shown as: {objective_line(text)}')
        body += [f'    next: {line}' for line, _ids in steps] or ['    next: nothing found']
        wanted.update(edid for _line, found in steps for edid in found)
        things, places = names.in_text(flat)
        wanted |= things
        cells |= places
    return '\n'.join([f'## {quest["name"] or quest["id"]} ({quest["id"]})', *body]), ids, wanted, cells


def allowed_targets(wanted: set, cells: set, names: Names) -> str:
    """The list that closes a quest: each target it may use, its name, type and cell."""
    listed = [f'  {edid}{"@" + spot if len(spots) > 1 else ""} | {name} | {sig} | in {spot or "the wilderness"}'
              for edid in sorted(wanted & names.things.keys()) for sig, name, spots in [names.things[edid]]
              if len(spots) <= MAX_SPOTS for spot in sorted(set(spots)) if spots.count(spot) == 1]
    listed += [f'  cell:{cell}' for cell in sorted(cells)]
    return '\n'.join(['TARGETS ALLOWED:', *(listed or ['  (none)'])])


# ---------------------------------------------------------------------------
#  Commands
# ---------------------------------------------------------------------------

def write_batches(plugin: str, work: Path) -> None:
    """WORK/in/NNN.txt for every quest page of the plugin's own, and WORK/pages.json naming each page."""
    names = Names(json.loads((work / 'index.json').read_text(encoding='utf-8')))
    chain = load_chain(ROOT / 'output', plugin)
    infos = {key: rec for p in chain for key, rec in p.infos.items()}
    lines, scripts = dialogue_steps(infos), script_steps(chain)
    pages, batch, batches = {}, [], []

    def number() -> str:
        """The next page's number."""
        number.last += 1
        return f'{number.last:04d}'
    number.last = -1
    size = count = 0
    known = {key: set(quest['stages']) for p in chain[:-1] for key, quest in journal_quests(p.side).items()}
    blocks = [(quest['name'] or key, *quest_block(quest, number, lines.get(key, []), scripts.get(key, []), names,
                                                  known.get(key, ())))
              for key, quest in sorted(journal_quests(chain[-1].side).items())]
    for title, body, ids, _wanted, _cells in blocks:
        if not ids:
            continue
        kin = [block for block in blocks if block[0] == title]
        text = f'{body}\n{allowed_targets(set().union(*(k[3] for k in kin)), set().union(*(k[4] for k in kin)), names)}'
        if batch and (count + len(ids) > BATCH_PAGES or size + len(text) > BATCH_CHARS):
            batches.append(batch)
            batch, size, count = [], 0, 0
        batch.append(text)
        size, count = size + len(text), count + len(ids)
        pages.update(ids)
    for i, texts in enumerate(batches + [batch]):
        (work / 'in').mkdir(parents=True, exist_ok=True)
        (work / 'in' / f'{i:03d}.txt').write_text('\n\n'.join(texts) + '\n', encoding='utf-8')
    (work / 'out').mkdir(exist_ok=True)
    (work / 'pages.json').write_text(json.dumps(pages), encoding='utf-8')
    print(len(pages), 'pages in', len(batches) + 1, 'batches')


def answers(path: Path) -> dict:
    """`{page number: (targets, confidence, reason)}` of an answer file; a malformed line keeps its text as reason."""
    out = {}
    for line in path.read_text(encoding='utf-8-sig').splitlines():
        cells = [c.strip() for c in line.split('\t')]
        if len(cells) == 4:
            out[cells[0].strip('[]')] = ([t.strip() for t in cells[1].split(';')], cells[2], cells[3])
        elif line.strip():
            out[f'?{line[:60]}'] = ([], '', 'not four tab-separated fields')
    return out


def check(work: Path, name: str) -> int:
    """Print each fault of WORK/out/`name`.txt; how many."""
    allowed = {}
    for block in (work / 'in' / f'{name}.txt').read_text(encoding='utf-8').split('\n\n'):
        body, _, listed = block.partition('TARGETS ALLOWED:\n')
        targets = {line.split(' | ')[0].strip() for line in listed.splitlines()} | {NONE}
        allowed.update({page: targets for page in _PAGE.findall(body)})
    path = work / 'out' / f'{name}.txt'
    given = answers(path) if path.is_file() else {}
    faults = [f'{page}: no line' for page in allowed if page not in given]
    faults += [f'{page}: no such page here ({given[page][2]})' for page in given if page not in allowed]
    for page, (targets, confidence, _reason) in given.items():
        bad = [t for t in targets if page in allowed and t not in allowed[page]]
        faults += [f"{page}: {t!r} is not in this quest's TARGETS ALLOWED" for t in bad]
        faults += [f'{page}: confidence {confidence!r}'] if page in allowed and confidence not in CONFIDENCE else []
    print('\n'.join([*faults, f'{name}: {len(allowed)} pages, {len(faults)} fault(s)']))
    return len(faults)


def _trimmed(block: str, doubt: list) -> str:
    """A quest with full text and scripts only for the pages in `doubt`; every other page cut to its first words."""
    body, mark, listed = block.partition('TARGETS ALLOWED:')
    rows, keep = [], True
    for line in body.splitlines():
        page = _PAGE.match(line)
        if page or line.startswith(('##', '(context)')):
            keep = line.startswith('##') or bool(page and page[1] in doubt)
            rows.append(line if keep or len(line) < CUT else line[:CUT] + '...')
        elif keep and not line.startswith('    shown as'):
            rows.append(line)
    return '\n'.join(rows + [mark + listed])


def write_review(work: Path) -> None:
    """WORK/review/NNN.txt: each quest with an answer that is not `high`, those answers listed under it."""
    blocks, count = [], 0
    for path in sorted((work / 'out').glob('*.txt')):
        given = answers(path)
        for block in (work / 'in' / path.name).read_text(encoding='utf-8').strip().split('\n\n'):
            doubt = [page for page in _PAGE.findall(block) if page in given and given[page][1] != 'high']
            rows = [f'  {page} | {";".join(given[page][0])} | {given[page][1]} | {given[page][2]}' for page in doubt]
            blocks += ['\n'.join([_trimmed(block, doubt), 'ANSWERS TO CHECK:', *rows])] if doubt else []
            count += len(doubt)
    batches, size = [[]], 0
    for block in blocks:
        if batches[-1] and size + len(block) > BATCH_CHARS:
            batches.append([])
            size = 0
        batches[-1].append(block)
        size += len(block)
    for folder in ('review', 'fix'):
        (work / folder).mkdir(exist_ok=True)
    for i, texts in enumerate(batches):
        (work / 'review' / f'{i:03d}.txt').write_text('\n\n'.join(texts) + '\n', encoding='utf-8')
    print(count, 'medium and low answers in', len(blocks), 'quests,', len(batches), 'review files')


def apply_fixes(work: Path) -> None:
    """Put every line of WORK/fix/ in place of the answer it corrects."""
    fixes = {page: row for path in sorted((work / 'fix').glob('*.txt')) for page, row in answers(path).items()}
    left = set(fixes)
    for path in sorted((work / 'out').glob('*.txt')):
        rows = answers(path)
        rows.update({page: fixes[page] for page in rows.keys() & fixes.keys()})
        left -= rows.keys()
        path.write_text(''.join(f'{page}\t{";".join(targets)}\t{confidence}\t{reason}\n'
                                for page, (targets, confidence, reason) in rows.items()), encoding='utf-8')
    print(len(fixes), 'corrections,', len(left), 'for no known page', sorted(left))


def cell_witnesses(targets: set, things: dict) -> dict:
    """`{cell: [EditorID]}` for each cell a target names: a few things that stand only there, whatever it is called."""
    named = {t[len('cell:'):] if t.startswith('cell:') else t.partition('@')[2] for t in targets} - {''}
    inside = collections.defaultdict(list)
    for edid, (_sig, _name, spots) in sorted(things.items()):
        if len(set(spots)) == 1:
            inside[spots[0]].append(edid)
    return {cell: inside[cell][:MAX_WITNESSES] for cell in sorted(named) if inside[cell]}


def merge(plugin: str, work: Path) -> None:
    """Write every answer with a target to the plugin's shipped table, with what stands in each cell they name."""
    pages = json.loads((work / 'pages.json').read_text(encoding='utf-8'))
    quests, tally = {}, collections.Counter()
    for path in sorted((work / 'out').glob('*.txt')):
        for page, (targets, confidence, _reason) in answers(path).items():
            journal, index = pages[page]
            tally[confidence, targets == [NONE]] += 1
            if targets != [NONE]:
                quests.setdefault(journal, {})[str(index)] = targets
    out = ROOT / 'tes5_import/generated/quest_targets' / f'{plugin}.json'
    rows = [f' {json.dumps(q)}: {json.dumps(quests[q], ensure_ascii=False)}' for q in sorted(quests, key=str.lower)]
    used = {t for pages in quests.values() for targets in pages.values() for t in targets}
    cells = cell_witnesses(used, json.loads((work / 'index.json').read_text(encoding='utf-8'))['things'])
    lines = [f' {json.dumps(c, ensure_ascii=False)}: {json.dumps(cells[c], ensure_ascii=False)}' for c in cells]
    out.write_text('{"quests": {\n' + ',\n'.join(rows) + '\n}, "cells": {\n' + ',\n'.join(lines) + '\n}}\n',
                   encoding='utf-8')
    print(sum(map(len, quests.values())), 'pages marked in', len(quests), 'quests ->', out)
    print('\n'.join(f'  {c}{" NONE" if none else ""}: {n}' for (c, none), n in sorted(tally.items())))


def main() -> int:
    """CLI entry point; 1 when a checked batch has faults."""
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('command', choices=('index', 'batches', 'check', 'review', 'apply', 'merge'))
    ap.add_argument('names', nargs='*', help='with check: the batches')
    ap.add_argument('--plugin', help='the converted plugin that owns the quests')
    ap.add_argument('--work', type=Path, required=True)
    args = ap.parse_args()
    if args.command == 'check':
        return int(sum(check(args.work, name) for name in args.names) > 0)
    if args.command in ('review', 'apply'):
        (write_review if args.command == 'review' else apply_fixes)(args.work)
    elif args.command == 'index':
        args.work.mkdir(parents=True, exist_ok=True)
        (args.work / 'index.json').write_text(json.dumps(build_index(args.plugin)), encoding='utf-8')
    else:
        (write_batches if args.command == 'batches' else merge)(args.plugin, args.work)
    return 0


if __name__ == '__main__':
    sys.exit(main())
