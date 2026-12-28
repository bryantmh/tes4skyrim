"""A lit shape blending a cut-out mask gets vanilla's plant cut; see-through alpha keeps its authored blend.

See: docs/commentary/asset_convert_shader.md#blend-only-depth
"""

from asset_convert.nif.geometry_shader import cut_mask_cards, settle_creature_blend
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


def _creature_shape(material=1.0, vertex=None):
    """A lit shape with `material` alpha and, when given, one vertex color of alpha `vertex`."""
    shape = NifFormat.NiTriShape()
    shape.data = NifFormat.NiTriShapeData()
    shape.data.num_vertices = 1
    if vertex is not None:
        shape.data.has_vertex_colors = True
        shape.data.vertex_colors.update_size()
        shape.data.vertex_colors[0].a = vertex
    shape.bs_properties[0] = _lit()
    shape.bs_properties[0].alpha = material
    return shape


def _settled(prop, coverage, **shape):
    """(flags, threshold) of `prop` settled on a creature shape, None when dropped."""
    out = settle_creature_blend(_creature_shape(**shape), prop, lambda: coverage, {})
    return out and (int(out.flags), int(out.threshold))


def test_a_creature_body_is_tested_or_opaque_never_blended():
    """The spider daedra's hair keeps its test, the lion's solid head loses the property, a mane is cut at 128."""
    assert _settled(_alpha(0x12ED, 100), 'cutout') == (0x12EC, 100)
    assert _settled(_alpha(0x00ED), 'opaque') is None
    assert _settled(_alpha(0x00ED), 'cutout') == (0x12EC, 128)


def test_a_see_through_creature_keeps_its_blend():
    """A wraith's smooth cloak, a ghost's faded material, a faded vertex and an additive blend stay as authored."""
    assert _settled(_alpha(0x12ED), 'soft') == (0x12ED, 0)
    assert _settled(_alpha(0x12ED), 'opaque', material=0.9) == (0x12ED, 0)
    assert _settled(_alpha(0x00ED), 'opaque', vertex=0.5) == (0x00ED, 0)
    assert _settled(_alpha(0x000D), 'opaque') == (0x000D, 0)
