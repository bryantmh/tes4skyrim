"""Compiled Papyrus scripts read from .pex files, and their functions stepped one instruction at a time.

Whatever a script calls that no loaded script defines goes to the caller's `World`, which stands in for the game.
See: docs/plans/converter_confidence.md#commands
"""
import operator
import struct
from collections import namedtuple

#: One function: `params` and `locals` are (name, type) pairs, `code` (operation, arguments) pairs.
Function = namedtuple('Function', 'returns params locals code native')

#: One script, its names in lower case; `properties` {name: (get, set, variable)}, `functions` {state: {name: Function}}.
PexScript = namedtuple('PexScript', 'name parent variables properties functions')

#: A name in the code, as opposed to a text.
Name = namedtuple('Name', 'text')

#: An object running a script: which form it is, and its variables.
Instance = namedtuple('Instance', 'form script variables')

#: How many arguments each operation has, by its number; the calls also carry a counted list.
_COUNTS = (0, 3, 3, 3, 3, 3, 3, 3, 3, 3, 2, 2, 2, 2, 2, 3, 3, 3, 3, 3, 1, 2, 2, 3, 2, 3, 1, 3, 3, 3, 2, 2, 3, 3, 4, 4)

_JUMP, _JUMP_TRUE, _JUMP_FALSE, _CALL, _CALL_PARENT, _CALL_STATIC, _RETURN = 20, 21, 22, 23, 24, 25, 26

#: The value a variable of each type starts with.
_ZEROS = {'int': 0, 'float': 0.0, 'bool': False, 'string': ''}

#: More steps than any script needs that does not wait for the world to change.
_STEP_LIMIT = 200_000


class Stuck(Exception):
    """A run that cannot go on: an endless loop, or something not modeled."""


class _Bytes:
    """A big-endian reader over one file."""

    def __init__(self, data: bytes):
        """Start at the first byte."""
        self.data, self.at, self.texts = data, 0, []

    def take(self, form: str):
        """The next value of a struct format character."""
        value, = struct.unpack_from('>' + form, self.data, self.at)
        self.at += struct.calcsize('>' + form)
        return value

    def text(self) -> str:
        """A text written with its length."""
        size = self.take('H')
        self.at += size
        return self.data[self.at - size:self.at].decode('cp1252', 'replace')

    def name(self) -> str:
        """A name from the table of texts, in lower case."""
        return self.texts[self.take('H')].lower()

    def value(self):
        """One argument or first value."""
        kind = self.take('B')
        if kind == 1:
            return Name(self.name())
        if kind == 2:
            return self.texts[self.take('H')]
        return None if kind == 0 else bool(self.take('B')) if kind == 5 else self.take('i' if kind == 3 else 'f')

    def listed(self, read) -> list:
        """A counted list."""
        return [read() for _ in range(self.take('H'))]


def _instruction(data: _Bytes) -> tuple:
    """One operation with its arguments; a call's own arguments follow the fixed ones."""
    code = data.take('B')
    arguments = [data.value() for _ in range(_COUNTS[code])]
    if code in (_CALL, _CALL_PARENT, _CALL_STATIC):
        arguments += [data.value() for _ in range(data.value())]
    return code, arguments


def _function(data: _Bytes) -> Function:
    """One function's body."""
    returns = data.name()
    data.at += 6
    native = bool(data.take('B') & 2)
    params, names = (data.listed(lambda: (data.name(), data.name())) for _ in range(2))
    return Function(returns, params, names, data.listed(lambda: _instruction(data)), native)


def _property(data: _Bytes) -> tuple:
    """(name, (its get function, its set function, its variable)) of one property."""
    name = data.name()
    data.at += 8
    flags = data.take('B')
    if flags & 4:
        return name, (None, None, data.name())
    return name, (_function(data) if flags & 1 else None, _function(data) if flags & 2 else None, '')


def _variable(data: _Bytes) -> tuple:
    """(name, first value) of one variable; one without a value starts with its type's."""
    name, kind = data.name(), data.name()
    data.at += 4
    value = data.value()
    return name, _ZEROS.get(kind) if value is None else value


def _skip_debug(data: _Bytes) -> None:
    """Pass over the line numbers and the flag names."""
    if data.take('B'):
        data.at += 8
        for _ in range(data.take('H')):
            data.at += 7
            data.listed(lambda: data.take('H'))
    data.listed(lambda: (data.take('H'), data.take('B')))


def read_pex(raw: bytes) -> PexScript:
    """The script a .pex file holds."""
    data = _Bytes(raw)
    if data.take('I') != 0xFA57C0DE:
        raise ValueError('not a compiled Skyrim script')
    data.at += 12
    for _ in range(3):
        data.text()
    data.texts = data.listed(data.text)
    _skip_debug(data)
    data.take('H')
    name = data.name()
    data.at += 4
    parent = data.name()
    data.at += 8
    variables, properties = dict(data.listed(lambda: _variable(data))), dict(data.listed(lambda: _property(data)))
    functions = {state: dict(found) for state, found in data.listed(
        lambda: (data.name(), data.listed(lambda: (data.name(), _function(data)))))}
    return PexScript(name, parent, variables, properties, functions)


