"""A shared line's topic gets a FormID after its source topic's (docs/commentary/tes5_import_dialogue.md)."""
import pytest

from tes5_import.base.writer import PluginWriter
from tes5_import.dialogue.groups import _source_floor


def _writer():
    """A masterless plugin's writer."""
    return PluginWriter(['Skyrim.esm'])


def test_an_id_asked_for_after_another_comes_after_it():
    """Every key is placed above the bound, and one already above it keeps its plain id."""
    plain = [_writer().derive_formid('DIAL', key) for key in range(200)]
    bound = sorted(plain)[100]
    bounded = [_writer().derive_formid('DIAL', key, bound) for key in range(200)]
    assert min(bounded) > bound
    assert all(new == old for new, old in zip(bounded, plain) if old > bound)


@pytest.mark.parametrize('flags, after', [('1', False), ('0', True)])
def test_only_a_quest_that_starts_late_bounds_its_copies(flags, after):
    """A quest that starts with the game links its shared lines in any order."""
    by_type = {'QUST': [{'FormID': '01000900', 'DATA.Flags': flags}], 'DIAL': [{'FormID': '01000901', 'EditorID': 'T'}]}
    line = {'QSTI.Quest': '01000900', 'ParentDIAL': '01000901'}
    assert bool(_source_floor(by_type, _writer())(line)) is after
