"""FO3/FNV women's gear is fitted from Fallout's own body.

See: docs/commentary/asset_convert_falloutnv.md#fnv-body-fitting
"""

import numpy as np

from asset_convert.character.wearable_plan_falloutnv import with_childrens
from asset_convert.character import body_wrap
from asset_convert.character.body_wrap_build_falloutnv import match_bust, split_feet
from asset_convert.character.skin_retarget import (SKEL_FALLOUT, SKEL_OBLIVION, load_skeleton, source_game)


def test_only_fallout_women_use_the_fallout_field():
    """Fallout men, Oblivion and Morrowind keep their fields."""
    fallout, oblivion = load_skeleton(SKEL_FALLOUT), load_skeleton(SKEL_OBLIVION)
    assert source_game(fallout, True, False) == 'falloutnv'
    assert source_game(fallout, False, False) == source_game(oblivion, True, False) == 'oblivion'
    assert source_game(oblivion, True, True) == 'morrowind'
    assert body_wrap.field_path(True, 'falloutnv').exists()


def test_match_bust_raises_each_whole_bust_together():
    """The peak and the crease under it rise as one, peaks found on the chest; the belly in front of it stays."""
    verts = np.array([[-5.0, 12, 94], [5, 12, 94], [5, 10, 91], [5, 12.5, 82]])
    target = np.array([[-4.0, 9, 98], [4, 9, 98]])
    moved = match_bust(verts, target) - verts
    np.testing.assert_allclose(moved[:3], [moved[0]] * 3, atol=0.2)
    assert moved[0, 2] > 4.0 and moved[0, 0] == 0
    np.testing.assert_allclose(moved[3], 0.0)


def test_split_feet_moves_only_foot_weighted_triangles():
    """The foot's triangle and its vertices leave the body, indices renumbered."""
    v0 = np.arange(18.0).reshape(6, 3)
    body = {'v0': v0, 'tris': np.array([[0, 1, 2], [3, 4, 5]]),
            'bones': {'Bip01 L Foot': (np.array([3, 4, 5]), np.ones(3)), 'Bip01 L Calf': (np.array([0, 1, 2]), np.ones(3))}}
    groups, posed = split_feet({'body': body}, {'body': v0 + 1})
    np.testing.assert_array_equal(groups['feet']['tris'], [[0, 1, 2]])
    np.testing.assert_array_equal(posed['feet'], v0[3:] + 1)
    np.testing.assert_array_equal(groups['body']['v0'], v0[:3])
    assert len(groups['body']['bones']['Bip01 L Foot'][0]) == 0


def test_fitted_bust_sits_as_high_as_skyrims():
    """The shipped field carries Fallout's bust peak up to Skyrim's."""
    with np.load(body_wrap.field_path(True, 'falloutnv')) as z:
        src, dst, body = z['src'], z['dst0'], z['part'] == 0
    chest = np.flatnonzero(body & (src[:, 0] > 2) & (src[:, 0] < 9) & (src[:, 2] > 88))
    peak = chest[src[chest, 1] > src[chest, 1].max() - 0.6]
    assert 97.0 < dst[peak, 2].mean() < 101.0


def test_only_a_kids_outfit_is_a_childs():
    """A KID record and one sharing its men's mesh are a child's; the grown suit it lends a girl is not."""
    suit = {'EditorID': 'VaultSuit101', 'Male.BipedModel.MODL': 'suitm.nif', 'Female.BipedModel.MODL': 'suitf.nif'}
    kid = {'EditorID': 'KIDOutfit', 'Male.BipedModel.MODL': 'Kid.nif', 'Female.BipedModel.MODL': 'suitf.nif'}
    player = {'EditorID': 'MQ04PlayerOutfit', 'Male.BipedModel.MODL': 'kid.NIF'}
    assert [childs for _rec, childs in with_childrens([suit, kid, player])] == [False, True, True]
