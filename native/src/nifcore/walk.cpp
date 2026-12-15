// Walks over struct values: links, refs, strings, link fixing, hashing,
// deepcopy, node replacement and the lazy NiObject.tree() iterator.
#include "nifcore.h"

#include <unordered_set>

namespace nc {

// Iterates the active fields of `self` (deduplicated by name) and calls fn(field, slot value).
template <typename Fn> static int for_active(StructObj *self, Ctx *ctx, Fn fn) {
    ClassDesc *c = self->cls;
    std::vector<char> done(c->nslots(), 0);
    for (const FieldDesc &f : c->fields) {
        if (done[f.slot]) continue;
        bool ok;
        if (!field_active(f, self, ctx, &ok)) { if (!ok) return -1; continue; }
        done[f.slot] = 1;
        if (fn(f, self->vals[f.slot]) < 0) return -1;
    }
    return 0;
}

static bool type_has_links(const FieldDesc &f) { return f.type && f.type->has_links; }

// --------------------------------------------------------------------------
// get_links / get_refs

static int links_value(PyObject *v, TypeDesc *t, Ctx *ctx, PyObject *out, bool refs_only);

static int links_array(ArrayObj *a, Ctx *ctx, PyObject *out, bool refs_only) {
    if (!a->elem || !a->elem->has_links) return 0;
    for (Py_ssize_t i = 0; i < PyList_GET_SIZE(a); ++i) {
        PyObject *e = PyList_GET_ITEM(a, i);
        if (a->c2 && is_array(e)) {
            for (Py_ssize_t j = 0; j < PyList_GET_SIZE(e); ++j)
                if (links_value(PyList_GET_ITEM(e, j), a->elem, ctx, out, refs_only) < 0) return -1;
        } else if (links_value(e, a->elem, ctx, out, refs_only) < 0) {
            return -1;
        }
    }
    return 0;
}

static int links_value(PyObject *v, TypeDesc *t, Ctx *ctx, PyObject *out, bool refs_only) {
    if (is_array(v)) return links_array((ArrayObj *)v, ctx, out, refs_only);
    if (!(t && t->is_basic()) && is_struct(v)) return collect_links(v, ctx, out, refs_only);
    if (!t || v == Py_None) return 0;
    if (t->kind == K_REF || (t->kind == K_PTR && !refs_only)) return PyList_Append(out, v);
    return 0;
}

int collect_links(PyObject *v, Ctx *ctx, PyObject *out, bool refs_only) {
    StructObj *self = (StructObj *)v;
    if (!self->cls->td->has_links || self->cls->td->kind == K_BITS) return 0;
    return for_active(self, ctx, [&](const FieldDesc &f, PyObject *val) {
        if (!type_has_links(f)) return 0;
        const FieldDesc &def = self->cls->fields[self->cls->slot_field[f.slot]];
        return links_value(val, field_type(def, self), ctx, out, refs_only);
    });
}

// --------------------------------------------------------------------------
// get_strings

static int strings_value(PyObject *v, TypeDesc *t, Ctx *ctx, PyObject *out) {
    if (!(t && t->is_basic()) && is_struct(v)) return collect_strings(v, ctx, out);
    if (is_array(v)) {
        ArrayObj *a = (ArrayObj *)v;
        if (!a->elem || !a->elem->has_strings) return 0;
        for (Py_ssize_t i = 0; i < PyList_GET_SIZE(a); ++i) {
            PyObject *e = PyList_GET_ITEM(a, i);
            if (a->c2 && is_array(e)) {
                for (Py_ssize_t j = 0; j < PyList_GET_SIZE(e); ++j)
                    if (strings_value(PyList_GET_ITEM(e, j), a->elem, ctx, out) < 0) return -1;
            } else if (strings_value(e, a->elem, ctx, out) < 0) {
                return -1;
            }
        }
        return 0;
    }
    if (t && (t->kind == K_STRING || t->kind == K_FILEPATH) && PyBytes_Check(v) && PyBytes_GET_SIZE(v))
        return PyList_Append(out, v);
    return 0;
}

int collect_strings(PyObject *v, Ctx *ctx, PyObject *out) {
    StructObj *self = (StructObj *)v;
    if (self->cls->td->kind == K_BITS) return 0;
    return for_active(self, ctx, [&](const FieldDesc &f, PyObject *val) {
        if (f.type && !f.type->has_strings) return 0;
        const FieldDesc &def = self->cls->fields[self->cls->slot_field[f.slot]];
        return strings_value(val, field_type(def, self), ctx, out);
    });
}

// --------------------------------------------------------------------------
// fix_links

static PyObject *link_target(TypeDesc *t, TypeDesc *tmpl, Ctx *ctx) {
    if (!ctx->link_stack || ctx->link_pos >= PyList_GET_SIZE(ctx->link_stack)) {
        PyErr_SetString(PyExc_IndexError, "pop from empty link stack");
        return nullptr;
    }
    long long idx = PyLong_AsLongLong(PyList_GET_ITEM(ctx->link_stack, ctx->link_pos++));
    if (idx == -1 && PyErr_Occurred()) return nullptr;
    if ((ctx->version >= 0x0303000D && idx == -1) || (ctx->version < 0x0303000D && idx == 0)) Py_RETURN_NONE;
    PyObject *k = PyLong_FromLongLong(idx);
    PyObject *block = k && ctx->block_dct ? PyDict_GetItemWithError(ctx->block_dct, k) : nullptr;
    if (!block && !PyErr_Occurred()) PyErr_SetObject(PyExc_KeyError, k);
    Py_XDECREF(k);
    if (!block) return nullptr;
    return coerce_basic(t, tmpl, block, nullptr);
}

static int fix_value(PyObject **slot, TypeDesc *t, TypeDesc *tmpl, Ctx *ctx);

static int fix_array(ArrayObj *a, Ctx *ctx) {
    if (!a->elem || !a->elem->has_links) return 0;
    for (Py_ssize_t i = 0; i < PyList_GET_SIZE(a); ++i) {
        PyObject *e = PyList_GET_ITEM(a, i);
        PyObject *lst = (a->c2 && is_array(e)) ? e : nullptr;
        Py_ssize_t n = lst ? PyList_GET_SIZE(lst) : 1;
        for (Py_ssize_t j = 0; j < n; ++j) {
            PyObject *holder = lst ? lst : (PyObject *)a;
            Py_ssize_t at = lst ? j : i;
            PyObject *item = PyList_GET_ITEM(holder, at);
            Py_INCREF(item);
            if (fix_value(&item, a->elem, a->elem_tmpl, ctx) < 0) { Py_DECREF(item); return -1; }
            if (item != PyList_GET_ITEM(holder, at)) {
                if (PyList_SetItem(holder, at, item) < 0) return -1;
            } else {
                Py_DECREF(item);
            }
        }
    }
    return 0;
}

static int fix_value(PyObject **slot, TypeDesc *t, TypeDesc *tmpl, Ctx *ctx) {
    PyObject *v = *slot;
    if (is_array(v)) return fix_array((ArrayObj *)v, ctx);
    if (!(t && t->is_basic()) && is_struct(v)) return fix_links_struct((StructObj *)v, ctx);
    if (!t || (t->kind != K_REF && t->kind != K_PTR)) return 0;
    PyObject *nv = link_target(t, tmpl, ctx);
    if (!nv) return -1;
    Py_XSETREF(*slot, nv);
    return 0;
}

int fix_links_struct(StructObj *self, Ctx *ctx) {
    if (!self->cls->td->has_links || self->cls->td->kind == K_BITS) return 0;
    ClassDesc *c = self->cls;
    std::vector<char> done(c->nslots(), 0);
    for (const FieldDesc &f : c->fields) {
        if (done[f.slot]) continue;
        bool ok;
        if (!field_active(f, self, ctx, &ok)) { if (!ok) return -1; continue; }
        done[f.slot] = 1;
        if (!type_has_links(f)) continue;
        const FieldDesc &def = c->fields[c->slot_field[f.slot]];
        if (fix_value(&self->vals[f.slot], field_type(def, self), field_tmpl(def, self), ctx) < 0) return -1;
    }
    return 0;
}

// --------------------------------------------------------------------------
// get_hash

static PyObject *hash_value(PyObject *v, TypeDesc *t, Ctx *ctx);

PyObject *array_hash(ArrayObj *a, Ctx *ctx) {
    PyObject *out = PyList_New(0);
    for (Py_ssize_t i = 0; out && i < PyList_GET_SIZE(a); ++i) {
        PyObject *e = PyList_GET_ITEM(a, i);
        PyObject *lst = (a->c2 && is_array(e)) ? e : nullptr;
        Py_ssize_t n = lst ? PyList_GET_SIZE(lst) : 1;
        for (Py_ssize_t j = 0; j < n; ++j) {
            PyObject *h = hash_value(lst ? PyList_GET_ITEM(lst, j) : e, a->elem, ctx);
            if (!h || PyList_Append(out, h) < 0) { Py_XDECREF(h); Py_DECREF(out); return nullptr; }
            Py_DECREF(h);
        }
    }
    if (!out) return nullptr;
    PyObject *t = PyList_AsTuple(out);
    Py_DECREF(out);
    return t;
}

static PyObject *hash_basic(PyObject *v, TypeDesc *t, Ctx *ctx) {
    switch (t->kind) {
    case K_FLOAT: {
        PyObject *x = PyNumber_Multiply(v, PyLong_FromLong(200));
        PyObject *r = x ? PyNumber_Long(x) : nullptr;
        Py_XDECREF(x);
        return r;
    }
    case K_CHAR: case K_PTR: case K_HEADERSTRING: Py_RETURN_NONE;
    case K_REF: {
        int truth = PyObject_IsTrue(v);
        if (truth < 0) return nullptr;
        if (!truth) Py_RETURN_NONE;
        return PyObject_CallMethod(v, "get_hash", "O", ctx->data ? ctx->data : Py_None);
    }
    case K_FILEPATH: return PyObject_CallMethod(v, "lower", nullptr);
    case K_BYTEARRAY: {
        Py_hash_t h = PyObject_Hash(v);
        return h == -1 && PyErr_Occurred() ? nullptr : PyLong_FromSsize_t(h);
    }
    case K_BYTEMATRIX: {
        PyObject *out = PyTuple_New(PyList_GET_SIZE(v));
        for (Py_ssize_t i = 0; out && i < PyList_GET_SIZE(v); ++i) {
            Py_hash_t h = PyObject_Hash(PyList_GET_ITEM(v, i));
            if (h == -1 && PyErr_Occurred()) { Py_DECREF(out); return nullptr; }
            PyTuple_SET_ITEM(out, i, PyLong_FromSsize_t(h));
        }
        return out;
    }
    default: Py_INCREF(v); return v;
    }
}

static PyObject *hash_value(PyObject *v, TypeDesc *t, Ctx *ctx) {
    if (is_array(v)) return array_hash((ArrayObj *)v, ctx);
    if (!(t && t->is_basic()) && is_struct(v)) return PyObject_CallMethod(v, "get_hash", "O", ctx->data ? ctx->data : Py_None);
    if (!t) { Py_INCREF(v); return v; }
    return hash_basic(v, t, ctx);
}

PyObject *hash_struct(StructObj *self, Ctx *ctx) {
    PyObject *out = PyList_New(0);
    if (!out) return nullptr;
    bool bits = self->cls->td->kind == K_BITS;
    int rc = for_active(self, ctx, [&](const FieldDesc &f, PyObject *val) {
        const FieldDesc &def = self->cls->fields[self->cls->slot_field[f.slot]];
        PyObject *h = bits ? (Py_INCREF(val), val) : hash_value(val, field_type(def, self), ctx);
        if (!h) return -1;
        int r = PyList_Append(out, h);
        Py_DECREF(h);
        return r;
    });
    if (rc < 0) { Py_DECREF(out); return nullptr; }
    PyObject *t = PyList_AsTuple(out);
    Py_DECREF(out);
    return t;
}

// --------------------------------------------------------------------------
// deepcopy

int deepcopy_struct(StructObj *self, StructObj *src) {
    StructObj *list_owner;
    if (PyObject_TypeCheck((PyObject *)self, Py_TYPE(src))) list_owner = src;
    else if (PyObject_TypeCheck((PyObject *)src, Py_TYPE(self))) list_owner = self;
    else {
        PyErr_Format(PyExc_ValueError, "deepcopy: classes %s and %s unrelated",
                     Py_TYPE(self)->tp_name, Py_TYPE(src)->tp_name);
        return -1;
    }
    Ctx ctx;
    return for_active(list_owner, &ctx, [&](const FieldDesc &f, PyObject *) {
        PyObject *mine = self->vals[f.slot];
        PyObject *theirs = src->vals[f.slot];
        if (is_struct(mine)) {
            PyObject *r = PyObject_CallMethod(mine, "deepcopy", "O", theirs);
            if (!r) return -1;
            Py_DECREF(r);
            return 0;
        }
        if (is_array(mine)) {
            if (array_update_size((ArrayObj *)mine) < 0) return -1;
            return array_deepcopy((ArrayObj *)mine, theirs);
        }
        return PyObject_SetAttr((PyObject *)self, f.name, theirs);
    });
}

static int copy_item(PyObject *holder, Py_ssize_t i, PyObject *src_item) {
    PyObject *mine = PyList_GET_ITEM(holder, i);
    if (is_struct(mine)) {
        PyObject *r = PyObject_CallMethod(mine, "deepcopy", "O", src_item);
        if (!r) return -1;
        Py_DECREF(r);
        return 0;
    }
    if (is_array(mine)) {
        if (array_update_size((ArrayObj *)mine) < 0) return -1;
        return array_deepcopy((ArrayObj *)mine, src_item);
    }
    PyObject *key = PyLong_FromSsize_t(i);
    int rc = key ? PyObject_SetItem(holder, key, src_item) : -1;
    Py_XDECREF(key);
    return rc;
}

int array_deepcopy(ArrayObj *dst, PyObject *src) {
    long long n1;
    if (!array_len1(dst, &n1)) return -1;
    for (long long i = 0; i < n1; ++i) {
        if (i >= PyList_GET_SIZE(dst)) { PyErr_SetString(PyExc_IndexError, "list index out of range"); return -1; }
        PyObject *s = PySequence_GetItem(src, (Py_ssize_t)i);
        if (!s) return -1;
        int rc = 0;
        if (!dst->c2) {
            rc = copy_item((PyObject *)dst, (Py_ssize_t)i, s);
        } else {
            long long n2;
            PyObject *row = PyList_GET_ITEM(dst, i);
            if (!array_len2(dst, (Py_ssize_t)i, &n2)) rc = -1;
            for (long long j = 0; rc == 0 && j < n2; ++j) {
                if (j >= PyList_GET_SIZE(row)) { PyErr_SetString(PyExc_IndexError, "list index out of range"); rc = -1; break; }
                PyObject *sj = PySequence_GetItem(s, (Py_ssize_t)j);
                rc = sj ? copy_item(row, (Py_ssize_t)j, sj) : -1;
                Py_XDECREF(sj);
            }
        }
        Py_DECREF(s);
        if (rc < 0) return -1;
    }
    return 0;
}

// --------------------------------------------------------------------------
// replace_global_node

static int replace_in(PyObject **slot, TypeDesc *t, TypeDesc *tmpl, PyObject *oldb, PyObject *newb) {
    PyObject *v = *slot;
    if (is_array(v)) return replace_node_array((ArrayObj *)v, oldb, newb);
    if (!(t && t->is_basic()) && is_struct(v)) return replace_node_struct((StructObj *)v, oldb, newb);
    if (!t || (t->kind != K_REF && t->kind != K_PTR)) return 0;
    if (v == oldb) {
        PyObject *nv = coerce_basic(t, tmpl, newb, v);
        if (!nv) return -1;
        Py_XSETREF(*slot, nv);
        v = nv;
    }
    if (t->kind == K_REF && v != Py_None) {
        PyObject *r = PyObject_CallMethod(v, "replace_global_node", "OO", oldb, newb);
        if (!r) return -1;
        Py_DECREF(r);
    }
    return 0;
}

int replace_node_array(ArrayObj *a, PyObject *oldb, PyObject *newb) {
    for (Py_ssize_t i = 0; i < PyList_GET_SIZE(a); ++i) {
        PyObject *e = PyList_GET_ITEM(a, i);
        PyObject *lst = (a->c2 && is_array(e)) ? e : (PyObject *)a;
        Py_ssize_t lo = lst == (PyObject *)a ? i : 0;
        Py_ssize_t hi = lst == (PyObject *)a ? i + 1 : PyList_GET_SIZE(lst);
        for (Py_ssize_t j = lo; j < hi; ++j) {
            PyObject *item = PyList_GET_ITEM(lst, j);
            Py_INCREF(item);
            if (replace_in(&item, a->elem, a->elem_tmpl, oldb, newb) < 0) { Py_DECREF(item); return -1; }
            if (item != PyList_GET_ITEM(lst, j)) {
                if (PyList_SetItem(lst, j, item) < 0) return -1;
            } else {
                Py_DECREF(item);
            }
        }
    }
    return 0;
}

int replace_node_struct(StructObj *self, PyObject *oldb, PyObject *newb) {
    if (!self->cls->td->has_links || self->cls->td->kind == K_BITS) return 0;
    Ctx ctx;
    ClassDesc *c = self->cls;
    return for_active(self, &ctx, [&](const FieldDesc &f, PyObject *) {
        if (!type_has_links(f)) return 0;
        const FieldDesc &def = c->fields[c->slot_field[f.slot]];
        return replace_in(&self->vals[f.slot], field_type(def, self), field_tmpl(def, self), oldb, newb);
    });
}

// --------------------------------------------------------------------------
// tree()

struct TreeIterObj {
    PyObject_HEAD
    std::vector<std::pair<PyObject *, Py_ssize_t>> *frames;
    PyObject *expand;       // node whose children are pushed on the next step
    PyObject *block_type;
    PyObject *seen;         // list keeping unique-mode results alive, or nullptr
    std::unordered_set<PyObject *> *seen_set;
    bool follow_all;
    bool started;
    PyObject *root;
};

static int tree_push(TreeIterObj *it, PyObject *node) {
    PyObject *refs = PyObject_CallMethod(node, "get_refs", nullptr);
    if (!refs) return -1;
    if (!PyList_Check(refs)) {
        PyObject *l = PySequence_List(refs);
        Py_DECREF(refs);
        if (!l) return -1;
        refs = l;
    }
    it->frames->push_back({refs, 0});
    return 0;
}

// 1: yield node, 0: skip (maybe descend), -1: error.
static int tree_visit(TreeIterObj *it, PyObject *node) {
    int match = 1;
    if (it->block_type != Py_None) {
        match = PyObject_IsInstance(node, it->block_type);
        if (match < 0) return -1;
    }
    if (match) {
        Py_INCREF(node);
        Py_XSETREF(it->expand, node);
        return 1;
    }
    if (it->follow_all) {
        Py_INCREF(node);
        Py_XSETREF(it->expand, node);
    }
    return 0;
}

static PyObject *tree_step(TreeIterObj *it) {
    if (!it->started) {
        it->started = true;
        int v = tree_visit(it, it->root);
        if (v < 0) return nullptr;
        if (v) { Py_INCREF(it->root); return it->root; }
    }
    for (;;) {
        if (it->expand) {
            PyObject *n = it->expand;
            it->expand = nullptr;
            int rc = tree_push(it, n);
            Py_DECREF(n);
            if (rc < 0) return nullptr;
        }
        if (it->frames->empty()) return nullptr;
        auto &top = it->frames->back();
        if (top.second >= PyList_GET_SIZE(top.first)) {
            Py_DECREF(top.first);
            it->frames->pop_back();
            continue;
        }
        PyObject *child = PyList_GET_ITEM(top.first, top.second++);
        int v = tree_visit(it, child);
        if (v < 0) return nullptr;
        if (v) { Py_INCREF(child); return child; }
    }
}

static PyObject *TreeIter_next(TreeIterObj *it) {
    for (;;) {
        PyObject *n = tree_step(it);
        if (!n || !it->seen_set) return n;
        if (it->seen_set->insert(n).second) {
            if (PyList_Append(it->seen, n) < 0) { Py_DECREF(n); return nullptr; }
            return n;
        }
        Py_DECREF(n);
    }
}

static void TreeIter_dealloc(TreeIterObj *it) {
    for (auto &f : *it->frames) Py_DECREF(f.first);
    delete it->frames;
    delete it->seen_set;
    Py_XDECREF(it->expand);
    Py_XDECREF(it->block_type);
    Py_XDECREF(it->seen);
    Py_XDECREF(it->root);
    Py_TYPE(it)->tp_free((PyObject *)it);
}

PyTypeObject TreeIterType = {PyVarObject_HEAD_INIT(nullptr, 0) "_nifcore_native.TreeIter"};

void init_tree_type() {
    TreeIterType.tp_basicsize = sizeof(TreeIterObj);
    TreeIterType.tp_flags = Py_TPFLAGS_DEFAULT;
    TreeIterType.tp_iter = PyObject_SelfIter;
    TreeIterType.tp_iternext = (iternextfunc)TreeIter_next;
    TreeIterType.tp_dealloc = (destructor)TreeIter_dealloc;
}

PyObject *make_tree_iter(PyObject *root, PyObject *block_type, bool follow_all, bool unique) {
    TreeIterObj *it = PyObject_New(TreeIterObj, &TreeIterType);
    if (!it) return nullptr;
    it->frames = new std::vector<std::pair<PyObject *, Py_ssize_t>>();
    it->expand = nullptr;
    it->block_type = block_type ? block_type : Py_None;
    Py_INCREF(it->block_type);
    if (PyObject_Not(it->block_type) == 1) { Py_DECREF(it->block_type); it->block_type = Py_None; Py_INCREF(Py_None); }
    it->seen = unique ? PyList_New(0) : nullptr;
    it->seen_set = unique ? new std::unordered_set<PyObject *>() : nullptr;
    it->follow_all = follow_all;
    it->started = false;
    Py_INCREF(root);
    it->root = root;
    return (PyObject *)it;
}

}  // namespace nc
