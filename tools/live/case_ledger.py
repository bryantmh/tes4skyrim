"""The case ledger: every quest-case run's results, written by the runner, and which questlines are proven.

    python -m tools.live.case_ledger status [<case folder>...]
    python -m tools.live.case_ledger unfreeze --case <case file> --why "<how the case differs from the source game>"

`docs/audits/case_ledger/<folder>.jsonl` gets one line per run (`record`). A folder is proven when its two most
recent full runs (first case to last in one run, no failure) both passed; `.claude/hooks/case_gate.py` then
refuses edits to its case files unless one is unfrozen.

See: docs/plans/e2e_blast_radius_and_proof.md#1-the-case-ledger-the-runner-writes-it-never-the-agent
"""
import argparse
import datetime
import glob
import hashlib
import json
import os
import re
import sys

#: The repository root.
REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
#: Where each folder's ledger lives.
LEDGER_DIR = os.path.join(REPO, 'docs', 'audits', 'case_ledger')
#: The case file extensions the ledger knows.
CASE_EXTS = ('.tes4test', '.mwtest')
#: A case header line: group 1 is the case name.
CASE_LINE = re.compile(r'(?im)^\s*case\s+(.+?)\s*$')
#: Full clean runs in a row that make a folder proven.
PROVEN_RUNS = 2


def build_fingerprint(data_dir: str) -> str:
    """A hash of the size and mtime of `data_dir`'s plugins, archives and SKSE files; changes on rebuild."""
    entries = []
    for name in sorted(os.listdir(data_dir)):
        if name.lower().endswith(('.esm', '.esp', '.esl', '.bsa')):
            stat = os.stat(os.path.join(data_dir, name))
            entries.append('%s|%d|%d' % (name, stat.st_size, stat.st_mtime_ns))
    for root, _dirs, files in os.walk(os.path.join(data_dir, 'SKSE')):
        for name in sorted(files):
            stat = os.stat(os.path.join(root, name))
            entries.append('%s|%d|%d' % (os.path.relpath(os.path.join(root, name), data_dir), stat.st_size,
                                         stat.st_mtime_ns))
    return hashlib.sha1('\n'.join(entries).encode('utf-8')).hexdigest()


def case_texts(folder: str) -> list:
    """(case name, file name, the case's text) for every case of `folder`, in run order."""
    blocks = []
    for path in sorted(p for ext in CASE_EXTS for p in glob.glob(os.path.join(folder, '*' + ext))):
        with open(path, encoding='utf-8') as f:
            text = f.read()
        starts = list(CASE_LINE.finditer(text))
        for i, match in enumerate(starts):
            end = starts[i + 1].start() if i + 1 < len(starts) else len(text)
            blocks.append((match.group(1), os.path.basename(path), text[match.start():end]))
    return blocks


def case_tool(folder: str) -> str:
    """`mwtest` for a folder of .mwtest cases, else `questtest`."""
    return 'mwtest' if glob.glob(os.path.join(folder, '*.mwtest')) else 'questtest'


def case_blocks(folder: str) -> list:
    """(case name, file name, hash of the case's text) for every case of `folder`, in run order."""
    return [(name, file, hashlib.sha1(text.encode('utf-8')).hexdigest()[:12])
            for name, file, text in case_texts(folder)]


def ledger_path(folder: str) -> str:
    """The ledger file of case folder `folder`."""
    return os.path.join(LEDGER_DIR, os.path.basename(os.path.normpath(folder)) + '.jsonl')


def append(folder: str, entry: dict) -> None:
    """Appends one JSON line to `folder`'s ledger."""
    os.makedirs(LEDGER_DIR, exist_ok=True)
    entry = dict(entry, at=datetime.datetime.now().isoformat(timespec='seconds'))
    with open(ledger_path(folder), 'a', encoding='utf-8') as f:
        f.write(json.dumps(entry) + '\n')


def record(folder: str, lines: list, from_case: str, to_case: str, fingerprint: str) -> None:
    """Appends one run of case folder `folder` (its runner `lines`) to the folder's ledger; a lone case file or a
    scratch folder outside the repository's case trees is not a questline and is not recorded."""
    if os.path.normcase(os.path.abspath(folder)) not in {os.path.normcase(f) for f in case_folders()}:
        return
    blocks = case_blocks(folder)
    names = [name for name, _file, _hash in blocks]
    hashes = {name: digest for name, _file, digest in blocks}
    results = [[line['case'], bool(line['ok']), hashes.get(line['case'], '')] for line in lines if 'ok' in line]
    done = next((line for line in lines if line.get('done')), None)
    append(folder, {'run': True, 'from': from_case or (names[0] if names else None), 'to': to_case,
                    'finished': bool(done), 'cases': results, 'build': fingerprint})


def entries(folder: str) -> list:
    """Every ledger line of `folder`, oldest first."""
    try:
        with open(ledger_path(folder), encoding='utf-8') as f:
            return [json.loads(line) for line in f if line.strip()]
    except OSError:
        return []


def joins(attempt: dict, run: dict, names: list) -> bool:
    """Whether `run` resumes open pass `attempt` at the case after its last passed one."""
    last = attempt['last'] if attempt else None
    return last in names and names.index(last) + 1 < len(names) and run['from'] == names[names.index(last) + 1]


def extend(attempt: dict, run: dict, names: list) -> bool:
    """Adds `run` to `attempt`; True when that settles it (a failure or stop, or the folder's last case passed)."""
    attempt['runs'].append(run['at'])
    attempt['cases'] += len(run['cases'])
    if not run['finished'] or not all(ok for _case, ok, _hash in run['cases']):
        attempt['status'] = 'failed'
        return True
    attempt['last'] = run['cases'][-1][0]
    if attempt['last'] == names[-1]:
        attempt['status'] = 'clean'
        return True
    return False


