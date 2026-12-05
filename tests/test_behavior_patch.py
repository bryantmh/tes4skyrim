"""Behavior patches: CreatureRuntime's C++ merge must give the graph Python's edit gives.

Records the synthetic rifle gun patch against the vanilla humanoid files, applies
it with behavior_patch_test.exe (the DLL's own code) to vanilla and to a copy
another mod already edited, and compares hkxconv's decode of both results.
See: docs/commentary/tes_runtime_behavior_patches.md#renumbering-the-new-objects
"""

import os
import subprocess

import pytest

from asset_convert import paths
from asset_convert.havok import humanoid_graph
from asset_convert.havok.animation_data import resolve_anim_tokens
from asset_convert.havok.behavior_patch import (PATCH_DIR,
                                                patched_animation_names,
                                                read_patches)
from asset_convert.havok.gun_patch_falloutnv import build_gun_graphs
from asset_convert.havok.humanoid_graph import HumanoidGraph, anim_token, param_text
from asset_convert.sources.skyrim_assets import get_asset_bytes
from tests.test_gun_graph import rifle_manifest

EXE = os.path.join(os.path.dirname(__file__), '..', 'tes_runtime', 'creature', 'behavior_patch_test.exe')
BEHAVIOR = 'actors\\character\\behaviors\\1hm_behavior.hkx'
CHARACTER = 'actors\\character\\characters\\defaultmale.hkx'

pytestmark = pytest.mark.skipif(
    not os.path.isfile(EXE) or get_asset_bytes('meshes\\' + BEHAVIOR) is None,
    reason='needs tes_runtime/creature/build.bat and the vanilla Skyrim assets')


def _decode(hkx: str) -> list:
    """hkxconv's XML of a packfile, as lines."""
    subprocess.run([str(paths.HKXCONV), 'toxml', hkx, hkx + '.xml'], check=True, capture_output=True)
    with open(hkx + '.xml', encoding='ascii') as f:
        return f.read().splitlines()


def _python_result(work: str, stem: str, out: str) -> list:
    """The decode of the patched XML Python left in its work folder."""
    subprocess.run([str(paths.HKXCONV), 'tohkx', os.path.join(work, stem + '.xml'), out],
                   check=True, capture_output=True)
    return _decode(out)


def _build(root: str) -> str:
    """Record the rifle patch under `root`; the behavior patch folder."""
    build_gun_graphs(rifle_manifest(), os.path.join(root, 'p.esm', 'meshes'), os.path.join(root, 'work'),
                     log=lambda *_a: None)
    return os.path.join(root, 'p.esm', PATCH_DIR)


def _merge(base: str, patch_dir: str, target: str, out: str) -> list:
    """The decode of `base` merged by the C++ applier."""
    subprocess.run([EXE, base, patch_dir, target, out], check=True, capture_output=True)
    return _decode(out)


def _modded_copy(target: str, work: str) -> str:
    """Vanilla `target` with what another mod might add: events, variables, a root state."""
    stem = os.path.splitext(os.path.basename(target))[0]
    g = HumanoidGraph.from_hkx(get_asset_bytes('meshes\\' + target), work, stem)
    for i in range(5):
        g.add_event(f'OtherModEvent{i}')
    for i in range(3):
        g.add_variable(f'iOtherMod{i}', 7)
    machine = g.obj(param_text(g.of_class('hkbBehaviorGraph')[0], 'rootGenerator'))
    first = g.obj(g.ref_list(machine, 'states')[0])
    g.add_state(machine, None, 'OtherModState', param_text(first, 'generator'))
    g.tree.write(g.xml_path, encoding='us-ascii', xml_declaration=True)
    out = os.path.join(work, stem + '.mod.hkx')
    subprocess.run([str(paths.HKXCONV), 'tohkx', g.xml_path, out], check=True, capture_output=True)
    return out


def test_roundtrip_is_lossless(tmp_path):
    """Parsing and rewriting a vanilla packfile changes nothing hkxconv can see."""
    src = tmp_path / 'v.hkx'
    src.write_bytes(get_asset_bytes('meshes\\' + BEHAVIOR))
    subprocess.run([EXE, '--roundtrip', str(src), str(tmp_path / 'r.hkx')], check=True)
    assert _decode(str(tmp_path / 'r.hkx')) == _decode(str(src))


