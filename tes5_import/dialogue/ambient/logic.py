"""Conditions as CNF over atoms, and their emission as CTDAs.

An `Atom` is one TES5 CTDA with its run-on fields cleared, plus its CIS2 and
the role it tests: 'self' (the line's speaker), 'other' (the listener) or
'world' (quest state, globals, time).  Where it is emitted decides the run-on:
a line's own conditions, a scene phase, or the Story Manager event.

`any_of` turns an OR of conjunctions (the lines of a topic) into the CNF the
engine can hold, keeping only the clauses some real NPC can falsify.

See: docs/commentary/tes5_import_ambient_conversations.md#existence-conditions
"""

import operator
import struct
from collections import defaultdict, namedtuple

from ...base.writer import pack_string_subrecord, pack_subrecord

Atom = namedtuple('Atom', 'ctda cis2 role')

#: CTDA type-byte flags.
CTDA_OR = 0x01
CTDA_USE_GLOBAL = 0x04

#: CTDA run-on values: subject, quest alias, Story Manager event data.
RUN_SUBJECT, RUN_ALIAS, RUN_EVENT = 0, 5, 7

#: TES5 functions that read the world rather than the actor they run on.
WORLD_FUNCS = frozenset({56, 58, 59, 74, 77, 84, 130, 131, 132, 543, 550, 629})

#: Comparison operator (type >> 5) -> its test: == != > >= < <=.
_OPS = (operator.eq, operator.ne, operator.gt, operator.ge, operator.lt, operator.le)

#: Comparison operator (type >> 5) -> its negation: == != > >= < <=.
_NEGATED_OP = {0: 1, 1: 0, 2: 5, 3: 4, 4: 3, 5: 2}

#: Clause count past which a CNF is too large to emit.
MAX_CLAUSES = 400

#: Probe points past every threshold, for the tautology test.
_FAR = 1e9


def make_atom(ctda: bytes, cis2: str = '') -> Atom:
    """An Atom from a TES5 CTDA: run-on Target means 'other', world functions 'world'."""
    run_on = struct.unpack_from('<I', ctda, 20)[0]
    func = struct.unpack_from('<H', ctda, 8)[0]
    role = 'other' if run_on == 1 else ('world' if func in WORLD_FUNCS else 'self')
    base = bytes([ctda[0] & ~CTDA_OR]) + ctda[1:20] + struct.pack('<IIi', 0, 0, -1)
    return Atom(base, cis2 or '', role)


def build_atom(func: int, param1: int = 0, param2: int = 0, value: float = 1.0,
               op: int = 0, role: str = 'world') -> Atom:
    """An Atom built from scratch; `op` is the comparison index (0 ==, 1 !=, 2 >, ...)."""
    ctda = struct.pack('<B3xfHHIIIIi', op << 5, value, func, 0, param1, param2, 0, 0, -1)
    return Atom(ctda, '', role)


def func_of(atom: Atom) -> int:
    """The TES5 function index an atom tests."""
    return struct.unpack_from('<H', atom.ctda, 8)[0]


def params_of(atom: Atom) -> tuple:
    """(param1, param2) of an atom."""
    return struct.unpack_from('<II', atom.ctda, 12)


def comparison(atom: Atom) -> tuple:
    """(operator index, comparison value) of an atom, value None when it is a global."""
    op = atom.ctda[0] >> 5
    if atom.ctda[0] & CTDA_USE_GLOBAL:
        return op, None
    return op, struct.unpack_from('<f', atom.ctda, 4)[0]


def compare(op: int, value: float, comp: float) -> bool:
    """Evaluate one CTDA comparison."""
    return op < len(_OPS) and _OPS[op](value, comp)


def negate(atom: Atom) -> Atom:
    """The atom with its comparison inverted."""
    op = _NEGATED_OP.get(atom.ctda[0] >> 5, 0)
    return atom._replace(ctda=bytes([(atom.ctda[0] & 0x1F) | (op << 5)]) + atom.ctda[1:])


def _variable(atom: Atom) -> tuple:
    """What an atom compares, without the comparison: equal keys test one value."""
    return atom.ctda[8:20], atom.cis2, atom.role, atom.ctda[0] & CTDA_USE_GLOBAL


