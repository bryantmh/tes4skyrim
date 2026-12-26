"""Redguard conversations followed through their SOUP code: every way through as conditions and what happens.

Ported from TamrielMerge's RgDialogue.cs (Follow, Evaluate, FunctionAtom, MenuItems), permission granted. A path
runs from a cursor to a menu, a goodbye or a dead end; an `if` on a flag or variable not known on the path splits
it, each side keeping its condition. Events are tuples: ('player', tag), ('npc', tag), ('log', tag),
('set', key, value), ('give', item, count), ('attack',), ('menu', address), ('bye',).
See: docs/commentary/tes4_export_redguard.md#dialogue
"""

from collections import Counter
from dataclasses import dataclass, field, replace

from .redguard_soup import AssignStmt, CallStmt, Flag, FnValue, IfStmt, JumpStmt, Local, Num, OtherStmt

#: Paths kept per follow, and statements walked per path before it is cut off as a goodbye.
MAX_ROUTES, MAX_STEPS = 200, 3000
#: A variable given this many different values by constants alone records a choice (the gremlin's words, 1 to 6).
CHOICE_VALUES = 3
#: Comparisons: =, !=, <, >, <=, >=.
EQ, NE, LT, GT, LE, GE = range(6)
_NEGATED = {EQ: NE, NE: EQ, LT: GE, GT: LE, LE: GT, GE: LT}
#: An if's conjunctions.
AND, OR = 1, 2
#: Tests a talk always passes: the player stands before the speaker, facing them.
FACING = ('PlayerArc', 'PlayerLooking', 'PlayerInSight', 'PlayerFacing')
#: Functions assumed 0 without being counted as unhandled.
QUIETLY_ASSUMED = ('PlayerDistance', 'IsHoldingWeapon', 'isFighting', 'ACTIVATE')
#: Functions a path's calls name.
CALLS = ('RTX', 'rtxAnim', 'RTXp', 'RTXpAnim', 'AddLog', 'menuNew', 'menuAddItem', 'menuProc', 'menuSelection',
         'AddItem', 'DropItem', 'SubItem', 'beginCombat', 'PlayerLineUp', 'LoadWorld', 'QueueMovie')
#: What each line-playing call says.
SAYS = {'RTX': 'npc', 'rtxAnim': 'npc', 'RTXp': 'player', 'RTXpAnim': 'player', 'AddLog': 'log'}


@dataclass(frozen=True)
class Atom:
    """A condition: `key` ('F<flag>', 'L:<actor>:<variable>' or 'FN:<function>:...') compared with a number."""
    key: str
    cmp: int
    value: int

    def negated(self) -> 'Atom':
        """The opposite condition."""
        return replace(self, cmp=_NEGATED[self.cmp])

    def test(self, v: int) -> bool:
        """Whether `v` passes."""
        return (v == self.value, v != self.value, v < self.value, v > self.value, v <= self.value,
                v >= self.value)[self.cmp]


def possible(atoms: list) -> bool:
    """Whether one whole number passes every atom (all of one key)."""
    return any(all(a.test(n) for a in atoms) for n in {b.value + step for b in atoms for step in (-1, 0, 1)})


@dataclass
class Route:
    """One way through: conditions (every clause holds; a clause holds when any atom does) and events."""
    conditions: list
    events: list


@dataclass
class MenuItem:
    """A menu's item: its text tag, selection index, conditions, the variable the selection goes in, and the code after."""
    tag: int
    index: int
    conditions: list
    selection_key: str
    after: 'Cursor'


class Index:
    """Every statement of a program by address (its frames from the top), and where menus start."""

    def __init__(self, body: list, menu_new: int):
        """Index `body`; a call to `menu_new` starts a menu."""
        self.at, self.menus = {}, set()
        self._add(body, [], menu_new)

    def _add(self, body: list, parents: list, menu_new: int) -> None:
        """Index one statement list under `parents`."""
        for i, st in enumerate(body):
            here = parents + [(body, i)]
            self.at.setdefault(st.address, here)
            if isinstance(st, CallStmt) and st.function == menu_new:
                self.menus.add(st.address)
            if isinstance(st, IfStmt):
                self._add(st.body, here, menu_new)


