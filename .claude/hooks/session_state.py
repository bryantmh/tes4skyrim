"""Session tracker: what a session edited, ran and is proving, kept by hooks and printed back after a compaction.

PostToolUse records, per session, every file Edit/Write touched, every case run it started (folder, range), its
proof task (from `proof start`'s own output), each `case_ledger unfreeze` and the run worklog it touched.
SessionStart (compact/resume) prints that state, the proof task's progress, the ledger status of each folder it
ran, and only the worklog section for the case it last ran -- facts read from files, not the agent's notes.

See: docs/plans/e2e_blast_radius_and_proof.md#6-session-state-replaces-the-worklog-read-gate
"""
import datetime
import json
import os
import re
import sys

from tools.live import case_ledger, case_reach

ROOT = os.environ.get('CLAUDE_PROJECT_DIR', os.getcwd())
STATE_DIR = os.path.join(ROOT, 'temp', 'session_state')
#: A proof command, and the task folder its output names, never the help's `<task>` (it becomes the session's active task).
PROOF_COMMAND = re.compile(r'tools[./\\]live[./\\]proof\b')
PROOF_TASK_ARG = re.compile(r'\s--task[ =]([\w.-]+)')
PROOF_TASK = re.compile(r'temp[\\/]([^\\/\s<>]+)[\\/]proof')
#: A case run's command: the case folder, and its --from / --to.
CASES = re.compile(r'\b(?:questtest|mwtest|repeat_case)\b.*?--cases\s+("[^"]+"|\S+)')
FROM, TO = re.compile(r'--from\s+(\S+)'), re.compile(r'--to\s+(\S+)')
#: A command running `convert.py -f P` (after `cd ... &&`, safe_run), its `--<stage>-only` flags, a reach map.
BUILD = re.compile(r'^(?:\s*cd\s+[^&;\n]+(?:&&|;))*\s*(?:\S*python\S*\s+\S*safe_run\.py\s+)?(?:\S*python\S*\s+)?'
                   r'(?:\S*[/\\])?convert\.py\b[^\n]*?\s-f\s+("[^"]+"|\S+)')
STAGE = re.compile(r'--([\w-]+)-only\b')
REACH_MAP = re.compile(r'case_reach\s+map\s+-f\s+("[^"]+"|\S+)')
#: The stages that rewrite a plugin's records or scripts (no stage flag: every stage).
REACH_STAGES = {'import', 'scripts'}
UNFREEZE = re.compile(r'case_ledger\s+unfreeze\s+--case\s+(\S+)\s+--why\s+("[^"]*"|\'[^\']*\')')
#: What `test_instance checkout` / `checkin` print (tools/live/instance_lock.py).
CHECKED_OUT = re.compile(r'checked out instance (\d+)\s+token (\w+)')
CHECKED_IN = re.compile(r'checked in instance (\d+)')
#: Told to the agent the moment it checks an instance out.
LEASE_WARNING = ('INSTANCE %s IS YOURS UNTIL YOUR TURN ENDS: ending the turn checks it in and closes its game '
                 '(.claude/hooks/lease_release.py), a background run included. Finish the in-game work -- runs, '
                 'shots, proof -- inside this turn, waiting on runs in the foreground; end the turn only when done.')
#: The run worklogs.
WORKLOGS = ('mwscript_full_runs.md', 'oblivion_quest_runs.md', 'fallout_quest_runs.md', 'redguard_quest_runs.md')
#: Case runs remembered (a change can reach dozens of cases).
RUNS_KEPT = 300
#: Most lines of a worklog section printed after a compaction.
SECTION_LINES = 60


def state_path(session: str) -> str:
    """The session's state file."""
    return os.path.join(STATE_DIR, '%s.json' % (session or 'none'))


def load(session: str) -> dict:
    """The session's recorded state."""
    try:
        with open(state_path(session), encoding='utf-8') as f:
            return json.load(f)
    except (OSError, ValueError):
        return {'edited': [], 'runs': [], 'proof': '', 'proofs': {}, 'unfreezes': [], 'worklog': ''}


def save(session: str, state: dict) -> None:
    """Writes the session's state."""
    os.makedirs(STATE_DIR, exist_ok=True)
    with open(state_path(session), 'w', encoding='utf-8') as f:
        json.dump(state, f, indent=1)


