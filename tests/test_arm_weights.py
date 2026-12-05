"""Sleeves move with and sit outside the Skyrim forearm: the skin's arm weights and the FO3/FNV sleeve push.

See: docs/commentary/asset_convert_armor.md#forearm-skin-weights
See: docs/commentary/asset_convert_falloutnv.md#fnv-push-clearance
"""

from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

from asset_convert.character import body_wrap
from asset_convert.character.arm_weights import is_forearm
from asset_convert.character.skin_retarget import get_block_name, retarget_skin_to_skyrim
from asset_convert.character.wrap_mesh import iter_skinned_geoms
from asset_convert.nif.sse_nif import read_nif

VAULT_SUIT = Path('export/FalloutNV.esm/meshes/armor/vaultsuit/m/outfit.nif')


def test_forearm_rule_takes_the_forearm_twists_and_hand_only():
    """The non-Morrowind reweight covers forearm, both twists and hand; the upper arm and fingers keep theirs."""
    assert all(is_forearm(n) for n in ('NPC L Forearm [LLar]', 'NPC L ForearmTwist1 [LLt1]',
                                       'NPC R ForearmTwist2 [RLt2]', 'NPC R Hand [RHnd]'))
    assert not any(is_forearm(n) for n in ('NPC L UpperArm [LUar]', 'NPC L Finger01 [LF01]', 'NPC Spine2 [Spn2]'))


def test_arm_fraction_counts_both_rigs_arm_bones():
    """Oblivion's and FO3/FNV's arm-bone spellings count; spine weight does not."""
    bones_w = {'Bip01 L ForeTwist': (np.array([0, 1]), np.array([1.0, 0.25])),
               'Bip01 Spine2': (np.array([1, 2]), np.array([0.75, 1.0]))}
    np.testing.assert_allclose(body_wrap._arm_fraction(bones_w, 3), [1.0, 0.25, 0.0])


def test_foreign_rest_clearance_blends_posed_floor_by_arm_share(monkeypatch):
    """A foreign-rest vertex takes the posed clearance, floored at 0, by its arm share; the rest keep theirs."""
    def fake(_field, pts, *_a, **_k):
        return (np.full(len(pts), -1.0 if pts is s.VW else 3.0),)
    monkeypatch.setattr(body_wrap, 'blended_clearance', fake)
    field = SimpleNamespace(src=None, src_tri_n=None, src_tree=None, fkp=None, tri_n=None, tree=None)
    s = SimpleNamespace(PRE=np.zeros((3, 3)), VW=np.ones((3, 3)), ARM=np.array([0.0, 0.5, 1.0]),
                        FOREIGN_REST=True)
    np.testing.assert_allclose(body_wrap._authored_clearance(s, field), [3.0, 1.5, 0.0])
    s.FOREIGN_REST = False
    np.testing.assert_allclose(body_wrap._authored_clearance(s, field), [3.0, 3.0, 3.0])


def test_foreign_rest_arm_verts_keep_their_whole_gap():
    """On a foreign-rest piece an arm vertex over a trusted triangle keeps its whole gap as its own floor; a
    torso vertex, a hand-triangle vertex and any Oblivion vertex keep PUSH_RAW_KEEP of the raw deficit."""
    raw, gap = np.full(4, 0.5), np.full(4, 2.0)
    s = SimpleNamespace(ARM=np.array([1.0, 0.0, 1.0, 0.5]), HF=np.zeros(4), FOREIGN_REST=True)
    rel = np.array([0.6, 0.6, 0.0, 0.6])
    keep = body_wrap.PUSH_RAW_KEEP * 0.5
    np.testing.assert_allclose(body_wrap._raw_floor(s, raw, gap, rel), [2.0, keep, keep, keep + 0.5 * (2.0 - keep)])
    s.FOREIGN_REST = False
    np.testing.assert_allclose(body_wrap._raw_floor(s, raw, gap, rel), [keep] * 4)


def test_vault_suit_cuff_rides_the_skins_forearm_twist():
    """The FNV vault suit's sleeves gain Skyrim's ForearmTwist2, which the wrist skin under them rides."""
    if not VAULT_SUIT.exists():
        pytest.skip('FalloutNV.esm export not present')
    data = read_nif(str(VAULT_SUIT))
    if not retarget_skin_to_skyrim(data, src_path=str(VAULT_SUIT), weight=1):
        pytest.skip('Skyrim skeleton tables or body not available')
    sleeves = {get_block_name(b): {get_block_name(n) for n in b.skin_instance.bones}
               for b, _r in iter_skinned_geoms(data) if get_block_name(b) in ('Arms', 'PipBoyOff')}
    assert 'NPC R ForearmTwist2 [RLt2]' in sleeves['Arms']
    assert 'NPC L ForearmTwist2 [LLt2]' in sleeves['PipBoyOff']
