"""PreToolUse: refuses an edit to an existing case file of a proven questline, unless that file is unfrozen.

A questline is proven once two passes in a row were clean (tools/live/case_ledger.py). Edits through
Edit/Write/MultiEdit are checked by path; a shell command that names a case file and writes files is checked too.
An edit that only adds check or capture steps (CHECK_STEPS) or comments passes.

See: docs/plans/e2e_blast_radius_and_proof.md#2-proven-questlines-are-not-edited-lightly
"""
import difflib
import json
import os
import re
import sys

from tools.live import case_ledger

ROOT = os.environ.get('CLAUDE_PROJECT_DIR', os.getcwd())
#: A case file path inside a shell command.
CASE_PATH = re.compile(r'[\w./\\:-]+\.(?:tes4test|mwtest)\b')
#: Steps that only check or capture: a proven case may gain these (it gets stricter, never looser).
CHECK_STEPS = frozenset(('expect', 'unsaid', 'unlisted', 'said', 'shot', 'clip'))
#: Shell text that writes files.
WRITES = re.compile(r"sed\s+-i|>\s*[\w\"']|Set-Content|Out-File|Add-Content|write_text|open\([^)]*['\"][wa]|"
                    r"\bmv\b|\bcp\b|Move-Item|Copy-Item")


def targets(event: dict) -> list:
    """The existing case files the tool call may change."""
    args = event.get('tool_input', {})
    if event.get('tool_name') in ('Bash', 'PowerShell'):
        command = args.get('command', '')
        paths = CASE_PATH.findall(command) if WRITES.search(command) else []
    else:
        paths = [args.get('file_path') or args.get('notebook_path') or '']
    found = []
    for path in paths:
        full = path if os.path.isabs(path) else os.path.join(ROOT, path)
        if full.endswith(case_ledger.CASE_EXTS) and os.path.isfile(full):
            found.append(full)
    return found


def only_adds_checks(event: dict, path: str) -> bool:
    """Whether an Edit/Write changes nothing but comments and added check or capture steps (CHECK_STEPS)."""
    args = event.get('tool_input', {})
    if event.get('tool_name') == 'Write':
        with open(path, encoding='utf-8', errors='replace') as f:
            old, new = f.read(), args.get('content', '')
    elif event.get('tool_name') == 'Edit':
        old, new = args.get('old_string', ''), args.get('new_string', '')
    else:
        return False
    for line in difflib.ndiff(old.splitlines(), new.splitlines()):
        text = line[2:].strip()
        if line[:2] not in ('+ ', '- ') or not text or text.startswith('#'):
            continue
        if line[0] == '-' or text.split()[0].lower() not in CHECK_STEPS:
            return False
    return True


def refusal(event: dict, path: str) -> str:
    """Why `path` may not be edited, or '' when it may."""
    folder = os.path.dirname(path)
    runs = case_ledger.proven(folder)
    if not runs or case_ledger.unfrozen(path) or only_adds_checks(event, path):
        return ''
    cited = '\n'.join('  - %s' % case_ledger.pass_text(attempt) for attempt in runs)
    return ('PROVEN QUESTLINE: %s passed start to end twice in a row:\n%s\nThe case is right; your change broke '
            'it. Diff your change and this build against the last green run and fix the conversion.\nOnly if the '
            'case does what no player of the source game would, or lacks a step a new check needs: python -m '
            'tools.live.case_ledger unfreeze --case %s --why "<what the case gets wrong or misses>" (your final reply '
            'must name it). Added checks alone (expect, unsaid, unlisted, said, shot, clip) and comments need none.\n'
            % (os.path.basename(folder), cited, os.path.relpath(path, ROOT).replace(os.sep, '/')))


def main() -> int:
    """Blocks (exit 2) an edit to a frozen case file."""
    event = json.load(sys.stdin)
    reasons = [r for r in (refusal(event, p) for p in targets(event)) if r]
    if reasons:
        sys.stderr.write('\n'.join(reasons))
        return 2
    return 0


if __name__ == '__main__':
    sys.exit(main())
