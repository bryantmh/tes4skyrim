"""The native head-fit clearance kernels equal the numpy path they replace, bit for bit."""

import numpy as np
from scipy.spatial import cKDTree

from asset_convert.character import head_fit
from core.native_ext import load_native

K = 8


def _head():
    """A lumpy closed surface: a subdivided octahedron pushed out to a bumpy radius."""
    v = [np.array(p, float) for p in ((1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1))]
    tris = [(0, 2, 4), (2, 1, 4), (1, 3, 4), (3, 0, 4), (2, 0, 5), (1, 2, 5), (3, 1, 5), (0, 3, 5)]
    for _ in range(4):
        mids, new = {}, []
        for a, b, c in tris:
            m = []
            for x, y in ((a, b), (b, c), (c, a)):
                key = (min(x, y), max(x, y))
                if key not in mids:
                    mids[key] = len(v)
                    v.append((v[x] + v[y]) / 2)
                m.append(mids[key])
            new += [(a, m[0], m[2]), (m[0], b, m[1]), (m[2], m[1], c), (m[0], m[1], m[2])]
        tris = new
    V = np.array(v)
    V /= np.linalg.norm(V, axis=1, keepdims=True)
    V *= (6.0 + 0.4 * np.sin(3 * V[:, 0]) * np.cos(2 * V[:, 1]))[:, None]
    return V, np.array(tris, dtype=np.int64)


def _numpy_clearance(P, V, T, tree):
    """The numpy signed clearance head_fit used before the kernel: (distance, nearest triangle)."""
    _, tri = tree.query(P, k=K)
    tn = head_fit._tri_normals(V, T)
    cp = head_fit._closest_point_on_triangles(P[:, None, :], V[T[tri, 0]], V[T[tri, 1]], V[T[tri, 2]])
    best = np.argmin(np.linalg.norm(P[:, None, :] - cp, axis=2), axis=1)
    r = np.arange(len(P))
    off = P - cp[r, best]
    sgn = np.where(np.einsum('pi,pi->p', off, tn[tri[r, best]]) >= 0, 1.0, -1.0)
    return sgn * np.linalg.norm(off, axis=1), tri[r, best]


def _hair(V, rng):
    """Hair-like triangles hovering in and out of the surface, sharing corners."""
    pts = V[rng.choice(len(V), 400)] * rng.uniform(0.9, 1.1, (400, 1)) + rng.normal(0, 0.05, (400, 3))
    tris = np.array([rng.choice(400, 3, replace=False) for _ in range(600)], dtype=np.int64)
    near = np.linalg.norm(pts[tris[:, 0]] - pts[tris[:, 1]], axis=1) < 2.5
    return pts, tris[near]


def test_signed_clearance_matches_numpy():
    """Every distance and nearest triangle is identical to the numpy path's."""
    V, T = _head()
    rng = np.random.default_rng(7)
    P = V[rng.choice(len(V), 5000)] * rng.uniform(0.8, 1.2, (5000, 1))
    tree = cKDTree(V[T].mean(axis=1))
    want, want_tri = _numpy_clearance(P, V, T, tree)
    _, tri = tree.query(P, k=K)
    got, got_tri = load_native('_headfit_native').signed_clearance(P, V, T, tri, head_fit._tri_normals(V, T))
    assert np.array_equal(want.view(np.int64), got.view(np.int64))
    assert np.array_equal(want_tri, got_tri)


def test_tri_clearance_matches_sampled_numpy():
    """Each hair triangle's least clearance over its samples equals the numpy path's."""
    V, T = _head()
    pts, tris = _hair(V, np.random.default_rng(3))
    bw = head_fit._TRI_SAMPLES
    samples = (pts[tris[:, 0]][:, None, :] * bw[None, :, 0, None]
               + pts[tris[:, 1]][:, None, :] * bw[None, :, 1, None]
               + pts[tris[:, 2]][:, None, :] * bw[None, :, 2, None])
    cent = np.ascontiguousarray(V[T].mean(axis=1))
    want = _numpy_clearance(samples.reshape(-1, 3), V, T, cKDTree(cent))[0].reshape(len(tris), -1).min(axis=1)
    got = head_fit._tri_clearance(pts, tris, V, T, cent)
    assert np.array_equal(want.view(np.int64), got.view(np.int64))
