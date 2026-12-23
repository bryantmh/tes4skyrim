#!/usr/bin/env python3
"""Proof gate: the bug is captured before conversion code changes, and a turn shows its proof or says why not.

PreToolUse (Edit/Write/MultiEdit): an edit to converter or runtime source (SOURCE) is refused until the session's
proof task (session_state.py) has a `before` item or an exemption.

Stop blocks when, in the current turn (everything since the user's last prompt):
- `proof check` printed a `compare_*` link that no assistant text of the turn repeats, or whose file is gone;
- assistant text links an image file that does not exist;
- the session changed SOURCE and the reply neither links its proof task's compare sheets, nor says
  `PROOF PENDING: <task>`, nor quotes `NO PROOF: <why>` of an exempt task;
- the reply leaves out a case file the session unfroze.

See: docs/plans/e2e_blast_radius_and_proof.md#5-provenance-and-the-gates
"""
import json
import os
import re
import sys

import session_state
from tools.live import case_reach
from tools.live.proof_store import is_source

#: The repository root; image links in replies are workspace-relative to it.
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
#: A markdown link to an image file: group 1 is the target path.
IMAGE_LINK = re.compile(r'\]\(([^)\s]+\.(?:png|jpe?g|gif|bmp|webp))(?:#[^)]*)?\)', re.IGNORECASE)
#: A comparison link as `proof check` prints it.
COMPARE_LINK = re.compile(r'\]\((temp/[^)\s]+/proof/compare_[^)\s]+\.(?:png|gif))\)')
def manifest(task: str) -> dict:
    """The proof task's manifest, or {}."""
    try:
        with open(os.path.join(ROOT, 'temp', task, 'proof', 'proof.json'), encoding='utf-8') as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def captured_before(task: str) -> bool:
    """Whether the task is exempt or has at least one `before` item."""
    found = manifest(task) if task else {}
    return bool(found.get('exempt')) or any('before' in pair for pair in found.get('shots', {}).values())


def edit_gate(event: dict) -> int:
    """PreToolUse: refuses a SOURCE edit before the session's bug is captured."""
    path = event.get('tool_input', {}).get('file_path') or ''
    if not path or not is_source(session_state.rel(path)):
        return 0
    task = session_state.load(event.get('session_id', '')).get('proof', '')
    if captured_before(task):
        return 0
    sys.stderr.write(
        'CAPTURE THE BUG FIRST: %s is converter/runtime source and this session has %s.\n'
        'Reproduce it in game and capture it before changing code (proof skill): `proof start --task T --bug ... '
        '--repro ...`, then `proof shot --look <ref>`, `proof clip`, `proof sample`, or a case `shot` step run with '
        '--proof. A change with no behavior to show (refactor, speed-up): `proof exempt --task T --why "..."`.\n'
        % (session_state.rel(path), 'no proof task' if not task else 'no before item in proof task ' + task))
    return 2


def entries(path: str) -> list:
    """The transcript's JSON lines, oldest first; [] when unreadable."""
    try:
        with open(path, encoding='utf-8') as f:
            return [json.loads(line) for line in f if line.strip()]
    except (OSError, ValueError):
        return []


def is_prompt(entry: dict) -> bool:
    """Whether a transcript entry is a prompt the user typed (not a tool result or meta line)."""
    if entry.get('type') != 'user' or entry.get('isMeta'):
        return False
    content = entry.get('message', {}).get('content')
    return isinstance(content, str) or (isinstance(content, list)
                                        and not any(b.get('type') == 'tool_result' for b in content))


def result_text(block: dict) -> str:
    """The text of one tool_result block."""
    content = block.get('content')
    if isinstance(content, list):
        return '\n'.join(part.get('text', '') for part in content if isinstance(part, dict))
    return content if isinstance(content, str) else ''


def current_turn(transcript: list) -> tuple:
    """(assistant text, tool output text) of the entries after the last user prompt."""
    start = max([i for i, e in enumerate(transcript) if is_prompt(e)], default=-1) + 1
    said, output = [], []
    for entry in transcript[start:]:
        content = entry.get('message', {}).get('content')
        if not isinstance(content, list):
            continue
        for block in content:
            if entry.get('type') == 'assistant' and block.get('type') == 'text':
                said.append(block.get('text', ''))
            elif entry.get('type') == 'user' and block.get('type') == 'tool_result':
                output.append(result_text(block))
    return '\n'.join(said), '\n'.join(output)


