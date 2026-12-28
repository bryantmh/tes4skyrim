"""The case gate: a proven questline's case may gain checks and comments, never new or removed actions.

See: docs/plans/e2e_blast_radius_and_proof.md#2-proven-questlines-are-not-edited-lightly
"""
import importlib.util
import os

import pytest

HOOK = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), '.claude', 'hooks', 'case_gate.py')


@pytest.fixture(scope='module')
def gate():
    """The hook module."""
    spec = importlib.util.spec_from_file_location('case_gate', HOOK)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def edit(old, new):
    """An Edit event replacing `old` with `new`."""
    return {'tool_name': 'Edit', 'tool_input': {'old_string': old, 'new_string': new}}


@pytest.mark.parametrize('old, new, allowed', [
    ('talk GuardRef\n', 'talk GuardRef\nunsaid "execute escaping prisoners"\n', True),
    ('walk DoorRef\n', '# the door the player takes\nwalk DoorRef\n', True),
    ('walk DoorRef\n', 'walk DoorRef\nshot door -- the door stays shut\n', True),
    ('talk GuardRef\n', 'talk GuardRef\nbye\n', False),
    ('run\nKillRef.kill\nwait 5\n', 'wait 5\n', False),
    ('until 900 GetStage MQ05 >= 20\n', 'pace 1\nuntil 900 GetStage MQ05 >= 20\n', False),
])
def test_only_added_checks_pass(gate, old, new, allowed):
    """Added expect/unsaid/unlisted/said/shot/clip steps and comments pass; any action change is refused."""
    assert gate.only_adds_checks(edit(old, new), 'unused.tes4test') is allowed


CASE = 'tes_runtime/tes/testdata/quests/oblivion_main/0000_chargen_cell.tes4test'


@pytest.mark.parametrize('command', [
    "sed -i 's/a/b;c/' %s" % CASE,
    'echo run >> %s' % CASE,
    'cp temp/new.tes4test %s' % CASE,
    'F=%s; sed -i 5d "$F"' % CASE,
    'rm %s' % CASE,
    "python - <<'E'\np='%s'\ns=open(p).read()\nopen(p,'w',encoding='utf-8').write(s)\nE" % CASE,
    "python - <<'E'\nfrom pathlib import Path\nc = Path('%s')\nc.write_text('x')\nE" % CASE,
    "python tools/validate/safe_run.py -c 'sed -i 5d %s'" % CASE,
])
def test_a_shell_write_to_a_case_is_seen(gate, command):
    """By redirect, sed, copy, delete, a variable, Python, or inside the wrapper."""
    assert gate.written_cases(command) == [CASE]


@pytest.mark.parametrize('command', [
    'grep -n walk %s; echo done > temp/x.txt' % CASE,
    'cp %s temp/scratch/' % CASE,
    'sed -n 5,9p %s > temp/part.txt; sed -i 5d temp/part.txt' % CASE,
    "python - <<'E'\np='tools/live/x.py'\nopen(p,'w').write('')\nE\ngrep -n walk %s" % CASE,
    'python -m tools.live.case_ledger unfreeze --case %s --why "w" && sed -i 5d %s' % (CASE, CASE),
])
def test_reading_or_copying_a_case_passes(gate, command):
    """Writing another file beside it is no edit; an unfreeze in the same command allows one."""
    assert gate.written_cases(command) == []
