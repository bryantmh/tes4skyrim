"""Runs a source script and its converted one from the same state and compares what each did to the world.

The source script runs in the source engine's own script runner (`scripts`), the converted one is stepped (`papyrus`) against
a stand-in world that answers every read from the same facts. An effect is (name, form, details); their order is not compared.
See: docs/plans/converter_confidence.md#commands
"""
import random
import re
from collections import Counter, namedtuple

from script_convert.constants import papyrus_script_name, safe_property_name
from tools.engine_compare.command_rules import (
    ABOUT_FIRST, EFFECTS, FORMS, KNOWN, ONE_OF, QUIET, READ_PREFIXES, READS, SILENT, YES_NO, NotModeled, source_effect, value_name)
from tools.engine_compare.papyrus import Machine
from tools.engine_compare.scripts import FORM_TYPES, PLAYER, filled_by, run

#: The Papyrus event that carries each source block, by the block's number.
EVENTS = {0: 'onupdate', 2: 'onactivate', 17: 'oneffectstart', 18: 'oneffectfinish', 19: 'onupdate'}

#: The events that carry whom a magic effect is on and who cast it.
_OF_AN_EFFECT = ('oneffectstart', 'oneffectfinish')

#: The stand-ins for the object a script runs on, for who activates it and for the object it is linked to.
OWNER, ACTIVATOR, LINKED = 0x2000, 0x2001, 0x2002

#: The stand-in for the base object of the object a script runs on.
BASE = 0x2003

#: The variable in which a converted script keeps who used its object last.
LAST_ACTIVATOR = 'tes4_lastactivator'

#: How the variables begin in which a converted script keeps the stage a quest had on its last pass.
LAST_STAGE = 'tes4_laststage_'

#: Seconds since the last pass, as a converted script's first pass takes them to be.
PASS_SECONDS = 0.1

#: The most two numbers may differ and still be the same: a timer may take or skip the pass that sets it.
CLOSE = PASS_SECONDS + 0.02

#: What one comparison found: effects only the source had, only ours had, and {variable: (source's, ours)} left different.
Result = namedtuple('Result', 'lost added variables')

#: Reads with few answers, from 0: how many.
_LEVELS = {'getdetectionlevel': 4, 'getdayofweek': 7}

#: The record types behind each Papyrus type that not every form has.
_KINDS = {'actor': ('ACHR', 'ACRE'), 'objectreference': ('REFR', 'ACHR', 'ACRE'), 'quest': ('QUST',), 'door': ('DOOR',)}


def value_of(word: str):
    """One argument as the source runner writes it: a form number, a number or a text."""
    if word.startswith('#'):
        return int(word[1:], 16)
    try:
        return float(word)
    except ValueError:
        return word.strip('"\'').lower()


def source_call(line: list, names: dict) -> tuple:
    """(name, the form it is about, details) of one call line."""
    name, form, details = names[int(line[1], 16)].lower(), int(line[2], 16), tuple(map(value_of, line[3:]))
    if name in ABOUT_FIRST and details:
        form, details = details[0], details[1:]
    if name in ('getactorvalue', 'getbaseactorvalue'):
        details = (value_name(details[0]),)
    return name, form, details


def is_read(name: str) -> bool:
    """Whether a source command only tells something."""
    return name.startswith(READ_PREFIXES)


