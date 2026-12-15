// Struct, Array and Field descriptor objects: construction, attribute access
// and PyFFI-compatible value coercion.
#include "nifcore.h"

#include <structmember.h>
#include <algorithm>

namespace nc {

// --------------------------------------------------------------------------
// Values

bool is_struct(PyObject *o) { return PyObject_TypeCheck(o, &StructType); }
bool is_array(PyObject *o) { return PyObject_TypeCheck(o, &ArrayType); }

TypeDesc *field_type(const FieldDesc &f, StructObj *self) {
    return f.type ? f.type : self->tmpl;
}

TypeDesc *field_tmpl(const FieldDesc &f, StructObj *self) {
    if (f.tmpl_mode == 1) return f.tmpl;
    if (f.tmpl_mode == 2) return self->tmpl;
    return nullptr;
}

PyObject *field_arg(const FieldDesc &f, StructObj *self) {
    switch (f.arg_mode) {
    case 1: return PyLong_FromLongLong(f.arg_int);
    case 2: {
        PyObject *v = self->vals[f.arg_slot];
        if (!v) return PyObject_GetAttr((PyObject *)self, f.arg_name);
        TypeDesc *t = field_type(self->cls->fields[self->cls->slot_field[f.arg_slot]], self);
        if (t && t->is_basic()) return basic_get(t, v);
        Py_INCREF(v); return v;
    }
    case 3: return PyObject_GetAttr((PyObject *)self, f.arg_name);
    default: Py_RETURN_NONE;
    }
}

PyObject *basic_get(TypeDesc *, PyObject *stored) {
    Py_INCREF(stored);
    return stored;
}

static PyObject *as_bytes(PyObject *v) {
    if (PyBytes_Check(v)) { Py_INCREF(v); return v; }
    if (PyUnicode_Check(v)) return PyUnicode_AsEncodedString(v, "utf-8", "replace");
    PyErr_Format(PyExc_TypeError, "expected str or bytes, got %s", Py_TYPE(v)->tp_name);
    return nullptr;
}

static PyObject *to_int(PyObject *value, PyObject *enum_cls) {
    PyObject *v = PyNumber_Long(value);
    if (v || !PyUnicode_Check(value)) return v;
    PyErr_Clear();
    v = PyLong_FromUnicodeObject(value, 16);
    if (v || !enum_cls) return v;
    PyErr_Clear();
    return PyObject_GetAttr(enum_cls, value);
}

static PyObject *coerce_int(TypeDesc *t, PyObject *value) {
    PyObject *v = to_int(value, nullptr);
    if (!v) return nullptr;
    int overflow = 0;
    long long x = PyLong_AsLongLongAndOverflow(v, &overflow);
    if (overflow || x < t->minv || x > t->maxv) {
        PyErr_Format(PyExc_ValueError, "value out of range (%S)", v);
        Py_DECREF(v);
        return nullptr;
    }
    return v;
}

static PyObject *coerce_enum(TypeDesc *t, PyObject *value, PyObject *old) {
    PyObject *v = to_int(value, t->pyclass);
    if (!v) return nullptr;
    long long x = PyLong_AsLongLong(v);
    if (x == -1 && PyErr_Occurred()) { Py_DECREF(v); return nullptr; }
    if (std::binary_search(t->enum_values.begin(), t->enum_values.end(), x)) return v;
    Py_DECREF(v);
    if (g_log_enum) {
        PyObject *r = PyObject_CallFunction(g_log_enum, "Ls", x, t->name.c_str());
        if (!r) return nullptr;
        Py_DECREF(r);
    }
    if (!old) old = t->init;
    Py_INCREF(old);
    return old;
}

static PyObject *coerce_ref(TypeDesc *t, TypeDesc *tmpl, PyObject *value) {
    if (value == Py_None) Py_RETURN_NONE;
    if (tmpl && tmpl->pyclass) {
        int ok = PyObject_IsInstance(value, tmpl->pyclass);
        if (ok < 0) return nullptr;
        if (!ok) {
            PyErr_Format(PyExc_TypeError, "expected an instance of %S but got instance of %S",
                         tmpl->pyclass, (PyObject *)Py_TYPE(value));
            return nullptr;
        }
    }
    (void)t;
    Py_INCREF(value);
    return value;
}

static PyObject *coerce_string(TypeDesc *t, PyObject *value) {
    PyObject *b = as_bytes(value);
    if (!b) return nullptr;
    Py_ssize_t n = PyBytes_GET_SIZE(b);
    if (t->kind == K_SHORTSTRING ? n > 254 : n > 10000) {
        Py_DECREF(b);
        PyErr_SetString(PyExc_ValueError, "string too long");
        return nullptr;
    }
    return b;
}

static PyObject *coerce_bool(PyObject *value) {
    if (PyUnicode_Check(value)) {
        PyObject *low = PyObject_CallMethod(value, "lower", nullptr);
        if (!low) return nullptr;
        bool f = PyUnicode_CompareWithASCIIString(low, "false") == 0 ||
                 PyUnicode_CompareWithASCIIString(value, "0") == 0;
        Py_DECREF(low);
        if (f) Py_RETURN_FALSE;
    }
    int t = PyObject_IsTrue(value);
    if (t < 0) return nullptr;
    return PyBool_FromLong(t);
}

PyObject *coerce_basic(TypeDesc *t, TypeDesc *tmpl, PyObject *value, PyObject *old) {
    switch (t->kind) {
    case K_INT: case K_NUMUVSETS: return coerce_int(t, value);
    case K_FLOAT: return PyNumber_Float(value);
    case K_BOOL: return coerce_bool(value);
    case K_ENUM: return coerce_enum(t, value, old);
    case K_REF: case K_PTR: return coerce_ref(t, tmpl, value);
    case K_STRING: case K_FILEPATH: case K_SIZEDSTRING: case K_SHORTSTRING:
        return coerce_string(t, value);
    case K_LINESTRING: case K_BYTEARRAY: {
        PyObject *b = as_bytes(value);
        if (!b || t->kind == K_BYTEARRAY) return b;
        Py_ssize_t n = PyBytes_GET_SIZE(b);
        const char *s = PyBytes_AS_STRING(b);
        while (n > 0 && s[n - 1] == '\n') --n;
        PyObject *r = PyBytes_FromStringAndSize(s, n);
        Py_DECREF(b);
        return r;
    }
    case K_CHAR:
        if (!PyBytes_Check(value) || PyBytes_GET_SIZE(value) != 1) {
            PyErr_SetString(PyExc_AssertionError, "char must be bytes of length 1");
            return nullptr;
        }
        Py_INCREF(value); return value;
    case K_BYTEMATRIX:
        if (!PyList_Check(value)) { PyErr_SetString(PyExc_AssertionError, "ByteMatrix needs a list"); return nullptr; }
        Py_INCREF(value); return value;
    case K_FILEVERSION:
        PyErr_SetString(PyExc_NotImplementedError, "file version is specified via data");
        return nullptr;
    default:
        Py_INCREF(value); return value;
    }
}

static PyObject *fresh_basic(TypeDesc *t) {
    if (t->kind == K_BYTEMATRIX) return PyList_New(0);
    Py_INCREF(t->init);
    return t->init;
}

PyObject *new_value(TypeDesc *type, TypeDesc *tmpl, PyObject *arg) {
    if (!type) { PyErr_SetString(PyExc_TypeError, "'NoneType' object is not callable"); return nullptr; }
    if (type->is_basic()) return fresh_basic(type);
    return new_struct(type, tmpl, arg);
}

// --------------------------------------------------------------------------
// Struct

static PyObject *make_slot(StructObj *self, const FieldDesc &f) {
    TypeDesc *t = field_type(f, self);
    TypeDesc *tm = field_tmpl(f, self);
    PyObject *arg = field_arg(f, self);
    if (!arg) return nullptr;
    PyObject *v;
    if (f.arr1) {
        v = new_array(t, tm, arg, const_cast<FieldDesc *>(&f), self);
    } else if (!t) {
        v = new_value(t, tm, arg);
    } else if (t->is_basic()) {
        v = fresh_basic(t);
        if (v && f.def) {
            PyObject *c = coerce_basic(t, tm, f.def, v);
            Py_DECREF(v);
            v = c;
        }
    } else {
        v = new_struct(t, tm, arg);
    }
    Py_DECREF(arg);
    return v;
}

int struct_init_slots(StructObj *self, TypeDesc *tmpl, PyObject *arg) {
    ClassDesc *c = self->cls;
    self->tmpl = tmpl;
    Py_XSETREF(self->arg, (Py_XINCREF(arg), arg ? arg : (Py_INCREF(Py_None), Py_None)));
    if (!self->vals) {
        self->vals = (PyObject **)PyMem_Calloc(c->nslots() ? c->nslots() : 1, sizeof(PyObject *));
        if (!self->vals) { PyErr_NoMemory(); return -1; }
    }
    if (c->td->kind == K_BITS) {
        for (int s = 0; s < c->nslots(); ++s) {
            const FieldDesc &f = c->fields[c->slot_field[s]];
            PyObject *v = f.def ? f.def : Py_False;
            if (!f.def) v = PyLong_FromLong(0); else Py_INCREF(v);
            Py_XSETREF(self->vals[s], v);
        }
        return 0;
    }
    for (int s = 0; s < c->nslots(); ++s) {
        PyObject *v = make_slot(self, c->fields[c->slot_field[s]]);
        if (!v) return -1;
        Py_XSETREF(self->vals[s], v);
    }
    return 0;
}

static StructObj *alloc_struct(PyTypeObject *tp, ClassDesc *c) {
    StructObj *o = (StructObj *)tp->tp_alloc(tp, 0);
    if (!o) return nullptr;
    o->cls = c;
    o->vals = nullptr;
    o->arg = nullptr;
    o->tmpl = nullptr;
    return o;
}

PyObject *new_struct(TypeDesc *td, TypeDesc *tmpl, PyObject *arg) {
    StructObj *o = alloc_struct((PyTypeObject *)td->pyclass, td->cls);
    if (!o) return nullptr;
    if (struct_init_slots(o, tmpl, arg) < 0) { Py_DECREF(o); return nullptr; }
    return (PyObject *)o;
}

static PyObject *Struct_new(PyTypeObject *tp, PyObject *args, PyObject *kw) {
    static const char *kwlist[] = {"template", "argument", "parent", nullptr};
    PyObject *tmpl = Py_None, *arg = Py_None, *parent = Py_None;
    if (!PyArg_ParseTupleAndKeywords(args, kw, "|OOO", (char **)kwlist, &tmpl, &arg, &parent))
        return nullptr;
    ClassDesc *c = class_for_type(tp);
    if (!c) return PyErr_Format(PyExc_TypeError, "%s is not a registered NIF struct", tp->tp_name);
    TypeDesc *t = tmpl == Py_None ? nullptr : type_for_class(tmpl);
    if (tmpl != Py_None && !t) return PyErr_Format(PyExc_TypeError, "unknown template %R", tmpl);
    StructObj *o = alloc_struct(tp, c);
    if (!o) return nullptr;
    if (struct_init_slots(o, t, arg) < 0) { Py_DECREF(o); return nullptr; }
    return (PyObject *)o;
}

static int Struct_init(PyObject *, PyObject *, PyObject *) { return 0; }

static int Struct_traverse(StructObj *self, visitproc visit, void *arg) {
    if (self->vals) {
        for (int s = 0; s < self->cls->nslots(); ++s) Py_VISIT(self->vals[s]);
    }
    Py_VISIT(self->arg);
    return 0;
}

static int Struct_clear(StructObj *self) {
    if (self->vals) {
        for (int s = 0; s < self->cls->nslots(); ++s) Py_CLEAR(self->vals[s]);
    }
    Py_CLEAR(self->arg);
    return 0;
}

static void Struct_dealloc(StructObj *self) {
    PyTypeObject *tp = Py_TYPE(self);
    PyObject_GC_UnTrack(self);
    Struct_clear(self);
    PyMem_Free(self->vals);
    self->vals = nullptr;
    tp->tp_free((PyObject *)self);
}

static PyObject *Struct_get_arg(StructObj *self, void *) {
    PyObject *a = self->arg ? self->arg : Py_None;
    Py_INCREF(a); return a;
}

static int Struct_set_arg(StructObj *self, PyObject *v, void *) {
    Py_XINCREF(v);
    Py_XSETREF(self->arg, v);
    return 0;
}

static PyObject *Struct_get_template(StructObj *self, void *) {
    PyObject *c = self->tmpl ? self->tmpl->pyclass : Py_None;
    Py_INCREF(c); return c;
}

extern PyMethodDef Struct_methods[];

static PyGetSetDef Struct_getset[] = {
    {"arg", (getter)Struct_get_arg, (setter)Struct_set_arg, nullptr, nullptr},
    {"_template", (getter)Struct_get_template, nullptr, nullptr, nullptr},
    {nullptr}
};

PyTypeObject StructType = {
    PyVarObject_HEAD_INIT(nullptr, 0)
    "_nifcore_native.Struct",
};

void init_struct_type() {
    StructType.tp_basicsize = sizeof(StructObj);
    StructType.tp_flags = Py_TPFLAGS_DEFAULT | Py_TPFLAGS_BASETYPE | Py_TPFLAGS_HAVE_GC;
    StructType.tp_new = Struct_new;
    StructType.tp_init = Struct_init;
    StructType.tp_dealloc = (destructor)Struct_dealloc;
    StructType.tp_traverse = (traverseproc)Struct_traverse;
    StructType.tp_clear = (inquiry)Struct_clear;
    StructType.tp_methods = Struct_methods;
    StructType.tp_getset = Struct_getset;
}

// --------------------------------------------------------------------------
// Field descriptor

struct FieldObj {
    PyObject_HEAD
    ClassDesc *cls;
    int slot;
    PyObject *name;
};

static PyObject *Field_get(FieldObj *self, PyObject *obj, PyObject *) {
    if (!obj || obj == Py_None) { Py_INCREF(self); return (PyObject *)self; }
    StructObj *s = (StructObj *)obj;
    if (!is_struct(obj) || !s->vals || self->slot >= s->cls->nslots() || !s->vals[self->slot])
        return PyErr_Format(PyExc_AttributeError, "'%s' object has no attribute '%U'",
                            Py_TYPE(obj)->tp_name, self->name);
    const FieldDesc &f = s->cls->fields[s->cls->slot_field[self->slot]];
    PyObject *v = s->vals[self->slot];
    TypeDesc *t = field_type(f, s);
    if (!f.arr1 && s->cls->td->kind != K_BITS && t && t->is_basic()) return basic_get(t, v);
    Py_INCREF(v);
    return v;
}

static int set_bits(StructObj *s, const FieldDesc &f, PyObject *value) {
    if (!PyLong_Check(value)) {
        PyErr_SetString(PyExc_TypeError, "bitstruct attribute must be integer");
        return -1;
    }
    long long x = PyLong_AsLongLong(value);
    if (x == -1 && PyErr_Occurred()) return -1;
    if (f.numbits < 63 && (x >> f.numbits) != 0) {
        PyErr_Format(PyExc_ValueError, "value out of range (%lld)", x);
        return -1;
    }
    Py_INCREF(value);
    Py_XSETREF(s->vals[f.slot], value);
    return 0;
}

static int Field_set(FieldObj *self, PyObject *obj, PyObject *value) {
    StructObj *s = (StructObj *)obj;
    if (!value || !is_struct(obj) || !s->vals || self->slot >= s->cls->nslots()) {
        PyErr_Format(PyExc_AttributeError, "can't set attribute '%U'", self->name);
        return -1;
    }
    const FieldDesc &f = s->cls->fields[s->cls->slot_field[self->slot]];
    if (s->cls->td->kind == K_BITS) return set_bits(s, f, value);
    if (f.arr1) {
        PyErr_Format(PyExc_AttributeError, "can't set attribute '%U'", self->name);
        return -1;
    }
    TypeDesc *t = field_type(f, s);
    PyObject *nv;
    if (t && t->is_basic()) {
        nv = coerce_basic(t, field_tmpl(f, s), value, s->vals[self->slot]);
        if (!nv) return -1;
    } else {
        PyObject *old = s->vals[self->slot];
        if (old && Py_TYPE(old) != Py_TYPE(value)) {
            PyErr_Format(PyExc_TypeError, "expected %s but got %s",
                         Py_TYPE(old)->tp_name, Py_TYPE(value)->tp_name);
            return -1;
        }
        Py_INCREF(value);
        nv = value;
    }
    Py_XSETREF(s->vals[self->slot], nv);
    return 0;
}

static void Field_dealloc(FieldObj *self) {
    Py_XDECREF(self->name);
    Py_TYPE(self)->tp_free((PyObject *)self);
}

PyTypeObject FieldType = {
    PyVarObject_HEAD_INIT(nullptr, 0)
    "_nifcore_native.Field",
};

void init_field_type() {
    FieldType.tp_basicsize = sizeof(FieldObj);
    FieldType.tp_flags = Py_TPFLAGS_DEFAULT;
    FieldType.tp_descr_get = (descrgetfunc)Field_get;
    FieldType.tp_descr_set = (descrsetfunc)Field_set;
    FieldType.tp_dealloc = (destructor)Field_dealloc;
}

PyObject *new_field(ClassDesc *c, int slot) {
    FieldObj *f = PyObject_New(FieldObj, &FieldType);
    if (!f) return nullptr;
    f->cls = c;
    f->slot = slot;
    f->name = c->fields[c->slot_field[slot]].name;
    Py_INCREF(f->name);
    return (PyObject *)f;
}

// --------------------------------------------------------------------------
// Array

StructObj *array_parent(ArrayObj *a) {
    if (!a->parent) return nullptr;
    PyObject *p = nullptr;
    if (PyWeakref_GetRef(a->parent, &p) < 0) { PyErr_Clear(); return nullptr; }
    return (StructObj *)p;
}

static bool eval_count(ArrayObj *a, Expr *e, long long *out) {
    StructObj *p = array_parent(a);
    if (!p) { PyErr_SetString(PyExc_AttributeError, "array has no parent to size it"); return false; }
    bool ok = eval_int(e, p, nullptr, out);
    Py_DECREF(p);
    return ok;
}

bool array_len1(ArrayObj *a, long long *out) {
    if (!a->c1) { PyErr_SetString(PyExc_ValueError, "array has no size expression"); return false; }
    return eval_count(a, a->c1, out);
}

bool array_len2(ArrayObj *a, Py_ssize_t i, long long *out) {
    StructObj *p = array_parent(a);
    if (!p) { PyErr_SetString(PyExc_AttributeError, "array has no parent to size it"); return false; }
    PyObject *v = eval_obj(a->c2, p, nullptr);
    Py_DECREF(p);
    if (!v) return false;
    PyObject *item = v;
    if (!PyLong_Check(v)) {
        item = PySequence_GetItem(v, i);
        Py_DECREF(v);
        if (!item) return false;
    }
    *out = PyLong_AsLongLong(item);
    Py_DECREF(item);
    return !PyErr_Occurred();
}

static ArrayObj *alloc_array(TypeDesc *elem, TypeDesc *elem_tmpl, PyObject *elem_arg) {
    ArrayObj *a = (ArrayObj *)PyType_GenericAlloc(&ArrayType, 0);
    if (!a) return nullptr;
    a->elem = elem;
    a->elem_tmpl = elem_tmpl;
    a->elem_arg = elem_arg ? elem_arg : Py_None;
    Py_INCREF(a->elem_arg);
    a->c1 = a->c2 = nullptr;
    a->c1_obj = a->c2_obj = nullptr;
    a->parent = nullptr;
    a->arg = nullptr;
    a->is_row = false;
    return a;
}

PyObject *new_row(TypeDesc *elem, TypeDesc *elem_tmpl, PyObject *elem_arg) {
    ArrayObj *a = alloc_array(elem, elem_tmpl, elem_arg);
    if (a) a->is_row = true;
    return (PyObject *)a;
}

static int fill(ArrayObj *a, long long n) {
    for (long long i = 0; i < n; ++i) {
        PyObject *v = new_value(a->elem, a->elem_tmpl, a->elem_arg);
        if (!v) return -1;
        int rc = PyList_Append((PyObject *)a, v);
        Py_DECREF(v);
        if (rc < 0) return -1;
    }
    return 0;
}

static int resize_list(PyObject *lst, long long n, ArrayObj *proto) {
    Py_ssize_t old = PyList_GET_SIZE(lst);
    if (n < old) return PyList_SetSlice(lst, n, old, nullptr);
    if (proto) return fill((ArrayObj *)lst, n - old);
    return 0;
}

int array_update_size(ArrayObj *a) {
    long long n1;
    if (!array_len1(a, &n1)) return -1;
    if (!a->c2) {
        if (PyList_GET_SIZE(a) > n1) return PyList_SetSlice((PyObject *)a, n1, PyList_GET_SIZE(a), nullptr);
        return fill(a, n1 - PyList_GET_SIZE(a));
    }
    if (resize_list((PyObject *)a, n1, nullptr) < 0) return -1;
    for (Py_ssize_t i = PyList_GET_SIZE(a); i < n1; ++i) {
        PyObject *row = new_row(a->elem, a->elem_tmpl, a->elem_arg);
        if (!row) return -1;
        int rc = PyList_Append((PyObject *)a, row);
        Py_DECREF(row);
        if (rc < 0) return -1;
    }
    for (Py_ssize_t i = 0; i < PyList_GET_SIZE(a); ++i) {
        long long n2;
        if (!array_len2(a, i, &n2)) return -1;
        PyObject *row = PyList_GET_ITEM(a, i);
        if (!is_array(row)) continue;
        if (resize_list(row, n2, (ArrayObj *)row) < 0) return -1;
    }
    return 0;
}

PyObject *new_array(TypeDesc *elem, TypeDesc *elem_tmpl, PyObject *elem_arg,
                    FieldDesc *f, StructObj *parent) {
    ArrayObj *a = alloc_array(elem, elem_tmpl, elem_arg);
    if (!a) return nullptr;
    a->c1 = f->arr1; a->c2 = f->arr2;
    a->c1_obj = f->arr1_obj; a->c2_obj = f->arr2_obj;
    a->parent = PyWeakref_NewRef((PyObject *)parent, nullptr);
    if (!a->parent || array_update_size(a) < 0) { Py_DECREF(a); return nullptr; }
    return (PyObject *)a;
}

static int Array_traverse(ArrayObj *self, visitproc visit, void *arg) {
    Py_VISIT(self->elem_arg);
    Py_VISIT(self->arg);
    return PyList_Type.tp_traverse((PyObject *)self, visit, arg);
}

static int Array_clear(ArrayObj *self) {
    Py_CLEAR(self->elem_arg);
    Py_CLEAR(self->arg);
    return PyList_Type.tp_clear((PyObject *)self);
}

static void Array_dealloc(ArrayObj *self) {
    Py_CLEAR(self->elem_arg);
    Py_CLEAR(self->arg);
    Py_CLEAR(self->parent);
    PyList_Type.tp_dealloc((PyObject *)self);
}

static int Array_ass_subscript(ArrayObj *self, PyObject *key, PyObject *value) {
    if (value && self->elem && self->elem->is_basic() && PyIndex_Check(key) && !is_array(value)) {
        Py_ssize_t i = PyNumber_AsSsize_t(key, PyExc_IndexError);
        if (i == -1 && PyErr_Occurred()) return -1;
        if (i < 0) i += PyList_GET_SIZE(self);
        if (i < 0 || i >= PyList_GET_SIZE(self)) {
            PyErr_SetString(PyExc_IndexError, "list assignment index out of range");
            return -1;
        }
        PyObject *nv = coerce_basic(self->elem, self->elem_tmpl, value, PyList_GET_ITEM(self, i));
        if (!nv) return -1;
        return PyList_SetItem((PyObject *)self, i, nv);
    }
    return PyList_Type.tp_as_mapping->mp_ass_subscript((PyObject *)self, key, value);
}

static PyMappingMethods Array_mapping;

static PyObject *Array_get_elem(ArrayObj *self, void *) {
    PyObject *c = self->elem ? self->elem->pyclass : Py_None;
    Py_INCREF(c); return c;
}
static PyObject *Array_get_elem_tmpl(ArrayObj *self, void *) {
    PyObject *c = self->elem_tmpl ? self->elem_tmpl->pyclass : Py_None;
    Py_INCREF(c); return c;
}
static PyObject *Array_get_elem_arg(ArrayObj *self, void *) {
    Py_INCREF(self->elem_arg); return self->elem_arg;
}
static int Array_set_elem_arg(ArrayObj *self, PyObject *v, void *) {
    if (!v) v = Py_None;
    Py_INCREF(v); Py_XSETREF(self->elem_arg, v); return 0;
}
static PyObject *Array_get_c1(ArrayObj *self, void *) {
    PyObject *c = self->c1_obj ? self->c1_obj : Py_None;
    Py_INCREF(c); return c;
}
static PyObject *Array_get_c2(ArrayObj *self, void *) {
    PyObject *c = self->c2_obj ? self->c2_obj : Py_None;
    Py_INCREF(c); return c;
}
static PyObject *Array_get_arg(ArrayObj *self, void *) {
    PyObject *c = self->arg ? self->arg : Py_None;
    Py_INCREF(c); return c;
}
static int Array_set_arg(ArrayObj *self, PyObject *v, void *) {
    Py_XINCREF(v); Py_XSETREF(self->arg, v); return 0;
}

static PyGetSetDef Array_getset[] = {
    {"_elementType", (getter)Array_get_elem, nullptr, nullptr, nullptr},
    {"_elementTypeTemplate", (getter)Array_get_elem_tmpl, nullptr, nullptr, nullptr},
    {"_elementTypeArgument", (getter)Array_get_elem_arg, (setter)Array_set_elem_arg, nullptr, nullptr},
    {"_count1", (getter)Array_get_c1, nullptr, nullptr, nullptr},
    {"_count2", (getter)Array_get_c2, nullptr, nullptr, nullptr},
    {"arg", (getter)Array_get_arg, (setter)Array_set_arg, nullptr, nullptr},
    {nullptr}
};

extern PyMethodDef Array_methods[];

PyTypeObject ArrayType = {
    PyVarObject_HEAD_INIT(nullptr, 0)
    "_nifcore_native.Array",
};

void init_array_type() {
    ArrayType.tp_basicsize = sizeof(ArrayObj);
    ArrayType.tp_flags = Py_TPFLAGS_DEFAULT | Py_TPFLAGS_HAVE_GC;
    ArrayType.tp_base = &PyList_Type;
    ArrayType.tp_dealloc = (destructor)Array_dealloc;
    ArrayType.tp_traverse = (traverseproc)Array_traverse;
    ArrayType.tp_clear = (inquiry)Array_clear;
    ArrayType.tp_getset = Array_getset;
    ArrayType.tp_methods = Array_methods;
    Array_mapping.mp_length = PyList_Type.tp_as_mapping->mp_length;
    Array_mapping.mp_subscript = PyList_Type.tp_as_mapping->mp_subscript;
    Array_mapping.mp_ass_subscript = (objobjargproc)Array_ass_subscript;
    ArrayType.tp_as_mapping = &Array_mapping;
}

}  // namespace nc
