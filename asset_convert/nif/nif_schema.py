"""nif.xml loader: the NIF type tables the native core reads and writes by.

`load()` parses ``nif.xml`` (niftools 0.7.1.1, as PyFFI 2.2.3 shipped it) into a
namespace of basic, enum, bitstruct and struct classes carrying the tables PyFFI's
metaclasses built (``_attrs``, ``_attribute_list``, ``_names``, ``_has_links``,
``_has_refs``, ``_has_strings``, ``_games``), so ``nifcore`` mirrors them as before.
Layout corrections are applied afterwards by ``nif_schema_fixes``.

See: docs/commentary/asset_convert_nif_core.md#schema
"""

import os
import re
import xml.etree.ElementTree as ET

from asset_convert.nif.nif_expression import Expression

#: The nif.xml this loader reads.
XML_PATH = os.path.join(os.path.dirname(__file__), 'nif.xml')

_RE_SEP = re.compile(r'[_\W]+')
_RE_DIGITS = re.compile('([0-9]+)|([a-zA-Z]+)')
_RE_CAMEL = re.compile('([A-Z][a-z]*)|([a-z]+)')

# ---------------------------------------------------------------------------
# Names and versions
# ---------------------------------------------------------------------------


def name_parts(name):
    """Split a nif.xml name at symbols, digit runs and camel-case bumps."""
    parts = [next(g for g in groups if g) for part in _RE_SEP.split(str(name))
             for groups in _RE_DIGITS.findall(part)]
    out = []
    for part in parts:
        if re.search('[a-z]', part) and re.search('[A-Z]', part):
            out.extend(next(g for g in groups if g) for groups in _RE_CAMEL.findall(part))
        else:
            out.append(part)
    return out


def name_attribute(name):
    """The Python attribute name of a nif.xml field name ('Num UV Sets' -> 'num_uv_sets')."""
    return '_'.join(part.lower() for part in name_parts(name))


def version_number(version_str):
    """The version integer of a dotted version string; -1 if unsupported."""
    if version_str == '3.03':
        return 0x03000300
    if version_str == 'NS':
        return 0x0A010000
    try:
        digits = [int(x) for x in version_str.split('.')]
    except ValueError:
        return -1
    if not 1 <= len(digits) <= 4 or any(d | 0xff > 0xff for d in digits):
        return -1
    digits += [0] * (4 - len(digits))
    return (digits[0] << 24) + (digits[1] << 16) + (digits[2] << 8) + digits[3]


# ---------------------------------------------------------------------------
# Type bases
# ---------------------------------------------------------------------------


class BasicBase:
    """A basic (non-struct) NIF value type; `kind` names its native storage."""

    kind = ''
    _is_template = False
    _has_links = False
    _has_refs = False
    _has_strings = False


class EnumBase(BasicBase):
    """An enum: an integer of `_numbytes` with named values."""

    kind = 'enum'
    _numbytes = 4
    _enumkeys = ()
    _enumvalues = ()


class StructBase:
    """A struct (compound or block): fields in `_attrs`, inherited ones first."""

    _attrs = ()
    _is_template = False
    _has_links = False
    _has_refs = False
    _has_strings = False

    @classmethod
    def _get_attribute_list(cls):
        """Every field declaration, base classes first."""
        parent = parent_struct(cls)
        return (list(parent._attribute_list) if parent else []) + list(cls._attrs)

    @classmethod
    def _get_names(cls):
        """Every field name, base classes first, duplicates skipped."""
        parent = parent_struct(cls)
        names = list(parent._names) if parent else []
        names.extend(n for n in dict.fromkeys(a.name for a in cls._attrs) if n not in names)
        return names


class BitStructBase(StructBase):
    """A bitstruct: one `_numbytes` integer split into `numbits` fields."""

    _numbytes = 4


def parent_struct(cls):
    """The struct class `cls` inherits fields from, or None."""
    base = cls.__bases__[0]
    return base if base not in (StructBase, BitStructBase) else None


