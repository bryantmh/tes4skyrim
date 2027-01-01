"""The script comparison: Papyrus bytecode is stepped as the game does, and a converted script's faults are found."""
import struct
from types import SimpleNamespace

import pytest

from tools.engine_compare.build import HOSTS
from tools.engine_compare.command_rules import source_effect
from tools.engine_compare.commands import ACTIVATOR, OWNER, Comparer, Converted, Situation
from tools.engine_compare.games import oblivion
from tools.engine_compare.papyrus import Function, Machine, Name, PexScript
from tools.engine_compare.scripts import PLAYER, Library, Script, blocks_of, filled_by

needs_host = pytest.mark.skipif(
    not all(path.exists() for path in HOSTS['oblivion_scripts'][3]), reason='the decomps are not in references/')

_BEGIN, _END, _SET, _IF, _ELSE, _ENDIF = 0x10, 0x11, 0x15, 0x16, 0x17, 0x19
_ON_ACTIVATE, _GAME_MODE = 2, 0


def _line(word: int, arguments: bytes = b'') -> bytes:
    """One compiled line."""
    return struct.pack('<HH', word, len(arguments)) + arguments


def _expression(text: bytes) -> bytes:
    """A compiled expression with its length."""
    return struct.pack('<H', len(text)) + text


def _set(variable: int, text: bytes) -> bytes:
    """`set <variable> to <text>` for a whole number."""
    return _line(_SET, b's' + struct.pack('<H', variable) + _expression(text))


def _block(number: int, *lines: bytes) -> bytes:
    """A block with its length, which takes in its end."""
    body = b''.join(lines) + _line(_END)
    return _line(_BEGIN, struct.pack('<HI', number, len(body))) + body


def _source(*lines: bytes, block: int = _ON_ACTIVATE) -> Script:
    """A source script of one block with the whole numbers a (1) and b (2)."""
    return Script(0x500, 'T', False, _line(0x1D) + _block(block, *lines), (), {1: ('a', True), 2: ('b', True)})


def _pex(code: list) -> PexScript:
    """A converted script whose OnActivate is `code`, with the same two variables."""
    event = Function('none', [('akactionref', 'objectreference')], [('::t', 'bool')], code, False)
    return PexScript('tes4_t', 'objectreference', {'::a': 0, '::b': 0},
                     {'a': (None, None, '::a'), 'b': (None, None, '::b')}, {'': {'onactivate': event}})


def _compare(source: Script, code: list, seeds: int = 6) -> list:
    """What each of a few situations shows for one pair of scripts."""
    library = Library.__new__(Library)
    library.scripts, library.types, library.owners = {source.fid: source}, {}, {}
    converted = Converted({'tes4_t': _pex(code)}.get, {}, {}, {}, {})
    comparer = Comparer(library, converted, oblivion().names)
    return [any(comparer.compare(source, _ON_ACTIVATE, seed)) for seed in range(seeds)]


#: `if a == 1 / set b to 1 / else / set b to 2 / endif` in the source.
_BRANCHES = (_line(_IF, struct.pack('<H', 1) + _expression(b' s\x01\x00 1 ==')), _set(2, b' 1'),
             _line(_ELSE, struct.pack('<H', 1)), _set(2, b' 2'), _line(_ENDIF))


def _branches(other: int) -> list:
    """The same converted, with `other` set in the else."""
    return [(15, [Name('::t'), Name('::a'), 1]), (22, [Name('::t'), 3]), (13, [Name('::b'), 1]), (20, [2]),
            (13, [Name('::b'), other])]


@needs_host
def test_a_faithful_script_shows_no_difference():
    """The same branches leave the same variables in every situation."""
    assert not any(_compare(_source(*_BRANCHES), _branches(2)))


@needs_host
def test_a_wrong_branch_is_found():
    """Another value in the else shows in the situations that reach it."""
    assert any(_compare(_source(*_BRANCHES), _branches(3)))


@needs_host
def test_a_block_limited_to_the_player_is_found():
    """Oblivion runs OnActivate for everyone: a converted test for the player misses the other activators."""
    guarded = [(15, [Name('::t'), Name('akactionref'), PLAYER]), (22, [Name('::t'), 2]), (13, [Name('::b'), 7])]
    found = _compare(_source(_set(2, b' 7')), guarded, 12)
    assert any(found) and not all(found)


def test_the_bytes_tell_the_blocks_and_the_variables_set():
    """A script's blocks by number, and only the variables it sets itself."""
    source = _source(_set(2, b' 1'), block=_GAME_MODE)
    assert blocks_of(source) == {_GAME_MODE} and filled_by(source) == {2}


def test_a_fact_is_answered_once_and_the_same_for_a_seed():
    """Asking again, or again from the same seed, gives the same answer."""
    first, second = Situation('x', [0, 1, 2]), Situation('x', [0, 1, 2])
    asked = [('getstage', 5, ()), ('getdead', 6, ()), ('getstage', 5, ())]
    answers = [first.answer(*fact) for fact in asked]
    assert answers[0] == answers[2] and answers == [second.answer(*fact) for fact in asked]


def test_a_reference_is_only_itself():
    """GetIsReference and IsActionRef are answered from who is really there."""
    situation = Situation('x', [0])
    situation.activator = ACTIVATOR
    assert situation.answer('getisreference', OWNER, (OWNER,)) == 1 and situation.answer('getisreference', OWNER, (PLAYER,)) == 0
    assert situation.answer('isactionref', OWNER, (ACTIVATOR,)) == 1


@pytest.mark.parametrize('name, details, effect', [
    ('playgroup', (3.0, 1.0), ('playgroup', 9, ('forward',))), ('additem', (5, 2.0, 1.0), ('additem', 9, (5, 2.0))),
    ('setalert', (1.0,), ('setalert', 9, (True,))), ('forceactorvalue', (33.0, 5.0), ('setactorvalue', 9, ('aggression', 5.0)))])
def test_a_source_command_is_named_as_its_effect(name, details, effect):
    """Numbers of animation groups and actor values become names; details nobody compares are dropped."""
    assert source_effect(name, 9, details) == effect


def _run(code: list, kinds: list, arguments: list):
    """What a function of no object returns."""
    machine = Machine({}.get, SimpleNamespace(is_a=lambda form, kind: False))
    script = PexScript('t', '', {}, {}, {})
    return machine.run(None, script, Function('', [('p', 'int')], kinds, code, False), arguments)


def test_whole_division_cuts_toward_zero():
    """-7 / 2 is -3 in Papyrus, and a division by zero is 0."""
    assert _run([(7, [Name('x'), Name('p'), 2]), (26, [Name('x')])], [('x', 'int')], [-7]) == -3
    assert _run([(7, [Name('x'), Name('p'), 0]), (26, [Name('x')])], [('x', 'int')], [5]) == 0


def test_a_cast_to_a_type_the_form_is_not_gives_none():
    """`x as Actor` on something that is no actor is None, as in the game."""
    assert _run([(14, [Name('x'), Name('p')]), (26, [Name('x')])], [('x', 'actor')], [77]) is None
