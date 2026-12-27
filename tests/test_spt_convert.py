"""SpeedTree (.spt) to Skyrim NIF: the parser, the native generator, the NIF builder and the TREE importer.

Tests on real trees run when the Oblivion export is there.
"""
import hashlib
import struct
from pathlib import Path

import numpy as np
import pytest

from asset_convert.nif.nifcore import NifFormat
from asset_convert.sources import source_files
from asset_convert.speedtree import spt_converter, spt_geometry, spt_solid
from asset_convert.speedtree.spt_converter import convert_one, load_tree_manifest, tex_index
from asset_convert.speedtree.spt_native import SPLINES, EngineTree, generate
from asset_convert.speedtree.spt_parser import BezierSpline, LeafMap, LevelParams, SptParseError, SptTree, parse_spt
from tes5_import.record_types.items import convert_TREE

_EXPORT = Path('export/Oblivion.esm/trees')
_HAVE_EXPORT = bool(source_files.relative_paths(_EXPORT, '.spt'))


# ---------------------------------------------------------------------------
# Parser
# ---------------------------------------------------------------------------

@pytest.mark.skipif(not _HAVE_EXPORT, reason='Oblivion tree export unavailable')
class TestParser:
    def test_all_spts_parse_completely(self):
        """Every exported tree parses to its last byte, with the levels it declares."""
        files = [_EXPORT / rel for rel in source_files.relative_paths(_EXPORT, '.spt')]
        assert len(files) > 50
        for p in files:
            t = parse_spt(p)
            assert t.version == '__IdvSpt_02_'
            assert t.num_levels >= 2
            assert len(t.levels) == t.num_levels
            assert t.size > 0
            assert t.bark_texture

    def test_known_tree_values(self):
        """The oak's and the willow's authored values; willow leaves store gravity 90, straight down."""
        oak = _EXPORT / 'treeenglishoakforestsu.spt'
        if not source_files.exists(oak):
            pytest.skip('oak sample missing')
        t = parse_spt(oak)
        assert t.size == 200.0
        assert t.num_levels == 4
        assert t.levels[0].gravity.lo == 1.0
        assert t.leaf_maps
        assert t.leaf_quads

        willow = _EXPORT / 'treeweepingwillowsu.spt'
        if source_files.exists(willow):
            w = parse_spt(willow)
            assert w.levels[-1].gravity.lo == 90.0
            assert w.levels[1].gravity.hi == 4.0

    def test_bad_data_raises(self):
        """A file that is no .spt is refused."""
        with pytest.raises(SptParseError):
            parse_spt(Path(__file__))


def test_a_spline_string_gives_its_range_and_points():
    """The header is lo, hi and variance; each point has five values."""
    curve = BezierSpline.parse('BezierSpline 10 20 0.5 { 2  0 1 1 0 0.1  1 0 1 0 0.2 }')
    assert (curve.lo, curve.hi, curve.variance) == (10.0, 20.0, 0.5)
    assert curve.points == [(0.0, 1.0, 1.0, 0.0, 0.1), (1.0, 0.0, 1.0, 0.0, 0.2)]


# ---------------------------------------------------------------------------
# Native generator
# ---------------------------------------------------------------------------

#: (stem, digest of the .spt, seed) -> digest of the geometry Oblivion.exe itself built from it.
_ENGINE_TREES = {
    ('dbush03', '53b3da1cf4fc', 301409): '4eb489fbde0a76b71263daf5501755df9b23221e',
    ('dtree01', 'c7e4994afd5e', 581987): '3ac44d28ef8ea44dd2dd661dd8bac9bf4b4b56ce',
    ('treecottonwoodsu', 'b2e941e28056', 1): '9ba6c6f01af5d4aa2971be29174e787aa8bc24dd',
    ('treecpsnowgum', 'ab7b69cc64be', 552389): 'e584198af5c67803768f15c8d4d7c8b904c03545',
    ('treedogwoodsu', '0744b6d32756', 108967): 'd8f96d8e8ce9422eca06a5ab089043a4e397d85f',
    ('treeenglishoakforestsu', '4ab5c841d855', 231828): '16784d745ae71f9d8ccafe42cd9f11aeb93ad221',
    ('treeginkgo', 'fbb88ca35304', 552389): '0d9b62be9aa95a22665fc4709d91e6800ac75a75',
}


def _digest(raw: EngineTree) -> str:
    """A digest of every generated array, bit for bit."""
    arrays = (raw.coords, raw.normals, raw.uvs, *(s.astype(np.uint32) for s in raw.strips), raw.leaf_centers)
    return hashlib.sha1(b''.join(a.tobytes() for a in arrays)).hexdigest()