# ---------------------------------------------------------------------------
# Basic types
# ---------------------------------------------------------------------------


def _basic(name, kind, base=BasicBase, **attrs):
    """A basic type class."""
    return type(name, (base,), dict(attrs, kind=kind))


def _int_type(name, size, signed, base=BasicBase, initial=0, kind='int'):
    """An integer basic type of `size` bytes."""
    lo, hi = (-(1 << (8 * size - 1)), (1 << (8 * size - 1)) - 1) if signed else (0, (1 << (8 * size)) - 1)
    return _basic(name, kind, base, _size=size, _min=lo, _max=hi, initial=initial)


def basic_types():
    """{nif.xml name: class} of every basic type; aliases share one class."""
    t = {}
    t['int'] = _int_type('Int', 4, True)
    t['uint'] = t['StringIndex'] = _int_type('UInt', 4, False)
    t['ulittle32'] = _int_type('ULittle32', 4, False, t['uint'])
    t['ushort'] = t['BlockTypeIndex'] = _int_type('UShort', 2, False, t['uint'])
    t['short'] = _int_type('Short', 2, True, t['int'])
    t['byte'] = _int_type('UByte', 1, False, t['int'])
    t['Flags'] = _int_type('Flags', 2, False, t['ushort'])
    t['StringOffset'] = _int_type('StringOffset', 4, True, t['int'], initial=-1)
    t['FileVersion'] = _int_type('FileVersion', 4, False, t['uint'], kind='fileversion')
    t['char'] = _basic('Char', 'char', initial=b'\x00')
    t['float'] = _basic('Float', 'float', initial=0)
    t['bool'] = _basic('bool', 'bool', initial=False)
    t['Ref'] = _basic('Ref', 'ref', _is_template=True, _has_links=True, _has_refs=True, initial=None)
    t['Ptr'] = _basic('Ptr', 'ptr', t['Ref'], _has_refs=False, initial=None)
    t['SizedString'] = _basic('SizedString', 'sizedstring', initial=b'')
    t['string'] = _basic('string', 'string', t['SizedString'], _has_strings=True)
    t['FilePath'] = _basic('FilePath', 'filepath', t['string'])
    t['ShortString'] = _basic('ShortString', 'shortstring', initial=b'')
    t['LineString'] = _basic('LineString', 'linestring', initial=b'')
    t['HeaderString'] = _basic('HeaderString', 'headerstring', initial=None)
    t['ByteArray'] = _basic('ByteArray', 'bytearray', initial=b'')
    t['ByteMatrix'] = _basic('ByteMatrix', 'bytematrix', initial=[])
    return t


# ---------------------------------------------------------------------------
# Default values
# ---------------------------------------------------------------------------


def _int_default(cls, value):
    """An integer default as PyFFI's Int.set_value converts it; None if it cannot."""
    for convert in (int, lambda v: int(v, 16)):
        try:
            val = convert(value)
            break
        except ValueError:
            continue
    else:
        return None
    return val if cls._min <= val <= cls._max else None


def _enum_default(cls, value):
    """An enum default as PyFFI converts it: a number, or a key that is also the option's attribute name.

    An unknown number leaves the enum's first value; anything else fails (None).
    """
    val = _int_default(type('_', (), {'_min': -(1 << 64), '_max': 1 << 64}), value)
    if val is None:
        val = getattr(cls, value, None) if value in cls._enumkeys else None
    if val is None:
        return None
    return val if val in cls._enumvalues else cls._enumvalues[0] if cls._enumvalues else None


def convert_default(type_, value):
    """A nif.xml `default` string converted to `type_`'s value (None if PyFFI's conversion failed)."""
    if not value or not isinstance(type_, type) or not issubclass(type_, BasicBase):
        return None
    kind = type_.kind
    if kind == 'enum':
        return _enum_default(type_, value)
    if kind == 'int':
        return _int_default(type_, value)
    if kind == 'float':
        try:
            return float(value)
        except ValueError:
            return None
    if kind == 'bool':
        return not (value.lower() == 'false' or value == '0')
    if kind in ('sizedstring', 'string', 'filepath'):
        return value.encode('ascii')
    return None