def link_problems(said: str, output: str) -> list:
    """Compare links `proof check` printed but the reply leaves out, and linked images that do not exist."""
    found = ['`proof check` made %s but your reply never links it' % link
             for link in sorted(set(COMPARE_LINK.findall(output))) if link not in said]
    for link in sorted(set(IMAGE_LINK.findall(said)) | set(COMPARE_LINK.findall(output))):
        if not os.path.isfile(os.path.join(ROOT, link)):
            found.append('%s does not exist (deleted, or a wrong path)' % link)
    return found


def session_problems(state: dict, said: str) -> list:
    """What the reply owes for the session's SOURCE changes and unfreezes."""
    found = ['you unfroze %s (%s) but your reply never names it' % (case, why)
             for case, why in state.get('unfreezes', []) if os.path.basename(case) not in said]
    for task, edits in state.get('proofs', {}).items():
        changed = [p for p in edits if is_source(p)]
        if changed and not task_shown(task, said):
            exempt = manifest(task).get('exempt') if task else ''
            found.append('changes under proof task %s (%s): link its compare sheets after `proof check` passes, or '
                         'say "PROOF PENDING: %s -- <next step>"%s' % (
                             task or '(none)', ', '.join(changed[:5]), task or '<task>',
                             ', or quote "NO PROOF: %s"' % exempt if exempt else ''))
    return found


def reach_problems(state: dict, said: str) -> list:
    """What the reply owes for each plugin built: that its change can reach no case, or a reach map after the build, a run
    of the cases its own change can affect, and why the others are unrelated."""
    found = []
    for plugin, built in state.get('builds', {}).items():
        mapped = state.get('reach', {}).get(plugin, '')
        if 'REACH PENDING: %s' % plugin in said or re.search(r'UNRELATED CASES: %s -- \w' % re.escape(plugin), said):
            continue
        if mapped < built:
            found.append('you built %s: if your change cannot affect any quest case, say "UNRELATED CASES: %s -- <why>"; '
                         'else run `python -m tools.live.case_reach map -f %s` and the cases your change can affect, or '
                         'say "REACH PENDING: %s -- <next step>"' % (plugin, plugin, plugin, plugin))
            continue
        ran = {run['from'] for run in state.get('runs', []) if run['at'] >= mapped}
        owed = [item['case'] for item in reach_list(plugin) if item['case'] not in ran]
        if owed:
            found.append('%d cases on the %s map are not run since: %s. The map holds every session\'s changes: run only '
                         'those YOUR change can affect, and for the rest say "UNRELATED CASES: %s -- <why>"; for runs '
                         'still to come "REACH PENDING: %s -- <next step>"' % (
                             len(owed), plugin, ', '.join(owed[:10]), plugin, plugin))
    return found


def reach_list(plugin: str) -> list:
    """The cases `plugin`'s last reach map listed."""
    try:
        with open(case_reach.reach_path(plugin), encoding='utf-8') as f:
            return json.load(f)['cases']
    except (OSError, ValueError, KeyError):
        return []


def task_shown(task: str, said: str) -> bool:
    """Whether the reply links the task's compare sheets, marks it pending, or quotes its exemption."""
    exempt = manifest(task).get('exempt') if task else ''
    return bool(task) and (('temp/%s/proof/compare_' % task) in said or ('PROOF PENDING: %s' % task) in said
                           or bool(exempt and 'NO PROOF: %s' % exempt in said))


def stop_gate(payload: dict) -> int:
    """Stop: blocks a turn that hides or breaks its proof, or owes proof for its source changes."""
    said, output = current_turn(entries(payload.get('transcript_path', '')))
    said += '\n' + (payload.get('last_assistant_message') or '')
    state = session_state.load(payload.get('session_id', ''))
    found = link_problems(said, output) + session_problems(state, said) + reach_problems(state, said)
    if not found:
        return 0
    sys.stderr.write('This turn is not finished:\n  %s\nLink every image as a workspace-relative markdown link '
                     'in your reply (and send it with SendUserFile); regenerate any you deleted.\n' % '\n  '.join(found))
    return 2


def main() -> int:
    """Dispatches on the hook event."""
    try:
        payload = json.load(sys.stdin)
    except ValueError:
        return 0
    if payload.get('hook_event_name') == 'PreToolUse':
        return edit_gate(payload)
    return stop_gate(payload)


if __name__ == '__main__':
    sys.exit(main())
