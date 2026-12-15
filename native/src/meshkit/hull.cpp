// Volume of the convex hull of a 3-D point cloud (quickhull), for the clutter
// hull decomposition (asset_convert/collision/collision_hulls.py).
//
// Replaces scipy's ConvexHull(pts).volume there: scipy's qhull opens and
// deletes a temp file for its messages on every call on Windows, which was a
// third of the decomposition's time. A flat or too-small cloud returns None, as
// qhull raises on one. tests/test_meshkit_native.py checks the volume against
// scipy on real and random clouds.
//
// See: docs/commentary/performance.md#native-mesh-kernels

#include "meshkit.h"

#include <algorithm>
#include <cfloat>
#include <cmath>
#include <cstdint>
#include <stdexcept>
#include <unordered_map>
#include <vector>

namespace {

struct V3 { double x, y, z; };

inline V3 sub(const V3 &a, const V3 &b) { return {a.x - b.x, a.y - b.y, a.z - b.z}; }
inline double dot(const V3 &a, const V3 &b) { return a.x * b.x + a.y * b.y + a.z * b.z; }
inline V3 cross(const V3 &a, const V3 &b)
{
    return {a.y * b.z - a.z * b.y, a.z * b.x - a.x * b.z, a.x * b.y - a.y * b.x};
}

struct Face {
    int v[3];
    V3 n;
    std::vector<int> outside;
    bool alive = true;
};

inline uint64_t edge_key(int a, int b) { return (uint64_t)(uint32_t)a << 32 | (uint32_t)b; }

class Hull {
public:
    Hull(const std::vector<V3> &p, double eps) : p_(p), eps_(eps) {}

    // Builds the hull; false when the cloud is flat within eps.
    bool build()
    {
        int s[4];
        if (!simplex(s)) return false;
        V3 c = {0, 0, 0};
        for (int i : s) { c.x += p_[i].x / 4; c.y += p_[i].y / 4; c.z += p_[i].z / 4; }
        inner_ = c;
        const int tri[4][3] = {{s[0], s[1], s[2]}, {s[0], s[1], s[3]}, {s[0], s[2], s[3]}, {s[1], s[2], s[3]}};
        std::vector<int> fresh;
        for (auto &t : tri) fresh.push_back(add_face(t[0], t[1], t[2], true));
        std::vector<int> all;
        for (int i = 0; i < (int)p_.size(); ++i)
            if (i != s[0] && i != s[1] && i != s[2] && i != s[3]) all.push_back(i);
        assign(all, fresh);
        for (size_t f = 0; f < faces_.size(); ++f)
            if (faces_[f].alive && !faces_[f].outside.empty()) expand((int)f);
        return true;
    }

    double volume() const
    {
        double v = 0;
        for (const Face &f : faces_) {
            if (!f.alive) continue;
            const V3 a = sub(p_[f.v[0]], inner_), b = sub(p_[f.v[1]], inner_), c = sub(p_[f.v[2]], inner_);
            v += dot(a, cross(b, c));
        }
        return std::fabs(v) / 6.0;
    }

private:
    const std::vector<V3> &p_;
    double eps_;
    V3 inner_{};
    std::vector<Face> faces_;
    std::unordered_map<uint64_t, int> edges_;

    double dist(const Face &f, int i) const { return dot(f.n, sub(p_[i], p_[f.v[0]])); }

    bool simplex(int s[4])
    {
        const int n = (int)p_.size();
        int ext[6] = {0, 0, 0, 0, 0, 0};
        for (int i = 1; i < n; ++i) {
            const double c[3] = {p_[i].x, p_[i].y, p_[i].z};
            for (int a = 0; a < 3; ++a) {
                const double lo[3] = {p_[ext[2 * a]].x, p_[ext[2 * a]].y, p_[ext[2 * a]].z};
                const double hi[3] = {p_[ext[2 * a + 1]].x, p_[ext[2 * a + 1]].y, p_[ext[2 * a + 1]].z};
                if (c[a] < lo[a]) ext[2 * a] = i;
                if (c[a] > hi[a]) ext[2 * a + 1] = i;
            }
        }
        double best = -1;
        for (int a = 0; a < 6; ++a)
            for (int b = a + 1; b < 6; ++b) {
                const V3 e = sub(p_[ext[a]], p_[ext[b]]);
                if (dot(e, e) > best) { best = dot(e, e); s[0] = ext[a]; s[1] = ext[b]; }
            }
        if (best <= eps_ * eps_) return false;
        const V3 line = sub(p_[s[1]], p_[s[0]]);
        best = -1;
        for (int i = 0; i < n; ++i) {
            const V3 c = cross(line, sub(p_[i], p_[s[0]]));
            if (dot(c, c) > best) { best = dot(c, c); s[2] = i; }
        }
        if (std::sqrt(best) / std::sqrt(dot(line, line)) <= eps_) return false;
        V3 nrm = cross(line, sub(p_[s[2]], p_[s[0]]));
        const double len = std::sqrt(dot(nrm, nrm));
        nrm = {nrm.x / len, nrm.y / len, nrm.z / len};
        best = -1;
        for (int i = 0; i < n; ++i) {
            const double d = std::fabs(dot(nrm, sub(p_[i], p_[s[0]])));
            if (d > best) { best = d; s[3] = i; }
        }
        // Flat when the simplex's triple product is within its own rounding error (a near-collinear
        // triangle gives a normal too inexact to measure the fourth point by).
        const V3 a = sub(p_[s[1]], p_[s[0]]), b = sub(p_[s[2]], p_[s[0]]), c = sub(p_[s[3]], p_[s[0]]);
        const double det = std::fabs(dot(a, cross(b, c)));
        const double bound = 64 * DBL_EPSILON * std::sqrt(dot(a, a) * dot(b, b) * dot(c, c));
        return best > eps_ && det > bound;
    }