# ---------------------------------------------------------------------------
# Field declarations
# ---------------------------------------------------------------------------


class StructAttribute:
    """One ``<add>`` of a struct: name, type, template, arg, arrays, conditions, versions."""

    def __init__(self, ns, attrs):
        """Read the xml attributes of an ``<add>`` tag (types not yet declared stay names)."""
        self.displayname = attrs['name']
        self.name = name_attribute(self.displayname)
        type_name = attrs['type']
        self.type_ = type(None) if type_name == 'TEMPLATE' else getattr(ns, type_name, type_name)
        self.template = attrs.get('template')
        self.default = convert_default(self.type_, attrs.get('default'))
        arg = attrs.get('arg')
        self.arg = (int(arg) if arg.lstrip('-').isdigit() else name_attribute(arg)) if arg else None
        for key in ('arr1', 'arr2', 'cond', 'vercond'):
            text = attrs.get(key)
            setattr(self, key, Expression(text, name_attribute) if text else None)
        self.ver1 = version_number(attrs['ver1']) if attrs.get('ver1') else None
        self.ver2 = version_number(attrs['ver2']) if attrs.get('ver2') else None
        self.userver = int(attrs['userver']) if attrs.get('userver') else None
        self.is_abstract = attrs.get('abstract') == '1'
        self.doc = ''


class BitStructAttribute:
    """One bit field of a bitstruct."""

    def __init__(self, attrs):
        """Read a ``<bits>`` tag (or a bitflags ``<option>`` turned into one bit)."""
        self.name = name_attribute(attrs['name'])
        self.numbits = int(name_attribute(attrs['numbits']))
        self.default = int(attrs['default']) if attrs.get('default') else None
        self.cond = Expression(attrs['cond'], name_attribute) if attrs.get('cond') else None
        self.ver1 = version_number(attrs['ver1']) if attrs.get('ver1') else None
        self.ver2 = version_number(attrs['ver2']) if attrs.get('ver2') else None
        self.userver = int(attrs['userver']) if attrs.get('userver') else None
        self.doc = ''


# ---------------------------------------------------------------------------
# Table caches
# ---------------------------------------------------------------------------


def _has_flags(cls):
    """Set `cls`'s link/ref/string flags from its own fields (inherited flags kept)."""
    for attr in cls._attrs:
        t = attr.type_
        if t is type(None):
            cls._has_strings = True
            continue
        forward = isinstance(t, str)
        cls._has_links = cls._has_links or forward or t._has_links
        cls._has_refs = cls._has_refs or forward or t._has_refs
        cls._has_strings = cls._has_strings or forward or t._has_strings


def finish_struct(cls):
    """Compute `cls`'s flags and flattened attribute/name lists (as its definition completes)."""
    if not issubclass(cls, BitStructBase):
        _has_flags(cls)
    cls._attribute_list = cls._get_attribute_list()
    cls._names = cls._get_names()


def refresh(ns, changed):
    """Recompute the flattened lists of every struct derived from a class in `changed`."""
    for cls in struct_classes(ns):
        if any(issubclass(cls, c) for c in changed):
            cls._attribute_list = cls._get_attribute_list()
            cls._names = cls._get_names()


def struct_classes(ns):
    """Every struct and bitstruct class of `ns`, bases before subclasses."""
    found = {c for c in vars(ns).values() if isinstance(c, type) and issubclass(c, StructBase)}
    return sorted(found, key=lambda c: len(c.__mro__))


# ---------------------------------------------------------------------------
# Parsing
# ---------------------------------------------------------------------------


