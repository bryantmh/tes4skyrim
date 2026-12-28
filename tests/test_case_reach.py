"""case_reach: script dependents, FormID translation between plugins, a quest's closure, and the build pattern.

See: docs/plans/e2e_blast_radius_and_proof.md#3-run-exactly-the-cases-a-change-reaches
"""
import importlib.util
import os
import sys

import pytest

from tools.live import case_reach
from tools.script import psc_units

HOOKS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), '.claude', 'hooks')


@pytest.fixture(scope='module')
def tracker():
    """The session_state hook module."""
    spec = importlib.util.spec_from_file_location('session_state', os.path.join(HOOKS, 'session_state.py'))
    module = importlib.util.module_from_spec(spec)
    sys.modules['session_state'] = module
    spec.loader.exec_module(module)
    return module


LIB = '''Scriptname Lib Hidden
Function Foo(Actor a) global
    Debug.Trace("foo")
EndFunction
Function Unrelated() global
    Debug.Trace("x")
EndFunction
'''
USER = '''Scriptname User extends Quest
Lib Property Helper Auto
Function Bar()
    Helper.Foo(None) ; resolved through the property's type
EndFunction
Function Other()
    Lib.Unrelated()
EndFunction
Event OnInit()
    Bar()
EndEvent
'''
CHILD = 'Scriptname Child extends User\n'
CALLER = 'Scriptname Caller extends Actor\nFunction Go(User u)\n    u.Bar()\nEndFunction\n'
CASTER = 'Scriptname Caster\nFunction Go(Form f)\n    (f as Lib).Unrelated()\nEndFunction\n'


def scripts(**texts):
    """{name: psc_units.parse} of named sources."""
    return {name: psc_units.parse(text) for name, text in texts.items()}


def test_a_changed_function_reaches_only_code_that_runs_it():
    """A changed function reaches its callers and heirs, never its neighbors' callers."""
    parsed = scripts(lib=LIB, user=USER, child=CHILD, caller=CALLER, caster=CASTER)
    assert psc_units.reached_scripts(parsed, {('lib', 'foo')}) == {'lib', 'user', 'child', 'caller'}
    assert psc_units.reached_scripts(parsed, {('lib', 'unrelated')}) == {'lib', 'user', 'child', 'caster'}


def test_changed_units_name_only_the_function_that_changed():
    """An edit inside one function changes that function, not its neighbors; a comment changes nothing."""
    edited = LIB.replace('"foo"', '"food"')
    assert psc_units.changed_units(scripts(lib=LIB), scripts(lib=edited)) == {('lib', 'foo')}
    commented = LIB.replace('Debug.Trace("x")', 'Debug.Trace("x") ; note')
    assert psc_units.changed_units(scripts(lib=LIB), scripts(lib=commented)) == set()


def test_translated_maps_a_master_record_into_a_dependent():
    """A master's own record keeps its local id under the index the dependent gives that master."""
    dependent = ['oblivion.esm', 'morrowind_ob.esm']
    assert case_reach.translated({0x00012345}, ['oblivion.esm'], dependent) == {0x00012345}
    assert case_reach.translated({0x01000001}, ['a.esm', 'oblivion.esm'], dependent) == {0x00000001}
    assert case_reach.translated({0x00000001}, ['unrelated.esm'], dependent) == set()


def test_closure_takes_topics_conditions_bindings_and_scripts():
    """A quest reaches its topics' infos, conditioned records, bound records and all their scripts."""
    links = case_reach.Links(names=['p.esm'])
    links.members[10] = {20}
    links.members[20] = {21}
    links.conditioned[10] = {30}
    links.scripts[10] = {'qf'}
    links.bound[10] = {40}
    links.scripts[40] = {'npcscript'}
    links.scripts[99] = {'elsewhere'}
    fids, scripts = case_reach.closure(links, 10)
    assert fids == {10, 20, 21, 30, 40}
    assert scripts == {'qf', 'npcscript'}


@pytest.mark.parametrize('command, plugin', [
    ('python convert.py -f Oblivion.esm --import-only', 'Oblivion.esm'),
    ('python convert.py -f "Nehrim.esm" --scripts-only', 'Nehrim.esm'),
    ('python convert.py -f Oblivion.esm', 'Oblivion.esm'),
    ('python convert.py -f Oblivion.esm --meshes-only', ''),
    ('python tools/release/create_lod.py --worldspaces X', ''),
    ('cd /c/repo && python convert.py -f Oblivion.esm --scripts-only > log 2>&1', 'Oblivion.esm'),
    ('python tools/validate/safe_run.py python convert.py -f Nehrim.esm', 'Nehrim.esm'),
    ('cd /c/repo && python -c "print(\'python convert.py -f Oblivion.esm\')"', ''),
    ('grep -n convert.py -f x', ''),
])
def test_built_plugin_names_record_and_script_builds_only(tracker, command, plugin):
    """Only builds that rewrite a plugin's records or scripts are tracked."""
    assert tracker.built_plugin(command) == plugin


def test_a_snapshot_taken_during_a_build_is_noticed():
    """A script the old records use, absent from the old units, was not built yet; one no old record uses is new."""
    links = case_reach.Links(names=['p.esm'])
    links.scripts[1] = {'a', 'late', 'vanilla'}
    assert case_reach.missing_scripts(links, {'a': {}}, {'a': {}, 'late': {}, 'fresh': {}}) == {'late'}


def test_the_gate_takes_unrelated_cases_with_a_reason(tracker, monkeypatch):
    """A listed case that did not run is owed, unless the reply says why the plugin's cases are unrelated."""
    spec = importlib.util.spec_from_file_location('proof_gate', os.path.join(HOOKS, 'proof_gate.py'))
    gate = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(gate)
    monkeypatch.setattr(gate, 'reach_list', lambda plugin: [{'case': 'a'}])
    mapped = {'builds': {'P.esm': '1'}, 'reach': {'P.esm': '2'}}
    assert len(gate.reach_problems(mapped, '')) == 1
    assert len(gate.reach_problems(mapped, 'UNRELATED CASES: P.esm -- ')) == 1
    for state in (mapped, {'builds': {'P.esm': '1'}}):
        assert gate.reach_problems(state, 'UNRELATED CASES: P.esm -- only water changed') == []