def _divide(a, b):
    """Whole division toward zero; by zero gives 0, as the game does after its warning."""
    return 0 if not b else int(a / b)


#: The operations on two values, by number.
_BINARY = {1: operator.add, 2: operator.add, 3: operator.sub, 4: operator.sub, 5: operator.mul, 6: operator.mul, 7: _divide,
           8: lambda a, b: a / b if b else 0.0, 9: lambda a, b: a - b * _divide(a, b), 15: operator.eq, 16: operator.lt,
           17: operator.le, 18: operator.gt, 19: operator.ge}

#: How a value becomes each plain type; whole numbers are cut toward zero.
_CASTS = {'bool': bool, 'int': lambda value: int(value or 0), 'float': lambda value: float(value or 0),
          'string': lambda value: f'{value:.6f}' if isinstance(value, float) else str(value)}


class Frame:
    """One function being stepped: its own variables, and those of the object running it."""

    def __init__(self, instance, script: PexScript, function: Function, arguments: list):
        """Start a function with its arguments."""
        self.instance, self.script = instance, script
        self.kinds = dict(function.locals) | dict(function.params)
        self.values = {name: _ZEROS.get(kind) for name, kind in function.locals}
        self.values |= {name: value for (name, _), value in zip(function.params, arguments)}
        self.values['self'] = instance.form if instance else None

    def read(self, item):
        """An argument's value."""
        if not isinstance(item, Name):
            return item
        return self.values[item.text] if item.text in self.values or not self.instance else self.instance.variables[item.text]

    def write(self, item: Name, value) -> None:
        """Give the variable an argument names a value."""
        if item.text in self.kinds:
            self.values[item.text] = value
        elif item.text != '::nonevar' and self.instance:
            self.instance.variables[item.text] = value


