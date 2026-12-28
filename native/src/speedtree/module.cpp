// Python binding: generate(values) runs the tree generator on one flat array of parameters.
#define PY_SSIZE_T_CLEAN
#include <Python.h>
#define NPY_NO_DEPRECATED_API NPY_1_7_API_VERSION
#include <numpy/arrayobject.h>

#include "speedtree.h"

#include <stdexcept>

namespace {

using namespace speedtree;

// Reads the parameters in the order asset_convert/speedtree/spt_native.py writes them.
class Reader {
public:
    Reader(const double *data, npy_intp size) : data_(data), size_(size) {}
    double next()
    {
        if (at_ >= size_) throw std::runtime_error("speedtree: parameter array is too short");
        return data_[at_++];
    }
    float real() { return static_cast<float>(next()); }
    int integer() { return static_cast<int>(next()); }
    bool flag() { return next() != 0.0; }
    bool done() const { return at_ == size_; }

private:
    const double *data_;
    npy_intp size_, at_ = 0;
};

void read_spline(Reader &in, Spline &spline)
{
    const float lo = in.real(), hi = in.real(), variance = in.real();
    std::vector<ControlPoint> points(in.integer());
    for (ControlPoint &p : points)
        for (float *v : {&p.x, &p.y, &p.tangent_x, &p.tangent_y, &p.tangent_length}) *v = in.real();
    spline.build(lo, hi, variance, points);
}

BranchInfo read_level(Reader &in)
{
    BranchInfo b;
    for (Spline *s : {&b.disturbance, &b.gravity, &b.flexibility, &b.flexibility_scale, &b.length, &b.radius,
                      &b.radius_scale, &b.start_angle, &b.angle_profile})
        read_spline(in, *s);
    b.cross_segments = in.integer();
    b.segments = in.integer();
    for (float *v : {&b.first_branch, &b.last_branch, &b.frequency, &b.s_tile, &b.t_tile}) *v = in.real();
    b.s_absolute = in.flag();
    b.t_absolute = in.flag();
    b.random_offset = in.flag();
    b.twist = in.real();
    b.packing_exponent = in.real();
    b.flares = in.integer();
    for (float *v : {&b.flare_balance, &b.radial_influence, &b.radial_influence_var, &b.radial_exponent,
                     &b.radial_distance, &b.radial_distance_var, &b.length_distance, &b.length_distance_var,
                     &b.length_exponent})
        *v = in.real();
    return b;
}

TreeInfo read_tree(Reader &in)
{
    TreeInfo t;
    t.seed = in.integer();
    t.flare_seed = in.integer();
    t.size = in.real();
    t.size_variance = in.real();
    t.fronds = in.flag();
    t.frond_level = in.integer();
    t.lod_levels = in.integer();
    for (float *v : {&t.max_volume, &t.fuzziness, &t.large_branch, &t.blossom_distance, &t.blossom_weight,
                     &t.spacing_tolerance})
        *v = in.real();
    t.blossom_level = in.integer();
    t.collision = in.integer();
    t.levels.resize(in.integer());
    t.leaves.resize(in.integer());
    for (BranchInfo &level : t.levels) level = read_level(in);
    for (LeafTexture &leaf : t.leaves) {
        leaf.blossom = in.flag();
        leaf.size_x = in.real();
        leaf.size_y = in.real();
        leaf.color_variance = in.real();
    }
    if (!in.done()) throw std::runtime_error("speedtree: parameter array is too long");
    return t;
}

PyObject *matrix(const float *data, size_t rows, int columns)
{
    npy_intp dims[2] = {static_cast<npy_intp>(rows), columns};
    PyObject *out = PyArray_SimpleNew(2, dims, NPY_FLOAT32);
    if (out && rows) std::memcpy(PyArray_DATA(reinterpret_cast<PyArrayObject *>(out)), data, rows * columns * 4);
    return out;
}

PyObject *strip_list(const std::vector<std::vector<uint16_t>> &strips)
{
    PyObject *list = PyList_New(static_cast<Py_ssize_t>(strips.size()));
    for (size_t i = 0; list && i < strips.size(); ++i) {
        npy_intp size = static_cast<npy_intp>(strips[i].size());
        PyObject *row = PyArray_SimpleNew(1, &size, NPY_INT64);
        if (!row) {
            Py_DECREF(list);
            return nullptr;
        }
        npy_int64 *to = static_cast<npy_int64 *>(PyArray_DATA(reinterpret_cast<PyArrayObject *>(row)));
        for (npy_intp k = 0; k < size; ++k) to[k] = strips[i][k];
        PyList_SET_ITEM(list, static_cast<Py_ssize_t>(i), row);
    }
    return list;
}

PyObject *py_generate(PyObject *, PyObject *arg)
{
    PyArrayObject *values = reinterpret_cast<PyArrayObject *>(
        PyArray_FROMANY(arg, NPY_FLOAT64, 1, 1, NPY_ARRAY_IN_ARRAY));
    if (!values) return nullptr;
    Geometry g;
    try {
        Reader in(static_cast<const double *>(PyArray_DATA(values)), PyArray_DIM(values, 0));
        g = generate(read_tree(in));
    } catch (const std::exception &e) {
        Py_DECREF(values);
        PyErr_SetString(PyExc_ValueError, e.what());
        return nullptr;
    }
    Py_DECREF(values);
    return Py_BuildValue("(NNNNNf)", matrix(g.coords.data(), g.coords.size() / 3, 3),
                         matrix(g.normals.data(), g.normals.size() / 3, 3), matrix(g.uvs.data(), g.uvs.size() / 2, 2),
                         strip_list(g.strips), matrix(reinterpret_cast<const float *>(g.leaves.data()), g.leaves.size(), 3),
                         g.trunk_length);
}

PyMethodDef methods[] = {
    {"generate", py_generate, METH_O,
     "generate(values) -> (coords, normals, uvs, strips, leaf centers, bare trunk length), in engine units"},
    {nullptr, nullptr, 0, nullptr},
};

PyModuleDef moduledef = {
    PyModuleDef_HEAD_INIT, "_speedtree_native", "SpeedTreeRT 4.x tree generation.", -1, methods,
    nullptr, nullptr, nullptr, nullptr,
};

}  // namespace

PyMODINIT_FUNC PyInit__speedtree_native(void)
{
    import_array();
    if (PyErr_Occurred()) return nullptr;
    return PyModule_Create(&moduledef);
}
