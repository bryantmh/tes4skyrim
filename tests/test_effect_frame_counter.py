"""An effect script that counts its own update passes polls at the fastest cadence."""
import pytest

from script_convert.poll_interval import counts_effect_frames
from script_convert.tes4.parser import parse

COUNTS = 'begin ScriptEffectUpdate\nset n to ( n + 1 )\nif ( n > 10 )\nPlayer.Kill\nendif\nend'


@pytest.mark.parametrize('text, expected', [
    (COUNTS, True),
    (COUNTS.replace('ScriptEffectUpdate', 'GameMode'), False),
    ('begin ScriptEffectUpdate\nif ( n == 0 )\nset n to n + 1\nendif\nend', False),
    ('begin ScriptEffectUpdate\nset n to n + ScriptEffectElapsedSeconds\nend', False),
])
def test_only_an_unconditional_count_in_an_effect_update(text, expected):
    """GameMode counters, guarded adds and elapsed-time sums keep their cadence."""
    assert counts_effect_frames(parse('scn X\nshort n\n' + text).blocks) is expected