class Cursor:
    """A place in a program: the statement-list frames down to it, and the frames gosubs return to."""

    def __init__(self, frames, calls=()):
        """Start at `frames` with `calls` pending returns."""
        self.frames = list(frames)
        self.calls = [list(c) for c in calls]

    def clone(self) -> 'Cursor':
        """An independent copy."""
        return Cursor(self.frames, self.calls)

    def current(self):
        """The statement here, leaving finished lists; None at the end of the code."""
        while self.frames:
            body, i = self.frames[-1]
            if i < len(body):
                return body[i]
            self.frames.pop()
            if self.frames:
                self.advance()
        return None

    def advance(self) -> None:
        """On to the next statement."""
        body, i = self.frames[-1]
        self.frames[-1] = (body, i + 1)

    def back(self) -> bool:
        """Return from a gosub; False when none is pending."""
        if not self.calls:
            return False
        self.frames = self.calls.pop()
        self.advance()
        return True


@dataclass
class Talk:
    """One actor's program and what decides its tests: function names, items with records, objects with
    references, and where the speaker stands (Redguard x, z)."""
    names: list
    actor: str
    program: object
    items: frozenset = frozenset()
    referenced: frozenset = frozenset()
    position: tuple = None
    unhandled: Counter = field(default_factory=Counter)
    #: Whether some follow stopped at MAX_ROUTES with ways through left.
    cut: bool = False

    def __post_init__(self):
        """Index the program, look up the function ids paths use, and find where the talk starts."""
        self.fn = {name: self.names.index(name) if name in self.names else -1 for name in CALLS}
        self.index = Index(self.program.body, self.fn['menuNew'])
        self.picks = choice_variables(self.program.body)
        self.starts = [a for a in talk_starts(self.program.body, self.fn['PlayerLineUp'], self.fn['menuNew'])
                       if a in self.index.at]

    def key(self, value):
        """A flag's or this actor's variable's key, else None."""
        if isinstance(value, Flag):
            return f'F{value.index}'
        return f'L:{self.actor}:{value.index}' if isinstance(value, Local) else None

    def named(self, target):
        """The script a 'string:N' target names, else None."""
        if not target or not target.startswith('string:'):
            return None
        n = int(target[7:])
        return self.program.strings[n].upper() if n < len(self.program.strings) else None

    def name(self, function: int) -> str:
        """A function's name ('' when out of the table)."""
        return self.names[function] if 0 <= function < len(self.names) else ''


@dataclass
class _Path:
    """A path being walked."""
    cursor: Cursor
    known: dict
    conditions: list
    events: list
    steps: int = 0
    #: Variables given a value not known: a condition kept on the old one says nothing of it.
    changed: frozenset = frozenset()

    def decided(self, atom: Atom):
        """True or False where the conditions so far settle `atom`, else None."""
        held = [c[0] for c in self.conditions if len(c) == 1 and c[0].key == atom.key]
        if not held or atom.key in self.changed or atom.key.startswith('FN:'):
            return None
        return False if not possible(held + [atom]) else True if not possible(held + [atom.negated()]) else None

    def end(self, event: tuple) -> Route:
        """The path's route, ended by `event`."""
        return Route(self.conditions, self.events + [event])


def follow(talk: Talk, start: Cursor, known: dict, conditions: list, start_menu: int = -1) -> list:
    """Every route from `start` (at most MAX_ROUTES), knowing `known` values under `conditions`."""
    results, work = [], [_Path(start, dict(known), list(conditions), [])]
    while work and len(results) < MAX_ROUTES:
        results.append(_walk(talk, work, work.pop(), start_menu))
    talk.cut = talk.cut or bool(work)
    return results


def _walk(talk: Talk, work: list, path: _Path, start_menu: int) -> Route:
    """Walk one path to its end, queueing the other side of each undecided if."""
    while True:
        path.steps += 1
        if path.steps > MAX_STEPS:
            return path.end(('bye',))
        st = path.cursor.current()
        if st is None:
            if path.cursor.back():
                continue
            return path.end(('bye',))
        handler = _HANDLERS.get(type(st))
        ended = handler(talk, work, path, st, start_menu) if handler else path.cursor.advance()
        if ended is not None:
            return ended


