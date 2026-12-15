"""Vector and matrix methods of the NIF math structs (Vector3, Vector4, TexCoord, Matrix33, Matrix44, InertiaMatrix).

Ported from PyFFI 2.2.3 (BSD; see PYFFI_LICENSE.rst) with its exact arithmetic: every sum adds its terms left
to right in PyFFI's order (never `sum()`, which compensates since Python 3.12), comparisons use EPSILON, and a
scalar is a Python `float` or `int` only. `HELPERS` maps each struct name to its methods for ``nifcore``.

See: docs/commentary/asset_convert_nif_core.md#ported-helpers
"""

import logging
import math
import operator

#: The comparison tolerance PyFFI's NifFormat used.
EPSILON = 0.0001

_ROWS33 = (('m_11', 'm_12', 'm_13'), ('m_21', 'm_22', 'm_23'), ('m_31', 'm_32', 'm_33'))
_ROWS34 = tuple(row + ('m_%s4' % row[0][2],) for row in _ROWS33)
_ROWS44 = _ROWS34 + (('m_41', 'm_42', 'm_43', 'm_44'),)
_M33 = sum(_ROWS33, ())
_M34 = sum(_ROWS34, ())
_M44 = sum(_ROWS44, ())

#: Fields each struct's element-wise arithmetic, copies and comparisons cover.
_FIELDS = {'Vector3': ('x', 'y', 'z'), 'Vector4': ('x', 'y', 'z', 'w'), 'TexCoord': ('u', 'v'),
           'Matrix33': _M33, 'Matrix44': _M44, 'InertiaMatrix': _M33}

# ---------------------------------------------------------------------------
# Shared pieces
# ---------------------------------------------------------------------------


def _is_scalar(x) -> bool:
    """Whether `x` is a scalar operand (PyFFI accepted float and int only)."""
    return isinstance(x, (float, int))


def _new(self, name, values, fields):
    """A new `name` struct of `self`'s namespace with `fields` set to `values`."""
    out = getattr(self._ns, name)()
    for field, value in zip(fields, values):
        setattr(out, field, value)
    return out


def _dot(terms):
    """The products in `terms` added left to right."""
    terms = iter(terms)
    acc = next(terms)
    for term in terms:
        acc = acc + term
    return acc


def _elementwise(self, x, op, verb, reverse=False):
    """`self` op `x` per field, for a scalar or a struct of the same type."""
    name = type(self).__name__
    fields = _FIELDS[name]
    if _is_scalar(x):
        vals = [op(x, getattr(self, f)) if reverse else op(getattr(self, f), x) for f in fields]
    elif not reverse and isinstance(x, getattr(self._ns, name)):
        vals = [op(getattr(self, f), getattr(x, f)) for f in fields]
    else:
        raise TypeError('do not know how to %s %s and %s' % (verb, name, x.__class__))
    return _new(self, name, vals, fields)


def _scaled(self, x, op, verb):
    """`self` op scalar `x` per field."""
    if not _is_scalar(x):
        raise TypeError('do not know how to %s %s by %s' % (verb, type(self).__name__, x.__class__))
    return _elementwise(self, x, op, verb)


def _divide(self, x):
    """`self` / scalar `x` per field (PyFFI's __div__, also its __truediv__)."""
    return _scaled(self, x, operator.truediv, 'divide')


def _close(self, other, fields) -> bool:
    """Whether every field of `self` and `other` is within EPSILON."""
    return all(abs(getattr(self, f) - getattr(other, f)) <= EPSILON for f in fields)


def _equal(self, other, allow_none, fields=None):
    """PyFFI's `==`: field-wise within EPSILON; None is unequal where PyFFI allowed it, else a TypeError."""
    name = type(self).__name__
    if allow_none and other is None:
        return False
    if not isinstance(other, getattr(self._ns, name)):
        raise TypeError('do not know how to compare %s and %s' % (name, other.__class__))
    return _close(self, other, fields or _FIELDS[name])


def _identity_values(fields):
    """1.0 on the diagonal (m_ii) and 0.0 elsewhere, per field."""
    return [1.0 if f[2] == f[3] else 0.0 for f in fields]


def _set_identity(self, fields):
    """Set `fields` to the identity matrix."""
    for field, value in zip(fields, _identity_values(fields)):
        setattr(self, field, value)


def _is_identity(self, fields) -> bool:
    """Whether `fields` are within EPSILON of the identity matrix."""
    return all(abs(getattr(self, f) - v) <= EPSILON for f, v in zip(fields, _identity_values(fields)))


