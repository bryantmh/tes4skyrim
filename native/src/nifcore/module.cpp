// Module entry: the type registry the Python wrapper fills from PyFFI's
// tables, the Struct/Array method tables, and module initialisation.
#include "nifcore.h"

#include <algorithm>

namespace nc {

PyObject *g_log_enum = nullptr;
PyObject *g_log_warn = nullptr;

void init_struct_type();
void init_field_type();
void init_array_type();
void init_io_types();
void init_tree_type();
PyObject *new_field(ClassDesc *c, int slot);
PyObject *struct_read_method(StructObj *self, PyObject *stream, PyObject *data);
PyObject *struct_write_method(StructObj *self, PyObject *stream, PyObject *data);
PyObject *struct_size_method(StructObj *self, PyObject *data);
PyObject *array_size_method(ArrayObj *a, PyObject *data);
PyObject *bits_get_value(StructObj *self, PyObject *data);
int bits_set_value(StructObj *self, long long value, PyObject *data);

// --------------------------------------------------------------------------
// Registry

static std::unordered_map<PyObject *, TypeDesc *> g_by_class;
static std::unordered_map<PyTypeObject *, ClassDesc *> g_by_pytype;

TypeDesc *type_for_class(PyObject *cls) {
    auto it = g_by_class.find(cls);
    return it == g_by_class.end() ? nullptr : it->second;
}

ClassDesc *class_for_type(PyTypeObject *tp) {
    auto it = g_by_pytype.find(tp);
    if (it != g_by_pytype.end()) return it->second;
    PyObject *mro = tp->tp_mro;
    for (Py_ssize_t i = 1; mro && i < PyTuple_GET_SIZE(mro); ++i) {
        auto jt = g_by_pytype.find((PyTypeObject *)PyTuple_GET_ITEM(mro, i));
        if (jt != g_by_pytype.end()) {
            g_by_pytype[tp] = jt->second;
            Py_INCREF(tp);
            return jt->second;
        }
    }
    return nullptr;
}

static TypeDesc *need_type(PyObject *cls) {
    TypeDesc *t = type_for_class(cls);
    if (!t) PyErr_Format(PyExc_KeyError, "nifcore: undeclared type %R", cls);
    return t;
}

static PyObject *m_declare(PyObject *, PyObject *args) {
    PyObject *classes;
    int kind;
    const char *name;
    if (!PyArg_ParseTuple(args, "O!is", &PyTuple_Type, &classes, &kind, &name)) return nullptr;
    TypeDesc *t = new TypeDesc();
    t->kind = (Kind)kind;
    t->name = name;
    Py_ssize_t n = PyTuple_GET_SIZE(classes);
    t->pyclass = PyTuple_GET_ITEM(classes, n - 1);
    Py_INCREF(t->pyclass);
    for (Py_ssize_t i = 0; i < n; ++i) {
        PyObject *c = PyTuple_GET_ITEM(classes, i);
        Py_INCREF(c);
        g_by_class[c] = t;
    }
    if (t->kind == K_STRUCT || t->kind == K_BITS) {
        t->cls = new ClassDesc();
        t->cls->td = t;
        if (PyType_Check(t->pyclass)) {
            g_by_pytype[(PyTypeObject *)t->pyclass] = t->cls;
        }
    }
    Py_RETURN_NONE;
}

static PyObject *m_define_basic(PyObject *, PyObject *args) {
    PyObject *cls, *init, *enums;
    int width, is_signed, links, refs, strings;
    long long minv, maxv;
    if (!PyArg_ParseTuple(args, "OipLLOOppp", &cls, &width, &is_signed, &minv, &maxv, &init, &enums,
                          &links, &refs, &strings)) return nullptr;
    TypeDesc *t = need_type(cls);
    if (!t) return nullptr;
    t->width = width;
    t->is_signed = is_signed;
    t->minv = minv;
    t->maxv = maxv;
    Py_INCREF(init);
    Py_XSETREF(t->init, init);
    t->has_links = links; t->has_refs = refs; t->has_strings = strings;
    if (enums != Py_None) {
        PyObject *seq = PySequence_Fast(enums, "enum values must be a sequence");
        if (!seq) return nullptr;
        for (Py_ssize_t i = 0; i < PySequence_Fast_GET_SIZE(seq); ++i)
            t->enum_values.push_back(PyLong_AsLongLong(PySequence_Fast_GET_ITEM(seq, i)));
        Py_DECREF(seq);
        std::sort(t->enum_values.begin(), t->enum_values.end());
    }
    if (PyErr_Occurred()) return nullptr;
    Py_RETURN_NONE;
}

static bool opt_ll(PyObject *o, bool *has, long long *v) {
    *has = o != Py_None;
    if (*has) *v = PyLong_AsLongLong(o);
    return !PyErr_Occurred();
}

// spec: (name, type_cls, tmpl_mode, tmpl_cls, arg_mode, arg_val, arr1, arr1_obj, arr2, arr2_obj,
//        cond, vercond, ver1, ver2, userver, is_abstract, default, numbits)
static bool parse_field(ClassDesc *c, PyObject *spec, FieldDesc *f, int index) {
    PyObject *name, *type_cls, *tmpl_cls, *arg_val, *ver1, *ver2, *userver, *def, *x[6];
    int tmpl_mode, arg_mode, is_abstract, numbits;
    if (!PyArg_ParseTuple(spec, "UOiOiOOOOOOOOOOpOi", &name, &type_cls, &tmpl_mode, &tmpl_cls, &arg_mode,
                          &arg_val, &x[0], &x[1], &x[2], &x[3], &x[4], &x[5], &ver1, &ver2, &userver,
                          &is_abstract, &def, &numbits)) return false;
    Py_INCREF(name);
    PyUnicode_InternInPlace(&name);
    f->name = name;
    f->type = type_cls == Py_None ? nullptr : need_type(type_cls);
    if (type_cls != Py_None && !f->type) return false;
    f->tmpl_mode = tmpl_mode;
    f->tmpl = tmpl_cls == Py_None ? nullptr : need_type(tmpl_cls);
    if (tmpl_cls != Py_None && !f->tmpl) return false;
    f->arg_mode = arg_mode;
    if (arg_mode == 1) f->arg_int = PyLong_AsLongLong(arg_val);
    if (arg_mode >= 2) { Py_INCREF(arg_val); f->arg_name = arg_val; }
    f->is_abstract = is_abstract;
    f->numbits = numbits;
    if (def != Py_None) { Py_INCREF(def); f->def = def; }
    if (!opt_ll(ver1, &f->has_ver1, &f->ver1) || !opt_ll(ver2, &f->has_ver2, &f->ver2) ||
        !opt_ll(userver, &f->has_userver, &f->userver)) return false;
    auto it = c->slot_by_name.find(PyUnicode_AsUTF8(name));
    if (it == c->slot_by_name.end()) {
        f->slot = c->nslots();
        c->slot_by_name[PyUnicode_AsUTF8(name)] = f->slot;
        c->slot_field.push_back(index);
    } else {
        f->slot = it->second;
    }
    return true;
}

static bool compile_field(ClassDesc *c, PyObject *spec, FieldDesc *f) {
    f->arr1_obj = PyTuple_GET_ITEM(spec, 7); Py_INCREF(f->arr1_obj);
    f->arr2_obj = PyTuple_GET_ITEM(spec, 9); Py_INCREF(f->arr2_obj);
    if (f->arr1_obj == Py_None) { Py_CLEAR(f->arr1_obj); }
    if (f->arr2_obj == Py_None) { Py_CLEAR(f->arr2_obj); }
    f->arr1 = compile_expr(PyTuple_GET_ITEM(spec, 6), c, false);
    f->arr2 = compile_expr(PyTuple_GET_ITEM(spec, 8), c, false);
    f->cond = compile_expr(PyTuple_GET_ITEM(spec, 10), c, false);
    f->vercond = compile_expr(PyTuple_GET_ITEM(spec, 11), c, true);
    if (f->arg_mode == 2) {
        auto it = c->slot_by_name.find(PyUnicode_AsUTF8(f->arg_name));
        if (it == c->slot_by_name.end()) f->arg_mode = 3;
        else f->arg_slot = it->second;
    }
    return !PyErr_Occurred();
}

static PyObject *m_define_struct(PyObject *, PyObject *args) {
    PyObject *cls, *fields;
    int width, links, refs, strings;
    if (!PyArg_ParseTuple(args, "OipppO!", &cls, &width, &links, &refs, &strings, &PyList_Type, &fields))
        return nullptr;
    TypeDesc *t = need_type(cls);
    if (!t) return nullptr;
    if (!t->cls) return PyErr_Format(PyExc_TypeError, "%R is not a struct", cls);
    ClassDesc *c = t->cls;
    t->width = width;
    t->has_links = links; t->has_refs = refs; t->has_strings = strings;
    c->fields.clear(); c->slot_field.clear(); c->slot_by_name.clear();
    Py_ssize_t n = PyList_GET_SIZE(fields);
    c->fields.resize(n);
    for (Py_ssize_t i = 0; i < n; ++i)
        if (!parse_field(c, PyList_GET_ITEM(fields, i), &c->fields[i], (int)i)) return nullptr;
    for (Py_ssize_t i = 0; i < n; ++i)
        if (!compile_field(c, PyList_GET_ITEM(fields, i), &c->fields[i])) return nullptr;
    PyObject *out = PyDict_New();
    for (int s = 0; out && s < c->nslots(); ++s) {
        PyObject *d = new_field(c, s);
        if (!d || PyDict_SetItem(out, c->fields[c->slot_field[s]].name, d) < 0) { Py_XDECREF(d); Py_DECREF(out); return nullptr; }
        Py_DECREF(d);
    }
    return out;
}

static PyObject *m_set_hooks(PyObject *, PyObject *args) {
    PyObject *e, *w;
    if (!PyArg_ParseTuple(args, "OO", &e, &w)) return nullptr;
    Py_INCREF(e); Py_XSETREF(g_log_enum, e);
    Py_INCREF(w); Py_XSETREF(g_log_warn, w);
    Py_RETURN_NONE;
}

static PyObject *m_tree(PyObject *, PyObject *args, PyObject *kw) {
    static const char *kwlist[] = {"root", "block_type", "follow_all", "unique", nullptr};
    PyObject *root, *bt = Py_None;
    int follow = 1, unique = 0;
    if (!PyArg_ParseTupleAndKeywords(args, kw, "O|Opp", (char **)kwlist, &root, &bt, &follow, &unique)) return nullptr;
    return make_tree_iter(root, bt, follow, unique);
}

static PyObject *m_set_raw(PyObject *, PyObject *args) {
    PyObject *o, *name, *v;
    if (!PyArg_ParseTuple(args, "O!UO", &StructType, &o, &name, &v)) return nullptr;
    StructObj *s = (StructObj *)o;
    auto it = s->cls->slot_by_name.find(PyUnicode_AsUTF8(name));
    if (it == s->cls->slot_by_name.end() || !s->vals)
        return PyErr_Format(PyExc_AttributeError, "'%s' has no field '%U'", Py_TYPE(o)->tp_name, name);
    Py_INCREF(v);
    Py_XSETREF(s->vals[it->second], v);
    Py_RETURN_NONE;
}

static PyObject *m_bits_value(PyObject *, PyObject *args) {
    PyObject *o, *data = Py_None;
    if (!PyArg_ParseTuple(args, "O!|O", &StructType, &o, &data)) return nullptr;
    return bits_get_value((StructObj *)o, data);
}

static PyObject *m_bits_populate(PyObject *, PyObject *args) {
    PyObject *o, *data = Py_None;
    long long v;
    if (!PyArg_ParseTuple(args, "O!L|O", &StructType, &o, &v, &data)) return nullptr;
    if (bits_set_value((StructObj *)o, v, data) < 0) return nullptr;
    Py_RETURN_NONE;
}

// --------------------------------------------------------------------------
// Struct methods

static PyObject *opt_data(PyObject *args, PyObject *kw) {
    static const char *kwlist[] = {"data", nullptr};
    PyObject *data = Py_None;
    if (!PyArg_ParseTupleAndKeywords(args, kw, "|O", (char **)kwlist, &data)) return nullptr;
    return data;
}

static PyObject *S_read(StructObj *self, PyObject *args, PyObject *kw) {
    static const char *kwlist[] = {"stream", "data", nullptr};
    PyObject *stream, *data = Py_None;
    if (!PyArg_ParseTupleAndKeywords(args, kw, "O|O", (char **)kwlist, &stream, &data)) return nullptr;
    return struct_read_method(self, stream, data);
}

static PyObject *S_write(StructObj *self, PyObject *args, PyObject *kw) {
    static const char *kwlist[] = {"stream", "data", nullptr};
    PyObject *stream, *data = Py_None;
    if (!PyArg_ParseTupleAndKeywords(args, kw, "O|O", (char **)kwlist, &stream, &data)) return nullptr;
    return struct_write_method(self, stream, data);
}

static PyObject *S_get_size(StructObj *self, PyObject *args, PyObject *kw) {
    PyObject *data = opt_data(args, kw);
    return data ? struct_size_method(self, data) : nullptr;
}

static PyObject *links_common(PyObject *v, PyObject *data, bool refs_only, bool strings) {
    Ctx ctx;
    if (!ctx_from_data(&ctx, data, false)) return nullptr;
    PyObject *out = PyList_New(0);
    if (!out) return nullptr;
    int rc;
    if (is_array(v)) {
        ArrayObj *a = (ArrayObj *)v;
        rc = 0;
        for (Py_ssize_t i = 0; rc == 0 && i < PyList_GET_SIZE(a); ++i) {
            PyObject *e = PyList_GET_ITEM(a, i);
            if (is_struct(e)) rc = strings ? collect_strings(e, &ctx, out) : collect_links(e, &ctx, out, refs_only);
            else if (!strings && e != Py_None && a->elem &&
                     (a->elem->kind == K_REF || (a->elem->kind == K_PTR && !refs_only))) rc = PyList_Append(out, e);
            else if (strings && a->elem && (a->elem->kind == K_STRING || a->elem->kind == K_FILEPATH) &&
                     PyBytes_Check(e) && PyBytes_GET_SIZE(e)) rc = PyList_Append(out, e);
        }
    } else {
        rc = strings ? collect_strings(v, &ctx, out) : collect_links(v, &ctx, out, refs_only);
    }
    if (rc < 0) { Py_DECREF(out); return nullptr; }
    return out;
}

static PyObject *S_get_links(PyObject *self, PyObject *args, PyObject *kw) {
    PyObject *data = opt_data(args, kw);
    return data ? links_common(self, data, false, false) : nullptr;
}

static PyObject *S_get_refs(PyObject *self, PyObject *args, PyObject *kw) {
    PyObject *data = opt_data(args, kw);
    return data ? links_common(self, data, true, false) : nullptr;
}

static PyObject *S_get_strings(PyObject *self, PyObject *args, PyObject *kw) {
    PyObject *data = opt_data(args, kw);
    return data ? links_common(self, data, false, true) : nullptr;
}

static PyObject *fix_links_common(PyObject *v, PyObject *data) {
    Ctx ctx;
    if (!ctx_from_data(&ctx, data, false)) return nullptr;
    PyObject *pos = PyObject_GetAttrString(data, "_link_pos");
    if (pos) { ctx.link_pos = PyLong_AsSsize_t(pos); Py_DECREF(pos); } else PyErr_Clear();
    int rc;
    if (is_struct(v)) {
        rc = fix_links_struct((StructObj *)v, &ctx);
    } else {
        PyErr_SetString(PyExc_TypeError, "fix_links needs a struct");
        rc = -1;
    }
    PyObject *np = PyLong_FromSsize_t(ctx.link_pos);
    int rs = np ? PyObject_SetAttrString(data, "_link_pos", np) : -1;
    Py_XDECREF(np);
    if (rc < 0 || rs < 0) return nullptr;
    Py_RETURN_NONE;
}

static PyObject *S_fix_links(PyObject *self, PyObject *data) { return fix_links_common(self, data); }

static PyObject *S_get_hash(StructObj *self, PyObject *args, PyObject *kw) {
    PyObject *data = opt_data(args, kw);
    if (!data) return nullptr;
    Ctx ctx;
    if (!ctx_from_data(&ctx, data, false)) return nullptr;
    return hash_struct(self, &ctx);
}

static PyObject *S_deepcopy(StructObj *self, PyObject *block) {
    if (!is_struct(block)) return PyErr_Format(PyExc_TypeError, "deepcopy needs a NIF struct");
    if (deepcopy_struct(self, (StructObj *)block) < 0) return nullptr;
    Py_INCREF(self);
    return (PyObject *)self;
}

static PyObject *S_replace_global_node(StructObj *self, PyObject *args, PyObject *) {
    PyObject *oldb, *newb;
    if (!PyArg_ParseTuple(args, "OO", &oldb, &newb)) return nullptr;
    if (replace_node_struct(self, oldb, newb) < 0) return nullptr;
    Py_RETURN_NONE;
}

PyMethodDef Struct_methods[] = {
    {"read", (PyCFunction)(void (*)(void))S_read, METH_VARARGS | METH_KEYWORDS, nullptr},
    {"write", (PyCFunction)(void (*)(void))S_write, METH_VARARGS | METH_KEYWORDS, nullptr},
    {"get_size", (PyCFunction)(void (*)(void))S_get_size, METH_VARARGS | METH_KEYWORDS, nullptr},
    {"get_links", (PyCFunction)(void (*)(void))S_get_links, METH_VARARGS | METH_KEYWORDS, nullptr},
    {"get_refs", (PyCFunction)(void (*)(void))S_get_refs, METH_VARARGS | METH_KEYWORDS, nullptr},
    {"get_strings", (PyCFunction)(void (*)(void))S_get_strings, METH_VARARGS | METH_KEYWORDS, nullptr},
    {"fix_links", (PyCFunction)S_fix_links, METH_O, nullptr},
    {"get_hash", (PyCFunction)(void (*)(void))S_get_hash, METH_VARARGS | METH_KEYWORDS, nullptr},
    {"deepcopy", (PyCFunction)S_deepcopy, METH_O, nullptr},
    {"replace_global_node", (PyCFunction)(void (*)(void))S_replace_global_node, METH_VARARGS | METH_KEYWORDS, nullptr},
    {nullptr}
};

// --------------------------------------------------------------------------
// Array methods

static PyObject *A_update_size(ArrayObj *a, PyObject *) {
    if (array_update_size(a) < 0) return nullptr;
    Py_RETURN_NONE;
}

static PyObject *A_deepcopy(ArrayObj *a, PyObject *block) {
    if (array_deepcopy(a, block) < 0) return nullptr;
    Py_RETURN_NONE;
}

static PyObject *A_get_hash(ArrayObj *a, PyObject *args, PyObject *kw) {
    PyObject *data = opt_data(args, kw);
    if (!data) return nullptr;
    Ctx ctx;
    if (!ctx_from_data(&ctx, data, false)) return nullptr;
    return array_hash(a, &ctx);
}

static PyObject *A_get_size(ArrayObj *a, PyObject *args, PyObject *kw) {
    PyObject *data = opt_data(args, kw);
    return data ? array_size_method(a, data) : nullptr;
}

static PyObject *A_replace_global_node(ArrayObj *a, PyObject *args, PyObject *) {
    PyObject *oldb, *newb;
    if (!PyArg_ParseTuple(args, "OO", &oldb, &newb)) return nullptr;
    if (replace_node_array(a, oldb, newb) < 0) return nullptr;
    Py_RETURN_NONE;
}

PyMethodDef Array_methods[] = {
    {"update_size", (PyCFunction)A_update_size, METH_NOARGS, nullptr},
    {"deepcopy", (PyCFunction)A_deepcopy, METH_O, nullptr},
    {"get_hash", (PyCFunction)(void (*)(void))A_get_hash, METH_VARARGS | METH_KEYWORDS, nullptr},
    {"get_size", (PyCFunction)(void (*)(void))A_get_size, METH_VARARGS | METH_KEYWORDS, nullptr},
    {"get_links", (PyCFunction)(void (*)(void))S_get_links, METH_VARARGS | METH_KEYWORDS, nullptr},
    {"get_refs", (PyCFunction)(void (*)(void))S_get_refs, METH_VARARGS | METH_KEYWORDS, nullptr},
    {"get_strings", (PyCFunction)(void (*)(void))S_get_strings, METH_VARARGS | METH_KEYWORDS, nullptr},
    {"replace_global_node", (PyCFunction)(void (*)(void))A_replace_global_node, METH_VARARGS | METH_KEYWORDS, nullptr},
    {nullptr}
};

// --------------------------------------------------------------------------
// Module

static PyMethodDef module_methods[] = {
    {"declare", (PyCFunction)m_declare, METH_VARARGS, nullptr},
    {"define_basic", (PyCFunction)m_define_basic, METH_VARARGS, nullptr},
    {"define_struct", (PyCFunction)m_define_struct, METH_VARARGS, nullptr},
    {"set_hooks", (PyCFunction)m_set_hooks, METH_VARARGS, nullptr},
    {"tree", (PyCFunction)(void (*)(void))m_tree, METH_VARARGS | METH_KEYWORDS, nullptr},
    {"set_raw", (PyCFunction)m_set_raw, METH_VARARGS, nullptr},
    {"bits_value", (PyCFunction)m_bits_value, METH_VARARGS, nullptr},
    {"bits_populate", (PyCFunction)m_bits_populate, METH_VARARGS, nullptr},
    {nullptr}
};

static PyModuleDef module_def = {PyModuleDef_HEAD_INIT, "_nifcore_native", nullptr, -1, module_methods};

}  // namespace nc

PyMODINIT_FUNC PyInit__nifcore_native(void) {
    using namespace nc;
    init_struct_type();
    init_field_type();
    init_array_type();
    init_io_types();
    init_tree_type();
    PyTypeObject *types[] = {&StructType, &FieldType, &ArrayType, &StreamType, &WriterType, &TreeIterType};
    for (PyTypeObject *t : types)
        if (PyType_Ready(t) < 0) return nullptr;
    PyObject *m = PyModule_Create(&module_def);
    if (!m) return nullptr;
    const char *names[] = {"Struct", "Field", "Array", "Stream", "Writer", "TreeIter"};
    for (int i = 0; i < 6; ++i) {
        Py_INCREF(types[i]);
        if (PyModule_AddObject(m, names[i], (PyObject *)types[i]) < 0) return nullptr;
    }
    return m;
}