def _call(talk: Talk, _work, path: _Path, st: CallStmt, _menu):
    """A line said, a log written, an item given or taken, an attack, a map change, a movie; a new menu ends the path, and the next
    PlayerLineUp (the talk starting over) ends it as a goodbye."""
    fn = talk.fn
    if st.function == fn['menuNew']:
        return path.end(('menu', st.address))
    if st.function == fn['PlayerLineUp'] and path.steps > 1:
        return path.end(('bye',))
    args = [a.v if isinstance(a, Num) else None for a in st.args]
    said = next((kind for name, kind in SAYS.items() if fn[name] == st.function), None)
    if said and args and args[0] is not None:
        path.events.append((said, args[0]))
    gives = (fn['AddItem'], fn['DropItem'], fn['SubItem'])
    if st.function in gives and len(args) >= 2 and None not in args[:2] and args[1]:
        path.events.append(('give', args[0], args[1] if st.function == fn['AddItem'] else -args[1]))
    elif st.function == fn['beginCombat'] and st.target in (None, 'Me'):
        path.events.append(('attack',))
    elif st.function == fn['LoadWorld'] and len(args) >= 2 and None not in args[:2]:
        path.events.append(('load', args[0], args[1], args[2] if len(args) > 2 and args[2] is not None else 0))
    elif st.function == fn['QueueMovie'] and args and args[0] is not None:
        path.events.append(('movie', args[0]))
    path.cursor.advance()
    return None


def _assign(talk: Talk, _work, path: _Path, st: AssignStmt, _menu):
    """A flag or variable set to a number, or stepped from a known value; anything else forgets it."""
    key = talk.key(st.target)
    if key:
        formula = st.formula
        if len(formula) == 1 and isinstance(formula[0][0], Num) and formula[0][1] == 0:
            path.known[key] = formula[0][0].v
            path.events.append(('set', key, formula[0][0].v))
        elif (len(formula) == 2 and talk.key(formula[0][0]) == key and isinstance(formula[1][0], Num)
              and key in path.known):
            step = {1: formula[1][0].v, 2: -formula[1][0].v}.get(formula[0][1], 0)
            path.known[key] += step
            path.events.append(('set', key, path.known[key]))
        else:
            path.known.pop(key, None)
            path.changed |= {key}
    path.cursor.advance()
    return None


def _if(talk: Talk, work: list, path: _Path, st: IfStmt, start_menu: int):
    """Enter or skip a decided if; an undecided one is entered under its conditions and skipped under their negation,
    except where Cyrus only says again what he picked before."""
    verdict, atoms, any_or = evaluate(talk, st, path.known)
    if verdict is None and len(atoms) == 1:
        verdict = path.decided(atoms[0])
    if verdict is not None:
        if verdict:
            path.cursor.frames.append((st.body, 0))
        else:
            path.cursor.advance()
        return None
    if start_menu != -1 and _says_pick(talk, st):
        path.cursor.advance()
        return None
    skip = path.cursor.clone()
    skip.advance()
    negated = [[a.negated()] for a in atoms] if any_or else ([[a.negated() for a in atoms]] if atoms else [])
    work.append(_Path(skip, dict(path.known), path.conditions + negated, list(path.events), path.steps,
                      path.changed))
    path.known = dict(path.known)
    if any_or:
        path.conditions = path.conditions + [atoms]
    else:
        path.conditions = path.conditions + [[a] for a in atoms]
        path.known.update({a.key: a.value for a in atoms if a.cmp == EQ})
    path.cursor.frames.append((st.body, 0))
    return None


def _says_pick(talk: Talk, st: IfStmt) -> bool:
    """Whether an if has Cyrus say the word a choice variable holds, and nothing else."""
    lhs, cmp, _, _ = st.conditions[0]
    if len(st.conditions) > 1 or cmp != EQ or not isinstance(lhs, Local) or lhs.index not in talk.picks:
        return False
    says = {talk.fn[name] for name, kind in SAYS.items() if kind == 'player'}
    acts = {talk.fn[name] for name in CALLS} - says
    calls = [b.function for b in st.body if isinstance(b, CallStmt)]
    return (all(isinstance(b, (CallStmt, JumpStmt)) for b in st.body) and not acts.intersection(calls)
            and bool(says.intersection(calls)))


def choice_variables(body: list) -> set:
    """The indexes of the variables that record a choice: CHOICE_VALUES or more different numbers, never a sum."""
    values, computed = {}, set()
    for st in _statements(body):
        if isinstance(st, AssignStmt) and isinstance(st.target, Local):
            first = st.formula[0][0] if len(st.formula) == 1 else None
            if isinstance(first, Num):
                values.setdefault(st.target.index, set()).add(first.v)
            else:
                computed.add(st.target.index)
    return {i for i, seen in values.items() if len(seen - {0}) >= CHOICE_VALUES} - computed