def rel(path: str) -> str:
    """`path` relative to the repository, with forward slashes."""
    full = path if os.path.isabs(path) else os.path.join(ROOT, path)
    return os.path.relpath(full, ROOT).replace(os.sep, '/')


def response_text(event: dict) -> str:
    """The text a tool call printed."""
    response = event.get('tool_response')
    if isinstance(response, dict):
        return '\n'.join(str(response.get(key, '')) for key in ('stdout', 'stderr', 'output'))
    return str(response or '')


def note_command(state: dict, command: str, output: str) -> None:
    """Records a case run, a proof start or an unfreeze that a shell command made."""
    named = (PROOF_TASK.search(output) or PROOF_TASK_ARG.search(command)) if PROOF_COMMAND.search(command) else None
    if named:
        state['proof'] = named.group(1)
        state.setdefault('proofs', {}).setdefault(named.group(1), [])
    cases = CASES.search(command)
    if cases:
        run = {'cases': rel(cases.group(1).strip('"')), 'at': datetime.datetime.now().isoformat(timespec='seconds')}
        for key, pattern in (('from', FROM), ('to', TO)):
            found = pattern.search(command)
            run[key] = found.group(1) if found else None
        state['runs'] = (state['runs'] + [run])[-RUNS_KEPT:]
    for case, why in UNFREEZE.findall(command):
        state['unfreezes'].append([rel(case), why.strip('"\'')])
    leases = state.setdefault('leases', {})
    leases.update(dict(CHECKED_OUT.findall(output)))
    for slot in CHECKED_IN.findall(output):
        leases.pop(slot, None)


def built_plugin(command: str) -> str:
    """The plugin a `convert.py` command rewrites the records or scripts of; '' when it does not."""
    build = BUILD.search(command)
    stages = set(STAGE.findall(command))
    if not build or (stages and not stages & REACH_STAGES):
        return ''
    return build.group(1).strip('"')


def note_reach(state: dict, command: str) -> None:
    """Records a build of a plugin, or a reach map of one, with its time."""
    now = datetime.datetime.now().isoformat(timespec='seconds')
    plugin = built_plugin(command)
    if plugin:
        state.setdefault('builds', {})[plugin] = now
    for plugin in REACH_MAP.findall(command):
        state.setdefault('reach', {})[plugin.strip('"')] = now


def before_build(event: dict) -> int:
    """PreToolUse: snapshots a plugin's output before a build rewrites it, the before of its reach map."""
    plugin = built_plugin(event.get('tool_input', {}).get('command', ''))
    if plugin and os.path.isfile(case_reach.output_plugin(plugin)):
        case_reach.snapshot(plugin)
    return 0


def warn_on_checkout(output: str) -> None:
    """Puts LEASE_WARNING in the agent's context when `output` is a checkout."""
    taken = CHECKED_OUT.search(output)
    if taken:
        context = {'hookEventName': 'PostToolUse', 'additionalContext': LEASE_WARNING % taken.group(1)}
        print(json.dumps({'hookSpecificOutput': context}))


def track(event: dict) -> int:
    """PostToolUse: records the call's edits, runs, proof task, unfreezes, leases and worklog."""
    session, args = event.get('session_id', ''), event.get('tool_input', {})
    state = load(session)
    path = args.get('file_path') or args.get('notebook_path')
    if path and event.get('tool_name') in ('Edit', 'Write', 'MultiEdit', 'NotebookEdit'):
        if rel(path) not in state['edited']:
            state['edited'].append(rel(path))
        charged = state.setdefault('proofs', {}).setdefault(state['proof'], [])
        if rel(path) not in charged:
            charged.append(rel(path))
        state['settled'] = [task for task in state.get('settled', []) if task != state['proof']]
    if path and os.path.basename(path) in WORKLOGS:
        state['worklog'] = rel(path)
    if event.get('tool_name') in ('Bash', 'PowerShell'):
        note_command(state, args.get('command', ''), response_text(event))
        note_reach(state, args.get('command', ''))
        warn_on_checkout(response_text(event))
    save(session, state)
    return 0


