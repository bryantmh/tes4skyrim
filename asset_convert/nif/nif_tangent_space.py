"""Vectorised ``NiTriBasedGeom.update_tangent_space``.

PyFFI's per-vertex Python loop reformulated in numpy with PyFFI's fallbacks; a
vertex no usable triangle reaches gets the fallback pair (PyFFI computed it but
never stored it, leaving zero vectors).

See: docs/commentary/asset_convert_nif_core.md#vectorised-tangent-space
"""

import numpy as np

#: The extra data name PyFFI stores tangent space under.
TANGENT_EXTRA_NAME = b'Tangent space (binormal & tangent vectors)'


def _quantise(a, factor):
    """PyFFI float_to_int semantics: round half away from zero, NaN -> 0."""
    scaled = a * factor
    out = np.where(np.isfinite(scaled), np.trunc(np.abs(scaled) + 0.5) * np.sign(scaled), 0.0)
    return out.astype(np.int64)


def _geometry(data):
    """(vertices, normals, uvs, triangles) as arrays, or None without normals, vertices or matching arrays."""
    if not data.uv_sets or not data.has_normals or not data.num_vertices:
        return None
    n_v = data.num_vertices
    verts = np.array([(v.x, v.y, v.z) for v in data.vertices], dtype=np.float64)
    norms = np.array([(v.x, v.y, v.z) for v in data.normals], dtype=np.float64)
    uvs = np.array([(v.u, v.v) for v in data.uv_sets[0]], dtype=np.float64)
    if len(verts) != n_v or len(norms) != n_v or len(uvs) != n_v:
        return None
    return verts, norms, uvs, np.array(data.get_triangles(), dtype=np.int64).reshape(-1, 3)


def _triangle_dirs(verts, uvs, tris, h_index):
    """Unit s/t directions of each live triangle and the merged vertex each corner adds to."""
    i1, i2, i3 = tris[:, 0], tris[:, 1], tris[:, 2]
    h1, h2, h3 = h_index[i1], h_index[i2], h_index[i3]
    live = (h1 != h2) & (h2 != h3) & (h3 != h1)
    if not live.any():
        return None
    i1, i2, i3, h1, h2, h3 = i1[live], i2[live], i3[live], h1[live], h2[live], h3[live]
    d_v2, d_v3 = verts[i2] - verts[i1], verts[i3] - verts[i1]
    d_w2, d_w3 = uvs[i2] - uvs[i1], uvs[i3] - uvs[i1]
    r = d_w2[:, 0] * d_w3[:, 1] - d_w3[:, 0] * d_w2[:, 1]
    r_sign = np.where(r >= 0, 1.0, -1.0)[:, None]
    sdir = (d_w3[:, 1:2] * d_v2 - d_w2[:, 1:2] * d_v3) * r_sign
    tdir = (d_w2[:, 0:1] * d_v3 - d_w3[:, 0:1] * d_v2) * r_sign
    with np.errstate(invalid='ignore', divide='ignore'):
        s_len, t_len = np.linalg.norm(sdir, axis=1), np.linalg.norm(tdir, axis=1)
    ok = (s_len > 0) & (t_len > 0) & np.isfinite(s_len) & np.isfinite(t_len)
    if not ok.any():
        return None
    hh = np.stack([h1[ok], h2[ok], h3[ok]], axis=1).reshape(-1)
    return sdir[ok] / s_len[ok][:, None], tdir[ok] / t_len[ok][:, None], hh


def _unit_normals(norms):
    """Normalized normals; a zero or non-finite normal becomes (0, 1, 0)."""
    nrm = norms.copy()
    with np.errstate(invalid='ignore', divide='ignore'):
        n_len = np.linalg.norm(nrm, axis=1)
    bad = ~np.isfinite(n_len) | (n_len == 0)
    nrm[bad] = (0.0, 1.0, 0.0)
    return nrm / np.where(bad, 1.0, n_len)[:, None]


def _degenerate_fallback(nrm, b_out, t_out, degenerate):
    """PyFFI's fallback pair for degenerate vertices: bin = x cross n (else y cross n), tan = n cross bin."""
    idx = np.nonzero(degenerate)[0]
    n_d = nrm[idx]
    b_d = np.cross(np.array((1.0, 0.0, 0.0)), n_d)
    l_d = np.linalg.norm(b_d, axis=1)
    fallback = (l_d == 0) | ~np.isfinite(l_d)
    if fallback.any():
        b_d[fallback] = np.cross(np.array((0.0, 1.0, 0.0)), n_d[fallback])
        l_d = np.linalg.norm(b_d, axis=1)
    b_d = b_d / np.where(l_d > 0, l_d, 1.0)[:, None]
    b_out, t_out = b_out.copy(), t_out.copy()
    b_out[idx] = b_d
    t_out[idx] = np.cross(n_d, b_d)
    return b_out, t_out


