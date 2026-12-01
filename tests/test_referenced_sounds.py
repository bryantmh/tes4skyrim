"""Sounds a plugin names that its own archives lack."""

from asset_convert.sources.referenced_sounds import missing_sounds


def test_missing_files_and_folders(tmp_path):
    """A named file or variant folder with nothing on disk is missing; present ones are not."""
    (tmp_path / 'fx' / 'ui').mkdir(parents=True)
    (tmp_path / 'fx' / 'ui' / 'here.wav').write_bytes(b'')
    (tmp_path / 'fx' / 'full').mkdir()
    (tmp_path / 'fx' / 'full' / 'a.wav').write_bytes(b'')
    (tmp_path / 'fx' / 'empty').mkdir()
    names = ['fx\\ui\\here.wav', 'fx\\ui\\Gone.wav', 'fx\\full\\', 'fx\\empty\\', 'fx\\absent']
    assert missing_sounds(tmp_path, names) == {'sound\\fx\\ui\\gone.wav', 'sound\\fx\\empty', 'sound\\fx\\absent'}
