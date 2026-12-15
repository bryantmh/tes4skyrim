"""_meshkit_native kernels against their references: scipy's hull volume, the vertex-cache order PyFFI made, a
per-texel DXT alpha decode.

See: docs/commentary/performance.md#native-mesh-kernels
"""
import os
import subprocess
import sys

import numpy as np
import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from asset_convert import paths
from asset_convert.sources import source_files
from core.native_ext import load_native
from core.subprocess_flags import POPEN_FLAGS

ConvexHull = pytest.importorskip('scipy.spatial').ConvexHull
MESHKIT = load_native('_meshkit_native')


def _scipy_volume(pts):
    """scipy's hull volume, or None where qhull raises."""
    try:
        return ConvexHull(pts).volume
    except Exception:
        return None


@pytest.mark.parametrize('n', [4, 5, 9, 40, 300, 5000])
def test_hull_volume_matches_scipy(n):
    """Random clouds of every size give scipy's volume."""
    rng = np.random.default_rng(n)
    for scale in (1e-3, 1.0, 250.0):
        pts = rng.normal(size=(n, 3)) * scale
        assert MESHKIT.hull_volume(pts) == pytest.approx(_scipy_volume(pts), rel=1e-9)


def test_hull_volume_of_a_cube_with_inner_and_duplicate_points():
    """Points inside the hull or repeated on it change nothing."""
    corners = np.array([[x, y, z] for x in (0, 2) for y in (0, 3) for z in (0, 5)], dtype=float)
    inner = np.random.default_rng(1).uniform(0.1, 1.9, size=(50, 3)) * [1, 1.4, 2.4]
    assert MESHKIT.hull_volume(np.vstack([corners, inner, corners])) == pytest.approx(30.0, rel=1e-12)


def test_flat_or_tiny_clouds_have_no_hull():
    """qhull raises on these; the kernel returns None, so callers skip them alike."""
    rng = np.random.default_rng(2)
    flat = np.c_[rng.normal(size=(30, 2)), np.full(30, 4.0)]
    for pts in (flat, np.zeros((8, 3)), np.ones((3, 3)), np.array([[0, 0, 0], [1, 0, 0], [2, 0, 0], [3, 0, 0.0]])):
        assert MESHKIT.hull_volume(pts) is None
        assert _scipy_volume(pts) is None


def test_near_collinear_triangle_has_no_hull():
    """Three distinct points almost on one line (plus repeats) are flat, as qhull says; the inexact normal of
    the sliver once let a point on the line pass as a fourth vertex."""
    tri = np.array([[-0.06694511538364631, 2.0267532616526696, -0.6319688743453177],
                    [-0.0534699507597248, 1.4800706438191547, -0.6220897968964763],
                    [-0.02019392291047142, 0.13007231236550612, -0.5976941324797703]])
    assert MESHKIT.hull_volume(np.vstack([tri, tri, tri])) is None


def test_thin_slabs_keep_their_volume():
    """A slab 1e-9..1e-3 thick, far from the origin, gives the volume measured with the thin axis stretched."""
    rng = np.random.default_rng(6)
    for k in range(60):
        thick = 10 ** rng.uniform(-9, -3)
        flat = np.c_[rng.normal(size=(200, 2)), rng.normal(size=200) * thick]
        truth = ConvexHull(flat * [1, 1, 1 / thick]).volume * thick
        assert MESHKIT.hull_volume(flat + rng.normal(size=3) * 50) == pytest.approx(truth, rel=1e-6)


def test_quantised_clouds_never_break_the_hull():
    """Grid-snapped clouds (many coplanar and repeated points, the case that broke the face winding) give
    scipy's volume and never raise."""
    rng = np.random.default_rng(7)
    for k in range(400):
        pts = np.round(rng.normal(size=(int(rng.integers(8, 600)), 3)) * 8) / 8 * 10 ** rng.uniform(-3, 2)
        assert MESHKIT.hull_volume(pts) == pytest.approx(_scipy_volume(pts), rel=1e-9)