class Situation:
    """One state of the world: an answer for each fact, decided as it is asked for."""

    def __init__(self, seed: str, numbers: list, likely=None):
        """`numbers` are the values worth trying, `likely` those one variable or command is compared with."""
        self.choose, self.numbers, self.likely = random.Random(seed), numbers, likely or {}
        self.activator = self.choose.choice((PLAYER, ACTIVATOR))
        self.facts = {('getsecondspassed', form, ()): PASS_SECONDS for form in (OWNER, 0)}

    def answer(self, name: str, form: int, details: tuple):
        """The value of a fact."""
        key = name, form, details
        if key not in self.facts:
            self.facts[key] = self._pick(name, form, details)
        return self.facts[key]

    def _pick(self, name: str, form: int, details: tuple):
        """A value for a new fact."""
        if name in FORMS:
            return {'getself': form or OWNER, 'getactionref': self.activator, 'getparentref': LINKED}.get(name, 0)
        if name in KNOWN:
            return KNOWN[name]
        if name in _LEVELS:
            return float(self.choose.randrange(_LEVELS[name]))
        if name == 'isactionref':
            return float(details == (self.activator,))
        if name == 'getisreference':
            return float(details == (form,))
        if name in ONE_OF and any(value for (read, about, _), value in self.facts.items() if (read, about) == (name, form)):
            return 0.0
        return float(self.choose.random() < 0.5) if name in YES_NO or name.startswith('is') else self.number(self.likely.get(name))

    def number(self, likely=None) -> float:
        """One of the values worth trying, mostly one of `likely`."""
        return float(self.choose.choice(likely if likely and self.choose.random() < 0.8 else self.numbers))


class World:
    """The game as one converted run sees it: the situation's facts, other scripts' variables, and the effects so far."""

    def __init__(self, plugin, facts: dict, owner: str, base=''):
        """Take the plugin, what the source read, and the types of the script's owner and its base."""
        self.plugin, self.facts, self.variables, self.effects, self.clock = plugin, facts, {}, Counter(), 1000.0
        self.caster = ACTIVATOR
        self.stand_ins = {PLAYER: 'ACHR', ACTIVATOR: 'ACHR', LINKED: 'ACHR', OWNER: owner, BASE: base}

    def fact(self, name: str, form=0, *details):
        """What the source read by this name, whichever object it asked; if it never asked, 0, but a quest runs."""
        for about in (form, 0):
            if (name, about, details) in self.facts:
                return self.facts[name, about, details]
        return float(name == 'getquestrunning')

    def anywhere(self, name: str, *details) -> float:
        """A fact that is about no object, whichever one the source asked."""
        return next((value for (read, _, about), value in self.facts.items() if (read, about) == (name, details)), 0.0)

    def tick(self) -> float:
        """The clock, which moves as it is read."""
        self.clock += 0.01
        return self.clock

    def the_one(self, name: str, form):
        """The one form that a yes-or-no read about `form` was answered yes for, None when there is none."""
        return next((details[0] for (read, about, details), value in self.facts.items()
                     if read == name and about in (form, 0) and value), None)

    def cell(self, form):
        """The cell a form is in, the same one for all forms read as being in the same cell."""
        together, pairs = {form}, [{about, details[0]} for (read, about, details), value in self.facts.items()
                                   if read == 'getinsamecell' and value]
        for _ in pairs:
            together = together.union(*(pair for pair in pairs if pair & together))
        named = (self.the_one('getincell', one) for one in together)
        return next(filter(None, named), None) or ('cell', min(together, key=str))

    def base(self, form):
        """The base object of a form: the one the source read it to be, else a stand-in."""
        return self.the_one('getisid', form) or (BASE if form == OWNER else ('base', form))

    def takes(self, script: str, name: str) -> bool:
        """Whether a global helper is taken at its word instead of being stepped."""
        return any(f'{script}.{name}' in rules for rules in (SILENT, READS, EFFECTS))

    def call(self, form, script: str, name: str, arguments: list):
        """Answer a game function: a read, an effect, or nothing at all."""
        key = name if form is not None else f'{script}.{name}'
        if name.startswith('tes4add_'):
            held = name.removeprefix('tes4add_')
            self.property(form, held, (self.variables.get((form, held), 0) + arguments[0],))
        elif key in EFFECTS:
            self.effects[EFFECTS[key](self, form, *arguments)] += 1
        elif key in READS:
            return READS[key](self, form, *arguments)
        elif key not in SILENT:
            raise NotModeled(key)
        return SILENT.get(key)

    def property(self, form, name: str, value: tuple):
        """Read or write a variable of another object's script."""
        if value:
            self.variables[form, name] = value[0]
        return self.variables.get((form, name), 0)

    def is_a(self, form, kind: str) -> bool:
        """Whether a form can be used as a Papyrus type."""
        if kind in _KINDS:
            return (self.stand_ins.get(form) or self.plugin.types.get(form)) in _KINDS[kind]
        return kind == self.plugin.scripts.get(form, kind) if kind.startswith('tes4_') else True


