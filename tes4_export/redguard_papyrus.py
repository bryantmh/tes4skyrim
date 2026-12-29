"""Translate one Redguard object's SOUP program into a Papyrus script extending TMRgSoup (the SOUP engine).

Ported from TamrielMerge's RgPapyrus.cs, permission granted. SOUP jumps freely (goto, gosub, `end` = resume there
next frame) and waits on tasks, so the statement tree is flattened into instructions and cut into blocks where code
is jumped to or waits; each block is a function that does its statements and names the block after it (TMRgSoup's
Go, EndTo, Task, Gosub, Ret, EndInt), and Dispatch(b) picks a block by binary search. Values are Ints: flags are the
flag globals (Flag), the object's variables script variables (or the dialogue's globals, G<n>), object fields
GetField. Every SOUP function maps to TMRgSoup's S_ function of the same name; lines, the log, map changes, named
objects and menus are resolved through the context. Each statement is counted by what became of it (CATEGORIES).
Tables: redguard_papyrus.json (kinds, fields, idles).
See: docs/commentary/tes4_export_redguard.md#scripts
"""

import bisect
import json
import re
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from pathlib import Path

from .redguard_events import own_events
from .redguard_groups import IDLE
from .redguard_routes import talk_starts
from .redguard_script import tag_string
from .redguard_soup import TASK, AssignStmt, CallStmt, Flag, FnValue, IfStmt, JumpStmt, Local, Num, Other, OtherStmt
from .redguard_strokes import early

TABLE = json.loads(Path(__file__).with_name('redguard_papyrus.json').read_text(encoding='utf-8'))
#: What a statement became: Skyrim's own behavior, approximated, no Skyrim counterpart, or held by the dialogue.
NATIVE, APPROXIMATE, NO_EFFECT, DIALOGUE = 'native', 'approximate', 'noeffect', 'dialogue'
CATEGORIES = (NATIVE, APPROXIMATE, NO_EFFECT, DIALOGUE)
#: The flag the docks' BOATSTAR sets as it lets Cyrus go (boatarrived): the opening's end.
LANDED = 338
#: Tasks that may run again until done: a block of their own (TMRgSoup.Retry).
RETRIED = ('SyncWithGroup', 'SyncWithUser', 'WaitOnTasks', 'WaitNonMulti', 'menuProc')
#: Calls a conversation's responses already do (redguard_routes' give, attack, load and movie events).
RESPONDED = ('AddItem', 'DropItem', 'SubItem', 'beginCombat', 'LoadWorld', 'QueueMovie')
#: What Cyrus says at the most he could carry: no more gold, not all of it now, no more of this potion.
REFUSALS = ('cxgp', 'cgp1', 'cxpt')
SPOKEN = ('RTX', 'rtxAnim', 'RTXp', 'RTXpAnim')
#: (a call, another, what the other becomes in a script that makes the first).
TOLD_APART = (('S_ResetGlobalFlag(', 'S_TestGlobalFlag(', 'S_TestOwnFlag('),
              ('S_TorchActivate(', 'S_ACTIVATE(', 'S_BareActivate('),
              ('S_LoadWorld(', 'S_projectileAI(', 'S_None('), ('S_adjustHealth(', 'S_projectileAI(', 'S_None('))
CAMERA_NAMES = ('XResetCamera', 'updatePlayerViewAttrib', 'cameraController')
ENDS = ('return', 'endint')
OPS = {1: '({} + {})', 2: '({} - {})', 3: '({} * {})', 4: 'Div({}, {})', 5: 'Shl({}, {})', 6: 'Shr({}, {})',
       7: 'BitAnd({}, {})', 8: 'BitOr({}, {})', 9: 'BitXor({}, {})'}
CMPS = ('==', '!=', '<', '>', '<=', '>=')


# ----------------------------------------------------------------------------
# Tables, text and the flattened program
# ----------------------------------------------------------------------------

def load_library(psc_text: str) -> dict:
    """TMRgSoup's S_ functions: {name lower: (name, returns Float, arity)}."""
    lib = {}
    for m in re.finditer(r'^(Int|Float)\s+Function\s+S_(\w+)\(([^)]*)\)', psc_text, re.M):
        lib[m[2].lower()] = (m[2], m[1] == 'Float', len(m[3].split(',')) if m[3].strip() else 0)
    return lib


def def_info(def_text: str) -> tuple:
    """SOUP386.DEF's task functions (lower-case names the script waits on) and its [refs] names."""
    tasks, refs, section = set(), [], ''
    for raw in def_text.splitlines():
        line = raw.strip()
        if line.startswith('['):
            section = line
        elif line and not line.startswith(';') and section == '[functions]':
            parts = line.split()
            if len(parts) >= 2 and parts[0].lower() == 'task':
                tasks.add(parts[1].lower())
        elif line and not line.startswith(';') and section == '[refs]':
            refs.append(line)
    return tasks, refs


def number(v: float) -> str:
    """A float as Papyrus source with one or two decimals."""
    text = f'{v:.2f}'.rstrip('0')
    return text + '0' if text.endswith('.') else text


def escape(s: str) -> str:
    """Text inside a Papyrus string literal."""
    return s.replace('\\', '\\\\').replace('"', "'").replace('\r', ' ').replace('\n', ' ')


@dataclass
class Output:
    """A translated script: source, counts, and what the build binds to its properties."""
    script_name: str
    source: str
    statements: int
    counts: Counter
    by_function: dict
    objects: list
    places: list
    use_items: list
    global_locals: frozenset
    entry_block: int
    interrupt: bool
    cyrus_lines: frozenset = frozenset()
    others_lines: dict = field(default_factory=dict)
    talk_menus: list = field(default_factory=list)


@dataclass
class Ins:
    """A flat instruction: 'exec', 'cond' (False goes to `false`) or 'jump'."""
    kind: str
    stmt: object
    false: int = -1


