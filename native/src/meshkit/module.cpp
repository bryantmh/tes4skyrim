// _meshkit_native: small numeric kernels of the mesh stage (convex hull
// volume, DXT alpha histograms, vertex-cache triangle order).
//
// See: docs/commentary/performance.md#native-mesh-kernels

#define PY_ARRAY_UNIQUE_SYMBOL meshkit_ARRAY_API
#define PY_SSIZE_T_CLEAN
#include <Python.h>
#define NPY_NO_DEPRECATED_API NPY_1_7_API_VERSION
#include <numpy/arrayobject.h>

PyObject *meshkit_hull_volume(PyObject *, PyObject *args);
PyObject *meshkit_dxt5_alpha_counts(PyObject *, PyObject *args);
PyObject *meshkit_dxt3_alpha_counts(PyObject *, PyObject *args);
PyObject *meshkit_cache_optimized_triangles(PyObject *, PyObject *args);

namespace {

PyMethodDef methods[] = {
    {"hull_volume", meshkit_hull_volume, METH_VARARGS,
     "hull_volume(points (n, 3)) -> convex hull volume, or None for a flat or tiny cloud"},
    {"dxt5_alpha_counts", meshkit_dxt5_alpha_counts, METH_VARARGS,
     "dxt5_alpha_counts(data, offset, blocks) -> int64[256] histogram of decoded alpha"},
    {"dxt3_alpha_counts", meshkit_dxt3_alpha_counts, METH_VARARGS,
     "dxt3_alpha_counts(data, offset, blocks) -> int64[256] histogram of decoded alpha"},
    {"cache_optimized_triangles", meshkit_cache_optimized_triangles, METH_VARARGS,
     "cache_optimized_triangles(triangles) -> PyFFI's vertex-cache order of the unique triangles"},
    {nullptr, nullptr, 0, nullptr},
};

PyModuleDef moduledef = {
    PyModuleDef_HEAD_INIT, "_meshkit_native",
    "Numeric kernels of the mesh stage.", -1, methods, nullptr, nullptr, nullptr, nullptr,
};

}  // namespace

PyMODINIT_FUNC PyInit__meshkit_native(void)
{
    import_array();
    if (PyErr_Occurred()) return nullptr;
    return PyModule_Create(&moduledef);
}