def _jump(talk: Talk, _work, path: _Path, st: JumpStmt, start_menu: int):
    """goto/end: to a menu ends the path, back before the talk's start (the person's own rounds) ends the talk, else on
    there; gosub: there and back."""
    at = talk.index.at
    if st.kind in ('goto', 'end'):
        if st.to in talk.index.menus or st.to == start_menu:
            return path.end(('menu', st.to))
        if st.to not in at or (talk.starts and st.to < min(talk.starts)):
            return path.end(('bye',))
        path.cursor.frames = list(at[st.to])
    elif st.kind == 'gosub' and st.to in at:
        path.cursor.calls.append(list(path.cursor.frames))
        path.cursor.frames = list(at[st.to])
    else:
        path.cursor.advance()
    return None


def _other(_talk, _work, path: _Path, st: OtherStmt, _menu):
    """return goes back from a gosub (or ends the talk); endint ends it."""
    if st.what == 'endint' or (st.what == 'return' and not path.cursor.back()):
        return path.end(('bye',))
    if st.what != 'return':
        path.cursor.advance()
    return None


_HANDLERS = {CallStmt: _call, AssignStmt: _assign, IfStmt: _if, JumpStmt: _jump, OtherStmt: _other}


def evaluate(talk: Talk, st: IfStmt, known: dict) -> tuple:
    """(verdict True/False, or None with the atoms to condition on; whether they are or-ed)."""
    atoms = []
    values = [_condition_value(talk, (lhs, cmp, rhs), known, atoms) for lhs, cmp, rhs, _ in st.conditions]
    conjunctions = {c[3] for c in st.conditions}
    any_or = OR in conjunctions
    if any_or and AND in conjunctions:
        return (None if atoms else all(v is True for v in values)), [], False
    if any_or:
        if any(v is True for v in values):
            return True, [], True
        return (None, atoms, True) if atoms else (False, [], True)
    if any(v is False for v in values):
        return False, [], False
    return (None, atoms, False) if atoms else (True, [], False)


def _condition_value(talk: Talk, condition: tuple, known: dict, atoms: list):
    """One comparison's value, or None after adding its atom to `atoms`."""
    lhs, cmp, rhs = condition
    key = talk.key(lhs)
    if key and isinstance(rhs, Num):
        atom = Atom(key, cmp, rhs.v)
        if key in known:
            return atom.test(known[key])
        atoms.append(atom)
        return None
    if isinstance(lhs, Num) and isinstance(rhs, Num):
        return Atom('', cmp, rhs.v).test(lhs.v)
    if not (isinstance(lhs, FnValue) and isinstance(rhs, Num)):
        return False
    found = function_atom(talk, lhs, cmp, rhs.v)
    if found is None:
        name = talk.name(lhs.function)
        if name not in QUIETLY_ASSUMED:
            talk.unhandled[name] += 1
        return Atom('', cmp, rhs.v).test(-1 if name == 'menuSelection' else 0)
    atom, value = found
    if atom:
        atoms.append(atom)
        return None
    return value


def function_atom(talk: Talk, fv: FnValue, cmp: int, value: int):
    """(atom, None) for a game test kept as a condition, (None, verdict) for one decided, None when not handled."""
    name = talk.name(fv.function)
    args = [a.v if isinstance(a, Num) else None for a in fv.args]
    decide = Atom('', cmp, value).test
    if name == 'HaveItem' and args and args[0] in talk.items:
        return Atom(f'FN:HaveItem:{args[0]}', cmp, value), None
    if name == 'isDead':
        named = talk.named(fv.target)
        return (Atom(f'FN:isDead:{named}', cmp, value), None) if named in talk.referenced else (None, decide(0))
    if name in FACING:
        return None, decide(1)
    if name == 'InRectangle' and talk.position and len(args) >= 4 and None not in args[:4]:
        x, z = talk.position
        inside = min(args[0], args[2]) <= x <= max(args[0], args[2]) and min(args[1], args[3]) <= z <= max(args[1], args[3])
        return None, decide(1 if inside else 0)
    if name == 'health':
        return (Atom('FN:health:Player', cmp, value), None) if fv.target == 'Player' else (None, decide(100))
    return None


def _statements(body: list):
    """Every statement of `body`, an if's own and those in its body."""
    for st in body:
        yield st
        if isinstance(st, IfStmt):
            yield from _statements(st.body)


def _calls(body: list, function: int) -> list:
    """The addresses of the statements calling `function`."""
    return [st.address for st in _statements(body) if isinstance(st, CallStmt) and st.function == function]


