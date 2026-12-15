// Reading, writing and sizing NIF values with PyFFI's byte layout rules.
#include "nifcore.h"

#include <cfloat>
#include <cmath>
#include <cstring>

namespace nc {

static const long long V_BOOL_BYTE = 0x04000002;     // bool is 1 byte after this
static const long long V_REF_NEG = 0x0303000D;       // -1 null refs from here
static const long long V_STRING_INDEX = 0x14010003;  // strings index the header table
static const long long V_UV_USHORT = 0x04020200;     // ushort UV-set count until here
static const long long V_BS_GEOM = 0x14020007;       // BSGeometryDataFlags version

// --------------------------------------------------------------------------
// Context and filtering

static bool attr_ll(PyObject *o, const char *name, long long *out, bool *present) {
    PyObject *v = PyObject_GetAttrString(o, name);
    if (!v) { PyErr_Clear(); *present = false; return true; }
    *present = v != Py_None;
    if (*present) *out = PyLong_AsLongLong(v);
    Py_DECREF(v);
    return !PyErr_Occurred();
}

static PyObject *borrow_attr(PyObject *o, const char *name) {
    PyObject *v = PyObject_GetAttrString(o, name);
    if (!v) { PyErr_Clear(); return nullptr; }
    Py_DECREF(v);   // kept alive by the Data object
    return v == Py_None ? nullptr : v;
}

static PyObject *index_strings(PyObject *lst) {
    PyObject *d = PyDict_New();
    if (!d || !lst) return d;
    for (Py_ssize_t i = PyList_GET_SIZE(lst) - 1; i >= 0; --i) {
        PyObject *k = PyLong_FromSsize_t(i);
        if (!k || PyDict_SetItem(d, PyList_GET_ITEM(lst, i), k) < 0) { Py_XDECREF(k); Py_DECREF(d); return nullptr; }
        Py_DECREF(k);
    }
    return d;
}

bool ctx_from_data(Ctx *ctx, PyObject *data, bool for_write) {
    ctx->data = data;
    ctx->has_data = data && data != Py_None;
    if (!ctx->has_data) { ctx->data = nullptr; return true; }
    bool uv2 = false;
    if (!attr_ll(data, "version", &ctx->version, &ctx->has_version) ||
        !attr_ll(data, "user_version", &ctx->user_version, &ctx->has_uv) ||
        !attr_ll(data, "user_version_2", &ctx->user_version_2, &uv2)) return false;
    if (!ctx->has_version) ctx->version = -1;
    ctx->has_versions = ctx->has_version && ctx->has_uv;
    ctx->string_list = borrow_attr(data, "_string_list");
    ctx->link_stack = borrow_attr(data, "_link_stack");
    ctx->block_index = borrow_attr(data, "_block_index_dct");
    ctx->block_dct = borrow_attr(data, "_block_dct");
    if (for_write) {
        PyObject *idx = borrow_attr(data, "_string_index");
        if (idx) { Py_INCREF(idx); ctx->string_index = idx; }
        else if (ctx->string_list && PyList_Check(ctx->string_list)) {
            ctx->string_index = index_strings(ctx->string_list);
            if (!ctx->string_index) return false;
        }
    }
    return true;
}

bool field_active(const FieldDesc &f, StructObj *self, Ctx *ctx, bool *ok) {
    *ok = true;
    if (ctx->has_version) {
        if (f.has_ver1 && ctx->version < f.ver1) return false;
        if (f.has_ver2 && ctx->version > f.ver2) return false;
    }
    if (f.has_userver && ctx->has_uv && ctx->user_version != f.userver) return false;
    long long v;
    if (f.cond) {
        if (!eval_int(f.cond, self, ctx, &v)) { *ok = false; return false; }
        if (!v) return false;
    }
    if (ctx->has_versions && f.vercond) {
        if (!eval_int(f.vercond, self, ctx, &v)) { *ok = false; return false; }
        if (!v) return false;
    }
    return true;
}

// --------------------------------------------------------------------------
// Byte primitives

static bool need(Reader *r, Py_ssize_t n) {
    if (r->pos + n <= r->len) return true;
    PyErr_Format(PyExc_ValueError, "unexpected end of NIF data (need %zd bytes at 0x%zX)", n, r->pos);
    return false;
}

template <typename T> static bool rd(Reader *r, T *out) {
    if (!need(r, sizeof(T))) return false;
    std::memcpy(out, r->buf + r->pos, sizeof(T));
    r->pos += sizeof(T);
    return true;
}

static PyObject *rd_bytes(Reader *r, Py_ssize_t n) {
    if (n < 0 || !need(r, n)) return nullptr;
    PyObject *b = PyBytes_FromStringAndSize((const char *)r->buf + r->pos, n);
    r->pos += n;
    return b;
}

template <typename T> static void wr(std::string *o, T v) {
    o->append((const char *)&v, sizeof(T));
}

static void wr_bytes(std::string *o, PyObject *b) {
    o->append(PyBytes_AS_STRING(b), PyBytes_GET_SIZE(b));
}

static std::string version_string(long long version) {
    const char *s = version <= 0x0A000102 ? "NetImmerse" : "Gamebryo";
    char v[64];
    if (version == 0x03000300) std::snprintf(v, sizeof v, "3.03");
    else if (version <= 0x03010000)
        std::snprintf(v, sizeof v, "%d.%d", (int)((version >> 24) & 0xff), (int)((version >> 16) & 0xff));
    else
        std::snprintf(v, sizeof v, "%d.%d.%d.%d", (int)((version >> 24) & 0xff), (int)((version >> 16) & 0xff),
                      (int)((version >> 8) & 0xff), (int)(version & 0xff));
    return std::string(s) + " File Format, Version " + v;
}

// --------------------------------------------------------------------------
// Basic values

static PyObject *read_int(TypeDesc *t, Reader *r) {
    switch (t->width) {
    case 1: { if (t->is_signed) { int8_t v; if (!rd(r, &v)) return nullptr; return PyLong_FromLong(v); }
              uint8_t v; if (!rd(r, &v)) return nullptr; return PyLong_FromLong(v); }
    case 2: { if (t->is_signed) { int16_t v; if (!rd(r, &v)) return nullptr; return PyLong_FromLong(v); }
              uint16_t v; if (!rd(r, &v)) return nullptr; return PyLong_FromLong(v); }
    case 8: { if (t->is_signed) { int64_t v; if (!rd(r, &v)) return nullptr; return PyLong_FromLongLong(v); }
              uint64_t v; if (!rd(r, &v)) return nullptr; return PyLong_FromUnsignedLongLong(v); }
    default: { if (t->is_signed) { int32_t v; if (!rd(r, &v)) return nullptr; return PyLong_FromLong(v); }
               uint32_t v; if (!rd(r, &v)) return nullptr; return PyLong_FromUnsignedLong(v); }
    }
}

static bool write_int(TypeDesc *t, PyObject *value, std::string *o) {
    int overflow = 0;
    long long x = PyLong_AsLongLongAndOverflow(value, &overflow);
    if (x == -1 && PyErr_Occurred()) return false;
    long long lo, hi;
    if (t->is_signed) { lo = t->width == 8 ? INT64_MIN : -(1LL << (t->width * 8 - 1)); hi = t->width == 8 ? INT64_MAX : (1LL << (t->width * 8 - 1)) - 1; }
    else { lo = 0; hi = t->width == 8 ? INT64_MAX : (long long)((1ULL << (t->width * 8)) - 1); }
    if (overflow || x < lo || x > hi) {
        PyErr_Format(PyExc_ValueError, "%s value out of range: %S", t->name.c_str(), value);
        return false;
    }
    switch (t->width) {
    case 1: wr<uint8_t>(o, (uint8_t)x); break;
    case 2: wr<uint16_t>(o, (uint16_t)x); break;
    case 8: wr<uint64_t>(o, (uint64_t)x); break;
    default: wr<uint32_t>(o, (uint32_t)x); break;
    }
    return true;
}

static PyObject *read_string(TypeDesc *t, Reader *r, Ctx *ctx) {
    int32_t n;
    if (!rd(r, &n)) return nullptr;
    if (t->kind != K_SIZEDSTRING && ctx->version >= V_STRING_INDEX) {
        if (n == -1) return PyBytes_FromStringAndSize("", 0);
        if (!ctx->string_list || n < 0 || n >= PyList_GET_SIZE(ctx->string_list))
            return PyErr_Format(PyExc_ValueError, "string index too large (%d)", n);
        PyObject *s = PyList_GET_ITEM(ctx->string_list, n);
        Py_INCREF(s);
        return s;
    }
    if ((uint32_t)n > 10000) return PyErr_Format(PyExc_ValueError, "string too long (0x%08X at 0x%08zX)", (uint32_t)n, r->pos);
    return rd_bytes(r, n);
}

static PyObject *read_line(Reader *r) {
    Py_ssize_t start = r->pos;
    while (r->pos < r->len && r->buf[r->pos] != '\n') ++r->pos;
    if (r->pos < r->len) ++r->pos;
    Py_ssize_t end = r->pos;
    while (end > start && r->buf[end - 1] == '\n') --end;
    return PyBytes_FromStringAndSize((const char *)r->buf + start, end - start);
}

static PyObject *read_header_string(Reader *r, Ctx *ctx) {
    std::string vs = version_string(ctx->version);
    if (!need(r, (Py_ssize_t)vs.size()) || std::memcmp(r->buf + r->pos, vs.data(), vs.size()) != 0)
        return PyErr_Format(PyExc_ValueError, "invalid NIF header: expected '%s'", vs.c_str());
    r->pos += vs.size();
    uint8_t eol;
    if (!rd(r, &eol)) return nullptr;
    if (eol == '\r' && !rd(r, &eol)) return nullptr;
    if (eol != '\n') return PyErr_Format(PyExc_ValueError, "invalid NIF header: bad version string eol");
    Py_RETURN_NONE;
}

static PyObject *read_numuvsets(Reader *r, Ctx *ctx, StructObj *owner, PyObject *name) {
    long long v;
    if (ctx->version > 0 && ctx->version <= V_UV_USHORT) { uint16_t x; if (!rd(r, &x)) return nullptr; v = x; }
    else { uint8_t x; if (!rd(r, &x)) return nullptr; v = x; }
    if (ctx->version == V_BS_GEOM && ctx->user_version_2 > 0) {
        PyObject *key = PyUnicode_FromFormat("_%U_havok", name);
        PyObject *hv = PyLong_FromLongLong(v & 0xC0);
        int rc = (key && hv && owner) ? PyObject_SetAttr((PyObject *)owner, key, hv) : 0;
        Py_XDECREF(key); Py_XDECREF(hv);
        if (rc < 0) return nullptr;
        v &= 1;
    }
    return PyLong_FromLongLong(v);
}

static PyObject *read_bytematrix(Reader *r) {
    uint32_t s1, s2;
    if (!rd(r, &s1) || !rd(r, &s2)) return nullptr;
    PyObject *lst = PyList_New(0);
    for (uint32_t i = 0; lst && i < s2; ++i) {
        PyObject *row = rd_bytes(r, s1);
        if (!row || PyList_Append(lst, row) < 0) { Py_XDECREF(row); Py_DECREF(lst); return nullptr; }
        Py_DECREF(row);
    }
    return lst;
}

static PyObject *read_ref(Reader *r, Ctx *ctx) {
    int32_t idx;
    if (!rd(r, &idx)) return nullptr;
    if (!ctx->link_stack) return PyErr_Format(PyExc_ValueError, "reading a Ref without a link stack");
    PyObject *k = PyLong_FromLong(idx);
    if (!k || PyList_Append(ctx->link_stack, k) < 0) { Py_XDECREF(k); return nullptr; }
    Py_DECREF(k);
    Py_RETURN_NONE;
}

// Reads one basic value; `owner`/`name` locate side data (NumUVSets havok bits).
static PyObject *read_basic(TypeDesc *t, Reader *r, Ctx *ctx, StructObj *owner, PyObject *name) {
    switch (t->kind) {
    case K_INT: return read_int(t, r);
    case K_ENUM: { TypeDesc u = *t; u.is_signed = false; return read_int(&u, r); }
    case K_FLOAT: { float f; if (!rd(r, &f)) return nullptr; return PyFloat_FromDouble(f); }
    case K_BOOL:
        if (ctx->version > V_BOOL_BYTE) { uint8_t v; if (!rd(r, &v)) return nullptr; return PyBool_FromLong(v != 0); }
        else { uint32_t v; if (!rd(r, &v)) return nullptr; return PyBool_FromLong(v != 0); }
    case K_CHAR: return rd_bytes(r, 1);
    case K_REF: case K_PTR: return read_ref(r, ctx);
    case K_STRING: case K_FILEPATH: case K_SIZEDSTRING: return read_string(t, r, ctx);
    case K_SHORTSTRING: {
        uint8_t n; if (!rd(r, &n)) return nullptr;
        PyObject *b = rd_bytes(r, n);
        if (!b) return nullptr;
        Py_ssize_t m = PyBytes_GET_SIZE(b);
        const char *s = PyBytes_AS_STRING(b);
        while (m > 0 && s[m - 1] == '\0') --m;
        PyObject *out = PyBytes_FromStringAndSize(s, m);
        Py_DECREF(b);
        return out;
    }
    case K_LINESTRING: return read_line(r);
    case K_HEADERSTRING: return read_header_string(r, ctx);
    case K_FILEVERSION: {
        uint32_t v; if (!rd(r, &v)) return nullptr;
        if ((long long)v != ctx->version)
            return PyErr_Format(PyExc_ValueError, "Invalid version number: expected 0x%08llX but got 0x%08X.", ctx->version, v);
        return PyLong_FromLongLong(ctx->version);
    }
    case K_BYTEARRAY: { uint32_t n; if (!rd(r, &n)) return nullptr; return rd_bytes(r, n); }
    case K_BYTEMATRIX: return read_bytematrix(r);
    case K_NUMUVSETS: return read_numuvsets(r, ctx, owner, name);
    default: return PyErr_Format(PyExc_TypeError, "cannot read %s", t->name.c_str());
    }
}

static bool write_ref(PyObject *v, std::string *o, Ctx *ctx) {
    long long none_idx = ctx->version >= V_REF_NEG ? -1 : 0;
    long long idx = none_idx;
    if (v != Py_None) {
        PyObject *i = ctx->block_index ? PyDict_GetItemWithError(ctx->block_index, v) : nullptr;
        if (i) idx = PyLong_AsLongLong(i);
        else if (PyErr_Occurred()) return false;
        else if (g_log_warn) {
            PyObject *r = PyObject_CallFunction(g_log_warn, "s", Py_TYPE(v)->tp_name);
            if (!r) return false;
            Py_DECREF(r);
        }
    }
    wr<int32_t>(o, (int32_t)idx);
    return true;
}

static bool write_string(TypeDesc *t, PyObject *v, std::string *o, Ctx *ctx) {
    if (!PyBytes_Check(v)) { PyErr_SetString(PyExc_TypeError, "string value must be bytes"); return false; }
    if (t->kind != K_SIZEDSTRING && ctx->version >= V_STRING_INDEX) {
        if (PyBytes_GET_SIZE(v) == 0) { wr<int32_t>(o, -1); return true; }
        PyObject *i = ctx->string_index ? PyDict_GetItemWithError(ctx->string_index, v) : nullptr;
        if (!i) {
            if (!PyErr_Occurred()) PyErr_Format(PyExc_ValueError, "string '%S' not in string list", v);
            return false;
        }
        wr<int32_t>(o, (int32_t)PyLong_AsLong(i));
        return true;
    }
    wr<uint32_t>(o, (uint32_t)PyBytes_GET_SIZE(v));
    wr_bytes(o, v);
    return true;
}

static bool write_float(PyObject *v, std::string *o) {
    double d = PyFloat_AsDouble(v);
    if (d == -1.0 && PyErr_Occurred()) return false;
    float f = (float)d;
    if (std::isinf(f) && !std::isinf(d)) { wr<uint32_t>(o, 0x7fc00000u); return true; }
    wr<float>(o, f);
    return true;
}

static bool write_numuvsets(PyObject *v, std::string *o, Ctx *ctx, StructObj *owner, PyObject *name) {
    long long x = PyLong_AsLongLong(v);
    if (x == -1 && PyErr_Occurred()) return false;
    bool wide = ctx->version > 0 && ctx->version <= V_UV_USHORT;
    if (ctx->version == V_BS_GEOM && ctx->user_version_2 > 0) {
        long long hv = 0;
        PyObject *key = PyUnicode_FromFormat("_%U_havok", name);
        PyObject *h = key && owner ? PyObject_GetAttr((PyObject *)owner, key) : nullptr;
        Py_XDECREF(key);
        if (h) { hv = PyLong_AsLongLong(h); Py_DECREF(h); } else PyErr_Clear();
        x = (x & 1) | hv;
    }
    if (wide) wr<uint16_t>(o, (uint16_t)(x & 0xFFFF)); else wr<uint8_t>(o, (uint8_t)(x & 0xFF));
    return true;
}

static bool write_basic(TypeDesc *t, PyObject *v, std::string *o, Ctx *ctx, StructObj *owner, PyObject *name) {
    switch (t->kind) {
    case K_INT: return write_int(t, v, o);
    case K_ENUM: { TypeDesc u = *t; u.is_signed = false; return write_int(&u, v, o); }
    case K_FLOAT: return write_float(v, o);
    case K_BOOL: {
        int b = PyObject_IsTrue(v);
        if (b < 0) return false;
        if (ctx->version > V_BOOL_BYTE) wr<uint8_t>(o, (uint8_t)b); else wr<uint32_t>(o, (uint32_t)b);
        return true;
    }
    case K_CHAR: wr_bytes(o, v); return true;
    case K_REF: case K_PTR: return write_ref(v, o, ctx);
    case K_STRING: case K_FILEPATH: case K_SIZEDSTRING: return write_string(t, v, o, ctx);
    case K_SHORTSTRING:
        wr<uint8_t>(o, (uint8_t)(PyBytes_GET_SIZE(v) + 1)); wr_bytes(o, v); o->push_back('\0'); return true;
    case K_LINESTRING: wr_bytes(o, v); o->push_back('\n'); return true;
    case K_HEADERSTRING: o->append(version_string(ctx->version)); o->push_back('\n'); return true;
    case K_FILEVERSION: wr<uint32_t>(o, (uint32_t)ctx->version); return true;
    case K_BYTEARRAY: wr<uint32_t>(o, (uint32_t)PyBytes_GET_SIZE(v)); wr_bytes(o, v); return true;
    case K_BYTEMATRIX: {
        Py_ssize_t n = PyList_GET_SIZE(v);
        wr<uint32_t>(o, n ? (uint32_t)PyBytes_GET_SIZE(PyList_GET_ITEM(v, 0)) : 0);
        wr<uint32_t>(o, (uint32_t)n);
        for (Py_ssize_t i = 0; i < n; ++i) wr_bytes(o, PyList_GET_ITEM(v, i));
        return true;
    }
    case K_NUMUVSETS: return write_numuvsets(v, o, ctx, owner, name);
    default: PyErr_Format(PyExc_TypeError, "cannot write %s", t->name.c_str()); return false;
    }
}

static bool size_basic(TypeDesc *t, PyObject *v, Ctx *ctx, long long *out) {
    long long ver = ctx->has_data ? ctx->version : -1;
    switch (t->kind) {
    case K_INT: case K_ENUM: *out = t->width; return true;
    case K_FLOAT: case K_REF: case K_PTR: case K_FILEVERSION: *out = 4; return true;
    case K_BOOL: *out = ver > V_BOOL_BYTE ? 1 : 4; return true;
    case K_CHAR: *out = 1; return true;
    case K_STRING: case K_FILEPATH: *out = ver >= V_STRING_INDEX ? 4 : 4 + PyBytes_GET_SIZE(v); return true;
    case K_SIZEDSTRING: case K_BYTEARRAY: *out = 4 + PyBytes_GET_SIZE(v); return true;
    case K_SHORTSTRING: *out = PyBytes_GET_SIZE(v) + 2; return true;
    case K_LINESTRING: *out = PyBytes_GET_SIZE(v) + 1; return true;
    case K_HEADERSTRING:
        if (ver == -1) { PyErr_SetString(PyExc_ValueError, "No string for version -1."); return false; }
        *out = (long long)version_string(ver).size() + 1; return true;
    case K_BYTEMATRIX: {
        Py_ssize_t n = PyList_GET_SIZE(v);
        *out = n ? 8 + n * PyBytes_GET_SIZE(PyList_GET_ITEM(v, 0)) : 8;
        return true;
    }
    case K_NUMUVSETS: *out = (ver > 0 && ver <= V_UV_USHORT) ? 2 : 1; return true;
    default: PyErr_Format(PyExc_TypeError, "cannot size %s", t->name.c_str()); return false;
    }
}

// --------------------------------------------------------------------------
// Bit structs

static bool bits_value(StructObj *self, Ctx *ctx, long long *out) {
    ClassDesc *c = self->cls;
    std::vector<char> done(c->nslots(), 0);
    long long value = 0;
    int pos = 0;
    for (const FieldDesc &f : c->fields) {
        if (done[f.slot]) continue;
        bool ok;
        if (!field_active(f, self, ctx, &ok)) { if (!ok) return false; continue; }
        done[f.slot] = 1;
        long long x = PyLong_AsLongLong(self->vals[f.slot]);
        if (x == -1 && PyErr_Occurred()) return false;
        value |= (x & ((1LL << f.numbits) - 1)) << pos;
        pos += f.numbits;
    }
    *out = value;
    return true;
}

static int bits_populate(StructObj *self, long long value, Ctx *ctx) {
    ClassDesc *c = self->cls;
    std::vector<char> done(c->nslots(), 0);
    int pos = 0;
    for (const FieldDesc &f : c->fields) {
        if (done[f.slot]) continue;
        bool ok;
        if (!field_active(f, self, ctx, &ok)) { if (!ok) return -1; continue; }
        done[f.slot] = 1;
        PyObject *v = PyLong_FromLongLong((value >> pos) & ((1LL << f.numbits) - 1));
        if (!v) return -1;
        Py_XSETREF(self->vals[f.slot], v);
        pos += f.numbits;
    }
    return 0;
}

PyObject *bits_get_value(StructObj *self, PyObject *data) {
    Ctx ctx;
    if (!ctx_from_data(&ctx, data, false)) return nullptr;
    long long v;
    if (!bits_value(self, &ctx, &v)) return nullptr;
    return PyLong_FromLongLong(v);
}

int bits_set_value(StructObj *self, long long value, PyObject *data) {
    Ctx ctx;
    if (!ctx_from_data(&ctx, data, false)) return -1;
    return bits_populate(self, value, &ctx);
}

// --------------------------------------------------------------------------
// Values of any kind

static int read_value(PyObject **slot, TypeDesc *t, PyObject *arg, Reader *r, Ctx *ctx,
                      StructObj *owner, PyObject *name);

static int read_array(ArrayObj *a, PyObject *arg, Reader *r, Ctx *ctx) {
    Py_XINCREF(arg);
    Py_XSETREF(a->arg, arg);
    Py_INCREF(arg ? arg : Py_None);
    Py_XSETREF(a->elem_arg, arg ? arg : Py_None);
    long long n1;
    if (!array_len1(a, &n1)) return -1;
    if (n1 > 0x10000000) { PyErr_Format(PyExc_ValueError, "array too long (%lld)", n1); return -1; }
    if (PyList_SetSlice((PyObject *)a, 0, PyList_GET_SIZE(a), nullptr) < 0) return -1;
    for (long long i = 0; i < n1; ++i) {
        PyObject *target = (PyObject *)a;
        long long n2 = 1;
        if (a->c2) {
            if (!array_len2(a, (Py_ssize_t)i, &n2)) return -1;
            if (n2 > 0x10000000) { PyErr_Format(PyExc_ValueError, "array too long (%lld)", n2); return -1; }
            target = new_row(a->elem, a->elem_tmpl, a->elem_arg);
            if (!target) return -1;
        }
        for (long long j = 0; j < n2; ++j) {
            PyObject *v = new_value(a->elem, a->elem_tmpl, a->elem_arg);
            if (!v || read_value(&v, a->elem, a->elem_arg, r, ctx, nullptr, nullptr) < 0 ||
                PyList_Append(target, v) < 0) {
                Py_XDECREF(v);
                if (target != (PyObject *)a) Py_DECREF(target);
                return -1;
            }
            Py_DECREF(v);
        }
        if (target != (PyObject *)a) {
            int rc = PyList_Append((PyObject *)a, target);
            Py_DECREF(target);
            if (rc < 0) return -1;
        }
    }
    return 0;
}

static int read_value(PyObject **slot, TypeDesc *t, PyObject *arg, Reader *r, Ctx *ctx,
                      StructObj *owner, PyObject *name) {
    PyObject *cur = *slot;
    if (cur && is_array(cur)) return read_array((ArrayObj *)cur, arg, r, ctx);
    if (cur && is_struct(cur) && !(t && t->is_basic())) {
        StructObj *s = (StructObj *)cur;
        Py_XINCREF(arg);
        Py_XSETREF(s->arg, arg ? arg : (Py_INCREF(Py_None), Py_None));
        return read_struct(s, r, ctx);
    }
    if (!t) { PyErr_SetString(PyExc_TypeError, "cannot read an untyped template value"); return -1; }
    PyObject *v = read_basic(t, r, ctx, owner, name);
    if (!v) return -1;
    Py_XSETREF(*slot, v);
    return 0;
}

static int write_value(PyObject *v, TypeDesc *t, std::string *o, Ctx *ctx, StructObj *owner, PyObject *name);

static int write_array(ArrayObj *a, std::string *o, Ctx *ctx) {
    long long n1;
    if (!array_len1(a, &n1)) return -1;
    if (n1 != PyList_GET_SIZE(a)) {
        PyErr_Format(PyExc_ValueError, "array size (%zd) different from to field describing number of elements (%lld)",
                     PyList_GET_SIZE(a), n1);
        return -1;
    }
    for (Py_ssize_t i = 0; i < PyList_GET_SIZE(a); ++i) {
        PyObject *e = PyList_GET_ITEM(a, i);
        if (!a->c2) { if (write_value(e, a->elem, o, ctx, nullptr, nullptr) < 0) return -1; continue; }
        long long n2;
        if (!array_len2(a, i, &n2)) return -1;
        if (n2 != PyList_GET_SIZE(e)) {
            PyErr_Format(PyExc_ValueError, "array size (%zd) different from to field describing number of elements (%lld)",
                         PyList_GET_SIZE(e), n2);
            return -1;
        }
        for (Py_ssize_t j = 0; j < PyList_GET_SIZE(e); ++j)
            if (write_value(PyList_GET_ITEM(e, j), a->elem, o, ctx, nullptr, nullptr) < 0) return -1;
    }
    return 0;
}

static int write_value(PyObject *v, TypeDesc *t, std::string *o, Ctx *ctx, StructObj *owner, PyObject *name) {
    if (is_array(v)) return write_array((ArrayObj *)v, o, ctx);
    if (!(t && t->is_basic()) && is_struct(v)) return write_struct((StructObj *)v, o, ctx);
    if (!t) { PyErr_SetString(PyExc_TypeError, "cannot write an untyped template value"); return -1; }
    return write_basic(t, v, o, ctx, owner, name) ? 0 : -1;
}

static bool size_value(PyObject *v, TypeDesc *t, Ctx *ctx, long long *out) {
    if (!(t && t->is_basic()) && is_struct(v)) return size_struct((StructObj *)v, ctx, out);
    if (is_array(v)) {
        long long total = 0, s;
        for (Py_ssize_t i = 0; i < PyList_GET_SIZE(v); ++i) {
            if (!size_value(PyList_GET_ITEM(v, i), ((ArrayObj *)v)->elem, ctx, &s)) return false;
            total += s;
        }
        *out = total;
        return true;
    }
    if (!t) { PyErr_SetString(PyExc_TypeError, "cannot size an untyped template value"); return false; }
    return size_basic(t, v, ctx, out);
}

// --------------------------------------------------------------------------
// Structs

int read_struct(StructObj *self, Reader *r, Ctx *ctx) {
    ClassDesc *c = self->cls;
    if (c->td->kind == K_BITS) {
        TypeDesc u = *c->td; u.kind = K_INT; u.is_signed = false;
        PyObject *v = read_int(&u, r);
        if (!v) return -1;
        long long x = PyLong_AsLongLong(v);
        Py_DECREF(v);
        return bits_populate(self, x, ctx);
    }
    std::vector<char> done(c->nslots(), 0);
    for (const FieldDesc &f : c->fields) {
        if (done[f.slot]) continue;
        bool ok;
        if (!field_active(f, self, ctx, &ok)) { if (!ok) return -1; continue; }
        done[f.slot] = 1;
        if (f.is_abstract) continue;
        PyObject *arg = field_arg(f, self);
        if (!arg) return -1;
        const FieldDesc &def = c->fields[c->slot_field[f.slot]];
        int rc = read_value(&self->vals[f.slot], field_type(def, self), arg, r, ctx, self, f.name);
        Py_DECREF(arg);
        if (rc < 0) return -1;
    }
    return 0;
}

int write_struct(StructObj *self, std::string *o, Ctx *ctx) {
    ClassDesc *c = self->cls;
    if (c->td->kind == K_BITS) {
        long long v;
        if (!bits_value(self, ctx, &v)) return -1;
        TypeDesc u = *c->td; u.kind = K_INT; u.is_signed = false;
        PyObject *pv = PyLong_FromLongLong(v);
        bool ok = pv && write_int(&u, pv, o);
        Py_XDECREF(pv);
        return ok ? 0 : -1;
    }
    std::vector<char> done(c->nslots(), 0);
    for (const FieldDesc &f : c->fields) {
        if (done[f.slot]) continue;
        bool ok;
        if (!field_active(f, self, ctx, &ok)) { if (!ok) return -1; continue; }
        done[f.slot] = 1;
        if (f.is_abstract) continue;
        const FieldDesc &def = c->fields[c->slot_field[f.slot]];
        if (write_value(self->vals[f.slot], field_type(def, self), o, ctx, self, f.name) < 0) return -1;
    }
    return 0;
}

bool size_struct(StructObj *self, Ctx *ctx, long long *out) {
    ClassDesc *c = self->cls;
    if (c->td->kind == K_BITS) { *out = c->td->width; return true; }
    std::vector<char> done(c->nslots(), 0);
    long long total = 0, s;
    for (const FieldDesc &f : c->fields) {
        if (done[f.slot]) continue;
        bool ok;
        if (!field_active(f, self, ctx, &ok)) { if (!ok) return false; continue; }
        done[f.slot] = 1;
        if (f.is_abstract) continue;
        const FieldDesc &def = c->fields[c->slot_field[f.slot]];
        if (!size_value(self->vals[f.slot], field_type(def, self), ctx, &s)) return false;
        total += s;
    }
    *out = total;
    return true;
}

// --------------------------------------------------------------------------
// Stream (reading) and Writer (writing)

static PyObject *Stream_new(PyTypeObject *tp, PyObject *args, PyObject *) {
    PyObject *b;
    Py_ssize_t pos = 0;
    if (!PyArg_ParseTuple(args, "O!|n", &PyBytes_Type, &b, &pos)) return nullptr;
    StreamObj *s = (StreamObj *)tp->tp_alloc(tp, 0);
    if (!s) return nullptr;
    Py_INCREF(b);
    s->bytes = b;
    s->r.buf = (const uint8_t *)PyBytes_AS_STRING(b);
    s->r.len = PyBytes_GET_SIZE(b);
    s->r.pos = pos;
    return (PyObject *)s;
}

static void Stream_dealloc(StreamObj *s) {
    Py_XDECREF(s->bytes);
    Py_TYPE(s)->tp_free((PyObject *)s);
}

static PyObject *Stream_read(StreamObj *s, PyObject *args) {
    Py_ssize_t n = -1;
    if (!PyArg_ParseTuple(args, "|n", &n)) return nullptr;
    Py_ssize_t avail = s->r.len - s->r.pos;
    if (n < 0 || n > avail) n = avail;
    return rd_bytes(&s->r, n);
}

static PyObject *Stream_readline(StreamObj *s, PyObject *args) {
    Py_ssize_t limit = -1;
    if (!PyArg_ParseTuple(args, "|n", &limit)) return nullptr;
    Py_ssize_t start = s->r.pos, end = start;
    while (end < s->r.len && (limit < 0 || end - start < limit)) {
        if (s->r.buf[end++] == '\n') break;
    }
    s->r.pos = end;
    return PyBytes_FromStringAndSize((const char *)s->r.buf + start, end - start);
}

static PyObject *Stream_tell(StreamObj *s, PyObject *) { return PyLong_FromSsize_t(s->r.pos); }

static PyObject *Stream_seek(StreamObj *s, PyObject *args) {
    Py_ssize_t off; int whence = 0;
    if (!PyArg_ParseTuple(args, "n|i", &off, &whence)) return nullptr;
    Py_ssize_t base = whence == 1 ? s->r.pos : whence == 2 ? s->r.len : 0;
    s->r.pos = base + off;
    if (s->r.pos < 0) s->r.pos = 0;
    return PyLong_FromSsize_t(s->r.pos);
}

static PyMethodDef Stream_methods[] = {
    {"read", (PyCFunction)Stream_read, METH_VARARGS, nullptr},
    {"readline", (PyCFunction)Stream_readline, METH_VARARGS, nullptr},
    {"tell", (PyCFunction)Stream_tell, METH_NOARGS, nullptr},
    {"seek", (PyCFunction)Stream_seek, METH_VARARGS, nullptr},
    {nullptr}
};

PyTypeObject StreamType = {PyVarObject_HEAD_INIT(nullptr, 0) "_nifcore_native.Stream"};

static PyObject *Writer_new(PyTypeObject *tp, PyObject *, PyObject *) {
    WriterObj *w = (WriterObj *)tp->tp_alloc(tp, 0);
    if (w) w->out = new std::string();
    return (PyObject *)w;
}

static void Writer_dealloc(WriterObj *w) {
    delete w->out;
    Py_TYPE(w)->tp_free((PyObject *)w);
}

static PyObject *Writer_write(WriterObj *w, PyObject *arg) {
    Py_buffer view;
    if (PyObject_GetBuffer(arg, &view, PyBUF_SIMPLE) < 0) return nullptr;
    w->out->append((const char *)view.buf, view.len);
    PyBuffer_Release(&view);
    Py_RETURN_NONE;
}

static PyObject *Writer_getvalue(WriterObj *w, PyObject *) {
    return PyBytes_FromStringAndSize(w->out->data(), (Py_ssize_t)w->out->size());
}

static PyObject *Writer_tell(WriterObj *w, PyObject *) { return PyLong_FromSize_t(w->out->size()); }

static PyMethodDef Writer_methods[] = {
    {"write", (PyCFunction)Writer_write, METH_O, nullptr},
    {"getvalue", (PyCFunction)Writer_getvalue, METH_NOARGS, nullptr},
    {"tell", (PyCFunction)Writer_tell, METH_NOARGS, nullptr},
    {nullptr}
};

PyTypeObject WriterType = {PyVarObject_HEAD_INIT(nullptr, 0) "_nifcore_native.Writer"};

void init_io_types() {
    StreamType.tp_basicsize = sizeof(StreamObj);
    StreamType.tp_flags = Py_TPFLAGS_DEFAULT;
    StreamType.tp_new = Stream_new;
    StreamType.tp_dealloc = (destructor)Stream_dealloc;
    StreamType.tp_methods = Stream_methods;
    WriterType.tp_basicsize = sizeof(WriterObj);
    WriterType.tp_flags = Py_TPFLAGS_DEFAULT;
    WriterType.tp_new = Writer_new;
    WriterType.tp_dealloc = (destructor)Writer_dealloc;
    WriterType.tp_methods = Writer_methods;
}

// --------------------------------------------------------------------------
// Struct.read / Struct.write / Struct.get_size entry points

PyObject *struct_read_method(StructObj *self, PyObject *stream, PyObject *data) {
    Ctx ctx;
    if (!ctx_from_data(&ctx, data, false)) return nullptr;
    if (PyObject_TypeCheck(stream, &StreamType)) {
        if (read_struct(self, &((StreamObj *)stream)->r, &ctx) < 0) return nullptr;
        Py_RETURN_NONE;
    }
    PyObject *pos = PyObject_CallMethod(stream, "tell", nullptr);
    PyObject *rest = pos ? PyObject_CallMethod(stream, "read", nullptr) : nullptr;
    if (!rest || !PyBytes_Check(rest)) { Py_XDECREF(pos); Py_XDECREF(rest); return nullptr; }
    Reader r;
    r.buf = (const uint8_t *)PyBytes_AS_STRING(rest);
    r.len = PyBytes_GET_SIZE(rest);
    int rc = read_struct(self, &r, &ctx);
    PyObject *np = PyLong_FromLongLong(PyLong_AsLongLong(pos) + r.pos);
    PyObject *sk = np ? PyObject_CallMethod(stream, "seek", "O", np) : nullptr;
    Py_XDECREF(np); Py_DECREF(pos); Py_DECREF(rest);
    if (!sk) return nullptr;
    Py_DECREF(sk);
    if (rc < 0) return nullptr;
    Py_RETURN_NONE;
}

PyObject *struct_write_method(StructObj *self, PyObject *stream, PyObject *data) {
    Ctx ctx;
    if (!ctx_from_data(&ctx, data, true)) return nullptr;
    if (PyObject_TypeCheck(stream, &WriterType)) {
        if (write_struct(self, ((WriterObj *)stream)->out, &ctx) < 0) return nullptr;
        Py_RETURN_NONE;
    }
    std::string out;
    if (write_struct(self, &out, &ctx) < 0) return nullptr;
    PyObject *b = PyBytes_FromStringAndSize(out.data(), (Py_ssize_t)out.size());
    PyObject *r = b ? PyObject_CallMethod(stream, "write", "O", b) : nullptr;
    Py_XDECREF(b);
    if (!r) return nullptr;
    Py_DECREF(r);
    Py_RETURN_NONE;
}

PyObject *struct_size_method(StructObj *self, PyObject *data) {
    Ctx ctx;
    if (!ctx_from_data(&ctx, data, false)) return nullptr;
    long long n;
    if (!size_struct(self, &ctx, &n)) return nullptr;
    return PyLong_FromLongLong(n);
}

PyObject *array_size_method(ArrayObj *a, PyObject *data) {
    Ctx ctx;
    if (!ctx_from_data(&ctx, data, false)) return nullptr;
    long long n;
    if (!size_value((PyObject *)a, a->elem, &ctx, &n)) return nullptr;
    return PyLong_FromLongLong(n);
}

}  // namespace nc