#: Oblivion meshes whose clutter-hull clouds aborted a mesh worker when new faces were re-oriented.
_ABORTED_MESHES = ('clutter/molds/madnessarmormold.nif', 'dungeons/AyleidRuins/Interior/MS21AyleidStatue01.NIF')


@pytest.mark.parametrize('rel', _ABORTED_MESHES)
def test_meshes_that_aborted_the_hull_convert(tmp_path, rel):
    """Each converts in a child process (an abort would only show as its exit code)."""
    meshes = paths.EXPORT / 'Oblivion.esm' / 'meshes'
    if not source_files.exists(meshes / rel):
        pytest.skip('Oblivion export not present')
    code = ('import sys; sys.path.insert(0, %r); from asset_convert.nif import nif_converter as nc; '
            'nc.convert_nif(%r, %r, src_meshes_dir=%r)' % (ROOT, str(meshes / rel), str(tmp_path / 'out.nif'), str(meshes)))
    result = subprocess.run([sys.executable, '-c', code], capture_output=True, timeout=100, **POPEN_FLAGS)
    assert result.returncode == 0, result.stderr[-500:]


def _canon(tri):
    """A triangle rotated so its smallest index comes first (PyFFI's unique form)."""
    m = tri.index(min(tri))
    return tuple(tri[m:] + tri[:m])


def test_vertex_cache_order_keeps_pyffis_triangles():
    """Each distinct non-degenerate triangle once, rotated to its smallest index (PyFFI's output on this
    grid mesh with duplicates and degenerates, checked against PyFFI 2.2.3 on 2026-12-14)."""
    rng = np.random.default_rng(3)
    grid = [(r * 20 + c, r * 20 + c + 1, (r + 1) * 20 + c) for r in range(19) for c in range(19)]
    grid += [(t[2], t[0], t[1]) for t in grid[:30]] + [(5, 5, 6), (7, 8, 7)]
    tris = [tuple(int(i) for i in t) for t in rng.permutation(grid)]
    ours = MESHKIT.cache_optimized_triangles(tris)
    assert sorted(ours) == sorted({_canon(list(t)) for t in tris if len(set(t)) == 3})
    assert len(ours) == 361


def test_vertex_cache_order_matches_pyffis_doctest():
    """PyFFI's own example, where no tie decides the order."""
    assert MESHKIT.cache_optimized_triangles([(0, 1, 2), (7, 8, 9), (2, 3, 4)]) == [(7, 8, 9), (0, 1, 2), (2, 3, 4)]


def _dxt5_alpha(block):
    """The 16 alpha values of one DXT5 block, decoded texel by texel."""
    a0, a1 = block[0], block[1]
    if a0 > a1:
        pal = [a0, a1] + [((8 - k) * a0 + (k - 1) * a1) // 7 for k in range(2, 8)]
    else:
        pal = [a0, a1] + [((6 - k) * a0 + (k - 1) * a1) // 5 for k in range(2, 6)] + [0, 255]
    bits = int.from_bytes(bytes(block[2:8]), 'little')
    return [pal[(bits >> (3 * t)) & 7] for t in range(16)]


def test_alpha_histograms_match_a_texel_decode():
    """Both formats, both palette modes, an offset start and a block count past the data's end."""
    rng = np.random.default_rng(4)
    data = bytes(rng.integers(0, 256, size=7 + 16 * 300, dtype=np.uint8))
    blocks = [data[7 + 16 * k: 7 + 16 * (k + 1)] for k in range(300)]
    want5 = np.bincount([a for b in blocks for a in _dxt5_alpha(b)], minlength=256)
    want3 = np.bincount([(b[i] >> s & 15) * 17 for b in blocks for i in range(8) for s in (0, 4)], minlength=256)
    assert (MESHKIT.dxt5_alpha_counts(data, 7, 400) == want5).all()
    assert (MESHKIT.dxt3_alpha_counts(data, 7, 300) == want3).all()
    assert MESHKIT.dxt5_alpha_counts(data, len(data), 10).sum() == 0
