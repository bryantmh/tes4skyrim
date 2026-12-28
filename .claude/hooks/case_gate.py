"""PreToolUse: refuses an edit to an existing case file of a proven questline, unless that file is unfrozen.

A questline is proven once two passes in a row were clean (tools/live/case_ledger.py). Edits through
Edit/Write/MultiEdit are checked by path; a shell command is checked when a case file is what it writes, not when it
reads one, copies it elsewhere, or unfreezes it in the same command.
An edit that only adds check or capture steps (CHECK_STEPS) or comments passes.

See: docs/plans/e2e_blast_radius_and_proof.md#2-proven-questlines-are-not-edited-lightly
"""
import difflib
import json
import os
import re
import sys

import shell_route
from tools.live import case_ledger

ROOT = os.environ.get('CLAUDE_PROJECT_DIR', os.getcwd())
#: A case file path inside a shell command.
CASE_PATH = re.compile(r'[\w./\\:-]+\.(?:tes4test|mwtest)\b')
#: Steps that only check or capture: a proven case may gain these (it gets stricter, never looser).
CHECK_STEPS = frozenset(('expect', 'unsaid', 'unlisted', 'said', 'shot', 'clip'))
#: `NAME = <case path>` in Python or shell, the path bare, quoted or inside `Path(...)`; or `for NAME in ... <case path>`.
HOLDS = re.compile(r"\b(\w+)\s*=\s*(?:[\w.]*Path\()?\s*r?[\"']?(%s)|\bfor\s+(\w+)\s+in\b[^\n]*?(%s)"
                   % (CASE_PATH.pattern, CASE_PATH.pattern))
#: An unfreeze of a case, which a later step of the same command may then edit.
UNFREEZES = re.compile(r"case_ledger\s+unfreeze\b[^\n]*?--case\s+[\"']?(%s)" % CASE_PATH.pattern)
#: Commands whose last operand is written, and those that write (or delete) every file they name.
TO_LAST = frozenset(('cp', 'mv', 'copy-item', 'move-item'))
TO_ALL = frozenset(('tee', 'rm', 'remove-item', 'set-content', 'add-content', 'out-file', 'clear-content'))


def shell_writes(command: str, names: dict) -> set:
    """The words that the simple commands of `command` write to, `$NAME` replaced from `names`."""
    found = set()
    for words in shell_route.segments(shell_route.strip_heredocs(command)):
        words = [re.sub(r'\$\{?(\w+)\}?', lambda m: names.get(m.group(1), m.group(0)), w) for w in words]
        head = os.path.basename(words[0]).lower()
        found.update(after for word, after in zip(words, words[1:]) if word.startswith('>'))
        if '-c' in words[:-1]:
            found |= shell_writes(words[words.index('-c') + 1], names)
        start = next((i for i, w in enumerate(words) if w == 'sed'), None)
        if start is not None and any(w.startswith(('-i', '--in-place')) for w in words[start:]):
            found.update(words[start:])
        if head in TO_LAST:
            found.add(words[-1])
        if head in TO_ALL:
            found.update(words[1:])
    return found


def python_writes(command: str, path: str, names: dict) -> bool:
    """Whether Python text in `command` opens `path`, or a name that holds it, for writing."""
    held = [name for name, value in names.items() if value == path]
    ref = r"(?:r?[\"']%s[\"']%s)" % (re.escape(path), ''.join(r'|\b%s\b' % name for name in held))
    return bool(re.search(r"open\(\s*%s\s*,\s*(?:mode\s*=\s*)?[\"'][wax]|%s\s*\)?\.write_(?:text|bytes)\("
                          r"|(?:copy\w*|move|replace|rename)\([^\n]*,\s*%s\s*\)" % (ref, ref, ref), command))


def written_cases(command: str) -> list:
    """The case paths a shell command writes; every one it names when the command cannot be split."""
    command = command.replace("'\"'\"'", "'")
    paths = set(CASE_PATH.findall(command)) - set(UNFREEZES.findall(command))
    names = {a or c: b or d for a, b, c, d in HOLDS.findall(command)}
    try:
        targets_ = shell_writes(command, names)
    except ValueError:
        return sorted(paths)
    return sorted(p for p in paths if p in targets_ or python_writes(command, p, names))


def targets(event: dict) -> list:
    """The existing case files the tool call may change."""
    args = event.get('tool_input', {})
    if event.get('tool_name') in ('Bash', 'PowerShell'):
        paths = written_cases(args.get('command', ''))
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