def _copy(self, fields):
    """A copy of `self` with `fields` copied."""
    return _new(self, type(self).__name__, [getattr(self, f) for f in fields], fields)


def _rows(self, rows):
    """The matrix as a list of rows."""
    return [[getattr(self, f) for f in row] for row in rows]


def _matrix_text(self, rows):
    """PyFFI's matrix text: one bracketed %6.3f row per line."""
    return ''.join('[ %s ]\n' % ' '.join('%6.3f' % getattr(self, f) for f in row) for row in rows)


def _sup_norm(self):
    """The largest absolute entry of `as_list()`."""
    return max(max(abs(elem) for elem in row) for row in self.as_list())


def _product(self, x, rows):
    """The matrix product self * x over `rows` (row i, column j: terms added left to right)."""
    cols = list(zip(*rows))
    vals = [_dot(getattr(self, a) * getattr(x, b) for a, b in zip(row, col)) for row in rows for col in cols]
    return _new(self, type(self).__name__, vals, sum(rows, ()))


# ---------------------------------------------------------------------------
# Vector3, Vector4, TexCoord
# ---------------------------------------------------------------------------


def _vector3_mul(self, x):
    """Vector3 * scalar, the dot product with a Vector3, or the row vector times a Matrix33/Matrix44."""
    ns = self._ns
    if _is_scalar(x):
        return _elementwise(self, x, operator.mul, 'multiply')
    if isinstance(x, ns.Vector3):
        return self.x * x.x + self.y * x.y + self.z * x.z
    if isinstance(x, ns.Matrix33):
        vals = [_dot(getattr(self, a) * getattr(x, b) for a, b in zip('xyz', col)) for col in zip(*_ROWS33)]
        return _new(self, 'Vector3', vals, 'xyz')
    if isinstance(x, ns.Matrix44):
        return self * x.get_matrix_33() + x.get_translation()
    raise TypeError('do not know how to multiply Vector3 with %s' % x.__class__)


def _texcoord_mul(self, x):
    """TexCoord * scalar, or the dot product with a TexCoord."""
    if _is_scalar(x):
        return _elementwise(self, x, operator.mul, 'multiply')
    if isinstance(x, self._ns.TexCoord):
        return self.u * x.u + self.v * x.v
    raise TypeError('do not know how to multiply TexCoord with %s' % x.__class__)


def _negate(self):
    """The struct with every field negated."""
    fields = _FIELDS[type(self).__name__]
    return _new(self, type(self).__name__, [-getattr(self, f) for f in fields], fields)


def _vector3_crossproduct(self, x):
    """The cross product self x `x`."""
    if not isinstance(x, self._ns.Vector3):
        raise TypeError('do not know how to calculate crossproduct of Vector3 and %s' % x.__class__)
    return _new(self, 'Vector3', [self.y * x.z - self.z * x.y, self.z * x.x - self.x * x.z,
                                  self.x * x.y - self.y * x.x], 'xyz')


def _vector3_norm(self, sqrt=math.sqrt):
    """The vector's length."""
    return sqrt(self.x * self.x + self.y * self.y + self.z * self.z)


def _vector3_normalize(self, ignore_error=False, sqrt=math.sqrt):
    """Scale to unit length; a zero vector raises ZeroDivisionError unless `ignore_error`."""
    try:
        factor = 1.0 / sqrt(self.x * self.x + self.y * self.y + self.z * self.z)
    except ZeroDivisionError:
        if not ignore_error:
            raise
        return
    self.x *= factor
    self.y *= factor
    self.z *= factor


def _texcoord_normalize(self):
    """Scale to unit length; raises ZeroDivisionError below EPSILON."""
    r = (self.u * self.u + self.v * self.v) ** 0.5
    if r < EPSILON:
        raise ZeroDivisionError('cannot normalize vector %s' % self)
    self.u /= r
    self.v /= r


def _vector_text(self):
    """PyFFI's vector text: '[ x y z ]' at %6.3f."""
    return '[ %s ]' % ' '.join('%6.3f' % getattr(self, f) for f in _FIELDS[type(self).__name__])


def _as_values(self):
    """The vector's fields as a list."""
    return [getattr(self, f) for f in _FIELDS[type(self).__name__]]


