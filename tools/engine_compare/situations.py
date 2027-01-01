"""Situations a source line is tried in: a real person, a place, and the state its conditions ask about.

Who the speaker is comes from the records and is never varied; stages, variables and the like are state.
See: docs/plans/converter_confidence.md#situations
"""
from collections import namedtuple

from tools.engine_compare.conditions import USE_GLOBAL, engine_key, groups, holds, operator, solve, value_of

#: One case; `facts` by engine key, `failed` the group made to fail or -1, `proxy` whether an object speaks instead.
Situation = namedtuple('Situation', 'line speaker cell facts failed proxy', defaults=(False,))

#: The player's base record, the only listener a line is tried on.
_PLAYER_BASE = 7

#: Functions reading a script variable, which is 0 when the source names one that does not exist.
_VARIABLES = {'GetQuestVariable', 'GetScriptVariable'}

#: How many speakers a line is tried with, spread over everyone it allows.
_SPEAKERS = 3


#: What each function about the speaker reads: (the person, the form named).
_IDENTITY = {'GetIsID': lambda me, form: me.fid == form, 'GetIsRace': lambda me, form: me.race == form,
             'GetIsClass': lambda me, form: me.job == form, 'GetIsSex': lambda me, form: me.female == form,
             'GetInFaction': lambda me, form: me.factions.get(form, -1) >= 0,
             'GetFactionRank': lambda me, form: me.factions.get(form, -1),
             'GetIsVoiceType': lambda me, form: me.voice == form}


def everyone_passing(test, named: int, people, only: bool, read) -> frozenset:
    """The people a test about the speaker holds for; `only` when it reads 1 for the one `named` and 0 for the rest."""
    if not only:
        return frozenset(fid for fid in people if holds(test, read(fid)))
    out = frozenset(people) if holds(test, 0.0) else frozenset()
    one = frozenset({named} & people.keys())
    return out | one if holds(test, 1.0) else out - one


class Cast:
    """Who passes each test of a speaker's identity, looked up once for the whole plugin."""

    def __init__(self, source):
        """Take the source plugin's people."""
        self.source = source
        self._passing = {}

    def value(self, test, person) -> 'float | None':
        """What a test about the speaker's identity, or the listener being the player, reads; None for state."""
        name = self.source.game.names.get(test.func, '')
        if test.run_on:
            return float(test.p0 == _PLAYER_BASE) if name == 'GetIsID' else None
        if name == 'GetIsPlayableRace':
            return float(person.race in self.source.playable)
        if name == 'IsInList':
            return float(person.fid in self.source.lists.get(test.p0, ()))
        return float(_IDENTITY[name](person, test.p0)) if name in _IDENTITY else None

    def passing(self, test) -> frozenset:
        """The people an identity test holds for."""
        if test not in self._passing:
            people = self.source.people
            only = self.source.game.names.get(test.func) == 'GetIsID' and not test.run_on
            self._passing[test] = everyone_passing(test, test.p0, people, only, lambda f: self.value(test, people[f]))
        return self._passing[test]

    def fits(self, group: list) -> 'frozenset | None':
        """The people an OR group leaves, or None when it also asks about state."""
        someone = next(iter(self.source.people.values()))
        if any(self.value(test, someone) is None for test in group):
            return None
        return frozenset().union(*(self.passing(test) for test in group))


def in_family(cell, anchor) -> bool:
    """Oblivion's GetInCell: the cell's EditorID begins with the named cell's."""
    return bool(cell and anchor) and cell.edid.startswith(anchor.edid)


def _places(source, person, tests: list) -> list:
    """Cells worth trying: where the speaker lives, one indoors and one outdoors of each named family, and nowhere."""
    out = [source.cells.get(cell) for cell in person.cells[:1]]
    for anchor in {t.p0: source.cells.get(t.p0) for t in tests if source.game.names.get(t.func) == 'GetInCell'}.values():
        family = [c for c in source.cells.values() if in_family(c, anchor)]
        out += [next((c for c in family if bool(c.interior) == inside), None) for inside in (True, False)]
    return [*dict.fromkeys(cell for cell in out if cell), None]


