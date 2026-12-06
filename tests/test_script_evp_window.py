"""An evp the same block follows with a write its actor's packages test picks before the block goes on."""
from script_convert.cross_ref import CrossRefGraph
from unittest.mock import patch

from script_convert.evp_window import evp_flips, held_picks, pick_before_flip


def _graph() -> CrossRefGraph:
    """Lewin's package tests the Gnarl script's StartMeUp; Syndel's tests nothing."""
    xref = CrossRefGraph()
    xref.edid_to_formid.update(selewinref='00018C67', sesyndelref='00018C6A')
    xref.record_base.update({'00018C67': '00011111', '00018C6A': '00022222'})
    xref.actor_packages.update({'00011111': ['0005F9EA'], '00022222': ['0005F9EB']})
    xref.package_tests['0005F9EA'] = {('se03gnarlscript', 'startmeup')}
    return xref


GNARL = [
    '  If StartMeUp == 5',
    '    (SELewinRef as Actor).EvaluatePackage()',
    '    SESyndelRef.EvaluatePackage()',
    '    StartMeUp = 6',
    '  EndIf',
]


def test_an_evp_before_a_tested_write_picks_at_once():
    """Only the actor whose package reads StartMeUp waits for its pick."""
    assert pick_before_flip(GNARL, _graph(), 'SE03GnarlScript') == [
        '  If StartMeUp == 5',
        '    TES4Polyfill.EvaluateNow(SELewinRef as Actor)',
        '    SESyndelRef.EvaluatePackage()',
        '    StartMeUp = 6',
        '  EndIf',
    ]


def test_a_write_after_the_block_ends_leaves_the_evp():
    """A write outside the evp's block is not the window."""
    lines = ['  If x', '    SELewinRef.EvaluatePackage()', '  EndIf', '  StartMeUp = 6']
    assert pick_before_flip(lines, _graph(), 'SE03GnarlScript') == lines


def test_another_scripts_variable_leaves_the_evp():
    """The same variable name in another script is not what the package reads."""
    assert pick_before_flip(GNARL, _graph(), 'OtherScript') == GNARL


GNARL_SOURCE = {'FormID': '0005F1C7', 'EditorID': 'SE03GnarlScript',
                'SCTX': ('begin gamemode\r\n if StartMeUp == 5\r\n  SELewinRef.Evp\r\n  if x\r\n   set Vox to 1'
                         '\r\n  endif\r\n  set StartMeUp to 6 ; flip\r\n endif\r\n set DoOnce to 1\r\nend')}


def test_an_evp_source_line_finds_the_sets_of_its_own_block():
    """Sets in the evp's block count, nested ones too; one after the block ends does not."""
    assert evp_flips([GNARL_SOURCE]) == {('se03gnarlscript', 'selewinref', 'startmeup'),
                                         ('se03gnarlscript', 'selewinref', 'vox')}


def test_only_the_package_testing_the_flipped_variable_is_held():
    """Lewin's package testing StartMeUp is held; Syndel's, testing nothing, is not."""
    xref = _graph()
    xref.actor_packages['00011111'].append('0005F1CC')
    xref.pack_type['0005F1CC'] = 6
    tests = {'0005F1CC': {('se03gnarlscript', 'startmeup')}}
    with patch('script_convert.evp_window.package_tests', return_value=tests):
        assert held_picks([], [GNARL_SOURCE], xref) == {0x05F1CC}


def test_a_package_that_never_completes_is_not_held():
    """A Follow testing the flipped variable stays as written: Must Complete would hold the actor for good."""
    xref = _graph()
    xref.actor_packages['00011111'].append('0005F1CC')
    xref.pack_type['0005F1CC'] = 1
    tests = {'0005F1CC': {('se03gnarlscript', 'startmeup')}}
    with patch('script_convert.evp_window.package_tests', return_value=tests):
        assert held_picks([], [GNARL_SOURCE], xref) == set()
