"""What a TES3 line does to its journals, and the retired mods' cleanup."""
from tools.dialog.journal_lines import holds, journal_gates, journal_writes
from tools.release.package_runtime_dll import remove_retired_mods


def test_journal_writes_skip_comments_and_read_quoted_ids():
    """A write in a comment is not a write; a quoted id may hold spaces."""
    script = '; journal Q 50\r\nJournal "My Quest" 20\r\nSetJournalIndex Q2, 30'
    assert journal_writes(script) == {'my quest': {20}, 'q2': {30}}


def test_journal_gates_open_a_line_only_at_the_pages_they_allow():
    """Every condition on the journal has to pass; one on something else is no gate."""
    rec = {'ConditionCount': '3'}
    for i, (kind, name, op, value) in enumerate([('J', 'Q', 3, 1), ('J', 'Q', 4, 20), ('I', 'gold', 3, 5)]):
        rec.update({f'Condition[{i}].VarType': kind, f'Condition[{i}].Variable': name,
                    f'Condition[{i}].Comparison': str(op), f'Condition[{i}].Value': str(value)})
    gates = journal_gates(rec)
    assert list(gates) == ['q']
    assert [holds(gates['q'], page) for page in (0, 1, 19, 20)] == [False, True, True, False]


def test_the_old_quest_markers_mod_is_removed_with_nothing_else(tmp_path):
    """Its plugin, zip and emptied folder go; a folder the user put something in stays with it."""
    folder, zips = tmp_path / 'Quest Markers', tmp_path / 'Finished Mods'
    remove_retired_mods(tmp_path)
    folder.mkdir()
    zips.mkdir()
    (folder / 'Quest Markers.esp').write_bytes(b'x')
    (zips / 'Quest Markers.zip').write_bytes(b'x')
    (zips / 'Nehrim.esm.zip').write_bytes(b'x')
    remove_retired_mods(tmp_path)
    assert not folder.exists() and [p.name for p in zips.iterdir()] == ['Nehrim.esm.zip']
    folder.mkdir()
    (folder / 'Quest Markers.esp').write_bytes(b'x')
    (folder / 'notes.txt').write_bytes(b'x')
    remove_retired_mods(tmp_path)
    assert [p.name for p in folder.iterdir()] == ['notes.txt']


def test_the_old_journal_mod_is_removed(tmp_path):
    """The two patched movies, their emptied folders and the zip go: the runtime carries the script now."""
    movies = tmp_path / 'Quest Journal Stage Text' / 'Interface'
    movies.mkdir(parents=True)
    for name in ('quest_journal.swf', 'questjournal.swf'):
        (movies / name).write_bytes(b'x')
    remove_retired_mods(tmp_path)
    assert not movies.parent.exists()