def flatten(body: list, into: list) -> None:
    """The statement tree in order, an if's body after it."""
    for st in body:
        if isinstance(st, IfStmt):
            cond = Ins('cond', st)
            into.append(cond)
            flatten(st.body, into)
            cond.false = len(into)
        else:
            into.append(Ins('jump' if isinstance(st, JumpStmt) else 'exec', st))


class Addresses:
    """Instruction indexes by statement address: exact, else the first after."""

    def __init__(self, ins: list):
        """Index `ins`."""
        self.exact = {}
        for i, x in enumerate(ins):
            self.exact.setdefault(x.stmt.address, i)
        self.sorted = sorted(self.exact)

    def index(self, address: int) -> int:
        """The instruction at or after `address`, -1 past the end."""
        if address in self.exact:
            return self.exact[address]
        at = bisect.bisect_left(self.sorted, address)
        return self.exact[self.sorted[at]] if at < len(self.sorted) else -1


@dataclass
class State:
    """One translation's running state."""
    strings: list
    ctx: object
    global_locals: frozenset
    objects: list = field(default_factory=list)
    places: list = field(default_factory=list)
    counts: Counter = field(default_factory=Counter)
    by_function: dict = field(default_factory=lambda: defaultdict(Counter))
    locals_used: set = field(default_factory=set)
    in_dialogue: bool = False
    talks: bool = False
    talk_menu: int = -1
    talk_menus: list = field(default_factory=list)
    converse_at: set = field(default_factory=set)
    temp: int = 0
    call_address: int = -1
    on_player: bool = False
    waits: bool = False
    on_object: str = ''
    cyrus_lines: set = field(default_factory=set)
    others_lines: dict = field(default_factory=dict)
    consts: dict = field(default_factory=dict)
    merged: set = field(default_factory=set)
    shot: bool = False
    joins: set = field(default_factory=set)

    def count(self, what: str, category: str, statement: bool = True) -> None:
        """Count a statement (or, not a statement, a function used in a value) by what it became."""
        category = DIALOGUE if self.in_dialogue else category
        if statement:
            self.counts[category] += 1
        self.by_function[what][category] += 1


def key_of(value):
    """'F<i>' for a flag, 'L<i>' for a variable, else None."""
    if isinstance(value, Flag):
        return f'F{value.index}'
    return f'L{value.index}' if isinstance(value, Local) else None


def object_slot(st: State, string_index: int) -> int:
    """The Objects slot of the object a script string names."""
    name = st.strings[string_index] if string_index < len(st.strings) else ''
    for i, known in enumerate(st.objects):
        if known.lower() == name.lower():
            return i
    st.objects.append(name)
    return len(st.objects) - 1


# ----------------------------------------------------------------------------
# The translator
# ----------------------------------------------------------------------------