@pytest.mark.parametrize('stem, source, seed', _ENGINE_TREES)
def test_the_generator_matches_oblivion_bit_for_bit(stem, source, seed):
    """Positions, normals, texture coordinates, strips and leaves equal the ones Oblivion.exe built."""
    spt = _EXPORT / f'{stem}.spt'
    if not source_files.exists(spt) or not hashlib.sha1(source_files.read_bytes(spt)).hexdigest().startswith(source):
        pytest.skip(f'the export has no vanilla {stem}.spt')
    assert _digest(generate(parse_spt(spt), seed)) == _ENGINE_TREES[stem, source, seed]


def _flat(value: float) -> BezierSpline:
    """A curve that is `value` everywhere."""
    return BezierSpline(value, value, 0.0, [(0.0, 1.0, 1.0, 0.0, 0.1), (1.0, 1.0, 1.0, 0.0, 0.1)])


def _level(**given) -> LevelParams:
    """A level whose curves are all 0 but those `given`."""
    return LevelParams(**{**{name: _flat(0.0) for name in SPLINES}, **given})


def _pole() -> SptTree:
    """A straight trunk 5 tall and 1 thick, bare up to half its height, with 5 leaves above."""
    trunk = _level(length=_flat(0.5), radius=_flat(0.1), radius_profile=_flat(1.0), start_angle=_flat(-90.0),
                   cross_segments=8, length_segments=4, child_first=0.5, child_last=1.0, child_freq=10.0)
    return SptTree(seed=7, size=10.0, levels=[trunk, _level()], leaf_maps=[LeafMap(texture='leaf.tga')])


def test_a_synthetic_trunk_has_the_authored_size():
    """Rings, strips, leaf count and bare trunk follow from the parameters alone."""
    raw = generate(_pole(), 7)
    assert raw.coords.shape == (5 * 9, 3) and [len(s) for s in raw.strips] == [4 * 20]
    assert np.allclose(np.hypot(raw.coords[:, 0], raw.coords[:, 1]), 1.0, atol=1e-5)
    assert raw.coords[:, 2].max() == pytest.approx(5.0, abs=1e-5)
    assert len(raw.leaf_centers) == 5 and raw.leaf_centers[:, 2].min() > 2.0
    assert raw.clear_trunk == pytest.approx(2.5)


def test_seed_1_is_the_seed_of_the_spt():
    """Seed 1 means "keep the .spt's own", as in the engine; another seed moves the leaves."""
    own, one, other = (generate(_pole(), seed).leaf_centers for seed in (7, 1, 8))
    assert np.array_equal(own, one) and not np.array_equal(own, other)


# ---------------------------------------------------------------------------
# World geometry
# ---------------------------------------------------------------------------

def test_strips_drop_degenerates_and_alternate_winding():
    """A repeated index joins strips without making a triangle; every other triangle is flipped."""
    assert spt_geometry.strips_to_triangles([np.array([0, 1, 2, 3])]).tolist() == [[0, 1, 2], [1, 3, 2]]
    assert len(spt_geometry.strips_to_triangles([np.array([0, 1, 2, 2, 2, 3, 4, 5])])) == 3


def test_uv_offsets_go_per_island():
    """Each connected part loses its own whole tiles and keeps its fractions."""
    uvs = np.array([(5.25, -3.5), (6.0, -3.0), (5.5, -2.0), (0.5, 90.25), (1.5, 91.0), (0.75, 92.0)], np.float32)
    out = spt_geometry.rebase_uvs(uvs, np.array([(0, 1, 2), (3, 4, 5)]))
    assert out.tolist() == [[0.25, 0.5], [1.0, 1.0], [0.5, 2.0], [0.5, 0.25], [1.5, 1.0], [0.75, 2.0]]


