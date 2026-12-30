"""Before/after proof of a fix: the bug, its reproduction, and game captures of both, checked side by side.

    proof start  --task T --bug "<what the player sees>" --repro "<exact steps>" [--where game|gui|render]
                 [--case X --cases <folder>]                 (the case that reproduces it, for `proof run`)
    proof start  --task T --from-failure X --cases <folder> --instance I     (a case that failed in a run)
    proof run    --task T --phase before|after --instance I --token K      (the case, capturing as it goes)
    proof shot   --task T --phase before --name N --instance I --token K --shows "<what this shows>"
                 [--burst 8 --every 0.25]                          (then `proof pick --index i`)
    proof clip   --task T --phase P --name N --instance I --token K --seconds 4 [--fps 10] --shows "..."
    proof sample --task T --phase P --name N --instance I --token K --ref <FormID|player> --read "GetPos z"
                 [--read ...] --seconds 10 [--every 0.5] --shows "..."        (a chart of game values)
    proof import --task T --phase P --name N --file <png or recording the harness wrote> [--at 14] --shows "..."
    proof add    --task T --phase P --name N --file <png> --kind gui|render|user --shows "..."  (not taken in game)
    proof exempt --task T --why "<why this change has no behavior to show>"
    proof check  --task T

Everything lands in `temp/<task>/proof/`. Every item records its source; `check` writes `compare_<name>`
(.png, or .gif for clips) and exits 1 unless every pair passes.

See: .claude/skills/proof/SKILL.md
"""
import argparse
import datetime
import json
import os
import re
import shutil
import subprocess
import sys

from PIL import Image

from core.subprocess_flags import POPEN_FLAGS
from tools.live import (attack_button, case_ledger, instance_lock, look, prior_work, proof_capture, proof_cases,
                        proof_check, proof_store, tes4_cases, test_instance)
from tools.live.game_bridge import Bridge

#: Where a task's bug can be seen: in game, in the converter's window, or in a render of the mesh.
WHERE = ('game',) + proof_check.NOT_GAME

#: How long `--press` holds its control down.
PRESS_SECONDS = 0.15


def connect(slot: int, token: str) -> Bridge:
    """The bridge of checked-out instance `slot`; exits when the lease is not `token`'s."""
    instance_lock.require(test_instance.FIRST_INSTANCE, slot, token)
    test_instance.use_instance(slot)
    return Bridge(pipe=test_instance.PIPE).connect()


def build_fingerprint(slot: int) -> str:
    """The build fingerprint of instance `slot`'s Data folder; changes on rebuild."""
    return case_ledger.build_fingerprint(os.path.join(test_instance.instance_folder(slot), 'Data'))


def subject(args) -> tuple:
    """(ref, view, dist) of `--look` (a FormID, `player`, or an EditorID in the instance's load order), or None."""
    if not args.look:
        return None
    if args.look.lower() == 'player':
        return 0x14, args.view, args.dist
    if re.fullmatch(r'[0-9A-Fa-f]{8}', args.look):
        return int(args.look, 16), args.view, args.dist
    return int(tes4_cases.build_names(test_instance.plugins_txt()).target(args.look), 16), args.view, args.dist


def begin(task: str, manifest: dict, force: bool) -> None:
    """Writes a new task's manifest (refusing to drop recorded items without `force`) and prints prior work."""
    if os.path.isfile(proof_store.manifest_path(task)) and proof_store.load(task)['shots'] and not force:
        sys.exit('proof for %r already has items; pass --force to start over' % task)
    manifest.update(started=datetime.datetime.now().isoformat(timespec='seconds'), shots={})
    proof_store.save(task, manifest)
    print('proof started in %s\nNext: capture the bug: `proof run` (its case), `proof shot`/`clip`/`sample` on a '
          'kept game.' % proof_store.proof_dir(task))
    print('\n'.join(prior_work.report(manifest['bug'] + ' ' + manifest['repro'])))