class Translator:
    """SOUP programs to Papyrus, against SOUP386.DEF's tables and TMRgSoup's library."""

    def __init__(self, names: list, tasks: set, refs: list, lib: dict):
        """`names` by function id; `tasks` lower-case; `refs` [refs] names; `lib` from load_library."""
        self.names, self.tasks, self.refs, self.lib = names, tasks, refs, lib
        self.activate_without_prompt = 0

    def name(self, function: int) -> str:
        """A function's name."""
        return self.names[function] if 0 <= function < len(self.names) else f'fn{function}'

    def is_wait(self, call: CallStmt) -> bool:
        """The script waits on this call: a task called as one."""
        name = self.name(call.function)
        return call.kind == TASK and (name.lower() in self.tasks or name in SPOKEN)

    def translate(self, name: str, description: str, program, ctx, talks: bool, global_locals) -> Output:
        """Translate `program` (redguard_soup.Program). `talks`: its conversation is the dialogue's; `global_locals`:
        variables the dialogue tests, read and set as its globals."""
        ins = []
        flatten(program.body, ins)
        addresses = Addresses(ins)
        st = State(program.strings, ctx, frozenset(global_locals), talks=talks)
        entry = addresses.index(program.entry) if program.entry > 0 else 0
        starts = self._leaders(ins, addresses, entry)
        talk = self._conversation(st, ins, addresses, entry, program) if talks else set()
        blocks = self._blocks(st, ins, starts, addresses, talk)
        head = [f'ScriptName {name} extends TMRgSoup', '{' + description.replace('{', '(').replace('}', ')') + '}', '']
        head += self._variables(st, program.locals) + ['', *early(blocks, entry), *of_opening(blocks), *own_events(), 'Function Dispatch(Int b)']
        _dispatch(head, starts, 0, len(starts) - 1, '  ')
        source = _told_apart('\n'.join(head + ['EndFunction', ''] + blocks) + '\n')
        return Output(name, source, sum(st.counts.values()), st.counts, st.by_function, st.objects, st.places, [],
                      st.global_locals, entry, program.entry > 0, frozenset(st.cyrus_lines),
                      st.others_lines, st.talk_menus)

    def _leaders(self, ins: list, addresses: Addresses, entry: int) -> list:
        """Block starts: 0, the entry, and every start an instruction makes."""
        leaders = {0, entry}
        for i, x in enumerate(ins):
            leaders |= self._leads(x, i, addresses)
        return sorted(a for a in leaders if 0 <= a < len(ins))

    def _leads(self, x: Ins, i: int, addresses: Addresses) -> set:
        """The block starts instruction `x` at `i` makes: after conditions, jumps, waits and ends; jump targets."""
        if x.kind == 'cond':
            return {i + 1, x.false}
        if x.kind == 'jump':
            return {i + 1, addresses.index(x.stmt.to) if x.stmt.kind in ('goto', 'end', 'gosub') else -1}
        if isinstance(x.stmt, CallStmt) and self.is_wait(x.stmt):
            return {i + 1, i} if self.name(x.stmt.function) in RETRIED else {i + 1}
        return {i + 1} if isinstance(x.stmt, OtherStmt) and x.stmt.what in ENDS else set()

    def _conversation(self, st: State, ins: list, addresses: Addresses, entry: int, program) -> set:
        """Code reached only from where Cyrus's talk starts (redguard_routes.talk_starts): the converted
        dialogue's. A start that is no PlayerLineUp call opens the talk there (`st.converse_at`)."""
        line_up, menu_new = (self.names.index(n) if n in self.names else -1 for n in ('PlayerLineUp', 'menuNew'))
        at = {addresses.index(a) for a in talk_starts(program.body, line_up, menu_new)}
        st.converse_at = {i for i in at if not (isinstance(ins[i].stmt, CallStmt) and ins[i].stmt.function == line_up)}
        is_start = [i in at for i in range(len(ins))]
        plain = _reach(ins, addresses, [max(entry, 0), 0] if program.entry > 0 else [max(entry, 0)], is_start, False)
        return _reach(ins, addresses, sorted(at), is_start, True) - plain

    def _blocks(self, st: State, ins: list, starts: list, addresses: Addresses, talk: set) -> list:
        """Each block as a function B<start>."""
        out = []
        st.joins = {x.false if x.kind == 'cond' else addresses.index(x.stmt.to) for x in ins
                    if x.kind == 'cond' or x.kind == 'jump' and x.stmt.kind in ('goto', 'end', 'gosub')}
        for b, start in enumerate(starts):
            end = starts[b + 1] if b + 1 < len(starts) else len(ins)
            st.temp = 0
            out.append(f'Function B{start}()')
            for i in range(start, end):
                st.in_dialogue = i in talk
                out += ['  S_Converse()'] if i in st.converse_at else []
                out += self._instruction(st, ins, i, end, addresses)
            out += ['EndFunction', '']
        return out

    def _variables(self, st: State, locals_: list) -> list:
        """The script's variables (starting values from RAVA), or properties for the dialogue's globals."""
        count = max(len(locals_), max(st.locals_used) + 1 if st.locals_used else 0)
        return [f'GlobalVariable Property G{v} Auto' if v in st.global_locals
                else f'Int v{v} = {locals_[v] if v < len(locals_) else 0}' for v in range(count)]

    def _instruction(self, st: State, ins: list, i: int, end: int, addresses: Addresses) -> list:
        """One instruction's lines; the block's last also names the next."""
        x, nxt = ins[i], i + 1 if i + 1 < len(ins) else -1
        st.shot = st.shot and x.kind == 'exec' and i not in st.joins
        if x.kind == 'cond':
            st.count('if', NATIVE)
            pre = []
            cond = self.condition(st, x.stmt, pre, self._carry_limit(ins, i))
            false = x.false if x.false < len(ins) else -1
            return pre + [f'  If {cond}', f'    Go({nxt})', '  Else', f'    Go({false})', '  EndIf']
        if x.kind == 'jump':
            return self._jump(st, x.stmt, nxt, addresses)
        out = []
        if i in st.merged:
            st.count('assign', NATIVE)
            moved = False
        elif isinstance(x.stmt, AssignStmt) and self.position_of(x.stmt.target):
            moved = self._position_run(st, ins, (i, end), self.position_of(x.stmt.target)[0], out)
        else:
            moved = self.statement(st, x.stmt, nxt, out)
        return out + ([f'  Go({nxt})'] if i == end - 1 and not moved else [])

    def _jump(self, st: State, j: JumpStmt, nxt: int, addresses: Addresses) -> list:
        """goto, end, pause (TaskStop of the call at the address) or gosub."""
        st.count(j.kind, NATIVE)
        target = addresses.index(j.to)
        return {'goto': [f'  Go({target})'], 'end': [f'  EndTo({target})'],
                'pause': [f'  TaskStop({j.to})', f'  Go({nxt})'],
                'gosub': [f'  Gosub({target}, {nxt})']}.get(j.kind, [f'  Go({nxt})'])

    def statement(self, st: State, s, nxt: int, out: list) -> bool:
        """Write a statement; True when it named the next block itself (a wait, return, endint)."""
        if isinstance(s, AssignStmt):
            st.count('assign', NATIVE)
            key = key_of(s.target)
            if key and len(s.formula) == 1 and isinstance(s.formula[0][0], Num) and s.formula[0][1] == 0:
                st.consts[key] = s.formula[0][0].v
            elif key:
                st.consts.pop(key, None)
            pre = []
            step = self.shared_step(st, s, pre)
            value = None if step else self.formula(st, s.formula, pre)
            out += pre + ['  ' + (step or self.store(st, s.target, value))]
            return False
        if isinstance(s, OtherStmt):
            st.count(s.what, NATIVE if s.what in ENDS else NO_EFFECT)
            out.append({'return': '  Ret()', 'endint': '  EndInt()'}.get(s.what, f'  ; {s.what}'))
            return s.what in ENDS
        return self.call(st, s, nxt, out) if isinstance(s, CallStmt) else False

    def shared_step(self, st: State, s: AssignStmt, pre: list):
        """`x = x + d` / `x = x - d` / `x++` on a flag or shared variable as one atomic `Mod`, else None.

        Each script runs on its own Papyrus thread, so a read then a write loses a step another script made between.
        See: docs/commentary/tes4_export_redguard.md#shared-steps
        """
        target, parts = s.target, s.formula
        shared = isinstance(target, Flag) or (isinstance(target, Local) and target.index in st.global_locals)
        if not shared or not parts or parts[0][0] != target:
            return None
        if len(parts) == 1 and parts[0][1] in (10, 11):
            delta = '1' if parts[0][1] == 10 else '-1'
        elif len(parts) == 2 and parts[0][1] in (1, 2) and parts[1][1] == 0:
            delta = self.expr(st, parts[1][0], pre)
            delta = delta if parts[0][1] == 1 else f'-({delta})'
        else:
            return None
        if isinstance(target, Flag):
            return f'ModFlag({target.index}, {delta})'
        st.locals_used.add(target.index)
        return f'G{target.index}.Mod({delta})'

    def store(self, st: State, target, value: str) -> str:
        """Setting a flag, variable or object field."""
        if isinstance(target, Flag):
            return f'SetFlag({target.index}, {value})'
        if isinstance(target, Local):
            st.locals_used.add(target.index)
            return (f'G{target.index}.SetValueInt({value})' if target.index in st.global_locals
                    else f'v{target.index} = {value}')
        found = self.parse_field(target.what) if isinstance(target, Other) else None
        if found and found[1] > 0:
            return f'SetField({self.object_expr(st, found[0])}, {found[1]}, {value})'
        return f'; {getattr(target, "what", target)} = {value} (no Skyrim counterpart)'

    def position_of(self, target):
        """(object, field 1-3) when `target` is a position field."""
        found = self.parse_field(target.what) if isinstance(target, Other) else None
        return found if found and 1 <= found[1] <= 3 else None

    def _position_run(self, st: State, ins: list, span: tuple, obj: str, out: list) -> bool:
        """Position fields set one after another on one object as one move (SetPos)."""
        i, end = span
        comps, run = {}, []
        for j in range(i, end):
            s = ins[j].stmt
            pos = self.position_of(s.target) if ins[j].kind == 'exec' and isinstance(s, AssignStmt) else None
            if not pos or pos[0] != obj or pos[1] in comps:
                break
            comps[pos[1]] = s.formula
            run.append(j)
        if len(comps) < 2:
            return self.statement(st, ins[i].stmt, i + 1 if i + 1 < len(ins) else -1, out)
        st.merged.update(run[1:])
        st.count('assign', NATIVE)
        out += self._set_pos(st, comps, self.object_expr(st, obj))
        return False

    def _set_pos(self, st: State, comps: dict, target: str) -> list:
        """SetPos to a place Redguard names (numbers), else to the worked-out position."""
        if len(comps) == 3 and all(len(f) == 1 and isinstance(f[0][0], Num) and f[0][1] == 0 for f in comps.values()):
            at = st.ctx.place(tuple(comps[k][0][0].v / 256 for k in (1, 2, 3)))
            return [f'  SetPos({target}, {number(at[0])}, {number(at[1])}, {number(at[2])})']
        pre, r = [], f'q{st.temp}'
        st.temp += 1
        pre.append(f'  ObjectReference {r} = {target}')
        x = f'({self.formula(st, comps[1], pre)}) / 256.0 - 32768.0 + OffX' if 1 in comps else f'{r}.GetPositionX()'
        y = f'({self.formula(st, comps[3], pre)}) / 256.0 - 32768.0 + OffY' if 3 in comps else f'{r}.GetPositionY()'
        z = f'-({self.formula(st, comps[2], pre)}) / 256.0' if 2 in comps else f'{r}.GetPositionZ()'
        return pre + [f'  If {r}', f'    SetPos({r}, {x}, {y}, {z})', '  EndIf']

    def parse_field(self, what: str):
        """(object, field number; 0 when TMRgSoup has no such field) of 'object.ref<n>', else None."""
        at = what.rfind('.ref')
        if at < 0 or not what[at + 4:].isdigit():
            return None
        index = int(what[at + 4:])
        name = self.refs[index].lower() if index < len(self.refs) else ''
        return what[:at], TABLE['fields'].get(name, 0)

    def object_expr(self, st: State, obj: str) -> str:
        """An object as a Papyrus reference expression."""
        fixed = {'Me': 'Home()', 'Player': 'Game.GetPlayer()', 'Camera': 'None'}
        if obj in fixed:
            return fixed[obj]
        if obj.startswith('string:') and obj[7:].isdigit():
            return f'Obj({object_slot(st, int(obj[7:]))})'
        return 'None'

    def formula(self, st: State, parts: list, pre: list) -> str:
        """Values combined left to right; a final ++ or -- steps the result."""
        if not parts:
            return '0'
        acc = self.expr(st, parts[0][0], pre)
        for k in range(1, len(parts)):
            op = OPS.get(parts[k - 1][1])
            acc = op.format(acc, self.expr(st, parts[k][0], pre)) if op else acc
        last = parts[-1][1]
        return f'({acc} + 1)' if last == 10 else f'({acc} - 1)' if last == 11 else acc

    def _held(self, value) -> bool:
        """The value is how many of an item Cyrus holds."""
        return isinstance(value, FnValue) and self.name(value.function) == 'HaveItem'

    def _carry_limit(self, ins: list, i: int):
        """Which way an item count in condition `i` always goes, so Cyrus never refuses; None when no limit.

        See: docs/commentary/tes4_export_redguard.md#carry-limits
        """
        if not any(self._held(lhs) for lhs, *_ in ins[i].stmt.conditions):
            return None
        if self._refuses(ins, i + 1):
            return False
        return True if self._refuses(ins, ins[i].false) else None

    def _refuses(self, ins: list, at: int) -> bool:
        """The code from `at` says one of REFUSALS before it branches."""
        for x in ins[at:]:
            if x.kind != 'exec':
                return False
            if isinstance(x.stmt, CallStmt) and self.name(x.stmt.function) in SPOKEN:
                tag = x.stmt.args[0] if x.stmt.args else None
                return isinstance(tag, Num) and tag_string(tag.v) in REFUSALS
        return False

    def condition(self, st: State, f: IfStmt, pre: list, limit: bool = None) -> str:
        """An if's comparisons joined left to right; `limit` stands for a comparison of an item count."""
        acc, conj = None, 0
        for lhs, cmp, rhs, c in f.conditions:
            term = f'({self.expr(st, lhs, pre)} {CMPS[cmp] if cmp < 6 else ">="} {self.expr(st, rhs, pre)})'
            term = str(limit) if limit is not None and self._held(lhs) else term
            acc = term if acc is None else f'({acc} || {term})' if conj == 2 else f'({acc} && {term})'
            conj = c
        return acc or 'True'

    def expr(self, st: State, v, pre: list) -> str:
        """A value as an Int expression; another object's function value is worked out before, on it."""
        if isinstance(v, Num):
            return str(v.v)
        if isinstance(v, Flag):
            return f'Flag({v.index})'
        if isinstance(v, Local):
            st.locals_used.add(v.index)
            return f'G{v.index}.GetValueInt()' if v.index in st.global_locals else f'v{v.index}'
        if isinstance(v, FnValue):
            return self._fn_value(st, v, pre)
        if isinstance(v, Other) and v.what == 'scriptrv':
            return '(Caught() as Int)'
        found = self.parse_field(v.what) if isinstance(v, Other) else None
        return f'GetField({self.object_expr(st, found[0])}, {found[1]})' if found and found[1] > 0 else '0'

    def _fn_value(self, st: State, v: FnValue, pre: list) -> str:
        """A function's value, an Int."""
        name = self.name(v.function)
        call, category = self.function_call(st, name, v.args, pre, True)
        st.count(name, category, statement=False)
        lib = self.lib.get(name.lower())
        value = f'({call} as Int)' if lib and lib[1] else call
        if not v.target or v.target == 'Me':
            return value
        t = f't{st.temp}'
        st.temp += 1
        pre += [f'  {self.on(st, v.target)}', f'  Int {t} = {value}', '  On(None)']
        return t

    @staticmethod
    def target_name(st: State, target) -> str:
        """The script name of the object a call acts on when it names one ('string:k'), else ''."""
        if isinstance(target, str) and target.startswith('string:') and int(target[7:]) < len(st.strings):
            return st.strings[int(target[7:])]
        return ''

    def on(self, st: State, target: str) -> str:
        """Acting on another object from here on."""
        return {'Player': 'OnPlayer()', 'Me': 'On(None)'}.get(target) or f'On({self.object_expr(st, target)})'

    def call(self, st: State, call: CallStmt, nxt: int, out: list) -> bool:
        """A call statement; True when it ends the block (it waits)."""
        name = self.name(call.function)
        if call.target == 'Camera':
            st.count(name, NO_EFFECT)
            out.append(f'  ; Camera.{name}()')
            out += [f'  Task(0.0, {nxt})'] if self.is_wait(call) else []
            return self.is_wait(call)
        pre = []
        st.on_player, st.call_address, st.waits = call.target == 'Player', call.address, self.is_wait(call)
        st.on_object = self.target_name(st, call.target)
        if st.in_dialogue and _responded(name, call):
            expr, category = f'S_None() ; {name}: its response does it', DIALOGUE
        else:
            expr, category = self.function_call(st, name, call.args, pre, False)
        st.on_player, st.call_address, st.on_object = False, -1, ''
        st.count(name, category)
        if name == 'Wait' and st.shot and self.is_wait(call):
            name, expr = 'Hold', expr.replace('S_Wait(', 'S_Hold(', 1)
        st.shot = _keeps_shot(st.shot, name, expr)
        mark = st.ctx.log_mark(name)
        pre += ['  S_AddLog({}, {})'.format(*mark)] if mark else []
        other = bool(call.target) and call.target != 'Me'
        out += pre + ([f'  {self.on(st, call.target)}'] if other else [])
        out += self._call_body(call, name, expr, nxt) + (['  On(None)'] if other else [])
        if self.is_wait(call) and not _returns_seconds(expr, name, self.lib):
            out.append(f'  Task(0.0, {nxt})')
        return self.is_wait(call)

    def _call_body(self, call: CallStmt, name: str, expr: str, nxt: int) -> list:
        """The call's own line: a timed task, a multitask in its slot, or the expression."""
        seconds = _returns_seconds(expr, name, self.lib)
        if self.is_wait(call) and seconds:
            return [f'  Task({expr}, {nxt})']
        if call.kind == 1 and seconds:
            return [f'  If !TaskRunning({call.address})', '    MultiBegin()',
                    f'    MultiAt({call.address}, {expr})', '  EndIf']
        return [f'  {expr}']

    def function_call(self, st: State, name: str, args: tuple, pre: list, is_value: bool) -> tuple:
        """A SOUP function as (Papyrus call, category)."""
        handler = _SPECIAL.get(name)
        found = handler(self, st, name, args, pre) if handler else None
        if found:
            return found
        arg = _Args(self, st, args, pre)
        kind = TABLE['kinds'].get(name, [NATIVE])[0]
        if _is_camera(name) and name.lower() not in self.lib:
            arg.rest(0)
            return ('0' if is_value else 'S_Camera()'), TABLE['kinds'].get(name, [NO_EFFECT])[0]
        lib = self.lib.get(name.lower())
        if lib:
            call = f'S_{lib[0]}({", ".join(arg.of(i) for i in range(lib[2]))})'
            arg.rest(lib[2])
            return call, kind
        arg.rest(0)
        return ('0' if is_value else f'S_None() ; {name}'), kind if name in TABLE['kinds'] else NO_EFFECT

    def use_items_of(self, body: list) -> list:
        """Items a script compares the selected item with (ActiveItem() = n), those compared alone first."""
        counts, order = {}, [0]
        active = self.names.index('ActiveItem') if 'ActiveItem' in self.names else -2

        def walk(statements):
            """Count the ActiveItem comparisons in `statements`."""
            for s in (s for s in statements if isinstance(s, IfStmt)):
                for lhs, cmp, rhs, _ in s.conditions:
                    if not (isinstance(lhs, FnValue) and lhs.function == active and cmp == 0
                            and isinstance(rhs, Num) and rhs.v >= 0):
                        continue
                    alone, first = counts.get(rhs.v, (0, order[0]))
                    order[0] += rhs.v not in counts
                    counts[rhs.v] = (alone + (len(s.conditions) == 1), first)
                walk(s.body)
        walk(body)
        return [k for k, _ in sorted(counts.items(), key=lambda kv: (-kv[1][0], kv[1][1]))]


