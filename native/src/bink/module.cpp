// Python binding: encoder(), encode_frame() and encode_audio(); the GIL is free while they work.
#define PY_SSIZE_T_CLEAN
#include <Python.h>

#include <exception>

#include "bink.h"

namespace {

using namespace bink;

const char *const kCapsule = "bink.VideoEncoder";

struct Rgb {
    float r, g, b;
};

// Rounds a BT.601 limited-range luma or chroma value.
uint8_t to_byte(float value)
{
    return static_cast<uint8_t>(value + 0.5f);
}

// The paletted source, each of its rows doubled, as limited-range BT.601 4:2:0.
void fill_picture(const uint8_t *indices, const uint8_t *palette, Picture &out)
{
    const int width = out.planes[0].width, height = out.planes[0].height;
    uint8_t luma[256];
    Rgb colors[256];
    for (int i = 0; i < 256; ++i) {
        colors[i] = {float(palette[4 * i + 2]), float(palette[4 * i + 1]), float(palette[4 * i])};
        luma[i] = to_byte(16 + 0.256788f * colors[i].r + 0.504129f * colors[i].g + 0.097906f * colors[i].b);
    }
    for (int y = 0; y < height; y += 2) {
        const uint8_t *row = indices + static_cast<size_t>(y / 2) * width;
        for (int x = 0; x < width; ++x) *out.planes[0].at(x, y) = *out.planes[0].at(x, y + 1) = luma[row[x]];
        for (int x = 0; x < width; x += 2) {
            const Rgb &a = colors[row[x]], &b = colors[row[x + 1]];
            const Rgb c = {(a.r + b.r) / 2, (a.g + b.g) / 2, (a.b + b.b) / 2};
            *out.planes[1].at(x / 2, y / 2) = to_byte(128 - 0.148223f * c.r - 0.290993f * c.g + 0.439216f * c.b);
            *out.planes[2].at(x / 2, y / 2) = to_byte(128 + 0.439216f * c.r - 0.367788f * c.g - 0.071427f * c.b);
        }
    }
}

PyObject *as_bytes(const std::vector<uint32_t> &words)
{
    return PyBytes_FromStringAndSize(reinterpret_cast<const char *>(words.data()),
                                     static_cast<Py_ssize_t>(4 * words.size()));
}

VideoEncoder *unwrap(PyObject *capsule)
{
    return static_cast<VideoEncoder *>(PyCapsule_GetPointer(capsule, kCapsule));
}

PyObject *py_encoder(PyObject *, PyObject *args)
{
    int width, height, quant;
    if (!PyArg_ParseTuple(args, "iii", &width, &height, &quant)) return nullptr;
    if (width <= 0 || height <= 0 || width % 16 || height % 16 || quant < 0 || quant > 15) {
        PyErr_SetString(PyExc_ValueError, "bink: sides must be multiples of 16 and quant 0 to 15");
        return nullptr;
    }
    return PyCapsule_New(new VideoEncoder(width, height, quant), kCapsule,
                         [](PyObject *capsule) { delete unwrap(capsule); });
}

PyObject *py_encode_frame(PyObject *, PyObject *args)
{
    PyObject *capsule;
    Py_buffer indices, palette;
    if (!PyArg_ParseTuple(args, "Oy*y*", &capsule, &indices, &palette)) return nullptr;
    VideoEncoder *encoder = unwrap(capsule);
    const Py_ssize_t pixels = encoder ? Py_ssize_t(encoder->width()) * encoder->height() : 0;
    std::vector<uint32_t> packet;
    const bool fits = encoder && indices.len == pixels / 2 && palette.len == 1024;
    if (fits) {
        Py_BEGIN_ALLOW_THREADS
        Picture picture(encoder->width(), encoder->height());
        fill_picture(static_cast<const uint8_t *>(indices.buf), static_cast<const uint8_t *>(palette.buf), picture);
        packet = encoder->encode(picture);
        Py_END_ALLOW_THREADS
    } else if (encoder) {
        PyErr_SetString(PyExc_ValueError, "bink: a buffer's size does not match the picture");
    }
    PyBuffer_Release(&indices);
    PyBuffer_Release(&palette);
    return fits ? as_bytes(packet) : nullptr;
}

PyObject *py_encode_audio(PyObject *, PyObject *args)
{
    Py_buffer pcm;
    int rate, channels;
    if (!PyArg_ParseTuple(args, "y*ii", &pcm, &rate, &channels)) return nullptr;
    if (rate <= 0 || channels < 1 || channels > 2) {
        PyBuffer_Release(&pcm);
        PyErr_SetString(PyExc_ValueError, "bink: audio must be mono or stereo");
        return nullptr;
    }
    std::vector<std::vector<uint32_t>> blocks;
    Py_BEGIN_ALLOW_THREADS
    blocks = encode_audio(static_cast<const int16_t *>(pcm.buf), pcm.len / (2 * channels), rate, channels);
    Py_END_ALLOW_THREADS
    PyBuffer_Release(&pcm);
    PyObject *list = PyList_New(static_cast<Py_ssize_t>(blocks.size()));
    for (size_t i = 0; list && i < blocks.size(); ++i)
        PyList_SET_ITEM(list, static_cast<Py_ssize_t>(i), as_bytes(blocks[i]));
    return list;
}

PyObject *py_block_samples(PyObject *, PyObject *arg)
{
    const long rate = PyLong_AsLong(arg);
    return PyErr_Occurred() ? nullptr : PyLong_FromLong(block_samples(static_cast<int>(rate)));
}

PyMethodDef methods[] = {
    {"encoder", py_encoder, METH_VARARGS, "encoder(width, height, quant) -> a video encoder; quant 0 (finest) to 15"},
    {"encode_frame", py_encode_frame, METH_VARARGS,
     "encode_frame(encoder, indices, palette BGRA) -> video packet; each row of indices is two rows high"},
    {"encode_audio", py_encode_audio, METH_VARARGS, "encode_audio(16-bit pcm, rate, channels) -> one packet per block"},
    {"block_samples", py_block_samples, METH_O, "block_samples(rate) -> samples per channel in one audio block"},
    {nullptr, nullptr, 0, nullptr},
};

PyModuleDef moduledef = {
    PyModuleDef_HEAD_INIT, "_bink_native", "Bink 1 video and audio encoding.", -1, methods,
    nullptr, nullptr, nullptr, nullptr,
};

}  // namespace

PyMODINIT_FUNC PyInit__bink_native(void)
{
    return PyModule_Create(&moduledef);
}
