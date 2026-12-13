"""Before/after proof of a bug fix: records the bug and its reproduction, takes and checks each screenshot.

    python -m tools.live.proof start --task T --bug "<what is wrong>" --repro "<exact steps>"
    python -m tools.live.proof shot  --task T --phase before --name N --instance I --token K
    python -m tools.live.proof add   --task T --phase after  --name N --file <png>   (non-game proof: GUI, renders)
    python -m tools.live.proof check --task T

Everything lands in `temp/<task>/proof/`: `proof.json`, `before_<name>.png`, `after_<name>.png`, and the
`compare_<name>.png` that `check` writes. `check` exits 1 unless every pair passes.

See: .claude/skills/proof/SKILL.md
"""
import argparse
import datetime
import hashlib
import json
import os
import subprocess
import sys

from PIL import Image, ImageChops, ImageDraw, ImageStat

from core.subprocess_flags import POPEN_FLAGS
from tools.live import test_instance

#: The repository root; proof folders live under its `temp/`.
REPO = test_instance.REPO
#: Grayscale standard deviation below which a shot is a blank frame (black load screen, solid fill).
BLANK_STDDEV = 4.0
#: The two phases of a proof, in the order they must be taken.
PHASES = ('before', 'after')


def proof_dir(task: str) -> str:
    """The task's proof folder, `temp/<task>/proof`."""
    return os.path.join(REPO, 'temp', task, 'proof')


def manifest_path(task: str) -> str:
    """The task's `proof.json`."""
    return os.path.join(proof_dir(task), 'proof.json')


def load(task: str) -> dict:
    """The task's manifest; exits when `start` was never run."""
    path = manifest_path(task)
    if not os.path.isfile(path):
        sys.exit('no proof started for task %r: run `proof start --task %s --bug ... --repro ...` first'
                 % (task, task))
    with open(path, encoding='utf-8') as f:
        return json.load(f)


def save(task: str, manifest: dict) -> None:
    """Writes the task's manifest."""
    with open(manifest_path(task), 'w', encoding='utf-8') as f:
        json.dump(manifest, f, indent=2)


def build_fingerprint(slot: int) -> str:
    """A hash of the size and mtime of instance `slot`'s plugins, archives and SKSE files; changes on rebuild."""
    data = os.path.join(test_instance.instance_folder(slot), 'Data')
    entries = []
    for name in sorted(os.listdir(data)):
        if name.lower().endswith(('.esm', '.esp', '.esl', '.bsa')):
            stat = os.stat(os.path.join(data, name))
            entries.append('%s|%d|%d' % (name, stat.st_size, stat.st_mtime_ns))
    for root, _dirs, files in os.walk(os.path.join(data, 'SKSE')):
        for name in sorted(files):
            stat = os.stat(os.path.join(root, name))
            entries.append('%s|%d|%d' % (os.path.relpath(os.path.join(root, name), data), stat.st_size,
                                         stat.st_mtime_ns))
    return hashlib.sha1('\n'.join(entries).encode('utf-8')).hexdigest()


def blank(path: str) -> bool:
    """Whether the image at `path` is a near-uniform frame."""
    with Image.open(path) as image:
        return ImageStat.Stat(image.convert('L')).stddev[0] < BLANK_STDDEV


def start(args) -> int:
    """Creates the task's manifest with the bug and its reproduction; refuses to overwrite one with shots."""
    os.makedirs(proof_dir(args.task), exist_ok=True)
    if os.path.isfile(manifest_path(args.task)) and load(args.task)['shots'] and not args.force:
        sys.exit('proof for %r already has shots; pass --force to start over' % args.task)
    save(args.task, {'bug': args.bug, 'repro': args.repro,
                     'started': datetime.datetime.now().isoformat(timespec='seconds'), 'shots': {}})
    print('proof started in %s\nNext: reproduce the bug exactly as written, then `proof shot --phase before`.'
          % proof_dir(args.task))
    return 0


def require_order(manifest: dict, phase: str, name: str) -> None:
    """Exits when an `after` shot has no `before` of the same name."""
    if phase == 'after' and 'before' not in manifest['shots'].get(name, {}):
        sys.exit('no before shot named %r: an after shot needs its before first' % name)


def record(args, manifest: dict, path: str, fingerprint: str) -> int:
    """Checks the new shot at `path`, stores it in the manifest and prints the next step."""
    if blank(path):
        print('BLANK: %s is a near-uniform frame (loading screen?). Wait for the scene and shoot again.' % path)
        return 1
    manifest['shots'].setdefault(args.name, {})[args.phase] = {
        'file': os.path.basename(path), 'fingerprint': fingerprint,
        'taken': datetime.datetime.now().isoformat(timespec='seconds')}
    save(args.task, manifest)
    print('recorded %s %s: %s' % (args.phase, args.name, os.path.relpath(path, REPO).replace(os.sep, '/')))
    print('Read the image now and confirm it shows the %s.' % (
        'bug: ' + manifest['bug'] if args.phase == 'before' else 'fix, at the same spot as the before shot'))
    if args.phase == 'after':
        print('Reproduction to follow for the after shot was:\n  ' + manifest['repro'])
    return 0