def of_opening(blocks: list) -> list:
    """The `OfOpening` override of the script that ends the opening: the one that sets the flag LANDED.

    See: docs/commentary/tes4_export_redguard.md#visitors
    """
    if f'  SetFlag({LANDED}, 1)' not in blocks:
        return []
    return ['Bool Function OfOpening()', '  Return True', 'EndFunction', '']


def _returns_seconds(expr: str, name: str, lib: dict) -> bool:
    """The call's value is how long it takes: a line, or a library function returning Float."""
    entry = lib.get(name.lower())
    return expr.startswith(('Line(', 'AmbientLine(', 'S_ActAnimation(', 'S_Act(')) or bool(entry and entry[1] and expr.startswith(f'S_{entry[0]}('))


def _keeps_shot(shot: bool, name: str, expr: str) -> bool:
    """Whether a camera shot, one begun by this call or before it, is all there is to see after it.

    See: docs/commentary/tes4_export_redguard.md#camera-holds
    """
    if _is_camera(name):
        return name not in CAMERA_NAMES and not name.startswith('showPlayer')
    return shot and (name in ('Hold', 'lockoutPlayer') or expr.startswith(('S_None()', 'S_ActAnimation(')))


def _is_camera(name: str) -> bool:
    """A camera function (a shot, a look, a reset)."""
    return name.startswith(('show', 'look')) or name in CAMERA_NAMES


