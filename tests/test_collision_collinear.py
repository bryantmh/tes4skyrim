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


def test_real_triangle_is_kept():
    """A plain right triangle stays."""
    assert not float32_collinear([[0.0, 0.0, 0.0], [1.0, 0.0, 0.0], [0.0, 1.0, 0.0]])
