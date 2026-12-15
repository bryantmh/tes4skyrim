"""Native NIF object model: ``NifFormat`` built from nif.xml over ``_nifcore_native``.

`nif_schema` loads nif.xml (with `nif_schema_fixes` applied); every struct class gets a Python class over
the native ``Struct`` base, whose fields live in C slots; reading, writing, sizing, links, strings, hashing,
deepcopy and ``tree()`` run in C++. The helper methods (`nif_math`, `nif_scene`, `nif_geometry`,
`nif_skin_partition`) give conversion code PyFFI's API.

See: docs/commentary/asset_convert_nif_core.md
"""

import logging

from asset_convert.nif import nif_geometry, nif_math, nif_scene, nif_schema, nif_schema_fixes, nif_skin_partition
from asset_convert.nif.nif_behavior_patches import apply_behavior_patches
from asset_convert.nif.nifcore_data import make_data_class
from core.native_ext import load_native

_core = load_native('_nifcore_native')

# ---------------------------------------------------------------------------
# Public helpers
# ---------------------------------------------------------------------------

#: The native array type every NIF array attribute is (a ``list`` subclass).
Array = _core.Array


def set_raw(struct, name, value):
    """Store `value` in field `name` as is, skipping the setter's enum and range checks."""
    _core.set_raw(struct, name, value)


class NifError(Exception):
    """A NIF file or tree that cannot be read, written or converted as asked."""

# ---------------------------------------------------------------------------
# Kinds
# ---------------------------------------------------------------------------


#: Native value kinds, in the order of nc::Kind in native/src/nifcore/nifcore.h.
(K_INT, K_FLOAT, K_BOOL, K_CHAR, K_REF, K_PTR, K_STRING, K_FILEPATH, K_SIZEDSTRING, K_SHORTSTRING,
 K_LINESTRING, K_HEADERSTRING, K_FILEVERSION, K_BYTEARRAY, K_BYTEMATRIX, K_ENUM, K_NUMUVSETS,
 K_STRUCT, K_BITS) = range(19)

#: {nif_schema basic kind: native kind}.
_KINDS = {'int': K_INT, 'float': K_FLOAT, 'bool': K_BOOL, 'char': K_CHAR, 'ref': K_REF, 'ptr': K_PTR,
          'string': K_STRING, 'filepath': K_FILEPATH, 'sizedstring': K_SIZEDSTRING, 'shortstring': K_SHORTSTRING,
          'linestring': K_LINESTRING, 'headerstring': K_HEADERSTRING, 'fileversion': K_FILEVERSION,
          'bytearray': K_BYTEARRAY, 'bytematrix': K_BYTEMATRIX, 'enum': K_ENUM, 'numuvsets': K_NUMUVSETS}


def _define_basic(cls):
    """Register one basic or enum class with the native core."""
    kind = _KINDS[cls.kind]
    _core.declare((cls,), kind, cls.__name__)
    width, signed, lo, hi, enums, initial = 4, False, 0, 0, None, getattr(cls, 'initial', None)
    if kind in (K_INT, K_NUMUVSETS):
        width, signed, lo, hi = cls._size, cls._min < 0, cls._min, cls._max
    elif kind == K_ENUM:
        width, enums, initial = cls._numbytes, list(cls._enumvalues), cls._enumvalues[0]
    _core.define_basic(cls, width, signed, lo, hi, initial, enums, cls._has_links, cls._has_refs, cls._has_strings)


# ---------------------------------------------------------------------------
# Struct field tables
# ---------------------------------------------------------------------------


def _expr_tree(node):
    """Native spec of one Expression node: ('i', n), ('n', name), ('t', class), (op, l, r) or ('py',)."""
    if node is None:
        return None
    if isinstance(node, int):
        return ('i', node)
    if isinstance(node, str):
        return ('n', node) if node and node != '""' and '.' not in node else ('py',)
    if isinstance(node, type):
        return ('t', node)
    if not hasattr(node, '_op'):
        return ('py',)
    left = _expr_tree(node._left)
    if not node._op:
        return left
    return (node._op, left, _expr_tree(node._right))


def _expr_spec(expr):
    """(expression, tree) for the native compiler, or None."""
    return None if expr is None else (expr, _expr_tree(expr))