def _reach(ins: list, addresses: Addresses, starts: list, is_line_up: list, through_line_up: bool) -> set:
    """Instructions reached from `starts` (stopping at PlayerLineUp unless `through_line_up`)."""
    seen, work = set(), list(starts)
    while work:
        i = work.pop()
        while 0 <= i < len(ins) and i not in seen:
            seen.add(i)
            if is_line_up[i] and not through_line_up:
                break
            i = _step(ins[i], i, addresses, work)
    return seen


def _step(x: Ins, i: int, addresses: Addresses, work: list) -> int:
    """The instruction after `x` at `i` on this path (-1 at its end), queueing the other ways."""
    if x.kind == 'cond':
        work.append(x.false)
    elif x.kind == 'jump' and x.stmt.kind == 'gosub':
        work.append(i + 1)
        return addresses.index(x.stmt.to)
    elif x.kind == 'jump' and x.stmt.kind in ('goto', 'end'):
        return addresses.index(x.stmt.to)
    elif isinstance(x.stmt, OtherStmt) and x.stmt.what in ENDS:
        return -1
    return i + 1


def _dispatch(out: list, starts: list, lo: int, hi: int, ind: str) -> None:
    """Dispatch(b) as a binary search over the block starts."""
    if lo > hi:
        return
    if hi - lo < 4:
        for k in range(lo, hi + 1):
            out += [f'{ind}{"If" if k == lo else "ElseIf"} b == {starts[k]}', f'{ind}  B{starts[k]}()']
        out += [f'{ind}Else', f'{ind}  Halt()', f'{ind}EndIf']
        return
    mid = (lo + hi + 1) // 2
    out.append(f'{ind}If b < {starts[mid]}')
    _dispatch(out, starts, lo, mid - 1, ind + '  ')
    out.append(f'{ind}Else')
    _dispatch(out, starts, mid, hi, ind + '  ')
    out.append(f'{ind}EndIf')


