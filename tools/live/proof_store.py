"""A proof task's folder and manifest: where items go and how one is recorded.

`temp/<task>/proof/proof.json` holds the bug, its reproduction, where it shows (game, gui, render), an optional
failed case it came from, and every item by name and phase with its source, build fingerprint and caption.

See: .claude/skills/proof/SKILL.md
"""
import datetime
import json
import os
import re
import sys

from tools.live import proof_check

#: The repository root; proof folders live under its `temp/`.
REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
#: Repository paths whose change alters what the converted game does (a change there needs proof).
SOURCE = ('asset_convert/', 'core/', 'native/', 'navmesh_pins/', 'script_convert/', 'tes4_export/', 'tes5_import/',
          'tes_runtime/', 'TESGameSelect/', 'skyb_retarget/', 'convert_pipeline.py', 'papyrus_compile.py', 'gui.py')
#: Test framework files (case runs prove them): `test_*` and `*_test.cpp`.
TEST_CODE = re.compile(r'(^|/)test_[^/]*$|_test\.cpp$')


def is_source(path: str) -> bool:
    """Whether repository path `path` is converter or runtime source (not cases, not test code, not a document)."""
    return (path.startswith(SOURCE) and '/testdata/' not in path and not path.lower().endswith('.md')
            and not TEST_CODE.search(path))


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
    os.makedirs(proof_dir(task), exist_ok=True)
    with open(manifest_path(task), 'w', encoding='utf-8') as f:
        json.dump(manifest, f, indent=2)


def rel(path: str) -> str:
    """`path` relative to the repository, with forward slashes."""
    return os.path.relpath(path, REPO).replace(os.sep, '/')


def item_path(task: str, phase: str, name: str, ext: str = '.png') -> str:
    """Where item `name` of `phase` is stored; exits when an after has no before."""
    if phase == 'after' and 'before' not in load(task)['shots'].get(name, {}):
        sys.exit('no before item named %r: an after needs its before first' % name)
    return os.path.join(proof_dir(task), '%s_%s%s' % (phase, name, ext))


def record(task: str, phase: str, name: str, path: str, **item) -> int:
    """Stores the captured item at `path` (with its `source`, `fingerprint`, `shows`) and prints the next step."""
    if proof_check.blank(path):
        print('BLANK: %s is a near-uniform frame (loading screen?). Wait for the scene and capture again.' % path)
        return 1
    manifest = load(task)
    item.update(file=os.path.basename(path), taken=datetime.datetime.now().isoformat(timespec='seconds'))
    manifest['shots'].setdefault(name, {})[phase] = item
    save(task, manifest)
    print('recorded %s %s (%s): %s' % (phase, name, item['source'], rel(path)))
    print('Read it now and confirm it shows %s' % ('the bug: ' + manifest['bug'] if phase == 'before'
                                                    else 'the fix, at the same spot and moment as the before.'))
    if phase == 'after':
        print('Reproduction to follow for the after was:\n  ' + manifest['repro'])
    return 0
