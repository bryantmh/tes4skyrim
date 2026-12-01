"""A counter GameMode blocks of several scripts add to settles like one Oblivion frame before its owner reads it."""
from script_convert.converter import ScriptConverter
from script_convert.cross_ref import CrossRefGraph
from script_convert.remote_adds import index_adds

OWNER = 'scn Q\nshort n\nfloat t\nbegin gamemode\nif n == 1\nset n to 2\nendif\nset t to t - GetSecondsPassed\nend\n'
LEWIN = 'scn A\nbegin gamemode\nset Q.n to Q.n + 1\r\nset Q.t to Q.t + 3\r\nend\n'
SYNDEL = 'scn B\nbegin gamemode\nset Q.n to Q.n + 1\r\nset Q.t to Q.t + 3\r\nend\n'
DEATH = 'scn C\nbegin OnDeath\nset Q.n to Q.n + 1\nend\n'


def _index(*texts):
    """(adds, counters) indexed from `texts`, Q being this plugin's own script."""
    adds, counters = set(), set()
    index_adds(list(texts), {'q'}, lambda owner: {owner.lower()}, adds, counters)
    return adds, counters


def test_two_polls_adding_a_number_make_a_frame_counter():
    """Lewin's and Syndelius's OrcRoom1 shape: two GameMode adds of 1 (CRLF lines, as exported)."""
    adds, counters = _index(OWNER, LEWIN, SYNDEL)
    assert ('q', 'n') in adds and counters == {('q', 'n')}


def test_a_timer_and_a_single_or_event_adder_are_no_frame_counter():
    """Padding added to a countdown, one poll, or an OnDeath add never delays the owner's pass."""
    assert _index(OWNER, LEWIN, DEATH)[1] == set()
    assert ('q', 't') not in _index(OWNER, LEWIN, SYNDEL)[1]


def test_the_owner_pass_waits_for_a_frame_counter_add():
    """The owner's add stamps TES4_addedAt once per pass; its pass waits 1 s after it and clears it."""
    xref = CrossRefGraph()
    xref.script_formid_to_edid['00001111'] = 'Q'
    xref.remote_adds.update({('q', 'n'), ('q', 't')})
    xref.frame_counters.add(('q', 'n'))
    out = ScriptConverter(xref).convert_standalone('Q', OWNER, 'Quest', 'Q')
    assert 'TES4_addedAt > 0.0 && TES4_passNow - TES4_addedAt < 1.0' in out
    assert out.count('TES4_addedAt = Utility.GetCurrentRealTime()') == 1
    assert '  TES4_addedAt = 0.0' in out
