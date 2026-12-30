"""The LOD mod never holds a texture at a path Skyrim ships.

See: docs/commentary/asset_convert_terrain.md#never-over-skyrims-textures
"""
import pytest

from asset_convert.lod import lod_gen

SKYRIMS = {'textures/landscape/dirt02_n.dds', 'textures/default_n.dds'}


@pytest.fixture(autouse=True)
def skyrim(monkeypatch):
    """A Skyrim that ships two normal maps."""
    monkeypatch.setattr(lod_gen.skyrim_assets, 'has_asset', lambda rel: rel.replace(chr(92), '/') in SKYRIMS)


def _files(root):
    """Every file under `root`, relative."""
    return {f.relative_to(root).as_posix() for f in root.rglob('*') if f.is_file()}


def test_only_textures_skyrim_lacks_are_written(tmp_path):
    """A tile naming Skyrim's normal and one of ours gets ours only."""
    tiles, textures = tmp_path / 'tiles', tmp_path / 'textures'
    tiles.mkdir()
    names = ('landscape/dirt02_n.dds', 'tes4/rock_n.dds')
    (tiles / 'a.4.0.0.bto').write_bytes(bytes(1).join(b'data/textures/' + n.encode() for n in names))
    lod_gen._fill_missing_lod_textures(tiles, textures)
    assert _files(textures) == {'tes4/rock_n.dds'}


def test_an_older_builds_copies_are_removed(tmp_path):
    """Files over Skyrim's go; ours and the terrain tiles stay."""
    for name in ('default_n.dds', 'landscape/dirt02_n.dds', 'tes4/rock_n.dds', 'terrain/w/w.4.0.0.dds'):
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_bytes(b'x')
    assert sorted(lod_gen.drop_skyrim_textures(tmp_path)) == ['default_n.dds', 'landscape/dirt02_n.dds']
    assert _files(tmp_path) == {'tes4/rock_n.dds', 'terrain/w/w.4.0.0.dds'}
