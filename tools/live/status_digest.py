"""Everything a session did since the user's previous message, read from its transcript (compactions included).

    python -m tools.live.status_digest <transcript.jsonl>

A status report must cover all work since the user last wrote, but a compacted session only remembers its latest
summary. The transcript keeps every tool call, so this lists from it: the time span and compactions, converter
and runtime changes (what needs proof), other files changed, case runs with their results, builds and installs,
proof tasks, and the session's own messages. `.claude/hooks/status_request.py` prints it when the user asks
for status.

See: docs/plans/e2e_blast_radius_and_proof.md#9-status-reports-cover-everything-since-the-users-last-message
"""
import json
import os
import re
import sys

from tools.live.proof_store import REPO, is_source

#: Shell commands worth reporting, by kind.
COMMANDS = (('proof', re.compile(r'tools[./\\]live[./\\]proof\s+(?:start|run|shot|clip|sample|check|exempt)\b')),
            ('case run', re.compile(r'test_instance\b[^|;&]*\b(?:questtest|mwtest)\b|repeat_case\b')),
            ('build', re.compile(r'\bconvert\.py\s+-f|build\.bat\b|create_lod\.py\s|nif_batch\b')),
            ('install', re.compile(r'vortex_install\b')))
#: Result lines worth keeping from a command's output (whole lines).
RESULT = re.compile(r'^(?:ok  |FAIL|\d+ passed|PROOF|NO PROOF|recorded |Traceback|EXIT|.*\bERROR\b|- \w+: \[).*$',
                    re.M)
#: The user's prompts are strings; these are not typed by the user.
NOT_TYPED = ('<task-notification>', '<command-', '<local-command', '<system-reminder>', '[Request interrupted')
#: Most characters kept from one assistant message, and most messages kept.
SAID_CHARS, SAID_MAX = 400, 60


def read_entries(path: str):
    """Yields the transcript's entries; a line that is no JSON (zero bytes after a PC crash, a line cut short) is skipped."""
    with open(path, encoding='utf-8', errors='replace') as f:
        for line in f:
            try:
                yield json.loads(line)
            except ValueError:
                continue


def entries(path: str) -> list:
    """Every entry of the transcript, oldest first."""
    return list(read_entries(path))


def typed_text(entry: dict) -> str:
    """The text of a message the user typed, or '' for every other entry (tool results, notifications, skill
    loads, compaction summaries)."""
    content = entry.get('message', {}).get('content')
    if entry.get('type') != 'user' or entry.get('isMeta') or entry.get('isCompactSummary'):
        return ''
    if isinstance(content, list):
        if any(isinstance(b, dict) and b.get('type') == 'tool_result' for b in content):
            return ''
        content = '\n'.join(b.get('text', '') for b in content if isinstance(b, dict) and b.get('type') == 'text')
    return content if isinstance(content, str) and not content.lstrip().startswith(NOT_TYPED) else ''


def since_previous_prompt(log: list, asking: str = '') -> tuple:
    """(the user's message before the status request, the entries after it up to the request). The request is
    the log's last typed message, unless `asking` (the request's text, from a hook that runs before the
    transcript has it) differs from that message: then everything after the last typed message counts."""
    typed = [i for i, e in enumerate(log) if typed_text(e).strip()]
    if typed and asking and typed_text(log[typed[-1]]).strip() != asking.strip():
        return log[typed[-1]], log[typed[-1] + 1:]
    if len(typed) < 2:
        return (log[typed[0]] if typed else {}), log[(typed[0] + 1) if typed else 0:]
    return log[typed[-2]], log[typed[-2] + 1:typed[-1]]


def tool_calls(window: list) -> list:
    """(timestamp, tool name, input, output text) of every tool call in `window`."""
    outputs, calls = {}, []
    for entry in window:
        for block in entry.get('message', {}).get('content') or []:
            if not isinstance(block, dict):
                continue
            if block.get('type') == 'tool_use':
                calls.append((entry.get('timestamp', ''), block.get('name'), block.get('input', {}), block['id']))
            elif block.get('type') == 'tool_result':
                content = block.get('content')
                outputs[block.get('tool_use_id')] = '\n'.join(
                    part.get('text', '') for part in content if isinstance(part, dict)) if isinstance(
                    content, list) else str(content or '')
    return [(at, name, args, outputs.get(use, '')) for at, name, args, use in calls]


def rel(path: str) -> str:
    """`path` relative to the repository, forward slashes."""
    return os.path.relpath(path, REPO).replace(os.sep, '/') if os.path.isabs(path) else path.replace(os.sep, '/')


def changes(calls: list) -> tuple:
    """(converter/runtime files, other files) the window edited."""
    edited = []
    for _at, name, args, _out in calls:
        path = args.get('file_path') if name in ('Edit', 'Write', 'MultiEdit', 'NotebookEdit') else None
        if path and rel(path) not in edited:
            edited.append(rel(path))
    return [p for p in edited if is_source(p)], [p for p in edited if not is_source(p)]


def command_lines(calls: list) -> list:
    """One block per reported shell command: its kind, time, command and result lines."""
    lines = []
    for at, name, args, out in calls:
        command = args.get('command', '') if name in ('Bash', 'PowerShell') else ''
        run_part = command.split('<<')[0]
        kind = next((k for k, pattern in COMMANDS if run_part and pattern.search(run_part)), None)
        if not kind:
            continue
        lines.append('- [%s] %s: %s' % (at[5:16].replace('T', ' '), kind, ' '.join(command.split())[:220]))
        lines += ['    %s' % r[:200] for r in RESULT.findall(out)[:12]]
    return lines


def said(window: list) -> list:
    """The session's own text messages in the window, shortened, newest last."""
    texts = []
    for entry in window:
        if entry.get('type') != 'assistant':
            continue
        for block in entry.get('message', {}).get('content') or []:
            if isinstance(block, dict) and block.get('type') == 'text' and block.get('text', '').strip():
                texts.append('- [%s] %s' % (entry.get('timestamp', '')[5:16].replace('T', ' '),
                                            ' '.join(block['text'].split())[:SAID_CHARS]))
    return texts[-SAID_MAX:]


def digest(path: str, asking: str = '') -> list:
    """The digest lines for transcript `path` (`asking`: the status request's text, see since_previous_prompt)."""
    log = entries(path)
    previous, window = since_previous_prompt(log, asking)
    calls = tool_calls(window)
    source, other = changes(calls)
    compactions = sum(1 for e in window if e.get('subtype') == 'compact_boundary')
    lines = ['STATUS DIGEST (from the transcript; covers every compaction):',
             'since the user\'s previous message at %s: "%s"' % (
                 previous.get('timestamp', '?')[:16], ' '.join(typed_text(previous).split())[:300]),
             '%d compaction(s), %d tool call(s) since then.' % (compactions, len(calls)),
             'CONVERTER/RUNTIME FILES CHANGED: %s' % (', '.join(source) or 'none'),
             'other files changed: %s' % (', '.join(other) or 'none'), 'COMMANDS AND RESULTS:']
    return lines + (command_lines(calls) or ['- none']) + ['YOUR OWN MESSAGES SINCE THEN:'] + (said(window) or
                                                                                              ['- none'])


def main() -> int:
    """Command-line entry point."""
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    sys.stdout.buffer.write(('\n'.join(digest(sys.argv[1])) + '\n').encode('utf-8'))
    return 0


if __name__ == '__main__':
    sys.exit(main())
