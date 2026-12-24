"""The harness reads every result line of a run, whatever its length."""

import json

from tools.live.result_lines import ResultReader


def test_reads_on_past_ten_thousand_lines(tmp_path):
    """A full quest chain writes more than 10,000 lines; the ones after that are still new."""
    path = tmp_path / 'run.jsonl'
    reader = ResultReader(str(path), 'utf-8')
    assert reader.new_lines() == []
    path.write_text(''.join('{"n":%d}\n' % n for n in range(10001)), encoding='utf-8')
    assert len(reader.new_lines()) == 10001
    with open(path, 'a', encoding='utf-8') as f:
        f.write('{"n":10001}\n')
    assert reader.new_lines() == [{'n': 10001}]
    assert reader.new_lines() == []


def test_a_half_written_line_waits(tmp_path):
    """A line without its newline is read once, whole, when the runner has finished it."""
    path = tmp_path / 'run.jsonl'
    reader = ResultReader(str(path), 'cp1252')
    line = json.dumps({'said': 'König'}, ensure_ascii=False)
    path.write_bytes(line[:8].encode('cp1252'))
    assert reader.new_lines() == []
    path.write_bytes((line + '\n').encode('cp1252'))
    assert reader.new_lines() == [{'said': 'König'}]
