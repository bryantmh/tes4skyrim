"""Files written straight for the pack: read back like loose files, packed into the same archive bytes.

See: docs/commentary/asset_convert_bsa.md#straight-to-archive
"""
import io
import random
import struct

import pytest
from PIL import Image

from asset_convert.sources import bsa_pack, bsa_write, output_files
from asset_convert.sources.bsa_extract import iter_bsa
from asset_convert.texture import texture_repair

FILES = {
    'meshes/clutter/bowl.nif': 3000,
    'meshes/actors/rat/skeleton.nif': 5000,
    'textures/clutter/bowl.dds': 6000,
    'sound/fx/door.wav': 4000,
    'sound/voice/mod.esm/maleeven/q_t_00001234_1.fuz': 2500,
    'scripts/foo.pex': 700,
}


def _body(size: int, seed: int) -> bytes:
    """Part-repetitive, part-random bytes, so they compress and differ per seed."""
    rng = random.Random(seed)
    body = bytes(rng.randrange(256) for _ in range(size // 4)) * 3
    return body + bytes(size - len(body))


def _pack(root):
    """Run the pack on a folder; its results."""
    results = {'packed': [], 'kept': [], 'skipped': [], 'errors': []}
    bsa_pack._pack(root, 'Mod', bsa_pack.BSA_SIZE_LIMIT, results)
    return results


def _archive_bytes(root) -> dict:
    """{archive name: file bytes} of every archive in the folder."""
    return {p.name: p.read_bytes() for p in sorted(root.glob('*.bsa'))}


@pytest.fixture
def straight(tmp_path, monkeypatch):
    """(loose folder, straight folder): the same files written loose and through `write_output`."""
    loose, direct = tmp_path / 'a' / 'Mod', tmp_path / 'b' / 'Mod'
    monkeypatch.setenv(output_files.PENDING_ENV, str(direct))
    for i, (rel, size) in enumerate(FILES.items()):
        data = _body(size, i)
        (loose / rel).parent.mkdir(parents=True, exist_ok=True)
        (loose / rel).write_bytes(data)
        output_files.write_output(direct / rel, data)
    yield loose, direct
    output_files.close_pending()
    output_files.forget()


def test_a_straight_file_reads_like_a_loose_one(straight):
    """Before any pack, a pending file exists, reads back, lists under its folder and is not on disk."""
    _loose, direct = straight
    path = direct / 'meshes' / 'clutter' / 'bowl.nif'
    assert not path.is_file()
    assert output_files.exists(path) and output_files.read_bytes(path) == _body(3000, 0)
    assert 'bowl.nif' in output_files.files_under(direct / 'meshes' / 'clutter')
    assert output_files.is_dir(direct / 'meshes' / 'actors')


def test_straight_files_pack_into_the_same_archive_bytes(straight):
    """The archives of the straight folder equal, byte for byte, those packed from loose copies."""
    loose, direct = straight
    _pack(loose)
    _pack(direct)
    assert _archive_bytes(direct) == _archive_bytes(loose) != {}
    assert not (direct / output_files.PENDING_DIR).exists()


def test_the_latest_write_wins_and_a_removal_drops_the_archived_file(straight):
    """A second write replaces the first; a discard after a pack keeps the file out of the next pack."""
    _loose, direct = straight
    rel = 'sound/fx/door.wav'
    output_files.write_output(direct / rel, b'second')
    _pack(direct)
    contents = {p: d for bsa in direct.glob('*.bsa') for p, d in iter_bsa(bsa)}
    assert contents[bsa_write.archive_path(rel)] == b'second'
    output_files.forget()
    assert output_files.discard(direct / 'scripts' / 'foo.pex')
    _pack(direct)
    contents = {p: d for bsa in direct.glob('*.bsa') for p, d in iter_bsa(bsa)}
    assert 'scripts\\foo.pex' not in contents and bsa_write.archive_path(rel) in contents


def test_a_loose_file_written_later_wins_and_loose_only_folders_stay_loose(straight):
    """A loose copy beats an older pending write; SKSE files are written loose."""
    _loose, direct = straight
    (direct / 'sound' / 'fx').mkdir(parents=True)
    (direct / 'sound' / 'fx' / 'door.wav').write_bytes(b'loose')
    output_files.write_output(direct / 'SKSE' / 'x.json', b'{}')
    assert (direct / 'SKSE' / 'x.json').read_bytes() == b'{}'
    _pack(direct)
    contents = {p: d for bsa in direct.glob('*.bsa') for p, d in iter_bsa(bsa)}
    assert contents['sound\\fx\\door.wav'] == b'loose'


def test_a_texture_the_archives_leave_out_is_written_loose_and_kept(straight):
    """A FaceGen texture the prune keeps out of the archives is written loose, and the pack leaves it there."""
    _loose, direct = straight
    face = direct / 'textures' / 'tes4' / 'faces' / 'mod.esm' / '00000882_0.dds'
    output_files.write_output(face, b'face')
    assert face.read_bytes() == b'face'
    _pack(direct)
    assert face.read_bytes() == b'face'
    contents = {p for bsa in direct.glob('*.bsa') for p, _d in iter_bsa(bsa)}
    assert bsa_write.archive_path('textures/tes4/faces/mod.esm/00000882_0.dds') not in contents


def test_a_folder_without_its_plugin_gets_its_pending_files_loose(straight, monkeypatch):
    """With no plugin to name the archives, the pack writes every pending file to its loose path."""
    _loose, direct = straight
    monkeypatch.setattr(bsa_pack, '_out_root', lambda *_a: direct)
    monkeypatch.setattr(bsa_pack, 'archive_stem', lambda *_a: 'Mod')
    monkeypatch.setattr(bsa_pack, '_stale_stems', lambda *_a: [])
    results = bsa_pack.pack_bsas('Mod', output_dir=str(direct.parent))
    assert results['skipped']
    assert (direct / 'textures' / 'clutter' / 'bowl.dds').read_bytes() == _body(6000, 2)
    assert not (direct / output_files.PENDING_DIR).exists()


def test_a_raw_file_first_in_its_chunk_packs(tmp_path, monkeypatch):
    """A raw payload at byte 0 of a chunk is a span, not a whole file whose size changed."""
    root = tmp_path / 'Mod'
    monkeypatch.setenv(output_files.PENDING_ENV, str(root))
    try:
        output_files.write_output(root / 'sound' / 'fx' / 'a.wav', b'first')
        output_files.write_output(root / 'sound' / 'fx' / 'b.wav', b'second')
        assert _pack(root)['errors'] == []
        contents = {p: d for bsa in root.glob('*.bsa') for p, d in iter_bsa(bsa)}
        assert contents == {bsa_write.archive_path('sound/fx/a.wav'): b'first',
                            bsa_write.archive_path('sound/fx/b.wav'): b'second'}
    finally:
        output_files.close_pending()
        output_files.forget()


def _texture_sources(src) -> list:
    """A DXT1 normal map and a .tga with no .dds twin under `src`; their (source, rel) pairs."""
    hdr = bytearray(128)
    hdr[:4] = b'DDS '
    struct.pack_into('<7I', hdr, 4, 124, 0x1007, 4, 4, 8, 0, 1)
    struct.pack_into('<II', hdr, 76, 32, 0x4)
    hdr[84:88] = b'DXT1'
    tga = io.BytesIO()
    Image.new('RGBA', (4, 4), (200, 100, 50, 255)).save(tga, 'TGA')
    files = {'wall_n.dds': bytes(hdr) + struct.pack('<HHI', 0xF800, 0x001F, 0), 'sign.tga': tga.getvalue()}
    src.mkdir(parents=True)
    for name, data in files.items():
        (src / name).write_bytes(data)
    return [(str(src / name), name) for name in files]


def test_textures_written_straight_equal_the_loose_repair(tmp_path, monkeypatch):
    """The texture copy writes the same repaired bytes straight as loose, the .tga's new .dds included."""
    sources = _texture_sources(tmp_path / 'src')
    loose, direct = tmp_path / 'a' / 'textures' / 'tes4', tmp_path / 'b' / 'textures' / 'tes4'
    texture_repair.copy_repaired([(s, loose / rel) for s, rel in sources], loose, {})
    monkeypatch.setenv(output_files.PENDING_ENV, str(tmp_path / 'b'))
    try:
        texture_repair.copy_repaired([(s, direct / rel) for s, rel in sources], direct, {})
        assert not (direct / 'sign.dds').is_file()
        for name in ('wall_n.dds', 'sign.tga', 'sign.dds'):
            assert output_files.read_bytes(direct / name) == (loose / name).read_bytes()
        assert (loose / 'wall_n.dds').read_bytes()[84:88] == b'DXT5'
    finally:
        output_files.close_pending()
        output_files.forget()


def test_a_failed_pack_keeps_the_previous_archives(straight, monkeypatch):
    """An archive write that fails leaves every archive of the last good pack, and no half-written one."""
    _loose, direct = straight
    _pack(direct)
    good = _archive_bytes(direct)
    output_files.write_output(direct / 'sound' / 'fx' / 'new.wav', b'new')

    def fail(dest, _items):
        """Leave a half-written archive, then fail."""
        dest.write_bytes(b'half')
        raise OSError('disk full')
    monkeypatch.setattr(bsa_pack, 'write_bsa', fail)
    monkeypatch.setattr(bsa_pack, '_out_root', lambda *_a: direct)
    monkeypatch.setattr(bsa_pack, 'archive_stem', lambda *_a: 'Mod')
    monkeypatch.setattr(bsa_pack, '_stale_stems', lambda *_a: [])
    (direct / 'Mod.esp').write_bytes(b'TES4')
    results = bsa_pack.pack_bsas('Mod.esp', output_dir=str(direct.parent))
    assert results['errors'] and _archive_bytes(direct) == good
    assert not list(direct.glob('*.bsa.tmp'))