class Trials:
    """Builds every situation a line is tried in."""

    def __init__(self, source):
        """Take the source plugin."""
        self.source, self.cast = source, Cast(source)
        self._where = {}

    def of(self, line, ours: frozenset) -> list:
        """The allowed situation for a few speakers, and one per group failing alone; `ours` are those Skyrim lets speak.

        Nobody without a recording of a recorded line is tried, nor another speaker for a line whose speaker a script fixes.
        A line that names its speaker is tried first with someone ours leaves out. One that names nobody is tried with
        the people ours picked. See: docs/plans/converter_confidence.md#accepted
        """
        split = groups(line.tests)
        fits = [self.cast.fits(group) for group in split]
        allowed = self._everyone(fits, -1)
        calls = self.source.spoken_by.get(line.topic, set())
        said = {person for person, _ in calls} - {None}
        proxy = bool(calls) and all(through for _, through in calls)
        allowed = allowed & said or allowed - self.source.creatures - self.source.objects or allowed - self.source.objects or allowed
        if line.fid in self.source.recorded:
            allowed &= self._heard(line)
        chosen = sorted(allowed & ours or allowed)
        lost = sorted(allowed - ours)[:1] if self._names_someone(fits) else []
        out = [self._situation(line, split, fid, -1)
               for fid in lost + chosen[::max(1, -(-len(chosen) // _SPEAKERS))]]
        fixed = proxy or any(person is None for person, _ in calls)
        for failed, fit in enumerate(fits):
            if fixed and fit is not None:
                continue
            others = frozenset() if fit is None else self._everyone(fits, failed) - fit
            pool = chosen if fit is None else sorted(others & ours or others)
            if pool:
                out.append(self._situation(line, split, pool[len(pool) // 2], failed))
        return [s._replace(proxy=proxy) for s in out if s]

    def _heard(self, line) -> frozenset:
        """The people whose voice recorded a line."""
        return frozenset().union(*(self.source.sounding.get(voice, ()) for voice in self.source.recorded.get(line.fid, ())))

    def _names_someone(self, fits: list) -> bool:
        """Whether some group leaves fewer than half of the people."""
        return any(fit is not None and 2 * len(fit) < len(self.source.people) for fit in fits)

    def to_another(self, line) -> bool:
        """Whether a line is meant for a listener other than the player."""
        return any(self.cast.fits(group) == frozenset() and all(test.run_on for test in group)
                   for group in groups(line.tests))

    def _everyone(self, fits: list, without: int) -> frozenset:
        """The people every identity group but one leaves."""
        out = frozenset(self.source.people)
        for index, fit in enumerate(fits):
            if fit is not None and index != without:
                out &= fit
        return out

    def _situation(self, line, split: list, fid: int, failed: int) -> 'Situation | None':
        """The first place in which the wanted groups can hold for this speaker."""
        person = self.source.people[fid]
        key = line.fid, person.cells[:1] and person.cells[0]
        if key not in self._where:
            self._where[key] = _places(self.source, person, line.tests)
        for cell in self._where[key]:
            facts = self._facts(split, person, cell, failed)
            if facts is not None:
                return Situation(line, person, cell, facts, failed)
        return None

    def given(self, test, person, cell) -> 'float | None':
        """What a test reads from the records alone, or None for state."""
        name = self.source.game.names.get(test.func)
        if name == 'GetInCell' and not test.run_on:
            return float(in_family(cell, self.source.cells.get(test.p0)))
        if name in _VARIABLES and (test.p0, test.p1) not in self.source.variables:
            return 0.0
        return self.cast.value(test, person)

    def _facts(self, split: list, person, cell, failed: int) -> 'dict | None':
        """Every fact the source engine will ask for, or None when this speaker and place cannot do it."""
        known, wanted, least = {}, [], []
        for index, group in enumerate(split):
            reads = [(test, self.given(test, person, cell)) for test in group]
            known.update((engine_key(test), value) for test, value in reads if value is not None)
            state = [test for test, value in reads if value is None]
            passes = any(value is not None and holds(test, value) for test, value in reads)
            if passes and index == failed or not (passes or state or index == failed):
                return None
            wanted += [(test, index != failed) for test in state]
            least += [(test, index != failed) for test in (state if index == failed else state[:1])]
        solved = solve(wanted)
        if solved is None and (solved := solve(least)) is not None:
            solved |= {engine_key(t): value_of(t) for t, _ in wanted if engine_key(t) not in solved}
        return None if solved is None else known | solved


def same_test(a, b) -> bool:
    """Whether two tests compare the same way with the same number, or the same global."""
    return comparison(a) == comparison(b)


def comparison(test) -> tuple:
    """How a test compares, and with what; a global by its number in its own plugin."""
    by_global = test.flags & USE_GLOBAL
    return operator(test), by_global, test.bits & 0xFFFFFF if by_global else test.bits
