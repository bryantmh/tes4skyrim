// Signed clearance of points to a triangle surface, for the hair head fit
// (asset_convert/character/head_fit.py).
//
// signed_clearance takes the candidate triangles the caller's k-d tree chose;
// tri_clearance finds them itself for every sample point of a hair triangle,
// ranking centroids by scipy cKDTree's own squared distance.  Both then take
// the closest point on each candidate, its distance, the first nearest
// candidate (numpy argmin) and the sign from that triangle's normal.  Every
// operation keeps numpy's order and NaN rules (einsum, norm, clip, argmin), so
// results equal the numpy path bit for bit; tests/test_head_fit_native.py
// checks both against it.
//
// See: docs/commentary/performance.md#head-fit-native-clearance

#define PY_SSIZE_T_CLEAN
#include <Python.h>

#define NPY_NO_DEPRECATED_API NPY_1_7_API_VERSION
#include <numpy/arrayobject.h>

#include <algorithm>
#include <cmath>
#include <cstdint>
#include <utility>
#include <vector>

namespace {

struct Vec { double x, y, z; };

inline Vec sub(const Vec &a, const Vec &b) { return {a.x - b.x, a.y - b.y, a.z - b.z}; }

// einsum('...i,...i') over three terms, in numpy 2.5's order: two SIMD lanes (x+z, y), then their sum.
inline double dot(const Vec &a, const Vec &b) { return (a.x * b.x + a.z * b.z) + a.y * b.y; }

// np.linalg.norm over three terms: sqrt of add.reduce of the squares.
inline double norm(const Vec &a) { return std::sqrt((a.x * a.x + a.y * a.y) + a.z * a.z); }

// a + t * e, the way numpy evaluates it.
inline Vec along(const Vec &a, double t, const Vec &e) { return {a.x + t * e.x, a.y + t * e.y, a.z + t * e.z}; }

// np.clip(x, 0.0, 1.0): NaN stays NaN, otherwise min(max(x, 0), 1) with numpy's comparisons.
inline double clip01(double x)
{
    if (std::isnan(x)) return x;
    x = x > 0.0 ? x : 0.0;
    return x < 1.0 ? x : 1.0;
}

// np.where(np.abs(x) < 1e-300, fallback, x)
inline double guard(double x, double fallback) { return std::fabs(x) < 1e-300 ? fallback : x; }

// _closest_point_on_triangles for one point and one triangle.
Vec closest(const Vec &p, const Vec &a, const Vec &b, const Vec &c)
{
    const Vec ab = sub(b, a), ac = sub(c, a), ap = sub(p, a);
    const double d1 = dot(ab, ap), d2 = dot(ac, ap);
    const Vec bp = sub(p, b);
    const double d3 = dot(ab, bp), d4 = dot(ac, bp);
    const Vec cp = sub(p, c);
    const double d5 = dot(ab, cp), d6 = dot(ac, cp);
    const double vc = d1 * d4 - d3 * d2;
    const double vb = d5 * d2 - d1 * d6;
    const double va = d3 * d6 - d5 * d4;
    const double denom = guard((va + vb) + vc, 1e-300);
    const double v = vb / denom, w = vc / denom;
    Vec out = {(a.x + v * ab.x) + w * ac.x, (a.y + v * ab.y) + w * ac.y, (a.z + v * ab.z) + w * ac.z};
    if (d1 <= 0 && d2 <= 0) out = a;
    if (d3 >= 0 && d4 <= d3) out = b;
    if (d6 >= 0 && d5 <= d6) out = c;
    if (vc <= 0 && d1 >= 0 && d3 <= 0) out = along(a, clip01(d1 / guard(d1 - d3, 1.0)), ab);
    if (vb <= 0 && d2 >= 0 && d6 <= 0) out = along(a, clip01(d2 / guard(d2 - d6, 1.0)), ac);
    if (va <= 0 && (d4 - d3) >= 0 && (d5 - d6) >= 0)
        out = along(b, clip01((d4 - d3) / guard((d4 - d3) + (d5 - d6), 1.0)), sub(c, b));
    return out;
}

inline Vec row(const double *m, int64_t i) { return {m[3 * i], m[3 * i + 1], m[3 * i + 2]}; }

PyArrayObject *as_array(PyObject *obj, int type)
{
    return reinterpret_cast<PyArrayObject *>(
        PyArray_FROM_OTF(obj, type, NPY_ARRAY_IN_ARRAY));
}

// scipy cKDTree's squared distance for three dimensions: ((0 + d0^2) + d1^2) + d2^2.
inline double sq_dist(const Vec &a, const Vec &b)
{
    const double d0 = a.x - b.x, d1 = a.y - b.y, d2 = a.z - b.z;
    return (d0 * d0 + d1 * d1) + d2 * d2;
}

struct Surface {
    const double *v, *n, *cent;
    const int64_t *t;
    npy_intp count;  // triangles
    int k;
};

// signed_clearance's per-point solve over one ordered candidate list.
double clearance_over(const Vec &p, const Surface &s, const int64_t *cand, int k, int64_t *nearest)
{
    Vec best_cp{};
    double best_d = 0.0;
    int64_t best_tri = 0;
    for (int j = 0; j < k; ++j) {
        const int64_t t = cand[j];
        const Vec cp = closest(p, row(s.v, s.t[3 * t]), row(s.v, s.t[3 * t + 1]), row(s.v, s.t[3 * t + 2]));
        const double d = norm(sub(p, cp));
        if (j == 0 || !(d >= best_d)) {
            best_cp = cp; best_d = d; best_tri = t;
            if (std::isnan(d)) break;
        }
    }
    const Vec off = sub(p, best_cp);
    if (nearest) *nearest = best_tri;
    return (dot(off, row(s.n, best_tri)) >= 0 ? 1.0 : -1.0) * norm(off);
}

// signed_clearance(P (n,3), V (m,3), T (t,3), tri (n,k), tn (t,3)) -> (signed distance (n,), nearest tri (n,))
PyObject *signed_clearance(PyObject *, PyObject *args)
{
    PyObject *po, *vo, *to, *qo, *no;
    if (!PyArg_ParseTuple(args, "OOOOO", &po, &vo, &to, &qo, &no)) return nullptr;
    PyArrayObject *P = as_array(po, NPY_FLOAT64), *V = as_array(vo, NPY_FLOAT64);
    PyArrayObject *T = as_array(to, NPY_INT64), *Q = as_array(qo, NPY_INT64);
    PyArrayObject *N = as_array(no, NPY_FLOAT64);
    PyObject *result = nullptr;
    if (P && V && T && Q && N) {
        const npy_intp n = PyArray_DIM(P, 0), k = PyArray_NDIM(Q) == 2 ? PyArray_DIM(Q, 1) : 1;
        npy_intp dims[1] = {n};
        PyArrayObject *sd = reinterpret_cast<PyArrayObject *>(PyArray_SimpleNew(1, dims, NPY_FLOAT64));
        PyArrayObject *best = reinterpret_cast<PyArrayObject *>(PyArray_SimpleNew(1, dims, NPY_INT64));
        const double *pp = static_cast<const double *>(PyArray_DATA(P));
        const double *vv = static_cast<const double *>(PyArray_DATA(V));
        const double *nn = static_cast<const double *>(PyArray_DATA(N));
        const int64_t *tt = static_cast<const int64_t *>(PyArray_DATA(T));
        const int64_t *qq = static_cast<const int64_t *>(PyArray_DATA(Q));
        double *out_sd = static_cast<double *>(PyArray_DATA(sd));
        int64_t *out_best = static_cast<int64_t *>(PyArray_DATA(best));
        const Surface s{vv, nn, nullptr, tt, 0, static_cast<int>(k)};
        Py_BEGIN_ALLOW_THREADS
        for (npy_intp i = 0; i < n; ++i)
            out_sd[i] = clearance_over(row(pp, i), s, qq + i * k, static_cast<int>(k), &out_best[i]);
        Py_END_ALLOW_THREADS
        result = Py_BuildValue("NN", sd, best);
    }
    Py_XDECREF(P); Py_XDECREF(V); Py_XDECREF(T); Py_XDECREF(Q); Py_XDECREF(N);
    return result;
}

// Slack on the pruning bounds, far above the rounding of head-sized coordinates.
constexpr double kSlack = 1e-9;

// The centroids bucketed in a uniform grid of cubes of side h (about 8 per cube), built once per call.
struct Grid {
    Vec lo{};
    double h = 1.0;
    int64_t n[3] = {1, 1, 1};
    std::vector<int64_t> start, items;  // cube c holds items[start[c] .. start[c + 1])