class _Loader:
    """Turns nif.xml elements into classes on a namespace, in document order."""

    def __init__(self, ns):
        """Start an empty load into `ns` (basic types already set on it)."""
        self.ns = ns
        self.structs = []

    def version(self, el, games):
        """Register one ``<version>`` and the games listed in its text."""
        num = version_number(el.get('num'))
        self.ns.versions[el.get('num')] = num
        for game in (g.strip() for g in (el.text or '').split(',')):
            games.setdefault(game, []).append(num)

    def enum(self, el):
        """Declare one ``<enum>``."""
        options = el.findall('option')
        keys = [o.get('name') for o in options]
        values = [int(v) if v.lstrip('-').isdigit() else int(v, 16) for v in (o.get('value') for o in options)]
        body = {'_numbytes': getattr(self.ns, el.get('storage'))._size, '_enumkeys': keys,
                '_enumvalues': values, '_min': 0}
        cls = type(el.get('name'), (EnumBase,), body)
        cls._max = (1 << (cls._numbytes * 8)) - 1
        for key, value in zip(keys, values):
            setattr(cls, ''.join(name_parts(key)), value)
        setattr(self.ns, cls.__name__, cls)

    def bitflags(self, el):
        """Declare one ``<bitflags>``: each option is one bit, gaps become reserved bits."""
        attrs = []
        for opt in el.findall('option'):
            gap = int(opt.get('value')) - sum(a.numbits for a in attrs)
            if gap < 0:
                raise ValueError('values of bitflags must be increasing')
            if gap:
                attrs.append(BitStructAttribute({'name': 'Reserved Bits %i' % len(attrs), 'numbits': str(gap)}))
            attrs.append(BitStructAttribute({'name': opt.get('name'), 'numbits': '1'}))
        size = getattr(self.ns, el.get('storage'))._size
        cls = type(el.get('name'), (BitStructBase,), {'_attrs': attrs, '_numbytes': size,
                                                      '_struct': {1: 'B', 2: 'H', 4: 'I'}[size]})
        finish_struct(cls)
        setattr(self.ns, cls.__name__, cls)

    def struct(self, el):
        """Declare one ``<compound>`` or ``<niobject>`` (a basic of the same name wins)."""
        name = el.get('name')
        existing = getattr(self.ns, name, None)
        if isinstance(existing, type) and issubclass(existing, BasicBase):
            return
        base = getattr(self.ns, el.get('inherit')) if el.get('inherit') else StructBase
        body = {'_is_template': el.get('istemplate') == '1', '_games': {},
                '_attrs': [StructAttribute(self.ns, a.attrib) for a in el.findall('add')]}
        for v in el.findall('version'):
            self.version(v, body['_games'])
        cls = type(name, (base,), body)
        finish_struct(cls)
        setattr(self.ns, name, cls)
        self.structs.append(cls)

    def resolve(self):
        """Resolve forward type names and templates; type tests in conditions become classes."""
        by_attr_name = {name_attribute(c.__name__): c for c in self.structs}
        for cls in struct_classes(self.ns):
            if issubclass(cls, BitStructBase):
                continue
            for attr in cls._attrs:
                if isinstance(attr.template, str):
                    attr.template = type(None) if attr.template == 'TEMPLATE' else getattr(self.ns, attr.template)
                if isinstance(attr.type_, str):
                    attr.type_ = getattr(self.ns, attr.type_)
                if attr.cond:
                    attr.cond.map_(lambda x: by_attr_name.get(x, x) if isinstance(x, str) else x)


class NifSchema:
    """Namespace of every NIF type class, by nif.xml name (filled by `load`)."""


def load(path=XML_PATH):
    """A new namespace class holding every type `path` declares."""
    ns = type('NifSchema', (NifSchema,), {'versions': {}, 'games': {}})
    for name, cls in basic_types().items():
        setattr(ns, name, cls)
    loader = _Loader(ns)
    handlers = {'version': lambda el: loader.version(el, ns.games), 'enum': loader.enum,
                'bitflags': loader.bitflags, 'compound': loader.struct, 'niobject': loader.struct}
    for el in ET.parse(path).getroot():
        if el.tag in handlers:
            handlers[el.tag](el)
        elif el.tag != 'basic':
            raise ValueError('nif.xml: unexpected element <%s>' % el.tag)
    loader.resolve()
    return ns