class Machine:
    """Steps functions of the scripts `load` finds by name.

    `world` has `call(form, script, function, arguments)` for what no loaded script defines (`form` is None for a global
    one), `takes(script, function)` for the global ones it answers anyway, `property(form, name, value)` and
    `is_a(form, type)`.
    """

    def __init__(self, load, world):
        """Take where scripts come from and what stands in for the game."""
        self.load, self.world, self.instances, self.steps = load, world, {}, 0
        self._does = {10: self._not, 11: self._negative, 12: self._negative, 13: self._assign, 14: self._as_type,
                      _CALL: self._method, _CALL_PARENT: self._parent, _CALL_STATIC: self._global, 27: self._join,
                      28: self._get, 29: self._set, 30: self._new_list, 31: self._length, 32: self._item, 33: self._put}

    def attach(self, form, script: str, values: dict) -> Instance:
        """Put a script on a form, with its properties' values by lower-case name."""
        variables, name = {}, script.lower()
        while (found := self.load(name)) is not None:
            variables = found.variables | variables
            variables |= {held: values[key] for key, (_, _, held) in found.properties.items() if held and key in values}
            name = found.parent
        self.instances[form, script.lower()] = Instance(form, script.lower(), variables)
        return self.instances[form, script.lower()]

    def find(self, script: str, name: str, state: str = '') -> tuple:
        """(the script defining a function, the function), looking up through the parents; (None, None) when none does."""
        while (found := self.load(script)) is not None:
            for place in (state, ''):
                if name in found.functions.get(place, {}):
                    return found, found.functions[place][name]
            script = found.parent
        return None, None

    def call(self, instance, script: str, name: str, arguments: list):
        """Run a script function, or ask the world."""
        owner, function = self.find(script, name, instance.variables.get('::state', '') if instance else '')
        if name == 'gotostate' and instance:
            instance.variables['::state'] = arguments[0].lower()
            return None
        if function is None or function.native:
            return self.world.call(instance.form if instance else None, owner.name if owner else script, name, arguments)
        return self.run(instance, owner, function, arguments)

    def run(self, instance, script: PexScript, function: Function, arguments: list):
        """Step one function to its return."""
        frame, at = Frame(instance, script, function, arguments), 0
        while at < len(function.code):
            self.steps += 1
            if self.steps > _STEP_LIMIT:
                raise Stuck(f'{script.name}: more than {_STEP_LIMIT} steps')
            code, found = function.code[at]
            if code == _RETURN:
                return frame.read(found[0])
            at += self._step(code, found, frame)
        return None

    def _step(self, code: int, found: list, frame: Frame) -> int:
        """Do one operation; how far to move on."""
        if code == _JUMP:
            return found[0]
        if code in (_JUMP_TRUE, _JUMP_FALSE):
            return found[1] if bool(frame.read(found[0])) == (code == _JUMP_TRUE) else 1
        if code in _BINARY:
            try:
                frame.write(found[0], _BINARY[code](frame.read(found[1]), frame.read(found[2])))
            except TypeError as error:
                raise Stuck(f'{frame.script.name}: a calculation with nothing') from error
        elif code in self._does:
            self._does[code](found, frame)
        elif code:
            raise Stuck(f'{frame.script.name}: operation {code} is not modeled')
        return 1

    @staticmethod
    def _not(found: list, frame: Frame) -> None:
        """The opposite of a truth value."""
        frame.write(found[0], not frame.read(found[1]))

    @staticmethod
    def _negative(found: list, frame: Frame) -> None:
        """A number with its sign changed."""
        frame.write(found[0], -frame.read(found[1]))

    @staticmethod
    def _assign(found: list, frame: Frame) -> None:
        """A copy of a value."""
        frame.write(found[0], frame.read(found[1]))

    def _as_type(self, found: list, frame: Frame) -> None:
        """A value as the type its new variable has; an object asks the world whether it is one."""
        value, kind = frame.read(found[1]), frame.kinds.get(found[0].text, '')
        if kind in _CASTS:
            value = _CASTS[kind](value)
        elif value is not None and kind and not self.world.is_a(value, kind):
            value = None
        frame.write(found[0], value)

    @staticmethod
    def _join(found: list, frame: Frame) -> None:
        """Two texts in a row."""
        frame.write(found[0], ''.join(_CASTS['string'](frame.read(item)) for item in found[1:]))

    @staticmethod
    def _new_list(found: list, frame: Frame) -> None:
        """An empty list of a size."""
        frame.write(found[0], [None] * frame.read(found[1]))

    @staticmethod
    def _length(found: list, frame: Frame) -> None:
        """How many items a list has."""
        frame.write(found[0], len(frame.read(found[1]) or ()))

    @staticmethod
    def _item(found: list, frame: Frame) -> None:
        """One item of a list."""
        held, index = frame.read(found[1]) or (), frame.read(found[2])
        frame.write(found[0], held[index] if 0 <= index < len(held) else None)

    @staticmethod
    def _put(found: list, frame: Frame) -> None:
        """Change one item of a list everyone who holds it shares."""
        held, index = frame.read(found[0]) or [], frame.read(found[1])
        if 0 <= index < len(held):
            held[index] = frame.read(found[2])

    def _global(self, found: list, frame: Frame) -> None:
        """Call a function that belongs to no object; the world may take it over whole."""
        script, name, arguments = found[0].text, found[1].text, [frame.read(item) for item in found[3:]]
        answer = self.world.call if self.world.takes(script, name) else self.call
        frame.write(found[2], answer(None, script, name, arguments))

    def _parent(self, found: list, frame: Frame) -> None:
        """Call the parent script's version of a function."""
        arguments = [frame.read(item) for item in found[2:]]
        frame.write(found[1], self.call(frame.instance, frame.script.parent, found[0].text, arguments))

    def _method(self, found: list, frame: Frame) -> None:
        """Call a function of this object, or of another one through whatever script it runs."""
        name, target, arguments = found[0].text, frame.read(found[1]), [frame.read(item) for item in found[3:]]
        if found[1] == Name('self'):
            answer = self.call(frame.instance, frame.instance.script, name, arguments)
        else:
            running = next((other for (form, script), other in self.instances.items()
                            if form == target and self.find(script, name)[1] is not None), None)
            answer = self.call(running, running.script, name, arguments) if running else self.world.call(
                target, '', name, arguments)
        frame.write(found[2], answer)

    def _holder(self, target, name: str) -> tuple:
        """(the object's instance, the script with the property), or (None, None) when no script on it has one."""
        for (form, script), other in self.instances.items():
            holder = self.load(script) if form == target else None
            while holder is not None and name not in holder.properties:
                holder = self.load(holder.parent)
            if holder is not None:
                return other, holder
        return None, None

    def _get(self, found: list, frame: Frame) -> None:
        """Read a property."""
        name, target = found[0].text, frame.read(found[1])
        other, holder = self._holder(target, name)
        if holder is None:
            answer = self.world.property(target, name, ())
        else:
            get, _, held = holder.properties[name]
            answer = other.variables[held] if held else self.run(other, holder, get, [])
        frame.write(found[2], answer)

    def _set(self, found: list, frame: Frame) -> None:
        """Give a property a value."""
        name, target, value = found[0].text, frame.read(found[1]), frame.read(found[2])
        other, holder = self._holder(target, name)
        if holder is None:
            self.world.property(target, name, (value,))
        elif holder.properties[name][2]:
            other.variables[holder.properties[name][2]] = value
        else:
            self.run(other, holder, holder.properties[name][1], [value])