class Converted:
    """The converted scripts of a plugin, run one block at a time."""

    def __init__(self, load, forms: dict, types: dict, scripts: dict, bases: dict):
        """`load` gives a script by name; then forms by EditorID, types and scripts by form, base types by script."""
        self.load, self.types, self.scripts, self.bases = load, types, scripts, bases
        self.forms = {safe_property_name(edid).lower(): form for edid, form in forms.items()} | {'player': PLAYER}

    def has(self, edid: str, event: str) -> bool:
        """Whether a source script's converted one answers an event."""
        script = self.load(papyrus_script_name(edid).lower())
        return script is not None and event in script.functions.get('', {})

    def is_on_an_actor(self, edid: str) -> bool:
        """Whether a source script runs on a person or a creature."""
        name = papyrus_script_name(edid).lower()
        return self.bases.get(name) in ('NPC_', 'CREA') or self.load(name).parent in ('actor', 'activemagiceffect')

    def variable(self, edid: str, name: str) -> str:
        """The converted name of a source script's variable: `next` and its like are words of Papyrus."""
        renamed = 'my' + name.lower()
        return renamed if renamed in self.load(papyrus_script_name(edid).lower()).properties else name.lower()

    def run(self, edid: str, event: str, known: dict, situation: Situation) -> tuple:
        """(the world after one event, the script's variables by name) starting from `known` {variable: value}."""
        name = papyrus_script_name(edid).lower()
        script = self.load(name)
        world = World(self, situation.facts, 'QUST' if script.parent == 'quest' else 'ACHR', self.bases.get(name, ''))
        empty = {key: self.forms.get(key, ('unknown', key)) for key, (_, _, held) in script.properties.items()
                 if held and script.variables.get(held) is None}
        machine = Machine(self.load, world)
        instance = machine.attach(OWNER, name, empty | known)
        if LAST_ACTIVATOR in instance.variables:
            instance.variables[LAST_ACTIVATOR] = situation.activator
        for held in instance.variables:
            if held.startswith(LAST_STAGE):
                instance.variables[held] = int(world.fact('getstage', self.forms.get(held.removeprefix(LAST_STAGE), 0)))
        function = script.functions[''][event]
        given = [OWNER, ACTIVATOR] if event in _OF_AN_EFFECT else [situation.activator] * len(function.params)
        machine.run(instance, script, function, given)
        return world, {key: instance.variables[held] for key, (_, _, held) in script.properties.items() if held}


def numbers_in(script) -> list:
    """Values worth trying: small ones, and every number in the script with its neighbors."""
    found = {int(text) for text in re.findall(rb' (\d{1,6})(?![\d.])', script.data)}
    return sorted({0, 1, 2} | {near for n in found for near in (n - 1, n, n + 1) if near >= 0})


#: A number compared with what stands before it in a compiled expression.
_COMPARED = re.compile(rb' (-?\d{1,6})(?:\.\d+)? (?:==|!=|>=|<=|>|<)')


def compared_with(script, names: dict) -> dict:
    """{variable number or command name: the numbers the script compares it with, and their neighbors}."""
    found = {}
    for read in re.finditer(rb'([sflX])(..)', script.data, re.S):
        number, at = int.from_bytes(read[2], 'little'), read.end()
        if read[1] == b'X':
            number, at = names.get(number, '').lower(), at + 2 + int.from_bytes(script.data[at:at + 2], 'little')
        if compared := _COMPARED.match(script.data, at):
            found.setdefault(number, set()).update(int(compared[1]) + step for step in (-1, 0, 1))
    return {read: sorted(numbers) for read, numbers in found.items()}