def _orthonormalize(nrm, b_v, t_v):
    """Per-vertex Gram-Schmidt of (binormal, tangent) against the normal, with PyFFI's fallbacks."""
    b_v = b_v - nrm * np.einsum('ij,ij->i', nrm, b_v)[:, None]
    with np.errstate(invalid='ignore', divide='ignore'):
        b_len = np.linalg.norm(b_v, axis=1)
    t_v = t_v - nrm * np.einsum('ij,ij->i', nrm, t_v)[:, None]
    b_unit = b_v / np.where((b_len > 0) & np.isfinite(b_len), b_len, 1.0)[:, None]
    t_v = t_v - b_unit * np.einsum('ij,ij->i', b_unit, t_v)[:, None]
    with np.errstate(invalid='ignore', divide='ignore'):
        t_len = np.linalg.norm(t_v, axis=1)
    degenerate = ~np.isfinite(b_len) | (b_len == 0) | ~np.isfinite(t_len) | (t_len == 0)
    t_out = t_v / np.where((t_len > 0) & np.isfinite(t_len), t_len, 1.0)[:, None]
    b_out = b_unit
    if degenerate.any():
        b_out, t_out = _degenerate_fallback(nrm, b_out, t_out, degenerate)
    clean = dict(nan=0.0, posinf=0.0, neginf=0.0)
    return np.nan_to_num(b_out, **clean), np.nan_to_num(t_out, **clean)


def _tangents(geometry, vertexprecision, normalprecision):
    """(binormals, tangents) per vertex; vertices no live triangle reaches take the fallback pair."""
    verts, norms, uvs, tris = geometry
    key = np.concatenate([_quantise(verts, 10 ** vertexprecision), _quantise(norms, 10 ** normalprecision)],
                         axis=1)
    _uniq, h_index = np.unique(key, axis=0, return_inverse=True)
    h_index = h_index.reshape(-1)
    n_h = int(h_index.max()) + 1
    bins, tans = np.zeros((n_h, 3)), np.zeros((n_h, 3))
    dirs = _triangle_dirs(verts, uvs, tris, h_index) if len(tris) else None
    if dirs is not None:
        sdir, tdir, hh = dirs
        np.add.at(bins, hh, np.repeat(sdir, 3, axis=0))
        np.add.at(tans, hh, np.repeat(tdir, 3, axis=0))
    return _orthonormalize(_unit_normals(norms), bins[h_index], tans[h_index])


def _store(NifFormat, shape, b_out, t_out, as_extra):
    """Write the result where PyFFI does: the binary extra data, or the data's vector arrays."""
    extra = next((e for e in shape.get_extra_datas() if isinstance(e, NifFormat.NiBinaryExtraData)
                  and e.name == TANGENT_EXTRA_NAME), None)
    if as_extra is None:
        as_extra = bool(extra)
    if as_extra:
        if not extra:
            extra = NifFormat.NiBinaryExtraData()
            extra.name = TANGENT_EXTRA_NAME
            shape.add_extra_data(extra)
        extra.binary_data = t_out.astype('<f4').tobytes() + b_out.astype('<f4').tobytes()
        return
    data = shape.data
    data.extra_vectors_flags = 16
    data.tangents.update_size()
    data.bitangents.update_size()
    for vec, row in zip(data.tangents, t_out):
        vec.x, vec.y, vec.z = float(row[0]), float(row[1]), float(row[2])
    for vec, row in zip(data.bitangents, b_out):
        vec.x, vec.y, vec.z = float(row[0]), float(row[1]), float(row[2])


def install_tangent_space(NifFormat):
    """Set NiTriBasedGeom.update_tangent_space on `NifFormat`."""

    def update_tangent_space(self, as_extra=None, vertexprecision=3, normalprecision=3):
        """Recompute tangent space, as extra data (Oblivion) or the data's vectors; `as_extra` None detects.

        Data without UV sets gets its extra vector flags cleared; data without normals or vertices is left.
        """
        data = self.data
        if not isinstance(data, NifFormat.NiTriBasedGeomData):
            raise ValueError('cannot update tangent space of a geometry with %s data'
                             % (data.__class__ if data else 'no'))
        if not len(data.uv_sets):
            data.extra_vectors_flags = 0
            return
        geometry = _geometry(data)
        if geometry is not None:
            _store(NifFormat, self, *_tangents(geometry, vertexprecision, normalprecision), as_extra)

    NifFormat.NiTriBasedGeom.update_tangent_space = update_tangent_space