class _Args:
    """A call's arguments, each worked out into `pre`."""

    def __init__(self, tr: Translator, st: State, args: tuple, pre: list):
        """Arguments `args` of one call."""
        self.tr, self.st, self.args, self.pre = tr, st, args, pre

    def of(self, i: int) -> str:
        """Argument `i` as an expression ('0' when missing)."""
        return self.tr.expr(self.st, self.args[i], self.pre) if i < len(self.args) else '0'

    def const(self, i: int):
        """Argument `i` when a number."""
        return self.args[i].v if i < len(self.args) and isinstance(self.args[i], Num) else None

    def rest(self, start: int) -> None:
        """Evaluate the arguments from `start` for their effect only."""
        for i in range(start, len(self.args)):
            self.of(i)

    def string(self, i: int):
        """The script string argument `i` names (a 'string<n>' value)."""
        a = self.args[i] if i < len(self.args) else None
        if isinstance(a, Other) and a.what.startswith('string') and a.what[6:].isdigit():
            n = int(a.what[6:])
            return self.st.strings[n] if n < len(self.st.strings) else None
        return None


# ----------------------------------------------------------------------------
# Functions resolved through the context
# ----------------------------------------------------------------------------

def _line(tr: Translator, st: State, name: str, args: tuple, pre: list) -> tuple:
    """RTX / rtxAnim / RTXp / RTXpAnim: a line said (Line(index, text, seconds, cyrus))."""
    a = _Args(tr, st, args, pre)
    cyrus, tag = name.startswith('RTXp'), a.const(0)
    if tag is None:
        return 'Line(-1, "", 0.0, False)', APPROXIMATE
    silent = st.in_dialogue or not (cyrus or st.on_object) and st.ctx.greeting(tag)
    index, text, seconds = (-1, '', 0.0) if silent else st.ctx.line(tag, cyrus, st.on_object)
    shown = name == 'rtxAnim' and not (silent or st.on_object) and st.ctx.shown(a.const(1))
    if shown:
        pre.append(f'  S_Gesture("{shown[0]}")')
    if cyrus and index >= 0:
        st.cyrus_lines.add(index)
    elif st.on_object and index >= 0:
        st.others_lines[index] = st.on_object.upper()
    return f'Line({index}, "{escape(text)}", {number(seconds)}, {cyrus})', NATIVE