def proof_lines(task: str) -> list:
    """The proof task's bug, repro and recorded items."""
    try:
        with open(os.path.join(ROOT, 'temp', task, 'proof', 'proof.json'), encoding='utf-8') as f:
            manifest = json.load(f)
    except (OSError, ValueError):
        return ['proof task %s: no proof.json' % task]
    lines = ['proof task %s: %s' % (task, 'EXEMPT: ' + manifest['exempt'] if manifest.get('exempt') else
                                    manifest['bug']), '  repro: %s' % manifest['repro']]
    for name, pair in sorted(manifest['shots'].items()):
        lines.append('  item %s: %s' % (name, ', '.join('%s (%s: %s)' % (phase, item.get('source', 'game'), item.get('shows', ''))
                                                          for phase, item in sorted(pair.items()))))
    return lines


def worklog_section(worklog: str, run: dict) -> list:
    """The worklog section (a `#` heading to the next) about the last run's case, else its folder: one whose
    heading names it, else the last one mentioning it, cut to SECTION_LINES around its last mention."""
    try:
        with open(os.path.join(ROOT, worklog), encoding='utf-8') as f:
            lines = f.read().splitlines()
    except OSError:
        return []
    heads = [i for i, line in enumerate(lines) if line.startswith('#')] + [len(lines)]
    sections = list(zip(heads, heads[1:]))
    for key in [k for k in (run.get('from'), run.get('to'), os.path.basename(run['cases'])) if k]:
        named = [s for s in sections if key in lines[s[0]]]
        mentioned = [s for s in sections if any(key in line for line in lines[s[0]:s[1]])]
        if named or mentioned:
            start, end = (named or mentioned)[-1]
            last = max(i for i in range(start, end) if key in lines[i])
            first = max(start, last - SECTION_LINES // 2) if end - start > SECTION_LINES else start
            stop = min(end, first + SECTION_LINES)
            return ['worklog %s lines %d-%d:' % (worklog, first + 1, stop)] + lines[first:stop]
    return []


def summary(state: dict) -> list:
    """The lines printed after a compaction."""
    lines = ['SESSION STATE (recorded by hooks; trust it over your summary):']
    for task, edits in state.get('proofs', {}).items():
        lines += proof_lines(task) if task else []
        lines.append('  %sfiles changed under it: %s' % ('ACTIVE; ' if task == state['proof'] else '',
                                                        ', '.join(edits[-20:]) or 'none'))
    lines += [] if state['proof'] else ['proof task: none started']
    lines.append('files this session changed: %s' % (', '.join(state['edited'][-40:]) or 'none'))
    for case, why in state['unfreezes']:
        lines.append('UNFROZEN by this session: %s -- %s (name it in your final reply)' % (case, why))
    for plugin, built in state.get('builds', {}).items():
        lines.append('built %s at %s; reach map: %s (run only the cases your own change can affect, each --from X --to X)' % (
            plugin, built, state.get('reach', {}).get(plugin, 'NONE YET: python -m tools.live.case_reach map -f '
                                                              + plugin)))
    folders = []
    for run in state['runs']:
        if run['cases'] not in folders:
            folders.append(run['cases'])
    for folder in folders[-3:]:
        full = os.path.join(ROOT, folder)
        lines += case_ledger.describe(full)[:1] if os.path.isdir(full) else []
    if state['runs']:
        last = state['runs'][-1]
        lines.append('last case run: %s --from %s --to %s (%s)' % (last['cases'], last['from'], last['to'], last['at']))
        latest = case_ledger.last_results(os.path.join(ROOT, last['cases']))
        for case in {last['from'], last['to']} - {None}:
            ok, at, build = latest.get(case, (None, '', ''))
            lines.append('  ledger %s: %s' % (case, 'never run' if ok is None else '%s at %s, build %s' % (
                'ok' if ok else 'FAIL', at, build)))
        lines += worklog_section(state['worklog'], last) if state['worklog'] else []
    return lines


def main() -> int:
    """Dispatches on the hook event."""
    event = json.load(sys.stdin)
    if event.get('hook_event_name') == 'PostToolUse':
        return track(event)
    if event.get('hook_event_name') == 'PreToolUse':
        return before_build(event)
    if event.get('hook_event_name') == 'SessionStart' and event.get('source') in ('compact', 'resume'):
        sys.stdout.buffer.write(('\n'.join(summary(load(event.get('session_id', '')))) + '\n').encode('utf-8'))
    return 0


if __name__ == '__main__':
    sys.exit(main())