def start(args) -> int:
    """Creates the task's manifest: the bug and its reproduction, or a failed case's."""
    if args.from_failure:
        return start_from_failure(args)
    if not (args.bug and args.repro):
        sys.exit('start needs --bug and --repro, or --from-failure')
    manifest = {'bug': args.bug, 'repro': args.repro, 'where': args.where}
    if args.case:
        manifest.update(case=args.case, cases=proof_store.rel(os.path.abspath(args.cases)))
    begin(args.task, manifest, args.force)
    return 0


def start_from_failure(args) -> int:
    """A task from case `--from-failure` that failed on instance `--instance`: the bug is the failure, the repro
    the case, and the harness's failure frame (if it took one) is the before."""
    profile = os.path.join(test_instance.instance_folder(args.instance), '_profile')
    line = proof_cases.from_failure(os.path.join(profile, 'mwtest.jsonl'), args.from_failure)
    folder = proof_store.rel(os.path.abspath(args.cases))
    begin(args.task, {'bug': 'case %s fails at step %s: %s' % (args.from_failure, line.get('step'),
                                                               line.get('error') or json.dumps(line.get('expects'))),
                      'repro': '%s --cases %s --from %s --to %s --fast' % (case_ledger.case_tool(args.cases), folder,
                                                                         args.from_failure, args.from_failure),
                      'where': 'game', 'case': args.from_failure, 'cases': folder, 'step': line.get('step')},
          args.force)
    frame = os.path.join(profile, 'fail_%s.png' % args.from_failure)
    if not os.path.isfile(frame):
        print('no failure frame in %s: capture the before with `proof run --phase before`' % profile)
        return 0
    path = proof_store.item_path(args.task, 'before', proof_cases.FAILED_STEP)
    shutil.copyfile(frame, path)
    return proof_store.record(args.task, 'before', proof_cases.FAILED_STEP, path, source='harness',
                              fingerprint=build_fingerprint(args.instance), shows='the failure: ' + line.get('error', ''),
                              origin=frame)


def run(args) -> int:
    """Runs the task's case (`--from X --to X`, --fast) on the instance, capturing its shot/clip steps and, on an
    after run, the step the before failed at; the run's report prints here. `--crash` attaches the debugger
    (temp/<task>/crash), which slows the game and changes a chase.

    See: docs/commentary/headless_testing.md#a-debugger-changes-the-pace
    """
    manifest = proof_store.load(args.task)
    if not manifest.get('case'):
        sys.exit('task %r names no case: `proof start ... --case X --cases <folder>`' % args.task)
    crash = os.path.join(proof_store.REPO, 'temp', args.task, 'crash')
    if args.crash:
        os.makedirs(crash, exist_ok=True)
    command = [sys.executable, '-m', 'tools.live.test_instance', '--instance', str(args.instance), '--token',
               args.token, case_ledger.case_tool(os.path.join(proof_store.REPO, manifest['cases'])), '--cases',
               os.path.join(proof_store.REPO, manifest['cases']), '--from', manifest['case'], '--to',
               manifest['case'], '--fast', '--timeout', '3600', '--proof', args.task, '--phase', args.phase]
    command += (['--crash-capture', crash] if args.crash else []) + (['--keep'] if args.keep else [])
    print('running: ' + ' '.join(command[2:]), flush=True)
    return subprocess.run(command, cwd=proof_store.REPO, check=False, stdout=sys.stdout, stderr=sys.stderr,
                          **POPEN_FLAGS).returncode


def set_off(bridge, args) -> None:
    """Starts a capture: each `--do` console line, or `<line> on <FormID>`, then a tap of the `--press` control."""
    for line in args.do or []:
        command, _, ref = line.partition(' on ')
        bridge.console(command, ref=int(ref, 16) if ref else None)
    if args.press:
        attack_button.Button(bridge, args.press, dispatch=True).tap(PRESS_SECONDS)


