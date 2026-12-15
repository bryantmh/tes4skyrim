"""nif.xml condition and array-size expressions (cond, vercond, arr1, arr2).

Parses an expression string into a binary tree of ``_left`` / ``_op`` / ``_right``
nodes exactly as PyFFI 2.2.3 did (the native core compiles that tree, so the
parse order is part of the file layout), and evaluates it with Python values as
the native core's fallback.

See: docs/commentary/asset_convert_nif_core.md#schema
"""

import operator
import re

#: Every operator nif.xml expressions use.
OPERATORS = frozenset(('==', '!=', '>=', '<=', '&&', '||', '&', '|', '-', '!', '<', '>', '/', '*', '+'))

_VERSION_RE = re.compile(r'^([0-9]+)\.([0-9]+)\.([0-9]+)\.([0-9]+)$')

_BINARY = {
    '==': operator.eq, '!=': operator.ne, '>=': operator.ge, '<=': operator.le,
    '&&': lambda a, b: a and b, '||': lambda a, b: a or b, '&': operator.and_, '|': operator.or_,
    '-': operator.sub, '!': lambda a, b: not b, '>': operator.gt, '<': operator.lt,
    '/': operator.truediv, '*': operator.mul, '+': operator.add,
}


class Expression:
    """One parsed expression: an operand pair joined by ``_op`` ('' for a lone operand)."""

    def __init__(self, expr_str, name_filter=None):
        """Parse `expr_str`; `name_filter` maps each dotted name part (nif.xml to Python names)."""
        left, self._op, right = _partition(expr_str)
        self._left = _parse(left, name_filter)
        self._right = _parse(right, name_filter)

    def eval(self, data=None):
        """The expression's value with names read from `data` (a struct or the file Data)."""
        left = _left_value(self._left, data)
        if not self._op:
            return left
        return _BINARY[self._op](left, _right_value(self._right, data))

    def map_(self, func):
        """Replace every leaf operand by `func(leaf)`."""
        for side in ('_left', '_right'):
            value = getattr(self, side)
            if isinstance(value, Expression):
                value.map_(func)
            else:
                setattr(self, side, func(value))

    def __str__(self):
        """The expression rebuilt as text."""
        left = '' if self._left is None else str(self._left)
        if not self._op:
            return left
        return '%s %s %s' % (left, self._op, '' if self._right is None else str(self._right))


def _left_value(node, data):
    """Value of a left operand: dotted names are followed attribute by attribute."""
    if isinstance(node, Expression):
        return node.eval(data)
    if isinstance(node, str):
        if node == '""':
            return ''
        for part in node.split('.'):
            data = getattr(data, part)
        return data
    if isinstance(node, type):
        return isinstance(data, node)
    return node


def _right_value(node, data):
    """Value of a right operand: a name is one attribute (no dotted path)."""
    if isinstance(node, Expression):
        return node.eval(data)
    if isinstance(node, str):
        return '' if not node or node == '""' else getattr(data, node)
    if isinstance(node, type):
        return isinstance(data, node)
    return node


def _parse(expr_str, name_filter):
    """An Expression, int, or dotted name for one operand string (None if empty)."""
    if not expr_str:
        return None
    if '(' in expr_str or ')' in expr_str or any(op in expr_str for op in OPERATORS):
        return Expression(expr_str, name_filter)
    try:
        return int(expr_str)
    except ValueError:
        pass
    m = _VERSION_RE.match(expr_str)
    if m:
        a, b, c, d = (int(g) for g in m.groups())
        return (a << 24) + (b << 16) + (c << 8) + d
    name_filter = name_filter or (lambda x: x)
    return '.'.join(name_filter(part) for part in expr_str.split('.'))


def _operator_at(expr_str, start):
    """(operator, end index) of the longest operator starting at `start`, or None."""
    for end in (start + 1, start):
        if expr_str[start:end + 1] in OPERATORS:
            return expr_str[start:end + 1], end
    return None


def _first_operator(expr_str):
    """(left text, operator, end index) at the first operator outside brackets, or None."""
    for pos, ch in enumerate(expr_str):
        if ch == ' ':
            continue
        if ch in '()':
            raise ValueError("expression syntax error: expected operator before '%s'" % expr_str[pos:])
        found = _operator_at(expr_str, pos)
        if found:
            return expr_str[:pos].strip(), found[0], found[1]
    return None


def _bracketed_left(expr_str, start, end):
    """(left text, operator, end index) when the expression opens with a bracket group."""
    left = expr_str[start + 1:end].strip()
    if end + 1 == len(expr_str):
        return left, '', None
    pos = end + 1
    while expr_str[pos] == ' ':
        pos += 1
    found = _operator_at(expr_str, pos)
    if not found:
        raise ValueError("expression syntax error: expected operator at '%s'" % expr_str[pos:])
    return left, found[0], found[1]


def _right_text(expr_str, op_end):
    """The right operand's text after the operator ending at `op_end`."""
    start, end = _scan_brackets(expr_str, op_end + 1)
    if start < 0:
        right = expr_str[op_end + 1:].strip()
        if '(' in right or ')' in right:
            raise ValueError("expression syntax error: unexpected brackets in '%s'" % right)
        return right
    trailing = expr_str[end + 1:]
    if trailing and trailing != ' ':
        if not any(op in expr_str for op in OPERATORS):
            raise ValueError("expression syntax error: unexpected trailing characters '%s'" % trailing)
        return expr_str[op_end + 1:].strip()
    return expr_str[start + 1:end].strip()


def _partition(expr_str):
    """(left, operator, right) text of `expr_str` at its top-level operator."""
    expr_str = expr_str.strip()
    if expr_str.startswith('!'):
        return '', '!', expr_str[1:].strip()
    start, end = _scan_brackets(expr_str)
    if start >= 0:
        left, op, op_end = _bracketed_left(expr_str, start, end)
        if not op:
            return left, '', ''
    else:
        found = _first_operator(expr_str)
        if not found:
            return expr_str.strip(), '', ''
        left, op, op_end = found
    return left, op, _right_text(expr_str, op_end)


def _scan_brackets(expr_str, from_index=0):
    """(start, end) of the first bracket group at or after `from_index`, or (-1, -1)."""
    start = end = -1
    depth = 0
    for pos in range(from_index, len(expr_str)):
        ch = expr_str[pos]
        if ch == '(':
            if start == -1:
                start = pos
            depth += 1
        elif ch == ')':
            depth -= 1
            if depth == 0:
                return start, pos
    if start != -1:
        raise ValueError('expression syntax error (non-matching brackets?)')
    return start, end
