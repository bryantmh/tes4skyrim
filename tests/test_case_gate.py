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