@pytest.mark.skipif(not _HAVE_EXPORT, reason='Oblivion tree export unavailable')
class TestTreeGeometry:
    """Real trees in world units."""

    def test_bark_faces_outward(self):
        """Triangles wind the way the vertex normals point, or the trunk shows only from inside."""
        geo = spt_geometry.build_tree(parse_spt(_EXPORT / 'treeenglishoakforestsu.spt'))
        a, b, c = (geo.bark_verts[geo.bark_tris[:, k]] for k in range(3))
        votes = np.einsum('ij,ij->i', np.cross(b - a, c - a), geo.bark_normals[geo.bark_tris].sum(1))
        assert (votes > 0).mean() > 0.8
        assert geo.collision_verts and geo.leaf_groups

    def test_the_flared_trunk_base_is_repaired(self):
        """The cottonwood's strips skip its flare: the repair winds like the bark and joins nothing distant."""
        raw = generate(parse_spt(_EXPORT / 'treecottonwoodsu.spt'), 301409)
        orphan = spt_geometry.orphan_ring_triangles(raw.coords, raw.strips, raw.normals)
        assert orphan.min() < 168
        corners = raw.coords[orphan]
        face = np.cross(corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0])
        assert (np.einsum('ij,ij->i', face, raw.normals[orphan].sum(1)) > 0).mean() > 0.95
        span = np.linalg.norm(raw.coords.max(0) - raw.coords.min(0))
        assert np.linalg.norm(corners - np.roll(corners, 1, axis=1), axis=2).max() <= 0.1001 * span

    def test_a_bare_tree_has_no_leaves(self):
        """dtree01's leaf level grows nothing, so it keeps its bark and ships no leaf cards."""
        geo = spt_geometry.build_tree(parse_spt(_EXPORT / 'dtree01.spt'), 581987)
        assert geo.leaf_groups == [] and len(geo.bark_tris) > 0


# ---------------------------------------------------------------------------
# Which trees are solid
# ---------------------------------------------------------------------------

def test_solid_needs_a_clear_trunk_over_64(tmp_path):
    """Exactly 64 is not enough; the tree's own collision NIF always is."""
    spt = tmp_path / 'trees' / 'oak.spt'
    assert not spt_solid.is_solid(spt, 64.0)
    assert spt_solid.is_solid(spt, 64.1)
    own = tmp_path / 'meshes' / 'trees' / 'oak.nif'
    own.parent.mkdir(parents=True)
    own.write_bytes(b'nif')
    assert spt_solid.is_solid(spt, 0.0)


# ---------------------------------------------------------------------------
# NIF builder
# ---------------------------------------------------------------------------

@pytest.mark.skipif(not _HAVE_EXPORT,
                    reason='export or pyffi unavailable')
class TestNifBuilder:
    def _nif(self, stem, tmp_path):
        """The converted tree, read back."""
        tex = tex_index(Path('export/Oblivion.esm/textures/trees'))
        out = tmp_path / f'{stem}.nif'
        assert convert_one(_EXPORT / f'{stem}.spt', out, tex_idx=tex, name=stem)
        data = NifFormat.Data()
        with open(out, 'rb') as f:
            data.read(f)
        return data

    def test_flora_root_structure(self, tmp_path):
        """A solid tree is a leaf-anim root with static BSXFlags and collision."""
        data = self._nif('treeenglishoakforestsu', tmp_path)
        root = data.roots[0]
        assert isinstance(root, NifFormat.BSLeafAnimNode)
        bsx = [e for e in root.extra_data_list
               if isinstance(e, NifFormat.BSXFlags)]
        assert bsx and bsx[0].integer_data == 130
        assert root.collision_object is not None

    def test_collision_is_cms_on_root(self, tmp_path):
        """Collision is a static compressed mesh targeting the root."""
        data = self._nif('treeenglishoakforestsu', tmp_path)
        root = data.roots[0]
        body = root.collision_object.body
        shape = body.shape
        assert isinstance(shape, NifFormat.bhkMoppBvTreeShape)
        cms = shape.shape
        assert isinstance(cms, NifFormat.bhkCompressedMeshShape)
        assert cms.target is root
        assert body.__class__ is NifFormat.bhkRigidBody
        assert body.motion_system == 5

    @pytest.mark.parametrize('stem', ['shrubvinemaplesu', 'shrubeuonymussu', 'treeenglishoaksaplingsu'])
    def test_short_clear_trunk_is_not_solid(self, stem, tmp_path):
        """A plant whose bare trunk is 64 units or less has neither collision nor BSXFlags."""
        root = self._nif(stem, tmp_path).roots[0]
        assert root.collision_object is None
        assert not [e for e in root.extra_data_list if isinstance(e, NifFormat.BSXFlags)]

    def test_own_collision_nif_keeps_a_tree_solid(self, tmp_path):
        """The cottonwood branches from its base but ships Meshes/Trees/TreeCottonWoodSU.NIF."""
        assert self._nif('treecottonwoodsu', tmp_path).roots[0].collision_object is not None

    def test_leaf_shader_flags(self, tmp_path):
        """Leaves sway, show both sides and are alpha tested; a zero uv scale would hide them."""
        data = self._nif('treeenglishoakforestsu', tmp_path)
        for b in data.roots[0].tree():
            if isinstance(b, NifFormat.NiTriShape) and b'Leaves' in b.name:
                sh = b.bs_properties[0]
                f1, f2 = sh.shader_flags_1, sh.shader_flags_2
                assert f2.slsf_2_tree_anim
                assert f2.slsf_2_double_sided
                assert f2.slsf_2_vertex_colors
                assert f1.slsf_1_vertex_alpha
                assert sh.uv_scale.u == 1.0 and sh.uv_scale.v == 1.0
                assert b.bs_properties[1] is not None
                return
        pytest.fail('no leaf shape found')

    def test_bark_has_tangents(self, tmp_path):
        """Bark carries a real tangent space."""
        data = self._nif('shrubdeadbush', tmp_path)
        for b in data.roots[0].tree():
            if isinstance(b, NifFormat.NiTriShapeData):
                assert b.extra_vectors_flags == 16
                t = np.array([[v.x, v.y, v.z] for v in b.tangents[:20]])
                assert np.linalg.norm(t, axis=1).mean() > 0.5
                return