def _template_mode(attr):
    """(mode, class) of an attribute's template: none, fixed class, or the instance's."""
    tmpl = getattr(attr, 'template', None)
    if tmpl is None:
        return 0, None
    return (2, None) if tmpl is type(None) else (1, tmpl)


def _arg_mode(attr):
    """(mode, value) of an attribute's ARG: none, constant, or a named attribute."""
    arg = getattr(attr, 'arg', None)
    if arg is None:
        return 0, None
    return (1, arg) if isinstance(arg, int) else (2, arg)


def _field_spec(attr):
    """The native field tuple of one struct or bitstruct attribute."""
    type_ = getattr(attr, 'type_', None)
    type_cls = None if type_ is None or type_ is type(None) else type_
    arr1, arr2 = getattr(attr, 'arr1', None), getattr(attr, 'arr2', None)
    return (attr.name, type_cls, *_template_mode(attr), *_arg_mode(attr),
            _expr_spec(arr1), arr1, _expr_spec(arr2), arr2,
            _expr_spec(attr.cond), _expr_spec(getattr(attr, 'vercond', None)),
            attr.ver1, attr.ver2, attr.userver, bool(getattr(attr, 'is_abstract', False)), attr.default,
            int(getattr(attr, 'numbits', 0) or 0))


def _define_struct(cls):
    """Register a struct's field table; returns {name: native field descriptor}."""
    width = cls._numbytes if issubclass(cls, nif_schema.BitStructBase) else 0
    return _core.define_struct(cls, width, cls._has_links, cls._has_refs, cls._has_strings,
                               [_field_spec(a) for a in cls._attribute_list])


# ---------------------------------------------------------------------------
# Root classes
# ---------------------------------------------------------------------------


def _active_attributes(self, data=None):
    """The attributes `data`'s version and user version keep whose conditions hold, first of each name."""
    version, user_version = (data.version, data.user_version) if data is not None else (None, None)
    names = set()
    for attr in self._attribute_list:
        if version is not None and ((attr.ver1 is not None and version < attr.ver1)
                                    or (attr.ver2 is not None and version > attr.ver2)):
            continue
        if attr.userver is not None and user_version is not None and user_version != attr.userver:
            continue
        if attr.cond is not None and not attr.cond.eval(self):
            continue
        vercond = getattr(attr, 'vercond', None)
        if version is not None and user_version is not None and vercond is not None and not vercond.eval(data):
            continue
        if attr.name not in names:
            names.add(attr.name)
            yield attr


class NifStruct(_core.Struct):
    """Base of every NIF struct class; `_ns` is the NifFormat namespace its helpers build objects in."""

    _ns = None
    _attrs = ()
    _attribute_list = ()
    _names = ()
    _has_links = False
    _has_refs = False
    _has_strings = False
    _is_template = False
    _get_attribute_list = nif_schema.StructBase.__dict__['_get_attribute_list']
    _get_names = nif_schema.StructBase.__dict__['_get_names']
    _get_filtered_attribute_list = _active_attributes

    def tree(self):
        """Yield self: a plain struct has no tree below it."""
        yield self

    def get_global_child_nodes(self, edge_filter=None):
        """Yield the blocks this struct references."""
        yield from self.get_refs()

    def get_global_iterator(self, edge_filter=None):
        """Self, then every block below it, depth first (repeats included)."""
        yield self
        for child in self.get_global_child_nodes():
            yield from child.get_global_iterator()

    def get_global_display(self):
        """The block's name, as text."""
        name = getattr(self, 'name', None)
        return name.decode('ascii', 'replace') if isinstance(name, bytes) else str(name or '')

    def __str__(self):
        """One line per active attribute."""
        lines = ['%s instance at 0x%08X' % (self.__class__, id(self))]
        for attr in self._get_filtered_attribute_list():
            lines.append('* %s : %s' % (attr.name, getattr(self, attr.name)))
        return '\n'.join(lines) + '\n'


class NifBits(NifStruct):
    """Base of bitstruct classes: integer view of the packed flags."""

    def get_attributes_values(self, data):
        """The packed integer of the active bit fields."""
        return _core.bits_value(self, data)

    def populate_attribute_values(self, value, data):
        """Unpack `value` into the active bit fields."""
        _core.bits_populate(self, value, data)

    def __int__(self):
        """The packed integer, ignoring version filters."""
        return _core.bits_value(self, None)

    def __and__(self, other):
        """Packed integer AND `other`."""
        return int(self) & int(other)

    def __or__(self, other):
        """Packed integer OR `other`."""
        return int(self) | int(other)


