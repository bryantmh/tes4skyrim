"""stage_stamp: a finished stage reads as current until an input, option or the code changes."""
import json
import os

import pytest

from asset_convert.sources import stage_stamp
from output_layout import ledger_file


@pytest.fixture
def stage(tmp_path):
    """(out_dir, options, trees, files) of one stamped stage over a small source tree and record dump."""
    tree = tmp_path / 'src' / 'meshes'
    tree.mkdir(parents=True)
    (tree / 'a.nif').write_bytes(b'nif')
    dump = tmp_path / 'rec' / 'STAT.txt'
    dump.parent.mkdir()
    dump.write_text('FormID=01\n', encoding='utf-8')
    out = tmp_path / 'out'
    args = (out, {'parallax': False}, [tree], [dump])
    stage_stamp.record(out, 'meshes:tes4', *args[1:])
    return args


def _current(stage, **changes) -> bool:
    """Whether the stamp still matches `stage`, with `changes` applied to its options."""
    out, options, trees, files = stage
    return stage_stamp.is_current(out, 'meshes:tes4', {**options, **changes}, trees, files)


def test_a_finished_stage_is_current(stage):
    """Nothing changed: the stage is done."""
    assert _current(stage)


def test_a_rewritten_dump_with_the_same_text_is_current(stage):
    """Export rewrites every dump; same content at a new time does not rebuild."""
    dump = stage[3][0]
    dump.write_text('FormID=01\n', encoding='utf-8')
    os.utime(dump, ns=(1, 1))
    assert _current(stage)


def test_a_changed_dump_is_stale(stage):
    """A record that changed means the plan may have changed."""
    stage[3][0].write_text('FormID=02\n', encoding='utf-8')
    assert not _current(stage)


def test_a_new_source_file_is_stale(stage):
    """A file added to the source tree is unconverted."""
    (stage[2][0] / 'b.nif').write_bytes(b'nif')
    assert not _current(stage)


def test_another_option_is_stale(stage):
    """A run with different switches writes a different tree."""
    assert not _current(stage, parallax=True)


def test_changed_code_is_stale(stage):
    """A converter source whose content changed makes the stage stale."""
    path = ledger_file(stage[0], stage_stamp.STAMP_NAME)
    stamps = json.loads(path.read_text(encoding='utf-8'))
    code = stamps['meshes:tes4']['code']
    code[next(iter(code))] = [0, 0, 'old']
    path.write_text(json.dumps(stamps), encoding='utf-8')
    assert not _current(stage)


def test_a_forgotten_stage_is_stale(stage):
    """A stage dropped before it reruns never reads as finished."""
    stage_stamp.forget(stage[0], 'meshes:tes4')
    assert not _current(stage)
