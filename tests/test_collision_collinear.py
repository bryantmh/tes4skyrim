"""The compressed-mesh builder drops every triangle the engine cannot tell from a line.

See: docs/commentary/asset_convert_collision.md#float32-collinear-triangles
"""

from asset_convert.collision.cms_builder import float32_collinear


def test_negative_float32_determinant_is_dropped():
    """inumhudoorjambu02's 0x00040054 sliver: exact det +1.17e-6, float32 replay negative."""
    assert float32_collinear([[-0.7607, 0.1783, 0.0004], [-1.4857, 0.1783, -1.8286], [-0.5627, 0.1783, 0.5014]])


def test_zero_cross_product_is_dropped():
    """Redguard jfrbook's vertical line: a positive float32 determinant, but its normal is 0/0 (NaN)."""
    assert float32_collinear([[1.02887656, 1.9860136, -0.57121944], [1.02887656, 1.9860136, 1.48578066],
                              [1.02887656, 1.9860136, 0.79978063]])


def test_sliver_inside_the_rounding_noise_is_dropped():
    """TreeWhitePineFree's 0x0008064b: 1.66 hu by one 0.001 quantum, its float32 replay positive at every corner."""
    assert float32_collinear([[2.5520730, -4.0208592, 7.2830005], [1.8290730, -2.6588593, 7.8960004],
                              [2.5520730, -4.0198593, 7.2830005]])


def test_thin_but_measurable_triangle_is_kept():
    """A 1.6 hu by 0.0605 hu bark strip stays."""
    assert not float32_collinear([[1.4160728, -2.5118592, 7.8150005], [1.3740730, -2.5348592, 7.8520002],
                                  [2.2450733, -3.8698592, 7.9490004]])


def test_real_triangle_is_kept():
    """A plain right triangle stays."""
    assert not float32_collinear([[0.0, 0.0, 0.0], [1.0, 0.0, 0.0], [0.0, 1.0, 0.0]])
