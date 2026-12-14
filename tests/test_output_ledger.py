"""An output folder's build bookkeeping lives in the export folder of the same name."""

import output_layout
from output_layout import ledger_dir, ledger_file, ledger_files, root_ledger_file


def test_an_older_builds_file_moves_out_of_the_output_folder(tmp_path):
    """A bookkeeping file left in the output folder moves to the ledger the first time it is named."""
    out = tmp_path / 'output' / 'Mod.esm'
    out.mkdir(parents=True)
    (out / '.stage_stamps.json').write_text('{"a": 1}', encoding='utf-8')
    path = ledger_file(out, '.stage_stamps.json')
    assert path.read_text(encoding='utf-8') == '{"a": 1}' and not (out / '.stage_stamps.json').exists()
    assert path.parent.parent.name == 'Mod.esm' and path.parent.parent.parent == output_layout.LEDGER_EXPORT


def test_the_ledger_wins_over_a_leftover_copy(tmp_path):
    """When both exist the ledger's copy is kept and the output folder's is deleted."""
    out = tmp_path / 'output' / 'Mod.esm'
    out.mkdir(parents=True)
    path = ledger_file(out, 'music_tracks.json')
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text('new', encoding='utf-8')
    (out / 'music_tracks.json').write_text('old', encoding='utf-8')
    assert ledger_file(out, 'music_tracks.json').read_text(encoding='utf-8') == 'new'
    assert not (out / 'music_tracks.json').exists()


def test_scratch_output_roots_never_share_the_real_ledger(tmp_path, monkeypatch):
    """The default output root's folders use `_output`; another root's get their own tag."""
    monkeypatch.setattr(output_layout, 'DEFAULT_OUTPUT', tmp_path / 'output')
    real, scratch = ledger_dir(tmp_path / 'output' / 'Mod.esm'), ledger_dir(tmp_path / 'scratch' / 'Mod.esm')
    assert real.name == output_layout.LEDGER and scratch.name.startswith(output_layout.LEDGER + '_')
    assert root_ledger_file(tmp_path / 'output', 'world_extents.json').parent.name == output_layout.LEDGER


def test_manifests_are_listed_from_the_ledger_after_moving_old_ones(tmp_path):
    """`ledger_files` moves every matching file out of the output folder, then lists the ledger."""
    out = tmp_path / 'output' / 'Mod'
    out.mkdir(parents=True)
    (out / 'A.esm.manifest.json').write_text('{}', encoding='utf-8')
    (out / 'A.esm').write_bytes(b'')
    assert [p.name for p in ledger_files(out, '.manifest.json')] == ['A.esm.manifest.json']
    assert sorted(p.name for p in out.iterdir()) == ['A.esm']
