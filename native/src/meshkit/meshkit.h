// Shared declarations of the _meshkit_native kernels (one .cpp per kernel).
#pragma once

#define PY_SSIZE_T_CLEAN
#include <Python.h>

#define NO_IMPORT_ARRAY
#define PY_ARRAY_UNIQUE_SYMBOL meshkit_ARRAY_API
#define NPY_NO_DEPRECATED_API NPY_1_7_API_VERSION
#include <numpy/arrayobject.h>

PyObject *meshkit_hull_volume(PyObject *, PyObject *args);
PyObject *meshkit_dxt5_alpha_counts(PyObject *, PyObject *args);
PyObject *meshkit_dxt3_alpha_counts(PyObject *, PyObject *args);
PyObject *meshkit_cache_optimized_triangles(PyObject *, PyObject *args);