    // Adds face (a, b, c); `orient` turns it away from the interior point (the first simplex only: a face
    // on a horizon edge keeps that edge's winding, or its edges would not pair with the neighbor's).
    int add_face(int a, int b, int c, bool orient)
    {
        Face f;
        V3 n = cross(sub(p_[b], p_[a]), sub(p_[c], p_[a]));
        if (orient && dot(n, sub(inner_, p_[a])) > 0) { std::swap(b, c); n = {-n.x, -n.y, -n.z}; }
        const double len = std::sqrt(dot(n, n));
        f.n = len > 0 ? V3{n.x / len, n.y / len, n.z / len} : V3{0, 0, 0};
        f.v[0] = a; f.v[1] = b; f.v[2] = c;
        const int id = (int)faces_.size();
        faces_.push_back(std::move(f));
        for (int k = 0; k < 3; ++k) edges_[edge_key(faces_[id].v[k], faces_[id].v[(k + 1) % 3])] = id;
        return id;
    }

    // Gives each point to the first of `fresh` it lies outside of.
    void assign(const std::vector<int> &pts, const std::vector<int> &fresh)
    {
        for (int i : pts)
            for (int f : fresh)
                if (dist(faces_[f], i) > eps_) { faces_[f].outside.push_back(i); break; }
    }

    // Adds the farthest outside point of `start`; build() visits the faces this appends.
    void expand(int start)
    {
        if (!faces_[start].alive || faces_[start].outside.empty()) return;
        const Face &sf = faces_[start];
        int eye = sf.outside[0];
        double far = dist(sf, eye);
        for (int i : sf.outside)
            if (dist(sf, i) > far) { far = dist(sf, i); eye = i; }
        std::vector<int> visible = {start}, stack = {start};
        std::vector<char> seen(faces_.size(), 0);
        seen[start] = 1;
        while (!stack.empty()) {
            const int f = stack.back();
            stack.pop_back();
            for (int k = 0; k < 3; ++k) {
                const int g = edges_.at(edge_key(faces_[f].v[(k + 1) % 3], faces_[f].v[k]));
                if (seen[g]) continue;
                seen[g] = 1;
                if (dist(faces_[g], eye) > eps_) { visible.push_back(g); stack.push_back(g); }
            }
        }
        std::vector<std::pair<int, int>> horizon;
        std::vector<int> orphans;
        for (int f : visible) {
            for (int k = 0; k < 3; ++k) {
                const int a = faces_[f].v[k], b = faces_[f].v[(k + 1) % 3];
                const int g = edges_.at(edge_key(b, a));
                if (!(seen[g] && dist(faces_[g], eye) > eps_)) horizon.push_back({a, b});
            }
            for (int i : faces_[f].outside)
                if (i != eye) orphans.push_back(i);
        }
        for (int f : visible) {
            faces_[f].alive = false;
            faces_[f].outside.clear();
            for (int k = 0; k < 3; ++k) edges_.erase(edge_key(faces_[f].v[k], faces_[f].v[(k + 1) % 3]));
        }
        std::vector<int> fresh;
        for (auto &e : horizon) fresh.push_back(add_face(e.first, e.second, eye, false));
        assign(orphans, fresh);
    }
};

}  // namespace

PyObject *meshkit_hull_volume(PyObject *, PyObject *args)
{
    PyObject *obj;
    if (!PyArg_ParseTuple(args, "O", &obj)) return nullptr;
    PyArrayObject *arr = (PyArrayObject *)PyArray_FROMANY(obj, NPY_DOUBLE, 2, 2, NPY_ARRAY_IN_ARRAY);
    if (!arr) return nullptr;
    if (PyArray_DIM(arr, 1) != 3) {
        Py_DECREF(arr);
        return PyErr_Format(PyExc_ValueError, "hull_volume needs an (n, 3) array");
    }
    const npy_intp n = PyArray_DIM(arr, 0);
    const double *d = (const double *)PyArray_DATA(arr);
    std::vector<V3> pts((size_t)n);
    V3 mid = {0, 0, 0};
    bool finite = true;
    for (npy_intp i = 0; i < n; ++i) {
        pts[i] = {d[3 * i], d[3 * i + 1], d[3 * i + 2]};
        finite = finite && std::isfinite(pts[i].x) && std::isfinite(pts[i].y) && std::isfinite(pts[i].z);
        mid = {mid.x + pts[i].x / n, mid.y + pts[i].y / n, mid.z + pts[i].z / n};
    }
    double scale = 0;
    for (V3 &q : pts) {
        q = sub(q, mid);
        scale = std::max({scale, std::fabs(q.x), std::fabs(q.y), std::fabs(q.z)});
    }
    Py_DECREF(arr);
    if (n < 4 || !finite) Py_RETURN_NONE;
    double vol = 0;
    int state = 0;  // 0 hull, 1 flat, 2 inconsistent topology
    Py_BEGIN_ALLOW_THREADS
    try {
        Hull h(pts, std::max(scale, 1e-300) * 1e-13);
        if (h.build()) vol = h.volume();
        else state = 1;
    } catch (const std::exception &) {
        state = 2;
    }
    Py_END_ALLOW_THREADS
    if (state == 2) return PyErr_Format(PyExc_RuntimeError, "hull_volume: inconsistent hull topology");
    if (state == 1) Py_RETURN_NONE;
    return PyFloat_FromDouble(vol);
}
