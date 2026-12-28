"""The Stop proof gate asks only for proof this session made and has not shown yet."""
import json

import proof_gate
import pytest
import session_state
from PIL import Image

from tools.live import proof, proof_store

LINK = '[c](temp/some_task/proof/compare_main.png)'


@pytest.fixture
def turn(tmp_path, monkeypatch):
    """Runs the Stop gate over one turn: (command, its output, the reply, the session's state) -> exit code."""
    monkeypatch.setattr(session_state, 'STATE_DIR', str(tmp_path / 'state'))
    monkeypatch.setattr(proof_gate, 'ROOT', str(tmp_path))
    image = tmp_path / 'temp' / 'some_task' / 'proof' / 'compare_main.png'
    image.parent.mkdir(parents=True)
    image.write_bytes(b'x')

    def run(command, output, reply, state=None):
        """Writes the transcript and state, then runs the gate."""
        lines = [{'type': 'user', 'message': {'content': 'go'}},
                 {'type': 'assistant', 'message': {'content': [
                     {'type': 'tool_use', 'id': 't1', 'input': {'command': command}}]}},
                 {'type': 'user', 'message': {'content': [
                     {'type': 'tool_result', 'tool_use_id': 't1', 'content': output}]}},
                 {'type': 'assistant', 'message': {'content': [{'type': 'text', 'text': reply}]}}]
        path = tmp_path / 'transcript.jsonl'
        path.write_text('\n'.join(json.dumps(line) for line in lines), encoding='utf-8')
        if state is not None:
            session_state.save('s', state)
        return proof_gate.stop_gate({'transcript_path': str(path), 'session_id': 's'})
    return run


def test_links_in_other_output_are_not_owed(turn):
    """An old transcript printed by a search holds other sessions' compare links."""
    assert turn('cat old.txt', LINK, 'Here is the list.') == 0


@pytest.mark.parametrize('command', ['python -m tools.live.proof check --task some_task',
                                     'python tools/live/proof.py check --task some_task'])
def test_links_of_proof_check_are_owed(turn, command):
    """What this session's own `proof check` printed must be shown."""
    assert turn(command, LINK, 'Done.') == 2
    assert turn(command, LINK, 'Done: ' + LINK) == 0


def test_shown_proof_is_owed_again_only_after_an_edit(turn):
    """A later turn need not repeat it; a new edit under the task owes it again."""
    state = dict(session_state.load('none'), proof='some_task', proofs={'some_task': ['core/x.py']})
    assert turn('ls', '', 'Done.', state) == 2
    assert turn('ls', '', 'Done: ' + LINK) == 0
    assert turn('ls', '', 'A plain answer.') == 0
    session_state.track({'session_id': 's', 'tool_name': 'Edit', 'tool_input': {'file_path': 'core/x.py'}})
    assert turn('ls', '', 'Done.') == 2


def test_pending_proof_stays_owed(turn):
    """`PROOF PENDING` passes its own turn alone."""
    state = dict(session_state.load('none'), proof='some_task', proofs={'some_task': ['core/x.py']})
    assert turn('ls', '', 'PROOF PENDING: some_task -- shoot the after', state) == 0
    assert turn('ls', '', 'A plain answer.') == 2


def test_told_reach_is_settled_until_the_next_build(turn):
    """A build's `UNRELATED CASES` line is said once."""
    state = dict(session_state.load('none'), builds={'A.esm': '2026-01-01T00:00:00'})
    assert turn('ls', '', 'Done.', state) == 2
    assert turn('ls', '', 'UNRELATED CASES: A.esm -- textures only') == 0
    assert turn('ls', '', 'A plain answer.') == 0
    state = dict(session_state.load('s'), builds={'A.esm': '2026-01-01T01:00:00'})
    assert turn('ls', '', 'Done.', state) == 2


def test_a_corrupt_line_does_not_blind_the_gate(turn, tmp_path):
    """A PC crash leaves a line of zero bytes; the turn after it is still read."""
    command = 'python -m tools.live.proof check --task some_task'
    assert turn(command, LINK, 'Done.') == 2
    path = tmp_path / 'transcript.jsonl'
    path.write_bytes(bytes(500) + b'\n' + path.read_bytes() + b'\n{"type": "assis')
    assert proof_gate.stop_gate({'transcript_path': str(path), 'session_id': 's'}) == 2


@pytest.fixture
def store(tmp_path, monkeypatch):
    """Runs a `proof` command line on proof folders under `tmp_path`, which the gate reads too."""
    monkeypatch.setattr(proof_store, 'REPO', str(tmp_path))
    monkeypatch.setattr(proof_gate, 'ROOT', str(tmp_path))
    monkeypatch.setattr(session_state, 'STATE_DIR', str(tmp_path / 'state'))

    def run(*argv):
        """The exit code of `proof <argv>`."""
        monkeypatch.setattr('sys.argv', ['proof', *argv])
        args = proof.parse_args()
        return {'exempt': proof.exempt, 'add': proof.add}[args.cmd](args)
    return run


def test_an_exemption_alone_opens_the_gate(store, capsys):
    """A wording change needs no `proof start`, and the tracker learns the task from what `exempt` prints."""
    edit = {'session_id': 's', 'tool_input': {'file_path': 'core/x.py'}}
    assert proof_gate.edit_gate(edit) == 2
    store('exempt', '--task', 'words', '--why', 'wording alone')
    session_state.track({'session_id': 's', 'tool_name': 'Bash', 'tool_response': capsys.readouterr().out,
                         'tool_input': {'command': 'python -m tools.live.proof exempt --task words'}})
    assert proof_gate.edit_gate(edit) == 0


def test_a_document_is_not_source():
    """A README beside converter code changes nothing a game shows."""
    assert not proof_store.is_source('tes5_import/generated/README.md')
    assert proof_store.is_source('tes5_import/pipeline.py')


def test_the_users_screenshot_is_a_before_only(store, tmp_path):
    """It satisfies the gate as the before; the after must be captured."""
    shot = tmp_path / 'ScreenShot1.jpg'
    Image.effect_noise((64, 64), 90).save(shot)
    proof_store.save('seen', {'bug': 'b', 'repro': 'r', 'where': 'game', 'shots': {}})
    item = ('--task', 'seen', '--name', 'view', '--kind', 'user', '--file', str(shot), '--shows', 'the bug')
    assert store('add', *item, '--phase', 'before') == 0
    assert proof_gate.captured_before('seen')
    with pytest.raises(SystemExit):
        store('add', *item, '--phase', 'after')


def test_a_proof_command_makes_its_task_the_active_one():
    """`check` names the task only in the command; the help text's `<task>` is no task."""
    state = session_state.load('none')
    session_state.note_command(state, 'python -m tools.live.proof check --task suits', 'PROOF INCOMPLETE:')
    session_state.note_command(state, 'python -m tools.live.proof --help', 'files go in temp/<task>/proof/')
    assert state['proof'] == 'suits'


def test_a_web_image_link_is_no_missing_file(turn):
    """A link to a page on the web is not looked for on disk; a missing local file still blocks."""
    assert turn('ls', '', 'See [map](https://example.com/wiki/File:Map.jpg).') == 0
    assert turn('ls', '', 'See [map](temp/gone.png).') == 2


def test_a_check_run_through_a_variable_is_owed(turn):
    """`P="python -m tools.live.proof"; $P check` prints links like any other check."""
    command = 'P="python -m tools.live.proof"; $P check --task some_task'
    assert turn(command, LINK, 'Done.') == 2
    assert turn('P="python -m tools.live.proof"; $Q check', LINK, 'Done.') == 0
