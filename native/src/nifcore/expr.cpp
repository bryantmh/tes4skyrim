// Compiled PyFFI expressions (cond, vercond, arr1, arr2) with PyFFI's Python
// value semantics; anything outside plain integer logic falls back to the
// PyFFI Expression object itself.
#include "nifcore.h"

#include <cmath>
#include <cstring>

namespace nc {

namespace {

struct EV {
    int t = 0;            // 0 int, 1 float, 2 None, 3 object
    long long i = 0;
    double f = 0;
};

const struct { const char *s; ExprOp op; } kOps[] = {
    {"==", E_EQ}, {"!=", E_NE}, {">=", E_GE}, {"<=", E_LE}, {"&&", E_AND},
    {"||", E_OR}, {"&", E_BAND}, {"|", E_BOR}, {"-", E_SUB}, {"!", E_NOT},
    {">", E_GT}, {"<", E_LT}, {"/", E_DIV}, {"*", E_MUL}, {"+", E_ADD},
};

bool op_from(const char *s, ExprOp *op) {
    for (const auto &k : kOps) {
        if (std::strcmp(k.s, s) == 0) { *op = k.op; return true; }
    }
    return false;
}

// Returns nullptr (no exception) when the spec needs the Python fallback.
Expr *compile_node(PyObject *spec, ClassDesc *owner, bool on_data) {
    if (spec == Py_None) return nullptr;
    if (!PyTuple_Check(spec) || PyTuple_GET_SIZE(spec) < 2) return nullptr;
    const char *tag = PyUnicode_AsUTF8(PyTuple_GET_ITEM(spec, 0));
    if (!tag) { PyErr_Clear(); return nullptr; }
    if (std::strcmp(tag, "i") == 0) {
        int overflow = 0;
        long long v = PyLong_AsLongLongAndOverflow(PyTuple_GET_ITEM(spec, 1), &overflow);
        if (overflow || (v == -1 && PyErr_Occurred())) { PyErr_Clear(); return nullptr; }
        Expr *e = new Expr(); e->op = E_INT; e->ival = v; return e;
    }
    if (std::strcmp(tag, "t") == 0) {
        TypeDesc *t = type_for_class(PyTuple_GET_ITEM(spec, 1));
        if (!t || !t->pyclass || on_data) return nullptr;
        Expr *e = new Expr(); e->op = E_TYPE; e->cls = t->pyclass; return e;
    }
    if (std::strcmp(tag, "n") == 0) {
        const char *name = PyUnicode_AsUTF8(PyTuple_GET_ITEM(spec, 1));
        if (!name) { PyErr_Clear(); return nullptr; }
        Expr *e = new Expr();
        if (on_data) {
            if (!std::strcmp(name, "version")) e->op = E_VERSION;
            else if (!std::strcmp(name, "user_version")) e->op = E_USERVER;
            else if (!std::strcmp(name, "user_version_2")) e->op = E_USERVER2;
            else { delete e; return nullptr; }
            return e;
        }
        if (!std::strcmp(name, "arg")) { e->op = E_ARG; return e; }
        auto it = owner ? owner->slot_by_name.find(name) : decltype(owner->slot_by_name)::iterator();
        if (!owner || it == owner->slot_by_name.end()) { delete e; return nullptr; }
        e->op = E_SLOT; e->slot = it->second;
        return e;
    }
    ExprOp op;
    if (PyTuple_GET_SIZE(spec) != 3 || !op_from(tag, &op)) return nullptr;
    Expr *l = nullptr;
    PyObject *ls = PyTuple_GET_ITEM(spec, 1);
    if (op != E_NOT) {
        l = compile_node(ls, owner, on_data);
        if (!l) return nullptr;
    }
    Expr *r = compile_node(PyTuple_GET_ITEM(spec, 2), owner, on_data);
    if (!r) { delete l; return nullptr; }
    Expr *e = new Expr(); e->op = op; e->l = l; e->r = r;
    return e;
}

// Value of a stored slot object; t=3 for anything not a plain number/None.
EV ev_of(PyObject *v) {
    EV out;
    if (v == Py_None) { out.t = 2; return out; }
    if (PyBool_Check(v)) { out.i = (v == Py_True); return out; }
    if (PyLong_Check(v)) {
        int overflow = 0;
        out.i = PyLong_AsLongLongAndOverflow(v, &overflow);
        if (overflow) out.t = 3;
        return out;
    }
    if (PyFloat_Check(v)) { out.t = 1; out.f = PyFloat_AS_DOUBLE(v); return out; }
    out.t = 3;
    return out;
}

bool truthy(const EV &v) {
    if (v.t == 0) return v.i != 0;
    if (v.t == 1) return v.f != 0.0;
    return false;
}

double as_f(const EV &v) { return v.t == 1 ? v.f : (double)v.i; }

// 0 ok, 1 needs the Python fallback.
int ev(Expr *e, StructObj *self, Ctx *ctx, EV *out);

int ev_binary(Expr *e, const EV &a, const EV &b, EV *out) {
    if (a.t >= 2 || b.t >= 2) {
        if (a.t == 3 || b.t == 3) return 1;
        if (e->op == E_EQ || e->op == E_NE) {
            bool eq = (a.t == 2 && b.t == 2);
            out->t = 0; out->i = (e->op == E_EQ) ? eq : !eq;
            return 0;
        }
        return 1;
    }
    bool fl = (a.t == 1 || b.t == 1);
    out->t = 0;
    switch (e->op) {
    case E_EQ: out->i = fl ? as_f(a) == as_f(b) : a.i == b.i; return 0;
    case E_NE: out->i = fl ? as_f(a) != as_f(b) : a.i != b.i; return 0;
    case E_GE: out->i = fl ? as_f(a) >= as_f(b) : a.i >= b.i; return 0;
    case E_LE: out->i = fl ? as_f(a) <= as_f(b) : a.i <= b.i; return 0;
    case E_GT: out->i = fl ? as_f(a) > as_f(b) : a.i > b.i; return 0;
    case E_LT: out->i = fl ? as_f(a) < as_f(b) : a.i < b.i; return 0;
    case E_BAND: if (fl) return 1; out->i = a.i & b.i; return 0;
    case E_BOR: if (fl) return 1; out->i = a.i | b.i; return 0;
    case E_SUB: if (fl) { out->t = 1; out->f = as_f(a) - as_f(b); } else out->i = a.i - b.i; return 0;
    case E_ADD: if (fl) { out->t = 1; out->f = as_f(a) + as_f(b); } else out->i = a.i + b.i; return 0;
    case E_MUL: if (fl) { out->t = 1; out->f = as_f(a) * as_f(b); } else out->i = a.i * b.i; return 0;
    case E_DIV:
        if (as_f(b) == 0.0) return 1;
        out->t = 1; out->f = as_f(a) / as_f(b); return 0;
    default: return 1;
    }
}

int ev(Expr *e, StructObj *self, Ctx *ctx, EV *out) {
    switch (e->op) {
    case E_INT: out->t = 0; out->i = e->ival; return 0;
    case E_SLOT: *out = ev_of(self->vals[e->slot]); return out->t == 3 ? 1 : 0;
    case E_ARG: *out = ev_of(self->arg ? self->arg : Py_None); return out->t == 3 ? 1 : 0;
    case E_VERSION: out->t = 0; out->i = ctx->version; return 0;
    case E_USERVER: out->t = 0; out->i = ctx->user_version; return 0;
    case E_USERVER2: out->t = 0; out->i = ctx->user_version_2; return 0;
    case E_PY: return 1;
    case E_TYPE: {
        int ok = PyObject_IsInstance((PyObject *)self, e->cls);
        if (ok < 0) { PyErr_Clear(); return 1; }
        out->t = 0; out->i = ok; return 0;
    }
    case E_NOT: {
        EV r; if (ev(e->r, self, ctx, &r)) return 1;
        out->t = 0; out->i = !truthy(r); return 0;
    }
    case E_AND: case E_OR: {
        EV a; if (ev(e->l, self, ctx, &a)) return 1;
        bool short_circuit = (e->op == E_AND) ? !truthy(a) : truthy(a);
        if (a.t == 2) short_circuit = (e->op == E_AND);
        if (short_circuit) { *out = a; return 0; }
        return ev(e->r, self, ctx, out);
    }
    default: {
        EV a, b;
        if (ev(e->l, self, ctx, &a) || ev(e->r, self, ctx, &b)) return 1;
        return ev_binary(e, a, b, out);
    }
    }
}

}  // namespace

Expr *compile_expr(PyObject *spec, ClassDesc *owner, bool on_data) {
    // spec: None, or (pyffi_expression, tree)
    if (spec == Py_None) return nullptr;
    PyObject *pyexpr = PyTuple_GET_ITEM(spec, 0);
    Expr *e = compile_node(PyTuple_GET_ITEM(spec, 1), owner, on_data);
    if (!e) { e = new Expr(); e->op = E_PY; }
    Py_INCREF(pyexpr);
    e->py = pyexpr;
    e->on_data = on_data;
    return e;
}

static PyObject *fallback(Expr *e, StructObj *self, Ctx *ctx) {
    PyObject *target = e->on_data ? (ctx && ctx->data ? ctx->data : Py_None) : (PyObject *)self;
    if (!e->py) { PyErr_SetString(PyExc_RuntimeError, "nifcore: expression without fallback"); return nullptr; }
    return PyObject_CallMethod(e->py, "eval", "O", target);
}

PyObject *eval_obj(Expr *e, StructObj *self, Ctx *ctx) {
    EV v;
    if (ev(e, self, ctx, &v) == 0) {
        if (v.t == 0) return PyLong_FromLongLong(v.i);
        if (v.t == 1) return PyFloat_FromDouble(v.f);
        Py_RETURN_NONE;
    }
    return fallback(e, self, ctx);
}

bool eval_int(Expr *e, StructObj *self, Ctx *ctx, long long *out) {
    EV v;
    if (ev(e, self, ctx, &v) == 0 && v.t <= 1) {
        *out = v.t == 0 ? v.i : (long long)v.f;
        if (v.t == 1 && v.f != std::floor(v.f)) *out = v.f != 0.0;
        return true;
    }
    PyObject *r = fallback(e, self, ctx);
    if (!r) return false;
    int t = PyObject_IsTrue(r);
    if (PyLong_Check(r)) *out = PyLong_AsLongLong(r);
    else *out = t;
    Py_DECREF(r);
    return !PyErr_Occurred();
}

}  // namespace nc
