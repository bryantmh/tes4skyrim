"""Which TES4 bases become Skyrim navmesh obstacles (record flag bit 25)."""
from tes5_import.base import obstacles

GATE = 'scn RuinsGATEclosedSCRIPT\\r\\nbegin onActivate\\r\\n\\tplaygroup forward 0\\r\\n\\tenableLinkedPathPoints\\r\\nend'
BOULDER = 'scn Boulder\\r\\nbegin GameMode\\r\\n\\tdisable\\r\\nend'
NAMED = 'scn Lever\\r\\nbegin onActivate\\r\\n\\tGateRef.disableLinkedPathPoints\\r\\nend'


def _index(*texts):
    """Index one SCPT per source text, FormIDs 00000001.."""
    scpts = [{'FormID': '%08X' % (i + 1), 'SCTX': t} for i, t in enumerate(texts)]
    obstacles.index_obstacles({'SCPT': scpts}, {})


def test_a_gate_that_toggles_its_own_paths_is_flagged_but_still_built_into_the_navmesh():
    """Vanilla portcullises and drawbridges carry the flag; the navmesh keeps their authored floor."""
    _index(GATE)
    gate = {'SCRI': '00000001'}
    assert obstacles.has_obstacle_flag(gate, 'ACTI')
    assert not obstacles.is_obstacle(gate, 'ACTI')


def test_a_self_removing_base_is_flagged_and_left_out_of_the_navmesh():
    """The existing disable-only rule is unchanged."""
    _index(BOULDER)
    assert obstacles.is_obstacle({'SCRI': '00000001'}, 'ACTI')
    assert obstacles.has_obstacle_flag({'SCRI': '00000001'}, 'ACTI')


def test_toggling_another_reference_s_paths_does_not_flag_the_base():
    """A named call names one placement elsewhere; the flag lives on this base."""
    _index(NAMED)
    assert not obstacles.has_obstacle_flag({'SCRI': '00000001'}, 'ACTI')


def test_an_export_stating_removes_itself_is_flagged_and_left_out_of_the_navmesh():
    """A base whose scripts are not SCPTs (Redguard's) states the disable-only rule as an export key."""
    _index()
    base = {obstacles.REMOVES_ITSELF: '1'}
    assert obstacles.is_obstacle(base, 'ACTI')
    assert obstacles.has_obstacle_flag(base, 'ACTI')
    assert not obstacles.is_obstacle(base, 'STAT')