def shot(args) -> int:
    """Screenshots the checked-out instance into the proof folder and records it."""
    manifest = load(args.task)
    require_order(manifest, args.phase, args.name)
    path = os.path.join(proof_dir(args.task), '%s_%s.png' % (args.phase, args.name))
    command = [sys.executable, '-m', 'tools.live.test_instance', '--instance', str(args.instance),
               '--token', args.token, 'shot', '--out', path]
    if subprocess.run(command, cwd=REPO, check=False, **POPEN_FLAGS).returncode or not os.path.isfile(path):
        sys.exit('the instance shot failed; is the game running (`launch`, or a case run with --keep)?')
    return record(args, manifest, path, build_fingerprint(args.instance))


def add(args) -> int:
    """Copies an image made another way (GUI capture, render) into the proof folder and records it."""
    manifest = load(args.task)
    require_order(manifest, args.phase, args.name)
    path = os.path.join(proof_dir(args.task), '%s_%s.png' % (args.phase, args.name))
    with Image.open(args.file) as image:
        image.save(path)
    return record(args, manifest, path, '')


def compare(task: str, name: str, before: str, after: str) -> str:
    """Writes `compare_<name>.png`: the before and after side by side, labeled; its path."""
    with Image.open(before) as left, Image.open(after) as right:
        height = max(left.height, right.height)
        sheet = Image.new('RGB', (left.width + right.width + 10, height + 30), 'white')
        sheet.paste(left.convert('RGB'), (0, 30))
        sheet.paste(right.convert('RGB'), (left.width + 10, 30))
    draw = ImageDraw.Draw(sheet)
    draw.text((8, 8), 'BEFORE', fill='red')
    draw.text((left.width + 18, 8), 'AFTER', fill='green')
    path = os.path.join(proof_dir(task), 'compare_%s.png' % name)
    sheet.save(path)
    return path


def pair_problems(task: str, name: str, pair: dict) -> list:
    """What is wrong with one before/after pair; [] when it passes."""
    missing = [phase for phase in PHASES if phase not in pair]
    if missing:
        return ['%s: no %s shot' % (name, ' or '.join(missing))]
    files = [os.path.join(proof_dir(task), pair[phase]['file']) for phase in PHASES]
    problems = ['%s: %s is missing' % (name, f) for f in files if not os.path.isfile(f)]
    if problems:
        return problems
    problems = ['%s: %s is blank' % (name, os.path.basename(f)) for f in files if blank(f)]
    with Image.open(files[0]) as first, Image.open(files[1]) as second:
        if first.size == second.size and not ImageChops.difference(first.convert('RGB'),
                                                                   second.convert('RGB')).getbbox():
            problems.append('%s: the after shot is identical to the before shot' % name)
    prints = [pair[phase]['fingerprint'] for phase in PHASES]
    if all(prints) and prints[0] == prints[1]:
        problems.append('%s: after was taken on the same instance build as before; rebuild the stages you '
                        'changed, run `test_instance build`, relaunch, reproduce, shoot again' % name)
    return problems


def check(args) -> int:
    """Checks every pair; on success writes the comparison sheets and prints the report links."""
    manifest = load(args.task)
    if not manifest['shots']:
        sys.exit('no shots recorded for %r' % args.task)
    problems = [p for name, pair in sorted(manifest['shots'].items())
                for p in pair_problems(args.task, name, pair)]
    if problems:
        print('PROOF INCOMPLETE:\n  ' + '\n  '.join(problems))
        return 1
    print('Bug: %s\nReproduction: %s\n' % (manifest['bug'], manifest['repro']))
    for name, pair in sorted(manifest['shots'].items()):
        paths = [os.path.join(proof_dir(args.task), pair[phase]['file']) for phase in PHASES]
        paths.append(compare(args.task, name, *paths))
        links = ['[%s](%s)' % (os.path.basename(p), os.path.relpath(p, REPO).replace(os.sep, '/'))
                 for p in paths]
        print('- %s: %s' % (name, ', '.join(links)))
    print('\nRead every compare_*.png before reporting: the after must show the bug gone, as the source game does.')
    return 0


def parse_args():
    """The command line."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest='cmd', required=True)
    s = sub.add_parser('start', help='record the bug and the exact steps that reproduce it')
    s.add_argument('--bug', required=True, help='what is wrong, as the player sees it')
    s.add_argument('--repro', required=True, help='exact steps: build, instance commands, case or console lines')
    s.add_argument('--force', action='store_true', help='start over, dropping the recorded shots')
    t = sub.add_parser('shot', help='screenshot the checked-out test instance')
    t.add_argument('--instance', type=int, required=True)
    t.add_argument('--token', required=True)
    a = sub.add_parser('add', help='record an image made another way (GUI capture, mesh render)')
    a.add_argument('--file', required=True)
    for each in (t, a):
        each.add_argument('--phase', choices=PHASES, required=True)
        each.add_argument('--name', default='main', help='which view; before and after pair by name')
    c = sub.add_parser('check', help='verify every pair and print the report links')
    for each in (s, t, a, c):
        each.add_argument('--task', required=True, help='short task name; files go in temp/<task>/proof/')
    return parser.parse_args()


def main() -> int:
    """Command-line entry point."""
    args = parse_args()
    return {'start': start, 'shot': shot, 'add': add, 'check': check}[args.cmd](args)


if __name__ == '__main__':
    sys.exit(main())
