"""OnPackageDone re-runs while its finished Travel / Escort stays the actor's package, as Oblivion's did."""
from script_convert.converter import ScriptConverter
from script_convert.cross_ref import CrossRefGraph

SOURCE = ('scn GromScript\nshort talk\nbegin {block} GromDone\nif talk == 7\nset talk to 8\nelse\nreturn\nendif\n'
          'end')


def _convert(ptype: int, once: bool = False, block: str = 'OnPackageDone') -> str:
    """Converted actor script whose `block` names a package of type `ptype`."""
    graph = CrossRefGraph()
    graph.record_type['0000B001'] = 'PACK'
    graph.formid_to_edid['0000B001'] = 'GromDone'
    graph.edid_to_formid['gromdone'] = '0000B001'
    graph.pack_type['0000B001'] = ptype
    if once:
        graph.once_per_day_packs.add('0000B001')
    return ScriptConverter(graph).convert_standalone('GromScript', SOURCE.format(block=block), 'Actor', 'GromScript')


def test_a_finished_travel_reruns_the_block_while_it_stays_picked():
    """A Travel's block becomes a function OnPackageEnd calls again until the actor leaves the package."""
    out = _convert(6)
    assert 'Function TES4_OnPackageDoneBody(Package akOldPackage)' in out
    assert 'If akOldPackage == GromDone' in out
    assert 'Self.GetCurrentPackage() == akOldPackage && !Self.IsDead()' in out
    assert out.count('TES4_OnPackageDoneBody(akOldPackage)') == 2


def test_only_one_repeat_loop_runs_per_package():
    """A second OnPackageEnd for the package already repeating runs the body once and starts no loop."""
    out = _convert(6)
    assert 'Package TES4_DoneLoop' in out
    assert 'If TES4_DoneLoop != akOldPackage && (akOldPackage == GromDone)' in out
    assert 'While TES4_DoneLoop == akOldPackage && Self.GetCurrentPackage() == akOldPackage' in out


def test_an_onpackageend_block_repeats_too():
    """TES4 `begin OnPackageEnd` is the same completion event (0x400) as OnPackageDone."""
    assert 'Self.GetCurrentPackage() == akOldPackage && !Self.IsDead()' in _convert(6, block='OnPackageEnd')


def test_a_once_per_day_travel_runs_its_block_once():
    """Once Per Day ends the package for the day in Oblivion, so nothing repeats."""
    out = _convert(6, once=True)
    assert 'TES4_OnPackageDoneBody' not in out
    assert 'Event OnPackageEnd(Package akOldPackage)' in out


def test_an_unconditional_block_runs_once():
    """A body that tests nothing did all its work on the first run; a repeat could only duplicate it."""
    graph = CrossRefGraph()
    graph.record_type['0000B001'] = 'PACK'
    graph.edid_to_formid['gromdone'] = '0000B001'
    graph.pack_type['0000B001'] = 6
    out = ScriptConverter(graph).convert_standalone(
        'GromScript', 'scn GromScript\nshort talk\nbegin OnPackageDone GromDone\nset talk to 8\nend', 'Actor',
        'GromScript')
    assert 'TES4_OnPackageDoneBody' not in out


def test_a_wander_runs_its_block_once():
    """A re-picked Wander does not complete again at once, so its block is not repeated."""
    assert 'TES4_OnPackageDoneBody' not in _convert(5)
