"""What Redguard's dead carry: the search in a fighter's script, taken out of it and given to the body as its inventory.

Redguard has no looting. A dead fighter's script waits for Cyrus to use the body, rolls a number and hands him gold or a
potion. In Skyrim the body is opened instead, so the search goes and what it could give is on the body from the start.
See: docs/commentary/tes4_export_redguard.md#remains
"""

import operator
from dataclasses import replace

from .redguard_containers import leveled
from .redguard_soup import AssignStmt, CallStmt, FnValue, IfStmt, JumpStmt, Local, Num, statements, tests_own

#: An if's comparisons by number (redguard_soup.IfStmt).
COMPARE = (operator.eq, operator.ne, operator.lt, operator.gt, operator.le, operator.ge)
#: How conditions join: the next one must hold too.
AND = 1


# ----------------------------------------------------------------------------
# The search in a script
# ----------------------------------------------------------------------------

class Remains:
    """Finds, removes and rolls the searches of one game's scripts."""

    def __init__(self, library):
        """`library`: the run's RedguardLibrary, for its function numbers."""
        self.used, self.gives, self.dead, self.has, self.random = map(
            library.function_id, ('ACTIVATE', 'AddItem', 'isDead', 'HaveItem', 'QuickRnd'))

    def search(self, body: list):
        """The if by which a script that asks about its actor's death has Cyrus search it, else None."""
        if not tests_own(body, self.dead):
            return None
        return next((st for st in body if isinstance(st, IfStmt) and len(st.body) == 1 and self._is_use(st.body[0])), None)

    def _is_use(self, st) -> bool:
        """An if on ACTIVATE with an AddItem in it."""
        return (isinstance(st, IfStmt) and tests_own([st], self.used)
                and any(isinstance(s, CallStmt) and s.function == self.gives for s in statements(st.body)))

    def without(self, program):
        """`program` without its search. A variable the search sets and the rest of the script reads is still set by the
        use: a skeleton rises again once it has been searched."""
        search = self.search(program.body)
        if search is None:
            return program
        rest = [st for st in program.body if st is not search]
        read = locals_read(rest)
        use = search.body[0]
        sets = [st for st in statements(use.body) if isinstance(st, AssignStmt) and st.target in read]
        marks = list({st.target: st for st in reversed(sets)}.values())
        kept = [replace(search, body=[replace(use, body=marks)])] if marks else []
        return replace(program, body=[k for st in program.body for k in (kept if st is search else [st])])

    def outcomes(self, program, owned: int) -> list:
        """[(item, count)] the search gives for each number its roll can come to, when Cyrus owns `owned` of anything."""
        search = self.search(program.body)
        if search is None:
            return []
        rolls = [(st.target, st.formula[0][0].args[0].v) for st in statements(program.body) if isinstance(st, AssignStmt)
                 and isinstance(st.formula[0][0], FnValue) and st.formula[0][0].function == self.random]
        asked = locals_read(search.body)
        rolled, highest = next((r for r in rolls if r[0] in asked), (None, 0))
        return [self._given(search.body[0].body, {rolled: n}, owned)[0] for n in range(highest + 1)]

    def _given(self, body: list, values: dict, owned: int) -> tuple:
        """([(item, count)], whether a goto ended it) of running `body` with the variables' `values`."""
        given = []
        for st in body:
            if isinstance(st, JumpStmt):
                return given, True
            if isinstance(st, CallStmt) and st.function == self.gives:
                given.append((st.args[0].v, st.args[1].v))
            elif isinstance(st, IfStmt) and self._holds(st.conditions, values, owned):
                more, ended = self._given(st.body, values, owned)
                given += more
                if ended:
                    return given, True
        return given, False

    def _holds(self, conditions: list, values: dict, owned: int) -> bool:
        """An if's conditions, joined left to right; a variable without a value is 0."""
        def number(value):
            """What a condition compares: a number, what Cyrus owns, or a variable's value."""
            if isinstance(value, Num):
                return value.v
            return owned if isinstance(value, FnValue) and value.function == self.has else values.get(value, 0)
        result, joined = True, AND
        for left, compare, right, join in conditions:
            holds = COMPARE[compare](number(left), number(right))
            result = result and holds if joined == AND else result or holds
            joined = join
        return result


def locals_read(body: list) -> set:
    """The variables the ifs in `body` test."""
    return {value for st in statements(body) if isinstance(st, IfStmt)
            for left, _, right, _ in st.conditions for value in (left, right) if isinstance(value, Local)}


# ----------------------------------------------------------------------------
# The body's inventory
# ----------------------------------------------------------------------------

def carried(run, remains: Remains, program, items: dict, name: str) -> list:
    """[(FormID, count)] a body carries for the search in `program`: what it always gives, and a leveled list `name` with
    one entry for each number of its roll. `items` is {ITEM.INI index: (FormID, EditorID)}."""
    out = []
    for owned in (1, 0):
        rolls = remains.outcomes(program, owned)
        always = set(map(tuple, rolls))
        if len(always) == 1:
            out += [(items[item][0], n) for item, n in rolls[0] if (items[item][0], n) not in out]
        elif rolls and owned:
            out.append((leveled(run, name, 0, 0, [(items[item][0], n) for roll in rolls for item, n in roll]), 1))
    return out