def _ambient_line(tr: Translator, st: State, _name: str, args: tuple, pre: list) -> tuple:
    """AmbientRtx: the line's recording as a sound, its text not shown."""
    tag = _Args(tr, st, args, pre).const(0)
    if tag is None:
        return 'AmbientLine(-1, 0.0)', APPROXIMATE
    index, _, seconds = (-1, '', 0.0) if st.in_dialogue else st.ctx.line(tag, True)
    return f'AmbientLine({index}, {number(seconds)})', NATIVE


def _ambient_sound(tr: Translator, st: State, _name: str, args: tuple, pre: list) -> tuple:
    """AmbientSound with its call site (one task per site)."""
    a = _Args(tr, st, args, pre)
    return f'S_AmbientSound({a.of(0)}, {a.of(1)}, {a.of(2)}, {st.call_address})', NATIVE


def _show_item(tr: Translator, st: State, name: str, args: tuple, pre: list) -> tuple:
    """ShowItem: what the item viewer says, always the item's own words; the close-up has no counterpart."""
    a = _Args(tr, st, args, pre)
    a.rest(0)
    item = a.const(0)
    if name == 'ShowItemNoRtx' or item is None:
        return f'S_None() ; {name}: the item close-up', NO_EFFECT
    text = st.ctx.item_text(item)
    return (f'S_ShowText("{escape(text)}", {item})', APPROXIMATE) if text else ('S_None() ; ShowItem: no text', NO_EFFECT)


def _open_shell(tr: Translator, st: State, name: str, args: tuple, pre: list):
    """OpenShell: a program of the scene run on its own; shootPlayer's projectile program too, landing at once.

    See: docs/commentary/tes4_export_redguard.md#projectile-programs
    """
    a = _Args(tr, st, args, pre)
    program = a.string(0)
    shell = st.ctx.shell(program) if program else -1
    if shell >= 0:
        a.rest(1)
        return f'S_OpenShell({shell})', NATIVE if name == 'OpenShell' else APPROXIMATE
    return None if name == 'shootPlayer' else ('S_None() ; OpenShell: no such program', APPROXIMATE)


def _add_log(tr: Translator, st: State, _name: str, args: tuple, pre: list) -> tuple:
    """AddLog: the entry's quest and stage."""
    tag = _Args(tr, st, args, pre).const(0)
    if tag is None:
        return 'S_None() ; AddLog: entry worked out at run time', APPROXIMATE
    entry = st.ctx.log_entry(tag)
    return ('S_AddLog({}, {})'.format(*entry) if entry else 'S_None() ; AddLog: no text'), NATIVE


def _load_world(tr: Translator, st: State, _name: str, args: tuple, pre: list) -> tuple:
    """LoadWorld(map, marker, facing): the load door its script opens, nothing where
    one does it alone, else a move to the place. A map kept in a flag is the one the flag starts with.

    See: docs/commentary/tes4_export_redguard.md#maps-by-time-of-day
    """
    a = _Args(tr, st, args, pre)
    held = st.consts.get(key_of(args[0])) if args and a.const(0) is None else None
    the_map = a.const(0) if a.const(0) is not None else held
    if the_map is None and args and isinstance(args[0], Flag):
        the_map = st.ctx.flag_start(args[0].index)
    if st.ctx.load_world_is_door(the_map, a.const(1), held is not None):
        return 'S_OpenDoor()' if st.ctx.opens_door() else 'S_None() ; LoadWorld: the load door here does this', NATIVE
    st.places.append((the_map, a.const(1), a.const(2)))
    return f'S_LoadWorld({len(st.places) - 1})', NATIVE if the_map is not None else APPROXIMATE


def _set_attribute(tr: Translator, st: State, name: str, args: tuple, pre: list) -> tuple:
    """SetAttribute / SetMyAttr: acting in Skyrim for some attributes."""
    a = _Args(tr, st, args, pre)
    acting = a.const(0) in TABLE['acting_attributes']
    pose = a.const(0) == IDLE and not (st.on_player or st.on_object) and st.ctx.held(a.const(1))
    if pose:
        return f'S_Pose({a.of(1)}, "{pose[0]}", "{pose[1]}")', NATIVE
    return f'S_{name}({a.of(0)}, {a.of(1)})', NATIVE if acting else APPROXIMATE


def _view_gxa(tr: Translator, st: State, _name: str, args: tuple, pre: list) -> tuple:
    """ViewGXA: a screen picture."""
    a = _Args(tr, st, args, pre)
    file = a.string(0) or ''
    picture = st.ctx.picture(file) if file else -1
    return f'S_ViewGXA({picture}, {a.of(1)}, {a.of(2)})', NATIVE if picture >= 0 else APPROXIMATE