def step(attempts: list, current, run: dict, names: list):
    """Applies one ledger line to the passes; the open pass afterwards (or None)."""
    if run.get('seeded'):
        attempts.append({'status': 'clean', 'runs': [run['at']], 'cases': 0, 'seeded': run['seeded']})
        return None
    if not (run.get('run') and run.get('cases') and names):
        return current
    if run['from'] == names[0]:
        current = {'status': 'open', 'runs': [], 'cases': 0, 'last': None}
    elif not joins(current, run, names):
        return current
    if extend(current, run, names):
        attempts.append(current)
        return None
    return current


def passes(folder: str) -> list:
    """Every attempt at the questline, oldest first: {'status': clean|failed|open, 'runs', 'cases', 'seeded'}.

    A pass starts with a run from the folder's first case; a later run from any session joins it when it starts
    at the case after the pass's last passed one. A failure, or a runner that stopped unfinished, fails it; a
    pass replaced by a new first-case run before it ends is dropped. Other runs belong to no pass.
    """
    names = [name for name, _file, _hash in case_blocks(folder)]
    attempts, current = [], None
    for run in entries(folder):
        current = step(attempts, current, run, names)
    return attempts + ([current] if current else [])


def proven(folder: str) -> list:
    """The latest two settled passes in a row that were both clean (proven stays proven), else []."""
    settled = [a for a in passes(folder) if a['status'] != 'open']
    pairs = [settled[i:i + PROVEN_RUNS] for i in range(len(settled) - PROVEN_RUNS + 1)]
    clean = [pair for pair in pairs if all(a['status'] == 'clean' for a in pair)]
    return clean[-1] if clean else []


def unfrozen(case_file: str) -> dict:
    """The open unfreeze of `case_file` (none once any later run recorded a case of that file), or {}."""
    folder, name = os.path.dirname(os.path.abspath(case_file)), os.path.basename(case_file)
    files = {case: file for case, file, _hash in case_blocks(folder)}
    found = {}
    for entry in entries(folder):
        if entry.get('unfreeze') == name:
            found = entry
        elif entry.get('run') and any(files.get(case) == name for case, _ok, _h in entry.get('cases', [])):
            found = {}
    return found


def last_results(folder: str) -> dict:
    """case name -> (ok, at, build) of its most recent ledger result."""
    latest = {}
    for entry in entries(folder):
        for case, ok, _hash in entry.get('cases', []):
            latest[case] = (ok, entry['at'], entry.get('build', '')[:8])
    return latest


def pass_text(attempt: dict) -> str:
    """One pass in a line: its worklog citation, or its cases, runs and dates."""
    if attempt.get('seeded'):
        return attempt['seeded']
    runs = attempt['runs']
    return '%d case(s) in %d run(s), %s .. %s' % (attempt['cases'], len(runs), runs[0], runs[-1])


def describe(folder: str) -> list:
    """Lines saying whether `folder` is proven, its recent full runs, and every case's last result."""
    pair = proven(folder)
    lines = ['%s: %s' % (os.path.basename(os.path.normpath(folder)),
                         'PROVEN (%s)' % ', '.join(pass_text(a) for a in pair) if pair else 'not proven')]
    for attempt in passes(folder)[-3:]:
        lines.append('  pass %s: %s' % (attempt['status'].upper(), pass_text(attempt)))
    latest = last_results(folder)
    for name, _file, _hash in case_blocks(folder):
        ok, at, build = latest.get(name, (None, '', ''))
        lines.append('  %-4s %s%s' % ('ok' if ok else ('FAIL' if ok is False else '--'), name,
                                      ' (%s, build %s)' % (at, build) if at else ''))
    return lines


def case_folders() -> list:
    """Every quest case folder of every game."""
    found = {os.path.dirname(p) for ext in CASE_EXTS
             for p in glob.glob(os.path.join(REPO, 'tes_runtime', '*', 'testdata', '**', '*' + ext), recursive=True)}
    return sorted(found)


def folder_named(name: str) -> str:
    """The case folder `name` gives, by path or by its bare name; exits when there is none."""
    if os.path.isdir(name):
        return name
    found = next((f for f in case_folders() if os.path.basename(f) == name), None)
    return found or sys.exit('no case folder %r' % name)


def main() -> int:
    """Command-line entry point."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest='cmd', required=True)
    sub.add_parser('status', help='proven or not, and each case\'s last result').add_argument('folders', nargs='*')
    u = sub.add_parser('unfreeze', help='open one case file of a proven folder for edits until its next run')
    u.add_argument('--case', required=True)
    u.add_argument('--why', required=True, help='how the case differs from what a player does in the source game')
    s = sub.add_parser('seed', help='record a clean full run from before the ledger, citing where it is logged')
    s.add_argument('folder')
    s.add_argument('--cite', required=True, help='the worklog line that records the run')
    args = parser.parse_args()
    if args.cmd == 'seed':
        append(args.folder, {'run': True, 'full': True, 'clean': True, 'finished': True, 'cases': [],
                             'seeded': args.cite})
        print('\n'.join(describe(args.folder)[:1]))
        return 0
    if args.cmd == 'unfreeze':
        append(os.path.dirname(os.path.abspath(args.case)), {'unfreeze': os.path.basename(args.case),
                                                             'why': args.why})
        print('unfrozen until its next run: %s\nYour final reply must name it and this reason.' % args.case)
        return 0
    for name in args.folders:
        print('\n'.join(describe(folder_named(name))))
    for folder in [] if args.folders else case_folders():
        print(describe(folder)[0])
    return 0


if __name__ == '__main__':
    sys.exit(main())
