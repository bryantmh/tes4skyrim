"""The source games: each one's condition functions by number, its host program, and how it writes a condition.

See: docs/plans/converter_confidence.md#decomps
"""
import re
import struct
from collections import namedtuple
from pathlib import Path

from tools.dialog.dialog_emulator import ENGINE_FUNCTIONS
from tools.engine_compare.build import ROOT

#: `unpack` reads one raw condition; `joined`: a quest's OR runs on into its line; `named`: types the kept records name.
Game = namedtuple('Game', 'host names signatures unpack joined named')

#: Whether a function needs a subject, and for each of its two parameters whether an empty one means the other party.
Signature = namedtuple('Signature', 'needs count refs')

#: Parameter types the engines read as a reference (each engine's own GetParamIsReference).
_REFERENCE_TYPES = {4, 6, 24, 26}

#: The same types as xEdit names them.
_REFERENCE_NAMES = {'ptReference', 'ptActor'}

#: Oblivion's own function table, in the decomp its host is compiled from.
_OBLIVION_TABLE = ROOT / 'references' / 'tes4decomp' / 'src' / 'TESShared' / 'TESScriptFunctions.cpp'

#: New Vegas's condition functions, as xEdit lists them.
_FALLOUT_TABLE = ROOT / 'references' / 'xEdit' / 'Core' / 'wbDefinitionsFNV.pas'

#: One function of xEdit's list.
_FALLOUT_ROW = re.compile(r"\(Index: *(\d+); Name: '(\w+)'(?:; ParamType1: *(\w+))?(?:; ParamType2: *(\w+))?")

#: Skyrim's signatures by function number; Oblivion's functions of the same number take the same parameters.
SKYRIM = {index: Signature(bool(info['takes_reference']), len(info['params'][:2]),
                           tuple(p['type'] in _REFERENCE_TYPES for p in info['params'][:2]))
          for index, info in ENGINE_FUNCTIONS.items()}


def _oblivion_condition(raw: bytes) -> tuple:
    """(flags, comparison bits, function, two parameters, run on, reference) of an Oblivion CTDA."""
    flags, bits, func, p0, p1 = struct.unpack_from('<B3xIHxxII', raw)
    return flags, bits, func, p0, p1, flags >> 1 & 1, 0


def _fallout_condition(raw: bytes) -> tuple:
    """The same of a Fallout CTDA, whose old run-on flags the engine turns into the run-on field as it loads."""
    flags, bits, func, p0, p1, run_on, ref = struct.unpack_from('<B3xIHxxIIII', raw.ljust(28, bytes(1)))
    run_on = 2 if flags & 8 else 1 if flags & 2 else run_on
    return flags & 0xE5, bits, func, p0, p1, run_on, ref


def oblivion() -> Game:
    """Oblivion."""
    rows = re.findall(r'^ *[{] "(\w+)", "\w*", FUNCTION_', _OBLIVION_TABLE.read_text('utf-8'), re.M)[:370]
    return Game('oblivion', dict(enumerate(rows)), SKYRIM, _oblivion_condition, True, ())


def fallout() -> Game:
    """Fallout 3 and New Vegas, on New Vegas's engine."""
    names, signatures = {}, {}
    for index, name, *kinds in _FALLOUT_ROW.findall(_FALLOUT_TABLE.read_text('utf-8', 'replace')):
        kinds = [kind for kind in kinds if kind]
        names[int(index)] = name
        signatures[int(index)] = Signature(False, len(kinds), tuple(kind in _REFERENCE_NAMES for kind in kinds))
    return Game('fallout', names, signatures, _fallout_condition, False, ('REPU', 'NOTE', 'RACE'))


def game_of(export: Path) -> Game:
    """The game a plugin's export comes from: only Fallout has voice type records."""
    return fallout() if (export / 'VTYP.txt').exists() else oblivion()
