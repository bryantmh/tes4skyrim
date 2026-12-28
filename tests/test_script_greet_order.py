"""A conversation a block starts opens at the stage the block sets behind it.

See: docs/commentary/script_convert.md#a-greeting-follows-its-stage
"""
from script_convert.release_order import greet_after_stage

GREET = '  TES4Polyfill.ForceGreet(TES4ForceGreets, 0, 8, Self)'
STAGE = '  TES4Polyfill.SetStage(MQ34, 243)'


def test_the_greeting_moves_behind_the_stage():
    """Behind the stage of the same straight run, past what stands between; the rest keeps its order."""
    assert greet_after_stage(['  If a', GREET, '  n = 1', STAGE, '  n = 2', '  EndIf']) == [
        '  If a', '  n = 1', STAGE, GREET, '  n = 2', '  EndIf']


def test_a_stage_of_another_branch_moves_nothing():
    """No stage in the run, or one behind an EndIf: the greeting stays."""
    lines = ['  If a', GREET, '  n = 1', '  EndIf', STAGE]
    assert greet_after_stage(lines) == lines
