"""An event write of a variable another placed reference's GameMode reads wakes that reference's poll."""
from types import SimpleNamespace

from script_convert.cross_ref import CrossRefGraph
from script_convert.poll_wake import wake_parts, wake_readers, watched_reads

GNARL = {'FormID': '0005F1C7', 'EditorID': 'SE03GnarlScript',
         'SCTX': 'begin gamemode\\r\\n if SELewinRef.LewinGo == 2 ; SELewinRef.Other\\r\\n endif\\r\\nend'}


def _graph() -> CrossRefGraph:
    """The Gnarl script runs on one placed creature; Lewin's base runs SE03LewinScript."""
    xref = CrossRefGraph()
    xref.edid_to_formid.update(selewinref='00018C69')
    xref.formid_to_edid.update({'0005F1BF': 'SE03ManiaGnarl', '00018C69': 'SELewinRef'})
    xref.record_base.update({'00018C69': '00011111', '0005F1BF': '00022222'})
    xref.record_scri.update({'00011111': '00033333', '00022222': '0005F1C7'})
    xref.script_formid_to_edid.update({'00033333': 'SE03LewinScript', '0005F1C7': 'SE03GnarlScript'})
    xref.script_all_vars['se03lewinscript'] = {'lewingo': 'short', 'other': 'short'}
    return xref


def test_a_gamemode_read_through_a_reference_is_watched():
    """The read in code counts; the one in the comment does not."""
    reads = watched_reads([GNARL], _graph())
    assert reads == {('se03lewinscript', 'lewingo'): {('SE03ManiaGnarl', 'TES4_SE03GnarlScript')}}


def test_an_event_write_wakes_the_reader_but_a_poll_write_does_not():
    """A write in OnPackageEnd's body wakes the Gnarl; the same write in OnUpdate does not."""
    xref = _graph()
    xref.watched_reads = watched_reads([GNARL], xref)
    conv = SimpleNamespace(sc=SimpleNamespace(edid='SE03LewinScript', property_refs={'SE03ManiaGnarl': 'Actor'}), xref=xref,
                           _convert_ref=lambda name, extends: name)
    lines = ['Function TES4_OnPackageDoneBody(Package akOldPackage)', '    LewinGo = 2', 'EndFunction',
             'Event OnUpdate()', '  LewinGo = 2', 'EndEvent']
    assert wake_readers(lines, conv, 'Actor') == [
        'Function TES4_OnPackageDoneBody(Package akOldPackage)', '    LewinGo = 2',
        '    (SE03ManiaGnarl as TES4_SE03GnarlScript).TES4_Wake()', 'EndFunction',
        'Event OnUpdate()', '  LewinGo = 2', 'EndEvent']


def test_only_a_woken_reader_gets_the_rerun_flag():
    """The Gnarl's poll gains TES4_Wake and the rerun check; Lewin's gains nothing."""
    xref = _graph()
    xref.watched_reads = watched_reads([GNARL], xref)
    gnarl = SimpleNamespace(sc=SimpleNamespace(edid='SE03GnarlScript'), xref=xref)
    lewin = SimpleNamespace(sc=SimpleNamespace(edid='SE03LewinScript'), xref=xref)
    start, end, decl = wake_parts(gnarl)
    assert start == ['  TES4_WakeAgain = False'] and 'Function TES4_Wake()' in decl
    assert end[0] == '  If TES4_WakeAgain'
    assert wake_parts(lewin) == ([], [], [])
