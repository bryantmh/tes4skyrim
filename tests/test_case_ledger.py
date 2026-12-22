"""The case ledger: passes stitch across runs and sessions, and two clean passes in a row prove a questline.

See: docs/plans/e2e_blast_radius_and_proof.md#1-the-case-ledger-the-runner-writes-it-never-the-agent
"""
import pytest

from tools.live import case_ledger


@pytest.fixture
def folder(tmp_path, monkeypatch):
    """A three-case questline with its own empty ledger."""
    monkeypatch.setattr(case_ledger, 'LEDGER_DIR', str(tmp_path / 'ledger'))
    quest = tmp_path / 'quest'
    quest.mkdir()
    (quest / 'a.tes4test').write_text('case c1\nwait 1\nend\ncase c2\nwait 1\nend\ncase c3\nwait 1\nend\n')
    monkeypatch.setattr(case_ledger, 'case_folders', lambda: [str(quest)])
    return str(quest)


def test_a_scratch_folder_is_not_recorded(folder, tmp_path):
    """A folder outside the case trees (a scratch case) leaves no ledger."""
    scratch = tmp_path / 'scratch'
    scratch.mkdir()
    (scratch / 'a.tes4test').write_text('case s1\nwait 1\nend\n')
    case_ledger.record(str(scratch), [{'case': 's1', 'ok': True}], None, None, 'build')
    assert case_ledger.entries(str(scratch)) == []


def run(folder, start, results, finished=True, to=None):
    """Records one run starting at `start` with `results` [(case, ok)]."""
    lines = [{'case': case, 'ok': ok} for case, ok in results]
    if finished:
        lines.append({'done': True, 'failed': sum(not ok for _case, ok in results)})
    case_ledger.record(folder, lines, start, to, 'build')


def statuses(folder):
    """Each pass's status, oldest first."""
    return [attempt['status'] for attempt in case_ledger.passes(folder)]


def test_a_pass_split_across_sessions_counts(folder):
    """Runs that resume at the case after the last passed one join one pass."""
    run(folder, None, [('c1', True)], to='c1')
    run(folder, 'c3', [('c3', True)], to='c3')
    run(folder, 'c2', [('c2', True), ('c3', True)])
    assert statuses(folder) == ['clean']


def test_a_resume_after_a_failure_does_not_count(folder):
    """A failure ends the attempt; resuming from the failed case starts no pass."""
    run(folder, None, [('c1', True), ('c2', False)])
    run(folder, 'c2', [('c2', True), ('c3', True)])
    assert statuses(folder) == ['failed']


def test_two_clean_passes_in_a_row_prove_it_for_good(folder):
    """Proven needs two clean settled passes in a row, and a later failure does not undo it."""
    run(folder, None, [('c1', True), ('c2', True), ('c3', True)])
    run(folder, None, [('c1', False)])
    run(folder, None, [('c1', True), ('c2', True), ('c3', True)])
    assert not case_ledger.proven(folder)
    run(folder, None, [('c1', True)], to='c1')
    run(folder, 'c2', [('c2', True), ('c3', True)])
    assert case_ledger.proven(folder)
    run(folder, None, [('c1', False)])
    assert case_ledger.proven(folder)


def test_a_runner_that_stops_unfinished_fails_the_pass(folder):
    """A hang or crash (no done line) is a stop."""
    run(folder, None, [('c1', True)], finished=False)
    assert statuses(folder) == ['failed']


def test_an_unfreeze_lasts_until_that_file_runs_again(folder):
    """`unfreeze` opens one file until a run records one of its cases."""
    path = folder + '/a.tes4test'
    case_ledger.append(folder, {'unfreeze': 'a.tes4test', 'why': 'adds a check'})
    assert case_ledger.unfrozen(path)
    run(folder, 'c2', [('c2', True)], to='c2')
    assert not case_ledger.unfrozen(path)