def _usual_talks(body: list) -> list:
    """Where the usual talk starts of each pair `if <flag> = n: end <talk>` followed by `end <usual talk>`."""
    lists = [body] + [st.body for st in _statements(body) if isinstance(st, IfStmt)]
    return [after.to for own in lists for test, after in zip(own, own[1:])
            if isinstance(test, IfStmt) and isinstance(after, JumpStmt) and after.kind == 'end' and after.to > after.address
            and len(test.conditions) == 1
            and isinstance(test.conditions[0][0], Flag) and isinstance(test.body[0], JumpStmt) and test.body[0].kind == 'end']


def _runs_on(st) -> bool:
    """Whether the code always goes on to the statement after `st`."""
    return isinstance(st, (CallStmt, AssignStmt)) or isinstance(st, IfStmt) and all(_runs_on(s) for s in st.body)


def _comes_to(body: list, address: int, wanted: list) -> bool:
    """Whether the code at `address` runs straight on, with no test or jump between, to one of the `wanted` addresses."""
    for own in [body] + [st.body for st in _statements(body) if isinstance(st, IfStmt)]:
        at = next((i for i, st in enumerate(own) if st.address == address), None)
        for st in own[at:] if at is not None else ():
            if st.address in wanted:
                return True
            if not _runs_on(st):
                return False
    return False


def talk_starts(body: list, line_up: int, menu_new: int) -> list:
    """Where a person's talk starts (statement addresses): each PlayerLineUp; with none, the last jump target
    before its first menu.

    See: docs/commentary/tes4_export_redguard.md#talk-starts
    """
    line_ups = _calls(body, line_up)
    if line_ups:
        return sorted(line_ups + [to for to in _usual_talks(body) if not _comes_to(body, to, line_ups)])
    menus = _calls(body, menu_new)
    before = [st.to for st in _statements(body) if isinstance(st, JumpStmt) and menus and st.to < min(menus)]
    return [max(before)] if before else []


def flag_jumps(body: list, before: int) -> list:
    """[(atom, address)] of every jump above `before` that is made while one flag has one value, by its own `if`."""
    return [(Atom(f'F{st.conditions[0][0].index}', EQ, st.conditions[0][2].v), jump.to)
            for st in _statements(body) if isinstance(st, IfStmt) and len(st.conditions) == 1
            and isinstance(st.conditions[0][0], Flag) and st.conditions[0][1] == EQ and isinstance(st.conditions[0][2], Num)
            for jump in st.body if isinstance(jump, JumpStmt) and jump.kind in ('goto', 'end') and jump.address < before]


def talk_from(talk: Talk, to: int) -> int:
    """Where a talk jumped to at address `to` starts: the PlayerLineUp it comes to first, else `to` itself."""
    at = talk.index.at.get(to)
    body, i = at[-1] if at else ([], 0)
    while i < len(body) and _runs_on(body[i]):
        if body[i].address in talk.starts:
            return body[i].address
        i += 1
    return to


def menu_items(talk: Talk, menu: int) -> list:
    """A menu's items: each menuAddItem between menuNew and menuProc (with its if's conditions), and where the code
    goes on once `selection = menuSelection()` stores the choice."""
    at = talk.index.at.get(menu)
    if not at:
        return []
    body, i = at[-1]
    found, i = [], i + 1
    while i < len(body) and not (isinstance(body[i], CallStmt) and body[i].function == talk.fn['menuProc']):
        found += _menu_entry(talk, body[i])
        i += 1
    for j in range(i + 1, len(body)):
        st = body[j]
        if (isinstance(st, AssignStmt) and st.formula and isinstance(st.formula[0][0], FnValue)
                and st.formula[0][0].function == talk.fn['menuSelection'] and talk.key(st.target)):
            after = Cursor(at[:-1] + [(body, j + 1)])
            return [MenuItem(tag, index, conds, talk.key(st.target), after) for tag, index, conds in found]
    return []


def _menu_entry(talk: Talk, st) -> list:
    """[(tag, index, conditions)] of one statement between menuNew and menuProc."""
    add = talk.fn['menuAddItem']
    if isinstance(st, CallStmt):
        call, conds = st, []
    elif isinstance(st, IfStmt):
        call = next((b for b in st.body if isinstance(b, CallStmt) and b.function == add), None)
        if call is None:
            return []
        verdict, atoms, any_or = evaluate(talk, st, {})
        if verdict is False:
            return []
        conds = [atoms] if any_or else [[a] for a in atoms]
    else:
        return []
    if call.function != add or len(call.args) < 3:
        return []
    tag, index = call.args[0], call.args[2]
    return [(tag.v, index.v, conds)] if isinstance(tag, Num) and isinstance(index, Num) else []