def shot(args) -> int:
    """Frames the checked-out instance's game into the proof folder (a burst keeps every frame for `pick`)."""
    path = proof_store.item_path(args.task, args.phase, args.name)
    bridge = connect(args.instance, args.token)
    fingerprint = build_fingerprint(args.instance)
    set_off(bridge, args)
    if args.burst > 1:
        stem = os.path.splitext(path)[0] + '_burst'
        paths = proof_capture.burst(bridge, stem, args.burst, args.every, subject(args))
        with open(stem + '.json', 'w', encoding='utf-8') as f:
            json.dump({'fingerprint': fingerprint, 'shows': args.shows}, f)
        print('burst of %d:\n  %s\nRead them, then: proof pick --task %s --phase %s --name %s --index <i>'
              % (len(paths), '\n  '.join(proof_store.rel(p) for p in paths), args.task, args.phase, args.name))
        return 0
    framing = subject(args)
    if framing:
        proof_capture.framed(bridge, path, framing)
    else:
        proof_capture.frame(bridge, path)
    return proof_store.record(args.task, args.phase, args.name, path, source='game', fingerprint=fingerprint,
                              shows=args.shows)


def pick(args) -> int:
    """Records frame `index` of a burst as the item."""
    path = proof_store.item_path(args.task, args.phase, args.name)
    stem = os.path.splitext(path)[0] + '_burst'
    with open(stem + '.json', encoding='utf-8') as f:
        burst = json.load(f)
    shutil.copyfile('%s_%d.png' % (stem, args.index), path)
    return proof_store.record(args.task, args.phase, args.name, path, source='game',
                              fingerprint=burst['fingerprint'], shows=args.shows or burst['shows'])


def clip(args) -> int:
    """Records a short low-resolution GIF of the game."""
    path = proof_store.item_path(args.task, args.phase, args.name, '.gif')
    got = proof_capture.clip(connect(args.instance, args.token), path, args.seconds, args.fps, subject(args))
    print('clip: %d frames, %.1f fps' % (got['frames'], got['fps']))
    return proof_store.record(args.task, args.phase, args.name, path, source='clip',
                              fingerprint=build_fingerprint(args.instance), shows=args.shows)


def sample(args) -> int:
    """Samples console values from the game over time and charts them."""
    path = proof_store.item_path(args.task, args.phase, args.name)
    bridge = connect(args.instance, args.token)
    set_off(bridge, args)
    rows = proof_capture.sample(bridge, args.ref, args.read, args.seconds, args.every,
                                test_instance.press_message_button if args.answer else None)
    with open(os.path.splitext(path)[0] + '.json', 'w', encoding='utf-8') as f:
        json.dump(rows, f, indent=1)
    proof_capture.plot(rows, path, '%s %s: %s' % (args.phase, args.ref, args.shows), args.seconds)
    return proof_store.record(args.task, args.phase, args.name, path, source='sample',
                              fingerprint=build_fingerprint(args.instance), shows=args.shows)


def harness_instance(path: str) -> int:
    """The instance whose profile holds `path` (a file the harness wrote); exits when none does."""
    full = os.path.normcase(os.path.abspath(path))
    for slot in range(1, 10):
        profile = os.path.normcase(os.path.join(test_instance.instance_folder(slot), '_profile')) + os.sep
        if full.startswith(profile):
            return slot
    sys.exit('%s is not a file the harness wrote (a fail_*.png or case shot under an instance _profile); '
             'capture the game with `proof shot`/`clip`/`sample` instead' % path)


def frame_build(folder: str, path: str, slot: int) -> str:
    """The build a harness frame shows: that of the ledger run that ended within a minute of it, else the slot's own."""
    taken = os.path.getmtime(path)
    ran = [run['build'] for run in (case_ledger.entries(folder) if folder else []) if run.get('build')
           and abs(datetime.datetime.fromisoformat(run['at']).timestamp() - taken) < 60]
    return ran[-1] if ran else build_fingerprint(slot)


