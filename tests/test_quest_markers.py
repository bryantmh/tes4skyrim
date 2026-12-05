"""The quest marker builder: who a journal page sends the player to, and the QUST it writes."""
import struct

from tes5_import.base.tes5_reader import subrecords
from tes5_import.base.writer import pack_string_subrecord, pack_subrecord
from tes5_import.dialogue.morrowind_sidecar import DIALOGUE_FILES
from tools.release import build_quest_markers
from tools.release.build_quest_markers import (MOD_NAME, PLUGIN_NAME, built_state, journal_writes, next_steps,
                                               quest_plugins, with_markers)


def _converted(tmp_path, monkeypatch, masters):
    """Fake converted plugins `{name: masters}` (the marker plugin among them) with sidecar dialogue."""
    files = {}
    for name in masters:
        path = tmp_path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b'x')
        side = tmp_path / f'{name}.side'
        side.mkdir()
        (side / DIALOGUE_FILES[1]).write_text('x')
        files[name] = path
    marker = tmp_path / MOD_NAME / PLUGIN_NAME
    monkeypatch.setattr(build_quest_markers, 'converted_plugin_files',
                        lambda _out: {n: p for n, p in files.items() if p != marker})
    monkeypatch.setattr(build_quest_markers, 'sidecar_dir', lambda path, _name: f'{path}.side')
    monkeypatch.setattr(build_quest_markers, 'get_masters_from_binary',
                        lambda path: masters[next(n for n, p in files.items() if str(p) == path)])
    return files


def _info(actor, script, *gates):
    """A sidecar INFO record said by `actor`, running `script`, gated on (journal, comparison, value)."""
    rec = {'Actor': actor, 'InfoType': 'Topic', 'ResultScript': script,
           'ConditionCount': str(len(gates))}
    for i, (journal, op, value) in enumerate(gates):
        rec.update({f'Condition[{i}].VarType': 'J', f'Condition[{i}].Variable': journal,
                    f'Condition[{i}].Comparison': str(op), f'Condition[{i}].Value': str(value)})
    return rec


def test_journal_writes_skip_comments_and_read_quoted_ids():
    """A write in a comment is not a write; a quoted id may hold spaces."""
    script = '; journal Q 50\\r\\nJournal "My Quest" 20\\r\\nSetJournalIndex Q2, 30'
    assert journal_writes(script) == {'my quest': {20}, 'q2': {30}}


def test_next_step_is_a_line_the_page_opens_that_moves_the_journal_on():
    """Only a line new at the page (true there, false at the page before) that writes a later page counts."""
    infos = {
        'step': _info('Zabamund', 'Journal Q 35', ('Q', 3, 1)),        # >= 1, writes 35
        'reminder': _info('Caius', 'Goodbye', ('Q', 3, 1)),            # new at 1, writes nothing
        'stale': _info('Mehra', 'Journal Q 35', ('Q', 3, 0)),          # >= 0: true before page 1 too
        'back': _info('Nibani', 'Journal Q 1', ('Q', 0, 20)),          # writes an earlier page
    }
    assert next_steps(infos, {'q': {1, 20, 35}}) == {'q': {1: {'zabamund'}}}


def test_with_markers_adds_aliases_and_targets_after_each_objective_text():
    """An alias per actor after ANAM, and a QSTA after the NNAM of each objective they lead."""
    body = b''.join([
        pack_string_subrecord('EDID', 'MWJ_Q'),
        pack_subrecord('QOBJ', struct.pack('<H', 1)), pack_subrecord('FNAM', b'\0' * 4),
        pack_string_subrecord('NNAM', 'Speak with Sul-Matuul'),
        pack_subrecord('QOBJ', struct.pack('<H', 35)), pack_subrecord('FNAM', b'\0' * 4),
        pack_string_subrecord('NNAM', 'Fetch the bow'),
        pack_subrecord('ANAM', struct.pack('<I', 0))])
    out = subrecords(with_markers(body, {1: ['zabamund'], 35: ['sul-matuul', 'nobody']},
                                  {'zabamund': 0x01000010, 'sul-matuul': 0x01000020}))
    tags = [tag for tag, _data in out]
    assert tags[:9] == [b'EDID', b'QOBJ', b'FNAM', b'NNAM', b'QSTA', b'QOBJ', b'FNAM', b'NNAM', b'QSTA']
    assert [struct.unpack('<i', data[:4])[0] for tag, data in out if tag == b'QSTA'] == [1, 0]
    assert dict(out)[b'ANAM'] == struct.pack('<I', 2)
    assert [struct.unpack('<I', data)[0] for tag, data in out if tag == b'ALFR'] == [0x01000020, 0x01000010]
    assert tags.count(b'ALED') == 2


def test_built_state_counts_a_master_the_choice_inherits(tmp_path, monkeypatch):
    """A plugin mastering an unlisted master the build pulled in is still the same choice."""
    _converted(tmp_path, monkeypatch, {'Data.esm': [], 'Main.esm': ['Data.esm'],
                                       f'{MOD_NAME}/{PLUGIN_NAME}': ['Skyrim.esm', 'Data.esm', 'Main.esm']})
    assert built_state(tmp_path, ['Main.esm'])[-1] == ('plugins', True)


def test_quest_plugins_reads_each_conversion_once(tmp_path, monkeypatch):
    """A second ask reuses the answer until a plugin's dialogue is rewritten."""
    files = _converted(tmp_path, monkeypatch, {'Main.esm': []})
    reads = []
    monkeypatch.setattr(build_quest_markers, '_marked_owners', lambda rows: reads.append(rows) or {'main.esm'})
    assert quest_plugins(tmp_path, ['Main.esm']) == quest_plugins(tmp_path, ['Main.esm']) == ['Main.esm']
    assert len(reads) == 1
    (files['Main.esm'].parent / 'Main.esm.side' / DIALOGUE_FILES[1]).write_text('changed')
    quest_plugins(tmp_path, ['Main.esm'])
    assert len(reads) == 2


def test_with_markers_leaves_a_quest_with_nobody_to_mark():
    """No actor with a placed reference means no override."""
    body = pack_subrecord('ANAM', struct.pack('<I', 0))
    assert with_markers(body, {1: ['nobody']}, {}) is None