def _arith(mul):
    """The arithmetic methods shared by Vector3 and TexCoord, with `mul` as `*`."""
    return {
        '__add__': lambda s, x: _elementwise(s, x, operator.add, 'add'),
        '__radd__': lambda s, x: _elementwise(s, x, operator.add, 'add', reverse=True),
        '__sub__': lambda s, x: _elementwise(s, x, operator.sub, 'substract'),
        '__rsub__': lambda s, x: _elementwise(s, x, operator.sub, 'substract', reverse=True),
        '__rmul__': lambda s, x: _elementwise(s, x, operator.mul, 'multiply', reverse=True),
        '__mul__': mul, '__neg__': _negate, '__str__': _vector_text, 'as_list': _as_values,
    }


# ---------------------------------------------------------------------------
# Matrix33
# ---------------------------------------------------------------------------


def _m33_mul(self, x):
    """Matrix33 * scalar, or the matrix product with a Matrix33."""
    if _is_scalar(x):
        return _elementwise(self, x, operator.mul, 'multiply')
    if isinstance(x, self._ns.Vector3):
        raise TypeError('matrix*vector not supported; please use left multiplication (vector*matrix)')
    if isinstance(x, self._ns.Matrix33):
        return _product(self, x, _ROWS33)
    raise TypeError('do not know how to multiply Matrix33 with %s' % x.__class__)


def _m33_determinant(self):
    """The determinant."""
    return (self.m_11 * self.m_22 * self.m_33 + self.m_12 * self.m_23 * self.m_31
            + self.m_13 * self.m_21 * self.m_32 - self.m_31 * self.m_22 * self.m_13
            - self.m_21 * self.m_12 * self.m_33 - self.m_11 * self.m_32 * self.m_23)


def _m33_scale(self):
    """The uniform scale (cube root of the determinant, sign kept); assumes is_scale_rotation."""
    scale = self.get_determinant()
    return -((-scale) ** (1.0 / 3.0)) if scale < 0 else scale ** (1.0 / 3.0)


def _m33_transpose(self):
    """The transposed matrix."""
    return _new(self, 'Matrix33', [getattr(self, f) for col in zip(*_ROWS33) for f in col], _M33)


def _m33_is_scale_rotation(self) -> bool:
    """Whether the matrix is a uniform scale times a rotation (within 0.01, for bad files)."""
    mat = self * self.get_transpose()
    off = abs(mat.m_12) + abs(mat.m_13) + abs(mat.m_21) + abs(mat.m_23) + abs(mat.m_31) + abs(mat.m_32)
    return off <= 0.01 and abs(mat.m_11 - mat.m_22) + abs(mat.m_22 - mat.m_33) <= 0.01


def _m33_is_rotation(self) -> bool:
    """Whether the matrix is a rotation (scale-rotation with determinant 1, within 0.01)."""
    return self.is_scale_rotation() and abs(self.get_determinant() - 1.0) <= 0.01


# ---------------------------------------------------------------------------
# Matrix44
# ---------------------------------------------------------------------------


def _m44_mul(self, x):
    """Matrix44 * scalar, or the matrix product with a Matrix44."""
    ns = self._ns
    if _is_scalar(x):
        return _elementwise(self, x, operator.mul, 'multiply')
    if isinstance(x, (ns.Vector3, ns.Vector4)):
        raise TypeError('matrix*vector not supported; please use left multiplication (vector*matrix)')
    if isinstance(x, ns.Matrix44):
        return _product(self, x, _ROWS44)
    raise TypeError('do not know how to multiply Matrix44 with %s' % x.__class__)


def _m44_matrix_33(self):
    """The upper left 3x3 part."""
    return _new(self, 'Matrix33', [getattr(self, f) for f in _M33], _M33)


def _m44_set_matrix_33(self, m):
    """Set the upper left 3x3 part."""
    if not isinstance(m, self._ns.Matrix33):
        raise TypeError('argument must be Matrix33')
    for f in _M33:
        setattr(self, f, getattr(m, f))


def _m44_translation(self):
    """The translation row as a Vector3."""
    return _new(self, 'Vector3', [self.m_41, self.m_42, self.m_43], 'xyz')


def _m44_set_translation(self, translation):
    """Set the translation row from a Vector3."""
    if not isinstance(translation, self._ns.Vector3):
        raise TypeError('argument must be Vector3')
    self.m_41, self.m_42, self.m_43 = translation.x, translation.y, translation.z


def _m44_scale_rotation_translation(self):
    """(scale, rotation Matrix33, translation Vector3)."""
    rotscl = self.get_matrix_33()
    scale = rotscl.get_scale()
    return scale, rotscl / scale, self.get_translation()