def import_(args) -> int:
    """Records a frame the harness itself wrote (a failure snapshot, a case shot), or the one `--at` seconds into
    its OBS recording: a movie holds the main thread, so nothing else can frame it."""
    slot = harness_instance(args.file)
    path = proof_store.item_path(args.task, args.phase, args.name,
                                 os.path.splitext(args.file)[1].lower() if args.at is None else '.png')
    if args.at is None:
        shutil.copyfile(args.file, path)
    else:
        subprocess.run(['ffmpeg', '-y', '-loglevel', 'error', '-ss', str(args.at), '-i', args.file, '-frames:v', '1',
                        path], check=True, **POPEN_FLAGS)
    return proof_store.record(args.task, args.phase, args.name, path, source='harness',
                              fingerprint=frame_build(proof_store.load(args.task).get('cases', ''), args.file, slot),
                              shows=args.shows, origin=os.path.abspath(args.file))


def add(args) -> int:
    """Records an image taken outside the game (the converter's window, a mesh render), or the user's own screenshot
    of the bug as the before (kept as a PNG, like the shot it is compared with)."""
    if args.kind == proof_check.USER:
        if args.phase != 'before':
            sys.exit('--kind user is a before: the after is yours to capture')
        path = proof_store.item_path(args.task, args.phase, args.name)
        with Image.open(args.file) as image:
            image.convert('RGB').save(path)
    else:
        path = proof_store.item_path(args.task, args.phase, args.name, os.path.splitext(args.file)[1].lower())
        shutil.copyfile(args.file, path)
    return proof_store.record(args.task, args.phase, args.name, path, source=args.kind, fingerprint='',
                              shows=args.shows)


def exempt(args) -> int:
    """Marks the task (made here when `start` never ran) as needing no game; the reply quotes the printed reason."""
    if os.path.isfile(proof_store.manifest_path(args.task)):
        manifest = proof_store.load(args.task)
    else:
        manifest = {'bug': args.why, 'repro': 'none', 'where': 'game', 'shots': {}}
    manifest['exempt'] = args.why
    proof_store.save(args.task, manifest)
    print('NO PROOF: %s\nQuote that line in your final reply. Recorded in %s' % (
        args.why, proof_store.rel(proof_store.proof_dir(args.task))))
    return 0


def check(args) -> int:
    """Checks every pair; on success writes the comparisons and prints the report links."""
    manifest = proof_store.load(args.task)
    if manifest.get('exempt'):
        print('NO PROOF: %s' % manifest['exempt'])
        return 0
    if not manifest['shots']:
        sys.exit('no items recorded for %r' % args.task)
    folder, where = proof_store.proof_dir(args.task), manifest.get('where', 'game')
    problems = [p for name, pair in sorted(manifest['shots'].items())
                for p in proof_check.pair_problems(folder, name, pair, where)]
    if problems:
        print('PROOF INCOMPLETE:\n  ' + '\n  '.join(problems))
        return 1
    print('Bug: %s\nReproduction: %s\n' % (manifest['bug'], manifest['repro']))
    for name, pair in sorted(manifest['shots'].items()):
        paths = [os.path.join(folder, pair[phase]['file']) for phase in proof_check.PHASES]
        paths.append(proof_check.compare(folder, name, pair))
        print('- %s: %s' % (name, ', '.join('[%s](%s)' % (os.path.basename(p), proof_store.rel(p)) for p in paths)))
    print('\nRead every compare_* before reporting: the after must show the bug gone, as the source game does.')
    return 0


def item_parser(sub, name: str, help_text: str, game: bool):
    """A subcommand that records one item: task, phase, name, what it shows, and the instance for game captures."""
    parser = sub.add_parser(name, help=help_text)
    parser.add_argument('--phase', choices=proof_check.PHASES, required=True)
    parser.add_argument('--name', default='main', help='which view; before and after pair by name')
    parser.add_argument('--shows', required=name != 'pick', help='what in this item is the bug, or the fix')
    if game:
        instance_options(parser)
    return parser


def instance_options(parser) -> None:
    """--instance and --token of a checked-out test instance."""
    parser.add_argument('--instance', type=int, required=True)
    parser.add_argument('--token', required=True)


