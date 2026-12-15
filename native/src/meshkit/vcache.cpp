// PyFFI's vertex-cache triangle order (pyffi.utils.vertex_cache, Forsyth's
// linear-speed optimisation as PyFFI implements it), for update_skin_partition.
//
// Same scores, cache model and update rules as PyFFI. One difference: when
// several just-updated triangles tie for the best score, PyFFI takes whichever
// its Python set yields first; this takes the lowest index. Any order is a
// valid triangle list; tests/test_meshkit_native.py checks the same triangles
// come out.
//
// See: docs/commentary/performance.md#native-mesh-kernels

#include "meshkit.h"

#include <algorithm>
#include <cmath>
#include <deque>
#include <set>
#include <tuple>
#include <vector>

namespace {

constexpr int CACHE_SIZE = 32;
constexpr int MAX_TRIANGLES_PER_VERTEX = 255;

struct Vert {
    int cache_position = -1;
    double score = -1;
    std::vector<int> tris;
};

struct Tri {
    int v[3];
    double score = 0;
    bool alive = true;
};

class Optimizer {
public:
    Optimizer()
    {
        for (int i = 0; i < CACHE_SIZE; ++i)
            cache_score_[i] = i < 3 ? 0.75 : std::pow((double)(CACHE_SIZE - i) / (CACHE_SIZE - 3), 1.5);
        for (int v = 1; v <= MAX_TRIANGLES_PER_VERTEX; ++v) valence_score_[v] = 2.0 * std::pow((double)v, -0.5);
    }

    void load(const std::vector<std::tuple<int, int, int>> &input, int num_vertices)
    {
        verts_.assign(num_vertices, Vert());
        std::set<std::tuple<int, int, int>> added;
        for (auto [v0, v1, v2] : input) {
            if (v0 == v1 || v1 == v2 || v2 == v0) continue;
            std::tuple<int, int, int> t;
            if (v0 < v1 && v0 < v2) t = {v0, v1, v2};
            else if (v1 < v0 && v1 < v2) t = {v1, v2, v0};
            else t = {v2, v0, v1};
            if (!added.insert(t).second) continue;
            const int id = (int)tris_.size();
            tris_.push_back({{std::get<0>(t), std::get<1>(t), std::get<2>(t)}});
            for (int v : tris_.back().v) verts_[v].tris.push_back(id);
        }
        for (Vert &v : verts_) update_vertex(v);
        for (Tri &t : tris_) update_triangle(t);
    }

    std::vector<int> run()
    {
        std::vector<int> order;
        std::deque<int> cache;
        std::vector<int> updated;
        std::vector<char> vflag(verts_.size(), 0), tflag(tris_.size(), 0);
        size_t remaining = tris_.size();
        while (remaining) {
            const int best = pick(updated);
            Tri &bt = tris_[best];
            bt.alive = false;
            --remaining;
            order.push_back(best);
            std::vector<int> uverts;
            updated.clear();
            auto touch_vert = [&](int v) {
                if (!vflag[v]) { vflag[v] = 1; uverts.push_back(v); }
                for (int t : verts_[v].tris)
                    if (!tflag[t]) { tflag[t] = 1; updated.push_back(t); }
            };
            for (int v : bt.v) {
                auto &ts = verts_[v].tris;
                for (size_t i = 0; i < ts.size(); ++i)
                    if (ts[i] == best) { ts.erase(ts.begin() + i); break; }
                touch_vert(v);
            }
            for (int v : bt.v) {
                if (std::find(cache.begin(), cache.end(), v) != cache.end()) continue;
                cache.push_front(v);
                if ((int)cache.size() > CACHE_SIZE) {
                    const int out = cache.back();
                    cache.pop_back();
                    verts_[out].cache_position = -1;
                    touch_vert(out);
                }
            }
            for (size_t i = 0; i < cache.size(); ++i) {
                verts_[cache[i]].cache_position = (int)i;
                touch_vert(cache[i]);
            }
            for (int v : uverts) { update_vertex(verts_[v]); vflag[v] = 0; }
            for (int t : updated) { update_triangle(tris_[t]); tflag[t] = 0; }
        }
        return order;
    }

    const Tri &tri(int i) const { return tris_[i]; }

private:
    double cache_score_[CACHE_SIZE];
    double valence_score_[MAX_TRIANGLES_PER_VERTEX + 1] = {0};
    std::vector<Vert> verts_;
    std::vector<Tri> tris_;

    void update_vertex(Vert &v) const
    {
        if (v.tris.empty()) { v.score = -1; return; }
        v.score = v.cache_position < 0 ? 0 : cache_score_[v.cache_position];
        const size_t n = v.tris.size() < MAX_TRIANGLES_PER_VERTEX ? v.tris.size() : MAX_TRIANGLES_PER_VERTEX;
        v.score += valence_score_[n];
    }

    void update_triangle(Tri &t) const
    {
        t.score = ((0.0 + verts_[t.v[0]].score) + verts_[t.v[1]].score) + verts_[t.v[2]].score;
    }

    // Best of the just-updated triangles (lowest index on a tie), else the first best overall.
    int pick(const std::vector<int> &updated) const
    {
        int best = -1;
        for (int t : updated)
            if (best < 0 || tris_[t].score > tris_[best].score || (tris_[t].score == tris_[best].score && t < best))
                best = t;
        if (best >= 0) return best;
        for (int t = 0; t < (int)tris_.size(); ++t)
            if (tris_[t].alive && (best < 0 || tris_[t].score > tris_[best].score)) best = t;
        return best;
    }
};

}  // namespace

PyObject *meshkit_cache_optimized_triangles(PyObject *, PyObject *args)
{
    PyObject *seq;
    if (!PyArg_ParseTuple(args, "O", &seq)) return nullptr;
    PyObject *fast = PySequence_Fast(seq, "triangles must be a sequence");
    if (!fast) return nullptr;
    const Py_ssize_t n = PySequence_Fast_GET_SIZE(fast);
    std::vector<std::tuple<int, int, int>> input;
    input.reserve(n);
    int num_vertices = 0;
    for (Py_ssize_t i = 0; i < n; ++i) {
        int a, b, c;
        if (!PyArg_ParseTuple(PySequence_Fast_GET_ITEM(fast, i), "iii", &a, &b, &c)) { Py_DECREF(fast); return nullptr; }
        if (a < 0 || b < 0 || c < 0) { Py_DECREF(fast); return PyErr_Format(PyExc_ValueError, "negative vertex index"); }
        input.emplace_back(a, b, c);
        num_vertices = std::max({num_vertices, a + 1, b + 1, c + 1});
    }
    Py_DECREF(fast);
    Optimizer opt;
    opt.load(input, num_vertices);
    const std::vector<int> order = opt.run();
    PyObject *out = PyList_New((Py_ssize_t)order.size());
    for (size_t i = 0; out && i < order.size(); ++i) {
        const Tri &t = opt.tri(order[i]);
        PyObject *tup = Py_BuildValue("(iii)", t.v[0], t.v[1], t.v[2]);
        if (!tup) { Py_DECREF(out); return nullptr; }
        PyList_SET_ITEM(out, (Py_ssize_t)i, tup);
    }
    return out;
}