# ---------------------------------------------------------------------------
# TREE record importer
# ---------------------------------------------------------------------------

class TestTreeRecordImport:
    def _rec(self, **kw):
        """A TREE export record."""
        base = {'Signature': 'TREE', 'FormID': '0001F392', 'RecordFlags': '0',
                'EditorID': 'Mbush16', 'Model.MODL': '\\Dbush16.spt',
                'BNAM.BillboardWidth': '270.0', 'BNAM.BillboardHeight': '270.0'}
        base.update(kw)
        return base

    def _subs(self, data):
        """{signature: payload} of a converted record."""
        p, out = 24, {}
        while p < len(data) - 6:
            sig = data[p:p + 4]
            sz = struct.unpack_from('<H', data, p + 4)[0]
            p += 6
            out[sig] = data[p:p + sz]
            p += sz
        return out

    def test_modl_uses_editorid(self):
        """The model is named by the record, not the .spt."""
        subs = self._subs(convert_TREE(self._rec()))
        assert subs[b'MODL'].rstrip(b'\x00') == b'tes4\\speedtrees\\mbush16.nif'

    def test_obnd_from_billboard(self):
        """Object bounds come from the billboard's size."""
        subs = self._subs(convert_TREE(self._rec()))
        assert b'OBND' in subs and len(subs[b'OBND']) == 12
        x1, y1, z1, x2, y2, z2 = struct.unpack('<6h', subs[b'OBND'])
        assert x2 == 135 and z2 == 270 and z1 == 0

    def test_cnam_and_pfpc_present(self):
        """The 12 wind floats and the empty harvest chances are written."""
        subs = self._subs(convert_TREE(self._rec()))
        assert len(subs[b'CNAM']) == 48
        assert subs[b'PFPC'] == b'\x00\x00\x00\x00'


def test_an_unseeded_record_converts_with_the_spt_seed(tmp_path):
    """A TREE record without a seed (Oblivion rolls one per session) gets None, the .spt's own seed."""
    rec = '---RECORD_BEGIN---\nEditorID=%s\nModel.MODL=\\\\Tree.spt\n%s---RECORD_END---\n'
    (tmp_path / 'TREE.txt').write_text(rec % ('Bare', '') + rec % ('Zero', 'Seed[0]=0\n')
                                       + rec % ('Set', 'Seed[0]=77\n'), encoding='utf-8')
    assert load_tree_manifest(tmp_path)['tree'] == [('Bare', '', None), ('Zero', '', None), ('Set', '', 77)]


@pytest.mark.parametrize('count, tris', [(79296, np.arange(79296).reshape(-1, 3)),
                                         (100, np.arange(210000).reshape(-1, 3) % 100)])
def test_a_shape_over_the_16_bit_limit_is_cut_and_loses_nothing(count, tris):
    """TamRes' valenwoodtree01 failed at 79,296: too many corners, or too many triangles, make two whole shapes."""
    verts = np.random.default_rng(1).random((count, 3))
    shapes = spt_converter.make_shapes(b'T', verts, verts, verts[:, :2], np.ones((count, 4)), tris, 'a.dds')
    assert len(shapes) == 2 and all(max(s.data.num_vertices, s.data.num_triangles) <= 0xFFFF for s in shapes)
    pieces = spt_converter.split_shape(tris)
    assert np.array_equal(np.concatenate([used[faces] for used, faces in pieces]), tris)