def test_merge_onto_vanilla_matches_python(tmp_path):
    """The character file patched by the merge equals Python's edit, and registers the clips."""
    patch_dir = _build(str(tmp_path / 'v'))
    base = tmp_path / 'defaultmale.hkx'
    base.write_bytes(get_asset_bytes('meshes\\' + CHARACTER))
    merged = _merge(str(base), patch_dir, CHARACTER, str(tmp_path / 'm.hkx'))
    assert merged == _python_result(str(tmp_path / 'v' / 'work'), 'defaultmale', str(tmp_path / 'py.hkx'))
    names = subprocess.run([EXE, '--animations', str(base), patch_dir, CHARACTER],
                           check=True, capture_output=True, text=True).stdout.splitlines()
    assert names[-1] == 'Animations\\TES4Guns\\2hrfastleft.hkx'


def test_merge_onto_a_modded_copy_renumbers(tmp_path, monkeypatch):
    """A patch built against vanilla lands on another mod's copy as Python's edit of that copy does.

    The mod's extra events, variables and state shift every index the new
    objects carry; a missed one decodes as the wrong event.
    """
    patch_dir = _build(str(tmp_path / 'v'))
    modded = _modded_copy(BEHAVIOR, str(tmp_path / 'mod'))
    real = humanoid_graph.get_asset_bytes
    monkeypatch.setattr(humanoid_graph, 'get_asset_bytes', lambda p: (
        open(modded, 'rb').read() if p.lower() == ('meshes\\' + BEHAVIOR).lower() else real(p)))
    _build(str(tmp_path / 'm'))
    merged = _merge(modded, patch_dir, BEHAVIOR, str(tmp_path / 'merged.hkx'))
    assert merged == _python_result(str(tmp_path / 'm' / 'work'), '1hm_behavior', str(tmp_path / 'py.hkx'))


def test_two_plugins_patch_one_file(tmp_path, monkeypatch):
    """A gun patch (hand type 13) and a second one (14), both built against vanilla,
    merge as Python's second edit of the first one's result does.
    """
    first = _build(str(tmp_path / 'a'))
    second_manifest = dict(rifle_manifest(), hand_type=14, state_prefix='TES3Throw',
                           set_file='TES3Throw.txt')
    build_gun_graphs(second_manifest, str(tmp_path / 'b' / 'q.esm' / 'meshes'), str(tmp_path / 'b' / 'work'),
                     log=lambda *_a: None)
    both = tmp_path / 'both'
    both.mkdir()
    os.rename(os.path.join(first, 'p'), both / 'a_first')
    os.rename(tmp_path / 'b' / 'q.esm' / PATCH_DIR / 'q', both / 'b_second')
    step = str(tmp_path / 'first.hkx')
    subprocess.run([str(paths.HKXCONV), 'tohkx', str(tmp_path / 'a' / 'work' / '1hm_behavior.xml'), step],
                   check=True, capture_output=True)
    real = humanoid_graph.get_asset_bytes
    monkeypatch.setattr(humanoid_graph, 'get_asset_bytes', lambda p: (
        open(step, 'rb').read() if p.lower() == ('meshes\\' + BEHAVIOR).lower() else real(p)))
    build_gun_graphs(second_manifest, str(tmp_path / 'c' / 'q.esm' / 'meshes'), str(tmp_path / 'c' / 'work'),
                     log=lambda *_a: None)
    base = tmp_path / 'v.hkx'
    base.write_bytes(real('meshes\\' + BEHAVIOR))
    merged = _merge(str(base), str(both), BEHAVIOR, str(tmp_path / 'merged.hkx'))
    assert merged == _python_result(str(tmp_path / 'c' / 'work'), '1hm_behavior', str(tmp_path / 'py.hkx'))


def test_animation_tokens_resolve_against_the_patched_names(tmp_path):
    """An append's token lines become the name's index; an unregistered name drops the entry."""
    patches = [{'target': CHARACTER, 'ops': [{'op': 'animations', 'names': ['A.hkx', 'B.hkx']}]}]
    names = patched_animation_names(CHARACTER, ['Base.hkx', 'a.HKX'], patches)
    assert names == ['Base.hkx', 'a.HKX', 'B.hkx']
    good = {'project': 'DefaultMale.txt', 'character': CHARACTER,
            'clips': ['Clip', anim_token('b.hkx')], 'motions': [anim_token('A.hkx'), '1.0']}
    bad = dict(good, clips=[anim_token('Missing.hkx')])
    out = resolve_anim_tokens([{'animdata_append': [good, bad]}], lambda key: names)
    assert out[0]['animdata_append'] == [dict(good, clips=['Clip', '2'], motions=['1', '1.0'])]
    assert read_patches(str(tmp_path / 'none')) == []
