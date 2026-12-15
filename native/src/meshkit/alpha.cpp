// Histograms of a DXT3/DXT5 texture's decoded alpha, for the parallax and
// specular-mask classifiers (asset_convert/texture/parallax.py). The decode is
// the numpy path's: DXT5 through the interpolated 8- or 6-value palette with
// integer division, DXT3 as 4-bit values times 17.
//
// See: docs/commentary/performance.md#native-mesh-kernels

#include "meshkit.h"

#include <cstdint>

namespace {

// Parses (bytes, offset, block count); returns the readable block count or -1.
Py_ssize_t blocks_of(PyObject *args, Py_buffer *buf, const uint8_t **base)
{
    Py_ssize_t offset, n;
    if (!PyArg_ParseTuple(args, "y*nn", buf, &offset, &n)) return -1;
    if (offset < 0 || n < 0) { PyBuffer_Release(buf); PyErr_SetString(PyExc_ValueError, "negative range"); return -1; }
    const Py_ssize_t avail = buf->len > offset ? (buf->len - offset) / 16 : 0;
    *base = (const uint8_t *)buf->buf + offset;
    return n < avail ? n : avail;
}

PyObject *counts_array(const int64_t counts[256])
{
    npy_intp dim = 256;
    PyObject *out = PyArray_SimpleNew(1, &dim, NPY_INT64);
    if (out) for (int i = 0; i < 256; ++i) ((int64_t *)PyArray_DATA((PyArrayObject *)out))[i] = counts[i];
    return out;
}

}  // namespace

PyObject *meshkit_dxt5_alpha_counts(PyObject *, PyObject *args)
{
    Py_buffer buf;
    const uint8_t *b;
    const Py_ssize_t n = blocks_of(args, &buf, &b);
    if (n < 0) return nullptr;
    int64_t counts[256] = {0};
    for (Py_ssize_t k = 0; k < n; ++k, b += 16) {
        const int a0 = b[0], a1 = b[1];
        int pal[8] = {a0, a1};
        if (a0 > a1) {
            for (int i = 2; i < 8; ++i) pal[i] = ((8 - i) * a0 + (i - 1) * a1) / 7;
        } else {
            for (int i = 2; i < 6; ++i) pal[i] = ((6 - i) * a0 + (i - 1) * a1) / 5;
            pal[6] = 0;
            pal[7] = 255;
        }
        uint64_t bits = 0;
        for (int i = 0; i < 6; ++i) bits |= (uint64_t)b[2 + i] << (8 * i);
        for (int t = 0; t < 16; ++t) ++counts[pal[(bits >> (3 * t)) & 7]];
    }
    PyBuffer_Release(&buf);
    return counts_array(counts);
}

PyObject *meshkit_dxt3_alpha_counts(PyObject *, PyObject *args)
{
    Py_buffer buf;
    const uint8_t *b;
    const Py_ssize_t n = blocks_of(args, &buf, &b);
    if (n < 0) return nullptr;
    int64_t counts[256] = {0};
    for (Py_ssize_t k = 0; k < n; ++k, b += 16)
        for (int i = 0; i < 8; ++i) {
            ++counts[(b[i] & 0x0F) * 17];
            ++counts[(b[i] >> 4) * 17];
        }
    PyBuffer_Release(&buf);
    return counts_array(counts);
}
