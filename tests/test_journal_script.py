"""The journal's script movie wraps the page class a journal has and calls only the runtime.

See: docs/commentary/tes_runtime_journal.md#journal-stage-text
"""

import re
from pathlib import Path

from asset_convert.ui import journal_script
from asset_convert.ui.avm1 import UNDEFINED, Register, assemble
from asset_convert.ui.swf import TAG_DO_ACTION, TAG_END, TAG_SHOW_FRAME, Swf
from tools.disasm.swf_as2_disasm import disassemble

ROOT = Path(__file__).resolve().parent.parent


def test_branches_resolve_to_labels():
    """If/Jump offsets count from the instruction after the branch."""
    code = assemble([('label', 'top'), ('push', 1), ('if', 'end'),
                     ('jump', 'top'), ('label', 'end'), 'Pop'])
    lines = disassemble(code)
    assert lines[1].endswith('If 5'), lines
    assert lines[2].endswith('Jump -18'), lines


def test_push_types_round_trip():
    """Every push type reads back as the value that was pushed."""
    code = assemble([('push', 'a', 7, True, None, UNDEFINED, Register(2))])
    assert disassemble(code)[0].endswith(
        "Push 'a', 7, true, null, undefined, reg2")


def test_function_body_length_covers_body():
    """DefineFunction's code size is the body's, so the caller resumes after it."""
    code = assemble([('function', ('x',), ['Pop']), 'Pop'])
    lines = disassemble(code)
    assert 'DefineFunction <anon>(1 args)' in lines[0]
    assert lines[1].endswith('Pop') and lines[2].endswith('Pop'), lines


def test_the_movie_is_one_frame_of_script_for_both_journals():
    """One action block that wraps either page class, reaching the runtime by `_root` and never by `skse`."""
    movie = Swf.parse(journal_script.script_movie())
    assert [t.code for t in movie.tags] == [TAG_DO_ACTION, TAG_SHOW_FRAME, TAG_END]
    code = movie.tags[0].data
    assert all(name in code for name in (b'QuestsPage\0', b'QuestJournal\0', b'TESRT_ShowRow\0', b'TESRT_Runtime\0'))
    assert b'skse\0' not in code


def test_the_runtime_loads_the_movie_packaging_ships():
    """The DLL's path is the module's."""
    source = (ROOT / 'tes_runtime/legacy/journal_objectives.cpp').read_text(encoding='utf-8')
    assert re.search(r'kScriptMovie = "([^"]+)"', source).group(1) == journal_script.SCRIPT_MOVIE