def _warn_improper(rotation):
    """Log PyFFI's warning for a rotation that is not orthonormal."""
    log = logging.getLogger('nif.math')
    mat = rotation * rotation.get_transpose()
    ident = type(rotation)()
    ident.set_identity()
    log.warning('improper rotation matrix (error is %f)' % (mat - ident).sup_norm())
    log.debug('  matrix =')
    for line in str(rotation).split('\n'):
        log.debug('    %s' % line)
    log.debug('  its determinant = %f' % rotation.get_determinant())
    log.debug('  matrix * matrix^T =')
    for line in str(mat).split('\n'):
        log.debug('    %s' % line)


def _m44_set_scale_rotation_translation(self, scale, rotation, translation):
    """Set the matrix from a scale, a rotation Matrix33 and a translation Vector3."""
    ns = self._ns
    if not isinstance(scale, (float, int)):
        raise TypeError('scale must be float')
    if not isinstance(rotation, ns.Matrix33):
        raise TypeError('rotation must be Matrix33')
    if not isinstance(translation, ns.Vector3):
        raise TypeError('translation must be Vector3')
    if not rotation.is_rotation():
        _warn_improper(rotation)
    self.m_14 = self.m_24 = self.m_34 = 0.0
    self.m_44 = 1.0
    self.set_matrix_33(rotation * scale)
    self.set_translation(translation)


# ---------------------------------------------------------------------------
# Method tables
# ---------------------------------------------------------------------------


def _matrix_common(fields, rows, list_rows, allow_none, eq_fields=None):
    """Copy, identity, list, text and comparison methods of one matrix type."""
    return {
        'get_copy': lambda s: _copy(s, fields), 'set_identity': lambda s: _set_identity(s, fields),
        'is_identity': lambda s: _is_identity(s, eq_fields or fields), 'as_list': lambda s: _rows(s, list_rows),
        '__str__': lambda s: _matrix_text(s, list_rows),
        '__eq__': lambda s, o: _equal(s, o, allow_none, eq_fields), '__ne__': lambda s, o: not s.__eq__(o),
    }


def _helpers():
    """{struct name: {method name: function}}."""
    divide = {'__div__': _divide, '__truediv__': _divide}
    m33 = dict(_matrix_common(_M33, _ROWS33, _ROWS33, False), **divide,
               __mul__=_m33_mul, __rmul__=lambda s, x: _scaled(s, x, operator.mul, 'multiply'),
               __sub__=lambda s, x: _elementwise(s, x, operator.sub, 'substract'),
               get_determinant=_m33_determinant, get_scale=_m33_scale, get_transpose=_m33_transpose,
               is_rotation=_m33_is_rotation, is_scale_rotation=_m33_is_scale_rotation, sup_norm=_sup_norm)
    m44 = dict(_matrix_common(_M44, _ROWS44, _ROWS44, True), **divide,
               __mul__=_m44_mul, __rmul__=lambda s, x: _scaled(s, x, operator.mul, 'multiply'),
               __add__=lambda s, x: _elementwise(s, x, operator.add, 'add'),
               __sub__=lambda s, x: _elementwise(s, x, operator.sub, 'substract'),
               get_matrix_33=_m44_matrix_33, set_matrix_33=_m44_set_matrix_33, get_translation=_m44_translation,
               set_translation=_m44_set_translation, get_scale_rotation_translation=_m44_scale_rotation_translation,
               set_scale_rotation_translation=_m44_set_scale_rotation_translation, sup_norm=_sup_norm)
    inertia = _matrix_common(_M34, _ROWS34, _ROWS33, False, eq_fields=_M33)
    vector3 = dict(_arith(_vector3_mul), **divide, crossproduct=_vector3_crossproduct,
                   get_copy=lambda s: _copy(s, 'xyz'), norm=_vector3_norm, normalize=_vector3_normalize,
                   __eq__=lambda s, o: _equal(s, o, True), __ne__=lambda s, o: not s.__eq__(o))
    texcoord = dict(_arith(_texcoord_mul), normalize=_texcoord_normalize)
    vector4 = {'__eq__': lambda s, o: _equal(s, o, True), '__ne__': lambda s, o: not s.__eq__(o),
               '__str__': _vector_text, 'as_list': _as_values, 'get_copy': lambda s: _copy(s, 'xyzw')}
    return {'Matrix33': m33, 'Matrix44': m44, 'InertiaMatrix': inertia, 'Vector3': vector3,
            'TexCoord': texcoord, 'Vector4': vector4}


#: {struct name: {method name: function}} installed by ``nifcore``.
HELPERS = _helpers()
