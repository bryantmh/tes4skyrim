"""A yes/no function against 0 or 1, under every comparison.

See: docs/commentary/script_convert.md#a-bool-against-zero-or-one
"""
import pytest

from script_convert.converter import ScriptConverter
from script_convert.cross_ref import CrossRefGraph

DEAD, ALIVE = 'If IsDead()', 'If !(IsDead())'


@pytest.mark.parametrize('test, expected', [
    ('== 1', DEAD), ('!= 0', DEAD), ('> 0', DEAD), ('>= 1', DEAD),
    ('== 0', ALIVE), ('!= 1', ALIVE), ('< 1', ALIVE), ('<= 0', ALIVE),
    ('>= 0', 'If True'), ('<= 1', 'If True'), ('> 1', 'If False'), ('< 0', 'If False')])
def test_a_bool_reads_as_the_number_it_was(test, expected):
    """`GetDead <op> <0 or 1>` means what it says of the numbers 0 and 1."""
    source = 'scn T\nshort n\nbegin GameMode\nif GetDead %s\nset n to 1\nendif\nend\n' % test
    out = ScriptConverter(CrossRefGraph()).convert_standalone('T', source, 'Actor')
    assert expected in [line.strip() for line in out.split('\n')]