def is_tautology(atoms) -> bool:
    """True when some variable's comparisons in this OR cover every value it can take."""
    by_var = {}
    for atom in atoms:
        op, comp = comparison(atom)
        if comp is not None:
            by_var.setdefault(_variable(atom), []).append((op, comp))
    for tests in by_var.values():
        if len(tests) < 2:
            continue
        points = {-_FAR, _FAR} | {c + d for _o, c in tests for d in (-0.5, 0.0, 0.5)}
        if all(any(compare(op, p, c) for op, c in tests) for p in points):
            return True
    return False


def _absorb(clauses) -> list:
    """`clauses` (bit sets) without those that contain another, which are implied.

    A kept clause is filed under its highest atom, so a clause meets only those that could be inside it.
    """
    kept, filed = [], defaultdict(list)
    for clause in sorted(clauses, key=int.bit_count):
        left = clause
        while left:
            top = left.bit_length()
            if any(smaller & clause == smaller for smaller in filed.get(top, ())):
                break
            left ^= 1 << (top - 1)
        else:
            kept.append(clause)
            filed[clause.bit_length()].append(clause)
    return kept


def _joined(clauses: list, groups: set) -> set:
    """Every clause OR-ed with every group; a clause already holding a group stands alone, as it implies its others."""
    out = set()
    for clause in clauses:
        joined = {clause | group for group in groups}
        out |= {clause} if clause in joined else joined
    return out


def _live_alternatives(alternatives, falsifiers) -> 'list | None':
    """Each alternative's falsifiable groups, weakest first and then in line order; None if one always holds."""
    live = {}
    for alt in alternatives:
        groups = frozenset(frozenset(g) for g in alt if falsifiers(frozenset(g)))
        if not groups:
            return None
        live[groups] = None
    kept = []
    for alt in sorted(live, key=len):
        if not any(k <= alt for k in kept):
            kept.append(alt)
    return kept


def any_of(alternatives, falsifiers, limit: int = MAX_CLAUSES) -> 'list | None':
    """CNF clauses (frozensets of atoms) true exactly when some alternative holds.

    Each alternative is a conjunction: a sequence of OR groups (frozensets).
    `falsifiers(clause)` returns a bitmask of the NPCs that can make the clause
    false; a clause no NPC can falsify is dropped.  [] means always true; None
    means the CNF grew past `limit` clauses.
    """
    live = _live_alternatives(alternatives, falsifiers)
    if live is None:
        return []
    atoms = list({atom: None for alt in live for group in alt for atom in group})
    bit = {atom: 1 << i for i, atom in enumerate(atoms)}
    falsifiable = {}

    def clause_of(bits: int) -> frozenset:
        """The atoms of a bit set."""
        members = []
        while bits:
            members.append(atoms[bits.bit_length() - 1])
            bits ^= 1 << (bits.bit_length() - 1)
        return frozenset(members)

    def lives(bits: int) -> bool:
        """Whether some NPC can make a clause false, asked once per clause."""
        if bits not in falsifiable:
            falsifiable[bits] = bool(falsifiers(clause_of(bits)))
        return falsifiable[bits]

    clauses = None
    for alt in live:
        groups = {sum(bit[atom] for atom in group) for group in alt}
        step = groups if clauses is None else _joined(clauses, groups)
        clauses = [c for c in _absorb(step) if lives(c)]
        if len(clauses) > limit:
            return None
    return sorted(map(clause_of, clauses or ()), key=_clause_key)


def _clause_key(clause) -> tuple:
    """Deterministic order: shortest clauses first, then by bytes."""
    return len(clause), sorted((a.ctda, a.cis2, a.role) for a in clause)


def ordered(clause) -> list:
    """A clause's atoms in deterministic order."""
    return sorted(clause, key=lambda a: (a.ctda, a.cis2, a.role))


def pack_clauses(clauses, place) -> bytes:
    """CTDA [CIS2] subrecords for AND-joined OR clauses.

    `place(atom)` returns the (run_on, reference, param3) the atom runs with.
    """
    out = b''
    for clause in clauses:
        atoms = ordered(clause)
        for i, atom in enumerate(atoms):
            run_on, ref, param3 = place(atom)
            flag = CTDA_OR if i < len(atoms) - 1 else 0
            ctda = (bytes([atom.ctda[0] | flag]) + atom.ctda[1:20]
                    + struct.pack('<IIi', run_on, ref, param3))
            out += pack_subrecord('CTDA', ctda)
            if atom.cis2:
                out += pack_string_subrecord('CIS2', atom.cis2)
    return out