    int64_t index(double v, int axis, double lo_axis) const
    {
        const double f = std::floor((v - lo_axis) / h);
        return f < 0 ? 0 : (f >= n[axis] ? n[axis] - 1 : static_cast<int64_t>(f));
    }
    int64_t cube(int64_t x, int64_t y, int64_t z) const { return (z * n[1] + y) * n[0] + x; }
};

Grid build_grid(const Surface &s)
{
    Grid g;
    Vec hi = row(s.cent, 0);
    g.lo = hi;
    for (npy_intp q = 1; q < s.count; ++q) {
        const Vec p = row(s.cent, q);
        g.lo = {std::fmin(g.lo.x, p.x), std::fmin(g.lo.y, p.y), std::fmin(g.lo.z, p.z)};
        hi = {std::fmax(hi.x, p.x), std::fmax(hi.y, p.y), std::fmax(hi.z, p.z)};
    }
    const double ext[3] = {hi.x - g.lo.x, hi.y - g.lo.y, hi.z - g.lo.z};
    const double span = std::fmax(ext[0], std::fmax(ext[1], ext[2]));
    const double vol = std::fmax(ext[0], span * 1e-3) * std::fmax(ext[1], span * 1e-3) * std::fmax(ext[2], span * 1e-3);
    g.h = span > 0 ? std::cbrt(vol * 8.0 / static_cast<double>(s.count)) : 1.0;
    for (int a = 0; a < 3; ++a) g.n[a] = std::min<int64_t>(static_cast<int64_t>(ext[a] / g.h) + 1, 256);
    std::vector<int64_t> of(s.count);
    g.start.assign(g.n[0] * g.n[1] * g.n[2] + 1, 0);
    for (npy_intp q = 0; q < s.count; ++q) {
        const Vec p = row(s.cent, q);
        of[q] = g.cube(g.index(p.x, 0, g.lo.x), g.index(p.y, 1, g.lo.y), g.index(p.z, 2, g.lo.z));
        ++g.start[of[q] + 1];
    }
    for (size_t c = 1; c < g.start.size(); ++c) g.start[c] += g.start[c - 1];
    g.items.resize(s.count);
    std::vector<int64_t> fill(g.start.begin(), g.start.end() - 1);
    for (npy_intp q = 0; q < s.count; ++q) g.items[fill[of[q]]++] = q;
    return g;
}

// Buffers one tri_clearance call reuses for every triangle.
struct Work {
    Grid grid;
    std::vector<Vec> pts;
    std::vector<double> kth;  // the k least squared distances seen, ascending
    std::vector<std::pair<double, int64_t>> pool;  // (distance to the center, centroid), nearest first
};

// The k centroids nearest `p` in `w.pool`, ranked by (squared distance, index) as cKDTree.query ranks them.
void nearest_k(const Vec &p, const Vec &c, const Surface &s, const Work &w, int64_t *out)
{
    const double rp = norm(sub(p, c)) + kSlack;
    std::pair<double, int64_t> best[64];
    int have = 0;
    double stop = INFINITY;  // a centroid this far from the center cannot beat the kth best
    for (const auto &[dc, q] : w.pool) {
        if (dc > stop) break;
        const std::pair<double, int64_t> cand{sq_dist(p, row(s.cent, q)), q};
        if (have == s.k && !(cand < best[have - 1])) continue;
        int j = have < s.k ? have++ : have - 1;
        for (; j > 0 && cand < best[j - 1]; --j) best[j] = best[j - 1];
        best[j] = cand;
        if (have == s.k) stop = std::sqrt(best[have - 1].first) + rp;
    }
    for (int j = 0; j < s.k; ++j) out[j] = best[j].second;
}

// Fold the centroids of grid cube (x, y, z) into the k least squared distances from `c`.
void take_cube(const Vec &c, const Surface &s, Work &w, int64_t x, int64_t y, int64_t z)
{
    const Grid &g = w.grid;
    const int64_t cube = g.cube(x, y, z);
    for (int64_t i = g.start[cube]; i < g.start[cube + 1]; ++i) {
        const double d2 = sq_dist(c, row(s.cent, g.items[i]));
        if (static_cast<int>(w.kth.size()) == s.k && !(d2 < w.kth.back())) continue;
        if (static_cast<int>(w.kth.size()) == s.k) w.kth.pop_back();
        w.kth.insert(std::upper_bound(w.kth.begin(), w.kth.end(), d2), d2);
    }
}

// The squared distance from `c` to its kth nearest centroid, by rings of grid cubes around c's own.
double kth_nearest(const Vec &c, const Surface &s, Work &w)
{
    const Grid &g = w.grid;
    const int64_t at[3] = {g.index(c.x, 0, g.lo.x), g.index(c.y, 1, g.lo.y), g.index(c.z, 2, g.lo.z)};
    const int64_t rings = std::max(g.n[0], std::max(g.n[1], g.n[2]));
    w.kth.clear();
    for (int64_t r = 0; r <= rings; ++r) {
        for (int64_t z = std::max<int64_t>(at[2] - r, 0); z <= std::min(at[2] + r, g.n[2] - 1); ++z)
            for (int64_t y = std::max<int64_t>(at[1] - r, 0); y <= std::min(at[1] + r, g.n[1] - 1); ++y)
                for (int64_t x = std::max<int64_t>(at[0] - r, 0); x <= std::min(at[0] + r, g.n[0] - 1); ++x)
                    if (std::max({std::llabs(x - at[0]), std::llabs(y - at[1]), std::llabs(z - at[2])}) == r)
                        take_cube(c, s, w, x, y, z);
        if (static_cast<int>(w.kth.size()) == s.k && std::sqrt(w.kth.back()) + kSlack <= r * g.h) break;
    }
    return w.kth.back();
}

// Fill `w.pool` with every centroid that can be among the k nearest of a point within `radius` of `c`.
void candidates(const Vec &c, double radius, const Surface &s, Work &w)
{
    const Grid &g = w.grid;
    const double reach = std::sqrt(kth_nearest(c, s, w)) + 2.0 * radius + kSlack;
    const double lo_axis[3] = {g.lo.x, g.lo.y, g.lo.z}, at[3] = {c.x, c.y, c.z};
    int64_t from[3], to[3];
    for (int a = 0; a < 3; ++a) {
        from[a] = std::max<int64_t>(g.index(at[a] - reach, a, lo_axis[a]) - 1, 0);
        to[a] = std::min(g.index(at[a] + reach, a, lo_axis[a]) + 1, g.n[a] - 1);
    }
    w.pool.clear();
    for (int64_t z = from[2]; z <= to[2]; ++z)
        for (int64_t y = from[1]; y <= to[1]; ++y)
            for (int64_t x = from[0]; x <= to[0]; ++x) {
                const int64_t cube = g.cube(x, y, z);
                for (int64_t i = g.start[cube]; i < g.start[cube + 1]; ++i) {
                    const double d2 = sq_dist(c, row(s.cent, g.items[i]));
                    if (d2 <= reach * reach) w.pool.emplace_back(std::sqrt(d2), g.items[i]);
                }
            }
    std::sort(w.pool.begin(), w.pool.end());
}

// The least signed clearance over one triangle's samples; NaN when any sample's is NaN (numpy min).
double triangle_min(const Vec corner[3], const double *bw, npy_intp n_samples, const Surface &s, Work &w)
{
    std::vector<Vec> &pts = w.pts;
    pts.resize(n_samples);
    Vec c{0.0, 0.0, 0.0};
    for (npy_intp j = 0; j < n_samples; ++j) {
        const double *w = bw + 3 * j;
        pts[j] = {(corner[0].x * w[0] + corner[1].x * w[1]) + corner[2].x * w[2],
                  (corner[0].y * w[0] + corner[1].y * w[1]) + corner[2].y * w[2],
                  (corner[0].z * w[0] + corner[1].z * w[1]) + corner[2].z * w[2]};
        c = {c.x + pts[j].x, c.y + pts[j].y, c.z + pts[j].z};
    }
    c = {c.x / n_samples, c.y / n_samples, c.z / n_samples};
    double radius = 0.0;
    for (const Vec &p : pts) radius = std::fmax(radius, norm(sub(p, c)));
    candidates(c, radius, s, w);
    int64_t cand[64];
    double least = 0.0;
    for (npy_intp j = 0; j < n_samples; ++j) {
        nearest_k(pts[j], c, s, w, cand);
        const double sd = clearance_over(pts[j], s, cand, s.k, nullptr);
        if (j == 0 || std::isnan(sd) || sd < least) least = sd;
        if (std::isnan(least)) break;
    }
    return least;
}

// tri_clearance(out (n,3), tris (m,3), weights (s,3), V, T, centroids (t,3), tn, k) -> least clearance (m,)
PyObject *tri_clearance(PyObject *, PyObject *args)
{
    PyObject *oo, *mo, *wo, *vo, *to, *co, *no;
    int k;
    if (!PyArg_ParseTuple(args, "OOOOOOOi", &oo, &mo, &wo, &vo, &to, &co, &no, &k)) return nullptr;
    if (k < 1 || k > 64) { PyErr_SetString(PyExc_ValueError, "k must be 1..64"); return nullptr; }
    PyArrayObject *O = as_array(oo, NPY_FLOAT64), *M = as_array(mo, NPY_INT64), *W = as_array(wo, NPY_FLOAT64);
    PyArrayObject *V = as_array(vo, NPY_FLOAT64), *T = as_array(to, NPY_INT64), *C = as_array(co, NPY_FLOAT64);
    PyArrayObject *N = as_array(no, NPY_FLOAT64);
    PyObject *result = nullptr;
    if (O && M && W && V && T && C && N && PyArray_DIM(C, 0) >= k) {
        const npy_intp m = PyArray_DIM(M, 0), n_samples = PyArray_DIM(W, 0);
        npy_intp dims[1] = {m};
        PyArrayObject *ct = reinterpret_cast<PyArrayObject *>(PyArray_SimpleNew(1, dims, NPY_FLOAT64));
        const Surface s{static_cast<const double *>(PyArray_DATA(V)), static_cast<const double *>(PyArray_DATA(N)),
                        static_cast<const double *>(PyArray_DATA(C)), static_cast<const int64_t *>(PyArray_DATA(T)),
                        PyArray_DIM(C, 0), k};
        const double *out = static_cast<const double *>(PyArray_DATA(O));
        const double *bw = static_cast<const double *>(PyArray_DATA(W));
        const int64_t *tris = static_cast<const int64_t *>(PyArray_DATA(M));
        double *res = static_cast<double *>(PyArray_DATA(ct));
        Py_BEGIN_ALLOW_THREADS
        Work w;
        w.grid = build_grid(s);
        for (npy_intp i = 0; i < m; ++i) {
            const Vec corner[3] = {row(out, tris[3 * i]), row(out, tris[3 * i + 1]), row(out, tris[3 * i + 2])};
            res[i] = triangle_min(corner, bw, n_samples, s, w);
        }
        Py_END_ALLOW_THREADS
        result = reinterpret_cast<PyObject *>(ct);
    } else if (!PyErr_Occurred()) {
        PyErr_SetString(PyExc_ValueError, "tri_clearance: fewer centroids than k");
    }
    Py_XDECREF(O); Py_XDECREF(M); Py_XDECREF(W); Py_XDECREF(V); Py_XDECREF(T); Py_XDECREF(C); Py_XDECREF(N);
    return result;
}

PyMethodDef methods[] = {
    {"signed_clearance", signed_clearance, METH_VARARGS,
     "signed_clearance(P, V, T, tri, tn) -> (signed distance, nearest triangle)"},
    {"tri_clearance", tri_clearance, METH_VARARGS,
     "tri_clearance(out, tris, weights, V, T, centroids, tn, k) -> least clearance per triangle"},
    {nullptr, nullptr, 0, nullptr},
};

PyModuleDef moduledef = {
    PyModuleDef_HEAD_INIT, "_headfit_native",
    "Signed clearance of points to a triangle surface over chosen candidates.",
    -1, methods, nullptr, nullptr, nullptr, nullptr,
};

}  // namespace

PyMODINIT_FUNC PyInit__headfit_native(void)
{
    import_array();
    if (PyErr_Occurred()) return nullptr;
    return PyModule_Create(&moduledef);
}
