"""What Skyrim's condition functions read in a situation set up for the source game.

Who the speaker is comes from the converted records; state comes from the source's facts through the rewrites named here.
A test nothing here can answer is one only the converted line makes.
See: docs/plans/converter_confidence.md#rewrites
"""
from tools.engine_compare.conditions import (
    about_player, engine_key, groups, holds, skyrim_name, solve, value_of)
from tools.engine_compare.kept import KEPT_RANKS, kept_in
from tools.engine_compare.people import CHANNELS, Person
from tools.engine_compare.situations import Situation, comparison, everyone_passing, same_test

#: The index byte of the converted plugin's records.
OWN = 1 << 24

#: FormIDs below this belong to the engine and are the same in both games, gold for one.
_SHARED_IDS = 0x800

#: One name for a fact the two games ask for under different ones.
_SAME = {'getquestvariable': 'variable', 'getvmquestvariable': 'variable', 'getscriptvariable': 'variable',
         'getvmscriptvariable': 'variable', 'isridinghorse': 'isridingmount', 'isplayerinjail': 'getdaysinjail',
         'playerinregion': 'isplayerinregion',
         'getpcfame': 'fame', 'getpcinfamy': 'infamy', 'getpcisrace': 'player race'}

#: A converter-owned form, by EditorID, that keeps a source fact Skyrim has no function for.
_KEPT_IN = {'TES4DispositionFaction': 'getdisposition', 'TES4TalkedToPC': 'gettalkedtopc', 'TES4Fame': 'fame',
            'TES4Infamy': 'infamy', 'TES4FX_vamp': 'getvampire', 'TES4ChargenBirthsignChoice': 'getisplayerbirthsign',
            'TES4ChargenClassChoice': 'getpcisclass', 'TES4EvilFaction': 'isactorevil',
            'TES4CrimeFactions_Oblivion': 'getplayerinseworld'}
_KEPT_IN |= {f'TES4Player{name}': 'getactorvalue' for name in
             ('Strength', 'Intelligence', 'Willpower', 'Agility', 'Speed', 'Endurance', 'Personality', 'Luck')}

#: Facts the converter keeps as a chosen number where the source asks yes or no.
_NUMBERED = {'getisplayerbirthsign', 'getpcisclass'}

#: The factions of people who sell, repair or train: a service line is only asked of them.
_SERVICES = {'TES4MerchantFaction', 'TES4JobRepairFaction', 'TES4JobTrainerFaction'}

#: The converter's gates that stand open when the source reaches the line, and the one that is shut unless a script asks.
_GATES = {'TES4RepairOffered': 1, 'TES4TrainingOffered': 1, 'TES4ScriptedGreeting': 0}

#: The global that marks a line said once.
_SAID = 'TES4SaidOnce'

#: Functions whose answer depends on which converter-owned form they name.
_FORM_READERS = {'getglobalvalue', 'isinlist', 'getinfaction', 'getfactionrank', 'hasmagiceffectkeyword'}

#: Functions that ask where the speaker is.
_PLACES = {'GetInCell', 'LocationHasKeyword'}

#: What each function about the speaker reads: (the converted person, the form named, the converted plugin).
_IDENTITY = {'GetIsID': lambda me, form, _: me.fid == form, 'GetIsRace': lambda me, form, _: me.race == form,
             'GetIsClass': lambda me, form, _: me.job == form, 'GetIsSex': lambda me, form, _: me.female == form,
             'IsInList': lambda me, form, ours: me.fid in ours.voices.get(form, ()),
             'GetIsVoiceType': lambda me, form, ours: me.voice == form or me.voice in ours.voices.get(form, ()),
             'GetInFaction': lambda me, form, _: me.factions.get(form, -1) >= 0,
             'GetFactionRank': lambda me, form, _: me.factions.get(form, -1)}

#: Fallout's question whether an activator, an intercom for one, speaks as the actor.
_THROUGH = 'IsActorTalkingThroughActivator'

#: Oblivion's actor values Fame and Infamy.
_STANDING = {38: 'fame', 39: 'infamy'}

#: Fallout's limb conditions by actor value, Perception to Brain, and Skyrim's of the same names.
_LIMBS = {25 + limb: 46 + limb for limb in range(7)}

#: The variable the converter names when it cannot find the source's; it is always 0.
_NO_VARIABLE = '::tes4nosuchvariable_var'

#: The source games' GameDaysPassed, and the converter's global that counts it.
_DAYS_PASSED, _DAYS_KEPT = 0x39, 'TES4GameDaysPassed'

