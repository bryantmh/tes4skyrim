"""The import step of a multi-step run executes in a child convert.py."""
import sys

from core import run_log, step_child


def test_child_step_reads_its_step_and_plugin(monkeypatch):
    """A step child knows its one step and plugin; any other process is not a child.

    See: docs/commentary/performance.md#import-in-a-child
    """
    monkeypatch.delenv(step_child.STEP_CHILD_ENV_VAR, raising=False)
    assert step_child.child_step() is None
    monkeypatch.setenv(step_child.STEP_CHILD_ENV_VAR, 'import\tMy Plugin.esp')
    assert step_child.child_step() == ('import', 'My Plugin.esp')


def test_run_in_child_reruns_this_command_for_one_step(monkeypatch):
    """The child gets this command line, the step to run, the parent's log and no prompt; its code decides."""
    calls = []

    def fake_run(cmd, log_cb, env=None):
        """Record the launch and report the scripted exit code."""
        calls.append((cmd, env))
        log_cb('child line')
        return calls_code[0]
    calls_code = [0]
    monkeypatch.setattr(step_child, 'run_process', fake_run)
    monkeypatch.setattr(sys, 'orig_argv', ['python', 'convert.py', '-f', 'Oblivion.esm'])
    monkeypatch.setenv(run_log.RUN_LOG_ENV_VAR, 'C:/logs/run.log')
    assert step_child.run_in_child('import', 'Oblivion.esm') is True
    cmd, env = calls[0]
    assert cmd == [sys.executable, 'convert.py', '-f', 'Oblivion.esm', '--confirm-mode-change']
    assert env[step_child.STEP_CHILD_ENV_VAR] == 'import\tOblivion.esm'
    assert env[run_log.RUN_LOG_ENV_VAR] == 'C:/logs/run.log'
    calls_code[0] = 1
    assert step_child.run_in_child('import', 'Oblivion.esm') is False
