// Native NIF object model: struct/array objects whose fields live in C slots,
// driven by tables extracted from PyFFI's patched NifFormat classes.
// See: docs/commentary/asset_convert_nif_core.md
#pragma once
#define PY_SSIZE_T_CLEAN
#include <Python.h>

#include <cstdint>
#include <string>
#include <unordered_map>
#include <vector>

namespace nc {

enum Kind {
    K_INT, K_FLOAT, K_BOOL, K_CHAR, K_REF, K_PTR, K_STRING, K_FILEPATH,
    K_SIZEDSTRING, K_SHORTSTRING, K_LINESTRING, K_HEADERSTRING, K_FILEVERSION,
    K_BYTEARRAY, K_BYTEMATRIX, K_ENUM, K_NUMUVSETS, K_STRUCT, K_BITS
};

struct ClassDesc;
struct Expr;

// One NIF type: a basic value kind, or a struct/bitstruct class.
struct TypeDesc {
    Kind kind = K_INT;
    std::string name;
    PyObject *pyclass = nullptr;      // class handed to Python (owned)
    int width = 4;                    // bytes on disk for ints/enums/bits
    bool is_signed = false;
    long long minv = 0, maxv = 0;     // int range for setters
    PyObject *init = nullptr;         // initial value of a fresh basic (owned)
    std::vector<long long> enum_values;
    ClassDesc *cls = nullptr;         // struct and bitstruct kinds
    bool has_links = false, has_refs = false, has_strings = false;
    bool is_basic() const { return kind != K_STRUCT && kind != K_BITS; }
};

// One <add> of a struct, in PyFFI `_attribute_list` order (duplicates kept).
struct FieldDesc {
    PyObject *name = nullptr;         // interned attribute name (owned)
    int slot = -1;
    TypeDesc *type = nullptr;         // nullptr: TEMPLATE
    int tmpl_mode = 0;                // 0 none, 1 fixed `tmpl`, 2 instance template
    TypeDesc *tmpl = nullptr;
    int arg_mode = 0;                 // 0 none, 1 constant, 2 slot, 3 python attribute
    long long arg_int = 0;
    int arg_slot = -1;
    PyObject *arg_name = nullptr;
    Expr *arr1 = nullptr, *arr2 = nullptr, *cond = nullptr, *vercond = nullptr;
    PyObject *arr1_obj = nullptr, *arr2_obj = nullptr;   // PyFFI Expressions
    bool has_ver1 = false, has_ver2 = false, has_userver = false;
    long long ver1 = 0, ver2 = 0, userver = 0;
    bool is_abstract = false;
    PyObject *def = nullptr;          // xml default (owned) or nullptr
    int numbits = 0;                  // bitstruct member width
};

struct ClassDesc {
    TypeDesc *td = nullptr;
    std::vector<FieldDesc> fields;
    std::vector<int> slot_field;      // slot -> index of its first FieldDesc
    std::unordered_map<std::string, int> slot_by_name;
    int nslots() const { return (int)slot_field.size(); }
};

// Expression tree compiled from a PyFFI Expression.
enum ExprOp {
    E_INT, E_SLOT, E_ARG, E_VERSION, E_USERVER, E_USERVER2, E_PY, E_TYPE,
    E_EQ, E_NE, E_GE, E_LE, E_AND, E_OR, E_BAND, E_BOR, E_SUB, E_NOT,
    E_GT, E_LT, E_DIV, E_MUL, E_ADD
};

struct Expr {
    ExprOp op = E_INT;
    long long ival = 0;
    int slot = -1;
    PyObject *cls = nullptr;          // E_TYPE: the class tested (borrowed from the registry)
    Expr *l = nullptr, *r = nullptr;
    PyObject *py = nullptr;           // the PyFFI Expression (E_PY fallback)
    bool on_data = false;             // evaluated against the Data, not a struct
};

// The per-call view of a NifFormat.Data.
struct Ctx {
    PyObject *data = nullptr;         // borrowed; nullptr when no data
    bool has_data = false;
    long long version = -1, user_version = 0, user_version_2 = 0;
    bool has_version = false;         // version is not None
    bool has_uv = false;              // user_version is not None
    bool has_versions = false;        // both: vercond applies
    PyObject *string_list = nullptr;  // borrowed list of bytes (read)
    PyObject *string_index = nullptr; // owned dict bytes -> index (write)
    PyObject *link_stack = nullptr;   // borrowed list (read / fix_links)
    Py_ssize_t link_pos = 0;
    PyObject *block_index = nullptr;  // borrowed dict block -> index (write)
    PyObject *block_dct = nullptr;    // borrowed dict index -> block (fix_links)
    bool neosteam = false;
    ~Ctx() { Py_XDECREF(string_index); }
};

// Python object layouts.
struct StructObj {
    PyObject_HEAD
    ClassDesc *cls;
    PyObject **vals;
    PyObject *arg;
    TypeDesc *tmpl;
};

struct ArrayObj {
    PyListObject list;
    TypeDesc *elem;                   // nullptr: element type unresolved (template)
    TypeDesc *elem_tmpl;
    PyObject *elem_arg;
    Expr *c1, *c2;
    PyObject *c1_obj, *c2_obj;
    PyObject *parent;                 // weakref to the owning struct, or nullptr
    PyObject *arg;
    bool is_row;
};

struct Reader {
    const uint8_t *buf = nullptr;
    Py_ssize_t len = 0, pos = 0;
};

struct StreamObj {
    PyObject_HEAD
    PyObject *bytes;
    Reader r;
};

struct WriterObj {
    PyObject_HEAD
    std::string *out;
};

extern PyTypeObject StructType, ArrayType, StreamType, WriterType, FieldType, TreeIterType;

// Registry (types.cpp).
TypeDesc *type_for_class(PyObject *cls);          // borrowed lookup, nullptr if unknown
ClassDesc *class_for_type(PyTypeObject *tp);      // walks the MRO for subclasses
extern PyObject *g_log_enum;                      // callable(value, class_name)
extern PyObject *g_log_warn;                      // callable(message)

// Expressions (expr.cpp).
Expr *compile_expr(PyObject *spec, ClassDesc *owner, bool on_data);
// Evaluate as a Python-truth / count value; returns false with an exception set.
bool eval_int(Expr *e, StructObj *self, Ctx *ctx, long long *out);
PyObject *eval_obj(Expr *e, StructObj *self, Ctx *ctx);   // new reference

// Objects (objects.cpp).
int struct_init_slots(StructObj *self, TypeDesc *tmpl, PyObject *arg);
PyObject *new_struct(TypeDesc *td, TypeDesc *tmpl, PyObject *arg);
PyObject *new_value(TypeDesc *type, TypeDesc *tmpl, PyObject *arg);
PyObject *new_array(TypeDesc *elem, TypeDesc *elem_tmpl, PyObject *elem_arg,
                    FieldDesc *f, StructObj *parent);
PyObject *new_row(TypeDesc *elem, TypeDesc *elem_tmpl, PyObject *elem_arg);
TypeDesc *field_type(const FieldDesc &f, StructObj *self);
TypeDesc *field_tmpl(const FieldDesc &f, StructObj *self);
PyObject *field_arg(const FieldDesc &f, StructObj *self);       // new reference
PyObject *coerce_basic(TypeDesc *t, TypeDesc *tmpl, PyObject *value, PyObject *old); // new ref
PyObject *basic_get(TypeDesc *t, PyObject *stored);             // new reference
bool array_len1(ArrayObj *a, long long *out);
bool array_len2(ArrayObj *a, Py_ssize_t i, long long *out);
StructObj *array_parent(ArrayObj *a);                           // new ref or nullptr
int array_update_size(ArrayObj *a);
bool is_struct(PyObject *o);
bool is_array(PyObject *o);

// Filtering (io.cpp).
bool field_active(const FieldDesc &f, StructObj *self, Ctx *ctx, bool *ok);
bool ctx_from_data(Ctx *ctx, PyObject *data, bool for_write);

// Serialization (io.cpp).
int read_struct(StructObj *self, Reader *r, Ctx *ctx);
int write_struct(StructObj *self, std::string *out, Ctx *ctx);
bool size_struct(StructObj *self, Ctx *ctx, long long *out);
bool reader_from(PyObject *stream, Reader **r);

// Graph walks (walk.cpp).
int collect_links(PyObject *v, Ctx *ctx, PyObject *out, bool refs_only);
int collect_strings(PyObject *v, Ctx *ctx, PyObject *out);
int fix_links_struct(StructObj *self, Ctx *ctx);
PyObject *hash_struct(StructObj *self, Ctx *ctx);
int deepcopy_struct(StructObj *self, StructObj *src);
int array_deepcopy(ArrayObj *dst, PyObject *src);
int replace_node_struct(StructObj *self, PyObject *oldb, PyObject *newb);
PyObject *array_hash(ArrayObj *a, Ctx *ctx);
int replace_node_array(ArrayObj *a, PyObject *oldb, PyObject *newb);
PyObject *make_tree_iter(PyObject *root, PyObject *block_type, bool follow_all, bool unique);

}  // namespace nc
