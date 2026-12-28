#!/usr/bin/env python3
"""Run a command, then gate every first-party `.py` of the session's own it wrote.

    python tools/validate/safe_run.py <program> [args...]   # argv, verbatim
    python tools/validate/safe_run.py -c '<shell command>'  # pipes, builtins

Bash is denied at the permission layer because a command's effect cannot be
predicted before it runs, which is how a `python - <<'PY'` heredoc wrote files
the PreToolUse gate never saw.  This is the one allowed passthrough: it hashes
the tracked `.py` files, runs the command with the streams INHERITED so output
still arrives live, re-hashes, and gates the changed files the session names.
Unused imports and unwritten citations wait for the turn-end gate.

Exit code is the child's, unless a write left a violation -- then it is 2, so a
rule-breaking write can never be reported as success.

See: docs/reference/script_convert_architecture.md#a-command-answers-only-for-its-own-files
"""

import hashlib
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(
    os.path.dirname(os.path.abspath(__file__)))))

from core import limit_blas_threads
from tools.validate import code_rules as CR
from tools.validate import session_writes

#: Exit code the harness reads as "blocked"; the child's own code otherwise.
BLOCKED = 2

#: The shell's own code for "command not found".
NOT_FOUND = 127

#: The Claude session running the command; empty in a person's own terminal.
SESSION = os.environ.get('CLAUDE_CODE_SESSION_ID', '')

#: The folder of the `sitecustomize` a launched Python loads.
POOL_SITE = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'pool_site')

#: The caller's own shell, so a `-c` string runs in the dialect it was written in.
SHELL = os.environ.get('SHELL') or os.environ.get('COMSPEC') or ''


def spawn_args(argv: list):
    """`(args, shell)` for `subprocess.run`, or None for a malformed `-c`.

    Plain arguments run as-is with no inner shell: the caller's shell already
    removed the quoting, so a second shell would re-read `(`, `|` and `$`.
    See: docs/reference/script_convert_architecture.md#the-wrapper-never-re-quotes
    """
    if argv[0] != '-c':
        return argv, False
    if len(argv) != 2:
        return None
    if not SHELL or SHELL.lower().endswith('cmd.exe'):
        return argv[1], True
    return [SHELL, '-c', argv[1]], False


def digests() -> dict:
    """`{path: sha256}` for every first-party `.py` file in the repo."""
    out = {}
    for path in CR.repo_files():
        try:
            out[path] = hashlib.sha256(path.read_bytes()).hexdigest()
        except OSError:
            continue
    return out


def written(before: dict, after: dict) -> list:
    """Files whose contents changed, plus any the command created."""
    return sorted(p for p in after if before.get(p) != after[p])


def gate_paths(paths: list) -> int:
    """Print the gate report for each path; 1 when any of them broke a rule.

    In a session the paired rules wait for the turn-end gate, as for an Edit.
    """
    worst = 0
    for path in paths:
        worst = max(worst, CR.gate_diff(path, defer=bool(SESSION)))
    return worst


def own_writes(changed: list) -> list:
    """The session's own files of `changed`, recorded for the turn-end gate; names the others."""
    own, others = session_writes.split_own(SESSION, changed)
    if SESSION:
        session_writes.remember(SESSION, own)
    if others:
        print('\n  safe_run: not judged, changed while this ran and never named by this session: %s'
              % ', '.join(p.name for p in others), file=sys.stderr)
    return own


def contain_pools() -> None:
    """Make every Python the command starts load `POOL_SITE`, so its pool workers die with it.

    See: docs/commentary/performance.md#every-pool-is-contained
    """
    paths = [p for p in os.environ.get('PYTHONPATH', '').split(os.pathsep) if p and p != POOL_SITE]
    os.environ['PYTHONPATH'] = os.pathsep.join([*paths, POOL_SITE])


def run(spawn) -> int:
    """The child's exit code; NOT_FOUND, with a hint, for a missing program."""
    args, shell = spawn
    try:
        return subprocess.run(args, shell=shell).returncode
    except FileNotFoundError:
        print('safe_run: no program %r -- a shell builtin, pipe or chain '
              'needs -c "<command>"' % args[0], file=sys.stderr)
        return NOT_FOUND


def main(argv: list) -> int:
    """Run the command in `argv` and gate what it wrote."""
    spawn = spawn_args(argv) if argv else None
    if spawn is None:
        print(__doc__, file=sys.stderr)
        return BLOCKED
    if SESSION:
        session_writes.note_names(SESSION, ' '.join(argv))
    before = digests()
    limit_blas_threads()
    contain_pools()
    code = run(spawn)
    changed = own_writes(written(before, digests()))
    if not changed:
        return code
    print('\n  safe_run: %d file(s) written -- gating them'
          % len(changed), file=sys.stderr)
    if not gate_paths(changed):
        return code
    print('\nTHE COMMAND WROTE CODE THAT BREAKS THE RULES. Fix the violations '
          'above; the write has already landed, so the file is dirty until '
          'you do.', file=sys.stderr)
    return BLOCKED


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