#: The global that opens a topic the player has learned of, before the topic's EditorID.
_UNLOCK = 'TES4Unlock_'


class Translation:
    """Answers converted tests from source situations."""

    def __init__(self, source, converted):
        """Take both plugins."""
        self.source, self.ours = source, converted
        self._passing, self._leads, self._kept = {}, {}, {}
        self._forms = {fid: edid for edid, fid in source.names.items()}

    def source_name(self, test) -> str:
        """The shared name of the fact a source test asks for."""
        name = self.source.game.names.get(test.func, '').lower()
        if name == 'getactorvalue' and test.run_on:
            return _STANDING.get(test.p0, name) if self.source.game.joined else name
        return 'player race' if name == 'getisrace' and test.run_on else _SAME.get(name, name)

    def our_name(self, test) -> str:
        """The shared name of the fact a converted test asks for."""
        name = skyrim_name(test.func).lower()
        if name in _FORM_READERS:
            return _KEPT_IN.get(self.ours.edids.get(test.p0, ''), name)
        return 'player race' if name == 'getisrace' and test.run_on else _SAME.get(name, name)

    def audience(self, tests: list) -> frozenset:
        """The source people the converted identity groups let speak, wherever they are."""
        out = frozenset(self.source.people)
        for group in groups(tests):
            sets = [self._speakers(test) for test in group]
            if None not in sets:
                out &= frozenset().union(*sets)
        return out

    def _speakers(self, test) -> 'frozenset | None':
        """The people one converted test holds for, or None when it asks about anything but the speaker."""
        if test not in self._passing:
            people, name = self.source.people, skyrim_name(test.func)

            def read(fid: int) -> 'float | None':
                """What the test reads for one person."""
                return self.identity(test, Situation(None, people[fid], None, {}, -1))
            settled = name not in _PLACES and read(next(iter(people))) is not None
            self._passing[test] = everyone_passing(test, test.p0 - OWN, people, name == 'GetIsID', read) if settled else None
        return self._passing[test]

    def identity(self, test, case) -> 'float | None':
        """What a test about the speaker or the place reads, from the converted records; None for state."""
        me = self.ours.people.get(case.speaker.fid + OWN)
        listed = self._through(case) and skyrim_name(test.func) == 'IsInList'
        if me is not None and not listed and (case.proxy or self._through(case)):
            me = Person(0, 0, 0, 0, {}, me.voice, ())
        edid = self.ours.edids.get(test.p0, '')
        if test.run_on or me is None or edid in _KEPT_IN or edid in _SERVICES or edid.startswith(KEPT_RANKS):
            return None
        read = _IDENTITY.get(skyrim_name(test.func))
        if read is not None:
            return float(read(me, test.p0, self.ours))
        if skyrim_name(test.func) == 'GetIsPlayableRace':
            return float(case.speaker.race in self.source.playable)
        if skyrim_name(test.func) not in _PLACES:
            return None
        here = self.ours.cells.get(case.cell.fid + OWN) if case.cell else None
        return float(bool(here) and (here.fid == test.p0 or test.p0 in here.keywords))

    def _through(self, case) -> bool:
        """Whether the situation has an activator speak as the actor; the actor's list holds it then."""
        return case.line is not None and any(
            case.facts[engine_key(t)] for t in case.line.tests if self.source.game.names.get(t.func) == _THROUGH)

    def moment(self, test, case, talking: 'int | None') -> 'float | None':
        """What a test reads because of when the source game says the line at all; None when that settles nothing."""
        edid = self.ours.edids.get(test.p0, '')
        topic = self.source.topics.get(case.line.topic, {}).get('EditorID', '')
        settled = {'IsInDialogueWithPlayer': talking, 'GetNoRumors': 0, 'GetOffersServicesNow': 1,
                   'GetInFaction': 1 if edid in _SERVICES else None,
                   'GetQuestRunning': 1 if test.p0 == case.line.quest + OWN else None,
                   'GetGlobalValue': _GATES.get(edid, 1 if edid.lower() == (_UNLOCK + topic).lower() else None),
                   'GetRandomPercent': 50 if value_of(test) == 0 else None}.get(skyrim_name(test.func))
        if test.name == _NO_VARIABLE or edid.startswith(_SAID) and case.line.once:
            settled = 0
        return None if settled is None else float(settled)

    def _led(self, test, case) -> bool:
        """Whether a line that offers or reveals this one's topic already made the same test."""
        topic = case.line.topic
        if topic not in self._leads:
            self._leads[topic] = {(self.source_name(t), *comparison(t)) for t in self.source.led_from.get(topic, ())}
        return (self.our_name(test), *comparison(self._own_clock(test))) in self._leads[topic]

    def _own_clock(self, test):
        """The test, comparing with the source's days passed where ours compares with the converter's copy of it."""
        return test._replace(bits=_DAYS_PASSED) if self.ours.edids.get(test.bits) == _DAYS_KEPT else test

    def state(self, test, case) -> 'float | None':
        """What a test reads from the state the source conditions asked for; None when they never asked."""
        kept = self._from_kept(test, case)
        if kept is not None:
            return kept
        name = self.our_name(test)
        asked = [t for t in case.line.tests if self.source_name(t) == name and _same_reference(t, test)]
        if name == 'gettalkedtopc' and not case.speaker.race and case.speaker.fid not in self.source.creatures:
            return 0.0
        if name == 'getdaysinjail' and asked:
            return case.facts[engine_key(asked[0])]
        if name == 'getrandompercent' and asked:
            return case.facts[engine_key(asked[0])]
        if name in _NUMBERED and asked:
            return value_of(test) if case.facts[engine_key(asked[0])] else value_of(test) + 1
        exact = [t for t in asked if self._same_subject(t, test)]
        near = [t for t in asked if same_test(t, test)] if name != 'variable' else []
        twins = sorted(exact or near, key=lambda t: about_player(t) != about_player(test))
        return next((case.facts[engine_key(twin)] for twin in twins), None)

    def _from_kept(self, test, case) -> 'float | None':
        """The source fact a converter-owned record keeps, on that record's scale, or None."""
        edid = self.ours.edids.get(test.p0, '').lower()
        if not edid.startswith('tes4') or self.source.game.joined:
            return None
        for theirs in case.line.tests:
            if theirs not in self._kept:
                name = self.source.game.names.get(theirs.func, '')
                self._kept[theirs] = kept_in(name, theirs, self._forms.get(theirs.p0, ''))
            keeper, scale, offset = self._kept[theirs]
            if keeper == edid:
                return case.facts[engine_key(theirs)] * scale + offset
        return None

    def _same_subject(self, theirs, ours) -> bool:
        """Whether a source test and a converted one name the same thing."""
        if self.our_name(ours) == 'getactorvalue' and theirs.p0 in _LIMBS and not self.source.game.joined:
            return ours.p0 == _LIMBS[theirs.p0]
        if ours.p0 != theirs.p0 + (OWN if theirs.p0 >= _SHARED_IDS else 0):
            return False
        if self.our_name(ours) != 'variable':
            return bool(theirs.p0) and theirs.p1 == ours.p1
        name = self.source.variables.get((theirs.p0, theirs.p1), '')
        return ours.name in (f'::{name}_var', f'::my{name}_var', f'::d{name}_var')

    def _read(self, test, case, talking) -> 'float | None':
        """A test's value from the first of identity, state and moment that settles it."""
        value = self.identity(test, case)
        if value == 0 and skyrim_name(test.func) in _PLACES and self._led(test, case) and not any(
                self.source_name(t) == 'getincell' for t in case.line.tests):
            value = 1.0
        value = self.state(test, case) if value is None else value
        return self.moment(test, case, talking) if value is None else value

    def facts(self, tests: list, case, talking: 'int | None') -> tuple:
        """(every fact Skyrim will ask for, the tests only ours makes, the first group that cannot pass)."""
        known, extra, wanted, blocked = {}, [], [], []
        for group in groups(tests):
            reads = [(test, self._read(test, case, talking)) for test in group]
            known.update((engine_key(test), value) for test, value in reads if value is not None)
            unknown = [test for test, value in reads if value is None]
            if not any(value is not None and holds(test, value) for test, value in reads):
                wanted += unknown[:1]
                extra += [] if any(self._led(test, case) for test in unknown) else unknown
                blocked = blocked or ([] if unknown else group)
            for test in unknown:
                known.setdefault(engine_key(test), value_of(test))
        together = solve([(test, True) for test in wanted]) or {}
        for test in wanted:
            known[engine_key(test)] = together.get(engine_key(test), solve([(test, True)])[engine_key(test)])
        return known, extra, blocked


def _same_reference(theirs, ours) -> bool:
    """Whether a test of a named person other than the player stayed on that person."""
    return ours.run_on != 2 or about_player(ours) or theirs.run_on == 2 and theirs.ref + OWN == ours.ref


def channel(source, line) -> 'int | None':
    """Whether the source game says a line inside a conversation with the player (1), outside one (0), or either."""
    return CHANNELS.get(source.topics.get(line.topic, {}).get('EditorID', ''))
