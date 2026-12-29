"""Redguard's scenery that only sounds (water, wind, fires, gears, lava) as Skyrim's placed sounds, with no script.

Such an object's program is AmbientSound in an endless loop, or a cycle of Sound and Wait. The first is a looping sound
standing there; the second is baked with its waits into one looping recording, several where the waits are random.
See: docs/commentary/tes4_export_redguard.md#ambience
"""

import math
import operator
import random
from dataclasses import dataclass, field

import numpy as np

from .redguard_soup import AssignStmt, CallStmt, FnValue, JumpStmt, Local, Num
from .redguard_world import ref_lines

#: Wait's unit, in seconds.
WAIT_UNIT = 0.1
#: Recordings of a cycle with random waits, and how long each is, in seconds.
TAKES, TAKE_SECONDS = 8, 32.0
#: An assignment's operators here, by redguard_soup.AssignStmt's number; the first starts a formula.
OPERATORS = {1: operator.add, 3: operator.mul}


# ----------------------------------------------------------------------------
# Which scripts only sound
# ----------------------------------------------------------------------------

@dataclass
class Sounding:
    """What a program that only sounds plays: `loops` [(effect, volume offset, rate offset)] all the time, `volume` the
    one offset of its cycle's sounds, `cycles` whether it has any, `chance` whether its waits are random."""
    loops: list = field(default_factory=list)
    volume: int = 0
    cycles: bool = False
    chance: bool = False


def sounding(library, scene: str, actor: str):
    """The Sounding of a scene's script that does nothing else and that no other script names; None for any other."""
    programs = library.scripts(scene)[0]
    program = programs.get(actor)
    if program is None or not program.body or _named(programs, actor):
        return None
    *body, last = program.body
    if not (isinstance(last, JumpStmt) and last.kind == 'end' and last.to == 0):
        return None
    calls = [st for st in body if isinstance(st, CallStmt)]
    sets = [st for st in body if isinstance(st, AssignStmt) and isinstance(st.target, Local)]
    names = {library.function_id(n): n for n in ('AmbientSound', 'Sound', 'Wait', 'FlatAnimate')}
    if len(calls) + len(sets) != len(body) or any(st.target or st.function not in names for st in calls):
        return None
    plays = [(names[st.function], *(a.v if isinstance(a, Num) else None for a in st.args)) for st in calls
             if 'Sound' in names[st.function]]
    cycle = {play[2:] for play in plays if play[0] == 'Sound'}
    if not plays or any(None in play for play in plays) or len(cycle) > 1 or any(rate for _, rate in cycle):
        return None
    return Sounding([play[1:] for play in plays if play[0] == 'AmbientSound'], *([v for v, _ in cycle] or [0]),
                    bool(cycle), bool(sets))


def _named(programs: dict, actor: str) -> bool:
    """Whether another of the scene's scripts names this one's object."""
    names = {actor, programs[actor].label.upper()} - {''}
    return any(names & {s.upper() for s in p.strings} for other, p in programs.items() if other != actor)


# ----------------------------------------------------------------------------
# A cycle as one recording
# ----------------------------------------------------------------------------

class _Clock:
    """Runs a cycle's statements, noting when each sound starts."""

    def __init__(self, library, draw):
        """`draw(mask)`: QuickRnd."""
        self.sound, self.wait = library.function_id('Sound'), library.function_id('Wait')
        self.draw, self.values, self.plays, self.now = draw, {}, [], 0.0

    def step(self, st) -> None:
        """One statement."""
        if isinstance(st, AssignStmt):
            total, op = 0, next(iter(OPERATORS))
            for value, after in st.formula:
                total, op = OPERATORS[op](total, self.number(value)), after
            self.values[st.target] = total
        elif isinstance(st, CallStmt) and st.function == self.sound:
            self.plays.append((self.now, st.args[0].v))
        elif isinstance(st, CallStmt) and st.function == self.wait:
            self.now += self.number(st.args[0]) * WAIT_UNIT

    def number(self, value) -> int:
        """An operand's value now."""
        if isinstance(value, FnValue):
            return self.draw(value.args[0].v)
        return value.v if isinstance(value, Num) else self.values.get(value, 0)


def schedule(library, program, least: float, draw) -> tuple:
    """([(second, effect)], length) of whole runs of a cycle until `least` seconds; `draw(mask)` is QuickRnd."""
    clock = _Clock(library, draw)
    while clock.now <= least:
        for st in program.body:
            clock.step(st)
    return clock.plays, clock.now


def mixed(plays: list, seconds: float, rate: int, samples) -> bytes:
    """`plays` as 16-bit PCM that loops without a seam: what outlasts the end sounds on from the start.
    `samples(effect)` is an effect's 16-bit samples at `rate`."""
    out = np.zeros(max(1, round(seconds * rate)), np.int32)
    for at, effect in plays:
        pcm = samples(effect)
        np.add.at(out, (np.arange(len(pcm)) + round(at * rate)) % len(out), pcm)
    return np.clip(out, -32768, 32767).astype('<i2').tobytes()


# ----------------------------------------------------------------------------
# Placing them
# ----------------------------------------------------------------------------

class Ambience:
    """Places the sounds of a run's scenery."""

    def __init__(self, run, sounds):
        """`sounds`: the run's redguard_sounds.SoundWriter."""
        self.run, self.sounds, self.made, self.count = run, sounds, {}, 0

    def place(self, scene: str, site) -> None:
        """A sound at each object of the scene whose script only sounds."""
        library, taken = self.run.library, {}
        for index, obj in enumerate(library.scene(scene).objects):
            actor = obj.script.upper()
            what = sounding(library, scene, actor) if actor else None
            if what is None:
                continue
            made = [self.sounds.placed(*loop) for loop in what.loops]
            if what.cycles:
                takes = self._takes(scene, actor, what)
                made.append(takes[_least_near(obj.position, len(takes), taken.setdefault(actor, []))])
            drawn = self.run.derived.get(f'{scene}:mpob:{index}'.lower())
            for k, sound in enumerate(made):
                key = f'{scene}:mpob-{"sound" if k or drawn else "script"}:{index}' + (f':{k}' if k > 1 else '')
                self.run.out['REFR'].append((self.run.form_id(key), ref_lines(sound, site, obj.position)))
                self.count += 1

    def _takes(self, scene: str, actor: str, what: Sounding) -> list:
        """The SOUNs of a script's cycle: one, or TAKES of them when its waits are random."""
        if actor not in self.made:
            program, library = self.run.library.scripts(scene)[0][actor], self.run.library
            takes = []
            for take in range(TAKES if what.chance else 1):
                chance = random.Random(f'{actor}:{take}')
                plays, seconds = schedule(library, program, TAKE_SECONDS if what.chance else 0.0,
                                          lambda mask, r=chance: r.getrandbits(16) & mask)
                takes.append(self.sounds.recording(f'{actor}{take}', what.volume, plays, seconds))
            self.made[actor] = takes
        return self.made[actor]


def _least_near(position: tuple, takes: int, placed: list) -> int:
    """The take whose nearest other copy is farthest from `position`, so that no two near each other sound as one."""
    nearest = [min((math.dist(position, at) for take, at in placed if take == k), default=math.inf) for k in range(takes)]
    best = nearest.index(max(nearest))
    placed.append((best, position))
    return best
