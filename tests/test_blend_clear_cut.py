"""A lit shape blending a cut-out mask gets vanilla's plant cut; see-through alpha keeps its authored blend.

See: docs/commentary/asset_convert_shader.md#blend-only-depth
"""

from asset_convert.nif.geometry_shader import cut_mask_cards
from asset_convert.nif.sse_nif import NifFormat


def _alpha(flags, threshold=0):
    """An NiAlphaProperty with `flags` and `threshold`."""
    prop = NifFormat.NiAlphaProperty()
    prop.flags = flags
    prop.threshold = threshold
    return prop


def _lit():
    """A BSLightingShaderProperty."""
    return NifFormat.BSLightingShaderProperty()


def _mask():
    """The diffuse is a cut-out mask."""
    return True


def _see_through():
    """The diffuse's alpha is see-through, not a mask."""
    return False


def test_morrowind_blend_only_foliage_becomes_test_only_at_128():
    """flora_bush_01's leaves (0x00ED on Tx_leaves_03, a mask) become 0x12EC at 128, counted."""
    stats = {}
    out = cut_mask_cards(_alpha(0x00ED), _lit(), _mask, stats)
    assert (int(out.flags), int(out.threshold)) == (0x12EC, 128)
    assert stats == {'mask_blend_cut': 1}


def test_a_mask_tested_at_zero_is_cut_too():
    """A GREATER test at threshold 0 discards nothing, so a mask under it is cut the same way."""
    out = cut_mask_cards(_alpha(0x12ED, 0), _lit(), _mask, None)
    assert (int(out.flags), int(out.threshold)) == (0x12EC, 128)


def test_see_through_alpha_and_other_shapes_keep_their_alpha():
    """Glass, an authored cut, an additive blend, test-only, an effect shader and no alpha stay as they are."""
    kept = [(_alpha(0x00ED), _lit(), _see_through), (_alpha(0x12ED, 32), _lit(), _mask),
            (_alpha(0x0001 | (6 << 1)), _lit(), _mask), (_alpha(0x1200, 0), _lit(), _mask),
            (_alpha(0x00ED), NifFormat.BSEffectShaderProperty(), _mask)]
    for prop, shader, is_mask in kept:
        assert cut_mask_cards(prop, shader, is_mask, None) is prop
    assert cut_mask_cards(None, _lit(), _mask, None) is None