def _niobject_tree(self, block_type=None, follow_all=True, unique=False):
    """Every block at or below self, depth first; only `block_type` ones if given (native)."""
    return _core.tree(self, block_type, follow_all, unique)


# ---------------------------------------------------------------------------
# Namespace
# ---------------------------------------------------------------------------


#: Each module's {struct name: {method name: function}}, attached in this order.
_HELPER_MODULES = (nif_math, nif_scene, nif_geometry, nif_skin_partition)

#: Class attributes callers and tools read from struct classes.
_CLASS_ATTRS = ('_attrs', '_attribute_list', '_names', '_has_links', '_has_refs', '_has_strings',
                '_is_template', '_games', '_numbytes', '_struct')


class NifFormat:
    """The NifFormat namespace (filled by `build`)."""

    NifError = NifError
    EPSILON = nif_math.EPSILON
    version_number = staticmethod(nif_schema.version_number)


def _struct_class(cls, classes):
    """The namespace class of schema struct `cls`, made over its parent's (declared natively)."""
    parent = nif_schema.parent_struct(cls)
    is_bits = issubclass(cls, nif_schema.BitStructBase)
    base = classes[parent] if parent is not None else (NifBits if is_bits else NifStruct)
    body = {k: getattr(cls, k) for k in _CLASS_ATTRS if hasattr(cls, k)}
    body['__module__'] = __name__
    made = type(cls.__name__, (base,), body)
    _core.declare((cls, made), K_BITS if is_bits else K_STRUCT, cls.__name__)
    return made


def _define_fields(cls, made, inherited):
    """Define `cls`'s fields natively and attach their descriptors to `made`; all its descriptor names."""
    descriptors = _define_struct(cls)
    for name, desc in descriptors.items():
        if name not in inherited:
            setattr(made, name, desc)
    return set(descriptors)


def _attach_helpers(ns):
    """Set every helper module's methods on the namespace classes they name."""
    for module in _HELPER_MODULES:
        for struct_name, methods in module.HELPERS.items():
            for name, func in methods.items():
                setattr(getattr(ns, struct_name), name, func)


def _log_enum(value, name):
    """The message for an enum value outside the enum."""
    logging.getLogger('nif.enum').error('invalid enum value (%i) for %s' % (value, name))


def _log_missing_ref(type_name):
    """The warning for a reference to a block outside the tree."""
    logging.getLogger('nif.ref').warning('%s block is missing from the nif tree: omitting reference'
                                               % type_name)


def _basic_classes(schema, structs) -> dict:
    """{class: None} of every basic or enum class the schema names or a field uses, in a stable order."""
    is_basic = lambda t: isinstance(t, type) and issubclass(t, nif_schema.BasicBase)
    found = dict.fromkeys(v for v in vars(schema).values() if is_basic(v))
    for cls in structs:
        for attr in cls._attribute_list:
            found.update(dict.fromkeys(t for t in (getattr(attr, 'type_', None), getattr(attr, 'template', None))
                                       if is_basic(t)))
    return found


def build():
    """Fill `NifFormat` from nif.xml; returns it."""
    schema = nif_schema_fixes.apply(nif_schema.load())
    structs = nif_schema.struct_classes(schema)
    classes, fields = {}, {}
    for cls in structs:
        classes[cls] = _struct_class(cls, classes)
    for cls in _basic_classes(schema, structs):
        _define_basic(cls)
    for name, value in vars(schema).items():
        if isinstance(value, type) and issubclass(value, nif_schema.BasicBase):
            setattr(NifFormat, name, value)
    for cls in structs:
        parent = nif_schema.parent_struct(cls)
        fields[cls] = _define_fields(cls, classes[cls], fields[parent] if parent is not None else set())
        setattr(NifFormat, cls.__name__, classes[cls])
    NifFormat.versions, NifFormat.games = schema.versions, schema.games
    NifStruct._ns = NifFormat
    _attach_helpers(NifFormat)
    NifFormat.NiObject.tree = _niobject_tree
    NifFormat.Data = make_data_class(NifFormat, _core)
    _core.set_hooks(_log_enum, _log_missing_ref)
    apply_behavior_patches(NifFormat)
    return NifFormat


build()