def plainly(effects: Counter) -> Counter:
    """Effects as they are compared: numbers rounded, and a line said twice (once for its length) said once.

    The spells of the converter itself are left out.
    """
    out = Counter()
    for (name, form, details), count in effects.items():
        if name == 'cast' and isinstance(details[0], tuple):
            continue
        digits = 1 if name == 'setscale' else 3
        details = tuple(round(value, digits) if isinstance(value, float) else value for value in details)
        out[name, form, details] = 1 if name == 'say' else out[name, form, details] + count
    return out


class Comparer:
    """Compares a plugin's scripts one at a time."""

    def __init__(self, library, converted: Converted, names: dict):
        """Take the source scripts, the converted ones and the source commands' names by number."""
        self.library, self.converted, self.names = library, converted, names

    def _source(self, script, block: int, situation: Situation, known: dict, linked: int) -> tuple:
        """(effects, variables left) of the source script, run again until it asks for no new fact."""
        setup, facts = self.library.setup(script, OWNER, known, linked), {}
        people = (ACTIVATOR, LINKED, OWNER) if self.converted.is_on_an_actor(script.edid) else (ACTIVATOR, LINKED)
        setup += [f'TYPE {form:x} {FORM_TYPES["ACHR"]:x}' for form in people]
        start = f'RUN {block:x} {OWNER:x} {0 if script.quest else OWNER:x}'
        while True:
            trace, = run('oblivion_scripts', [[*setup, *facts.values(), start]])
            calls = {' '.join(line[1:]): source_call(line, self.names) for line in trace.lines if line[0] in ('CALL', 'UNPARSED')}
            new = {text: call for text, call in calls.items() if is_read(call[0]) and text not in facts}
            if not new:
                break
            for text, call in new.items():
                value = situation.answer(*call)
                facts[text] = f'FACTFORM {value:x} {text}' if call[0] in FORMS else f'FACT {value:.17g} {text}'
        made = [source_call(line, self.names) for line in trace.lines if line[0] in ('CALL', 'UNPARSED')]
        converted = self.converted.load(papyrus_script_name(script.edid).lower())
        by = situation.activator if block == 2 or LAST_ACTIVATOR in converted.variables else None
        effects = Counter(source_effect(name, form, details or (by,) if name == 'activate' else details)
                          for name, form, details in made if not is_read(name) and name not in QUIET)
        return effects, {int(line[2], 16): float(line[3]) for line in trace.lines if line[0] == 'LOCAL' and int(line[1], 16) == OWNER}

    def compare(self, script, block: int, seed: int) -> Result:
        """Run one block both ways from one situation; the first has every variable at 0, as in a new game."""
        situation = Situation(f'{script.edid} {block} {seed}', numbers_in(script), compared_with(script, self.names))
        references = {variable for _, variable in script.refs}
        names = {i: self.converted.variable(script.edid, name) for i, (name, _) in script.names.items()}
        plain = {i: (names[i], whole) for i, (_, whole) in script.names.items() if i not in references}
        known, linked = {i: situation.number(situation.likely.get(i)) if seed else 0.0 for i in plain}, LINKED
        effects, left = self._source(script, block, situation, {(OWNER, i): value for i, value in known.items()}, linked)
        ours = {names[i]: linked if i in filled_by(script) else None for i in references & names.keys()}
        ours |= {name: (int if whole else float)(known[i]) for i, (name, whole) in plain.items()}
        world, after = self.converted.run(script.edid, EVENTS[block], ours, situation)
        wrong = {name: (left[i], after[name]) for i, (name, _) in plain.items()
                 if name in after and abs(left[i] - float(after[name] or 0)) > CLOSE}
        effects, made = plainly(effects), plainly(world.effects)
        return Result(effects - made, made - effects, wrong)