def _in_rectangle(tr: Translator, st: State, _name: str, args: tuple, pre: list):
    """InRectangle with numbered corners: the rectangle in Skyrim's coordinates (256ths of a unit)."""
    a = _Args(tr, st, args, pre)
    c = [a.const(i) for i in range(4)]
    if None in c:
        return None
    mids = ((c[0] + c[2]) // 2, (c[1] + c[3]) // 2)
    corners = [(c[0], c[1]), (c[2], c[1]), (c[0], c[3]), (c[2], c[3]), (mids[0], c[1]), (mids[0], c[3]),
               (c[0], mids[1]), (c[2], mids[1])]
    pts = [st.ctx.place((x / 256, 0.0, z / 256)) for x, z in corners]
    lo = [int(min(p[k] for p in pts) // 1) for k in (0, 1)]
    hi = [-int(-max(p[k] for p in pts) // 1) for k in (0, 1)]
    return f'S_InRectangleSk({lo[0]}, {lo[1]}, {hi[0]}, {hi[1]})', NATIVE


def _activate(tr: Translator, st: State, name: str, args: tuple, pre: list) -> tuple:
    """ACTIVATE / TorchActivate: never true when its label has no RTX entry."""
    label = _Args(tr, st, args, pre).const(0)
    if label is not None and not st.ctx.has_rtx(label):
        tr.activate_without_prompt += 1
        return '0', NATIVE
    return f'S_{name}(0)', NATIVE


def _menu_new(_tr: Translator, st: State, _name: str, _args: tuple, _pre: list) -> tuple:
    """menuNew: the menu whose pick `menuProc` waits for."""
    st.talk_menu = st.call_address
    return 'S_None() ; menuNew', DIALOGUE


def _menu_add(tr: Translator, st: State, _name: str, args: tuple, pre: list) -> tuple:
    """menuAddItem: a topic of the dialogue's."""
    _Args(tr, st, args, pre).rest(0)
    return 'S_None() ; menuAddItem', DIALOGUE


def _menu_proc(_tr: Translator, st: State, _name: str, _args: tuple, _pre: list) -> tuple:
    """menuProc: wait for the player's pick in the talker's dialogue."""
    if not st.talks or st.talk_menu < 0:
        return 'S_None() ; menuProc', DIALOGUE
    if st.talk_menu not in st.talk_menus:
        st.talk_menus.append(st.talk_menu)
    return f'S_TalkMenu({st.talk_menus.index(st.talk_menu)})', DIALOGUE


def _line_up(_tr: Translator, st: State, _name: str, _args: tuple, _pre: list):
    """PlayerLineUp: a talker opens the conversation (the dialogue's); else nothing.

    See: docs/commentary/tes4_export_redguard.md#speaker-starts
    """
    return ('S_Converse()', NATIVE) if st.talks else None


def _responded(name: str, call: CallStmt) -> bool:
    """Whether a conversation's response already does this call (redguard_routes records it as an event)."""
    if name == 'beginCombat':
        return call.target in (None, 'Me')
    known = [isinstance(a, Num) for a in call.args[:2]]
    if name == 'QueueMovie':
        return known == [True]
    return name in RESPONDED and len(known) == 2 and all(known) and (name == 'LoadWorld' or call.args[1].v != 0)


def _told_apart(source: str) -> str:
    """The calls that mean something else in a script which also makes another (TOLD_APART).

    See: docs/commentary/tes4_export_redguard.md#global-flags
    See: docs/commentary/tes4_export_redguard.md#any-hand
    See: docs/commentary/tes4_export_redguard.md#flask-catches
    """
    for other, call, meant in TOLD_APART:
        if other in source:
            source = source.replace(call, meant)
    return source


def _push_animation(tr: Translator, st: State, _name: str, args: tuple, pre: list) -> tuple:
    """PushAnimation: a prop drawn with its groups plays the clip, for its time, and who casts with it casts. A person
    plays nothing, but a script that waits on it still does.

    See: docs/commentary/tes4_export_redguard.md#animation-groups
    """
    a = _Args(tr, st, args, pre)
    own = not (st.on_player or st.on_object)
    spell = None if st.on_player else st.ctx.cast(a.const(0), st.on_object)
    if spell is not None:
        return f'S_PushCast({spell})', NATIVE
    clip = own and st.ctx.pushed(a.const(0), a.const(1))
    if clip:
        return f'S_PushAnimation("{clip[0]}", {clip[1]:.2f})', NATIVE
    seconds = st.ctx.acted(a.const(0), a.const(1)) if own and st.waits and not st.in_dialogue else 0.0
    shown = own and not st.in_dialogue and st.ctx.shown(a.const(0))
    if shown:
        return (f'S_Act({number(seconds)}, "{shown[0]}", "{shown[1]}")' if seconds else f'S_Gesture("{shown[0]}")'), NATIVE
    return (f'S_ActAnimation({number(seconds)})', APPROXIMATE) if seconds else ('S_None() ; PushAnimation', NO_EFFECT)


def _play_animation(tr: Translator, st: State, _name: str, args: tuple, pre: list):
    """PlayAnimation, which no script waits for: what a person is seen to do with that group, if anything."""
    a = _Args(tr, st, args, pre)
    shown = not (st.on_player or st.on_object or st.in_dialogue) and st.ctx.shown(a.const(0))
    return (f'S_Gesture("{shown[0]}")', NATIVE) if shown else None


def _flat_animate(tr: Translator, st: State, _name: str, args: tuple, pre: list):
    """FlatAnimate, a flat picture's burst: on a person, the light in which he comes or goes by magic.

    See: docs/commentary/tes4_export_redguard.md#scripted-casts
    """
    if st.on_player or not st.ctx.person(st.on_object):
        return None
    _Args(tr, st, args, pre).rest(0)
    return 'S_Burst()', APPROXIMATE


def _plain(call: str):
    """A function whose call is fixed."""
    return lambda *_: (call, NATIVE)


_SPECIAL = {
    'AmbientRtx': _ambient_line, 'RTX': _line, 'rtxAnim': _line, 'RTXp': _line, 'RTXpAnim': _line,
    'AmbientSound': _ambient_sound, 'ShowItem': _show_item, 'ShowItemNoRtx': _show_item, 'OpenShell': _open_shell,
    'shootPlayer': _open_shell, 'PlayerLineUp': _line_up,
    'AddLog': _add_log, 'LoadWorld': _load_world, 'SetAttribute': _set_attribute, 'SetMyAttr': _set_attribute,
    'PushAnimation': _push_animation, 'PlayAnimation': _play_animation, 'FlatAnimate': _flat_animate, 'ViewGXA': _view_gxa, 'InRectangle': _in_rectangle,
    'ACTIVATE': _activate, 'TorchActivate': _activate, 'menuNew': _menu_new, 'menuAddItem': _menu_add,
    'menuProc': _menu_proc, 'menuSelection': _plain('S_menuSelection()'), 'ActiveItem': _plain('S_ActiveItem()'),
}
