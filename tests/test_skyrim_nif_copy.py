"""A source NIF already in Skyrim format ships unchanged except its texture paths, which take the namespace.

See: docs/commentary/asset_convert_texture.md#already-skyrim-meshes
"""
import pytest

from asset_convert.game_paths import current_namespace, set_namespace
from asset_convert.nif import nif_converter as nc
from asset_convert.texture.texture_prune import texture_refs_in
from asset_convert.nif.nifcore import NifFormat


@pytest.fixture
def falloutnv_namespace():
    """Run the test under the falloutnv namespace, then restore the previous one."""
    before = current_namespace()
    set_namespace('falloutnv')
    yield
    set_namespace(before)


def _skyrim_nif(path, textures):
    """Write a 20.2.0.7 / 12 / 83 NIF: one shape whose lighting shader names `textures`."""
    tex_set = NifFormat.BSShaderTextureSet()
    tex_set.num_textures = 9
    tex_set.textures.update_size()
    for i, tex in enumerate(textures):
        tex_set.textures[i] = tex
    shader = NifFormat.BSLightingShaderProperty()
    shader.texture_set = tex_set
    shape = NifFormat.NiTriShape()
    shape.bs_properties[0] = shader
    root = NifFormat.NiNode()
    root.add_child(shape)
    data = NifFormat.Data()
    data.version, data.user_version, data.user_version_2 = 0x14020007, 12, 83
    data.header.endian_type = 1
    data.roots = [root]
    with open(path, 'wb') as fh:
        data.write(fh)


def test_already_skyrim_nif_gets_namespaced_texture_paths(tmp_path, falloutnv_namespace):
    """The authored `textures\\dyndolod\\x.dds` must become the path the texture ships under."""
    src, dst = tmp_path / 'rock_lod.nif', tmp_path / 'out' / 'rock_lod.nif'
    _skyrim_nif(src, [b'textures\\dyndolod\\rock_d.dds', b'textures\\dyndolod\\rock_d_n.dds'])

    result = nc.convert_nif(str(src), str(dst))

    assert result['copied'] and not result['error'], result
    assert sorted(texture_refs_in(dst.read_bytes())) == [
        b'Textures\\falloutnv\\dyndolod\\rock_d.dds', b'Textures\\falloutnv\\dyndolod\\rock_d_n.dds']
    assert result['textures'] == {'falloutnv/dyndolod/rock_d.dds', 'falloutnv/dyndolod/rock_d_n.dds'}