def start_parser(sub) -> None:
    """The `start` subcommand."""
    s = sub.add_parser('start', help='record the bug and the exact steps that reproduce it')
    s.add_argument('--bug', help='what is wrong, as the player sees it')
    s.add_argument('--repro', help='exact steps: a case range, or instance and console lines')
    s.add_argument('--where', choices=WHERE, default='game', help='where the change shows: the window, a render of the mesh, else the game')
    s.add_argument('--case', help='the case that reproduces it (for `proof run`)')
    s.add_argument('--cases', help='that case\'s folder')
    s.add_argument('--from-failure', metavar='CASE', help='start from this case\'s failure in the last run')
    s.add_argument('--instance', type=int, help='with --from-failure: the instance that ran it')
    s.add_argument('--force', action='store_true', help='start over, dropping the recorded items')


def file_parsers(sub) -> None:
    """Adds `import` and `add`, whose item is a file already on disk."""
    i = item_parser(sub, 'import', 'a frame the harness wrote (fail snapshot, case shot, recording)', False)
    i.add_argument('--file', required=True)
    i.add_argument('--at', type=float, metavar='SECONDS', help='the frame this far into a recording')
    a = item_parser(sub, 'add', 'a picture of the window, a mesh render, or the screenshot the user sent', False)
    a.add_argument('--file', required=True)
    a.add_argument('--kind', choices=(*proof_check.NOT_GAME, proof_check.USER), required=True)


def parse_args():
    """The command line."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest='cmd', required=True)
    start_parser(sub)
    r = sub.add_parser('run', help='run the task\'s case, capturing its shot/clip steps and the failed step')
    r.add_argument('--phase', choices=proof_check.PHASES, required=True)
    r.add_argument('--keep', action='store_true', help='leave the game running afterwards')
    r.add_argument('--crash', action='store_true', help='attach the crash debugger (slows the game)')
    instance_options(r)
    t = item_parser(sub, 'shot', 'a still of the game (or a burst to pick from)', True)
    t.add_argument('--burst', type=int, default=1, help='frames to take')
    t.add_argument('--every', type=float, default=0.25, help='seconds between burst frames')
    item_parser(sub, 'pick', 'record one frame of a burst', False).add_argument('--index', type=int, required=True)
    c = item_parser(sub, 'clip', 'a short low-resolution GIF of the game', True)
    c.add_argument('--seconds', type=float, default=4.0)
    c.add_argument('--fps', type=float, default=10.0)
    for each in (t, c):
        each.add_argument('--look', metavar='REF', help='frame this reference (FormID, EditorID or player)')
        each.add_argument('--view', choices=sorted(look.VIEWS), default='side')
        each.add_argument('--dist', type=float, default=0.0, help='camera distance (0 = the default of the view)')
    m = item_parser(sub, 'sample', 'a chart of console values read from the game over time', True)
    m.add_argument('--ref', required=True, help='a reference FormID, or player')
    m.add_argument('--read', action='append', required=True, help='a console read, e.g. "GetPos z"')
    m.add_argument('--seconds', type=float, required=True)
    m.add_argument('--every', type=float, default=0.5)
    m.add_argument('--answer', action='store_true', help='answer each message box that opens with its first button')
    for each in (t, m):
        each.add_argument('--do', action='append', metavar='LINE',
                          help='a console line, or `<line> on <FormID>`, sent as the capture starts (what sets it off)')
        each.add_argument('--press', choices=sorted(attack_button.EVENT_HANDLERS),
                          help='a control tapped as the capture starts, after any --do')
    file_parsers(sub)
    sub.add_parser('exempt', help='nothing to see in game (a refactor, a speed-up, wording, converter-only); needs no `start`').add_argument('--why', required=True)
    sub.add_parser('check', help='verify every pair and print the report links')
    for each in sub.choices.values():
        each.add_argument('--task', required=True, help='short task name; files go in temp/<task>/proof/')
    return parser.parse_args()


def main() -> int:
    """Command-line entry point."""
    args = parse_args()
    commands = {'start': start, 'run': run, 'shot': shot, 'pick': pick, 'clip': clip, 'sample': sample,
                'import': import_, 'add': add, 'exempt': exempt, 'check': check}
    return commands[args.cmd](args)


if __name__ == '__main__':
    sys.exit(main())
